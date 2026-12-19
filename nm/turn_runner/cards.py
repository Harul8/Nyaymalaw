"""The card the turn runner provides (docs/03_design/part-06-turn-runner.md, section 3)."""
from __future__ import annotations

from nm.matter_store.cards import H82, ALWAYS, TURN_COMMAND, TURN_COMMAND_RESULT, BOUND_VIEW_FIELDS
from nm.shared.cards import Card, Task, identifier, one_of, required, step_name, whole_number

H6 = Card(
    "H6", "Control a turn", "turn runner", "front door",
    "Apply an explicit control against the observed current position.",
    {"control": Task("Commit the scoped control through P5.", {**TURN_COMMAND, **BOUND_VIEW_FIELDS}, TURN_COMMAND_RESULT)},
    failures=ALWAYS, side_effects="The turn is fenced or requeued", bound=1)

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

H69=Card("H69","Changed-law comparison","turn runner","front door",
    "Join one minimum comparison for the current verified edition and owned scope.",
    {"compare_on_open":H82.tasks["plan_standing"]},failures=ALWAYS,
    side_effects="At most one joined comparison in the ordinary work queue",bound=1)
