"""Test-only contention recorder for the S32 rehearsal (F-REH1). Not product code.

Counts, per matter-store operation, the serialization conflicts (40001/40P01) the PostgreSQL write retried and the writes that
ran out of tries. Since owner decision D5 NM's writes take turns, so contention shows as writes that queued for their write
turn. Amended after independent review (D5-R1, FX-19): the guards use the store's own counters (`write_turn_counts`); each
write's task is named before its write begins; a write whose wait for its write turn ran out is counted apart from one whose
tries ran out; the sends that queued are counted exactly; the peak number of PostgreSQL sessions is sampled. It wraps;
it changes no result.
"""
from __future__ import annotations

import collections
import functools
import statistics
import threading
import time
from contextlib import contextmanager

import pytest

from nm.matter_store import shared as store_shared
from nm.shared import postgres
from nm.shared.failures import Failure


class _WatchedLock:
    """The store's in-process write lock, noting on the asking thread when the turn was taken and it had to queue."""

    def __init__(self, real, here):
        self._real, self._here = real, here

    def acquire(self, blocking=True, timeout=-1):
        got = self._real.acquire(blocking, timeout)
        if not blocking and not got:
            self._here.queued = True
        return got

    def release(self):
        self._real.release()

    def locked(self):
        return self._real.locked()


class Recorder:
    def __init__(self):
        self.lock = threading.Lock()
        self.here = threading.local()
        self.conflicts = collections.Counter()
        self.exhausted = collections.Counter()
        self.wait_ran_out = collections.Counter()
        self.write_failed = collections.Counter()
        self.stores: list = []
        self.sends, self.sends_queued, self.in_store, self.in_store_peak = 0, 0, 0, 0
        self.waits, self.holds = [], []
        self.sessions_peak, self.max_connections = None, None

    def task(self) -> str:
        return getattr(self.here, "task", "?")

    def write_turns(self) -> dict:
        total = {"writes": 0, "queued": 0, "deepest": 0, "ran_out": 0, "nested": 0, "reconnects": 0, "wait_max": 0.0,
                 "hold_max": 0.0}
        for store in self.stores:
            for name, value in store.write_turn_counts.items():
                total[name] = max(total[name], value) if name in ("deepest", "wait_max", "hold_max") else total[name] + value
        return {**total, "wait_max": round(total["wait_max"], 4), "hold_max": round(total["hold_max"], 4),
                "marginal": total["wait_max"] > postgres.WAIT_SECONDS / 2}

    def summary(self) -> dict:
        with self.lock:
            return {"conflicts": dict(self.conflicts), "exhausted": dict(self.exhausted),
                    "write_turn_wait_ran_out": dict(self.wait_ran_out), "write_failed": dict(self.write_failed),
                    "conflicts_total": sum(self.conflicts.values()),
                    "write_turns": self.write_turns(),
                    "sends": {"writes": self.sends, "queued": self.sends_queued, "in_store_at_once": self.in_store_peak},
                    "measured": {"wait_max": round(max(self.waits, default=0), 4), "hold_max": round(max(self.holds, default=0), 4),
                                 "hold_median": round(statistics.median(self.holds), 4) if self.holds else 0},
                    "sessions": {"peak": self.sessions_peak, "max_connections": self.max_connections}}

    @contextmanager
    def sampling_sessions(self, cluster, database):
        """Samples the number of PostgreSQL sessions on the test database every 50 ms while the block runs."""
        stop = threading.Event()
        with cluster.admin(database) as admin:
            self.max_connections = int(admin.execute("SHOW max_connections").fetchone()[0])

            def sample():
                peak = 0
                while not stop.is_set():
                    peak = max(peak, admin.execute("SELECT count(*) FROM pg_stat_activity WHERE datname=%s",
                                                   (database,)).fetchone()[0])
                    stop.wait(0.05)
                self.sessions_peak = peak
            sampler = threading.Thread(target=sample, daemon=True)
            sampler.start()
            try:
                yield
            finally:
                stop.set()
                sampler.join(5)


class _Counting(dict):
    def __init__(self, values, recorder):
        super().__init__(values)
        self._recorder = recorder

    def __setitem__(self, key, value):
        with self._recorder.lock:
            self._recorder.conflicts[f"{self._recorder.task()} {key}"] += 1
        super().__setitem__(key, value)


@pytest.fixture
def contention(monkeypatch):
    recorder = Recorder()
    original_writes = store_shared.Shared._writes
    original_write = postgres.Postgres.write
    original_turn = postgres.Postgres._write_turn
    original_ran_out = postgres.Postgres._ran_out

    def _writes(self, card, task, work):
        name = f"{card.number} {task}"

        def named(db, **given):
            # Stays set on this thread through the commit, until the next write names its own task.
            recorder.here.task = name
            return work(db, **given)
        provided = original_writes(self, card, task, named)

        def call(**given):
            recorder.here.task = name  # named before its write begins, so a write-turn wait that runs out is charged to it
            if task != "send":
                return provided(**given)
            with recorder.lock:
                recorder.in_store += 1
                recorder.in_store_peak = max(recorder.in_store_peak, recorder.in_store)
            try:
                return provided(**given)
            finally:
                with recorder.lock:
                    recorder.in_store -= 1
        return functools.update_wrapper(call, provided)

    def write(self, work, **given):
        if not isinstance(self.retries, _Counting):
            with recorder.lock:  # several threads may make a store's first write at once
                if not isinstance(self.retries, _Counting):
                    self._write_lock = _WatchedLock(self._write_lock, recorder.here)
                    recorder.stores.append(self)
                    self.retries = _Counting(self.retries, recorder)
        recorder.here.ran_out = False
        try:
            return original_write(self, work, **given)
        except Failure as error:
            if error.code == "store.busy":
                counter = recorder.wait_ran_out if recorder.here.ran_out else recorder.exhausted
            else:
                counter = recorder.write_failed if error.code == "store.write_failed" else None
            if counter is not None:
                with recorder.lock:
                    counter[recorder.task()] += 1
            raise

    def _ran_out(self):
        recorder.here.ran_out = True
        return original_ran_out(self)

    @contextmanager
    def _write_turn(self, end):
        if not self.write_turns or getattr(self._here, "write_turn", False):  # off, or nested: already inside its turn
            with original_turn(self, end):
                yield
            return
        recorder.here.queued = False
        began = time.perf_counter()
        with original_turn(self, end):
            got = time.perf_counter()
            if recorder.task().endswith(" send"):
                with recorder.lock:
                    recorder.sends += 1
                    recorder.sends_queued += bool(getattr(recorder.here, "queued", False))
            try:
                yield
            finally:
                with recorder.lock:
                    recorder.waits.append(got - began)
                    recorder.holds.append(time.perf_counter() - got)

    monkeypatch.setattr(store_shared.Shared, "_writes", _writes)
    monkeypatch.setattr(postgres.Postgres, "_write_turn", _write_turn)
    monkeypatch.setattr(postgres.Postgres, "_ran_out", _ran_out)
    monkeypatch.setattr(postgres.Postgres, "write", write)
    return recorder
