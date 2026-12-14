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
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date

from nm.engine import checks as code_checks
from nm.engine import instructions as words
from nm.engine import library_tools
from nm.engine.library import LawUnavailable
from nm.shared import clock_contracts
from nm.shared.model_port import (
    ModelError,
    OutputTruncated,
    Prompt,
    RateLimited,
    SchemaViolation,
    Tier,
    ToolCall,
    ToolDefinition,
    ToolMessage,
    UsageLimitReached,
)

#: D496 (4): the most moves of the lead before it must speak to the advocate; at the last it is offered only the speaking moves.
MOST_MOVES = 12
#: The moves that speak to the advocate (D463), and of them those after which NM always waits (D460, D496 (3)).
SPEAKING = ("read_back", "dispute_findings", "ask_questions", "short_answer", "full_advice")
ALWAYS_WAITS = ("read_back", "short_answer", "full_advice")
#: The case file's word for a dispute that has no label yet, and the prefix of the labels code gives (never shown to the advocate).
NEW, DISPUTE = "new", "X"
#: The move that sends opposing counsel (R4.4).
COUNSEL = "send_opposing_counsel"
#: D504 (1): the messages always reviewed; a questions-only message is reviewed where a question says what NM will assume.
REVIEWED = ("read_back", "dispute_findings", "short_answer", "full_advice")
#: D505 (3): the most corrections of a message after review before what is still faulty is held back.
MOST_CORRECTIONS = 2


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
    #: R4.4: each passage it relies on as put before the lead (library_tools.to_json), so that counsel is given it (D502 (1)).
    shown: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data) -> Handback:
        """A hand-back as asdict gives it and JSON keeps it (R4.10: kept with the lead's work while a turn is paused)."""
        return cls(tuple(tuple(passage) for passage in data["passages"]), data["not_found"], data["not_read"],
                   tuple(data["dropped"]), tuple(data["calls"]),
                   tuple(tuple(each) for each in data.get("dropped_paragraphs", ())), tuple(data.get("shown", ())))


@dataclass(frozen=True)
class OtherSidesCase:
    """What opposing counsel hands over for one dispute (R4.4; D502 (2)): each of the other side's points as counsel put it,
    with the passages it rests on - each label, how it helps the other side, and its held words as code put them before counsel -
    and the places in the advocate's own papers or messages that undercut the advocate, each with how; what counsel looked for
    and could not find; what it had not yet read; the labels, paragraphs and places it named but was never shown or the matter
    does not hold (dropped); each passage as put before the lead (library_tools.to_json); one record for each of its calls."""

    points: tuple = ()
    not_found: str = ""
    not_read: str = ""
    dropped: tuple[str, ...] = ()
    dropped_paragraphs: tuple[tuple[str, str], ...] = ()
    dropped_places: tuple[str, ...] = ()
    calls: tuple[dict, ...] = ()
    shown: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data) -> OtherSidesCase:
        """Counsel's case as asdict gives it and JSON keeps it (kept with the lead's work while a turn is paused)."""
        points = tuple((point, tuple(tuple(passage) for passage in passages), tuple(tuple(place) for place in places))
                       for point, passages, places in data["points"])
        return cls(points, data["not_found"], data["not_read"], tuple(data["dropped"]),
                   tuple(tuple(each) for each in data["dropped_paragraphs"]), tuple(data["dropped_places"]),
                   tuple(data["calls"]), tuple(data["shown"]))


@dataclass(frozen=True)
class Review:
    """What the review of one message found (R6.1; D504 (3), (4)): each fault - the words it lies in (empty for something
    missing), what is wrong, and its sources by label - what code dropped from the report as not checking out, and one record
    for each of the reviewer's calls."""

    faults: tuple[dict, ...] = ()
    dropped: tuple[dict, ...] = ()
    calls: tuple[dict, ...] = ()


@dataclass
class Work:
    """The lead's work in one turn, saved after every move. messages: the lead's conversation after its opening (its proposals,
    with what each carries, and each move's result). case_file: each dispute's entry by label. spoken: each message to the
    advocate, in order - as released to them (data) and as the lead wrote it (written, with code's labels; D515 (2)). opening_case_file: the case file as the turn began ("" for none) - part of the
    opening, so fixed for the turn, a Continue included. arrived: the advocate's messages that came while NM worked, each with
    its label. calls: one record per model call, the search agents' included. dropped: labels, and paragraphs of a judgment
    (D500), an agent named but was never shown.

    R4.10, what Continue needs: labels, the library's label table (Library.labels), so that every passage keeps its label after
    a restart; proposal, while the moves of one proposal are carried out, whether any of them spoke or ended the turn;
    kept_moves, by call, each move that reaches outside the lead and has its case-file entries in place - the labels and lines
    it gave, and where search agents were working, each agent's question with its hand-back, or why it paused and its work (D498
    (5)), and how many of its calls are already counted; where counsel was sent (R4.4), its dispute and heading and its case, or
    why it paused and its work - so that Continue puts nothing in twice and runs again only what had not finished.

    R4.4: before_lead, each provision and judgment put before the lead in this turn by label - by its own reads and in the
    passages agents handed back - as it was put (library_tools.to_json), which is the held law counsel is given (D502 (1)).

    R6.1, R6.2: reviews, each review of a message - its move, round, faults and what was dropped (D504 (5)); last_faults, what
    the last review that sent a message back found, which the next review is given (D505).

    R5.7 (D506): checks, each round of code's checks of a message - its move, round and failures; corrections, how many times
    code's checks or the review have sent a message back since the last message shown (two at most, D506 (3)).

    R5.9 (D512 (6)): coverage, each count of the confirmed disputes in a full advice - its move, round, the count
    (checks.coverage) and whether the advice was handed back for a dispute not covered (once a turn, D512 (3)).

    R4.15 (D514): each record in calls joined from an agent also names which one of its kind it was (WHICH); accounts(calls)
    works out each agent's figures from them.

    R4.8 (D518 (2)): unread, the advocate's messages code took (labelled and in arrived) while a full advice was checked, put
    before the lead at its next move.

    D524: given, each label code has given a new dispute in this turn, with its heading. A message sent back is not shown and
    its entries do not stay, but the review and the lead have seen its labels, so the lead may go on using them."""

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
    labels: list = field(default_factory=list)
    proposal: dict | None = None
    kept_moves: dict = field(default_factory=dict)
    before_lead: dict = field(default_factory=dict)
    reviews: list = field(default_factory=list)
    last_faults: list = field(default_factory=list)
    checks: list = field(default_factory=list)
    corrections: int = 0
    coverage: list = field(default_factory=list)
    unread: list = field(default_factory=list)
    given: dict = field(default_factory=dict)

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


