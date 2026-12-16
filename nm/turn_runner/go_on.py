"""H49, the question before each step (docs/03_design/part-06-turn-runner.md, sections 2 and 6). No model is ever told of the stops (AD-8)."""
from __future__ import annotations

from types import SimpleNamespace

from nm.turn_runner.cards import H49

#: How long the worker's hold on a turn lasts, unless it is renewed.
HOLD_SECONDS = 120
#: Since the last Continue. The cost is in millionths of a US dollar, and is this low only while NM is first tried (docs/04_build_plan.md, S34).
CALLS, COST = 300, 1_000_000


class GoOn:
    """`store` is the matter store as its cards give it."""

    def __init__(self, store: SimpleNamespace, *, calls: int = CALLS, cost: int = COST):
        self._store, self._calls, self._cost = store, calls, cost
        self.may_i_go_on = H49.provides("may_i_go_on", self._may_i_go_on)

    def _may_i_go_on(self, *, account: str, turn: str, hold: int, step: str) -> dict[str, str]:
        about = {"account": account, "turn": turn, "hold": hold}
        used = self._store.renew(**about, seconds=HOLD_SECONDS)
        if used["held"] == "no":
            return {"answer": "stopped"}
        if used["calls"] < self._calls and used["cost"] < self._cost:
            return {"answer": "go on"}
        paused = self._store.set(**about, state="paused", code="turn.safety_stop")
        return {"answer": "paused" if paused["done"] == "yes" else "stopped"}
