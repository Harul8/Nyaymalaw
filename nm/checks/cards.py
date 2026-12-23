"""The card code's checks provides (docs/03_design/part-08-checks.md, section 2)."""
from __future__ import annotations

from nm.matter_store.cards import ALWAYS
from nm.shared.cards import (Card, Task, group, identifier, label, many, optional, required, step_name, one_of, whole_number, words,
                             yes_or_no)

_takes = {
    "account": required(identifier("user"), "the account"),
    "matter": required(identifier("matter"), "the matter"),
    "words": required(words(), "the reply's words"),
    "turn": optional(identifier("turn"), "current turn whose calculation is being checked"),
    "revision": optional(whole_number(), "current source revision"),
    "changed": optional(many(label("M")), "the earlier replies of NM's that this one says it changes (CR-04)"),
}

H24 = Card(
    "H24", "Check a reply", "code's checks", "the engine",
    "Check a reply or draft before it can be shown.",
    # Dates and amounts come with S9, the review with S11, drafts with S21, and the notes code adds with the slices they speak of.
    {"check": Task("Looks at every label and every quotation in the reply.", takes={
        **_takes, "conversation": optional(yes_or_no(), "yes for an answer to a message that is not about law or a matter (CR-02), "
                                                        "whose quotation marks quote no source")}, gives={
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
    failures=ALWAYS, side_effects="None", bound=1, version=3)

_given = dict(source=required(label("M", "D", "P", "J", "S"), "original source label"),
              text=required(words(), "the words that give it, copied exactly from that source with nothing added"))
_source = group(**_given)
#: People write and say a date without its year, and which one is meant takes a reading of the whole.
_date = group(**_given, year=optional(whole_number(1), "the year that is meant, only where those words leave it out"))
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
         "trigger": required(_date, "the date that time runs from"),
         "first": optional(_source, "the number of the first day counted, only where the window does not open on day 1"),
         "last": required(_source, "the length of time, such as 'within fifteen days', or the number of the last day counted"),
         "rule": required(_source, "the words that show how the time is counted"),
         "include_trigger": required(one_of("yes", "no"), "count the triggering day"),
         "excluded": required(many(_date), "individual excluded calendar dates"),
         "shift": required(one_of("yes", "no"), "apply the stated last-day shift"),
         "closed": required(many(_date), "known closed dates"),
         "calendar": optional(_source, "source proving the applicable calendar")}, _result),
     "interest": Task("Calculate accrual by half-open intervals with explicit capitalisation.", {**_bound, **_rounding,
         "principal": required(_source, "original principal"),
         "basis": required(one_of("365", "366"), "the explicit day-count denominator"),
         "rule": required(_source, "source of day-count and capitalisation conventions"),
         "intervals": required(many(group(start=required(_date, "first day"), end=required(_date, "exclusive end"),
                                         rate=required(_source, "annual percentage rate"))), "ordered, contiguous rate intervals"),
         "capitalise": required(many(_date), "dates when accrued interest is added to principal")}, _result)},
    failures=ALWAYS, side_effects="One immutable calculation trace in P5", bound=1, version=2)