def unanswered(messages) -> list:
    """R4.10: the moves of an agent's last proposal that have no result yet - those left when it paused while carrying them out.
    Continue carries them out before the agent is called again, so no model call is repeated (D490 (3))."""
    last = next((index for index in range(len(messages) - 1, -1, -1) if messages[index].role == "assistant"), None)
    if last is None:
        return []
    answered = {message.call_id for message in messages[last + 1:] if message.role == "tool"}
    return [call for call in messages[last].calls if call.call_id not in answered]


class Paused(Exception):
    """The turn paused with its work kept: why - stopped, law_unreachable, cut_off, out_of_shape, model_failed, allowance (the
    advocate's usage allowance or the account's credit used up; D454 (8)) or service_busy (the AI service still refusing for its
    rate after D476's wait) - and the work: the lead's, or a search agent's where it was the agent that paused."""

    def __init__(self, why: str, work):
        super().__init__(why)
        self.why, self.work = why, work


def offered(*, reader=None, opposing_on=False, others=(), speaking_only=False) -> tuple[ToolDefinition, ...]:
    """The one list every agent of the conversation is offered (D496 (2)): the lead's moves, the library's tools (reader) and the
    other roles' moves (others), always in the same order so that every call reads one cached opening. At the bound, the lead is
    offered only its speaking moves."""
    moves = [ToolDefinition(name, move["description"], move["parameters"]) for name, move in words.LEAD_MOVES.items()
             if (name != COUNSEL or opposing_on) and (not speaking_only or name in SPEAKING)]
    if speaking_only:
        return tuple(moves)
    return (*moves, *(reader.definitions if reader is not None else ()), *others)


