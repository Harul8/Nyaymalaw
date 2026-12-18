"""The card code's checks provides (docs/03_design/part-08-checks.md, section 2)."""
from __future__ import annotations

from nm.matter_store.cards import ALWAYS
from nm.shared.cards import Card, Task, group, identifier, label, many, optional, required, step_name, one_of, whole_number, words

_takes = {
    "account": required(identifier("user"), "the account"),
    "matter": required(identifier("matter"), "the matter"),
    "words": required(words(), "the reply's words"),
    "turn": optional(identifier("turn"), "current turn whose calculation is being checked"),
    "revision": optional(whole_number(), "current source revision"),
}

H24 = Card(
    "H24", "Check a reply", "code's checks", "the engine",
    "Check a reply or draft before it can be shown.",
    # Dates and amounts come with S9, the review with S11, drafts with S21, and the notes code adds with the slices they speak of.
    {"check": Task("Looks at every label and every quotation in the reply.", takes=_takes, gives={
        "faults": required(many(group(
            about=required(words(), "the words it is about, as they stand in the reply"),
            wrong=required(words(), "what is wrong, in plain words that the lead can act on"),
            source=optional(words(), "what the source says"))), "what is wrong, in the reply's own order. None, if it passed"),
        "labels": required(whole_number(), "how many labels were checked"),
        "quotations": required(whole_number(), "how many quotations were checked"),
    }),
     "withhold": Task("Takes out each point that still fails, and says in its place what was withheld and why.", takes=_takes, gives={
        "words": required(words(), "the reply, with its gaps marked"),
        "withheld": required(whole_number(), "how many points were taken out"),
    })},
    failures=ALWAYS, side_effects="None", bound=1, version=2)

_source = group(source=required(label("M", "D", "P", "J", "S"), "original source label"),
                text=required(words(), "exact visible operand or rule text in that source"))
_bound = {"account": _takes["account"], "matter": _takes["matter"],
          "turn": required(identifier("turn"), "current turn"),
          "hold": required(whole_number(1), "worker's fence"),
          "step": required(step_name(), "the operation's step"),
          "expected_revision": required(whole_number(), "input revision")}
_rounding = {"rounding": required(one_of("half_up", "half_even"), "explicit final rounding convention"),
             "places": required(whole_number(0, 12), "decimal places of final result")}
_result = {"label": required(label("C"), "immutable calculation reference"),
           "words": required(words(), "the trace, including cited inputs and actual convention")}

H50 = Card(
    "H50", "Calculate from originals", "code's checks", "engine",
    "Perform arithmetic from cited inputs and explicit conventions. The model chooses the applicable branch and must support its legal assumptions.",
    {"arithmetic": Task("Calculate ordered decimal operands.", {**_bound, **_rounding,
        "operands": required(many(_source), "the exact source amounts, in order"),
        "operation": required(one_of("sum", "subtract", "multiply", "divide"), "arithmetic operation")}, _result),
     "line_total": Task("Add quantity times price for each line.", {**_bound, **_rounding,
         "lines": required(many(group(quantity=required(_source, "quantity"), price=required(_source, "unit price"))), "ordered source lines")}, _result),
     "window": Task("Count days under an explicit rule and calendar.", {**_bound,
         "trigger": required(_source, "the event date"),
         "first": required(_source, "first counted day"),
         "last": required(_source, "last counted day"),
         "rule": required(_source, "the source governing inclusivity and exclusions"),
         "include_trigger": required(one_of("yes", "no"), "count the triggering day"),
         "excluded": required(many(_source), "individual excluded calendar dates"),
         "shift": required(one_of("yes", "no"), "apply the stated last-day shift"),
         "closed": required(many(_source), "known closed dates"),
         "calendar": optional(_source, "source proving the applicable calendar")}, _result),
     "interest": Task("Calculate accrual by half-open intervals with explicit capitalisation.", {**_bound, **_rounding,
         "principal": required(_source, "original principal"),
         "basis": required(one_of("365", "366"), "the explicit day-count denominator"),
         "rule": required(_source, "source of day-count and capitalisation conventions"),
         "intervals": required(many(group(start=required(_source, "first day"), end=required(_source, "exclusive end"),
                                         rate=required(_source, "annual percentage rate"))), "ordered, contiguous rate intervals"),
         "capitalise": required(many(_source), "dates when accrued interest is added to principal")}, _result)},
    failures=ALWAYS, side_effects="One immutable calculation trace in P5", bound=1)
