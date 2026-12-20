"""D5 (S32, F-REH1 follow-up): NM's own writes to an area take turns, so that they never clash.

Expected results are pinned in the Phase 6 evidence (F-REH1-fix-expected.md, amendment D5, FX-13 to FX-18 and FX-21, and
amendment D5-R1, FX-13+ to FX-18+ and FX-24 to FX-27), before this code. Each new behaviour has a deliberately wrong variant
beside it that the same check must catch.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path

import psycopg
import pytest

from nm.shared import locking, postgres
from nm.shared.failures import Failure
from nm.shared.locking import Key
from standins import matter_store as standin_store
from tests import lock_order

ROOT = Path(__file__).resolve().parents[2]
#: How long a check waits to see that something did not happen, and the most a prompt step may take.
QUIET, PROMPT = 0.4, 0.5


@pytest.fixture
def db():
    with closing(standin_store.make()) as kept:
        yield kept._database


class Holder:
    """A write on its own thread that stays inside its transaction until told to finish."""

    def __init__(self, database, *, seconds=postgres.WAIT_SECONDS):
        self.inside, self.finish, self.done = threading.Event(), threading.Event(), threading.Event()
        self.ended_at, self.error = None, None

        def work(transaction):
            transaction.execute("SELECT 1")
            self.inside.set()
            assert self.finish.wait(10)
            return "held"

        def run():
            try:
                database.write(work, seconds=seconds)
            except BaseException as error:  # noqa: BLE001  (reported to the test)
                self.error = error
            finally:
                self.ended_at = time.perf_counter()
                self.done.set()
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        assert self.inside.wait(10), "the holding write never started"

    def release(self):
        self.finish.set()
        self.thread.join(10)
        assert not self.thread.is_alive() and self.error is None, self.error


def _timed_write(database, *, seconds=postgres.WAIT_SECONDS):
    """A second write that notes when its own transaction began (its first statement) and when the call returned."""
    seen = {}

    def work(transaction):
        seen.setdefault("began", time.perf_counter())
        transaction.execute("SELECT 1")
        return "written"
    began = time.perf_counter()
    try:
        seen["result"] = database.write(work, seconds=seconds)
    except Failure as error:
        seen["failure"] = (error.code, error.kind)
    seen["took"] = time.perf_counter() - began
    return seen


def _no_turns(monkeypatch, database):
    """The deliberately wrong control: writes that do not take turns (the test-only switch)."""
    monkeypatch.setattr(database, "write_turns", False)


def _held_on_server(pg_stores, database):
    """How many advisory locks on this area's write-turn key PostgreSQL shows as granted, in any session."""
    unsigned = database._write_turn_key & 0xFFFFFFFFFFFFFFFF
    with pg_stores.cluster.admin(database._target.database) as admin:
        return admin.execute(
            "SELECT count(*) FROM pg_locks WHERE locktype='advisory' AND granted AND classid=%s AND objid=%s AND objsubid=1"
            " AND database=(SELECT oid FROM pg_database WHERE datname=current_database())",
            (unsigned >> 32, unsigned & 0xFFFFFFFF)).fetchone()[0]


def _another_session_writes(database, seconds=PROMPT):
    """A write from a second store instance for the same area, standing for another program: it has its own lock and session."""
    other = postgres.Postgres(database._target, database._shape, database._key)
    try:
        return _timed_write(other, seconds=seconds)
    finally:
        other.close()


# ------------------------------------------------------------------------------------------------------------------ FX-13 ---

@pytest.mark.parametrize("variant", ["fixed", "wrong: no turns"])
def test_fx13_two_writes_never_overlap_the_second_starts_after_the_first_commits(db, variant, monkeypatch):
    if variant != "fixed":
        _no_turns(monkeypatch, db)
    first = Holder(db)
    second = {}
    waiter = threading.Thread(target=lambda: second.update(_timed_write(db)), daemon=True)
    waiter.start()
    time.sleep(QUIET)
    overlapped = "began" in second
    first.release()
    waiter.join(10)
    print("FX-13", variant, "overlapped", overlapped, "second", {k: v for k, v in second.items() if k != "began"})
    if variant == "fixed":
        assert not overlapped and second["result"] == "written", "the second write waits for the first to end"
        assert second["began"] >= first.ended_at - 0.05, "its transaction starts only after the first has committed"
    else:
        assert overlapped, "the check catches two writes that run at once"