def run(model, matter, work: Work, *, library, reader=None, search=None, opposing=None, review=None, others=(),
        checked: bool = True, effort=None, tier: Tier = Tier.HARD, today: date | None = None, arriving=None, stopping=None,
        save=None, asked_before=()) -> Work:
    """Run the lead from where its work stands until it has spoken and NM waits; returns the work, saved. matter: the MatterView
    (R3.1). library: the turn's Library (R3.3). reader: the library's tools as the lead reads them - .definitions and
    .read(name, arguments) -> library_tools.Read (R4.3). search(dispute=, heading=, question=, offered=) -> Handback runs one
    search agent with the one list of moves the lead is offered (R4.3, D498 (1)); it raises Paused where the agent paused.
    opposing(dispute=, heading=, entry=, law=, offered=) -> OtherSidesCase runs opposing counsel (R4.4, counsel.run), given the
    dispute's case-file entry and the law before the lead (library Shown items); it raises Paused where counsel paused. Given
    only where counsel is switched on for the turn (D502 (4)); without it the move is not offered. others: the other roles'
    moves, offered but not the lead's. review(kind=, message=, case_file=, law=, arrived=, earlier=, offered=) -> Review runs
    the independent review (R6.1, review.run) of each message that needs it (needs_review) before it is shown; it raises Paused
    where the review paused. checked: whether code's checks (R5, checks.run) run on each message before the review (D506 (6);
    off only for tests of other pieces). arriving() -> the advocate's messages sent while NM works, each its words, or an
    answer given in the window as {"question": the question as NM asked it, "text": their words} (D517 (5)). stopping() -> True
    when the advocate pressed Stop. save(work) is called after every move and as the turn pauses. asked_before: the questions NM
    asked in the conversation's earlier turns, by their words, which it does not ask again (D517 (2), (6)).

    Counsel sent in a proposal works after the proposal's other moves are carried out, each counsel side by side (D502 (1)), so
    that the case file and the law it is given are as the whole proposal left them.

    R4.8 (D518): the advocate's messages are taken before each move of the lead, labelled, saved in work.arrived and put before
    it; just before a full advice is shown they are taken again, and where one has come the advice is not shown and the lead
    gives it again after reading it (D473 (6)).

    R4.5 (D516 (2)): once a message on which NM waits has been shown, nothing more of its proposal is carried out - no read,
    search agent or counsel; each move left is answered words.AFTER_WAITING in the lead's record. A message sent back by code's
    checks or the review was not shown, and the rest of its proposal is carried out.

    R4.10, Continue: run() again with the work as it was saved, in this process or another; the library's labels are taken back
    first, then every move of the last proposal left without a result is carried out - a move that had put its case-file entries
    in place goes on from its kept part, its agents' work taken up (D498 (5)) - and only then is the lead called again."""
    today = today or clock_contracts.today()
    if work.opening_case_file is None:
        work.opening_case_file = (json.dumps(_entries(work.case_file), ensure_ascii=False, indent=1) if work.case_file
                                  else "")
    if work.labels:
        library.restore(work.labels)
    try:
        try:
            library.check()
        except LawUnavailable as exc:
            raise Paused("law_unreachable", work) from exc
        work.waiting = False
        prompt = _prompt(matter, work, effort, today)
        allowed = {*words.LEAD_MOVES, *(definition.name for definition in (reader.definitions if reader is not None else ()))}
        every = offered(reader=reader, opposing_on=opposing is not None, others=others)
        check = None
        if checked:
            short_names = library.short_names() if callable(getattr(library, "short_names", None)) else {}

            def check(data):
                return code_checks.run(data, places=matter.places, arrived=work.arrived, law=work.before_lead, today=today,
                                       aliases=short_names, asked=[*asked_before, *code_checks.asked_in(work.spoken)])

        def take():
            """The messages the advocate sent since code last took them, each labelled and saved in work.arrived."""
            taken = []
            for given in (arriving() if arriving is not None else ()):
                text, question = (given["text"], given.get("question")) if isinstance(given, dict) else (given, None)
                label = f"M{sum(place.kind == 'message' for place in matter.places.values()) + len(work.arrived) + 1}"
                work.arrived.append({"label": label, "text": text, **({"question": question} if question else {})})
                taken.append(work.arrived[-1])
            return taken
        while True:
            if stopping is not None and stopping():
                raise Paused("stopped", work)
            calls = unanswered(work.messages)
            if not calls:
                for item in [*work.unread, *take()]:
                    head = (words.ANSWERED_WHILE_WORKING.format(question=item["question"]) if item.get("question")
                            else words.WROTE_WHILE_WORKING)
                    work.messages.append(ToolMessage("user", f"{head}\n[{item['label']}] {words.ADVOCATE}:\n{item['text']}"))
                work.unread = []
                at_bound = work.since_spoke >= MOST_MOVES - 1
                if at_bound and not work.bound_reached:
                    work.bound_reached = True
                    work.messages.append(ToolMessage("user", words.BOUND_REACHED.format(count=work.since_spoke)))
                tools = offered(reader=reader, opposing_on=opposing is not None, others=others, speaking_only=at_bound)
                result = call_model(model, prompt, tools, tier, work)
                work.messages.append(ToolMessage("assistant", result.text or "", calls=result.calls, carried=result.carried))
                work.proposal = {"spoke": False, "ends": False}
                calls = list(result.calls)
            work.proposal = work.proposal or {"spoke": False, "ends": False}
            for call in calls:
                if work.proposal["ends"]:
                    work.messages.append(ToolMessage("tool", words.AFTER_WAITING, call_id=call.call_id))
                    continue
                receipt, kind = _carry_out(call, work, reader=reader, search=search, opposing=opposing, review=review,
                                           check=check, allowed=allowed, every=every, arrivals=take)
                if receipt is not None:
                    work.messages.append(ToolMessage("tool", receipt, call_id=call.call_id))
                work.proposal["spoke"] |= kind in ("spoke", "ends")
                work.proposal["ends"] |= kind == "ends"
            sent = [call for call in calls if call.name == COUNSEL and call.call_id in work.kept_moves]
            if work.proposal["ends"]:
                for call in sent:
                    del work.kept_moves[call.call_id]
                    work.messages.append(ToolMessage("tool", words.AFTER_WAITING, call_id=call.call_id))
                sent = []
            for call, receipt in zip(sent, _counsel(sent, work, opposing, every), strict=True):
                work.messages.append(ToolMessage("tool", receipt, call_id=call.call_id))
            spoke, ends = work.proposal["spoke"], work.proposal["ends"]
            work.proposal = None
            work.since_spoke = 0 if spoke else work.since_spoke + 1
            if spoke:
                work.bound_reached = False
            work.waiting = ends
            _save(work, library, save)
            if ends:
                return work
    except Paused:
        _save(work, library, save)
        raise


