"""The card the turn runner provides (docs/03_design/part-06-turn-runner.md, section 3)."""
from __future__ import annotations

from nm.matter_store.cards import ALWAYS
from nm.shared.cards import Card, Task, identifier, one_of, required, step_name, whole_number

H49 = Card(
    "H49", "May I go on?", "turn runner", "the engine, before each step",
    "One check before each step: Stop, the safety stops, and the worker's hold.",
    # The stops on time and on rounds, and giving up a step that always fails, come with S6; papers with S35.
    {"may_i_go_on": Task("Renews the worker's hold, and compares what the turn has used with the safety stops.", takes={
        "account": required(identifier("user"), "the account"),
        "turn": required(identifier("turn"), "the turn"),
        "hold": required(whole_number(1), "the number of the worker's claim on the turn"),
        "step": required(step_name(), "the step about to start"),
    }, gives={"answer": required(one_of("go on", "stopped", "paused"), "whether the step may start")})},
    failures=ALWAYS, side_effects="The hold is renewed. A turn that has reached a stop is paused", bound=1)
