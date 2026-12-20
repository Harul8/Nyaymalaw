"""D5-R1, FX-24: the order in which NM takes its locks, checked while the tests run. Load it with `-p tests.lock_order`.

Pinned order: the product registry mutex, then an account mutex (both Windows exclusions), then the private-access lock, then
one area's PostgreSQL write turn, then the SQLite writer. While a write turn is held, no Windows exclusion, no private-access
lock and no other area's write turn is asked for, and no write turn is asked for while an SQLite write is held. A reverse pair
fails the run. Writes nested in a write to the same area are listed with their sites (expected none; any found is declared).
Programs started as separate processes are not watched.
"""
from __future__ import annotations

import sys
import threading
import time
import traceback
import types
from contextlib import contextmanager

#: Reverse pairs found: (what, locks held, where it was asked for).
found: list[tuple[str, tuple, str]] = []
#: Writes nested in a write to the same area: (area, where).
nested: list[tuple[str, str]] = []
#: The longest hold of each kind of exclusion, in seconds.
longest: dict[str, float] = {}
_collectors = [found]
_installed = False
_here = threading.local()
_guard = threading.Lock()


def _site() -> str:
    """Where NM asked: the innermost frame in NM's own code outside the lock code itself, else the innermost test frame."""
    frames = traceback.extract_stack()[:-3]
    skip = ("nm/shared/locking.py", "nm/shared/postgres.py", "nm/shared/database.py", "tests/lock_order.py")
    for want in ("/nm/", "/tests/"):
        for frame in reversed(frames):
            name = frame.filename.replace("\\", "/")
            if want in name and not name.endswith(skip) and "contextlib" not in name:
                return f"{name.rsplit(want, 1)[1] if want == '/nm/' else 'tests/' + name.rsplit('/tests/', 1)[1]}:{frame.lineno}"
    return "?"


def _report(what: str, held: tuple) -> None:
    with _guard:
        _collectors[-1].append((what, held, _site()))


@contextmanager
def watching():
    """Collects what is found inside the block apart from the run's own list: for the check's own wrong control."""
    mine: list = []
    _collectors.append(mine)
    try:
        yield mine
    finally:
        _collectors.remove(mine)


def _keep_longest(kind: str, began: float) -> None:
    with _guard:
        longest[kind] = max(longest.get(kind, 0.0), time.perf_counter() - began)


class _WatchedRLock:
    """The private-access lock, reporting a request made while a write turn is held by a thread that does not hold it yet."""

    def __init__(self, real):
        self._real = real
        self._owners: dict[int, int] = {}

    def acquire(self, blocking=True, timeout=-1):
        from nm.shared import postgres
        me = threading.get_ident()
        if not self._owners.get(me) and postgres.held_write_turns():
            _report("private-access lock asked while a write turn is held", postgres.held_write_turns())
        got = self._real.acquire(blocking, timeout)
        if got:
            self._owners[me] = self._owners.get(me, 0) + 1
        return got

    def release(self):
        me = threading.get_ident()
        self._owners[me] -= 1
        self._real.release()

    __enter__ = acquire

    def __exit__(self, *_):
        self.release()


def install() -> None:
    """Wraps each lock in place. Safe to call more than once."""
    global _installed
    if _installed:
        return
    _installed = True
    from nm.front_door import private_access
    from nm.shared import database, locking, postgres

    real_exclusion = locking.issue_exclusion_for_ref

    @contextmanager
    def exclusion(reference):
        if postgres.held_write_turns():
            _report("Windows exclusion asked while a write turn is held", postgres.held_write_turns())
        with real_exclusion(reference):
            began = time.perf_counter()
            try:
                yield
            finally:
                _keep_longest("Windows exclusion", began)
    locking.issue_exclusion_for_ref = exclusion
    for name, module in list(sys.modules.items()):
        if name.startswith("nm.") and getattr(module, "issue_exclusion_for_ref", None) is real_exclusion:
            module.issue_exclusion_for_ref = exclusion

    real_turn = postgres.Postgres._write_turn

    @contextmanager
    def write_turn(self, end):
        if self.write_turns:
            if getattr(self._here, "write_turn", False):
                with _guard:
                    nested.append((self._target.area, _site()))
            else:
                if postgres.held_write_turns():
                    # D5-R2 (review N6f): the same area held through a second store instance is reported too, since it would
                    # wait for itself until its deadline.
                    _report("write turn asked while another write turn is held", (*postgres.held_write_turns(), self._target.area))
                if getattr(_here, "sqlite", 0):
                    _report("write turn asked while an SQLite write is held", (self._target.area,))
        with real_turn(self, end):
            began = time.perf_counter()  # D5-R2 (review N6e): a hold starts once the write turn is taken, not while waiting
            try:
                yield
            finally:
                _keep_longest(f"{self._target.area} write turn", began)
    postgres.Postgres._write_turn = write_turn

    real_sqlite = database.Database.write

    def sqlite_write(self, *named, **more):
        _here.sqlite = getattr(_here, "sqlite", 0) + 1
        try:
            return real_sqlite(self, *named, **more)
        finally:
            _here.sqlite -= 1
    database.Database.write = sqlite_write

    watched = types.SimpleNamespace(**vars(private_access.threading))
    watched.RLock = lambda: _WatchedRLock(threading.RLock())
    private_access.threading = watched


def pytest_collection_finish(session):
    install()


def pytest_terminal_summary(terminalreporter):
    write = terminalreporter.write_line
    write(f"FX-24 lock order: {len(found)} reverse pairs; {len(nested)} same-area nested writes; longest holds (s) "
          + ", ".join(f"{kind} {seconds:.3f}" for kind, seconds in sorted(longest.items())))
    for what, held, where in sorted(set(found)):
        write(f"FX-24 reverse pair: {what}: held {held} at {where}")
    for area, where in sorted(set(nested)):
        write(f"FX-24 nested write: {area} at {where}")


def pytest_sessionfinish(session, exitstatus):
    if found:
        session.exitstatus = 1
