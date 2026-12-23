"""The card the engine provides (docs/03_design/part-07-engine.md, section 3), and what the lead hands in."""
from __future__ import annotations

from nm.matter_store.cards import CHECKED_PROJECTION, FORMS
from nm.shared.cards import Card, Task, identifier, label, one_of, optional, required, whole_number, words

H15 = Card(
    "H15", "Run the turn", "engine", "turn runner",
    "Do the matter's work for this turn: understand, research, ask and answer.",
    {"run_turn": Task("Runs the lead's rounds, and saves the reply.", takes={
        "account": required(identifier("user"), "the account"),
        "matter": required(identifier("matter"), "the matter"),
        "turn": required(identifier("turn"), "the turn"),
        "hold": required(whole_number(1), "the number of the worker's claim on the turn"),
    }, gives={
        "saved": required(one_of("yes", "no"), "no, if the turn was stopped or paused, or the worker no longer holds it"),
        "entry": optional(label("M"), "the reply's label"),
    })},
    # Any code from the steps it runs; these are its own.
    failures=("model.output_did_not_fit",), side_effects="Its steps and the reply are saved", bound=3600)

#: What the lead hands in. The drafts, the disputes, the last days and the rest of the card join it with the slices that use them.
HAND_IN = {
    "reply": required(words(), "Your reply to the advocate, in your own words."),
    "form": required(one_of(*FORMS), "What kind of reply it is."),
    "name": optional(words(), "With your first reply in a matter: a few words the advocate will know the matter by. Otherwise null."),
    "reopens": optional(label("M"), "Question form only: the label alone of NM's earlier answered question whose premise a genuinely new message conflicts with; none in any other form, including when revising earlier advice."),
    "conflict": optional(label("M"), "Question form only, with reopens: the label alone of the later advocate message creating the conflict, also cited in the question itself; none in any other form."),
    "projection": CHECKED_PROJECTION,
}