@pytest.mark.parametrize("variant", ["fixed", "wrong: one write turn for every area"])
def test_fx13_writes_to_other_areas_do_not_wait_for_a_matters_write(db, pg_stores, variant, monkeypatch):
    """D5-R1, FX-13+: the write turn is per area. While a matters write holds its turn, an accounts write and a records write
    proceed promptly."""
    others = {area: pg_stores.new(area, Key.new() if area != "records" else None) for area in ("accounts", "records")}
    if variant != "fixed":
        for other in others.values():
            monkeypatch.setattr(other, "_write_lock", db._write_lock)
    first = Holder(db)
    try:
        seen = {area: _timed_write(other, seconds=1) for area, other in others.items()}
    finally:
        first.release()
    print("FX-13+", variant, {area: (one.get("result") or one.get("failure"), round(one["took"], 3)) for area, one in seen.items()})
    prompt = all(one.get("result") == "written" and one["took"] < PROMPT for one in seen.values())
    if variant == "fixed":
        assert prompt, seen
    else:
        assert not prompt, "the check catches one write turn shared by every area"


# ------------------------------------------------------------------------------------------------------------------ FX-15 ---

class _Unbounded:
    """The deliberately wrong control: an in-process lock whose wait ignores the write's deadline."""

    def __init__(self, real):
        self.real = real

    def acquire(self, blocking=True, timeout=-1):
        return self.real.acquire(blocking)

    def release(self):
        self.real.release()

    def locked(self):
        return self.real.locked()


@pytest.mark.parametrize("variant", ["fixed", "wrong: the wait ignores the deadline"])
def test_fx15_waiting_for_the_write_turn_ends_at_the_writes_deadline_as_contention(db, variant, monkeypatch):
    if variant != "fixed":
        monkeypatch.setattr(db, "_write_lock", _Unbounded(db._write_lock))
    first = Holder(db)
    seen = {}
    waiter = threading.Thread(target=lambda: seen.update(_timed_write(db, seconds=0.5)), daemon=True)
    waiter.start()
    waiter.join(1.5)  # the harness's own bound: the holder is released after 1.5 s, so the unbounded control cannot hang the run
    timely = not waiter.is_alive()
    first.release()
    waiter.join(10)
    print("FX-15", variant, {k: v for k, v in seen.items() if k != "began"})
    if variant == "fixed":
        assert timely and seen.get("failure") == ("store.busy", "Contention") and "began" not in seen, seen
        assert 0.45 <= seen["took"] <= 0.5 + 0.15, "it ends within 0.15 s of its deadline (D5-R1)"
    else:
        assert not timely or seen["took"] > 0.5 + 0.15, "the check catches a wait past the deadline"


# ------------------------------------------------------------------------------------------------------------------ FX-16 ---

def _raises(error):
    def work(transaction):
        transaction.execute("SELECT 1")
        raise error
    return work


def _unlocked_inside(database):
    """Work that gives the turn up itself, so the write's own unlock finds nothing held."""
    def work(transaction):
        transaction.execute("SELECT 1")
        database._write_turn_conn.execute("SELECT pg_advisory_unlock(%s)", (database._write_turn_key,))
    return work


