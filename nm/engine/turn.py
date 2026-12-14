"""One turn of the new engine, put together from the application's ports (Revamped build plan R8.1, with the first part of
R8.2; D520, 14 Dec 2026).

A message sent: the turn is opened in the kept conversation store - one already saved comes back exactly as saved (P46) - the
matter is read from the saved turns, the message and its papers (R3.1), the case file and passage labels go on from the last
saved turn (D523), and the lead is run (R4.2) with one Library for the turn (R3.3), the library's tools, the search agents (R4.3), the review (R6.1) and, where it is switched on, opposing counsel
(R4.4), every call on the turn's own model (D294, D470). The lead's work is sealed beside the conversation after every move and
as the turn pauses (conversation.hold_work), so that a Stop, a pause or a restart loses nothing. When the lead has spoken and NM
waits, the turn is committed in one write: the messages shown in it, in order, as the page's plain parts (released), the work,
and the records D477 names; that write marks the conversation as the new engine's (D481) and lets the kept work go.

A turn that pauses raises TurnPaused naming why (lead.Paused's); the server says it to the advocate in plain words (R7.6, the
least of it). Continue (continue_turn) runs it again from the kept work (R4.10).

NOT HERE YET (D520 (6)): the advocate's answers in the questions window and messages sent while NM works (R8.3 gives lead.run
its arriving), progress lines (R7.1), the layout of each kind of message, its sources opening and the closing line (R7.2,
R7.3), the conversation's title, and NM's code version among D477's records (with hosting, R10.5).
"""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import date

from nm.core_engine import conversation
from nm.core_engine.conversation import ConversationRefused
from nm.engine import checks as code_checks
from nm.engine import counsel, lead, review, search_agent
from nm.engine import instructions as words
from nm.engine.library import Library
from nm.engine.library_tools import LibraryTools
from nm.engine.matter import read_matter
from nm.shared import clock_contracts

#: A new message while the work of an earlier one is kept (D520): that one is finished first.
KEPT_FIRST = "NM kept the work on your last message, which stopped part-way. Press Continue to finish it first."
NOTHING_TO_CONTINUE = "There is no answer that stopped part-way to continue here."
#: D481: a conversation the new engine did not make is kept and not shown, and takes no message.
KEPT_NOT_SHOWN = "This conversation is kept but not shown."

#: The page's plain parts for each message (R7.2's least): the headings D450 and D463 give, in the page's own words.
HEADINGS = {"understood": "What I understood", "questions": "Before I research", "case_file": "The disputes as I see them",
            "first_thing": "In short", "need_from_you": "What I need from you"}


class TurnPaused(Exception):
    """The turn paused with its work kept beside its conversation: why (lead.Paused's), and which conversation and turn."""

    def __init__(self, why: str, *, chat_id: str, turn_id: str):
        super().__init__(why)
        self.why, self.chat_id, self.turn_id = why, chat_id, turn_id


def send(store, model, *, search, advocate_id, turn_id, message, chat_id=None, expected_version=None, documents=(),
         choice=(), effort=None, session_current, cases=None, citing_index=None, opposing_on=False, stopping=None,
         today: date | None = None) -> dict:
    """A message sent (D520 (1)): the released response, as conversation.commit_turn saved it. The same message sent again
    while its work is kept goes on from that work; another is refused until it is finished (KEPT_FIRST). search: the held-law
    search (retrieval.HybridSearcher, as the application polices it); cases: the case identity index; citing_index: the reverse
    citation index, where one is built. documents: the papers sent with it (documents.turn_material). choice: what the
    advocate chose that is not the default, as (name, value) pairs. effort: the effort every call is sent with (None: the
    default)."""
    context = conversation.open_turn(store, advocate_id=advocate_id, message=message, turn_id=turn_id, chat_id=chat_id,
                                     expected_version=expected_version, documents=documents, choice=choice)
    shown(context.matter)
    if context.replay is not None:
        return context.replay
    kept = _kept(context.matter)
    if kept is not None and kept["turn_id"] != turn_id:
        raise ConversationRefused(KEPT_FIRST, code="turn_kept")
    if kept is not None and kept["request"] != context.request:
        raise ConversationRefused("This request identity belongs to a different message.", code="request_conflict",
                                  committed="not_committed")
    work = lead.Work.from_json(json.dumps(kept["work"])) if kept is not None else carried(context.rows)
    return _worked(store, model, context, work, search=search, cases=cases, citing_index=citing_index, effort=effort,
                   session_current=session_current, opposing_on=opposing_on, stopping=stopping, today=today)


