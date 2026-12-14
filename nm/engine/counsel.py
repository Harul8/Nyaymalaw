"""Opposing counsel, on trial (Revamped build plan R4.4; D466, D494, D502, D503; 9 Dec 2026).

The lead may send counsel for the other side on one dispute. It is the same model at the turn's effort, and its calls open
exactly as every agent's do - the shared words (D494), the whole matter marked for the cache, the one list of moves (D496 (2)) -
and then its own approved words, today's date, the dispute as the lead's case file holds it now and the held law already before
the lead, in held words under the same labels (D502 (1)). It searches the library itself with the same tools, sends no agents
and does not see the lead's working. Everything it argues is its own: the other side's points, the authorities that favour them
and what in the advocate's own papers undercuts the advocate.

Its hand-over names passages by label and places by their page or message label. Code checks each, as for a search agent: a
label or paragraph counsel was never shown, or a place the matter does not hold, is named back once, then dropped and recorded
(D502 (2)). Each passage kept goes before the lead in the held words counsel was shown (search_agent.held). It works by the
search agent's loop (search_agent.work_on): the same bound, failures and pauses, its work kept for Continue (D502 (3)).

Counsel is offered only where it is switched on (D502 (4)): switched_on() reads the server setting, once per turn, and whoever
composes the turn (R8.1) then gives the lead counsel (lead.run's opposing) and puts counsel's move in the one list (moves()).
It is kept only if R10.1's measure shows it brings out what the lead and the reviewer miss, at a cost within D455 E (D466).
"""
from __future__ import annotations

import json
import os
from datetime import date

from nm.engine import instructions as words
from nm.engine import library_tools
from nm.engine.lead import OtherSidesCase
from nm.engine.search_agent import AgentWork, correction, held, not_shown, work_on
from nm.shared import clock_contracts
from nm.shared.model_port import Prompt, Tier, ToolDefinition

#: D502 (4): the server setting that switches counsel on, "on"; anything else, or none, leaves it off.
SWITCH = "NM_OPPOSING_COUNSEL"


def switched_on(environ=None) -> bool:
    """Whether counsel is switched on for a turn: read once as the turn begins, so the one list stays the same within it."""
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() == "on"


def moves() -> tuple[ToolDefinition, ...]:
    """Counsel's own move, offered to every agent as part of the one list while counsel is switched on (D496 (2))."""
    return tuple(ToolDefinition(name, move["description"], move["parameters"]) for name, move in words.COUNSEL_MOVES.items())


def run(model, matter, *, dispute, heading, entry, law, tools, offered, effort=None, tier: Tier = Tier.HARD,
        today: date | None = None, work: AgentWork | str | None = None, save=None, stopping=None) -> OtherSidesCase:
    """Run counsel on one dispute from where its work stands until it hands over the other side's case. entry: the dispute's
    case-file entry as the lead holds it now. law: each provision and judgment before the lead (library Shown items, as the lead
    keeps them), which counsel is given and may cite. tools: the turn's library_tools.LibraryTools. offered: the one list of
    moves (lead.offered), counsel's move among them. work: its work so far, or as the lead kept it (AgentWork.to_json) on
    Continue - what it was sent is kept with it, so it goes on exactly as it began. save(work) is called after every move;
    stopping() -> True when the advocate pressed Stop."""
    today = today or clock_contracts.today()
    work = AgentWork.from_json(work) if isinstance(work, str) else work
    if work is None:
        sent = [words.DISPUTE_SENT.format(heading=heading, entry=json.dumps(entry, ensure_ascii=False, indent=1)),
                words.LAW_BEFORE_LEAD.format(passages="\n\n".join(library_tools.show(item) for item in law)) if law
                else words.NO_LAW_YET]
        work = AgentWork(dispute, heading, "\n\n".join(sent), seen={item.label: item for item in law})
    head = matter.text.rstrip() + "\n\n"
    tail = [words.OPPOSING_COUNSEL, words.TODAY.format(today=today.isoformat()), work.question]
    prompt = Prompt(user=head + "\n\n".join(tail), system=words.SHARED, operation="engine.opposing_counsel", effort=effort,
                    cache_through=len(head))
    places = set(matter.places)
    return work_on(model, prompt, work, own=moves(), offered=offered, tools=tools, bound=words.COUNSEL_BOUND,
                   agent="opposing_counsel", tier=tier, save=save, stopping=stopping,
                   hand_back=lambda call, kept: _hand_over(call, kept, tools, places))


def _hand_over(call, work, tools, places):
    """Counsel's hand-over: what counsel is told and the OtherSidesCase. Where it named labels or paragraphs it was never shown,
    or places the matter does not hold, and has not yet been told, it is told which, once, and there is no case; otherwise its
    work ends. Each point is kept as counsel put it, with each passage as held() gives it and each place the matter holds."""
    points = call.arguments["points"]
    unknown, missing = not_shown([passage for point in points for passage in point["passages"]], work.seen)
    unheld = list(dict.fromkeys(place["place"] for point in points for place in point["places"] if place["place"] not in places))
    if (unknown or missing or unheld) and not work.corrected:
        work.corrected = True
        told = correction(unknown, missing)
        if unheld:
            told.append(words.PLACES_NOT_HELD.format(places=", ".join(unheld)))
        return "\n".join(told), None
    kept, dropped, shown = [], [], {}
    for point in points:
        passages = []
        for passage in point["passages"]:
            if passage["label"] not in work.seen:
                continue
            item, lost = held(passage["label"], passage["paragraphs"], work.seen, tools)
            dropped += lost
            if item is None:
                continue
            shown[item.label] = library_tools.merge(shown.get(item.label), item)
            passages.append((passage["label"], passage["why"].strip(), library_tools.show(item)))
        undercut = tuple((place["place"], place["why"].strip()) for place in point["places"] if place["place"] in places)
        kept.append((point["point"].strip(), tuple(passages), undercut))
    return None, OtherSidesCase(tuple(kept), call.arguments["not_found"], call.arguments["not_read"], tuple(unknown),
                                tuple(dict.fromkeys(dropped)), tuple(unheld), tuple(work.calls),
                                tuple(library_tools.to_json(item) for item in shown.values()))