@pytest.mark.parametrize("ending, expected", [
    ("commit", None),
    ("refused inside the write", ("handover.refused", None)),
    ("duplicate key", ("store.write_failed", None)),
    ("three clashes", ("store.busy", "Contention")),
    ("unexpected error", "RuntimeError"),
    ("interrupted inside the work", "KeyboardInterrupt"),
    ("the unlock finds nothing held", ("store.write_failed", None)),
    ("wrong: the unlock skipped", None),
])
def test_fx16_the_write_turn_is_given_up_however_the_write_ends(db, pg_stores, ending, expected, monkeypatch):
    """D5-R1, FX-16: release is seen from another session (a second store instance) and on the server, not only in-process."""
    monkeypatch.setattr(db, "pause", lambda seconds: None)
    if ending.startswith("wrong"):
        monkeypatch.setattr(db, "_give_up_write_turn", lambda conn: None)
    works = {"commit": lambda transaction: transaction.execute("SELECT 1") and "written",
             "refused inside the write": _raises(Failure("handover.refused")),
             "duplicate key": _raises(psycopg.errors.UniqueViolation("forced")),
             "three clashes": _raises(psycopg.errors.SerializationFailure("forced")),
             "unexpected error": _raises(RuntimeError("forced")),
             "interrupted inside the work": _raises(KeyboardInterrupt()),
             "the unlock finds nothing held": _unlocked_inside(db),
             "wrong: the unlock skipped": lambda transaction: transaction.execute("SELECT 1") and "written"}
    outcome = None
    try:
        db.write(works[ending], seconds=2)
    except Failure as error:
        outcome = (error.code, error.kind)
    except RuntimeError:
        outcome = "RuntimeError"
    except KeyboardInterrupt:
        outcome = "KeyboardInterrupt"
    assert outcome == expected
    assert not db._write_lock.locked() and postgres.held_write_turns() == ()
    # In this process: the next write gets its turn at once, from another thread too.
    seen = {}
    other = threading.Thread(target=lambda: seen.update(_timed_write(db, seconds=1)))
    other.start()
    other.join(5)
    assert seen.get("result") == "written" and seen["took"] < PROMPT, (ending, seen)
    on_server = _held_on_server(pg_stores, db)
    elsewhere = _another_session_writes(db)
    print("FX-16", ending, "outcome", outcome, "held on the server", on_server,
          "another session", elsewhere.get("result") or elsewhere.get("failure"), round(elsewhere["took"], 3))
    if ending.startswith("wrong"):
        assert on_server > 0 and elsewhere.get("failure") == ("store.busy", "Contention"), \
            "the other-session check catches a turn never given up, which the in-process check above did not"
    else:
        assert on_server == 0, "PostgreSQL shows no write turn held"
        assert elsewhere.get("result") == "written" and elsewhere["took"] < PROMPT, elsewhere


def test_fx16_losing_the_write_turns_own_connection_gives_up_the_write_turn_and_the_next_write_reconnects(db, pg_stores):
    """Ending the session that holds the advisory lock (as a lost connection or a killed process does) frees the turn for a
    writer in another process. The holder's next write opens its turn connection again."""
    other = postgres.Postgres(db._target, db._shape, db._key)  # as another process: its own lock and connection
    try:
        first = Holder(db)
        blocked = {}
        waiter = threading.Thread(target=lambda: blocked.update(_timed_write(other, seconds=5)), daemon=True)
        waiter.start()
        time.sleep(QUIET)
        assert "began" not in blocked, "the other process waits while the turn is held"
        with pg_stores.cluster.admin(db._target.database) as admin:
            admin.execute("SELECT pg_terminate_backend(%s)", (db._write_turn_conn.info.backend_pid,))
        waiter.join(5)
        assert blocked.get("result") == "written" and blocked["took"] < 5, blocked
        first.finish.set()
        first.thread.join(10)
        # The holder cannot give up a turn whose connection is gone: it says the store's connection was lost.
        assert isinstance(first.error, Failure) and first.error.code == "store.write_failed", first.error
        assert not db._write_lock.locked() and db._write_turn_conn.closed
        assert _held_on_server(pg_stores, db) == 0
        assert _timed_write(db, seconds=2).get("result") == "written"
        assert _timed_write(other, seconds=2).get("result") == "written"
    finally:
        other.close()


# ------------------------------------------------------------------------------------------------------------- FX-17, 18 ---

class _Forgetful:
    """The deliberately wrong control for FX-17: a thread never remembers that it holds the write turn."""

    def __getattr__(self, name):
        return False

    def __setattr__(self, name, value):
        pass


