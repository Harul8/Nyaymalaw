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

    def __init__(self, target: Target, shape: Shape, key: Key | None):
        if target.area != shape.holds:
            raise Failure("store.version_unknown")
        self._target, self._shape, self._key = target, shape, key
        self._lock = threading.Lock()
        self._idle: list[psycopg.Connection] = []
        self._closed = False
        self.retries = {"40001": 0, "40P01": 0}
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

    def close(self) -> None:
        with self._lock:
            self._closed = True
            while self._idle:
                self._idle.pop().close()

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
            conn.close()
            raise
        with self._lock:
            if self._closed or len(self._idle) >= 4:
                conn.close()
            else:
                self._idle.append(conn)

    @contextmanager
    def reading(self) -> Iterator[Transaction]:
        try:
            with self._transaction("REPEATABLE READ READ ONLY", WAIT_SECONDS) as db:
                yield db
        except psycopg.Error:
            raise Failure("store.write_failed") from None

    def write(self, work: Callable[[Transaction], Result], *, seconds: float = WAIT_SECONDS) -> Result:
        end = clock.running_seconds() + seconds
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