def _save(work, library, save):
    """The work saved with the library's label table (R4.10), after a move and as the turn pauses."""
    work.labels = library.labels()
    if save is not None:
        save(work)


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
    the agent pauses (D454 (4)); any other failure of the call pauses it at once, naming the allowance used up (D454 (8)) and the
    AI service still refusing for its rate after the transport's wait (D476) apart from other failures. Every attempt is
    recorded under the agent."""
    for attempt in (1, 2):
        started = time.perf_counter()
        try:
            result = model.tool_call(prompt, tools, tier, messages=tuple(work.messages))
        except (OutputTruncated, SchemaViolation) as exc:
            _record(work, agent, getattr(exc, "usage", None), None, started, exc)
            if attempt == 2:
                raise Paused("cut_off" if isinstance(exc, OutputTruncated) else "out_of_shape", work) from exc
            continue
        except ModelError as exc:
            _record(work, agent, getattr(exc, "usage", None), None, started, exc)
            why = ("allowance" if isinstance(exc, UsageLimitReached) else "service_busy" if isinstance(exc, RateLimited)
                   else "model_failed")
            raise Paused(why, work) from exc
        _record(work, agent, result.usage, result, started, None)
        return result
    raise AssertionError("unreachable")


def _record(work, agent, usage, result, started, failure):
    """One call on the agent's record. A failed one keeps its kind and which check failed (D523): the reply itself is not kept,
    so this is what says why it was refused. It stays in the sealed work; the turn's figures (accounts) take only the counts."""
    extra = dict(getattr(usage, "provider_extra", {}) or {})
    record = {"agent": agent, "model": getattr(result, "model", None),
              "failed": None if failure is None else type(failure).__name__,
              "tokens_in": getattr(usage, "tokens_in", None), "cached": getattr(usage, "cached_tokens", None),
              "written": extra.get("cache_write_tokens"),
              "tokens_out": getattr(usage, "tokens_out", None), "reasoning": extra.get("reasoning_tokens"),
              "cost_usd": getattr(usage, "cost_usd", None), "retries": getattr(result, "retries", None),
              "ms": int((time.perf_counter() - started) * 1000)}
    if failure is not None:
        record["why"] = " | ".join(str(each) for each in (failure, failure.__cause__) if each is not None)
    work.calls.append(record)


#: D514 (2): what names one agent of its kind in the records joined from it - the lead's move that sent it (its call id); a
#: search agent's place among those the move sent, its dispute and question; counsel's dispute; the review's message and round.
WHICH = ("move", "sent", "dispute", "question", "kind", "round")
#: D514 (3): the figures summed for each agent, each kind of agent and the turn.
FIGURES = ("tokens_in", "cached", "written", "tokens_out", "reasoning", "cost_usd", "ms")


def _joined(work, calls, **which):
    """An agent's calls joined to the lead's account, each naming which agent it was (D514 (2))."""
    work.calls += [{**record, **which} for record in calls]


def accounts(calls) -> dict:
    """R4.15 (D514 (3)): each agent's figures for the turn, worked from its records (Work.calls) whenever read, never saved a
    second time. agents: a row for the lead, each search agent, each counsel and the review of each message, in the order each
    first called; kinds: the same summed by kind of agent, with how many agents of the kind; turn: every call summed. Each row
    has its calls, the calls that failed, and the sum of each figure (FIGURES). A record without the names of D514 (2) - a turn
    saved before them - is summed with the others of its kind alone (D514 (6)). ms is the time spent in calls: agents working
    side by side overlap, so it is not the turn's length."""
    agents, kinds, turn = {}, {}, _tally({})
    for record in calls:
        kind = record.get("agent")
        key = (kind, record.get("move"), record.get("sent"))
        if key not in agents:
            agents[key] = _tally({"agent": kind, **{name: record[name] for name in WHICH if name in record}})
        if kind not in kinds:
            kinds[kind] = _tally({"agent": kind, "agents": 0})
        kinds[kind]["agents"] += agents[key]["calls"] == 0
        for row in (agents[key], kinds[kind], turn):
            _add(row, record)
    return {"agents": [_rounded(row) for row in agents.values()], "kinds": [_rounded(row) for row in kinds.values()],
            "turn": _rounded(turn)}


def _tally(row):
    return {**row, "calls": 0, "failed": 0, **dict.fromkeys(FIGURES, 0)}


def _add(row, record):
    row["calls"] += 1
    row["failed"] += record.get("failed") is not None
    for name in FIGURES:
        value = record.get(name)
        row[name] += value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _rounded(row):
    return {**row, "cost_usd": round(row["cost_usd"], 6)}


def _carry_out(call, work, *, reader, search, opposing, review, allowed, every, check=None, arrivals=None):
    """One proposed move, carried out: its result for the lead and what it did - "spoke" (NM goes on), "ends" (NM waits),
    or "" (a move that did not speak). Counsel's result is None here: its case-file entries are put in place and counsel works
    once the proposal's other moves are carried out (_counsel)."""
    if call.name not in allowed or (call.name == COUNSEL and opposing is None):
        return words.NOT_YOUR_MOVE, ""
    if call.name not in words.LEAD_MOVES:
        try:
            read = reader.read(call.name, dict(call.arguments))
        except LawUnavailable as exc:
            raise Paused("law_unreachable", work) from exc
        for item in read.shown:
            _put_before_lead(work, item)
        return read.text, ""
    arguments = dict(call.arguments)
    kept = work.kept_moves.get(call.call_id)
    if kept is not None and "labels" in kept:
        labels, lines = kept["labels"], kept["lines"]
    else:
        named = _named(arguments)
        labels = _resolve(arguments, named, work)
        if labels is None:
            return _case_file_now(work), ""
        work.given.update({labels[entry["heading"]]: entry["heading"]
                           for entry in arguments.get("case_file", ()) if entry["dispute"] == NEW})
        if call.name in SPEAKING:
            return _speak(call, arguments, labels, work, review, every, check, arrivals)
        lines = _apply(arguments, labels, work.case_file)
    # R4.10: from here the move reaches outside the lead; should it pause, its case-file entries are already in place, so what
    # Continue needs is kept with the work and nothing is put in twice.
    part = work.kept_moves.setdefault(call.call_id, {"labels": labels, "lines": lines})
    if call.name == "send_search_agents":
        asked = [(labels[item["dispute"]], work.case_file[labels[item["dispute"]]]["heading"], item["question"])
                 for item in arguments["questions"]]
        found = _search(asked, work, search, every, part=part, move=call.call_id)
        del work.kept_moves[call.call_id]
        return "\n\n".join([*lines, *found]).strip(), ""
    part.setdefault("dispute", labels[arguments["dispute"]])
    return None, ""