@pytest.mark.parametrize("variant", ["fixed", "wrong: re-entry removed"])
def test_fx17_a_write_nested_in_another_on_the_same_thread_does_not_wait_for_itself(db, variant, monkeypatch):
    if variant != "fixed":
        monkeypatch.setattr(db, "_here", _Forgetful())

    def outer(transaction):
        transaction.execute("SELECT 1")
        return db.write(lambda inner: inner.execute("SELECT 2").fetchone()[0], seconds=0.5)
    began, outcome = time.perf_counter(), None
    # The wrong control asks for the area's write turn while holding it; the lock-order check would report that as a reverse
    # pair, so it is collected here, apart from the run's own list.
    with lock_order.watching():
        try:
            outcome = db.write(outer, seconds=2)
        except Failure as error:
            outcome = (error.code, error.kind)
    took = time.perf_counter() - began
    print("FX-17", variant, outcome, round(took, 3))
    if variant == "fixed":
        assert outcome == 2 and took < PROMPT
    else:
        assert outcome != 2 or took >= PROMPT, "the check catches a nested write that waits for its own turn"


@pytest.mark.parametrize("variant", ["fixed", "wrong: the reader takes the write turn"])
def test_fx18_readers_never_wait_for_the_write_turn(db, variant, monkeypatch):
    if variant != "fixed":
        real = db.reading

        @contextmanager
        def reading(*given, **named):
            with db._write_turn(postgres.clock.running_seconds() + 1.0), real(*given, **named) as one:
                yield one
        monkeypatch.setattr(db, "reading", reading)
    first = Holder(db)
    outcome = None
    try:
        began = time.perf_counter()
        try:
            with db.reading() as reading:
                outcome = reading.execute("SELECT 1").fetchone()[0]
        except Failure as error:
            outcome = (error.code, error.kind)
        took = time.perf_counter() - began
    finally:
        first.release()
    print("FX-18", variant, outcome, round(took, 3))
    if variant == "fixed":
        assert outcome == 1 and took < PROMPT
    else:
        assert outcome != 1 or took >= PROMPT, "the check catches a reader that waits for the write turn"


# ------------------------------------------------------------------------------------------------------------------ FX-14 ---

HOLDER = r"""
import json, sys
from nm.shared import postgres
from nm.shared.locking import Key
from tests.pg_rehearsal import SCHEMAS
given = json.loads(sys.stdin.readline())
database = postgres.Postgres(postgres.Target(**given["target"]), SCHEMAS[given["target"]["area"]], Key(bytes.fromhex(given["key"])))

def work(transaction):
    transaction.execute("SELECT 1")
    print("inside", flush=True)
    assert sys.stdin.readline().strip() == "finish"
    return "held"
print(database.write(work, seconds=20), flush=True)
database.close()
"""


