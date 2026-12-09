"""A search agent (Revamped build plan R4.3; D461, D462, D466, D471, D498, D499; 9 Dec 2026).

One agent for one question of law the lead sends. It is the same model at the turn's effort (D479 until measured), and its calls
open exactly as the lead's do - the shared words (D494), the whole matter marked for the cache, the one list of moves every agent
is offered (D496 (2)) - and then its own approved words, today's date and the lead's question with its dispute's heading. It does
not see the lead's working. Everything it decides is its own: what to search for, which passage or judgment to read, when it
has enough, and why each passage matters. Code runs each request exactly as asked (library_tools), carries its reasoning from
call to call, and holds the bound (MOST_MOVES, MOST_READING; R0.6, D471).

Its hand-back names passages by label only. Code checks each label was shown to this agent; one it was never shown is named
back to it once so that it can correct its hand-back, and if still unknown is dropped and recorded. Each passage kept is put
before the lead in the held words this agent was shown under that label, a later court's recorded treatment included (D499).

A failure pauses the agent with its work kept (lead.Paused); the lead keeps every agent's work and Continue (R4.10) takes it up.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date

from nm.engine import instructions as words
from nm.engine import library_tools
from nm.engine.lead import Handback, Paused, call_model, messages_from_rows
from nm.engine.library import LawUnavailable
from nm.shared.model_port import Prompt, Tier, ToolDefinition, ToolMessage

#: D498 (4): the most moves of one agent, and the most of its own reading (the tokens its latest call read beyond its opening),
#: before it is offered only its hand-back. Provisional until R10.1 measures them.
MOST_MOVES = 20
MOST_READING = 150_000
HAND_BACK = "hand_back"


def moves() -> tuple[ToolDefinition, ...]:
    """The search agent's own move, offered to every agent as part of the one list (D496 (2))."""
    return tuple(ToolDefinition(name, move["description"], move["parameters"])
                 for name, move in words.SEARCH_AGENT_MOVES.items())


@dataclass
class AgentWork:
    """One agent's work, saved after every move: its question, its conversation after its opening, each provision and judgment
    it has been shown by label (library_tools.merge), its moves, whether it reached its bound or was told of labels it was never
    shown, the tokens its first call read (its opening), and one record per model call."""

    dispute: str
    heading: str
    question: str
    messages: list = field(default_factory=list)
    seen: dict = field(default_factory=dict)
    moves: int = 0
    bound_reached: bool = False
    corrected: bool = False
    opening: int | None = None
    calls: list = field(default_factory=list)

    def to_json(self) -> str:
        data = asdict(self)
        data["seen"] = {label: library_tools.to_json(item) for label, item in self.seen.items()}
        return json.dumps(data, ensure_ascii=False, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> AgentWork:
        data = json.loads(text)
        data["messages"] = messages_from_rows(data["messages"])
        data["seen"] = {label: library_tools.from_json(item) for label, item in data["seen"].items()}
        return cls(**data)


def run(model, matter, *, dispute, heading, question, tools, offered, effort=None, tier: Tier = Tier.HARD,
        today: date | None = None, work: AgentWork | None = None, save=None, stopping=None) -> Handback:
    """Run one search agent from where its work stands until it hands back. tools: the turn's library_tools.LibraryTools.
    offered: the one list of moves the lead is offered (lead.offered), this agent's move among them. save(work) is called after
    every move; stopping() -> True when the advocate pressed Stop."""
    today = today or date.today()
    work = work or AgentWork(dispute, heading, question)
    head = matter.text.rstrip() + "\n\n"
    tail = [words.SEARCH_AGENT, words.TODAY.format(today=today.isoformat()),
            words.QUESTION_SENT.format(heading=heading, question=question)]
    prompt = Prompt(user=head + "\n\n".join(tail), system=words.SHARED, operation="engine.search_agent", effort=effort,
                    cache_through=len(head))
    own = moves()
    if not {definition.name for definition in own} <= {definition.name for definition in offered}:
        raise ValueError("A search agent is offered the one list of moves, its hand-back among them")
    readable = {definition.name for definition in tools.definitions}
    while True:
        if stopping is not None and stopping():
            raise Paused("stopped", work)
        at_bound = work.moves >= MOST_MOVES - 1 or _reading(work) >= MOST_READING
        if at_bound and not work.bound_reached:
            work.bound_reached = True
            work.messages.append(ToolMessage("user", words.AGENT_BOUND))
        result = call_model(model, prompt, own if at_bound else offered, tier, work, agent="search_agent")
        if work.opening is None:
            work.opening = result.usage.tokens_in
        work.moves += 1
        work.messages.append(ToolMessage("assistant", result.text or "", calls=result.calls, carried=result.carried))
        handback = None
        for call in result.calls:
            if call.name == HAND_BACK:
                receipt, handback = _hand_back(call, work)
            elif call.name in readable:
                try:
                    read = tools.read(call.name, call.arguments)
                except LawUnavailable as exc:
                    raise Paused("law_unreachable", work) from exc
                for item in read.shown:
                    work.seen[item.label] = library_tools.merge(work.seen.get(item.label), item)
                receipt = read.text
            else:
                receipt = words.NOT_YOUR_MOVE
            if receipt is not None:
                work.messages.append(ToolMessage("tool", receipt, call_id=call.call_id))
        if save is not None:
            save(work)
        if handback is not None:
            return handback


def _reading(work):
    """The tokens of the agent's own reading: what its latest answered call read beyond its opening."""
    read = [call["tokens_in"] for call in work.calls if call["failed"] is None and call["tokens_in"] is not None]
    return read[-1] - work.opening if read and work.opening is not None else 0


def _hand_back(call, work):
    """The agent's hand-back: what the agent is told and the Handback. Where it named labels it was never shown and has not yet
    been told, it is told which (D498 (2)) and there is no Handback; otherwise its work ends and it is told nothing."""
    asked = call.arguments["passages"]
    unknown = list(dict.fromkeys(item["label"] for item in asked if item["label"] not in work.seen))
    if unknown and not work.corrected:
        work.corrected = True
        return words.NOT_SHOWN.format(labels=", ".join(unknown)), None
    why = {}
    for item in asked:
        if item["label"] in work.seen:
            why.setdefault(item["label"], []).append(item["why"].strip())
    passages = tuple((label, " ".join(reasons), library_tools.show(work.seen[label])) for label, reasons in why.items())
    return None, Handback(passages, call.arguments["not_found"], call.arguments["not_read"], tuple(unknown), tuple(work.calls))
