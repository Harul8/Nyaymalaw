"""One authenticated turn owns preparation, bounded repair, release and the check of what it saves.

Drafts and reviewer judgments cannot write matter facts or announce execution.
The sealed conversation owner commits the exact checked answer and its evidence
together. This initial flow performs read-only research; record editing is separate.
A saved answer is checked once, when it is saved, and read back exactly as saved: reopening
never rebuilds it (owner decision P46, 24 Oct 2026).
"""
from __future__ import annotations

import logging
import re
import threading
import time

from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone

from nm.core_engine import answer_sections, answer_sources, calculation, case_gathered, checklist, estimates, follow_up, questions
from nm.core_engine import drafting, reasoning, replay_scope, research, response_rendering, response_writer
from nm.core_engine import steps as stepwise, tentative, titles, understanding
from nm.core_engine.calls import CorrectionUnavailable, OwnRequestRejected, ReleaseWithheld, StopRequested, TurnCalls
from nm.core_engine.conversation import (
    ConversationRefused, TurnContext, asking_of, chat_matter_id, checked_rows, commit_turn, committed_version, digest,
    drop_asking, drop_shown, hold_asking, hold_shown, hold_title, open_turn, sent, shown_of, steering_of, stored_chat, title_of,
)
from nm.shared.external_ai_contracts import ModelPermissionRefused
from nm.shared.model_config import DEFAULT_TURN_MODEL
from nm.shared.egress_contracts import EgressRefused
from nm.shared.model_port import USAGE_LIMIT_MESSAGE, ContextOverflow, ModelError, SchemaViolation, Tier, UsageLimitReached
from nm.shared.store_port import StaleWrite
from nm.shared.text_contracts import snippet
from nm.shared.turn_attempt_port import AttemptRefused, TurnAttemptPort

LEGACY_CONTRACT = "core_turn_v1"
log = logging.getLogger(__name__)
#: v2 with authority evidence; v3 adds the time limits worked out (item 9, 15 Oct 2026).
AUTHORITY_CONTRACT = "core_turn_v2"
CALCULATION_CONTRACT = "core_turn_v3"
#: v4 records what was released (owner decision, 17 Oct 2026; gate G-SECTION): the
#: sections held back after the rewrites, with the date findings that held them, or None.
RELEASE_CONTRACT = "core_turn_v4"
#: v4 saving the matter's checklist with the turn as its current records, re-derived
#: exactly from the turn's own activity when it is reopened (owner decisions, 17 Oct 2026).
RECORDS_CONTRACT = "core_turn_v5"
#: v6 (owner decisions P25-P27, 19 Oct 2026; plan AN.2): answered dispute by dispute. The
#: activity keeps each section's last reviewed draft, its trimmed versions with their own
#: reviews, why a note stands in its place where nothing of it survived, any correction
#: after the check across the sections, that check, and the overview; reopening re-derives
#: each from them (answer_sections.validate). Nothing is withheld whole for what a review
#: finds.
BY_DISPUTE_CONTRACT = "core_turn_v6"
#: v7 (owner decision P29, 20 Oct 2026): v6 reviewed under review v10, each section, correction
#: and overview also keeping what code refused of what the writer or the review returned, and a
#: draft code admitted that no review could be completed for, each with why (answer_sections.KEPT).
KEPT_CONTRACT = "core_turn_v7"
#: v8 (owner decisions P39-P45, 24 Oct 2026; plan AN.6): v7 written for the advocate and laid
#: out as they read it - each section by writer v13 and reviewed by review v11, the overview by
#: writer v13 - and rendered as v18.
PRESENTED_CONTRACT = "core_turn_v8"
#: v9 (plan AN.28, D2, 31 Oct 2026): v8 whose sections and overview are written by writer v14 and
#: reviewed by review v12 - only the paragraphs at fault go back to the writer for a second look, and
#: what still fails is blocked sentence by sentence, never with its paragraph or section - each part
#: keeping its second looks (answer_sections.LOOKS), and rendered as v19.
LOOKED_CONTRACT = "core_turn_v9"
#: v10 (plan AN.35, D31; pieces 35c2-35c3b): v9 whose dispute sections each keep what makes their case stronger
#: (answer_sections.CASE), set out beside the section's writing from research v15; its sections are written by writer v15, which
#: writes no checklist, and the answer is rendered as v20, the case beside each section.
CONTRACT = "core_turn_v10"
#: The turns answered dispute by dispute.
SECTIONED = (BY_DISPUTE_CONTRACT, KEPT_CONTRACT, PRESENTED_CONTRACT, LOOKED_CONTRACT, CONTRACT)
#: The turns that keep what code refused (P29): v7 on.
_KEEPS = (KEPT_CONTRACT, PRESENTED_CONTRACT, LOOKED_CONTRACT, CONTRACT)
#: The turns whose parts keep their second looks (AN.28): v9 on.
_LOOKS = (LOOKED_CONTRACT, CONTRACT)
#: The rendering each turn answered dispute by dispute was saved with.
_RENDERINGS = {BY_DISPUTE_CONTRACT: "core_response_rendering_v17", KEPT_CONTRACT: "core_response_rendering_v17",
               PRESENTED_CONTRACT: "core_response_rendering_v18", LOOKED_CONTRACT: "core_response_rendering_v19",
               CONTRACT: "core_response_rendering_v20"}
_RELEASED = (RELEASE_CONTRACT, RECORDS_CONTRACT)
EXECUTION = research.EXECUTION
_ACTIVITY_FIELDS = {"contract", "interpretation", "research", "sources", "draft",
                    "review", "execution", "rendering_contract"}
_SECTIONED_FIELDS = {"contract", "interpretation", "research", "sources", "execution", "calculation",
                     "rendering_contract", "sections", "cross_check", "overview"}
#: Plan AN.67 (23d2, 23d5): what the current version's answer may also be saved with - its drafts, and code's words on a draft the
#: message asked for that was not written.
_DRAFTED = {"drafts", "drafts_said"}


#: Receipts describe what this code did, never whether the request is fulfilled (research owns them).
execution_record = research.execution
#: Said above an answer the usage ran out part-way through (plan AN.37, D46): the owner's words of P51, then what was kept.
STOPPED_FOR_USAGE = (USAGE_LIMIT_MESSAGE + " NM stopped part-way through this answer: the parts it had finished and checked "
                     "are below, and the rest are marked as not finished.")
#: Why an answer stopped part-way, in code's own words, by the code the turn keeps with what it finished (plan AN.41, D69). Said in
#: red in the conversation with Continue and Discard; said above the answer once it is saved as it stopped (D71).
STOPS = {
    "interrupted": "NM was restarted while it worked on this message.",
    "signed_out": "Your sign-in ended while NM was working on this message.",
    "model_permission_required": "AI data sharing is turned off for your account, so NM could not go on with this message.",
    "usage_limit": USAGE_LIMIT_MESSAGE,
    "response_unavailable": "The AI service could not be reached reliably part-way through this message.",
    "stopped": "You stopped NM part-way through this answer.",
    "not_saved": "NM finished this answer but could not save it.",
    "failed": "Something went wrong on NM's side part-way through this message.",
    # Plan AN.53 (53e3, D236): the installation refused to send what this message needed sent - a recipient not on its reviewed
    # list, or a call whose line in the outgoing-data log could not be written. Nothing was sent.
    "sending_refused": "This installation of NM could not send what this message needed sent, so nothing was sent and NM could "
                       "not go on with it.",
    # Plan AN.52 (52i, D215): the AI service rejected NM's own request - malformed, not authorised, or naming a model it does not
    # have. A fault in this installation's settings or in NM, never in the advocate's message; it is not an outage.
    "request_rejected": "The AI service rejected NM's own request. That is a fault in how this installation of NM is set up, or "
                        "in NM, and not in your message; NM could not go on with it.",
    # Plan AN.48 (D134): a matter worked step by step stops for the advocate's go-ahead after each step; Done before any analysis
    # was written saves it as it stands (48a3).
    # Plan AN.62 (D370): the answer, or the whole read-back, was withheld. Nothing of it is kept; what the advocate sent is.
    "answer_withheld": "The work NM did on this just now was not sufficiently reliable, so none of it is shown or kept.",
    "source_unconfirmed": "A source NM would have relied on does not match NM's own record of it, so none of the work NM did on this "
                          "just now is shown or kept.",
    "context_capacity": "This conversation and its papers are more than NM can work on at once.",
    "waiting": "NM is waiting for your go-ahead on this matter.",
    "done": "You finished this matter here.",
}
#: What each cause needs before Continue can work (D70): put right first, said with the red message.
STOP_NEEDS = {
    "signed_out": "Sign in again, then press Continue.",
    "model_permission_required": "Turn AI data sharing back on, then press Continue.",
    "usage_limit": "Continue works once more usage is available.",
    "sending_refused": "This is for whoever runs this installation to put right; Continue works once it is.",
    "request_rejected": "This is for whoever runs this installation to put right; Continue works once it is.",
    "answer_withheld": "Your message and files are saved. Continue works on it again; or send a message that narrows it, or adds a "
                       "fact or paper it may need.",
    "source_unconfirmed": "Your message and files are saved. This is for whoever runs this installation to put right; send the "
                          "message again once it is.",
    "context_capacity": "Your message and files are saved. Start a new matter with fewer papers or a shorter message.",
}
#: The stops that working on the same message again cannot clear (D370): Continue is not offered, and the attempt stays terminal.
NO_CONTINUE = ("source_unconfirmed", "context_capacity")
#: Plan AN.41 (D66, D71): a turn saved as it stopped before NM had finished any part of it - the advocate's message and files,
#: and code's words on why it stopped, with nothing of an answer.
UNANSWERED_CONTRACT = "core_turn_unanswered_v1"
#: How long a finished answer waits, at most, for the conversation's title still being written beside it (plan AN.43), in seconds.
TITLE_WAIT = 60
#: What a stopped answer says of the time limits when it stopped before they were worked out.
LIMITS_UNFINISHED = "The answer stopped before the time limits were worked out"


def stopped_said(held):
    """Code's words above an answer saved as it stopped (D71): why it stopped, and that what it finished is below."""
    why = STOPS.get((held.get("stopped") or {}).get("code") or "interrupted", STOPS["failed"])
    if "steps" in held and held["steps"]["understood"] is None:
        return why + " NM stopped before it had finished any part of an answer: your message and files are saved."
    return (why + " NM stopped part-way through this answer: the parts it had finished and checked are below, and the rest "
            "are marked as not finished.")


def _diagnosis(code, exc, calls):
    """Why a message was not answered, content-free, kept with the attempt and logged:
    the outcome, the gate or failure kind, and the stage that ended the turn. Never the
    message, a draft or the review's words (open items round, 15 Oct 2026)."""
    message = str(exc)
    kind = (message.split(":", 1)[0] if isinstance(exc, ReleaseWithheld) and message.startswith("G-")
            else "release" if isinstance(exc, ReleaseWithheld) else type(exc).__name__)
    stage = calls.calls[-1]["operation"].removeprefix("core_") if calls.calls else "none"
    return re.sub(r"[^A-Za-z0-9_-]", "_", f"{code}-{kind}-{stage}")[:80]


def _reporter(progress):
    """Stage reports for the waiting advocate; a reporting failure never fails the turn."""
    def report(stage, **detail):
        if progress is None:
            return
        try:
            progress(stage, **detail)
        except Exception:  # noqa: BLE001 - the progress display is auxiliary to the turn
            log.warning("Turn progress could not be recorded", exc_info=True)
    return report


def _needs_research(plan):
    understanding = (plan.get("proposal") or {}).get("understanding") or {}
    return understanding.get("needs_research") is True


def _restrictions(interpretation):
    """The exact words of what the advocate restricted in their latest message, as the interpretation found them (plan AN.27,
    P5); None where the interpretation did not complete cleanly - what was not established is never 'none'."""
    if (not isinstance(interpretation, dict) or interpretation.get("issues")
            or not isinstance(interpretation.get("units"), list)):
        return None
    return [unit["source"]["text"] for unit in interpretation["units"] if unit.get("kind") == "restriction"]


def understood(calls, context, searcher, report, held_acts=None):
    """The steps every answer shares: the message's interpretation and the matter's
    understanding, side by side; the research; and the time limits, worked out beside the
    search where research is needed. Returns the interpretation, the research record and
    the calculation record."""
    interpreted, plan = _interpreted(calls, context, report)
    # Time limits are worked out beside the search, only where research is needed.
    with replay_scope.Pool(max_workers=1) as pool:
        working = (pool.submit(calculation.work_out, calls, context, held_acts)
                   if held_acts is not None and _needs_research(plan) else None)
        record = research.retrieve(plan, searcher, context, model=calls, progress=report)
        limits = working.result() if working is not None else calculation.skipped()
    return interpreted, record, limits


def _interpreted(calls, context, report, early=None, interpreted=None, standing=None):
    """The message's interpretation and the matter's understanding, side by side, and the
    research plan; returns the interpretation and the plan. interpreted (plan AN.48, D175): the message's interpretation where it
    was made already, beside NM's follow-up reader - the matter is then understood from the whole conversation with it, as
    beside it, and the message is not read twice. standing (plan AN.64, D380): the proposal holding the account the plan is made on
    (research.plan)."""
    if interpreted is not None:
        if not research.carries_matter(interpreted):
            return interpreted, research.plan(calls, context, interpreted)  # the plan for no matter, without a call
        return interpreted, calls.checked("core_research_plan", lambda: research.plan(
            calls, context, progress=report, restrictions=lambda: _restrictions(interpreted), early=early, standing=standing))
    # The matter's first understanding reads the conversation itself, so it is written
    # beside the message's interpretation (owner, 18 Oct 2026, for speed); its next step
    # waits for the interpretation, which says whether there is a matter to research at all.
    decided, verdict = threading.Event(), {"carries": True}

    def wanted():
        decided.wait()
        return verdict["carries"]

    def restricted():
        decided.wait()
        return verdict.get("restrictions")

    with replay_scope.Pool(max_workers=1) as beside:
        planning = beside.submit(calls.checked, "core_research_plan",
                                 lambda: research.plan(calls, context, progress=report, wanted=wanted,
                                                       restrictions=restricted, early=early, standing=standing))
        try:
            interpreted = calls.checked("core_understanding", lambda: understanding.understand(calls, context))
            verdict["carries"] = research.carries_matter(interpreted)
            verdict["restrictions"] = _restrictions(interpreted)
        except BaseException:
            verdict["carries"] = False
            raise
        finally:
            decided.set()
        try:
            plan = planning.result()
        except Exception:
            if verdict["carries"]:
                raise
    if not verdict["carries"]:
        plan = research.plan(calls, context, interpreted)  # the plan for no matter, without a call
    return interpreted, plan


