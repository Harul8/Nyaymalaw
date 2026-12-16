"""What a program is doing now, so that a planned stop cuts nothing off (docs/03_design/part-06-turn-runner.md, section 4).

Taken from the archive (DR-019): `Archived/nm/app/activity.py`. It counts kinds of work: never whose, and never what. Left behind: the
timer that switched a rented server off, and the waiting by looking again ten times a second.
"""
from __future__ import annotations

import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager


class WorkInHand:
    def __init__(self):
        self._changed = threading.Condition()
        self._held: Counter[str] = Counter()

    @contextmanager
    def doing(self, kind: str) -> Iterator[None]:
        """Holds one piece of work for the length of the block, however the block ends."""
        with self._changed:
            self._held[kind] += 1
        try:
            yield
        finally:
            with self._changed:
                self._held[kind] -= 1
                self._changed.notify_all()

    def counts(self) -> dict[str, int]:
        with self._changed:
            return {kind: count for kind, count in self._held.items() if count}

    def wait_until_done(self, seconds: float) -> dict[str, int]:
        """Waits for the work in hand to end, up to this long. Gives what was still going on: nothing, for a clean stop."""
        with self._changed:
            self._changed.wait_for(lambda: not any(self._held.values()), timeout=seconds)
        return self.counts()


def in_words(counts: dict[str, int]) -> str:
    return ", ".join(f"{count} {kind}{'' if count == 1 else 's'}" for kind, count in counts.items()) or "nothing"