def _holding_process(db):
    """Another OS process whose write holds the area's write turn until it is told to finish."""
    target = db._target
    given = {"target": {"port": target.port, "database": target.database, "area": target.area, "secret": target.secret},
             "key": db._key._secret.hex()}
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, (str(ROOT / "local"), str(ROOT), os.environ.get("PYTHONPATH"))))}
    process = subprocess.Popen([sys.executable, "-B", "-c", HOLDER], cwd=ROOT, env=env, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    process.stdin.write(json.dumps(given) + "\n")
    process.stdin.flush()
    first = []
    reader = threading.Thread(target=lambda: first.append(process.stdout.readline()), daemon=True)
    reader.start()
    reader.join(30)  # a child that blocks before it is inside fails the test rather than hanging the run
    if not first or first[0].strip() != "inside":
        process.kill()
        raise AssertionError(process.stderr.read())
    return process


@pytest.mark.parametrize("variant", ["fixed", "wrong: no turns", "wrong: in-process lock only"])
def test_fx14_a_write_in_another_process_waits_for_the_write_turn_and_readers_do_not(db, variant, monkeypatch):
    if variant == "wrong: no turns":
        _no_turns(monkeypatch, db)
    elif variant != "fixed":
        monkeypatch.setattr(db, "_take_write_turn", lambda end: (db._write_turn_conn, False))
        monkeypatch.setattr(db, "_give_up_write_turn", lambda conn: None)
    process = _holding_process(db)
    try:
        began = time.perf_counter()
        with db.reading() as reading:
            reading.execute("SELECT 1")
        read_took = time.perf_counter() - began
        short = _timed_write(db, seconds=0.5)
        second = {}
        waiter = threading.Thread(target=lambda: second.update(_timed_write(db, seconds=10)), daemon=True)
        waiter.start()
        time.sleep(QUIET)
        overlapped = "began" in second
        process.stdin.write("finish\n")
        process.stdin.flush()
        finished_at = time.perf_counter()
        waiter.join(10)
        out, err = process.communicate(timeout=20)
    finally:
        if process.poll() is None:
            process.kill()
    print("FX-14", variant, "read", round(read_took, 3), "short", {k: v for k, v in short.items() if k != "began"},
          "overlapped", overlapped)
    assert process.returncode == 0 and out.strip() == "held", err
    assert read_took < PROMPT, "a read in this process does not wait for the other process's turn"
    if variant == "fixed":
        assert short.get("failure") == ("store.busy", "Contention") and "began" not in short, short
        assert not overlapped and second.get("result") == "written" and second["began"] >= finished_at - 0.05, second
    else:
        assert overlapped, "the check catches a write that runs while another process holds the turn"


def test_fx14_a_holding_process_that_is_killed_frees_the_write_turn_for_the_others(db, pg_stores):
    """D5-R1, FX-14+: TerminateProcess on a process mid-hold ends its session, so its write turn is freed at once."""
    process = _holding_process(db)
    try:
        seen = {}
        waiter = threading.Thread(target=lambda: seen.update(_timed_write(db, seconds=5)), daemon=True)
        waiter.start()
        time.sleep(QUIET)
        assert "began" not in seen, "the write waits while the other process holds the turn"
        killed_at = time.perf_counter()
        process.kill()
        waiter.join(10)
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=20)
    print("FX-14+ killed holder: the waiting write", seen.get("result") or seen.get("failure"),
          "began", round(seen.get("began", 0) - killed_at, 3), "s after the kill")
    assert seen.get("result") == "written" and seen["began"] - killed_at < 5, seen
    assert _held_on_server(pg_stores, db) == 0


# ------------------------------------------------------------------------------------------------------------------ FX-24 ---

def test_fx24_wrong_control_an_exclusion_taken_inside_a_write_is_reported(db):
    """The lock-order check (tests/lock_order.py) reports a Windows exclusion asked for while a write turn is held."""
    lock_order.install()

    def work(transaction):
        transaction.execute("SELECT 1")
        with locking.issue_exclusion(Key.new(), "synthetic-account"):
            return "inside"
    with lock_order.watching() as seen:
        assert db.write(work, seconds=2) == "inside"
    print("FX-24 wrong control found", seen)
    assert [what for what, held, where in seen] == ["Windows exclusion asked while a write turn is held"]
    assert seen[0][1] == ("matters",) and "test_s32_write_turns.py" in seen[0][2]


# ------------------------------------------------------------------------------------------------------------- FX-26, 27 ---

def _sessions(pg_stores, database, role):
    with pg_stores.cluster.admin(database) as admin:
        return admin.execute("SELECT count(*) FROM pg_stat_activity WHERE datname=%s AND usename=%s",
                             (database, role)).fetchone()[0]