def _account_held(resume, gate, earlier):
    """Plan AN.64 (D380): the matter's account as a guided matter holds it - the proposal of the plan that holds it, the conversation
    it was made from (earlier, given which of the advocate's messages it holds) and that conversation's interpretation - checked
    again from that conversation as a saved plan is; or None, where the matter holds none told once (D372) or what it holds does not
    pass: it is then read from the whole conversation again."""
    record = (gate.go or {}).get("guided") or {}
    saved = (resume or {}).get("understood")
    if saved is None or "holds" not in record or earlier is None:
        return None
    plan = saved["plan"]
    if research.account_of((plan.get("proposal") or {}).get("understanding")) is None:
        return None
    before = earlier(record["holds"])
    try:
        if research.accept(plan["proposal"], before) != plan:
            raise ValueError("The saved account differs from its original sources")
    except _UNREADABLE as exc:
        log.warning("A saved account was not kept and is read again: %s", type(exc).__name__)
        return None
    return plan["proposal"], before, saved["interpretation"]


def _read_account(calls, context, held):
    """Guided intake's factual read-back of the whole conversation, with the message's interpretation; where an account is held
    (_account_held), that account, changed only by what the advocate has sent since it was made (D380)."""
    interpreted = calls.checked("core_understanding", lambda: understanding.understand(calls, context))
    if held is not None:
        return interpreted, research.intake(calls, context, standing=held[0], before=held[1])
    return interpreted, (research.intake(calls, context) if research.carries_matter(interpreted)
                         else research.plan(calls, context, interpreted))


def _papers(context):
    """How many papers the conversation has sent, by their names in each turn."""
    pages = context.get("documents") if isinstance(context, dict) else None
    return len({(page.get("turn_id"), (page.get("document") or {}).get("name")) for page in pages or ()})


class _Later:
    """What the writing reads of a window still open while it writes (plan AN.37, D44): the context with the answers as they
    stand, and, after its sections, what changed since they began and which disputes that touches (None: the whole answer).
    The writing waits only on the questions the model asked: those code asks (D87) are waited on by the research that asks them."""

    def __init__(self, asking, base, gate=None):
        self.asking, self.base, self.gate = asking, base, gate

    def _waited_on(self):
        return [question for question in self.asking.questions if question.get("asked_by", "model") != "code"]

    def context(self):
        return {**self.base, "answers": questions.context_answers(self.asking.questions,
                                                                  list(self.asking.answers().values()))}

    def version(self):
        return self.asking.version

    def touches(self, dispute_id):
        """Whether a question names the dispute, or names none and so touches the whole answer (D50)."""
        return any(not question["depends"] or dispute_id in question["depends"] for question in self._waited_on())

    def wait(self):
        """Until the answers, or after WAIT the defaults, stand (D39). Plan AN.48 (48d; D142, D154): step by step, a section whose
        dispute a question names is not written on a default - while an answer is still to come, the step ends here, and resumes
        once every question is answered."""
        if self.gate is not None and self.gate.asks():
            given = self.asking.answers()
            if any(given.get(question["id"], {}).get("how") not in ("answered", "late") for question in self._waited_on()):
                raise stepwise.Waiting(stepwise.ASKED)
            return
        self.asking.wait_for([question["id"] for question in self._waited_on()])

    def since(self, version):
        changed = self.asking.changed_since(version)
        if not changed:
            return None, None
        depends = [question["depends"] for question in self.asking.questions if question["id"] in changed]
        return self.context(), None if any(not names for names in depends) else {name for names in depends for name in names}


#: What an answer starting afresh keeps of earlier work: nothing.
_NOTHING_KEPT = {"understood": None, "limits": None, "parts": {}, "cases": {}, "answered": None, "drafts": {}}
_UNREADABLE = (ValueError, KeyError, TypeError, IndexError, SchemaViolation)


def _served(searcher):
    """The held library's versions as the searcher now serves them, by kind (plan AN.67, D368) -
    {} where it serves none."""
    collections = getattr(searcher, "collections", None) or {}
    return {kind: collection.revision() for kind, collection in collections.items()}


def _made_on(part, served):
    """Whether each search of a dispute's saved research was made on the held library now served
    (D368): served is its versions by kind; a kind whose version cannot be told now, or none at
    all, is not compared. The writing reads each provision a section cites back from the library
    as served and withholds the whole answer where it differs from the source researched
    (G-CORE), and a search made on another version may have found other law: so research made on
    another version is done again, not reused."""
    further = (found for _, found in research.further_searches(part))
    searches = [*part["searches"].values(), *further]
    return all(search["corpus_revisions"].get(kind) == version
               for search in searches for kind, version in (served or {}).items() if version)


def _kept(steps, context, report, *, plan=None, steered=False, served=None):
    """What an answer continuing where it stopped keeps of the steps it saved (plan AN.41, D70): each checked as a saved answer is
    checked - the plan against the conversation, each dispute's research against the plan, the time limits, each case against its
    dispute's research, and what the answer had shown as it would be saved - and kept where it passes. What does not pass, or rests
    on what did not, is done again. plan (plan AN.42, D79): the plan made again after a steer, which the research must still
    answer; the time limits and the cases are then made again, and what the answer had shown is only the words each section is
    reviewed again from. served (D368): the held library's versions now served - research made on
    another is done again."""
    kept = deepcopy(_NOTHING_KEPT)
    understood = (steps or {}).get("understood")
    if understood is None:
        return kept
    report("continuing")
    if plan is None:
        plan = understood["plan"]
        try:
            if research.accept(plan["proposal"], context) != plan:
                raise ValueError("The saved research plan differs from its original sources")
        except _UNREADABLE as exc:
            log.warning("A saved understanding was not kept and is made again: %s", type(exc).__name__)
            return kept
        kept["understood"] = (understood["interpretation"], plan)
    for dispute_id, part in steps["parts"].items():
        try:
            research.validate(part, plan, context)
        except _UNREADABLE as exc:
            log.warning("A dispute's saved research was not kept and is made again: %s", type(exc).__name__)
            continue
        if not _made_on(part, served):
            log.warning("A dispute's saved research was not kept and is made again: made on "
                        "another version of the held library")
            continue
        kept["parts"][dispute_id] = part
    if steered:
        kept["answered"] = steps["answered"]
        return kept
    if steps["limits"] is not None:
        try:
            calculation.validate(steps["limits"], context)
            kept["limits"] = steps["limits"]
        except _UNREADABLE as exc:
            log.warning("The saved time limits were not kept and are worked out again: %s", type(exc).__name__)
    # Plan AN.67 (23d2): each dispute's drafts, checked again from what they kept against its research and the time limits as kept.
    kept["drafts"] = _drafts_kept(steps.get("drafts"), context, kept["parts"], kept["limits"])
    layout = response_writer.parts({"contract": research.CONTRACT, "plan": plan})
    disputes = {dispute["id"]: dispute for dispute in ((plan.get("proposal") or {}).get("understanding") or {}).get("disputes", ())}
    for key, case in steps["cases"].items():
        index = int(key)
        dispute_id = layout[index]["dispute_id"] if index < len(layout) else None
        part = kept["parts"].get(dispute_id)
        if part is None or dispute_id not in disputes:
            continue
        try:
            case_gathered.validate_saved(case, context, part, answer_sources.build(context, part), disputes[dispute_id])
            kept["cases"][key] = case
        except _UNREADABLE as exc:
            log.warning("A dispute's saved case was not kept and is set out again: %s", type(exc).__name__)
    answered = steps["answered"]
    # A section answering one of several disputes is written from that dispute's research; any other, from all of it.
    complete = set(research.dispute_work(plan)) <= set(kept["parts"])

    def researched(saved):
        return saved["dispute_id"] in kept["parts"] if len(layout) > 1 else complete
    if answered is not None and not all(researched(saved) for saved in answered["sections"]):
        # A section written from research no longer kept is written again, and so are the check across the sections and the
        # overview, which read every section, and the corrections that check asked for.
        answered = {"sections": [{**saved, "edit": None} for saved in answered["sections"] if researched(saved)],
                    "cross_check": None, "overview": None}
    if answered is not None and kept["limits"] is not None:
        held = {"steps": {**steps, "parts": kept["parts"], "limits": kept["limits"], "answered": answered}}
        try:
            activity = interrupted(activity_of(held, context))
            with replay_scope.replaying():
                record = research.validate(activity["research"], activity["research"]["plan"], context)
                elements = response_rendering.render_sections(
                    context, record, answer_sources.build(context, record), sections=activity["sections"],
                    cross_check=activity["cross_check"], overview=activity["overview"],
                    time_limits=calculation.validate(activity["calculation"], context), contract=activity["rendering_contract"])
                validate_activity(activity, context, elements)
            kept["answered"] = answered
        except _UNREADABLE as exc:
            log.warning("What a stopped answer had shown was not kept and is written again: %s", type(exc).__name__)
    return kept


def _drafts_kept(drafts, context, parts, limits):
    """Plan AN.67 (23d2, D331): a turn's drafts, each dispute's versions checked again from what they kept (drafting.validate)
    against that dispute's research and the time limits; a dispute whose research is not kept, or a version of whose draft does
    not pass, keeps none of its drafts - the stop offers its draft again."""
    kept = {}
    for name, versions in (drafts or {}).items():
        part = stepwise.part_of({"parts": parts}, name)
        if part is None:
            continue
        try:
            kept[name] = _versions_checked(versions, context, part, limits)
        except _UNREADABLE as exc:
            log.warning("A dispute's saved draft was not kept: %s", type(exc).__name__)
    return kept


def _versions_checked(versions, context, part, limits):
    """Plan AN.67 (23d2, 23d4): one dispute's draft versions, in order, each checked again (drafting.validate) against the
    conversation as it was written from it (drafting.written_from) and the sources of that dispute's research built from it - a
    version that changes the one before checked from that one. ValueError where one does not pass."""
    checked, built = [], {}
    for version in versions:
        written = drafting.written_from(version, context)
        key = len(written.get("added", ()))
        if key not in built:
            built[key] = answer_sources.build(written, part)
        checked.append(drafting.validate(version, written, built[key], time_limits=limits,
                                         earlier=checked[-1] if checked else None))
    if not checked or len(checked) > drafting.MOST_VERSIONS:
        raise ValueError("A dispute's draft keeps between one version and the most NM keeps")
    return checked


def _validate_drafts(drafts, context, record, limits):
    """Plan AN.67 (23d2): the drafts an answer is saved with, each version checked again against its dispute's research in the
    answer's own (research.part_of) and its time limits. ValueError where one does not pass or names no dispute it researched."""
    groups = list(research.dispute_work(record["plan"]))
    if not isinstance(drafts, dict) or not drafts:
        raise ValueError("A saved answer's drafts are not of their form")
    for name, versions in drafts.items():
        dispute = groups[0] if name == stepwise.WHOLE and len(groups) == 1 else name
        if dispute not in groups or not isinstance(versions, list) or not versions:
            raise ValueError("A saved draft names no dispute the answer researched")
        _versions_checked(versions, context, research.part_of(record, dispute), limits)


def _case_of(cases, dispute, context, part, sources):
    """Plan AN.67 (D383): a dispute's checked case at a stop, as it is shown, for what its draft is written and reviewed from; None
    where the matter keeps none. dispute: None where the answer is written as a whole."""
    for case in cases:
        if case is not None and dispute in (None, case["dispute_id"]):
            return case_gathered.shown_saved(case, context, part, sources)
    return None


def _draft(calls, context, kept, name, keep, report):
    """Plan AN.67 (23d2, D331): the draft the advocate asked for at a stop, of the held template the dispute's research rests on
    (drafting.rests_on) - written from the conversation, that research as kept and the time limits kept (drafting.write) and saved
    as the dispute's draft - and the turn stops again where it was; nothing else is done. Research no longer kept, or a dispute
    already drafted, drafts nothing."""
    part = stepwise.part_of({"parts": kept["parts"]}, name)
    templates = drafting.rests_on(part) if part is not None and name not in kept["drafts"] else []
    if templates:
        report("drafting")
        sources = answer_sources.build(context, part)
        case = _case_of(kept["cases"].values(), None if name == stepwise.WHOLE else name, context, part, sources)
        record = drafting.write(calls, templates[0], context, sources, time_limits=kept["limits"], case=case)
        if keep is not None:
            keep.draft(name, record)
    else:
        log.warning("A draft was asked for that the matter, as kept, does not offer; nothing was drafted")
    raise stepwise.Waiting("written")


def _redraft(calls, context, kept, name, change, keep, report):
    """Plan AN.67 (23d4, D331): a dispute's draft changed as the advocate asked in their message - the parts the change names
    written again from the latest version, checked and reviewed (drafting.change) and saved as the draft's next version - and the
    turn stops again where it was; nothing else is done. A draft no longer kept, one with the most versions NM keeps, or one whose
    latest version is already this change (the same go-ahead run again, by Continue) is not changed."""
    part = stepwise.part_of({"parts": kept["parts"]}, name)
    versions = kept["drafts"].get(name) or []
    done = bool(versions) and (versions[-1].get("change") or {}).get("asked_in") == change["asked_in"]
    if part is not None and 0 < len(versions) < drafting.MOST_VERSIONS and not done:
        report("redrafting")
        sources = answer_sources.build(context, part)
        case = _case_of(kept["cases"].values(), None if name == stepwise.WHOLE else name, context, part, sources)
        record = drafting.change(calls, versions[-1], context, sources, parts=change["parts"],
                                 asked_in=change["asked_in"], time_limits=kept["limits"], case=case)
        if keep is not None:
            keep.draft(name, record)
    else:
        log.warning("A change was asked of a draft the matter, as kept, does not hold or keeps no more of; nothing was changed")
    raise stepwise.Waiting("written")