def continue_turn(store, model, *, search, advocate_id, chat_id, turn_id, session_current, effort=None, cases=None,
                  citing_index=None, opposing_on=False, stopping=None, today: date | None = None) -> dict:
    """Continue (R4.10, D520 (4)): the turn whose work is kept runs again from it - the same message, papers and choice, as
    kept - and is committed once NM waits. ConversationRefused where this conversation keeps no work for that turn."""
    matter_id = conversation.chat_matter_id(advocate_id, chat_id)
    try:
        matter = store.load_for(matter_id, advocate_id)
    except (OSError, ValueError) as exc:
        raise ConversationRefused("The conversation could not be loaded reliably.") from exc
    if matter is None:
        raise ConversationRefused(NOTHING_TO_CONTINUE, status=404, code="nothing_to_continue")
    shown(matter)
    kept = _kept(matter)
    if kept is None or kept["turn_id"] != turn_id:
        raise ConversationRefused(NOTHING_TO_CONTINUE, status=404, code="nothing_to_continue")
    context = conversation.open_turn(store, advocate_id=advocate_id, message=kept["message"], turn_id=turn_id,
                                     chat_id=chat_id, documents=kept["documents"],
                                     choice=tuple(tuple(pair) for pair in kept["choice"]))
    if context.replay is not None:
        return context.replay
    if kept["request"] != context.request:
        raise ConversationRefused("The kept work belongs to a different message.", code="request_conflict",
                                  committed="not_committed")
    return _worked(store, model, context, lead.Work.from_json(json.dumps(kept["work"])), search=search, cases=cases,
                   citing_index=citing_index, effort=effort, session_current=session_current, opposing_on=opposing_on,
                   stopping=stopping, today=today)


def kept_turn(matter):
    """The turn whose work this conversation keeps, for the page (R7.6's least) and Continue: {"turn_id", "message",
    "documents", "choice" (what the advocate chose, as [name, value] pairs), "paused" (why it paused, or None where the server
    stopped under it), "elements" (the messages it had shown, as released)}, or None."""
    kept = _kept(matter)
    if kept is None:
        return None
    return {"turn_id": kept["turn_id"], "message": kept["message"], "documents": kept["documents"],
            "choice": kept["choice"], "paused": kept["paused"], "elements": released(lead.Work.from_json(json.dumps(kept["work"])))}


def carried(rows) -> lead.Work:
    """The work a new message starts with (D523): the case file and the library's label table as the last saved turn left them,
    so that the lead is shown each dispute under its label and a passage keeps its label for the whole conversation. Everything
    else in a turn's work is that turn's own."""
    for row in reversed(rows):
        for kept in reversed(row.get("work") or ()):
            if isinstance(kept, dict) and isinstance(kept.get("case_file"), dict):
                return lead.Work(case_file=deepcopy(kept["case_file"]), labels=deepcopy(kept.get("labels") or []))
    return lead.Work()


def shown(matter):
    """D481: only a conversation the new engine made - or one this message begins - is worked on; any other is kept and not
    shown, and nothing of it is read further."""
    if matter.version and not conversation.made_by_new_engine(matter):
        raise ConversationRefused(KEPT_NOT_SHOWN, status=404, code="kept_not_shown")


def _kept(matter):
    try:
        return conversation.work_of(matter)
    except ValueError as exc:
        raise ConversationRefused("The kept work on this conversation could not be read reliably.") from exc


def _worked(store, model, context, work, *, search, cases, citing_index, effort, session_current, opposing_on, stopping,
            today):
    """Run the lead from where the work stands until NM waits, then commit the turn."""
    today = today or clock_contracts.today()
    matter = read_matter(context.rows, turn_id=context.turn_id, message=context.message, documents=context.documents)
    library = Library(search, cases, citing_index=citing_index)
    reader = LibraryTools(library)
    holder = {"context": context}

    def saved(done):
        if not session_current():
            raise ConversationRefused("Sign in again before continuing.", status=401)
        holder["context"] = conversation.hold_work(store, holder["context"], json.loads(done.to_json()))

    def searching(*, dispute, heading, question, offered, work=None):
        return search_agent.run(model, matter, dispute=dispute, heading=heading, question=question, tools=reader,
                                offered=offered, effort=effort, today=today, work=work, stopping=stopping)

    def reviewing(*, kind, message, case_file, law, arrived, earlier, offered, coverage=None, work=None):
        return review.run(model, matter, kind=kind, message=message, case_file=case_file, law=law, arrived=arrived,
                          earlier=earlier, offered=offered, coverage=coverage, effort=effort, today=today, work=work,
                          stopping=stopping)

    def opposing(*, dispute, heading, entry, law, offered, work=None):
        return counsel.run(model, matter, dispute=dispute, heading=heading, entry=entry, law=law, tools=reader,
                           offered=offered, effort=effort, today=today, work=work, stopping=stopping)

    try:
        done = lead.run(model, matter, work, library=library, reader=reader, search=searching,
                        opposing=opposing if opposing_on else None, review=reviewing,
                        others=others(opposing_on), effort=effort, today=today, stopping=stopping,
                        save=saved, asked_before=asked_before(context.rows))
    except lead.Paused as paused:
        # The lead kept its work as it paused; why is kept with it, so that the conversation says why (R7.6).
        holder["context"] = conversation.hold_work(store, holder["context"], json.loads(work.to_json()), paused=paused.why)
        raise TurnPaused(paused.why, chat_id=context.chat_id, turn_id=context.turn_id) from paused
    records = {"labels": matter.label_map(), "stores": library.stores(), "instructions": fingerprints()}
    return conversation.commit_turn(store, holder["context"], elements=released(done), activities={}, records=records,
                                    work=[json.loads(done.to_json())], metrics=metrics(done, context.choice, effort),
                                    session_current=session_current)


