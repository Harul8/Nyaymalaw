"""The independent review (Revamped build plan R6.1; D464, D466, D483 (a), D494, D504; 9 Dec 2026).

Before a message that advises, presents law or sets out the facts goes to the advocate (lead.needs_review), a separate call of the
turn's model reads it as the other side's counsel would and as a senior checking the work. Its calls open exactly as every
agent's do - the shared words (D494), the whole matter marked for the cache, the one list of moves (D496 (2)) - then its own
approved words, today's date, the advocate's messages sent while NM worked, the held law before the lead, the case file as it
will stand with the message, its own earlier report where the lead has corrected the message (R6.2), and the message. It does
not see the lead's working, the agents' reasoning or counsel's case (D504 (2)).

It answers with one report (D504 (3)). Code checks the report mechanically: each fault's words must be in the message or the
case file, and each source a label the reviewer was given; anything else is named back once, then each fault is kept with what
checks out and the rest recorded - a fault is never dropped (D504 (4)). It does not search: another move is refused once and it
is then offered only its report. A failure pauses it with its work kept (lead.Paused), and Continue takes it up (D504 (5)).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date

from nm.engine import instructions as words
from nm.engine import library_tools
from nm.engine.lead import (
    Paused,
    Review,
    call_model,
    fault_lines,
    is_written,
    messages_from_rows,
    unanswered,
)
from nm.shared import clock_contracts
from nm.shared.model_port import Prompt, Tier, ToolDefinition, ToolMessage

REPORT = "report_faults"
#: D504 (5): more calls than this without a report is out of shape - the first, one after another move is refused, and one
#: after its report is named back.
MOST_CALLS = 3


def moves() -> tuple[ToolDefinition, ...]:
    """The reviewer's own move, offered to every agent as part of the one list (D496 (2))."""
    return tuple(ToolDefinition(name, move["description"], move["parameters"]) for name, move in words.REVIEWER_MOVES.items())


@dataclass
class ReviewWork:
    """One review's work, saved as it goes: what it was sent (after its own words and today's date), its conversation after its
    opening, whether it was told of words or labels that did not check out, whether it is offered only its report, and one
    record per model call."""

    sent: str
    messages: list = field(default_factory=list)
    corrected: bool = False
    report_only: bool = False
    calls: list = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> ReviewWork:
        data = json.loads(text)
        data["messages"] = messages_from_rows(data["messages"])
        return cls(**data)


def run(model, matter, *, kind, message, case_file, law, arrived=(), earlier=(), offered, coverage=None, effort=None,
        tier: Tier = Tier.HARD, today: date | None = None, work: ReviewWork | str | None = None, stopping=None) -> Review:
    """Review one message before it goes to the advocate. kind: the lead's move (read_back, dispute_findings, ask_questions,
    short_answer, full_advice). message: the message as the lead wrote it, its disputes by label, without its case-file
    entries. case_file: every dispute's entry as the case file will stand with the message. law: each provision and judgment
    before the lead (library Shown items). arrived: the advocate's messages sent while NM worked, each {label, text}. earlier:
    the faults of the review of the lead's earlier draft, where the lead has corrected it (R6.2). offered: the one list of moves,
    the reviewer's report among them. coverage: for a full advice, code's count of the disputes the advocate confirmed and
    those handed back (lead._coverage_for_review, D512 (5)). work: its work so far, or as the lead kept it
    (ReviewWork.to_json) on Continue."""
    today = today or clock_contracts.today()
    work = ReviewWork.from_json(work) if isinstance(work, str) else work
    if work is None:
        work = ReviewWork(_sent(kind, message, case_file, law, arrived, earlier, coverage))
    own = moves()
    if not {definition.name for definition in own} <= {definition.name for definition in offered}:
        raise ValueError("The reviewer is offered the one list of moves, its report among them")
    head = matter.text.rstrip() + "\n\n"
    tail = [words.REVIEWER, words.TODAY.format(today=today.isoformat()), work.sent]
    prompt = Prompt(user=head + "\n\n".join(tail), system=words.SHARED, operation="engine.review", effort=effort,
                    cache_through=len(head))
    written = _strings(message) + _strings(case_file)
    given = {*matter.places, *(each["label"] for each in arrived), *(item.label for item in law)}
    while True:
        if stopping is not None and stopping():
            raise Paused("stopped", work)
        calls = unanswered(work.messages)
        if not calls:
            if sum(call["failed"] is None for call in work.calls) >= MOST_CALLS:
                raise Paused("out_of_shape", work)
            result = call_model(model, prompt, own if work.report_only else offered, tier, work, agent="reviewer")
            work.messages.append(ToolMessage("assistant", result.text or "", calls=result.calls, carried=result.carried))
            calls = result.calls
        review = None
        for call in calls:
            if call.name == REPORT:
                receipt, review = _report(call, work, written, given)
            else:
                receipt, work.report_only = words.NOT_YOUR_MOVE, True
            if receipt is not None:
                work.messages.append(ToolMessage("tool", receipt, call_id=call.call_id))
        if review is not None:
            return review