def _not_drafted(why, template, name=None, held=None):
    """Plan AN.67 (23d5): code's words, beneath the answer, on a document the advocate's message asked for that was not drafted -
    for one dispute (name), or for the matter. "forum" (plan AN.69, D317): a court's own petition whose request does not name the
    court its template is for - said once, for the matter, since the request and not a dispute lacks it."""
    # "held" (D366): the dispute already holds a draft of another document (held, its template) in
    # this answer.
    if why == "forum":
        return (f"{template['title']}: not drafted - your request does not name the {template['forum'][0]}, the court this "
                "template is for.")
    named, there = (f" ({name})", " for that dispute") if name else ("", "")
    return {"not_written": f"{template['title']}{named}: not drafted - no analysis{there} was written in this answer.",
            "not_read": (f"{template['title']}{named}: not drafted - it rests on {drafting.law_said(template)}, which is not "
                         f"among the law NM's research relied on{there}."),
            "held": (f"{template['title']}{named}: not drafted - this answer already holds a draft "
                     f"of {(held or {}).get('title')}{there}; ask for this document in a new "
                     "message."),
            "failed": f"{template['title']}{named}: the draft could not be written just now; the answer stands."}[why]


#: Plan AN.67 (23d5): code's words where nothing the advocate's message asked to be drafted could be.
NO_DRAFT_RESEARCH = ("NM drafted nothing you asked for: a draft rests on the law researched for a dispute, and this answer "
                     "researched none.")
NO_DRAFT_TOLD = "NM could not tell just now which document you asked to be drafted, so it drafted none; the answer stands."
NO_DRAFT_HELD = "NM drafted nothing you asked for: it holds no template for the document you asked. It can draft: {held}."
NO_DRAFT_CHECK = "NM could not check whether this instruction called for a separate editable document. The answer is available."


def _asked_drafts(calls, context, interpreted, record, sections, drafts, limits, report, keep, *, explicit=False):
    """Plan AN.67 (23d5, D331, D309): a document the advocate's message asked NM to draft (drafting.asked_drafting: the requests
    the understanding of the message marked as drafting) - which held one, and for which disputes, read by drafting.asked_for -
    drafted as a stop's draft is (_draft), for each of those disputes whose analysis this answer wrote, which has no draft yet and
    whose research rests on it (drafting.rests_on). A request naming no dispute is drafted for every dispute it fits, and said once
    where it fits none. A court's own petition (plan AN.69, D317) is drafted only where the advocate's own words in the request
    name its court - where they do not (drafting.asked_for's forum_needed) nothing is drafted and that is said once - and is
    matched to a dispute's research only as the document the request chose (rests_on's requested), never offered by itself.
    Returns (the drafts, with those written; code's words on what was not drafted). A usage limit, a stop or a refusal goes on to
    its owner; the answer stands whatever else befalls a draft."""
    requests = drafting.asked_drafting(interpreted)
    discovery = explicit and not requests
    if not requests and not discovery:
        return drafts, []
    groups = list(research.dispute_work(record["plan"]))
    if not groups and not discovery:
        return drafts, [NO_DRAFT_RESEARCH]
    plan = record["plan"]
    state = stepwise.state_of({"understood": {"plan": plan}, "parts": dict.fromkeys(groups),
                               "answered": {"sections": sections}})
    understood = ((plan.get("proposal") or {}).get("understanding") or {}).get("disputes") or []
    questions = {dispute["id"]: [question.get("question", "") for question in dispute.get("legal_questions") or ()]
                 for dispute in understood if isinstance(dispute, dict) and dispute.get("id")}
    dispute_of = ({name: groups[0] if name == stepwise.WHOLE else name for name in state["order"]} if groups else {})
    try:
        asked = drafting.asked_for(calls, requests, [
            {"id": name, "name": state["names"][name], "legal_questions": questions.get(dispute_of[name], [])}
            for name in dispute_of], original=context if discovery else None)
    except UsageLimitReached:
        raise
    except ModelError as exc:
        log.warning("Which document the message asked to be drafted could not be told: %s", type(exc).__name__)
        asked = None
    if asked is None:
        return drafts, [NO_DRAFT_CHECK if discovery else NO_DRAFT_TOLD]
    if asked.get("requested") is False:
        return drafts, []
    template = asked["template"]
    if template is None:
        return drafts, [NO_DRAFT_HELD.format(held="; ".join(held["title"] for held in drafting.held()))]
    if asked.get("forum_needed"):
        return drafts, [_not_drafted("forum", template)]
    if not groups:
        return drafts, [NO_DRAFT_RESEARCH]
    drafts, said, named = dict(drafts), [], asked["disputes"]
    for name in named or state["order"]:
        held = drafts[name][-1]["template"] if name in drafts else None
        if held is not None and held["id"] == template["id"]:
            continue  # drafted at a stop: shown with the answer as it is
        part = research.part_of(record, dispute_of[name]) if name in state["written"] else None
        why = ("not_written" if part is None else
               "not_read" if template["id"] not in {held["id"] for held in drafting.rests_on(part, requested=template["id"])}
               else None)
        # D366: a dispute holding a draft of another document is said, never passed over.
        why = "held" if why is None and held is not None else why
        if why is not None:
            if named or why == "held":
                label = None if state["whole"] else state["names"][name]
                said.append(_not_drafted(why, template, label, held=held))
            continue
        report("drafting")
        try:
            sources = answer_sources.build(context, part)
            case = next((answer_sections.case_shown(section, context, record, answer_sources.build(context, record))
                         for section in sections if (section.get(answer_sections.CASE) or {}).get("dispute_id") == dispute_of[name]),
                        None)
            drafted = drafting.write(calls, template, context, sources, time_limits=limits, case=case)
        except UsageLimitReached:
            raise
        except ModelError as exc:
            log.warning("A draft the message asked for could not be written: %s", type(exc).__name__)
            said.append(_not_drafted("failed", template, None if state["whole"] else state["names"][name]))
            continue
        drafts[name] = [drafted]
        if keep is not None:
            keep.draft(name, drafted)
    if not named and not said and not any(versions[-1]["template"]["id"] == template["id"] for versions in drafts.values()):
        said.append(_not_drafted("not_read" if state["written"] else "not_written", template))
    return drafts, said


def steps_from(held):
    """The steps of a turn saved in the earlier form - what it had shown and the activity it came from (P27) - so that Continue
    keeps them too (plan AN.41, D70): its understanding and plan, each dispute's research it had finished, its time limits and what
    its answer had shown. Each is checked at Continue as any saved step is. None where that activity cannot be read so."""
    try:
        activity = held["activity"]
        record, plan = activity["research"], activity["research"]["plan"]
        parts = {}
        for dispute_id in research.dispute_work(plan):
            if (record.get("picks") or {}).get(dispute_id, {}).get("reason") == research.UNFINISHED:
                continue  # recorded as not yet researched when it stopped
            parts[dispute_id] = research.part_of(record, dispute_id)
        return {"understood": {"interpretation": activity["interpretation"], "plan": plan}, "limits": activity["calculation"],
                "parts": parts, "cases": {}, "answered": {key: activity[key] for key in ("sections", "cross_check", "overview")}}
    except _UNREADABLE as exc:
        log.warning("What an earlier stopped answer had shown could not be read for Continue: %s", type(exc).__name__)
        return None


def activity_of(held, context):
    """The activity of a turn being worked on, derived from its saved steps (plan AN.41, D67) exactly as the turn shows it: its
    understanding, each dispute's research done so far (the rest recorded as not finished), the time limits (or that they were
    not worked out) and what the answer had shown. None where the matter was not yet understood. A record of the earlier form
    keeps the activity it was saved with."""
    if "steps" not in held:
        return held["activity"]
    steps = held["steps"]
    if steps["understood"] is None:
        return None
    plan = steps["understood"]["plan"]
    record = research.assemble(plan, list(steps["parts"].values()), unfinished=research.UNFINISHED)
    sources = answer_sources.build(context, record)
    answered = steps["answered"] or {"sections": [], "cross_check": None, "overview": None}
    return {"contract": CONTRACT, "interpretation": steps["understood"]["interpretation"], "research": record,
            "sources": sources, "execution": execution_record(record),
            "calculation": steps["limits"] if steps["limits"] is not None else calculation.unavailable(LIMITS_UNFINISHED),
            "rendering_contract": response_rendering.CASED_CONTRACT, **deepcopy(answered),
            # Plan AN.67 (23d2): with the drafts that pass their check again.
            **({"drafts": drafts} if (drafts := _drafts_kept(steps.get("drafts"), context, steps["parts"], steps["limits"]))
               else {})}


class _Keeper:
    """The record of the turn being worked on, kept beside its conversation (plan AN.41, D66-D67): written at once when Send is
    pressed and whenever the answer shows more (P26-P27), and as each other step finishes by one writer of its own, which takes
    every change made while it waited, so that a run of quick steps costs one write and the turn's own work never waits for it.
    Every write is of the record as it then stands, on the version the last write left (one at a time); a write never puts back
    an older record than one already written."""

    #: The least time between two writes the writer makes by itself, in seconds: a long conversation takes seconds to write.
    GAP = 5.0

    def __init__(self, store, holder, beside, held, report):
        self.store, self.holder, self.beside, self.held, self.report = store, holder, beside, held, report
        self._cond, self._dirty, self._closed, self._thread = threading.Condition(), 0, False, None
        self._made, self._written, self.saved = 0, 0, 0

    def _snapshot(self):
        """The record as it stands, under the condition: a copy of its own structure, sharing the step results, which nothing
        changes once made."""
        held = dict(self.held)
        held["steps"] = {**held["steps"], "parts": dict(held["steps"]["parts"]), "cases": dict(held["steps"]["cases"])}
        held["steers"], held["elements"] = list(held["steers"]), list(held["elements"])
        self._made += 1
        return self._made, held

    def _write(self, number, held):
        """Write one record; False where it could not be written (the turn goes on; a later write or its commit decides)."""
        with self.beside:
            if number <= self._written:
                return True
            try:
                self.holder["context"] = hold_shown(self.store, self.holder["context"], held, private=True)
            except (OSError, StaleWrite, ConversationRefused, ValueError):
                log.warning("The turn's work so far could not be saved beside the conversation", exc_info=True)
                return False
            self._written = number
        return True

    def write(self):
        """Write the record as it stands now, in the caller's thread. Raises where it cannot be written."""
        with self._cond:
            number, held = self._snapshot()
            self._dirty = 0
        with self.beside:
            self.holder["context"] = hold_shown(self.store, self.holder["context"], held, private=True)
            self._written = max(self._written, number)

    def now(self, change):
        """Change the record and write it at once (what the answer shows, P26). True where it was written."""
        with self._cond:
            change(self.held)
            number, held = self._snapshot()
            self._dirty = 0
        return self._write(number, held)

    def later(self, change):
        """Change the record; the writer writes it soon, with whatever else changes meanwhile."""
        with self._cond:
            if self._closed:
                return
            change(self.held)
            self._dirty += 1
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="turn-keeper", daemon=True)
                self._thread.start()
            self._cond.notify_all()

    def _run(self):
        while True:
            with self._cond:
                while not self._dirty and not self._closed:
                    self._cond.wait()
                if self._closed:
                    return
                number, held = self._snapshot()
                self._dirty = 0
            if self._write(number, held):
                self.saved += 1
                self.report("saved", saved=self.saved, chat_id=self.holder["context"].chat_id)
            with self._cond:
                if not self._closed:
                    self._cond.wait(self.GAP)

    def close(self):
        """No further write by the writer; one under way is finished first."""
        with self._cond:
            self._closed = True
            self._cond.notify_all()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join()

    def stop(self, code, *, answered=None, waiting=None, timed=None, rechecked=False):
        """The turn stopped part-way (D69): why, saved with everything it finished, at once. answered: the whole answer, where it
        was finished but not saved. waiting (plan AN.48, 48a2): the step after which a matter worked step by step waits for the
        advocate's go-ahead. Raises nothing; False where it could not be written."""
        self.close()

        def stopped(held):
            held["stopped"] = {"code": code, "at": datetime.now(timezone.utc).isoformat()}
            if answered is not None:
                held["elements"], held["steps"] = answered[0], {**held["steps"], "answered": answered[1]}
            if waiting is not None:
                # Plan AN.48 (48e, D140): the step's tentative time kept beside the time it took.
                go = stepwise.timed(held["go"], *timed) if timed is not None else held["go"]
                held["go"] = stepwise.waited(stepwise.rechecked(go) if rechecked else go, waiting)
        return self.now(stopped)

    def withhold(self, code, began):
        """Plan AN.62 (D370): the answer is withheld whole (G-CORE). Nothing this run made of it is kept - the record goes back to
        the showing and the steps the run began with - and what the advocate sent stays: their message, files, steers and added
        messages, with why it stopped. True only where that was written; raises nothing."""
        self.close()
        return self.now(lambda held: held.update(began, stopped={"code": code, "at": datetime.now(timezone.utc).isoformat()}))

    # The steps, as each finishes (D67).
    def understood(self, interpretation, plan, *, go=None):
        self.later(lambda held: held.update(steps={**held["steps"], "understood": {"interpretation": interpretation,
                                                                                    "plan": plan}},
                                            **({"go": go} if go is not None else {})))

    def limits(self, record):
        self.later(lambda held: held.update(steps={**held["steps"], "limits": record}))

    def part(self, dispute_id, part):
        self.later(lambda held: held.update(steps={**held["steps"], "parts": {**held["steps"]["parts"], dispute_id: part}}))

    def draft(self, name, record):
        """Plan AN.67 (23d2, D331): a dispute's draft, as its next version."""
        def add(held):
            drafts = dict(held["steps"].get("drafts") or {})
            drafts[name] = [*drafts.get(name, ()), record]
            held["steps"] = {**held["steps"], "drafts": drafts}
        self.later(add)

    def drafts_kept(self, drafts):
        """Plan AN.67 (23d2): only the drafts that passed their check again."""
        def keep(held):
            steps = {key: value for key, value in held["steps"].items() if key != "drafts"}
            held["steps"] = {**steps, **({"drafts": dict(drafts)} if drafts else {})}
        self.later(keep)

    def parts_kept(self, parts):
        """After a steer (D79): only the research still answering the new plan is kept."""
        self.later(lambda held: held.update(steps={**held["steps"], "parts": dict(parts)}))

    def case(self, index, case):
        self.later(lambda held: held.update(steps={**held["steps"], "cases": {**held["steps"]["cases"], str(index): case}}))

    def guided(self, record):
        """Plan AN.62-AN.64 (D311, D328): guided intake's record on the go-ahead - whom the advocate acts for, by the words of their
        own message, as found once the matter is understood."""
        self.later(lambda held: held.update(go={**held["go"], "guided": dict(record)}) if held.get("go") else None)

    def taken(self, route, said):
        """Plan AN.48 (D175): how a follow-up's turn started - from NM's earlier understanding of the matter, or with the whole
        matter read again - in code's words, kept on the go-ahead record for its stops to say."""
        self.later(lambda held: held.update(go=stepwise.taking(held["go"], route, said)) if held.get("go") else None)

    def searching_again(self, steps):
        """Plan AN.52 (D282): the research of the dispute searched again dropped, with its case and analysis, to be made again."""
        self.later(lambda held: held.update(steps={**held["steps"], **{key: steps[key] for key in ("parts", "cases", "answered")}}))

    def grown(self, steps, disputes):
        """Plan AN.48 (48i): the plan grown by questions added for what is new, the research kept moved onto it, the grown
        disputes' research, cases and analyses dropped to be made again, and their questions taken off the go-ahead's proposals."""
        def grow(held):
            held["steps"] = {**held["steps"], **{key: steps[key] for key in ("understood", "parts", "cases", "answered")}}
            held["go"] = stepwise.unproposed(held["go"], disputes)
        self.later(grow)