def _named(arguments):
    """Every dispute a move names outside its case file: the dispute it reports on or sends counsel on, each search question's,
    each part of the full advice."""
    named = [arguments["dispute"]] if "dispute" in arguments else []
    named += [item["dispute"] for item in arguments.get("questions", ()) if isinstance(item, dict) and "dispute" in item]
    named += [item["dispute"] for item in arguments.get("disputes", ())]
    return named


def _resolve(arguments, named, work):
    """Each dispute the move names, as its label: a label the case file holds, a label code gave earlier in this turn that this
    move gives an entry under (work.given, D524), or the heading of a dispute this same move adds as new - under the label
    that heading was given before, where it was. None where any is none of these, or where a case-file entry names a label
    code never gave: the move is then not carried out and the lead is shown the case file as it stands."""
    entries = arguments.get("case_file", ())
    known = {*work.case_file, *work.given}
    if any(entry["dispute"] != NEW and entry["dispute"] not in known for entry in entries):
        return None
    fresh = [entry for entry in entries if entry["dispute"] == NEW]
    numbers = [int(label[len(DISPUTE):]) for label in known if label[len(DISPUTE):].isdigit()]
    start = max(numbers, default=0) + 1
    labels = {label: label for label in work.case_file}
    labels.update({entry["dispute"]: entry["dispute"] for entry in entries if entry["dispute"] != NEW})
    before = {heading: label for label, heading in work.given.items() if label not in work.case_file}
    for offset, entry in enumerate(fresh):
        labels.setdefault(entry["heading"], before.get(entry["heading"]) or f"{DISPUTE}{start + offset}")
    if any(name not in labels for name in named):
        return None
    return labels


def _speak(call, arguments, labels, work, review, every, check=None, arrivals=None):
    """A message to the advocate. Code's checks run on it first (D506 (1)), then, where it needs review (D504 (1)), the review,
    against the case file as it will stand with it. Where either finds faults and the lead has corrections left - two for the
    message, whichever sent it back (D506 (3)) - it is not shown, nothing of it stays and the lead is told each fault (D505
    (1), D506 (2)). Otherwise it is shown, after two corrections with each point still failing held back (D505 (3), D506 (4)),
    and only then are its case-file entries put in place. It is saved as released and as the lead wrote it (D515 (2)).

    R5.9 (D512): before all that, a full advice is counted against the disputes the advocate confirmed. Where one is not
    covered and the advice has not been handed back in this turn, it is not shown and the lead is told each dispute and what
    it lacks (D512 (3)); otherwise each dispute still not covered is named after the advice (D512 (4)), and the review is given
    the count (D512 (5)).

    R4.8 (D518 (2)): just before a full advice is shown, the advocate's messages are taken (arrivals()); where one has come it
    is not shown, nothing of it stays, the messages wait in work.unread for the lead's next move and the lead is told to give
    the advice again. Nothing was found wrong, so it is not one of the two corrections."""
    data = _relabelled(arguments, labels)
    held = []
    resumed = "review" in work.kept_moves.get(call.call_id, {})
    proposed = _as_it_will_stand(work.case_file, data)
    counted = None
    if call.name == "full_advice":
        counted = code_checks.coverage(data, proposed)
        missing = [each for each in counted if each["missing"]]
        back = bool(missing) and not any(each["handed_back"] for each in work.coverage)
        if not resumed:
            work.coverage.append({"call_id": call.call_id, "kind": call.name, "round": work.corrections, "counted": counted,
                                  "handed_back": back})
        if back:
            return "\n".join([words.NOT_COVERED_BACK, *(words.DISPUTE_COUNTED.format(
                dispute=each["dispute"], heading=each["heading"], what="; ".join(each["missing"])) for each in missing)]), ""
    if check is not None:
        failures = check(data)
        if not resumed:
            work.checks.append({"call_id": call.call_id, "kind": call.name, "round": work.corrections, "failures": failures})
        if failures and work.corrections < MOST_CORRECTIONS:
            work.corrections += 1
            return "\n".join([words.CHECKS_FOUND, *failure_lines(failures)]), ""
        if failures:
            data, held = hold_back_failures(data, failures)
    if counted is not None:
        data = not_covered(data, counted)
    if review is not None and needs_review(call.name, arguments):
        found = _review(call, data, proposed, work, review, every, coverage=_coverage_for_review(counted, work))
        if found.faults and work.corrections < MOST_CORRECTIONS:
            work.corrections += 1
            work.last_faults = [dict(fault) for fault in found.faults]
            return "\n".join([words.REVIEW_FOUND, *fault_lines(found.faults)]), ""
        if found.faults:
            data, more = hold_back(data, found.faults)
            held += more
    if call.name == "full_advice" and arrivals is not None:
        came = arrivals()
        if came:
            work.unread += came
            return words.ADVICE_AFTER_ARRIVAL, ""
    lines = _apply(arguments, labels, work.case_file)
    work.corrections, work.last_faults = 0, []
    work.spoken.append({"kind": call.name, "call_id": call.call_id, "data": data, "written": _relabelled(arguments, labels),
                        **({"held_back": held} if held else {})})
    ends = call.name in ALWAYS_WAITS or arguments.get("then") == "wait"
    shown = words.SHOWN_HELD_BACK.format(count=len(held)) if held else words.SHOWN
    return "\n".join([shown, *lines]), "ends" if ends else "spoke"


