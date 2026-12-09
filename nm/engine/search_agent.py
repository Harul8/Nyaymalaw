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
from dataclasses import asdict, dataclass, field, replace
from datetime import date

from nm.engine import instructions as words
from nm.engine import library_tools
from nm.engine.lead import Handback, Paused, call_model, messages_from_rows, unanswered
from nm.engine.library import JUDGMENT, LawUnavailable, paragraph_key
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
        today: date | None = None, work: AgentWork | str | None = None, save=None, stopping=None) -> Handback:
    """Run one search agent from where its work stands until it hands back. tools: the turn's library_tools.LibraryTools.
    offered: the one list of moves the lead is offered (lead.offered), this agent's move among them. work: its work so far, or
    as the lead kept it (AgentWork.to_json) on Continue (R4.10): every move of its last proposal left without a result - the
    request that failed included - is carried out before it is called again, so no model call is repeated (D490 (3)). save(work)
    is called after every move; stopping() -> True when the advocate pressed Stop."""
    today = today or date.today()
    work = AgentWork.from_json(work) if isinstance(work, str) else work or AgentWork(dispute, heading, question)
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
        calls = unanswered(work.messages)
        if not calls:
            at_bound = work.moves >= MOST_MOVES - 1 or _reading(work) >= MOST_READING
            if at_bound and not work.bound_reached:
                work.bound_reached = True
                work.messages.append(ToolMessage("user", words.AGENT_BOUND))
            result = call_model(model, prompt, own if at_bound else offered, tier, work, agent="search_agent")
            if work.opening is None:
                work.opening = result.usage.tokens_in
            work.moves += 1
            work.messages.append(ToolMessage("assistant", result.text or "", calls=result.calls, carried=result.carried))
            calls = result.calls
        handback = None
        for call in calls:
            if call.name == HAND_BACK:
                try:
                    receipt, handback = _hand_back(call, work, tools)
                except LawUnavailable as exc:
                    raise Paused("law_unreachable", work) from exc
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


def _hand_back(call, work, tools):
    """The agent's hand-back: what the agent is told and the Handback. Where it named labels, or paragraphs of a judgment, it was
    never shown and has not yet been told, it is told which, once (D498 (2), D500) and there is no Handback; otherwise its work
    ends and it is told nothing. A judgment it names paragraphs of goes to the lead as those paragraphs, whole: each is read from
    the library, since a search may have shown a long one only in part (D489); one it names none of, as all it was shown; a
    provision, as it was shown. A named paragraph still never shown is dropped and recorded, and a
    judgment left with none of the paragraphs it named is dropped with them."""
    asked = call.arguments["passages"]
    unknown = list(dict.fromkeys(item["label"] for item in asked if item["label"] not in work.seen))
    why, named = {}, {}
    for item in asked:
        label = item["label"]
        if label in work.seen:
            why.setdefault(label, []).append(item["why"].strip())
            if work.seen[label].kind == JUDGMENT:
                named.setdefault(label, []).extend(name.strip() for name in item["paragraphs"] if name.strip())
    named = {label: list(dict.fromkeys(names)) for label, names in named.items() if names}
    unshown = {label: [name for name in names if not _shown_paragraph(work.seen[label], name)] for label, names in named.items()}
    unshown = {label: names for label, names in unshown.items() if names}
    if (unknown or unshown) and not work.corrected:
        work.corrected = True
        told = [words.NOT_SHOWN.format(labels=", ".join(unknown))] if unknown else []
        if unshown:
            told.append(words.PARAGRAPHS_NOT_SHOWN.format(
                paragraphs="; ".join(f"[{label}] {', '.join(names)}" for label, names in unshown.items())))
        return "\n".join(told), None
    passages, dropped = [], []
    for label, reasons in why.items():
        item = work.seen[label]
        if label in named:
            dropped += [(label, name) for name in unshown.get(label, ())]
            kept = {paragraph_key(name): name for name in named[label] if name not in unshown.get(label, ())}
            if not kept:
                continue
            item = replace(item, pieces=tuple(piece for piece in item.pieces if paragraph_key(piece.place) in kept))
            for name in kept.values():
                for whole in tools.read("read_judgment", {"label": label, "paragraph": name, "around": 0}).shown:
                    if whole.label == label:
                        item = library_tools.merge(item, whole)
        passages.append((label, " ".join(reasons), library_tools.show(item)))
    return None, Handback(tuple(passages), call.arguments["not_found"], call.arguments["not_read"], tuple(unknown),
                          tuple(work.calls), dropped_paragraphs=tuple(dropped))


def _shown_paragraph(item, name):
    """Whether the agent was shown this paragraph of the judgment, by the rule the library reads a paragraph by (D500)."""
    return paragraph_key(name) in {paragraph_key(piece.place) for piece in item.pieces if piece.place}