def prepare(model, context, searcher, *, case_index=None, provision_reader=None, progress=None,
            held_acts=None, shown=None, ask=None, keep=None, resume=None, steered=False, on_understood=None, settle=None,
            gate=None, follow=None, told=None, earlier=None):
    """Prepare and admit one response, dispute by dispute (turn v7, owner decisions P25-P27, P29).
    No persistence or external action occurs here. shown (P26): told, each time the answer
    shows more, its elements so far and the answering's state they come from (its sections done,
    the check across them and the overview). ask (plan AN.37): given the interpretation, the plan
    the context and the IDs of guided disputes newly researched in this run, asks the advocate what only they can settle
    and returns its questions.Asking once
    the answers or the defaults stand, or None where nothing is asked. settle (plan AN.37, D87): asks the advocate the
    questions code puts while the research runs - which Act or judgment a name means - and gives their answers.

    The whole preparation is one turn's scope (plan AN.41, step 1): what is derived from its
    research is derived once, by every section, check and drawing of what is shown.

    keep (plan AN.41, D67): told each step's result as the step finishes - understood(interpretation, plan), limits(record),
    part(dispute_id, part), case(index, case) - so that it is saved then. resume (D70): the steps an answer that stopped had
    saved (conversation.STEPS); each is checked as a saved answer is checked and kept where it passes, and only what is missing
    is done. steered (plan AN.42, D79): the conversation carries what the advocate steered the answer with since those steps were
    saved - the understanding is made again from it, each dispute's research kept where the new plan asks exactly what it
    answered, and each section shown reviewed again against it from its own words. on_understood (plan AN.43): told the context and the
    plan as soon as the matter is understood (or was, before it stopped), for what is made from them beside the answer.
    gate (plan AN.48, 48a1): where a matter worked step by step stops for the advocate's go-ahead (steps.Gate) - after the
    understanding, after the research (every dispute's research waited for and saved first) and before the check across the
    analyses - raising steps.Waiting. None: end to end, as before. follow (plan AN.48, D175): the last saved answer's understanding
    of the matter (follow_up.earlier), where the message is a follow-up worked step by step - the turn then starts from it unless
    the message changes the matter (follow_up.continued); None: understood from the whole conversation, as before. told, earlier
    (plan AN.64, D380): how many of the messages that steered it and were added to it the conversation holds, and the conversation as
    it stood with a given number of them - for a guided matter's account to be brought up to date with the rest."""
    with replay_scope.turn():
        return _prepare(model, context, searcher, case_index=case_index, provision_reader=provision_reader,
                        progress=progress, held_acts=held_acts, shown=shown, ask=ask, keep=keep, resume=resume,
                        steered=steered, on_understood=on_understood, settle=settle, gate=gate, follow=follow, told=told,
                        earlier=earlier)


def _all_researched(parts, kept, keep):
    """Plan AN.48 (48a1): the research step ends only when every dispute's research has finished, each saved as it finished; a
    dispute whose research failed fails the step as today, after what did finish is saved."""
    failed = None
    for dispute_id, future in parts.items():
        if dispute_id in kept["parts"]:
            continue
        try:
            part = future.result()
        except Exception as exc:  # noqa: BLE001 -- the first failure is raised to its owner below, once the rest is saved
            failed = failed or exc
            continue
        if keep is not None:
            keep.part(dispute_id, part)  # saved now, whether or not the dispute's own callback has run yet
    if failed is not None:
        raise failed


def _grown(calls, context, resume, adding, report, keep, served=None):
    """Plan AN.48 (48i; D156): the questions a later message raised, researched now. Each joins the plan after its own questions
    (research v19), so that every other question keeps its identity; every other dispute's research is moved onto the grown plan, to
    be checked as saved research is checked; the grown disputes' research, cases and analyses are dropped, to be made again - their
    earlier searches given back to the search, so that only the new questions are searched. Returns the steps to resume from and
    those searches, or what it was given where nothing could be added. served (D368): searches
    made on another version of the held library are not given back."""
    understood = resume["understood"]
    plan = understood["plan"]
    proposal = research.with_questions(calls, plan, adding, report)
    if proposal is plan["proposal"]:
        return resume, {}
    grown = research.accept(proposal, context)
    layout = response_writer.parts({"contract": research.CONTRACT, "plan": grown})
    whole = len(layout) <= 1
    disputes = {entry["dispute_id"] for entry in adding}
    started = {}
    for dispute_id in disputes:
        before = resume["parts"].get(dispute_id)
        if before is not None and _made_on(before, served):
            started.update(research.searched_before(grown, before))
    parts = {dispute_id: research.rebased(part, grown) for dispute_id, part in resume["parts"].items() if dispute_id not in disputes}
    cases = {key: case for key, case in (resume.get("cases") or {}).items()
             if not whole and int(key) < len(layout) and layout[int(key)]["dispute_id"] not in disputes}
    answered = resume.get("answered")
    if answered is not None:
        kept_sections = [saved for saved in answered["sections"] if not whole and saved.get("dispute_id") not in disputes]
        if len(kept_sections) != len(answered["sections"]):
            answered = {"sections": kept_sections, "cross_check": None, "overview": None}
    steps = {**resume, "understood": {**understood, "plan": grown}, "parts": parts, "cases": cases, "answered": answered}
    if keep is not None:
        keep.grown(steps, disputes)
    return steps, started


def _searched_again(resume, again, keep, served=None):
    """Plan AN.52 (D282): Search again, on the advocate's word. The dispute named (WHOLE: the answer written as a whole), where its
    saved research holds a search that failed, has that research dropped, to be made again with the searches that succeeded given
    back to the search - so that only the questions that failed are searched - and its case and analysis dropped, to be made
    again once. Returns the steps to resume from and those searches; what it was given where no
    search failed. served (D368): searches made on another version of the held library are not
    given back."""
    plan = resume["understood"]["plan"]
    layout = response_writer.parts({"contract": research.CONTRACT, "plan": plan})
    whole = len(layout) <= 1
    failing = dict(stepwise.unsearched(resume))
    if whole:
        disputes = set(resume.get("parts") or {}) if stepwise.WHOLE in again and stepwise.WHOLE in failing else set()
    else:
        disputes = {name for name in again if name in failing}
    if not disputes:
        return resume, {}
    started = {}
    for dispute_id in disputes:
        if _made_on(resume["parts"][dispute_id], served):
            started.update(research.searched_before(plan, resume["parts"][dispute_id]))
    parts = {dispute_id: part for dispute_id, part in resume["parts"].items() if dispute_id not in disputes}
    cases = {key: case for key, case in (resume.get("cases") or {}).items()
             if not whole and int(key) < len(layout) and layout[int(key)]["dispute_id"] not in disputes}
    answered = resume.get("answered")
    if answered is not None:
        kept_sections = [saved for saved in answered["sections"] if not whole and saved.get("dispute_id") not in disputes]
        if len(kept_sections) != len(answered["sections"]):
            answered = {"sections": kept_sections, "cross_check": None, "overview": None}
    steps = {**resume, "parts": parts, "cases": cases, "answered": answered}
    if keep is not None:
        keep.searching_again(steps)
    return steps, started


