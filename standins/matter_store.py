"""The matter store's stand-in: the same cards and the same refusals, held in memory, and it fails when it is told to.

It is the matter store's own code on a database that is never written to the disk, so the two cannot drift apart. A test runs every
card's tests on both.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from nm.matter_store.shape import SHAPE
from nm.matter_store.store import MatterStore
from nm.shared.database import InMemory
from nm.shared.failures import Failure
from nm.shared.locking import Key


class FailsWhenTold(InMemory):
    next_failures: list[str]

    def __init__(self, key: Key):
        self.next_failures = []
        super().__init__(SHAPE, key=key)

    @contextmanager
    def _transaction(self, begin: str) -> Iterator:
        if self.next_failures:
            raise Failure(self.next_failures.pop(0))
        with super()._transaction(begin) as db:
            yield db


def make(*failures: str, key=None, positions=None) -> MatterStore:
    """A store in memory. Each code named is what one of the next calls fails with, in order."""
    key = key or Key.new()
    database = FailsWhenTold(key)
    database.next_failures.extend(failures)
    return MatterStore(database, key, positions=positions)
