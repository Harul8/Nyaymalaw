"""PostgreSQL 17 disposable target. No environment-selected server or production activation."""
from __future__ import annotations

import hashlib
import random
import re
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, TypeVar

import psycopg
from psycopg import sql

from nm.shared import clock
from nm.shared.database import Shape, WAIT_SECONDS
from nm.shared.failures import Failure
from nm.shared.locking import Key

VERSION = 170012
AREAS = frozenset(("accounts", "matters", "records"))
Result = TypeVar("Result")
#: The longest wait before the second and the third try of a write that clashed, in seconds. Each wait is a random part of it.
RETRY_SPREAD_SECONDS = (0.05, 0.2)
#: The areas whose write turn this thread holds, in the order taken (owner decision D5; see Postgres._write_turn).
_HELD = threading.local()


def held_write_turns() -> tuple[str, ...]:
    """The areas whose write turn the calling thread holds now, outermost first. For checks of lock order."""
    return tuple(getattr(_HELD, "areas", ()))


@dataclass(frozen=True)
class Target:
    port: int
    database: str
    area: str
    secret: str = field(repr=False)

    def connect(self) -> psycopg.Connection:
        if (self.area not in AREAS or not re.fullmatch("nm_test_[a-f0-9]{12}", self.database)
                or not self.secret or not 1024 <= self.port <= 65535):
            raise Failure("store.version_unknown")
        conn = psycopg.connect(host="127.0.0.1", hostaddr="127.0.0.1", port=self.port, dbname=self.database,
                               user="nm_" + self.area, password=self.secret, connect_timeout=3, autocommit=True,
                               sslmode="disable", gssencmode="disable",
                               options=f"-c search_path=pg_catalog,{self.area} -c synchronous_commit=on")
        if conn.info.server_version != VERSION:
            conn.close()
            raise Failure("store.version_unknown")
        return conn


class Row(tuple):
    """Stock queries use both positional and named columns, including duplicate count expressions."""
    def keys(self):
        return self.names

    def __getitem__(self, index):
        return super().__getitem__(self.names.index(index) if isinstance(index, str) else index)


def _rows(cursor):
    names = tuple(item.name for item in cursor.description or ())

    def make(values):
        row = Row(values)
        row.names = names
        return row
    return make


class Transaction:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def execute(self, statement: str, parameters: Sequence[Any] = ()):
        # The shared store statements have static SQL and use ? only for value parameters.
        return self.conn.execute(statement.replace("?", "%s"), parameters)

    def executemany(self, statement: str, parameters: Sequence[Sequence[Any]]) -> None:
        with self.conn.cursor() as cursor:
            cursor.executemany(statement.replace("?", "%s"), parameters)

    def allocate(self, matter: str, kind: str) -> int:
        column = {"M": "message_no", "X": "dispute_no", "P": "act_no", "J": "case_no", "C": "calculation_no", "S": "supplied_no"}[kind]
        query = sql.SQL("UPDATE matter SET {0}={0}+1 WHERE id=%s AND state <> 'deleted' RETURNING {0}").format(
            sql.Identifier(column))
        row = self.conn.execute(query, (matter,)).fetchone()
        if not row:
            raise Failure("access.not_yours")
        return row[0]

    def queue_position(self) -> int:
        return self.conn.execute("SELECT nextval('matters.queue_position')").fetchone()[0]


def manifest(conn: psycopg.Connection, area: str) -> str:
    """Fingerprint actual PostgreSQL columns, constraints, indexes and immutable-entry guards."""
    rows = conn.execute("""
        SELECT c.relname, a.attname, a.atttypid::text, a.attnotnull::text, a.attidentity::text
          FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
         WHERE a.attnum>0 AND NOT a.attisdropped AND c.relnamespace=%(area)s::text::regnamespace AND c.relkind='r'
        UNION ALL
        SELECT c.relname, t.tgname, t.tgenabled::text, pg_get_triggerdef(t.oid), p.prosrc
          FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_proc p ON p.oid=t.tgfoid
         WHERE NOT t.tgisinternal AND c.relnamespace=%(area)s::text::regnamespace
        UNION ALL
        SELECT conname, pg_get_constraintdef(oid), convalidated::text, '', ''
          FROM pg_constraint WHERE connamespace=%(area)s::text::regnamespace
        UNION ALL
        SELECT tablename, indexname, indexdef, '', '' FROM pg_indexes WHERE schemaname=%(area)s
        ORDER BY 1,2,3,4,5
    """, {"area": area}).fetchall()
    return hashlib.sha256(repr([tuple(row) for row in rows]).encode()).hexdigest()