def _prepare(model, context, searcher, *, case_index, provision_reader, progress, held_acts, shown, ask, keep, resume,
             steered, on_understood, settle=None, gate=None, follow=None, told=None, earlier=None):
    report = _reporter(progress)
    calls = model if isinstance(model, TurnCalls) else TurnCalls(model)
    gate = gate if gate is not None else stepwise.Gate(None)
    # Plan AN.67 (D368): saved research is reused only where it was made on the library now served.
    served = _served(searcher)
    guided = (gate.go or {}).get("guided") or {}
    factual = guided.get("phase") == "facts"
    # Plan AN.64 (D380): the account the matter holds, and whether the advocate has sent what it does not hold. It is made, changed
    # and planned on again in a run that understands the matter only, from what it holds; the research is then kept as after a steer.
    account = _account_held(resume, gate, earlier)
    unread = account is not None and guided["holds"] != told
    made_again = account is not None and (factual or unread and gate.allowed == {"understand"})
    steered = steered or made_again
    # Plan AN.48 (48i; D156): the questions proposed for what is new, added to the plan in a run that researches their disputes.
    started = {}
    adding = gate.adding() if resume and not steered and resume.get("understood") else []
    if adding:
        resume, started = _grown(calls, context, resume, adding, report, keep, served)
    # Plan AN.52 (D282): a dispute's failed searches made again, on the advocate's Search again.
    if gate.again and resume and not steered and resume.get("understood") and not adding:
        resume, again = _searched_again(resume, gate.again, keep, served)
        started.update(again)
    if resume and not steered:
        kept = _kept(resume, context, report, served=served)
        # D225(b): report only work the reuse checks left out, after any deliberate changes to the requested work.
        lost_stage = any(resume.get(name) is not None and kept[name] is None for name in ("understood", "limits"))
        lost_units = any(set(resume.get(name) or ()) - kept[name].keys() for name in ("parts", "cases", "drafts"))
        if lost_stage or lost_units or resume.get("answered") != kept["answered"]:
            report("saved_work_not_reused")
    else:
        kept = deepcopy(_NOTHING_KEPT)
    lost = set(resume.get("parts") or ()) - set(kept["parts"]) if resume and not steered else set()
    if keep is not None and lost:
        # Plan AN.67 (D368): research not kept - made on another version of the held library, or
        # failing its check - is no longer saved as researched, so the stop offers to research it.
        keep.parts_kept(kept["parts"])
    if keep is not None and resume and (resume.get("drafts") or {}) != kept["drafts"]:
        # Plan AN.67 (23d2): a draft that no longer passes its check again, or any draft after a steer, is not kept.
        keep.drafts_kept(kept["drafts"])
    if gate.draft and gate.change:
        # Plan AN.67 (23d4, D331): a change the advocate asked of a draft changes it, as its next version, and stops again.
        _redraft(calls, context, kept, gate.draft[0], gate.change, keep, report)
    if gate.draft:
        # Plan AN.67 (23d2, D331): a go-ahead to draft drafts that dispute and stops again where it was.
        _draft(calls, context, kept, gate.draft[0], keep, report)
    # Plan AN.48 (48h; D161-D162): the analyses written before the advocate's later messages are reviewed again from their own words
    # against everything said, and written again only where the review finds them wanting - in the next run that writes or
    # finishes; until then they stay as they were checked.
    rechecking = bool(gate.recheck and not steered and resume and ((resume.get("answered") or {}).get("sections"))
                      and (gate.allows("write") or gate.allows("finish")))
    if rechecking:
        kept["answered"] = resume["answered"]
        gate.rechecked = True
    report("understanding")
    # Plan AN.37 (D41, D45): what the turn is expected to cost - roughly now, from the papers sent, and again once its plan is
    # known - kept beside what it spends, for diagnostics only.
    priced = calls.model_for(Tier.HARD)
    if priced is not None:
        calls.expect("start", estimates.turn_start_usd(priced, _papers(context), calls.effort))
    # Plan AN.33 (D28; piece 33q): the held law is searched as soon as the understanding and its search phrases are final, beside
    # the papers' side-by-side reading and the weighing; each search begun so is used once, as it would have been made.
    read_back = factual and gate.allowed == {"understand"} and stepwise.OFFER not in guided["settled"]

    def account_read(interpreted, plan, *, afresh):
        """D380, D311, D328: whom the advocate acts for and which of their messages it holds, recorded with the account."""
        gate.guide(research.acting_for(plan["proposal"]["understanding"], context))
        if told is not None:
            gate.go = stepwise.holding(gate.go, told, afresh=afresh)
        if keep is not None:
            keep.understood(interpreted, plan, go=gate.go)
    if read_back:
        if kept["understood"] is not None:
            interpreted, plan = kept["understood"]
        elif account is not None and not unread:
            interpreted, plan = resume["understood"]["interpretation"], resume["understood"]["plan"]
        else:
            interpreted, plan = _read_account(calls, context, account)
        account_read(interpreted, plan, afresh=account is None and kept["understood"] is None)
    elif kept["understood"] is not None and not factual:
        interpreted, plan = kept["understood"]
    else:
        # Plan AN.48 (D175): a follow-up starts from NM's last understanding of the matter unless the message changes the matter.
        taken = (follow_up.continued(calls, context, follow, report,
                                     keeps=lambda part: _made_on(part, served))
                 if follow is not None and not steered else None)
        if taken is not None and taken["route"] == follow_up.KEPT:
            interpreted, plan = taken["interpretation"], taken["plan"]
            # Each dispute the follow-up adds nothing to keeps its research, checked as saved research is checked.
            kept = {**kept, "parts": dict(taken["parts"])}
            if keep is not None:
                keep.understood(interpreted, plan)
                keep.parts_kept(kept["parts"])
        else:
            # Plan AN.48 (D141): a step that may not research begins no search either.
            existing = kept["understood"][0] if factual and kept["understood"] is not None else None
            standing = None
            if account is not None:
                # Plan AN.64 (D380): planned on the account the matter holds, brought up to date first with what was sent since.
                existing, standing = account[2], account[0]
                if unread:
                    existing, amended = _read_account(calls, context, account)
                    standing = amended["proposal"]
                    gate.guide(research.acting_for(standing["understanding"], context))
                    gate.go = stepwise.holding(gate.go, told)
                    if factual and gate.allowed == {"understand"} and stepwise.reread(gate.go, {"understood": {"plan": amended}}):
                        # Words sent while the disputes were being planned changed what they would rest on: read back first.
                        gate.go = stepwise.unoffered(gate.go)
                        if keep is not None:
                            keep.understood(existing, amended, go=gate.go)
                        raise stepwise.Waiting(stepwise.READ)
                    guided = gate.go["guided"]
            planning_context = context
            if factual and guided["client"]:
                planning_context = {**context, "current_records": {
                    **(context.get("current_records") or {}), "guided_representation": guided["client"],
                }}
            interpreted, plan = _interpreted(calls, planning_context, report,
                                             early=(lambda work: started.update(research.start_search(searcher, work)))
                                             if gate.allows("research") else None,
                                             interpreted=existing if existing is not None else (taken or {}).get("interpretation"),
                                             **({"standing": standing} if standing is not None else {}))
            if factual:
                gate.go = stepwise.planned(gate.go)
            if keep is not None:
                if factual or unread:
                    keep.understood(interpreted, plan, go=gate.go)
                else:
                    keep.understood(interpreted, plan)
        if taken is not None and taken.get("said") and keep is not None:
            keep.taken(taken["route"], taken["said"])
        if steered and resume and not (made_again and not (resume.get("parts") or resume.get("answered"))):
            # D79: what was finished before the steer is kept only where it still answers what the new plan asks.
            kept = _kept(resume, context, report, plan=plan, steered=True, served=served)
            if keep is not None:
                keep.parts_kept(kept["parts"])
    if on_understood is not None:
        on_understood(context, plan)
    # Plan AN.38 (D48): papers that record one act or matter differently move the working out of the time limits under Auto.
    if any(item.get("kind") == "papers_differ" for item in (plan.get("proposal") or {}).get("connections") or ()):
        calls.found("papers_differ")
    if priced is not None:
        disputes = len(response_writer.parts({"contract": research.CONTRACT, "plan": plan}))
        calls.expect("planned", estimates.turn_planned_usd(priced, calls.estimate()["spent_usd"], max(1, disputes - 1),
                                                           calls.effort))
    # Plan AN.62-AN.64 (D311, D328): a matter in guided intake records whom the advocate acts for - the parties the understanding
    # marks with the words of the advocate's own message, which code finds there - before it stops.
    if gate.guided and not guided.get("phase"):
        gate.guide(research.acting_for(((plan.get("proposal") or {}).get("understanding")) or {}, context))
        if keep is not None:
            keep.guided(gate.go["guided"])
    # Plan AN.48 (D134, 48a1): understood - a matter worked step by step stops here for the advocate's go-ahead to research; one in
    # guided intake, at its first guided stop not yet settled (AN.62-AN.64).
    gate.after("understand", {"understood": {"plan": plan}})
    # Step 4 (owner, 21 Oct 2026; P26 as first decided): each dispute is researched as its own
    # part, and its section is written as soon as that part is ready; the time limits are
    # worked out beside the search, only where research is needed.
    with replay_scope.Pool(max_workers=1) as pool:
        working = (pool.submit(calculation.work_out, calls, context, held_acts)
                   if held_acts is not None and _needs_research(plan) and kept["limits"] is None else None)
        # Plan AN.48 (48b): only the disputes the advocate named are researched now; None - every dispute, as before.
        parts = research.retrieve_parts(plan, searcher, context, model=calls, progress=report, started=started,
                                        case_index=case_index, done=kept["parts"], settle=settle,
                                        only=gate.research_only(kept["parts"]))
        if keep is not None:
            # D67: each dispute's research saved as it finishes.
            for dispute_id, future in parts.items():
                if dispute_id not in kept["parts"]:
                    future.add_done_callback(lambda done, dispute_id=dispute_id: (
                        keep.part(dispute_id, done.result()) if not done.cancelled() and done.exception() is None else None))
        # Plan AN.37 (D39, D50): what only the advocate can settle is asked once the plan is known. The research and the time
        # limits go on meanwhile, and the writing of each dispute no question names; the writing of those it names waits for the
        # answers or, after WAIT, the defaults (answer_sections.answer).
        scope = parts.keys() - kept["parts"].keys() if gate.guided and not gate.end_to_end else None
        asking = ask(interpreted, plan, context, scope) if ask is not None else None
        limits = (kept["limits"] if kept["limits"] is not None else
                  working.result() if working is not None else calculation.skipped())
    if keep is not None and kept["limits"] is None:
        keep.limits(limits)
    if not gate.allows("write"):
        # Plan AN.48 (48a1): researched - every dispute's research waited for and saved, then the turn stops for the go-ahead.
        _all_researched(parts, kept, keep)
        gate.after("research")
    later = _Later(asking, context, gate=gate) if asking is not None else None
    if later is not None:
        context = later.context()
    researched = answer_sections.Researched(context, plan, parts)

    def base(record, sources, execution):
        return {"contract": CONTRACT, "interpretation": interpreted, "research": record, "sources": sources,
                "execution": execution, "calculation": limits,
                "rendering_contract": response_rendering.CASED_CONTRACT}

    def released(state):
        if shown is None:
            return
        # What would be saved should the turn stop here (P27): the disputes not yet researched
        # are recorded so.
        record, sources, execution = researched.provisional()
        elements = response_rendering.render_sections(
            context, record, sources, sections=state["sections"], cross_check=state["cross_check"],
            overview=state["overview"], time_limits=limits, waiting=state["waiting"],
            contract=response_rendering.CASED_CONTRACT)
        # D79: a section shown only until its review against a steer replaces it is shown, never kept as finished.
        before = set(state.get("before") or ())
        shown(elements, {"sections": [saved for saved in state["sections"] if saved["part"] not in before],
                         "cross_check": state["cross_check"], "overview": state["overview"]}, calls.metrics())
    # Plan AN.48 (48b): only the analyses of the disputes named are written now, with those written before; None - every one.
    written_before = {saved["dispute_id"] for saved in (kept["answered"] or {}).get("sections") or ()
                      if (saved["fallback"] or {}).get("reason") != "interrupted"}
    write_only = gate.write_only(set(parts), written_before)
    # Turn v9 (AN.28): each section written for the advocate and placed, its failing pieces given a second
    # look and then blocked one by one (writer v14), reviewed by review v12, and laid out as rendering v19.
    sections, crossed, overview = answer_sections.answer(
        calls, context, None, None, interpretation=interpreted, execution=None, worked=limits,
        case_index=case_index, provision_reader=provision_reader, report=report, released=released,
        researched=researched, contract=response_writer.CASED_CONTRACT, later=later, done=kept["answered"],
        cases=kept["cases"], case_done=keep.case if keep is not None else None,
        steered=(steered and bool(kept["answered"])) or rechecking, only=write_only)
    # Plan AN.48 (48a1): written - an answer with several analyses stopped before the check across them (steps.Gate.call); one
    # with a single analysis stops here, before it is saved. An answer of several saves each analysis as it passes
    # (answer_sections.answer's released); one of a single part is released only whole, at its end - so where the turn stops
    # here, that part is saved first, as the others are, and the stop shows it and offers Done (found by the pilot's browser test,
    # D171, 10 Nov 2026: the stop said "written", kept nothing of it and offered to write it again).
    if not gate.allows("finish") and [saved["part"] for saved in sections] == [0]:
        released({"sections": sections, "waiting": [], "cross_check": crossed, "overview": overview})
    gate.after("write")
    if later is not None:
        context = later.context()
    # Plan AN.48 (48b): finished with the analyses of some disputes, the others stand as not finished (answer_sections.answer),
    # and code's words above the answer say so (process).
    record, sources, execution = researched.whole()
    elements = response_rendering.render_sections(context, record, sources, sections=sections, cross_check=crossed,
                                                  overview=overview, time_limits=limits,
                                                  contract=response_rendering.CASED_CONTRACT)
    drafts, drafts_said = dict(kept.get("drafts") or {}), []
    if gate.allows("write"):
        # Plan AN.67 (23d5, D331): a document the message asked to be drafted, in a run that writes and finishes - worked straight
        # through, End to end at a stop, or unasked by any gate; Done alone drafts nothing new (a stop offered the draft, 23d2).
        explicit = ((gate.go or {}).get("way") or {}).get("how") in stepwise.WAYS
        drafts, drafts_said = _asked_drafts(calls, context, interpreted, record, sections, drafts, limits, report, keep,
                                           explicit=explicit)
    activity = {**base(record, sources, execution), "sections": sections, "cross_check": crossed, "overview": overview,
                # Plan AN.67 (23d2, 23d5): the drafts kept and those the message asked for are saved with the answer, with code's
                # words on any it asked for that was not drafted.
                **({"drafts": drafts} if drafts else {}), **({"drafts_said": drafts_said} if drafts_said else {})}
    kept = calls.estimate()
    if kept["passed"]:
        # D45: recorded for diagnostics; the answer is saved as it would be.
        log.warning("A turn spent %.4f, more than %s times its estimate (%s)", kept["spent_usd"], estimates.OVER_TURN,
                    ", ".join(kept["passed"]))
    return elements, activity, calls.metrics()


def interrupted(held):
    """A turn that stopped after showing part of its answer, as it is saved (P27): its
    activity with the parts not finished marked so, and the answer rendered from it."""
    activity = {key: deepcopy(value) for key, value in held.items() if key != "waiting"}
    activity["sections"], activity["cross_check"], activity["overview"] = answer_sections.interrupted(
        {"sections": held["sections"], "cross_check": held["cross_check"], "overview": held["overview"]},
        held["research"], kept=held["contract"] in _KEEPS, looked=held["contract"] in _LOOKS)
    return activity


def recover(store, matter, advocate_id, *, running=lambda turn_id: False, session_current):
    """Save a turn that stopped after showing part of its answer with what it showed (owner
    decision P27, 19 Oct 2026: each section is saved when it is shown), unless that turn is
    still running. What cannot be read reliably is withdrawn, never saved as shown. Returns
    the conversation as it now stands."""
    try:
        held = shown_of(matter)
    except ValueError:
        held = {"turn_id": None}
    if held is None or held["turn_id"] is not None and running(held["turn_id"]):
        return matter
    save_shown(store, matter, advocate_id, held, session_current=session_current)
    return store.load(matter.id)


def save_shown(store, matter, advocate_id, held, *, session_current, service_status=None, metrics=None):
    """Save what a turn showed of its answer before it stopped (held, as conversation.shown_of reads it), as a turn that stopped
    part-way (P27): its activity with the parts not finished marked so, checked as it is saved (P46). Returns the saved
    response, or None where what was shown could not be read reliably and was withdrawn. service_status: code's own words on
    why the turn stopped, kept with it and shown above the answer (plan AN.37, D46); metrics: the turn's own, where the run
    that made it saves it, otherwise those kept with what was shown."""
    rows = checked_rows(matter, advocate_id)
    try:
        # The model and the effort chosen for the turn are part of its request (plan AN.33, D23): without them a turn run on
        # a choice was never recognised as the request that showed its parts, and what it showed was withdrawn.
        choice = tuple((name, held["request"][name]) for name in ("model", "effort") if name in held["request"])
        # Plan AN.37: what the turn asked, and the answers as they stood, are saved with what it showed.
        asking = asking_of(matter, held["turn_id"])
        context = TurnContext(matter, held["request"]["chat_id"], held["turn_id"], held["message"], tuple(rows),
                              documents=tuple(held["documents"]), choice=choice,
                              asked=asking["state"] if asking is not None else None,
                              steers=tuple(held.get("steers", ())), added=tuple(held.get("added", ())))
        if context.request != held["request"] or any(row["turn_id"] == held["turn_id"] for row in rows):
            raise ValueError("What was shown belongs to another request")
    except (ValueError, KeyError, TypeError, SchemaViolation) as exc:
        log.warning("The unfinished parts of an answer could not be read reliably and were withdrawn: %s",
                    type(exc).__name__)
        drop_shown(store, TurnContext(matter, rows[0]["chat_id"] if rows else "", "", "", tuple(rows)))
        return None
    original = context.payload()
    if service_status is None and "steps" in held:
        service_status = stopped_said(held)
    try:
        derived = activity_of(held, original)
        if derived is None:
            raise LookupError("nothing finished")
        activity = interrupted(derived)
        # Saving what an unfinished turn showed is when it is checked (P46): what its checks
        # share is derived once (P35).
        with replay_scope.replaying():
            record = research.validate(activity["research"], activity["research"]["plan"], original)
            sources = answer_sources.build(original, record)
            elements = response_rendering.render_sections(
                original, record, sources, sections=activity["sections"], cross_check=activity["cross_check"],
                overview=activity["overview"], time_limits=calculation.validate(activity["calculation"], original),
                contract=activity["rendering_contract"])
            validate_activity(activity, original, elements)
        records = checklist.records(original, activity)
    except (ValueError, TypeError, SchemaViolation, LookupError) as exc:
        if "steps" not in held:
            log.warning("The unfinished parts of an answer could not be read reliably and were withdrawn: %s",
                        type(exc).__name__)
            drop_shown(store, TurnContext(matter, rows[0]["chat_id"] if rows else "", "", "", tuple(rows)))
            return None
        # Plan AN.41 (D66): the advocate's message and files are never lost. What could not be read reliably is not shown; the
        # message is saved with code's words on why it stopped, and nothing of an answer.
        if not isinstance(exc, LookupError):
            log.warning("What a stopped answer finished could not be read reliably; its message is saved alone: %s",
                        type(exc).__name__)
            service_status = (STOPS.get((held.get("stopped") or {}).get("code") or "interrupted", STOPS["failed"])
                              + " What NM had finished could not be read reliably, so none of it is shown; your message and "
                              "files are saved.")
        activity, elements, records = {"contract": UNANSWERED_CONTRACT}, [], None
    return commit_turn(store, context, elements=elements, activities=activity, records=records,
                       metrics=held["metrics"] if metrics is None else metrics, service_status=service_status,
                       session_current=session_current)


