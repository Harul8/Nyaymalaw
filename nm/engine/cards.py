"""The cards the engine provides (docs/03_design/part-07-engine.md, section 3), and what the lead hands in."""
from __future__ import annotations

from typing import Any

from nm.authority_sources.cards import H19
from nm.matter_store.cards import CHECKED_PROJECTION, FORMS, QUESTIONS
from nm.shared.cards import Card, Task, group, identifier, label, many, one_of, optional, required, whole_number, words
from nm.shared.projection import LINES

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

_SEARCH = H19.tasks["search"]


def _listed(what: str) -> dict[str, Any]:
    """One line of the reader's list: what it is, and what to look for in the library on it."""
    return {"what": required(words(), what),
            "looking_for": optional(words(), "What to look for in the library: a rule, as a court would state it, or a question. Null only where the messages and "
                                             "papers settle it alone.")}


H96 = Card(
    "H96", "What the answer needs", "engine", "the independent reader, as a tool",
    "Write down what the answer needs, as you work it out from the messages and the papers alone. NM looks for all of it in the held library at once. What it finds "
    "comes with its words, but for what the lead had already: of that you are given the label, and whether the response rests on it.",
    {"look_for": Task("Sends the reader's whole list to the library in one request, and gives back what it brought.", takes={
        "account": required(identifier("user"), "the account"),
        "matter": required(identifier("matter"), "the matter"),
        "needs": required(many(group(**_listed("in a few words, what it is"))),
                          "Each thing that a sound answer to what was asked has to settle on the facts of this matter, such as what must be proved, the provision with its "
                          "exceptions, the law in force on the date that matters, and how the courts have read it. Leave out what this work does not need."),
        "against": optional(group(**_listed("the point, as the other side would put it")), "The strongest point against the client. Null where there is none."),
        "last_days": optional(many(group(**_listed("what must be done in time, and the day that its time runs from"))),
                              "Each thing that can come too late. Null where nothing can."),
        "states": _SEARCH.takes["states"],
        "has": optional(many(label("P", "J")), "code's own: the passages that the lead has had in full"),
    }, gives={"found": optional(group(**_SEARCH.gives), "what the library brought, a page for each thing; nothing where nothing was to be looked for in it")})},
    failures=H19.failures, side_effects="Labels given out are recorded (H23)", bound=H19.bound)

#: CR-01: what the advocate's message is, which the lead judges from the whole conversation. Until it takes something for legal work, a
#: natural answer goes out as it is (CR-02), and NM's work on a matter does not begin. Every other kind is legal work.
NOT_LEGAL_WORK = ("not legal", "cannot tell if legal")
KINDS = (*NOT_LEGAL_WORK, "specific request", "full work", "nothing asked yet")

#: What a reply can hold that has to be read independently before it is shown (FR-25, CR-17).
HOLDS = ("law", "a time limit", "advice")

#: What the lead hands in. The drafts, the disputes, the last days and the rest of the card join it with the slices that use them.
HAND_IN = {
    "kind": optional(one_of(*KINDS), "What the advocate has newly sent, as you judge it from the whole conversation and its papers. Always say "
                                     "which. 'not legal' only when none of it, and nothing in your answer, turns on law or on a matter. "
                                     "'cannot tell if legal' only when nothing sent so far, message or paper, shows whether it has to do "
                                     "with law or a matter, and your answer simply asks. 'nothing asked yet' when it has to do with a matter "
                                     "but nothing said so far shows what the advocate wants done, and your answer asks them."),
    # FR-86. NM puts it first itself. Told in words to open with it, in eleven versions of the instructions, the model still answered a small
    # question first in 68 of 99 replies; with a place of its own, in none of 9 (23 December 2026). It can go once words are enough.
    "cannot_wait": optional(words(), "What cannot wait, however small the question was: something that will be lost, or a harm that will be done, "
                                     "if nothing is done within days, as when a time is running out from a date you were sent. Say what it is, by "
                                     "when, and how long is left, with its labels. NM puts it before your reply, so there is no need to repeat it "
                                     "there. Null when there is nothing of the kind."),
    "reply": required(words(), "Your reply to the advocate, in your own words."),
    "form": required(one_of(*FORMS), "What kind of reply it is."),
    # CR-17: what a reply says decides how it is checked, not what it is called.
    "holds": optional(many(one_of(*HOLDS)), "All that the reply, its questions and its board fields hold of these, whatever their form or length: what the law "
                                            "says or asks for, named or not; a last day, or whether a step is in time, too early or too late; anything that "
                                            "the advocate is to do or to leave. An empty list where they hold none of them, as where the reply only asks, says "
                                            "what a paper says or lists dates. The advocate then has it at once, and it is read independently afterwards."),
    "questions": optional(QUESTIONS, "What you ask the advocate with this reply, each question by itself. They have it at once, even while the reply waits for "
                                     "its reading, so it states no law, works out no last day and gives no advice."),
    "still_to_come": optional(many(group(what=required(words(), "in a few words"),
                                         waits_for=required(one_of("nothing", "the advocate"), "the advocate, where a paper or an answer from them must come first"))),
                              "On full work with more than one issue, when this reply is one part of it: what you will still hand in. NM checks this part, has it "
                              "read independently and shows it, and you then go on with the rest. Null when this reply completes the work."),
    "name": optional(words(), "With your first reply in a matter: a few words the advocate will know the matter by. Otherwise null."),
    "reopens": optional(label("M"), "Question form only: the label alone of NM's earlier answered question whose premise a genuinely new message conflicts with; none in any other form, including when revising earlier advice."),
    "conflict": optional(label("M"), "Question form only, with reopens: the label alone of the later advocate message creating the conflict, also cited in the question itself; none in any other form."),
    "projection": CHECKED_PROJECTION,
    # CR-40 (the owner, 25 December 2026). Last, so that it covers all that was written above it.
    "lines": optional(LINES, "The line behind each source that you name, wherever you name it: in the reply and its questions, in the draft and its own fields, or on the board. "
                             "Give the source's label, and the words in it that bear out what you say, copied exactly as they stand there. Give the shortest "
                             "line that is enough, and one for each different thing that you take from a source. NM looks whether each line is in its source. "
                             "What you worked out with the calculator needs none. Null when you name no source."),
}
