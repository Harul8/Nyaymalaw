"""The worker's loop: it looks for work, starts it while there is a place, and stops in an orderly way
(docs/03_design/part-06-turn-runner.md, sections 4 and 6)."""
from __future__ import annotations

import threading
from collections.abc import Callable
from typing import NamedTuple

from nm.records import WATCH_SECONDS, record_failure
from nm.shared import clock
from nm.turn_runner.work_in_hand import WorkInHand, in_words

#: Starting values, from part 6, section 6.
LOOK_EVERY_SECONDS = 1.0
TURNS_AT_ONCE = 4
#: The later readings of what advocates have already (CR-17), beside those turns: none of them takes a place that an advocate waits for.
READINGS_AT_ONCE = 2
WAIT_FOR_CALLS_SECONDS = 600.0


class Work(NamedTuple):
    kind: str
    do: Callable[[], None]
    abandon: Callable[[], object] | None = None


class Loop:
    """`next_work` gives the next piece of work, already claimed so that no other worker takes it, or None."""

    def __init__(self, next_work: Callable[[], Work | None], *, say: Callable[[str], None], places: int = TURNS_AT_ONCE + READINGS_AT_ONCE,
                 look_every: float = LOOK_EVERY_SECONDS, wait_for_calls: float = WAIT_FOR_CALLS_SECONDS,
                 watch: Callable[[], None] | None = None):
        self._next_work, self._say = next_work, say
        self._look_every, self._wait_for_calls = look_every, wait_for_calls
        self._places = threading.Semaphore(places)
        self.in_hand = WorkInHand()
        #: Set when a place comes free, so that waiting work starts at once.
        self._look_again = threading.Event()
        self._watch = watch

    def run(self, stopping: threading.Event) -> dict[str, int]:
        """Works until it is asked to stop. Gives what had to be left: nothing, for a clean stop."""
        next_watch = clock.running_seconds()
        while not stopping.is_set():
            if self._watch is not None and clock.running_seconds() >= next_watch:
                try:
                    self._watch()
                except Exception as error:
                    record_failure(error, part="turn runner")
                next_watch = clock.running_seconds() + WATCH_SECONDS
            self._look_again.clear()
            if not self._start_one(stopping):
                self._look_again.wait(self._look_every)
        in_hand = self.in_hand.counts()
        self._say(f"stopping: no new work starts; waiting for {in_words(in_hand)}")
        left = self.in_hand.wait_until_done(self._wait_for_calls)
        self._say(f"stopped with {in_words(left)} cut off" if left else "stopped")
        return left

    def wake(self) -> None:
        """Look now, without waiting for the next second."""
        self._look_again.set()

    def _start_one(self, stopping: threading.Event) -> bool:
        if not self._places.acquire(blocking=False):
            return False
        started = False
        try:
            work = self._next_work()
            if work is not None:
                if stopping.is_set():
                    # Acquiring work can wait. The shutdown won while the
                    # queue lookup was in progress; return any claimed lease.
                    if work.abandon:
                        work.abandon()
                    return False
                self.in_hand.begin(work.kind)
                try:
                    threading.Thread(target=self._do, args=(work,), name=work.kind, daemon=True).start()
                except Exception:
                    self.in_hand.end(work.kind)
                    if work.abandon:
                        work.abandon()
                    raise
                started = True
        except Exception as error:
            # The store may be busy for a moment. It is recorded, and the loop looks again at its usual time.
            record_failure(error, part="turn runner")
        finally:
            if not started:
                self._places.release()
        return started

    def _do(self, work: Work) -> None:
        try:
            work.do()
        except Exception as error:
            record_failure(error, part="turn runner")
        finally:
            self.in_hand.end(work.kind)
            self._places.release()
            self.wake()