def discard(store, matter, advocate_id, turn_id, *, running=lambda turn_id: False, session_current):
    """Discard (plan AN.41, D71): the red message and its buttons go, and the answer that stopped is saved as it stopped - the
    parts it finished below code's words on why it stopped - never reworked after (P46). Returns the saved response, or None where
    that turn is not stopped here (it finished, is still being worked on, or is another turn)."""
    try:
        held = shown_of(matter)
    except ValueError:
        return None
    if held is None or held["turn_id"] != turn_id or running(turn_id):
        return None
    return save_shown(store, matter, advocate_id, held, session_current=session_current)


#: Said above a matter worked step by step that the advocate finished with the analyses of some of its disputes (plan AN.48, 48b).
PARTLY_SAID = (STOPS["done"] + " NM wrote the analyses you asked for - {written} of {of} disputes; the others are marked below as "
               "not finished, and NM can take them up if you ask.")
#: Said above a matter worked step by step that the advocate finished before any analysis was written (plan AN.48, 48a3).
DONE_SAID = (STOPS["done"] + " What NM did before you finished is below; what it was not asked to do is marked as not "
             "finished.")


def done(store, matter, advocate_id, turn_id, *, running=lambda turn_id: False, session_current):
    """Done (plan AN.48, 48a3; D147) before any analysis is written: the matter waiting for the advocate is saved as it stands,
    as Discard saves (D71), with code's words that the advocate finished it here; no step runs. Returns the saved response, or None
    where that turn does not wait for the advocate here."""
    try:
        held = shown_of(matter)
    except ValueError:
        return None
    if held is None or held["turn_id"] != turn_id or running(turn_id) or stepwise.waiting_of(held) is None:
        return None
    return save_shown(store, matter, advocate_id, held, session_current=session_current, service_status=DONE_SAID)


def _validate_sections(activity, context, elements):
    """The check of a v6 or v7 turn as it is saved: its understanding, research and time limits,
    every section, trim, correction, cross-check and overview bound to their evidence
    (answer_sections), and the answer rendered from them exactly as it is to be shown."""
    if not known_activity(activity):
        raise ValueError("Unknown saved turn or rendering contract")
    limits = calculation.validate(activity["calculation"], context)
    record = research.validate(activity["research"], activity["research"]["plan"], context)
    sources = answer_sources.build(context, record)
    if sources != activity["sources"] or execution_record(record) != activity["execution"]:
        raise ValueError("Saved sources or operation evidence changed")
    answer_sections.validate(activity, context, record, sources, limits, kept=activity["contract"] in _KEEPS,
                             looked=activity["contract"] in _LOOKS)
    if "drafts" in activity:
        _validate_drafts(activity["drafts"], context, record, limits)
    if "drafts_said" in activity:
        said = activity["drafts_said"]
        if not isinstance(said, list) or not said or not all(isinstance(line, str) and line.strip() for line in said):
            raise ValueError("A saved answer's words on the drafts not written are not of their form")
    rebuilt = response_rendering.render_sections(context, record, sources, sections=activity["sections"],
                                                 cross_check=activity["cross_check"], overview=activity["overview"],
                                                 time_limits=limits, contract=activity["rendering_contract"])
    if rebuilt != elements:
        raise ValueError("Saved response differs from its admitted rendering")
    return deepcopy(activity)


def known_activity(activity):
    """Whether a saved turn's activity is of a turn version this code reads, with the fields and
    the rendering version that turn version was saved with: a check of the record's form, which
    rebuilds nothing. A record a later version wrote is never shown or upgraded by this code."""
    version = activity.get("contract") if isinstance(activity, dict) else None
    rendering = activity.get("rendering_contract") if isinstance(activity, dict) else None
    if version == UNANSWERED_CONTRACT:
        return set(activity) == {"contract"}
    if version in SECTIONED:
        # Plan AN.67 (23d2, 23d5): the current version's answer may be saved with its drafts and code's words on those not drafted.
        more = set(activity) - _SECTIONED_FIELDS
        return (_SECTIONED_FIELDS <= set(activity) and (not more or version == CONTRACT and more <= _DRAFTED)
                ) and rendering == _RENDERINGS[version]
    expected_fields =(_ACTIVITY_FIELDS if version == LEGACY_CONTRACT else
                       _ACTIVITY_FIELDS | {"authority_evidence"} if version == AUTHORITY_CONTRACT else
                       _ACTIVITY_FIELDS | {"authority_evidence", "calculation"} if version == CALCULATION_CONTRACT
                       else _ACTIVITY_FIELDS | {"authority_evidence", "calculation", "release"})
    # A saved response re-renders under the version it was admitted with: names a
    # later rendering shows differently never rewrite an earlier turn.
    renderings = ({response_rendering.LEGACY_CONTRACT} if version == LEGACY_CONTRACT else
                  {response_rendering.STORED_TITLE_CONTRACT, response_rendering.SHOWN_NAME_CONTRACT,
                   response_rendering.CITED_WORDS_CONTRACT, response_rendering.HEADINGS_CONTRACT,
                   response_rendering.SHORT_NAME_CONTRACT, response_rendering.DOCUMENT_PAGES_CONTRACT}
                  if version == AUTHORITY_CONTRACT else
                  {response_rendering.WORKING_CONTRACT, response_rendering.AS_OF_CONTRACT}
                  if version == CALCULATION_CONTRACT else
                  {response_rendering.HELD_CONTRACT, response_rendering.WORDS_CONTRACT}
                  if version == RELEASE_CONTRACT else
                  {response_rendering.WORDS_CONTRACT, response_rendering.LISTED_CONTRACT,
                   response_rendering.SECTIONS_CONTRACT, response_rendering.LAID_OUT_CONTRACT,
                   response_rendering.CONFINED_CONTRACT, response_rendering.CONTRACT})
    return (version in {LEGACY_CONTRACT, AUTHORITY_CONTRACT, CALCULATION_CONTRACT, *_RELEASED}
            and set(activity) == expected_fields and rendering in renderings)


def validate_activity(activity, context, elements):
    """The check of a turn as it is saved: rebuilt from its saved contract and snapshots,
    never fetching newer law, it must give exactly the answer to be saved."""
    version = activity.get("contract") if isinstance(activity, dict) else None
    if version == UNANSWERED_CONTRACT:
        # Plan AN.41 (D66): the message saved with nothing of an answer.
        if not known_activity(activity) or elements != []:
            raise ValueError("A turn saved unanswered shows nothing of an answer")
        return deepcopy(activity)
    if version in SECTIONED:
        return _validate_sections(activity, context, elements)
    if not known_activity(activity):
        raise ValueError("Unknown saved turn or rendering contract")
    rendering = activity["rendering_contract"]
    limits = (calculation.validate(activity["calculation"], context)
              if version in (CALCULATION_CONTRACT, *_RELEASED) else None)
    record = research.validate(activity["research"], activity["research"]["plan"], context)
    sources = answer_sources.build(context, record)
    if sources != activity["sources"] or execution_record(record) != activity["execution"]:
        raise ValueError("Saved sources or operation evidence changed")
    rebuilt = response_rendering.render(context, record, sources, activity["draft"],
        activity["review"], execution=activity["execution"],
        authority_evidence=activity.get("authority_evidence"), contract=rendering, time_limits=limits,
        held=activity["release"] if version in _RELEASED else None)
    if rebuilt != elements:
        raise ValueError("Saved response differs from its admitted rendering")
    return deepcopy(activity)


def saved_rows(matter, advocate_id):
    """A saved conversation's turns exactly as saved (owner decision P46, 24 Oct 2026: reopening
    from history shows what is saved and never rebuilds it). What is checked is the record
    itself: the matter file's seal, which the store opens, each turn's receipt, the chain of
    digests and the owner (conversation.checked_rows), and that each turn is of a version this
    code reads. Each answer and the records it saved were checked once, when the turn was saved
    (validate_activity, commit). Read only."""
    rows = checked_rows(matter, advocate_id, copied=False)
    if not all(known_activity(row["activities"]) for row in rows):
        raise ConversationRefused("This saved conversation could not be read reliably. "
            "Its records are unchanged.", code="saved_response_unavailable",
            committed="previously_committed")
    return rows


def _worked_as_asked(calls, context, go, gate, keeper, report, way):
    """Read how the message asks to be worked once as it starts. AN.61 (D309): an explicit request to research every dispute
    lets the opening run through research and then stops for review. AN.58 (D287): the existing end-to-end and specific routes
    run straight through. Save the admitted opening scope on the pending turn. A failed reading leaves the scope unchanged."""
    transcript = context.payload()["conversation"]
    # Every saved waiting exchange precedes the final reply of the turn that owns it.
    waits_before = {f"{row['turn_id']}:nm": row["waiting_messages"] for row in context.rows if "waiting_messages" in row}
    earlier = []
    for row in transcript:
        for exchange in waits_before.get(row["source_id"], ()):
            earlier.append(f"advocate (waiting_message)\n{exchange['text']}")
            earlier.append(f"nm (waiting_reply)\n{exchange['said']}")
        earlier.append(f"{row['speaker']} ({row['record_role']})\n{row['text']}")
    # Plan AN.80 (D351): this is the turn's first call, a reading of the message, so the page is told so from it; the work's own
    # report of the stage that follows adds no step.
    report("understanding")
    try:
        reading = way(calls, context.message, earlier=earlier, papers=len(context.documents))
    except UsageLimitReached:
        raise
    except ModelError as exc:
        log.warning("How the message asks to be worked could not be read; it is worked step by step: %s", type(exc).__name__)
        return go
    how = reading["how"]
    if how == "research_all":
        # The explicit request is the advocate's scope (D309): it is not taken through guided intake (AN.62-AN.64).
        go = {**stepwise.unguided(go), "allowed": ["understand", "research"]}
    elif how in stepwise.WAYS:
        go = stepwise.straight(go, how, reading["said"])
    else:
        return go
    gate.through(go)
    if keeper.now(lambda held: held.update(go=go)):
        keeper.saved += 1
        report("saved", saved=keeper.saved, chat_id=keeper.holder["context"].chat_id)
    return go


