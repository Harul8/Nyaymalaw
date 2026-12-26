"""The card code's checks provides (docs/03_design/part-08-checks.md, section 2)."""
from __future__ import annotations

from nm.matter_store.cards import ALWAYS, CHECKED_PROJECTION, CHECKS
from nm.shared.cards import (Card, Task, a_day, a_figure, group, identifier, label, many, named_by_label, optional, required, step_name, one_of, whole_number,
                             words, yes_or_no)
from nm.shared.projection import CHECK_LEFT

_takes = {
    "account": required(identifier("user"), "the account"),
    "matter": required(identifier("matter"), "the matter"),
    "turn": optional(identifier("turn"), "current turn whose calculation is being checked"),
    "revision": optional(whole_number(), "current source revision"),
}
_words = {"words": required(words(), "the reply's words")}
_found = dict(check=required(one_of(*CHECKS), "which check found it (CR-19)"),
              about=required(words(), "the words it is about, as they stand there"),
              wrong=required(words(), "what is wrong, or what code cannot tell, in plain words that a model can act on"))
#: CR-06: what code is certain of goes to the lead at once, and what it only doubts to the independent reader alone.
_checked = {
    "faults": required(many(group(
        **_found, source=optional(words(), "what the source says"),
        told=optional(CHECK_LEFT, "what the advocate reads below the reply if it stays; none with a point that is never shown"))),
        "what code is certain is wrong, in its own order; none, if it passed"),
    "doubts": required(many(group(**_found)), "what code cannot tell by itself"),
}

#: A source is often named as a person would, "D2.1, clause 3", or two together. The words copied from it settle which one is meant.
ORIGINALS = ("M", "D", "P", "J", "S")
#: A figure or a day can also be the result of an earlier calculation, whose own inputs were looked for in the same way.
INPUTS = (*ORIGINALS, "C")
#: CR-40 (the owner, 25 December 2026): with each source that it names, the lead gives the line it rests on. Code looks whether that line is in that
#: source, and believes the rest: what the line means, and whether it bears out what is said, is no question that code can answer.
LINES = many(group(source=required(words(), "the label of the source that this line stands in"),
                   text=required(words(), "the line, copied exactly as it stands there, in its own language and script")))

H24 = Card(
    "H24", "Check a reply", "code's checks", "the engine",
    "Check a reply or draft before it can be shown.",
    # Dates and amounts come with S9, the review with S11, drafts with S21, and the notes code adds with the slices they speak of.
    {"check": Task("Looks at every label and every quotation in the reply.", takes={
        **_takes, **_words, "conversation": optional(yes_or_no(), "yes for an answer to a message that is not about law or a matter (CR-02), "
                                                                  "whose quotation marks quote no source"),
        "unread": optional(yes_or_no(), "yes for what the advocate is to see before any independent reading (CR-07, CR-08): it rests on the messages "
                                        "and papers alone"),
        "rehearsal": optional(yes_or_no(), "yes for what belongs to a rehearsal itself (CR-16): it can use what the advocate said there")}, gives={
        **_checked, "labels": required(whole_number(), "how many labels were checked"),
        "quotations": required(whole_number(), "how many quotations were checked")}),
     "check_board": Task("Looks at every label and quotation in what a reply puts on the matter board, at each issue's sources, and counts each last day "
                         "again.", takes={**_takes, "board": required(CHECKED_PROJECTION.kind, "what the reply puts on the board")}, gives=_checked),
     "check_lines": Task("Looks whether each line that a reply, its draft and its board rest on is in the source named for it (CR-40).", takes={
        **_takes, **_words, "board": optional(CHECKED_PROJECTION.kind, "what the reply puts on the board"), "lines": required(LINES, "the lines it rests on")},
        gives={**_checked, "without": required(many(words()), "each source cited there that no line was given for"),
               "workings": required(many(group(source=required(label("C"), "the calculation"), text=required(words(), "its working"))),
                                    "each calculation cited there: its inputs as their sources write them, beside what they were taken to mean, and the result")}),
     "withhold": Task("Takes out each point that is never shown, and says in its place what was withheld and why.", takes={**_takes, **_words}, gives={
        "words": required(words(), "the reply, with its gaps marked"),
        "withheld": required(whole_number(), "how many points were taken out"),
    })},
    failures=ALWAYS, side_effects="None", bound=1, version=8)

#: CR-40: code looks whether these words are in that source, and reads nothing out of them. What they mean, a
#: figure, a day or a length of time, the model gives beside them, and code calculates with that.
_given = dict(source=required(named_by_label(*ORIGINALS), "the label of the source that these words stand in"),
              text=required(words(), "the words that give it, copied exactly from that source with nothing added"))
_shown = group(**_given)
_or_worked_out = _given | dict(source=required(named_by_label(*INPUTS), "the label of the source that these words stand in, or of the earlier "
                                                                        "calculation in this work that gives them as its result"))
_amount = group(**_or_worked_out, figure=required(a_figure(), "the amount, rate or number that those words give, in plain digits without commas: 1250000, or 36.5"))
_date = group(**_or_worked_out, date=required(a_day(), "the date that those words mean, written YYYY-MM-DD. Where they leave part of it out, as 'the 17th' does, "
                                               "work out from the whole matter which day is meant"))
_number = required(whole_number(1, 10000), "how many, as those words say")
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
        "operands": required(many(_amount), "the exact source amounts, in order"),
        "operation": required(one_of("sum", "subtract", "multiply", "divide"), "arithmetic operation")}, _result),
     "line_total": Task("Add quantity times price for each line.", {**_bound, **_rounding,
         "lines": required(many(group(quantity=required(_amount, "quantity"), price=required(_amount, "unit price"))), "ordered source lines")}, _result),
     "window": Task("Count days under an explicit rule and calendar.", {**_bound,
         "trigger": required(_date, "the date that time runs from"),
         "first": optional(group(**_given, number=_number), "the number of the first day counted, only where the window does not open on day 1"),
         "last": required(group(**_given, number=_number, unit=required(one_of("day", "week", "month", "year"), "of what, as those words say")),
                          "the length of time, such as 'within fifteen days', or the number of the last day counted"),
         "rule": required(_shown, "the words that show how the time is counted"),
         "include_trigger": required(one_of("yes", "no"), "count the triggering day"),
         "excluded": required(many(_date), "individual excluded calendar dates"),
         "shift": required(one_of("yes", "no"), "apply the stated last-day shift"),
         "closed": required(many(_date), "known closed dates"),
         "calendar": optional(_shown, "source proving the applicable calendar")}, _result),
     "interest": Task("Calculate accrual by half-open intervals with explicit capitalisation.", {**_bound, **_rounding,
         "principal": required(_amount, "original principal"),
         "basis": required(one_of("365", "366"), "the explicit day-count denominator"),
         "rule": required(_shown, "source of day-count and capitalisation conventions"),
         "intervals": required(many(group(start=required(_date, "first day"), end=required(_date, "exclusive end"),
                                         rate=required(_amount, "annual percentage rate"))), "ordered, contiguous rate intervals"),
         "capitalise": required(many(_date), "dates when accrued interest is added to principal")}, _result)},
    failures=ALWAYS, side_effects="One immutable calculation trace in P5", bound=1, version=5)