def not_covered(data, counted):
    """D512 (4): the full advice as shown with a plain line after it for each confirmed dispute still not covered, by its
    heading and what it lacks."""
    after = [words.NOT_COVERED.format(heading=each["heading"], missing="; ".join(each["missing"]))
             for each in counted if each["missing"]]
    if not after:
        return data
    data = json.loads(json.dumps(data))
    data["not_put_right"] = [*data.get("not_put_right", ()), *after]
    return data


def _coverage_for_review(counted, work):
    """D512 (5): what the review of a full advice is given of code's count - each confirmed dispute counted, and the disputes
    named when the advice was handed back in this turn. None for any other message."""
    if counted is None:
        return None
    back = next((each for each in work.coverage if each["handed_back"]), None)
    return {"counted": counted, "handed_back": [each for each in back["counted"] if each["missing"]] if back else []}


def needs_review(kind, arguments) -> bool:
    """D504 (1): whether a message to the advocate is reviewed before it is shown - by its move, and for questions only by
    whether any question says what NM will assume; never by the words in it."""
    if kind in REVIEWED:
        return True
    return kind == "ask_questions" and any(question["would_assume"].strip() for question in arguments["questions"])


def _review(call, data, case_file, work, review, every, *, coverage=None):
    """The review of one message, its calls joined to the lead's account once, naming the message's move, its kind and the round
    (D514 (2)). Where it pauses, its work is kept with the move and the turn pauses; Continue takes it up (D504 (5)). coverage:
    code's count of the confirmed disputes, for a full advice (D512 (5))."""
    part = work.kept_moves.setdefault(call.call_id, {"review": {}})["review"]
    message = {key: value for key, value in data.items() if key != "case_file"}
    try:
        found = review(kind=call.name, message=message, case_file=_entries(case_file),
                       law=[library_tools.from_json(text) for text in work.before_lead.values()], arrived=list(work.arrived),
                       earlier=[dict(fault) for fault in work.last_faults], offered=every, coverage=coverage,
                       **({"work": part["work"]} if "work" in part else {}))
    except Paused as paused:
        calls = list(paused.work.calls)
        _joined(work, calls[part.get("counted", 0):], move=call.call_id, kind=call.name, round=work.corrections)
        part.update(counted=len(calls), paused=paused.why, work=paused.work.to_json())
        raise Paused(paused.why, work) from paused
    _joined(work, list(found.calls)[part.get("counted", 0):], move=call.call_id, kind=call.name, round=work.corrections)
    del work.kept_moves[call.call_id]
    work.reviews.append({"call_id": call.call_id, "kind": call.name, "round": work.corrections,
                         "faults": [dict(fault) for fault in found.faults], "dropped": [dict(each) for each in found.dropped]})
    return found


def fault_lines(faults) -> list[str]:
    """Each fault the review found in one line: where it is (or that something is missing), what is wrong, its sources."""
    lines = []
    for fault in faults:
        line = (words.FAULT_IN.format(words=fault["words"], fault=fault["fault"]) if fault["words"]
                else words.FAULT_MISSING.format(fault=fault["fault"]))
        if fault["sources"]:
            line += " " + words.FAULT_SOURCES.format(sources=", ".join(fault["sources"]))
        lines.append(line)
    return lines


def failure_lines(failures) -> list[str]:
    """Each failure of code's checks in one line: the words it lies in, or the time limit it is in, and what failed."""
    return [words.CHECK_IN_LIMIT.format(step=failure["step"], fault=failure["fault"]) if failure["check"] == "time_limit"
            else words.FAULT_IN.format(words=failure["words"], fault=failure["fault"]) for failure in failures]


def hold_back(data, faults, *, line=words.HELD_BACK, missing=words.NOT_PUT_RIGHT):
    """The message as shown where faults remain after two corrections (D505 (3)): in the string holding each fault's words, the
    sentences holding them are taken out and the plain line put in their place; a fault for something missing, or whose words
    are not in the message, is named in a plain line after it (not_put_right). Returns the message and what was held back."""
    data = json.loads(json.dumps(data))
    held, after = [], []
    for fault in faults:
        placed = bool(fault["words"]) and _cut_from(data, fault["words"], line.format(fault=fault["fault"]))
        if not placed:
            after.append(missing.format(fault=fault["fault"]))
        held.append({**fault, "placed": placed})
    if after:
        data["not_put_right"] = [*data.get("not_put_right", ()), *after]
    return data, held


#: The checks whose failing point is taken out whole after two corrections, by where it is: a time limit whose working does not
#: come out (D506 (4)) and a question NM may not ask (D517 (3)).
WHOLE = ("time_limit", "question")