def others(opposing_on) -> tuple:
    """The other roles' moves in the one list every agent is offered (D496 (2)): the search agent's and the reviewer's, and
    counsel's where it is switched on for the turn."""
    return (*search_agent.moves(), *review.moves(), *(counsel.moves() if opposing_on else ()))


def asked_before(rows) -> list[str]:
    """The questions NM asked in the conversation's earlier turns, by their words (D517 (2)), from each saved turn's work."""
    asked = []
    for row in rows:
        for kept in row.get("work") or ():
            if isinstance(kept, dict) and isinstance(kept.get("spoken"), list):
                asked += code_checks.asked_in(kept["spoken"])
    return asked


def fingerprints() -> dict:
    """D477: the fingerprint of the words each role was given, the shared words with its own, and of every word the engine
    says to the model."""
    def of(text):
        return hashlib.sha256(text.encode("utf8")).hexdigest()
    return {**{role: of(words.SHARED + "\n" + text) for role, text in words.ROLES.items()}, "all": of(words.ALL_WORDS)}


def metrics(done, choice, effort) -> dict:
    """What the turn's calls came to (R4.15, lead.accounts), with the model and effort chosen, as the turn's line reads them."""
    accounts = lead.accounts(done.calls)
    turn = accounts["turn"]
    return {"model": dict(choice).get("model"), "effort": effort, "accounts": accounts,
            "llm_calls": turn["calls"], "cost_usd": turn["cost_usd"]}


def released(done) -> list[dict]:
    """The messages shown in this turn, in order, as the page's plain parts (R7.2's least): each part under the heading D450
    and D463 give it, a dispute under its heading from the case file, every line as the lead wrote it and code released it."""
    headings = {label: entry.get("heading", label) for label, entry in done.case_file.items()}
    out = []
    for spoken in done.spoken:
        out += _message(spoken["kind"], spoken["data"], headings)
    return out


def _message(kind, data, headings):
    parts = []
    if kind in ("read_back", "full_advice"):
        parts += _headed("understood", data.get("understood"))
    if kind == "read_back":
        parts += _headed("questions", [_question(q) for q in data.get("questions") or ()])
        parts += _headed("case_file", [_dispute_line(entry) for entry in data.get("case_file") or ()])
    if kind == "dispute_findings":
        parts.append(_part("SUBHEAD", headings.get(data.get("dispute"), data.get("dispute", ""))))
        for key in ("law_and_facts", "strong_and_weak", "other_side"):
            parts += _lines(data.get(key))
        parts += _lines([_time_limit(limit) for limit in data.get("time_limits") or ()])
        parts += _headed("need_from_you", [_question(q) for q in data.get("need_from_you") or ()])
        parts += _lines(data.get("next"))
    if kind == "ask_questions":
        parts += _lines([_question(q) for q in data.get("questions") or ()])
    if kind == "short_answer":
        parts += _lines([f"{passage.get('label', '')}: {passage.get('says', '')}".strip(": ")
                         for passage in data.get("passages") or ()])
    if kind == "full_advice":
        parts += _headed("first_thing", data.get("first_thing"))
        for dispute in data.get("disputes") or ():
            parts.append(_part("SUBHEAD", headings.get(dispute.get("dispute"), dispute.get("dispute", ""))))
            for key in ("to_do", "have_ready", "advice", "could_go_wrong"):
                parts += _lines(dispute.get(key))
            parts += _lines(dispute.get("next_steps"))
            parts += _lines([_time_limit(limit) for limit in dispute.get("time_limits") or ()])
        parts += _headed("need_from_you", [_question(q) for q in data.get("need_from_you") or ()])
    # The lines code put after the message - a point held back, a dispute not covered (lead.hold_back, hold_back_failures,
    # not_covered) - as they were released.
    parts += _lines(data.get("not_put_right"))
    return parts


def _part(kind, text):
    return {"kind": kind, "text": str(text)}


def _lines(value) -> list[dict]:
    if value is None or value == "" or value == []:
        return []
    items = value if isinstance(value, list) else [value]
    return [_part("TEXT", item) for item in items if isinstance(item, str) and item.strip()]


def _headed(key, value) -> list[dict]:
    lines = _lines(value)
    return [_part("HEADING", HEADINGS[key]), *lines] if lines else []


def _question(question) -> str:
    if isinstance(question, str):
        return question
    text = question.get("question", "")
    why = question.get("why", "")
    return f"{text} ({why})" if why else text


def _dispute_line(entry) -> str:
    heading, question = entry.get("heading", ""), entry.get("question", "")
    return f"{heading}: {question}" if heading and question else heading or question


def _time_limit(limit) -> str:
    said = f"{limit.get('step', '')}: last day {limit.get('last_day', '')}"
    if isinstance(limit.get("days_left"), int):
        said += f", {limit['days_left']} days left"
    return said + (f" ({limit['provision']})" if limit.get("provision") else "")