@pytest.mark.parametrize("variant", ["fixed", "wrong: reconnect after close"])
def test_fx26_closing_a_store_while_one_write_holds_and_one_waits(pg_stores, variant, monkeypatch):
    """D5-R1, FX-26: the waiter ends `store.write_failed`, the holder's outcome is told truthfully, nothing is opened after
    close, and no session of the store remains."""
    db = pg_stores.new("matters", Key.new())
    role, name, leaked = db._write_turn_conn.info.user, db._target.database, []
    if variant != "fixed":
        def close_as_before():  # V2b: closes the write-turn connection at once, without waiting for the holder
            with db._lock:
                db._closed = True
                db._write_turn_conn.close()
                while db._idle:
                    db._idle.pop().close()

        def reconnects(fresh):
            # D5-R2: the store now also ends its own write-turn session once it is closed, which tidied up the D5-R1 form of
            # this control (run p6r2a). The control therefore keeps the connection it opens after close outside the store.
            if db._write_turn_conn is None or db._write_turn_conn.closed:
                leaked.append(db._target.connect())
                return leaked[-1]
            return db._write_turn_conn
        monkeypatch.setattr(db, "close", close_as_before)
        monkeypatch.setattr(db, "_write_turn_connection", reconnects)
    first = Holder(db)
    seen = {}
    waiter = threading.Thread(target=lambda: seen.update(_timed_write(db, seconds=5)), daemon=True)
    waiter.start()
    time.sleep(QUIET)
    closer = threading.Thread(target=db.close, daemon=True)
    closer.start()
    time.sleep(QUIET)
    first.finish.set()
    first.thread.join(10)
    closer.join(10)
    waiter.join(10)
    time.sleep(0.3)
    left = _sessions(pg_stores, name, role)
    print("FX-26", variant, "holder", first.error or "committed", "waiter", seen.get("failure") or seen.get("result"),
          "sessions left", left)
    for one in leaked:
        one.close()
    if variant == "fixed":
        assert first.error is None, "the holder committed and is told so"
        assert seen.get("failure") == ("store.write_failed", None) and "began" not in seen, seen
        assert left == 0
    else:
        assert left > 0, "the session count catches a connection opened after close"


@pytest.mark.parametrize("variant", ["fixed", "wrong: no reconnect"])
def test_fx27_a_write_turn_session_dropped_while_idle_is_opened_again(db, pg_stores, variant, monkeypatch):
    if variant != "fixed":
        monkeypatch.setattr(db, "WRITE_TURN_CONNECTS", 1)
    assert _timed_write(db, seconds=2).get("result") == "written"
    with pg_stores.cluster.admin(db._target.database) as admin:
        admin.execute("SELECT pg_terminate_backend(%s)", (db._write_turn_conn.info.backend_pid,))
    time.sleep(0.2)
    seen = _timed_write(db, seconds=2)
    print("FX-27", variant, seen.get("result") or seen.get("failure"), round(seen["took"], 3))
    if variant == "fixed":
        assert seen.get("result") == "written" and seen["took"] < 2, seen
    else:
        assert seen.get("failure") == ("store.write_failed", None), "the check catches a write lost to a dropped session"


# ------------------------------------------------------------------------------------------------------------------ FX-21 ---

@pytest.mark.parametrize("variant", ["fixed", "wrong: every connection kept"])
def test_fx21_a_connection_is_kept_after_a_clean_rollback_and_never_in_any_other_state(db, pg_stores, variant, monkeypatch):
    if variant != "fixed":
        monkeypatch.setattr(db, "_reusable", lambda conn: True)

    def backend(transaction):
        return transaction.conn.info.backend_pid
    first = db.write(backend)
    with pytest.raises(Failure, match="handover.refused"):
        db.write(lambda transaction: (backend(transaction), (_ for _ in ()).throw(Failure("handover.refused"))))
    assert db.write(backend) == first, "a connection rolled back cleanly is reused, not opened again"

    def lost(transaction):
        with pg_stores.cluster.admin(db._target.database) as admin:
            admin.execute("SELECT pg_terminate_backend(%s)", (transaction.conn.info.backend_pid,))
        raise Failure("handover.refused")
    with pytest.raises(Failure):
        db.write(lost)
    kept_broken = any(conn.closed or conn.info.transaction_status != psycopg.pq.TransactionStatus.IDLE for conn in db._idle)
    print("FX-21", variant, "a broken connection kept for reuse:", kept_broken)
    if variant == "fixed":
        assert not kept_broken
        assert db.write(lambda transaction: transaction.execute("SELECT 1").fetchone()[0], seconds=2) == 1
    else:
        assert kept_broken, "the check catches a connection kept in a state other than open and idle"


# ------------------------------------------- the independent code review's challenges (D5-code-review.md; D5-R2 FX-29 to FX-33) ---
# Written by the reviewer against the D5-R1 candidate, where C1 to C4 failed; kept as written but for the names that D5-R2
# changed (N7) and C4's expected outcome, amended in FX-32 before the fix.

class _Row:
    def __init__(self, value):
        self.value = value

    def fetchone(self):
        return (self.value,)