def hold_back_failures(data, failures):
    """D506 (4): the message as shown where code's checks still fail after two corrections - each failing point's sentences
    replaced by a plain line, and each time limit whose working does not come out, and each question NM may not ask (D517 (3)),
    taken out whole and named after the message."""
    whole = {}
    for failure in failures:
        if failure["check"] in WHOLE:
            whole.setdefault(tuple(failure["path"]), []).append(failure)
    data, held = hold_back(data, [failure for failure in failures if failure["check"] not in WHOLE],
                           line=words.CHECK_HELD_BACK, missing=words.CHECK_HELD_BACK)
    after = []
    for path in sorted(whole, reverse=True):
        *where, index = path
        owner = data
        for step in where[:-1]:
            owner = owner[step]
        del owner[where[-1]][index]
        group, fault = whole[path], " ".join(failure["fault"] for failure in whole[path])
        after.append(words.LIMIT_HELD_BACK.format(step=group[0]["step"], fault=fault) if group[0]["check"] == "time_limit"
                     else words.QUESTION_HELD_BACK.format(fault=fault))
        held += [{**failure, "placed": False} for failure in group]
    if after:
        data["not_put_right"] = [*data.get("not_put_right", ()), *reversed(after)]
    return data, held


def _cut_from(value, quoted, line) -> bool:
    """Put line in place of the sentences holding the quoted words, in the first string of value that holds them."""
    items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    for key, each in list(items):
        if isinstance(each, str):
            cut = _cut(each, quoted, line)
            if cut is not None:
                value[key] = cut
                return True
        elif _cut_from(each, quoted, line):
            return True
    return False


def _cut(text, quoted, line):
    """The text with the whole sentences holding the first place the quoted words appear (spacing evened out) replaced by
    line; None where it does not hold them. The other sentences keep their own spacing. The words are found once in the text
    evened out and mapped back to its sentences, so a long message costs one pass (D486)."""
    wanted = even(quoted)
    pieces = re.split(r"((?<=[.!?])\s+)", text)
    starts, evened, at = [], [], 0
    for index in range(0, len(pieces), 2):
        sentence = even(pieces[index])
        if sentence:
            starts.append((at, index))
            evened.append(sentence)
            at += len(sentence) + 1
    found = " ".join(evened).find(wanted) if wanted else -1
    if found < 0:
        return None
    first = max(index for offset, index in starts if offset <= found)
    last = max(index for offset, index in starts if offset <= found + len(wanted) - 1)
    return "".join([*pieces[:first], line, *pieces[last + 1:]])


def even(text) -> str:
    """Words with their spacing evened out, as a fault's words are matched against what was written (D504 (4))."""
    return re.sub(r"\s+", " ", text).strip()


def is_written(quoted, written) -> bool:
    """Whether the quoted words are in one of the strings written (spacing evened out)."""
    wanted = even(quoted)
    return any(wanted in even(text) for text in written)


def _apply(arguments, labels, case_file):
    """The move's case-file entries put into case_file, each as it now stands: a new dispute takes the next label. Returns the
    line naming any new labels."""
    fresh = []
    for entry in arguments.get("case_file", ()):
        label = labels[entry["heading"]] if entry["dispute"] == NEW else entry["dispute"]
        if entry["dispute"] == NEW:
            fresh.append(f"{label} = {entry['heading']}")
        _put(case_file, label, entry)
    return [words.LABELLED.format(labels="; ".join(fresh))] if fresh else []


def _put(case_file, label, entry):
    """One entry put into the case file under its label. D512 (1): once the advocate has confirmed a dispute its entry stays
    confirmed; a dispute they drop is set aside, saying why."""
    confirmed = entry.get("confirmed") is True or case_file.get(label, {}).get("confirmed") is True
    case_file[label] = {**entry, "dispute": label, "confirmed": confirmed}


def _as_it_will_stand(case_file, data):
    """The case file as it will stand with a message's entries (relabelled), put as _apply will put them; case_file itself is
    not changed."""
    proposed = json.loads(json.dumps(case_file))
    for entry in data.get("case_file", ()):
        _put(proposed, entry["dispute"], entry)
    return proposed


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


def _search(asked, work, search, every, *, part, move):
    """The search agents, side by side (the model adapter gives the first a head start so that the others read its cache), and
    what each found: each passage it relies on in the held words it was shown, under its label, why it matters, what it could
    not find and what it had not read (D496 (4), D498). Every agent finishes; where any paused, each agent's hand-back or work is
    kept with the move (part["agents"]) and the turn pauses (D498 (5)). On Continue (R4.10), those agents as kept - a finished
    agent's hand-back is used as it stands, a paused agent goes on from its saved work (search(..., work=) takes it as saved) and
    no agent starts again. Each agent's calls join the lead's account as they are made, once, naming the agent (D514 (2)): the
    move that sent it, its place among them, its dispute and its question."""
    if search is None or not asked:
        return []
    kept = part.get("agents")
    if kept is not None:
        asked = [(agent["dispute"], agent["heading"], agent["question"]) for agent in kept]
    previous = kept or [{} for _ in asked]
    with ThreadPoolExecutor(max_workers=len(asked)) as pool:
        futures = [None if "handback" in before else
                   pool.submit(search, dispute=dispute, heading=heading, question=question, offered=every,
                               **({"work": before["work"]} if "work" in before else {}))
                   for (dispute, heading, question), before in zip(asked, previous, strict=True)]
        outcomes = []
        for future, before in zip(futures, previous, strict=True):
            if future is None:
                outcomes.append(Handback.from_dict(before["handback"]))
                continue
            try:
                outcomes.append(future.result())
            except Paused as paused:
                outcomes.append(paused)
    agents = []
    for place, ((dispute, heading, question), outcome, before) in enumerate(zip(asked, outcomes, previous, strict=True), 1):
        calls = list(outcome.work.calls) if isinstance(outcome, Paused) else list(outcome.calls)
        _joined(work, calls[before.get("counted", 0):], move=move, sent=place, dispute=dispute, question=question)
        agents.append({"dispute": dispute, "heading": heading, "question": question, "counted": len(calls),
                       **({"paused": outcome.why, "work": outcome.work.to_json()} if isinstance(outcome, Paused)
                          else {"handback": asdict(outcome)})})
    if any(isinstance(outcome, Paused) for outcome in outcomes):
        part["agents"] = agents
        first = next(outcome for outcome in outcomes if isinstance(outcome, Paused))
        raise Paused(first.why, work) from first
    parts = []
    for (dispute, _, question), handback in zip(asked, outcomes, strict=True):
        for shown in handback.shown:
            _put_before_lead(work, library_tools.from_json(shown))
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