def process(model, store, searcher, *, advocate_id, message, turn_id, chat_id=None,
            matter_id=None, expected_version=None, session_current=lambda: False,
            attempts: TurnAttemptPort | None = None, case_index=None, provision_reader=None,
            progress=None, documents=(), held_acts=None, running=lambda turn_id: False,
            chosen_model=None, effort=None, propose=None, desk=None, stronger=None, stopping=None, steers=None,
            attach=None, entitle=None, go=None, steered_with=None, appended=None, way=None):
    """One turn. chosen_model and effort: what the advocate chose for it (plan AN.33, D23) - the model, which the caller's model
    port already runs every call on, and the effort, which moves every call of the turn (calls.TurnCalls); both recorded with the
    turn's metrics, and in its request where they are not the defaults. None: not chosen (the defaults, unrecorded).
    propose and desk (plan AN.37, D37-D40): propose(calls, context, interpretation, plan, asked_before) gives the questions the
    model would ask the advocate once the plan is known, which code admits (questions.admit); desk.open(turn_id, asking) lets the
    page's answers reach the window while the turn runs (its owner closes it when the turn stops). None: nothing asked.
    stronger (plan AN.38, D47-D49): under Auto, the model port a call moves to on the turn's own evidence (routing); None: every
    call runs on model.

    Plan AN.41 (D66-D73): the message and its files are saved with the conversation before any AI work, and each step's result as
    it finishes; an answer that stops part-way keeps all it finished, with why it stopped, for Continue or Discard; the same message
    sent again continues where it stopped. stopping (plan AN.42, D78): whether the advocate has stopped the answer, asked before
    every call. steers (D79): takes what the advocate has steered the answer with since it was last asked - each {"text",
    "documents", "at"} - and clears the stop it came with; the answer then continues with it. attach(advocate_id, chat_id, write)
    (D77): told, once the message is saved, how a write from outside the turn beside its conversation is made on the turn's own
    versions - write(change) runs change(context) under the turn's lock of writes and keeps the context it returns.
    entitle (plan AN.43, D82, D84): given what is known of the matter (titles.material), the title the model writes for the
    conversation, as code admits it, or None; asked once the matter is understood, beside the answer, where the conversation has no
    title yet - once named, it stays as named.

    go (plan AN.48, piece 48a): the go-ahead of a matter worked step by step (steps.first, steps.given) - which steps this run may
    take. The run stops when they are done, with the code 'waiting' and everything it finished kept (as a stop keeps it, D69), for
    the advocate's next go-ahead; each step claims an attempt of its own (D150). None: end to end, exactly as before.
    way (plan AN.58, D287): how a message sent step by step and not sent before asks to be worked (message_reader.way), read once
    on the turn's own calls after the message is saved and before any other work; a message that asks for the work end to end, or
    for one specific thing, is worked straight through, and code's words saying so are kept on its record for the page.
    AN.61 (D309): research_all permits the opening and research only. None: not read - a go-ahead, Continue, a message at a stop,
    or a turn run without steps.
    steered_with (plan AN.48, 48c): the advocate's words that make the matter be thought again while it waited - each {"text",
    "documents", "at"}, as a steer is - joining it as their words; the matter is understood again with them (D149's rethink).
    appended (48h, D159): what the advocate added while the matter waited, kept as their own messages after the latest one;
    the research stays as it is."""
    if not session_current():
        raise ConversationRefused("Sign in again before continuing.", status=401)
    effort = reasoning.DEFAULT_CHOICE if effort is None else effort
    if effort not in reasoning.CHOICES:
        raise ConversationRefused("Choose how thorough NM is from the list it offers.", status=422)
    chosen = None if chosen_model is None and effort == reasoning.DEFAULT_CHOICE else {
        "model": chosen_model, "effort": effort}
    choice = tuple((name, value) for name, value, default in (
        ("model", chosen_model, DEFAULT_TURN_MODEL), ("effort", effort, reasoning.DEFAULT_CHOICE))
        if value is not None and value != default)
    if matter_id is None:
        # Another turn of this conversation that stopped after showing part of its answer
        # is saved first, with what it showed (P27); this same turn sent again starts afresh.
        try:
            stored = store.load(chat_matter_id(advocate_id, stored_chat(advocate_id, chat_id, turn_id)))
        except (OSError, ValueError) as exc:
            raise ConversationRefused("The conversation could not be loaded reliably.") from exc
        if stored is not None and stored.advocate_id == advocate_id:
            try:
                held = shown_of(stored)
            except ValueError:
                held = {"turn_id": None}
            if held is not None and held["turn_id"] is not None and held["turn_id"] != turn_id and running(held["turn_id"]):
                # Plan AN.42 (D77): one answer at a time in a conversation; what is written meanwhile waits in the queue.
                raise ConversationRefused("NM is still working on your earlier message in this conversation. Your new message "
                                          "can wait above the message box until that answer is ready.", code="turn_in_progress")
            if held is not None and held["turn_id"] != turn_id:
                # Plan AN.41 (D71): a new message sent instead of Continue or Discard saves the answer that stopped as it is.
                recover(store, stored, advocate_id, running=running, session_current=session_current)
            # What another message asked and was never saved with (its turn stopped before showing anything) is withdrawn;
            # this same message sent again reuses it (plan AN.37, D40).
            try:
                current = store.load(stored.id)
                waiting = asking_of(current)
            except (OSError, ValueError):
                current, waiting = None, None
            if waiting is not None and waiting["turn_id"] != turn_id and not running(waiting["turn_id"]):
                try:
                    drop_asking(store, current)
                except (OSError, StaleWrite, ValueError):
                    log.warning("What an earlier message asked could not be withdrawn", exc_info=True)
    context = open_turn(store, advocate_id=advocate_id, message=message, turn_id=turn_id,
                        chat_id=chat_id, matter_id=matter_id, expected_version=expected_version,
                        documents=documents, choice=choice)
    if context.rows:
        saved_rows(context.matter, advocate_id)
    if context.replay is not None:
        return commit_turn(store, context, elements=[], activities={}, session_current=session_current)
    if attempts is None:
        raise ConversationRefused("Conversation processing is not configured.", status=503,
                                  code="attempt_storage_unavailable")
    if go is not None and go.get("guided") is not None and context.rows:
        # Plan AN.62 (D309): guided intake is a new matter's; a follow-up starts from the conversation as it stands (D175).
        go = stepwise.unguided(go)
    gate = stepwise.Gate(go)
    identity = digest([advocate_id, context.chat_id, turn_id, *stepwise.attempt_part(go)])
    # The committed conversation the request was made on: what a turn shows while it works
    # is saved beside it, and a same request sent again still matches (P27).
    binding = digest({"request": context.request, "version": committed_version(context.rows),
                      "previous": context.rows[-1]["digest"] if context.rows else None})
    try:
        # Plan AN.50 (50b2, D188): the conversation was read just now and holds no answer to this request (one saved is
        # returned above, without a claim), so an attempt whose save could not be confirmed is settled here and goes on.
        claim = attempts.claim(identity, binding, unsaved=True)
    except AttemptRefused as exc:
        raise _attempt_refusal(exc, context) from exc
    token = claim["token"]

    def finish(state, code=None):
        try:
            attempts.finish(identity, token, state, code)
        except AttemptRefused as exc:
            raise _attempt_refusal(exc) from exc

    calls = TurnCalls(model, corrections_used=claim["corrections_used"],
                      reserve_correction=lambda: attempts.consume_correction(identity, token),
                      effort=effort, chosen=chosen, stronger=stronger, stopping=stopping,
                      gate=gate.call if gate.stepwise else None)
    # What the answer shows as each part passes is saved beside the conversation then (P27),
    # and the page told how much there is to show (P26).
    holder, report = {"context": context, "shown": 0, "asking": None, "model": None}, _reporter(progress)
    # The writes beside the conversation - what is shown, what is asked and answered - come from several threads (P26; plan
    # AN.37): one at a time, each on the version the last left.
    beside = threading.Lock()
    try:
        before = shown_of(context.matter)
    except ValueError:
        before = None
    same = before if before and before["turn_id"] == turn_id else None
    if same is None and gate.guided and stepwise.opening(go):
        go = stepwise.guided(go, factual=True)
        gate.through(go)
    base = same["base_version"] if same else context.matter.version
    # Plan AN.41 (D66): the message and its files are saved with the conversation before any AI work begins. The same message
    # sent again - Continue - starts from what it saved (D70), with what steered it (D79).
    resume = (None if same is None else same["steps"] if "steps" in same else steps_from(same))
    if same is not None and resume is not None:
        # Plan AN.52 (52h, D214): a steer the advocate was told was taken, saved beside the conversation, which the run that
        # was to take it never did (a restart came first). It joins the turn now as the advocate's words, as any steer does.
        has = {(steer["text"], steer["at"]) for steer in same.get("steers", ())}
        lost = [steer for steer in steering_of(context.matter, turn_id) if (steer["text"], steer["at"]) not in has]
        if lost:
            steered_with = [*lost, *(steered_with or ())]
    rethought = bool(steered_with) and resume is not None
    if rethought:
        # Plan AN.48 (48c; D149's rethink, today's Steer): what the advocate added while the matter waited joins it as their words;
        # the matter is understood again with them, each dispute's research kept where the new plan asks what it answered, and
        # the analyses written before are written again once asked for.
        resume = {**resume, "answered": None, "cases": {}}
    held = sent(turn_id, context.request, context.message, context.documents, base,
                at=datetime.now(timezone.utc).isoformat(), steps=resume,
                steers=[*(same.get("steers", ()) if same is not None and resume is not None else ()), *(steered_with or ())],
                go=go, added=[*(same.get("added", ()) if same is not None and resume is not None else ()), *(appended or ())])
    if resume is not None:
        held["elements"], held["metrics"] = ([] if rethought else same["elements"]), same["metrics"]
    # Plan AN.62 (D370): what the record goes back to where this run's answer is withheld.
    began_with = {name: held[name] for name in ("elements", "metrics", "steps", "go") if name in held}
    if held["steers"]:
        context = replace(context, steers=tuple(held["steers"]))
        holder["context"] = context
    if held.get("added"):
        # Plan AN.48 (48h, D159): the advocate's added messages, in every step still to come.
        context = replace(context, added=tuple(held["added"]))
        holder["context"] = context
    keeper = _Keeper(store, holder, beside, held, report)
    try:
        keeper.write()
    except (OSError, StaleWrite, ConversationRefused, ValueError) as exc:
        finish("retryable", "not_saved")
        raise ConversationRefused("Your message could not be saved, so NM has not started on it. Sending it again is safe.",
                                  status=503, code="message_not_saved", retryable=True) from exc
    report("sent", chat_id=context.chat_id)
    # Plan AN.58 (D287): a message sent step by step, and not sent before, is read for how it asks to be worked; its step's
    # tentative time is said once that is known (in the work, below).
    reads_way = way is not None and same is None and stepwise.opening(go)
    # Plan AN.48 (48e, D140): a step's tentative time, said while it runs and kept beside the time it took.
    began = time.monotonic()
    estimated = (stepwise.estimate(go, None if rethought else resume, tentative.pages_of(context.documents))
                 if gate.stepwise else None)
    if estimated is not None and not reads_way:
        report("tentative", seconds=estimated)

    # Plan AN.50 (50c, D189): nothing writes beside the conversation once its final save begins - the save holds the lock each such
    # write takes - and a write that waited for it (a late title, a message queued meanwhile) is made on the conversation as saved.
    final = {"saved": False}

    def write_beside(change):
        with beside:
            if final["saved"]:
                current = store.load(holder["context"].matter.id)
                if current is not None and current.advocate_id == holder["context"].matter.advocate_id:
                    holder["context"] = replace(holder["context"], matter=current)
            holder["context"] = change(holder["context"])
    if attach is not None:
        attach(advocate_id, context.chat_id, write_beside)
    try:
        titled = title_of(context.matter)
    except ValueError:
        titled = None
    titling = {}

    def entitled(payload, plan):
        """Plan AN.43 (D82, D84): the conversation's title, written once the matter is understood - beside the research, never
        holding the answer up - where it has none yet. Once NM has named it, it stays as named."""
        if entitle is None or titling or titled is not None:
            return

        def write():
            try:
                text = entitle(titles.material(payload, plan))
            except (ModelError, ModelPermissionRefused, EgressRefused) as exc:
                log.warning("No title was written for the conversation: %s", type(exc).__name__)
                return
            if text is None:
                return
            try:
                write_beside(lambda current: hold_title(store, current, {"text": text,
                                                                          "from_matter": titles.understood(plan)}))
            except (OSError, StaleWrite, ConversationRefused, ValueError):
                log.warning("The conversation's title could not be saved", exc_info=True)
                return
            # D84: the page reads the conversation again when its saved work moves on, and finds the title there.
            keeper.saved += 1
            report("saved", saved=keeper.saved, chat_id=context.chat_id)
        titling["thread"] = threading.Thread(target=write, name="turn-title", daemon=True)
        titling["thread"].start()

    def shown(elements, state, metrics):
        def change(held):
            held["elements"], held["metrics"] = elements, metrics
            held["steps"] = {**held["steps"], "answered": state}
        if not keeper.now(change):
            # The answer goes on; its commit decides what is saved.
            return
        holder["shown"] += 1
        report("shown", shown=holder["shown"], chat_id=context.chat_id)

    def sealed(state):
        """What the turn asked and the answers as they stand, sealed beside the conversation (plan AN.37, D40)."""
        try:
            with beside:
                holder["context"] = hold_asking(store, holder["context"], state)
        except (OSError, StaleWrite, ConversationRefused, ValueError):
            # The window goes on; the turn's commit saves what was asked and answered.
            log.warning("What the turn asked could not be saved beside the conversation", exc_info=True)

    asked_before = [question["question"] for row in context.rows if "asked" in row for question in row["asked"]["questions"]]
    try:
        again = asking_of(context.matter, turn_id)
    except ValueError:
        again = None

    window_lock = threading.Lock()

    def opened(admitted):
        """Plan AN.37 (D87): the turn's one window - opened by the first questions put to the advocate, the model's or code's,
        with what this same message asked before (a retry, D40) - with the questions given added to it. Returns their IDs (None
        for one the window has no room for), and the window."""
        with window_lock:
            asking, fresh = holder["asking"], holder["asking"] is None
            if fresh:
                state = again["state"] if again is not None else {"questions": [], "answers": []}
                # Plan AN.48 (48d): end to end step by step, the defaults stand at once (D135, D142); otherwise as before.
                asking = questions.Asking(state["questions"], hold=sealed, report=report,
                                          **({"wait": gate.question_wait()} if gate.question_wait() is not None else {}))
                if asking.questions:
                    asking.start(given={entry["id"]: {"chosen": entry["chosen"], "other": entry["other"]}
                                        for entry in state["answers"] if entry["how"] != "assumed"})
            ids = asking.add(admitted) if admitted else []
            if fresh and asking.questions:
                holder["asking"] = asking
                if desk is not None:
                    desk.open(turn_id, asking)
            return ids, holder["asking"]

    def ask(interpreted, plan, payload, scope):
        """Plan AN.37: the questions - the model's as code admits them, or those this same message asked before - shown to the
        advocate; returns the window, or None where nothing is asked. The model is asked once in a run (a steer keeps them)."""
        if holder["model"] is None:
            if scope is not None:
                understanding = (plan.get("proposal") or {}).get("understanding") or {}
                disputes = [dispute for dispute in understanding.get("disputes") or [] if dispute["id"] in scope]
                earlier = (again or {}).get("state", {}).get("questions", [])
                previous = [item for item in earlier if item.get("asked_by", "model") != "code"]
                # Time limits belong to the matter. Earlier question work does not discharge a new dispute.
                asked_places = {place for item in previous for place in item.get("depends") or ()}
                unasked = [dispute for dispute in disputes if dispute["id"] not in asked_places]
                admitted = []
                if propose is not None and unasked:
                    ids = [dispute["id"] for dispute in unasked]
                    seen = [*asked_before, *(item["question"] for item in earlier)]
                    proposal = plan["proposal"]
                    scoped_plan = {**plan, "proposal": {
                        **proposal, "understanding": {**understanding, "disputes": unasked},
                    }}
                    offered = propose(calls, payload, interpreted, scoped_plan, seen)
                    if isinstance(offered, list):
                        offered = [{**item, "depends": ids} if isinstance(item, dict) and item.get("depends") == []
                                   else item for item in offered]
                    admitted, refused = questions.admit(offered, asked_before=seen, disputes=ids)
                    if refused:
                        log.info("Questions code did not show: %s", "; ".join(item["why"] for item in refused))
                holder["model"] = [*previous, *admitted]
            elif again is not None:
                holder["model"] = [question for question in again["state"]["questions"]
                                   if question.get("asked_by", "model") != "code"]
            elif propose is None:
                holder["model"] = []
            elif gate.stepwise and resume is not None and resume.get("limits") is not None:
                # Plan AN.48 (48a1): a matter worked step by step is asked its questions once, in the step that researched it (its
                # time limits are saved after them); where that step asked nothing, a later step does not ask again.
                holder["model"] = []
            else:
                understanding = (plan.get("proposal") or {}).get("understanding") or {}
                disputes = [dispute["id"] for dispute in understanding.get("disputes") or []]
                admitted, refused = questions.admit(propose(calls, payload, interpreted, plan, asked_before),
                                                    asked_before=asked_before, disputes=disputes)
                if refused:
                    log.info("Questions code did not show: %s", "; ".join(item["why"] for item in refused))
                holder["model"] = admitted
        if not holder["model"]:
            return None
        return opened(holder["model"])[1]

    def settle(asked):
        """Plan AN.37 (D87): code's questions - which Act or judgment a name means - put in the window and waited for, each its
        own WAIT; one asked before in this conversation, or past the window's room, goes on with its default. Returns each
        question as asked with its answer (None: the default)."""
        admitted, refused = questions.admit(asked, asked_before=asked_before,
                                            disputes={name for question in asked for name in question["depends"]})
        if refused:
            log.info("Questions code did not show: %s", "; ".join(item["why"] for item in refused))
        shown = {position - 1 for position in range(1, len(asked) + 1)} - {item["position"] - 1 for item in refused}
        ids, asking = opened(admitted) if admitted else ([], holder["asking"])
        if gate.asks() and asking is not None and ids:
            # Plan AN.48 (48d; D154): step by step, code's question ends the research step until it is answered.
            given = asking.answers()
            if any(identity is not None and given.get(identity, {}).get("how") not in ("answered", "late") for identity in ids):
                raise stepwise.Waiting(stepwise.ASKED)
        answers = asking.wait_for(ids) if asking is not None and ids else {}
        by_place = dict(zip(sorted(shown), ids))
        out = []
        for place, question in enumerate(asked):
            identity = by_place.get(place)
            given = answers.get(identity) if identity is not None else None
            out.append((question, given if given is not None and given["how"] != "assumed" else None))
        return out

    def said_kept(kept, exc):
        """Kept is said only where it was written (plan AN.50, 50b3): a stop the store would not take is not shown as kept, and what
        became of the message is then not known (plan AN.62, D370): never that it was not saved. It names the conversation it was
        kept in, which for a new conversation the request could not."""
        exc.kept = bool(kept)
        exc.chat_id = holder["context"].chat_id
        if not kept and isinstance(exc, ConversationRefused) and exc.committed == "not_committed":
            exc.committed = "unconfirmed"

    def stopped(code, exc, *, answered=None):
        """Plan AN.41 (D69): the turn stopped part-way; all it finished is kept with why, for Continue or Discard."""
        said_kept(keeper.stop(code, answered=answered), exc)
    # Plan AN.48 (48c): a matter given words while it waited is understood again with them, as a steer is (D79).
    steered = rethought

    def earlier(holds):
        """Plan AN.64 (D380): the conversation as it stood with so many of the messages that steered the turn and were added to it."""
        return replace(context, steers=context.steers[:holds["steers"]], added=context.added[:holds["added"]]).payload()
    # Plan AN.48 (D175): a follow-up worked step by step, not yet understood, may start from the last saved answer's understanding.
    follow = (follow_up.earlier(context.rows)
              if gate.stepwise and not rethought and not (resume or {}).get("understood") else None)
    try:
        if reads_way:
            go = _worked_as_asked(calls, context, go, gate, keeper, report, way)
            began_with["go"] = go  # D370: how the message asked to be worked was read once, and stays
            if not gate.end_to_end:
                report("tentative", seconds=estimated)
        while True:
            try:
                elements, activity, metrics = prepare(calls, context.payload(), searcher,
                    case_index=case_index, provision_reader=provision_reader, progress=progress,
                    held_acts=held_acts, shown=shown, ask=ask, keep=keeper, resume=resume, steered=steered,
                    on_understood=entitled, settle=settle, gate=gate, follow=follow,
                    told={"steers": len(context.steers), "added": len(context.added)}, earlier=earlier)
                break
            except StopRequested:
                taken = steers() if steers is not None else []
                if not taken:
                    raise
                # Plan AN.42 (D79): the answer continues with the steer - from the steps finished so far, each kept where it still
                # answers what the steered conversation asks. What was shown before it is only the words each section is reviewed
                # again from: it is no longer kept as finished, so that no Continue after this could pass the steer over.
                resume, steered = deepcopy(keeper.held["steps"]), True

                def steering(held):
                    held["steers"] = [*held["steers"], *taken]
                    held["steps"] = {**held["steps"], "answered": None, "cases": {}}
                keeper.now(steering)
                # D370: from a steer on, what a withheld answer goes back to is the work the steer left, none of it shown as finished.
                began_with.update(elements=[], metrics={}, steps=keeper.held["steps"])
                context = replace(context, steers=(*context.steers, *taken))
                with beside:  # a write beside the conversation may be under way: the turn's context changes between writes
                    holder["context"] = replace(holder["context"], steers=context.steers)
                # Whatever of the earlier work is still under way stops at its next call; the steered answer goes on.
                calls = calls.successor()
                report("steering")
        # Nothing more is saved as the turn works: what it made is saved with it, below - the title first, where it is still
        # being written (a short call; the answer is not held up for longer than TITLE_WAIT).
        if titling:
            titling["thread"].join(TITLE_WAIT)
        keeper.close()
        if holder["asking"] is not None:
            # Plan AN.37: what was asked, and the answers as they stand now, are saved with the turn - a question no writing
            # waited on with its default, as assumed.
            holder["asking"].settle()
            context = replace(context, asked=holder["asking"].state())
            with beside:
                holder["context"] = replace(holder["context"], asked=context.asked)
        # The one check of the answer, as it is saved (P46): what its checks share is derived
        # once (P35).
        with replay_scope.replaying():
            validate_activity(activity, context.payload(), elements)
    except AttemptRefused as exc:
        keeper.close()
        raise _attempt_refusal(exc) from exc
    except stepwise.Waiting as exc:
        # Plan AN.48 (D134, 48a1-48a2): the step the advocate allowed is done; the matter waits for their go-ahead, with all it
        # finished kept - the title first, where it is still being written. Not a failure: the step's attempt is retryable, so
        # that the go-ahead (or Continue) goes on from here.
        if titling:
            titling["thread"].join(TITLE_WAIT)
        refusal = ConversationRefused(STOPS["waiting"], status=409, code="waiting", retryable=True)
        said_kept(keeper.stop("waiting", waiting=exc.after, timed=(estimated, time.monotonic() - began),
                              rechecked=gate.rechecked), refusal)
        finish("retryable", "waiting")
        refusal.metrics = calls.metrics()
        raise refusal from exc
    except StopRequested as exc:
        # Plan AN.42 (D78): stopped by the advocate after the step in progress; every piece finished is kept.
        refusal = ConversationRefused(STOPS["stopped"] + " What NM had finished is kept.", status=409, code="stopped",
                                      retryable=True)
        stopped("stopped", refusal)
        finish("retryable", "stopped")
        refusal.metrics = calls.metrics()
        raise refusal from exc
    except ModelPermissionRefused as exc:
        # Never turned into an answer here; what was finished stays saved beside the conversation for Continue (D69).
        stopped("model_permission_required" if session_current() else "signed_out", exc)
        finish("retryable", "model_permission_required")
        raise
    except EgressRefused as exc:
        # A DISPATCH THE INSTALLATION REFUSED IS A STOP OF ITS OWN (plan AN.53, 53e3, D236). It went out of the turn as it was:
        # what NM had finished was kept, the advocate was answered with a server error, and the stop was recorded as NM's own
        # fault. It is not a model's failure and nothing here retries it; it is never turned into an answer. The gate's own line
        # - which recipient, which kind of material - is the operator's: it is logged, and the advocate is told in code's words.
        refusal = ConversationRefused(STOPS["sending_refused"] + " What NM had finished is kept.", status=503,
                                      code="sending_refused", retryable=True)
        stopped("sending_refused", refusal)
        refusal.diagnosis = _diagnosis("sending_refused", exc, calls)
        log.warning("Message not answered: %s (%s)", refusal.diagnosis, str(exc)[:300])
        finish("retryable", refusal.diagnosis)
        refusal.metrics = calls.metrics()
        raise refusal from exc
    except OwnRequestRejected as exc:
        # NM'S OWN REJECTED REQUEST IS NOT AN OUTAGE (plan AN.52, 52i, D215; the review's F-31; defect shape S10). It came here as
        # a model error: the turn went on without the step and saved an answer, or said the service could not be reached and
        # offered a Continue that could never work. It is a stop of its own: said in code's words, what NM had finished kept,
        # nothing sent again. What the provider said is the operator's - in the server's log and the attempt's diagnosis.
        said = exc.__cause__ or exc
        refusal = ConversationRefused(STOPS["request_rejected"] + " What NM had finished is kept.", status=503,
                                      code="request_rejected", retryable=True)
        stopped("request_rejected", refusal)
        refusal.diagnosis = _diagnosis("request_rejected", said, calls)
        log.error("Message not answered: %s (%s: %s)", refusal.diagnosis, type(said).__name__, snippet(str(said), 300))
        finish("retryable", refusal.diagnosis)
        refusal.metrics = calls.metrics()
        raise refusal from exc
    except ModelError as exc:
        withheld = None
        if isinstance(exc, ContextOverflow):
            withheld = "context_capacity"
            why = "This conversation exceeds the current processing capacity. Your saved conversation is unchanged."
            code = "context_capacity"
        elif isinstance(exc, UsageLimitReached):
            # The provider's account has no credit left (owner decision P51, 25 Oct 2026): said in the owner's words, status
            # 402 for it. Plan AN.41 (D69): what NM finished is kept beside the conversation (kept), and Continue works once that
            # is put right; the saved conversation itself is unchanged.
            why = USAGE_LIMIT_MESSAGE + " Your saved conversation is unchanged."
            code = "usage_limit"
        elif isinstance(exc, (ReleaseWithheld, CorrectionUnavailable, SchemaViolation)):
            # What the check still found, and what the advocate can do (owner decision,
            # 17 Oct 2026), where the release boundary itself withheld the answer (G-CORE: nothing of it is kept).
            integrity = isinstance(exc, ReleaseWithheld) and str(exc).startswith("G-")
            withheld = "source_unconfirmed" if integrity else "answer_withheld"
            found = getattr(exc, "found", None)
            why = ("I could not provide a sufficiently reliable answer to this message. "
                   + (f"After the rewrites NM may make, the independent check still found: {found} You can "
                      "send the message again, narrow it, or add a fact or document it may need. " if found else "")
                   + "Your saved conversation is unchanged.")
            code = "answer_withheld"
        else:
            why = "The response could not be completed at present. Your saved conversation is unchanged."
            code = "response_unavailable"
        refusal = ConversationRefused(why, status=402 if code == "usage_limit" else 503, code=code,
                                     retryable=withheld is None or withheld not in NO_CONTINUE)
        if withheld is None:
            stopped(code, refusal)
        else:
            # Plan AN.62 (D370): the withheld answer is withdrawn whole, and what the advocate sent stays with why.
            said_kept(keeper.withhold(withheld, began_with), refusal)
            if refusal.kept:
                refusal.why += " Your message and files are saved."
                if holder["shown"]:
                    refusal.why += " The sections shown so far have been withdrawn."
        refusal.diagnosis = _diagnosis(code, exc, calls)
        # A gate's fixed names, or a provider failure's own kind and message (17 Oct 2026:
        # a failed call's reason was lost); never the message, a draft or the review's words.
        log.warning("Message not answered: %s%s", refusal.diagnosis,
                    f" ({exc})" if isinstance(exc, ReleaseWithheld) and str(exc).startswith("G-")
                    else f" ({type(exc).__name__}: {str(exc)[:300]})" if code != "answer_withheld" else "")
        finish("retryable" if refusal.retryable else "terminal", refusal.diagnosis)
        refusal.metrics = calls.metrics()
        raise refusal from exc
    except Exception:
        # Not a model failure and not disguised as one: what was finished is kept, the failure goes on to its owner.
        keeper.stop("failed")
        finish("retryable", "failed")
        raise
    keeper.close()
    _reporter(progress)("saving")
    # Plan AN.48 (48b): a matter finished with the analyses of some of its disputes says so above the answer.
    partly = stepwise.unasked(activity["sections"]) if gate.stepwise and "sections" in activity else None
    if gate.stepwise and "way" not in go:
        # 48e (D140): each step's tentative time beside the time it took, kept with the answer's own record - none for a message
        # worked straight through as it asked (D287), whose time was never said.
        metrics = {**metrics, "steps_timed": stepwise.timed(go, estimated, time.monotonic() - began)["times"]}
    try:
        records = checklist.records(context.payload(), activity)
        partly_said = {"service_status": PARTLY_SAID.format(written=partly[0], of=partly[1])} if partly else {}
        with beside:  # 50c: the final save holds the lock every write beside the conversation takes, so none lands under it
            try:
                response = commit_turn(store, holder["context"], elements=elements, activities=activity, records=records,
                                       metrics=metrics, session_current=session_current, **partly_said)
            except ConversationRefused as exc:
                final["saved"] = exc.committed == "committed"
                raise
            final["saved"] = True
    except ConversationRefused as exc:
        # A later request reads the conversation before the attempt (plan AN.50, 50b2b): an answer saved is returned with no model
        # call, one known not saved is kept for Continue (below), and an outcome that could not be confirmed is settled by it.
        state = {"committed": "finished", "not_committed": "retryable"}.get(exc.committed, "unconfirmed")
        if state == "retryable":
            # Plan AN.41: the finished answer is kept for Continue, which saves it.
            stopped("signed_out" if exc.status == 401 else "not_saved", exc,
                    answered=(elements, {key: activity[key] for key in ("sections", "cross_check", "overview")}))
        finish(state, exc.code)
        raise
    try:
        finish("finished")
    except (ConversationRefused, EgressRefused):
        # The committed response is authoritative. Failure to close auxiliary
        # bookkeeping cannot erase it or induce the caller to repeat its effect.
        pass
    return response


def _attempt_refusal(exc, context=None):
    """What an attempt's refusal is told as. context: the conversation as it was read, where the turn had not begun - a message whose
    answer was withheld is kept there with why (plan AN.62, D370), and the same request sent again is shown that stop."""
    if exc.code == "busy":
        return ConversationRefused("NM is still working on this answer.", code="turn_in_progress",
                                   committed="unconfirmed")
    if exc.code == "terminal":
        refusal = ConversationRefused("This message could not be answered reliably. "
            "Its previous outcome has been retained.", status=409, code="answer_withheld")
        try:
            held = shown_of(context.matter, copied=False) if context is not None else None
        except ValueError:
            held = None
        if held is not None and held["turn_id"] == context.turn_id and held.get("stopped"):
            refusal.kept, refusal.chat_id = True, context.chat_id
        return refusal
    if exc.code == "conflict":
        return ConversationRefused("This request identity no longer matches its original conversation.",
                                   status=409, code="request_conflict")
    return ConversationRefused("The previous processing attempt could not be confirmed. "
        "Your saved conversation is available to reopen.", status=503,
        code="attempt_unconfirmed", committed="unconfirmed")