class _GrantedThenTimedOut:
    """The write-turn connection, except that its blocking request is granted on the server and then reported as a lock
    timeout (55P03), as PostgreSQL does when lock_timeout fires just as the holder lets go. A session lock survives the error."""

    def __init__(self, real):
        self._real = real

    def execute(self, statement, *given):
        if "pg_try_advisory_lock" in statement:
            return _Row(False)  # someone else holds it, as far as this request can tell
        result = self._real.execute(statement, *given)
        if statement.startswith("SELECT pg_advisory_lock("):
            raise psycopg.errors.LockNotAvailable("forced: granted, then reported as a lock timeout")
        return result

    def __getattr__(self, name):
        return getattr(self._real, name)


def test_review_c1_a_lock_timeout_that_races_the_grant_leaves_no_write_turn_held(db, pg_stores, monkeypatch):
    wrapped = _GrantedThenTimedOut(db._write_turn_conn)
    outcome = None
    with monkeypatch.context() as patch:
        patch.setattr(db, "_write_turn_connection", lambda fresh: wrapped)
        try:
            db.write(lambda transaction: transaction.execute("SELECT 1"), seconds=1)
        except Failure as error:
            outcome = (error.code, error.kind)
    assert outcome == ("store.busy", "Contention")
    same_process = _timed_write(db, seconds=1)  # succeeds either way: the session lock stacks, which is why it goes unseen
    on_server = _held_on_server(pg_stores, db)
    elsewhere = _another_session_writes(db)
    print("review C1", same_process.get("result"), "held on the server", on_server,
          "another session", elsewhere.get("result") or elsewhere.get("failure"))
    assert on_server == 0 and elsewhere.get("result") == "written", "a wait that timed out must never leave the turn held"


def test_review_c2_a_write_turn_connection_that_cannot_be_reopened_ends_as_a_store_failure(db, monkeypatch):
    db._write_turn_conn.close()  # as a cancel, a failed give-up or an interrupt leaves it; a dropped session ends the same way

    def refused(self):
        raise psycopg.OperationalError("forced: the database system is starting up")
    outcome = None
    with monkeypatch.context() as patch:
        patch.setattr(postgres.Target, "connect", refused)
        try:
            db.write(lambda transaction: transaction.execute("SELECT 1"), seconds=1)
        except Failure as error:
            outcome = (error.code, error.kind)
        except psycopg.Error as error:  # the candidate as reviewed: the driver's own error leaves the store
            outcome = f"driver error escaped: {error!r}"
    assert not db._write_lock.locked()
    assert outcome == ("store.write_failed", None), outcome


def test_review_c2_a_store_whose_write_turn_connection_is_refused_at_opening_fails_as_the_store_and_keeps_nothing_open(db, monkeypatch):
    """FX-30's second half, and N4: the opening checks pass, then the connection for the write turn is refused."""
    opened = []
    real = postgres.Target.connect

    def counted(self):
        if len(opened) == 1:
            raise psycopg.OperationalError("forced: too many connections")
        opened.append(real(self))
        return opened[-1]
    with monkeypatch.context() as patch:
        patch.setattr(postgres.Target, "connect", counted)
        with pytest.raises(Failure) as raised:
            postgres.Postgres(db._target, db._shape, db._key)
    print("review C2 at opening", raised.value.code, "connections opened", len(opened), "left open",
          sum(not one.closed for one in opened))
    assert raised.value.code == "store.write_failed" and len(opened) == 1 and opened[0].closed


def test_review_c3_an_interrupt_just_after_the_turn_is_granted_leaves_nothing_held(db, pg_stores, monkeypatch):
    """Ctrl+C landing between the server's grant and the try that gives the turn up. The clock is read 1) as the write
    begins, 2) as the turn is asked for, 3) before the request to the server, 4) once it is granted, so the fourth reading
    stands for the interrupt."""
    real, calls = postgres.clock.running_seconds, {"n": 0}

    def ticking():
        calls["n"] += 1
        if calls["n"] == 4:
            raise KeyboardInterrupt
        return real()
    with monkeypatch.context() as patch:
        patch.setattr(postgres.clock, "running_seconds", ticking)
        with pytest.raises(KeyboardInterrupt):
            db.write(lambda transaction: transaction.execute("SELECT 1"), seconds=2)
    assert calls["n"] == 4
    assert not db._write_lock.locked() and postgres.held_write_turns() == () and not getattr(db._here, "write_turn", False)
    assert _held_on_server(pg_stores, db) == 0, "the session still holds the area's write turn"
    elsewhere = _another_session_writes(db)
    assert elsewhere.get("result") == "written", elsewhere