def restricted(conn: psycopg.Connection, area: str) -> bool:
    """Check the actual owner login, including grants inherited from other roles or PUBLIC."""
    return conn.execute("""
        SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
           AND rolcanlogin
           AND NOT has_database_privilege(rolname, current_database(), 'CREATE,TEMPORARY')
           AND NOT has_schema_privilege(rolname, 'public','CREATE')
           AND has_schema_privilege(rolname, %(area)s, 'USAGE')
           AND NOT has_schema_privilege(rolname, %(area)s, 'CREATE')
           AND has_table_privilege(rolname, %(about)s, 'SELECT')
           AND NOT has_table_privilege(rolname, %(about)s, 'INSERT,UPDATE,DELETE,TRUNCATE')
           AND NOT EXISTS (SELECT FROM pg_namespace n WHERE n.nspname = ANY(%(others)s)
                           AND has_schema_privilege(rolname, n.oid, 'USAGE,CREATE'))
          FROM pg_roles WHERE rolname=%(login)s
    """, dict(area=area, about=area + ".about", others=sorted(AREAS - {area}), login="nm_" + area)).fetchone() == (True,)


class Postgres:
    """One restricted application login. Only the callback form retries an entire write."""
    #: How a retry waits and how much of its spread it uses. A test may give its own, to make the waits known in advance.
    pause: Callable[[float], None] = staticmethod(time.sleep)
    spread: Callable[[], float] = staticmethod(random.random)
    #: NM's writes to an area take turns (D5). Always on in NM. A test turns it off on one store, to set two writers against
    #: each other and show that serializable writes alone keep the data right (DR-038, S40).
    write_turns: bool = True
    #: How many times a write opens the connection that holds its write turn: a kept connection the server has dropped is
    #: opened once more.
    WRITE_TURN_CONNECTS = 2

    def __init__(self, target: Target, shape: Shape, key: Key | None):
        if target.area != shape.holds:
            raise Failure("store.version_unknown")
        self._target, self._shape, self._key = target, shape, key
        self._lock = threading.Lock()
        self._idle: list[psycopg.Connection] = []
        self._closed = False
        self.retries = {"40001": 0, "40P01": 0}
        # NM's own writes to this area take turns (see _write_turn). The thread holding `_write_lock` owns the connection that
        # holds the area's write turn on the server.
        self._write_lock = threading.Lock()
        self._here = threading.local()
        self._write_turn_conn: psycopg.Connection | None = None
        self._write_turn_waiting = False
        self._write_turn_key = int.from_bytes(hashlib.sha256(f"nm/{target.area}/writes".encode()).digest()[:8], "big", signed=True)
        #: Kept like `retries`: writes that took their write turn; writes that found it taken and queued, in this process or on
        #: the server, and the most queued at once in this process; waits that ran out, or that close() ended; nested writes;
        #: connections for the write turn opened again after the first; and, in seconds, the longest wait of a write that got
        #: its turn and the longest hold.
        self.write_turn_counts: dict[str, float] = {"writes": 0, "queued": 0, "deepest": 0, "ran_out": 0, "nested": 0,
                                                     "reconnects": 0, "wait_max": 0.0, "hold_max": 0.0}
        self._queue = 0
        try:
            with self.reading() as db:
                rows = db.execute("SELECT holds, version, shape, key_check, manifest FROM about").fetchall()
                if len(rows) != 1 or rows[0][:3] != (shape.holds, shape.version, shape.fingerprint):
                    raise Failure("store.version_unknown")
                if rows[0][4] != manifest(db.conn, target.area):
                    raise Failure("store.version_unknown")
                if not restricted(db.conn, target.area):
                    raise Failure("store.version_unknown")
                check = rows[0][3]
                if check is not None or key is not None:
                    if key is None or check is None or key.unlock(check, f"{shape.holds}/about/key_check") != "the key fits":
                        raise Failure("store.key_missing")
            # The connection that holds this store's write turn is opened now, outside any write's deadline.
            self._write_turn_conn = self._connect()
        except BaseException:
            # A store that cannot open keeps nothing open.
            self.close()
            raise

    def close(self) -> None:
        with self._lock:
            self._closed = True
            waiting = self._write_turn_conn if self._write_turn_waiting else None
        try:
            if waiting is not None:
                # A writer waiting on the server for another program's write turn stops waiting, rather than at its lock
                # timeout. A cancel that cannot be sent is passed on once everything below is closed.
                try:
                    waiting.cancel_safe(timeout=WAIT_SECONDS)
                except psycopg.Error:
                    raise Failure("store.write_failed") from None
        finally:
            # A writer holding its write turn finishes its write first. One still holding it after the wait closes the
            # connection that holds the turn itself, as it gives the turn up (see _write_turn).
            finished = self._write_lock.acquire(timeout=WAIT_SECONDS)
            try:
                with self._lock:
                    if finished and self._write_turn_conn is not None:
                        self._write_turn_conn.close()
                    while self._idle:
                        self._idle.pop().close()
            finally:
                if finished:
                    self._write_lock.release()

    def _connect(self) -> psycopg.Connection:
        """A new connection, or the store's own failure when the server refuses one: restarting, full or out of reach."""
        try:
            return self._target.connect()
        except psycopg.Error:
            raise Failure("store.write_failed") from None

    @staticmethod
    def _reusable(conn: psycopg.Connection) -> bool:
        """Whether a connection is open and outside any transaction, as a rolled-back or committed transaction leaves it."""
        return not conn.closed and conn.info.transaction_status == psycopg.pq.TransactionStatus.IDLE

    def _put_back(self, conn: psycopg.Connection) -> None:
        with self._lock:
            if self._closed or len(self._idle) >= 4 or not self._reusable(conn):
                conn.close()
            else:
                self._idle.append(conn)

    @contextmanager
    def _transaction(self, mode: str, remaining: float) -> Iterator[Transaction]:
        with self._lock:
            if self._closed:
                raise Failure("store.write_failed")
            conn = self._idle.pop() if self._idle else None
        if conn is None:
            conn = self._target.connect()
            conn.row_factory = _rows
        try:
            with conn.transaction():
                conn.execute("SET TRANSACTION ISOLATION LEVEL " + mode)
                conn.execute("SELECT set_config('statement_timeout', %s, true)", (str(max(1, int(remaining * 1000))),))
                yield Transaction(conn)
        except BaseException:
            # A transaction that ended in an error was rolled back. A connection that this left open and idle is kept for
            # the next transaction rather than opened again: on Windows a new connection costs far more than a short
            # transaction. A connection in any other state is closed.
            self._put_back(conn)
            raise
        self._put_back(conn)

    @contextmanager
    def reading(self) -> Iterator[Transaction]:
        try:
            with self._transaction("REPEATABLE READ READ ONLY", WAIT_SECONDS) as db:
                yield db
        except psycopg.Error:
            raise Failure("store.write_failed") from None

    @contextmanager
    def _write_turn(self, end: float) -> Iterator[None]:
        """NM's own writes to this area take turns, in this process and across processes, so that they never clash (D5).

        Without turns, nearly every two of NM's writes that overlap clash under serializable checking on small tables, and
        retries absorb that only on a fast computer (F-REH1). The write turn is taken before a write's snapshot and given up
        after its end, so the pause between its tries is inside it. Within a process a lock orders the writers; across
        processes one PostgreSQL advisory lock for the area does, held on a connection kept for it alone. Readers never wait
        for it. A write nested in another on the same thread is already inside its write turn. Waiting for the write turn
        counts within the write's deadline, as SQLite's writer does, and a wait that runs out is contention. Correctness still
        rests on serializable writes: the write turn only stops NM's own writes from clashing.

        The session that holds the write turn on the server keeps its connection only past a clean give-up. On any other
        ending, at whatever moment it comes, the connection is closed, which ends the session and so leaves nothing held."""
        if not self.write_turns or getattr(self._here, "write_turn", False):
            if self.write_turns:
                with self._lock:
                    self.write_turn_counts["nested"] += 1
            yield
            return
        began = clock.running_seconds()
        queued = not self._write_lock.acquire(blocking=False)
        if queued:
            with self._lock:
                self._queue += 1
                self.write_turn_counts["queued"] += 1
                self.write_turn_counts["deepest"] = max(self.write_turn_counts["deepest"], self._queue)
            try:
                got = self._write_lock.acquire(timeout=max(0.0, end - clock.running_seconds()))
            finally:
                with self._lock:
                    self._queue -= 1
            if not got:
                raise self._ran_out()
        given_up = False
        try:
            conn, waited = self._take_write_turn(end)
            if waited and not queued:
                with self._lock:
                    self.write_turn_counts["queued"] += 1
            held_from = clock.running_seconds()
            outside = held_write_turns()
            try:
                self._here.write_turn = True
                _HELD.areas = (*outside, self._target.area)
                yield
            finally:
                self._here.write_turn = False
                _HELD.areas = outside
                with self._lock:
                    counts = self.write_turn_counts
                    counts["writes"] += 1
                    counts["wait_max"] = max(counts["wait_max"], held_from - began)
                    counts["hold_max"] = max(counts["hold_max"], clock.running_seconds() - held_from)
                self._give_up_write_turn(conn)
                given_up = True
        finally:
            try:
                with self._lock:
                    ending = not given_up or self._closed
                if ending and self._write_turn_conn is not None:
                    self._write_turn_conn.close()
            finally:
                self._write_lock.release()

    def _ran_out(self) -> Failure:
        """The failure for a write whose wait for its write turn ran out, or was ended because the store closed."""
        with self._lock:
            self.write_turn_counts["ran_out"] += 1
            closed = self._closed
        return Failure("store.write_failed") if closed else Failure("store.busy", kind="Contention")

    def _write_turn_connection(self, fresh: bool) -> psycopg.Connection:
        with self._lock:
            if self._closed:
                raise Failure("store.write_failed")
            conn = self._write_turn_conn
        if fresh or conn is None or conn.closed:
            conn = self._connect()
            with self._lock:
                self.write_turn_counts["reconnects"] += 1
                if self._closed:
                    conn.close()
                    raise Failure("store.write_failed")
                self._write_turn_conn = conn
        return conn

    def _take_write_turn(self, end: float) -> tuple[psycopg.Connection, bool]:
        """Takes the area's advisory lock before the deadline, holding the in-process lock. Says whether it had to wait for
        another program. Any failure that may have left the lock granted closes the connection, which ends its session and so
        gives the lock up."""
        for attempt in range(self.WRITE_TURN_CONNECTS):
            if end - clock.running_seconds() <= 0:
                raise self._ran_out()
            conn = self._write_turn_connection(fresh=attempt > 0)
            try:
                if conn.execute("SELECT pg_try_advisory_lock(%s)", (self._write_turn_key,)).fetchone()[0]:
                    return conn, False
                left = end - clock.running_seconds()
                conn.execute("SELECT set_config('lock_timeout', %s, false)", (str(max(1, int(left * 1000))),))
                with self._lock:
                    if self._closed:
                        raise Failure("store.write_failed")
                    self._write_turn_waiting = True
                try:
                    conn.execute("SELECT pg_advisory_lock(%s)", (self._write_turn_key,))
                finally:
                    with self._lock:
                        self._write_turn_waiting = False
                return conn, True
            except (psycopg.errors.LockNotAvailable, psycopg.errors.QueryCanceled):
                # A wait ended by its lock timeout, or by close(), can be granted at that very moment and keep the write
                # turn: the session is ended, which gives it up.
                conn.close()
                raise self._ran_out() from None
            except psycopg.Error:
                # A connection the server dropped while it was kept: opened once more, with no write turn held and no write
                # begun.
                conn.close()
                if attempt + 1 == self.WRITE_TURN_CONNECTS:
                    raise Failure("store.write_failed") from None
            except BaseException:
                conn.close()
                raise
        raise Failure("store.write_failed")

    def _give_up_write_turn(self, conn: psycopg.Connection) -> None:
        """A connection that cannot give up the write turn, or finds it was not held, is closed, which ends its session and so
        leaves nothing held. The loss is passed on as the store's connection lost: what the write did is then confirmed as
        after an unknown commit."""
        try:
            released = conn.execute("SELECT pg_advisory_unlock(%s)", (self._write_turn_key,)).fetchone()[0]
        except psycopg.Error:
            conn.close()
            raise Failure("store.write_failed") from None
        except BaseException:
            conn.close()
            raise
        if released is not True:
            conn.close()
            raise Failure("store.write_failed")

    def write(self, work: Callable[[Transaction], Result], *, seconds: float = WAIT_SECONDS) -> Result:
        end = clock.running_seconds() + seconds
        with self._write_turn(end):
            # The initial try counts towards the three local transaction attempts.
            for attempt in range(3):
                left = end - clock.running_seconds()
                if left <= 0:
                    break
                try:
                    with self._transaction("SERIALIZABLE", left) as db:
                        result = work(db)
                        if clock.running_seconds() >= end:
                            raise Failure("store.busy", kind="Contention")
                    return result
                except (psycopg.errors.SerializationFailure, psycopg.errors.DeadlockDetected) as error:
                    with self._lock:
                        self.retries[error.sqlstate] += 1
                    if attempt == 2:
                        raise Failure("store.busy", kind="Contention") from None
                    # Writers that clashed at once would clash again on an immediate retry. A short random wait,
                    # never past the deadline, separates them (F-REH1).
                    self.pause(min(self.spread() * RETRY_SPREAD_SECONDS[attempt], max(0.0, end - clock.running_seconds())))
                except psycopg.Error:
                    # Includes duplicate keys and uncertain commit. Do not replay either.
                    raise Failure("store.write_failed") from None
            # Contention means that nothing was committed: every try above was rolled back.
            raise Failure("store.busy", kind="Contention")
