"""Which turn runs next, and running it (docs/03_design/part-06-turn-runner.md, sections 2 and 4)."""
from __future__ import annotations

import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from types import SimpleNamespace
from typing import Any

from nm import records
from nm.engine.cards import H15
from nm.turn_runner.go_on import HOLD_SECONDS
from nm.turn_runner.loop import Work

#: Starting values, from part 6, section 6.
PLACES_FOR_ONE_ACCOUNT = 2
RENEW_EVERY_SECONDS = 30.0
#: How long one look for work waits for some to come. The store looks every half second meanwhile, so a turn starts at once.
WAIT_FOR_WORK_SECONDS = 25


class Runner:
    """Takes the waiting turns in their order, and runs the engine for each. `store` is the matter store as its cards give it."""

    def __init__(self, store: SimpleNamespace, engine: Any, *, places_for_one: int = PLACES_FOR_ONE_ACCOUNT, hold_seconds: int = HOLD_SECONDS,
                 renew_every: float = RENEW_EVERY_SECONDS, wait: int = WAIT_FOR_WORK_SECONDS):
        self._store, self._run_turn = store, H15.uses("run_turn", engine.run_turn)
        self._places_for_one, self._hold_seconds, self._renew_every, self._wait = places_for_one, hold_seconds, renew_every, wait

    def next_work(self) -> Work | None:
        """The turn that has waited longest, among accounts that hold fewer than their places (AD-20). It is claimed before it is given."""
        under_way = self._store.running()["turns"]
        for one in under_way:
            if one["run_out"] == "yes":
                # Its worker is gone: a crash, or a computer that slept. The turn goes back to its place in line.
                self._store.set(account=one["account"], turn=one["turn"], hold=one["hold"], state="waiting")
        held = Counter(one["account"] for one in under_way if one["run_out"] == "no")
        for one in self._store.waiting(wait=self._wait)["turns"]:
            if held[one["account"]] < self._places_for_one:
                claimed = self._store.claim(account=one["account"], turn=one["turn"], worker=records.run(), seconds=self._hold_seconds)
                if claimed["got"] == "claimed":
                    return Work("turn", partial(self._run, one["account"], one["matter"], one["turn"], claimed["hold"]))
        return None

    def _run(self, account: str, matter: str, turn: str, hold: int) -> None:
        about = {"account": account, "turn": turn, "hold": hold}
        with self._renewing(about):
            with records.step("H15 run_turn", part="turn runner", bound=round(H15.bound), belongs_to=turn, account=account, matter=matter) as one:
                try:
                    self._run_turn(**about, matter=matter)
                except Exception as error:
                    # Whatever stopped it, the turn pauses with a code. What was saved is kept, and the advocate is told why.
                    self._store.set(**about, state="paused", code=one.fails(error).code)

    @contextmanager
    def _renewing(self, about: dict[str, Any]) -> Iterator[None]:
        """Keeps the worker's hold on the turn while a long call runs."""
        over = threading.Event()

        def renew() -> None:
            while not over.wait(self._renew_every):
                try:
                    self._store.renew(**about, seconds=self._hold_seconds)
                except Exception as error:
                    # The store may be busy for a moment. The hold outlasts several tries.
                    records.record_failure(error, part="turn runner", belongs_to=about["turn"])

        keeper = threading.Thread(target=renew, name="hold", daemon=True)
        keeper.start()
        try:
            yield
        finally:
            over.set()
            keeper.join()