def test_review_c4_close_sends_no_cancel_when_no_write_waits_and_lets_no_driver_error_escape(pg_stores, monkeypatch):
    db = pg_stores.new("matters", Key.new())
    tried = []

    def unreachable(self, *, timeout=30.0):
        tried.append(timeout)
        raise psycopg.OperationalError("forced: cancellation failed, the server cannot be reached")
    escaped = None
    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "cancel_safe", unreachable)
        try:
            db.close()
        except (psycopg.Error, Failure) as error:  # the candidate as reviewed: a driver error
            escaped = error
    assert db._write_turn_conn.closed and not db._idle, "the clean-up still ran"
    assert escaped is None and tried == [], f"close() let an error escape: {escaped!r}, cancels tried {tried}"


def test_review_c4_a_cancel_that_cannot_be_sent_still_closes_everything_and_ends_as_the_stores_failure(db, pg_stores, monkeypatch):
    """FX-32 as amended: a write waits on the server for another program's write turn; close() cannot send its cancel."""
    waiting_store = postgres.Postgres(db._target, db._shape, db._key)  # stands for the second program
    first = Holder(db)
    tried, seen, raised = [], {}, None

    def unreachable(self, *, timeout=30.0):
        tried.append(timeout)
        raise psycopg.OperationalError("forced: cancellation failed, the server cannot be reached")
    try:
        waiter = threading.Thread(target=lambda: seen.update(_timed_write(waiting_store, seconds=1.5)), daemon=True)
        waiter.start()
        time.sleep(QUIET)
        assert waiting_store._write_turn_waiting, "the write is not yet waiting on the server"
        with monkeypatch.context() as patch:
            patch.setattr(psycopg.Connection, "cancel_safe", unreachable)
            try:
                waiting_store.close()
            except (psycopg.Error, Failure) as error:
                raised = error
        waiter.join(5)
    finally:
        first.release()
    print("review C4 with a waiter: cancels tried", len(tried), "close raised", repr(raised), "waiter",
          seen.get("failure") or seen.get("result"), round(seen.get("took", 0), 3))
    assert len(tried) == 1 and isinstance(raised, Failure) and raised.code == "store.write_failed"
    assert waiting_store._write_turn_conn.closed and not waiting_store._idle and not waiting_store._write_lock.locked()
    assert seen.get("failure") in (("store.write_failed", None), ("store.busy", "Contention")) and "began" not in seen, seen


def test_review_c5_closing_a_store_ends_a_wait_for_another_programs_write_turn(db, pg_stores):
    """FX-26 for a waiter blocked on the advisory lock: only close()'s cancel ends it before its deadline."""
    waiting_store = postgres.Postgres(db._target, db._shape, db._key)  # stands for the second program
    first = Holder(db)  # the first program holds the area's write turn
    try:
        seen = {}
        waiter = threading.Thread(target=lambda: seen.update(_timed_write(waiting_store, seconds=4)), daemon=True)
        waiter.start()
        time.sleep(QUIET)  # now blocked in pg_advisory_lock on waiting_store's own write-turn session
        began = time.perf_counter()
        waiting_store.close()
        closed_in = time.perf_counter() - began
        waiter.join(5)
    finally:
        first.release()
    print("review C5 waiter", seen.get("failure") or seen.get("result"), round(seen.get("took", 0), 3),
          "close took", round(closed_in, 3))
    assert seen.get("failure") == ("store.write_failed", None) and "began" not in seen, seen
    assert seen["took"] < 1.5 and closed_in < 1.5, "the cancel ends the wait well before the waiter's 4 s deadline"