def _sent(kind, message, case_file, law, arrived, earlier, coverage=None):
    """What the reviewer is sent after its own words and today's date (D504 (2)); for a full advice, code's count of the
    confirmed disputes before the message (D512 (5))."""
    sent = []
    if arrived:
        sent.append("\n".join([words.ARRIVED_FOR_REVIEW,
                               *((words.ANSWERED_FOR_REVIEW.format(question=each["question"]) + "\n"
                                  if each.get("question") else "") + f"[{each['label']}] {words.ADVOCATE}:\n{each['text']}"
                                 for each in arrived)]))
    sent.append(words.LAW_BEFORE_LEAD.format(passages="\n\n".join(library_tools.show(item) for item in law)) if law
                else words.NO_LAW_YET)
    sent.append(words.CASE_FILE_FOR_REVIEW.format(case_file=json.dumps(list(case_file), ensure_ascii=False, indent=1)))
    if earlier:
        sent.append(words.EARLIER_REVIEW.format(faults="\n".join(fault_lines(earlier))))
    if coverage and coverage["counted"]:
        sent.append(_counted(coverage))
    sent.append(words.MESSAGE_FOR_REVIEW.format(kind=words.MESSAGE_KINDS[kind],
                                                message=json.dumps(message, ensure_ascii=False, indent=1)))
    return "\n\n".join(sent)


def _counted(coverage):
    """D512 (5): code's count of the confirmed disputes in the words the reviewer is given."""
    lines = []
    for each in coverage["counted"]:
        what = ([words.COUNTED_FINDINGS] if each["findings"] else
                [words.COUNTED_REASON.format(reason=each["reason"], why=each["why"].rstrip(". "))] if each["reason"] else [])
        what += [words.COUNTED_PART] if each["part"] else []
        lines.append(words.DISPUTE_COUNTED.format(dispute=each["dispute"], heading=each["heading"],
                                                  what="; ".join([*what, *each["missing"]])))
    text = words.COVERAGE_FOR_REVIEW.format(lines="\n".join(lines))
    if coverage["handed_back"]:
        text += "\n" + words.HANDED_BACK_FOR_REVIEW.format(disputes="; ".join(
            f"{each['dispute']} ({each['heading']})" for each in coverage["handed_back"]))
    return text


def _report(call, work, written, given):
    """The reviewer's report: what it is told and the Review. Words not in the message or case file, or labels it was not
    given, are named back once and there is no Review; then each fault is kept with what checks out (D504 (4))."""
    faults = call.arguments["faults"]
    absent = list(dict.fromkeys(fault["words"] for fault in faults if fault["words"].strip()
                                and not is_written(fault["words"], written)))
    unknown = list(dict.fromkeys(label for fault in faults for label in fault["sources"] if label not in given))
    if (absent or unknown) and not work.corrected:
        work.corrected = True
        told = [words.NOT_IN_MESSAGE.format(words="; ".join(f'"{each}"' for each in absent))] if absent else []
        if unknown:
            told.append(words.NO_SUCH_SOURCE.format(labels=", ".join(unknown)))
        return "\n".join([*told, words.REPORT_AGAIN]), None
    kept, dropped = [], []
    for fault in faults:
        place = fault["words"].strip()
        if place and not is_written(place, written):
            dropped.append({"words": place})
            place = ""
        dropped += [{"label": label} for label in fault["sources"] if label not in given]
        kept.append({"words": place, "fault": fault["fault"].strip(),
                     "sources": [label for label in fault["sources"] if label in given]})
    return None, Review(tuple(kept), tuple(dropped), tuple(work.calls))


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for each in value.values() for text in _strings(each)]
    if isinstance(value, (list, tuple)):
        return [text for each in value for text in _strings(each)]
    return []
