"""Which turn runs next, and running it (docs/03_design/part-06-turn-runner.md, sections 2 and 4)."""
from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from types import SimpleNamespace
from typing import Any

from nm import records
from nm.engine.cards import H15
from nm.turn_runner.go_on import HOLD_SECONDS
from nm.turn_runner.loop import TURNS_AT_ONCE, Work

#: Starting values, from part 6, section 6.
PLACES_FOR_ONE_ACCOUNT = 2
RENEW_EVERY_SECONDS = 30.0
#: How long one look for work waits for some to come. The store looks every half second meanwhile, so a turn starts at once.
WAIT_FOR_WORK_SECONDS = 25


class Runner:
    """Takes the waiting turns in their order, and runs the engine for each. `store` is the matter store as its cards give it."""

    def __init__(self, store: SimpleNamespace, engine: Any, *, places_for_one: int = PLACES_FOR_ONE_ACCOUNT, hold_seconds: int = HOLD_SECONDS,
                 renew_every: float = RENEW_EVERY_SECONDS, wait: int = WAIT_FOR_WORK_SECONDS, places: int = TURNS_AT_ONCE,
                 before_work=None):
        self._store, self._run_turn = store, H15.uses("run_turn", engine.run_turn)
        self._places_for_one, self._hold_seconds, self._renew_every, self._wait = places_for_one, hold_seconds, renew_every, wait
        self._places = places
        self._before_work = before_work

    def next_work(self) -> Work | None:
        """Take the next eligible account's oldest matter under P5's durable rotation."""
        fields = {"worker": records.run(), "seconds": self._hold_seconds, "places_for_one": self._places_for_one, "places": self._places}
        one = self._store.claim_next(**fields).get("selected")
        if one is None and self._wait:
            self._store.waiting(wait=self._wait)
            one = self._store.claim_next(**fields).get("selected")
        if one is None:
            return None
        abandon = partial(self._store.set, account=one["account"], turn=one["turn"], hold=one["hold"], state="waiting")
        return Work("turn", partial(self._run, one["account"], one["matter"], one["turn"], one["hold"]), abandon)

    def _run(self, account: str, matter: str, turn: str, hold: int) -> None:
        about = {"account": account, "turn": turn, "hold": hold}
        # Stop or a new worker may have won after the claim, before this thread
        # started. Do not even enter the engine under the stale claim.
        if self._store.renew(**about, seconds=self._hold_seconds)["held"] != "yes":
            return
        with self._renewing(about):
            with records.step("H15 run_turn", part="turn runner", bound=round(H15.bound), belongs_to=turn, account=account, matter=matter) as one:
                try:
                    if self._before_work:
                        self._before_work(account, turn, hold)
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
