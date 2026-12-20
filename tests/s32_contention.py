"""Test-only contention recorder for the S32 rehearsal (F-REH1). Not product code.

Counts, per matter-store operation, the serialization conflicts (40001/40P01) the PostgreSQL write retried and the writes that
ran out of tries, so that a passing burst can show contention actually happened. It wraps; it changes no result.
"""
from __future__ import annotations

import collections
import threading

import pytest

from nm.matter_store import shared as store_shared
from nm.shared import postgres
from nm.shared.failures import Failure


class Recorder:
    def __init__(self):
        self.lock = threading.Lock()
        self.here = threading.local()
        self.conflicts = collections.Counter()
        self.exhausted = collections.Counter()
        self.write_failed = collections.Counter()

    def task(self) -> str:
        return getattr(self.here, "task", "?")

    def summary(self) -> dict:
        with self.lock:
            return {"conflicts": dict(self.conflicts), "exhausted": dict(self.exhausted), "write_failed": dict(self.write_failed),
                    "conflicts_total": sum(self.conflicts.values())}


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

    def _writes(self, card, task, work):
        def named(db, **given):
            # Stays set on this thread through the commit, until the next write names its own task.
            recorder.here.task = f"{card.number} {task}"
            return work(db, **given)
        return original_writes(self, card, task, named)

    def write(self, work, **given):
        if not isinstance(self.retries, _Counting):
            self.retries = _Counting(self.retries, recorder)
        try:
            return original_write(self, work, **given)
        except Failure as error:
            counter = recorder.exhausted if error.code == "store.busy" else recorder.write_failed if error.code == "store.write_failed" else None
            if counter is not None:
                with recorder.lock:
                    counter[recorder.task()] += 1
            raise

    monkeypatch.setattr(store_shared.Shared, "_writes", _writes)
    monkeypatch.setattr(postgres.Postgres, "write", write)
    return recorder