def _counsel(sent, work, opposing, every):
    """Opposing counsel for each dispute the proposal sent it on, side by side (D502 (1)), and the other side's case as it goes
    before the lead: each point as counsel put it, each passage it rests on in the held words counsel was shown with how it helps
    them, each place in the advocate's own papers by its label with how it undercuts the advocate (D502 (2)). Each counsel is
    given its dispute's case-file entry and the law before the lead as the proposal left them. Every counsel finishes; where any
    paused, each one's case or work is kept with its move and the turn pauses (D502 (3)); on Continue a finished counsel's case
    is used as it stands and a paused one goes on from its saved work. Each counsel's calls join the lead's account once, naming
    the move that sent it and its dispute (D514 (2))."""
    if not sent:
        return []
    parts = [work.kept_moves[call.call_id] for call in sent]
    law = [library_tools.from_json(text) for text in work.before_lead.values()]
    with ThreadPoolExecutor(max_workers=len(parts)) as pool:
        futures = []
        for part in parts:
            if "case" in part:
                futures.append(None)
                continue
            entry = work.case_file.get(part["dispute"], {})
            part.setdefault("heading", entry.get("heading") or part["dispute"])
            futures.append(pool.submit(opposing, dispute=part["dispute"], heading=part["heading"], entry=entry, law=law,
                                       offered=every, **({"work": part["work"]} if "work" in part else {})))
        outcomes = []
        for future in futures:
            try:
                outcomes.append(None if future is None else future.result())
            except Paused as paused:
                outcomes.append(paused)
    for call, part, outcome in zip(sent, parts, outcomes, strict=True):
        if outcome is None:
            continue
        calls = list(outcome.work.calls) if isinstance(outcome, Paused) else list(outcome.calls)
        _joined(work, calls[part.get("counted", 0):], move=call.call_id, dispute=part["dispute"])
        part["counted"] = len(calls)
        if isinstance(outcome, Paused):
            part.update(paused=outcome.why, work=outcome.work.to_json())
        else:
            part.pop("paused", None)
            part.pop("work", None)
            part["case"] = asdict(outcome)
    paused = [outcome for outcome in outcomes if isinstance(outcome, Paused)]
    if paused:
        raise Paused(paused[0].why, work) from paused[0]
    receipts = []
    for call, part in zip(sent, parts, strict=True):
        case = OtherSidesCase.from_dict(part["case"])
        for shown in case.shown:
            _put_before_lead(work, library_tools.from_json(shown))
        dispute = part["dispute"]
        work.dropped += [{"dispute": dispute, "label": label} for label in case.dropped]
        work.dropped += [{"dispute": dispute, "label": label, "paragraph": paragraph}
                         for label, paragraph in case.dropped_paragraphs]
        work.dropped += [{"dispute": dispute, "place": place} for place in case.dropped_places]
        lines = [words.OTHER_SIDES_CASE.format(dispute=part["heading"])]
        if not case.points:
            lines.append(words.NO_POINTS)
        for point, passages, places in case.points:
            lines.append(words.THEIR_POINT.format(point=point))
            for _, why, held in passages:
                lines += [held, words.HELPS_THEM.format(why=why)]
            lines += [words.UNDERCUTS.format(place=place, why=why) for place, why in places]
        if case.not_found.strip():
            lines.append(words.COUNSEL_NOT_FOUND.format(not_found=case.not_found.strip()))
        if case.not_read.strip():
            lines.append(words.COUNSEL_NOT_READ.format(not_read=case.not_read.strip()))
        receipts.append("\n\n".join([*part["lines"], "\n".join(lines)]).strip())
        del work.kept_moves[call.call_id]
    return receipts


def _put_before_lead(work, item):
    """A provision or judgment as put before the lead, joined to what the lead was already given under its label (R4.4); a later
    court's judgment shown with it is put before the lead under its own label too (D510 (3))."""
    for each in library_tools.under_labels(item):
        before = work.before_lead.get(each.label)
        merged = library_tools.merge(library_tools.from_json(before) if before is not None else None, each)
        work.before_lead[each.label] = library_tools.to_json(merged)


def _entries(case_file):
    return [case_file[label] for label in sorted(case_file, key=lambda label: (len(label), label))]


def _case_file_now(work):
    return f"{words.CASE_FILE_NOW}\n{json.dumps(_entries(work.case_file), ensure_ascii=False, indent=1)}"
