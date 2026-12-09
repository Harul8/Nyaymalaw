"""The lead and its moves (Revamped build plan R4.2; D459, D460, D465, D466, D494-D497; 9 Dec 2026).

One lead model holds the whole matter and, at each step, chooses its next move from those it is offered (D496 (1)): speak to the
advocate (a read-back, a dispute's findings, questions only, a short answer, the full advice), send search agents with questions
of law, send opposing counsel on a dispute, or read the library itself for something small. Every move carries its changes to
the case file. Everything the lead decides and says is its own; code carries out each move, gives the lead exact held words for
each passage an agent relies on (never the agent's wording, D496 (4)), labels new disputes, saves after every move and holds the
bound: at most MOST_MOVES moves before the lead must speak to the advocate (R0.6).

The lead calls the model on the newer route (D495) through ModelPort.tool_call: its reasoning comes back with each proposal and
goes back to it on the next call; the opening - the shared words (D494), then the matter, marked for the cache - is the same for
every call of the turn, and what changes within the turn (moves and their results) follows it, so each move reads what came
before. Search agents (R4.3), opposing counsel (R4.4) and the library's own tool words (R4.3) plug in as the callables and the
reader run() is given; their rows build them.

A turn ends when the lead has spoken and NM waits (D465): the work is saved and nothing is held open. Stop, a failed call, or the
held law out of reach pause the turn with the work kept (Paused); Continue calls run() again with it (R4.10).
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date

from nm.engine import instructions as words
from nm.engine.library import LawUnavailable
from nm.shared.model_port import (
    ModelError,
    OutputTruncated,
    Prompt,
    SchemaViolation,
    Tier,
    ToolCall,
    ToolDefinition,
    ToolMessage,
)

#: D496 (4): the most moves of the lead before it must speak to the advocate; at the last it is offered only the speaking moves.
MOST_MOVES = 12
#: The moves that speak to the advocate (D463), and of them those after which NM always waits (D460, D496 (3)).
SPEAKING = ("read_back", "dispute_findings", "ask_questions", "short_answer", "full_advice")
ALWAYS_WAITS = ("read_back", "short_answer", "full_advice")
#: The case file's word for a dispute that has no label yet, and the prefix of the labels code gives (never shown to the advocate).
NEW, DISPUTE = "new", "X"


@dataclass(frozen=True)
class Handback:
    """What a search agent hands back for one question (R4.3; D498 (2)): each passage it relies on - its label, why it matters,
    and its held words as code put them before the agent (never the agent's own wording, D496 (4)) - what it looked for and could
    not find, what it had not yet read where its search was cut short, the labels it named but was never shown (dropped), and
    one record for each of its model calls."""

    passages: tuple[tuple[str, str, str], ...] = ()
    not_found: str = ""
    not_read: str = ""
    dropped: tuple[str, ...] = ()
    calls: tuple[dict, ...] = ()
    #: D500: each paragraph of a judgment it named but was never shown, as (label, paragraph).
    dropped_paragraphs: tuple[tuple[str, str], ...] = ()


@dataclass
class Work:
    """The lead's work in one turn, saved after every move. messages: the lead's conversation after its opening (its proposals,
    with what each carries, and each move's result). case_file: each dispute's entry by label. spoken: each message to the
    advocate, as the lead wrote it, in order. opening_case_file: the case file as the turn began ("" for none) - part of the
    opening, so fixed for the turn, a Continue included. arrived: the advocate's messages that came while NM worked, each with
    its label. calls: one record per model call, the search agents' included. dropped: labels, and paragraphs of a judgment (D500), an agent named but was never shown.
    kept_agents: where search agents were working when the turn paused, each agent's question and its hand-back, or why it
    paused and its work, so that Continue (R4.10) runs again only what failed (D498 (5))."""

    messages: list = field(default_factory=list)
    case_file: dict = field(default_factory=dict)
    spoken: list = field(default_factory=list)
    opening_case_file: str | None = None
    arrived: list = field(default_factory=list)
    since_spoke: int = 0
    bound_reached: bool = False
    waiting: bool = False
    calls: list = field(default_factory=list)
    dropped: list = field(default_factory=list)
    kept_agents: list = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> Work:
        data = json.loads(text)
        data["messages"] = messages_from_rows(data["messages"])
        return cls(**data)


def messages_from_rows(rows) -> list:
    """An agent's saved conversation (each ToolMessage as asdict gives it) as the model port takes it."""
    return [ToolMessage(row["role"], row["text"], tuple(ToolCall(**call) for call in row["calls"]), row["call_id"],
                        tuple(row["carried"])) for row in rows]


class Paused(Exception):
    """The turn paused with its work kept: why (stopped, law_unreachable, cut_off, out_of_shape, model_failed) and the work - the
    lead's, or a search agent's where it was the agent that paused."""

    def __init__(self, why: str, work):
        super().__init__(why)
        self.why, self.work = why, work


def offered(*, reader=None, opposing_on=False, others=(), speaking_only=False) -> tuple[ToolDefinition, ...]:
    """The one list every agent of the conversation is offered (D496 (2)): the lead's moves, the library's tools (reader) and the
    other roles' moves (others), always in the same order so that every call reads one cached opening. At the bound, the lead is
    offered only its speaking moves."""
    moves = [ToolDefinition(name, move["description"], move["parameters"]) for name, move in words.LEAD_MOVES.items()
             if (name != "send_opposing_counsel" or opposing_on) and (not speaking_only or name in SPEAKING)]
    if speaking_only:
        return tuple(moves)
    return (*moves, *(reader.definitions if reader is not None else ()), *others)


def run(model, matter, work: Work, *, library, reader=None, search=None, opposing=None, others=(), effort=None,
        tier: Tier = Tier.HARD, today: date | None = None, arriving=None, stopping=None, save=None) -> Work:
    """Run the lead from where its work stands until it has spoken and NM waits; returns the work, saved. matter: the MatterView
    (R3.1). library: the turn's Library (R3.3). reader: the library's tools as the lead reads them - .definitions and
    .run(name, arguments) -> text (R4.3). search(dispute=, heading=, question=, offered=) -> Handback runs one search agent with
    the one list of moves the lead is offered (R4.3, D498 (1)); it raises Paused where the agent paused. opposing(dispute,
    entry) -> text runs opposing counsel (R4.4); without it the move is not offered. others: the other roles' moves, offered but
    not the lead's. arriving() -> the advocate's messages sent while NM works. stopping() -> True when the advocate pressed Stop.
    save(work) is called after every move."""
    today = today or date.today()
    if work.opening_case_file is None:
        work.opening_case_file = (json.dumps(_entries(work.case_file), ensure_ascii=False, indent=1) if work.case_file
                                  else "")
    try:
        library.check()
    except LawUnavailable as exc:
        raise Paused("law_unreachable", work) from exc
    work.waiting = False
    prompt = _prompt(matter, work, effort, today)
    allowed = {*words.LEAD_MOVES, *(definition.name for definition in (reader.definitions if reader is not None else ()))}
    every = offered(reader=reader, opposing_on=opposing is not None, others=others)
    while True:
        if stopping is not None and stopping():
            raise Paused("stopped", work)
        for text in (arriving() if arriving is not None else ()):
            label = f"M{sum(place.kind == 'message' for place in matter.places.values()) + len(work.arrived) + 1}"
            work.arrived.append({"label": label, "text": text})
            work.messages.append(ToolMessage("user", f"{words.WROTE_WHILE_WORKING}\n[{label}] {words.ADVOCATE}:\n{text}"))
        at_bound = work.since_spoke >= MOST_MOVES - 1
        if at_bound and not work.bound_reached:
            work.bound_reached = True
            work.messages.append(ToolMessage("user", words.BOUND_REACHED.format(count=work.since_spoke)))
        tools = offered(reader=reader, opposing_on=opposing is not None, others=others, speaking_only=at_bound)
        result = call_model(model, prompt, tools, tier, work)
        work.messages.append(ToolMessage("assistant", result.text or "", calls=result.calls, carried=result.carried))
        ends = spoke = False
        for call in result.calls:
            receipt, kind = _carry_out(call, work, reader=reader, search=search, opposing=opposing, allowed=allowed,
                                       every=every)
            work.messages.append(ToolMessage("tool", receipt, call_id=call.call_id))
            spoke |= kind in ("spoke", "ends")
            ends |= kind == "ends"
        work.since_spoke = 0 if spoke else work.since_spoke + 1
        if spoke:
            work.bound_reached = False
        work.waiting = ends
        if save is not None:
            save(work)
        if ends:
            return work


def _prompt(matter, work, effort, today):
    """The opening of every call of the lead's turn: the shared words as the instruction, the matter (marked for the cache, as
    every agent reads it), then the lead's own words, today's date and the case file as the turn began (D459, D494)."""
    tail = [words.LEAD, words.TODAY.format(today=today.isoformat())]
    if work.opening_case_file:
        tail += [words.CASE_FILE_NOW, work.opening_case_file]
    head = matter.text.rstrip() + "\n\n"
    return Prompt(user=head + "\n\n".join(tail), system=words.SHARED, operation="engine.lead", effort=effort,
                  cache_through=len(head))


def call_model(model, prompt, tools, tier, work, *, agent="lead"):
    """One move of an agent (the lead's, or a search agent's with its own work). Cut off or out of shape: asked once more, then
    the agent pauses (D454 (4)); any other failure of the call pauses it at once. Every attempt is recorded under the agent."""
    for attempt in (1, 2):
        started = time.perf_counter()
        try:
            result = model.tool_call(prompt, tools, tier, messages=tuple(work.messages))
        except (OutputTruncated, SchemaViolation) as exc:
            _record(work, agent, getattr(exc, "usage", None), None, started, type(exc).__name__)
            if attempt == 2:
                raise Paused("cut_off" if isinstance(exc, OutputTruncated) else "out_of_shape", work) from exc
            continue
        except ModelError as exc:
            _record(work, agent, getattr(exc, "usage", None), None, started, type(exc).__name__)
            raise Paused("model_failed", work) from exc
        _record(work, agent, result.usage, result, started, None)
        return result
    raise AssertionError("unreachable")


def _record(work, agent, usage, result, started, failed):
    extra = dict(getattr(usage, "provider_extra", {}) or {})
    work.calls.append({"agent": agent, "model": getattr(result, "model", None), "failed": failed,
                       "tokens_in": getattr(usage, "tokens_in", None), "cached": getattr(usage, "cached_tokens", None),
                       "tokens_out": getattr(usage, "tokens_out", None), "reasoning": extra.get("reasoning_tokens"),
                       "cost_usd": getattr(usage, "cost_usd", None), "retries": getattr(result, "retries", None),
                       "ms": int((time.perf_counter() - started) * 1000)})


def _carry_out(call, work, *, reader, search, opposing, allowed, every):
    """One proposed move, carried out: its result for the lead and what it did - "spoke" (NM goes on), "ends" (NM waits),
    or "" (a move that did not speak)."""
    if call.name not in allowed or (call.name == "send_opposing_counsel" and opposing is None):
        return words.NOT_YOUR_MOVE, ""
    if call.name not in words.LEAD_MOVES:
        try:
            return reader.run(call.name, dict(call.arguments)), ""
        except LawUnavailable as exc:
            raise Paused("law_unreachable", work) from exc
    arguments = dict(call.arguments)
    named = _named(arguments)
    labels = _resolve(arguments, named, work)
    if labels is None:
        return _case_file_now(work), ""
    lines = _apply(arguments, labels, work)
    if call.name in SPEAKING:
        work.spoken.append({"kind": call.name, "call_id": call.call_id, "data": _relabelled(arguments, labels)})
        ends = call.name in ALWAYS_WAITS or arguments.get("then") == "wait"
        return "\n".join([words.SHOWN, *lines]), "ends" if ends else "spoke"
    if call.name == "send_search_agents":
        asked = [(labels[item["dispute"]], work.case_file[labels[item["dispute"]]]["heading"], item["question"])
                 for item in arguments["questions"]]
        return "\n\n".join([*lines, *_search(asked, work, search, every)]).strip(), ""
    dispute = labels[arguments["dispute"]]
    entry = work.case_file.get(dispute, {})
    try:
        case = opposing(dispute, entry)
    except LawUnavailable as exc:
        raise Paused("law_unreachable", work) from exc
    head = words.OTHER_SIDES_CASE.format(dispute=entry.get("heading") or dispute)
    return "\n\n".join([*lines, f"{head}\n{case}"]).strip(), ""


def _named(arguments):
    """Every dispute a move names outside its case file: the dispute it reports on or sends counsel on, each search question's,
    each part of the full advice."""
    named = [arguments["dispute"]] if "dispute" in arguments else []
    named += [item["dispute"] for item in arguments.get("questions", ()) if isinstance(item, dict) and "dispute" in item]
    named += [item["dispute"] for item in arguments.get("disputes", ())]
    return named


def _resolve(arguments, named, work):
    """Each dispute the move names, as its label: a label the case file holds, or the heading of a dispute this same move adds
    as new. None where any is neither, or where a case-file entry names a label the case file does not hold: the move is then
    not carried out and the lead is shown the case file as it stands."""
    entries = arguments.get("case_file", ())
    if any(entry["dispute"] != NEW and entry["dispute"] not in work.case_file for entry in entries):
        return None
    fresh = [entry for entry in entries if entry["dispute"] == NEW]
    numbers = [int(label[len(DISPUTE):]) for label in work.case_file if label[len(DISPUTE):].isdigit()]
    start = max(numbers, default=0) + 1
    labels = {label: label for label in work.case_file}
    for offset, entry in enumerate(fresh):
        labels.setdefault(entry["heading"], f"{DISPUTE}{start + offset}")
    if any(name not in labels for name in named):
        return None
    return labels


def _apply(arguments, labels, work):
    """The move's case-file entries, each as it now stands: a new dispute takes the next label. Returns the line naming any new
    labels."""
    fresh = []
    for entry in arguments.get("case_file", ()):
        label = labels[entry["heading"]] if entry["dispute"] == NEW else entry["dispute"]
        if entry["dispute"] == NEW:
            fresh.append(f"{label} = {entry['heading']}")
        work.case_file[label] = {**entry, "dispute": label}
    return [words.LABELLED.format(labels="; ".join(fresh))] if fresh else []


def _relabelled(arguments, labels):
    """The message as the lead wrote it, every dispute it names given as its label."""
    data = json.loads(json.dumps(arguments))
    if "dispute" in data:
        data["dispute"] = labels[data["dispute"]]
    for item in data.get("disputes", ()):
        item["dispute"] = labels[item["dispute"]]
    for entry in data.get("case_file", ()):
        if entry["dispute"] == NEW:
            entry["dispute"] = labels[entry["heading"]]
    return data


def _search(asked, work, search, every):
    """The search agents, side by side (the model adapter gives the first a head start so that the others read its cache), and
    what each found: each passage it relies on in the held words it was shown, under its label, why it matters, what it could
    not find and what it had not read (D496 (4), D498). Every agent finishes; where any paused, each agent's hand-back or work is
    kept and the turn pauses (D498 (5))."""
    if search is None or not asked:
        return []
    with ThreadPoolExecutor(max_workers=len(asked)) as pool:
        futures = [pool.submit(search, dispute=dispute, heading=heading, question=question, offered=every)
                   for dispute, heading, question in asked]
        outcomes = []
        for future in futures:
            try:
                outcomes.append(future.result())
            except Paused as paused:
                outcomes.append(paused)
    if any(isinstance(outcome, Paused) for outcome in outcomes):
        work.kept_agents = [{"dispute": dispute, "heading": heading, "question": question,
                             **({"paused": outcome.why, "work": outcome.work.to_json()} if isinstance(outcome, Paused)
                                else {"handback": asdict(outcome)})}
                            for (dispute, heading, question), outcome in zip(asked, outcomes, strict=True)]
        first = next(outcome for outcome in outcomes if isinstance(outcome, Paused))
        raise Paused(first.why, work) from first
    parts = []
    for (dispute, _, question), handback in zip(asked, outcomes, strict=True):
        work.calls += handback.calls
        work.dropped += [{"dispute": dispute, "label": label} for label in handback.dropped]
        work.dropped += [{"dispute": dispute, "label": label, "paragraph": paragraph}
                         for label, paragraph in handback.dropped_paragraphs]
        lines = [words.AGENT_FOUND.format(question=question)]
        for _, why, held in handback.passages:
            lines += [held, words.WHY_IT_MATTERS.format(why=why)]
        if handback.not_found.strip():
            lines.append(words.NOT_FOUND.format(not_found=handback.not_found.strip()))
        if handback.not_read.strip():
            lines.append(words.NOT_READ.format(not_read=handback.not_read.strip()))
        parts.append("\n".join(lines))
    return parts


def _entries(case_file):
    return [case_file[label] for label in sorted(case_file, key=lambda label: (len(label), label))]


def _case_file_now(work):
    return f"{words.CASE_FILE_NOW}\n{json.dumps(_entries(work.case_file), ensure_ascii=False, indent=1)}"
