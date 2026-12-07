"""Plan AN.67 (D315, D323; owner, 19 and 22 Nov 2026): drafting on request - a document written part by part from a versioned
template, on the shared loop runner (rounds.py, D322), not as an open-ended agent.

The template is the plan: its parts, in order, each with what it is for and the particulars it states, and the law it rests on.
The writer drafts every part from the conversation with its papers, the held law the research admitted and the time limits code
worked out; code then checks each part mechanically - every passage it rests on is one NM owns, every particular stands in the very
words of the passage it cites and in the paragraph, every particular is stated or marked as missing, no date is worked out - and a
part at fault is written again on its own, told what was wrong.

Piece 23b: a draft code finds nothing in is reviewed independently, whole, against the whole conversation, the held law and the time
limits, for what it adds, leaves out, frames otherwise or contradicts. Code admits each finding to the part it names; the parts found
at fault are written again, told what the review found, checked by code again and the draft reviewed again. Code's checks and the
review share one allowance of rewrites, as an answer's section does (REWRITES, P25), and the draft as last rewritten is always
reviewed. The rounds end when the review finds nothing and code nothing (rounds.COMPLETE), when a rewrite corrects nothing, at the
allowance, or when the writer or the reviewer cannot be asked. What is still at fault is kept with what found it, for the advocate to
see: the draft is for the advocate's review (SEQ.7), never sent by NM.

The saved draft keeps its template, each round - a writing with what code found of it, or a review with what code admitted of it -
and the parts as they stand; on reading it is checked again from those alone (P46). Piece 23c: the saved draft as a Word file,
from what it saved and nothing else. The request that starts a draft (23d) builds on it.

Piece 23d1 (D330): the first template NM holds, the demand notice under section 138 of the Negotiable Instruments Act, 1881, as
version 1. A template may now hold set wording - a part code writes from wording the owner agreed, filling in only particulars the
writer stated in the other parts, never the writer's to write - a part used only when the papers show what it needs, a value code
works out from a stated particular (the cheque's amount in words), and fixed notes for the advocate that go with every draft of it.
A part of set wording is composed again after every writing, so the review, the saved draft and its reading see it as it stands; what
the review finds in it is kept for the advocate and never written again.

Piece 23d4 (D331): a draft changed as the advocate asks. A change begins from the latest version as saved - its parts, what code and
the last review found in them - and writes again the parts the advocate's message asked to change, the writer told which message
asks it; then code's checks and the review of the whole draft follow, with an allowance of rewrites of its own, as for any draft.
It is saved as the draft's next version, keeping the parts asked and the message that asked; read again, it is checked from the
version before it. Each draft keeps how many messages the advocate had added while the matter waited when it was written, and is
checked against the conversation as it then stood (written_from), so that a later message cannot unsettle what code found of it.

Piece 23d5 (D331, D309): a draft asked for in the advocate's message. Where the understanding of the message marks a request whose
work is drafting (asked_drafting), one small call reads which held document it asks for and for which disputes (asked_for); the
turn drafts it, as a stop's draft is, where the dispute's research rests on it (rests_on) - in a run that writes and finishes.

D352 (from the paid run of 24 Nov 2026): a writer that marks a particular as not given and also lists it among the paragraph's
particulars, its own mark as the words and no source, is taken as marking it missing (_taken_in) - not as citing a passage not
offered, which spent every rewrite of that run and left three parts flagged.

D383 (AN.62's step 5), contract v3, for drafts written from now on; a v2 draft, and a change of one, keeps v2's rules (P46). The
first usable draft is reviewed at once, with code's findings standing, so that a correction is left for what the review finds (_next).
Code numbers the paragraphs of a template's numbered parts and fills the marks by which one paragraph names another; a verification is
composed by code from what each paragraph says the deponent's knowledge of it rests on. Each paragraph is bound to its sources by code
(draft_checks.py), and the review says which paragraph a finding is of and whether it is material. What still does not stand at the
end is withheld from the draft's text where it stands, with its words and the reason kept for the advocate, and nothing code writes
rests on it; each paragraph keeps, in words, what it rests on (_standing). Every later reading shows exactly that.
"""
from __future__ import annotations

import itertools
import json
import re
from copy import deepcopy
from datetime import datetime
from typing import cast
from xml.etree import ElementTree

from nm.core_engine import answer_sources, draft_checks, reasoning, research, research_note, response_writer
from nm.core_engine import rounds as runner
from nm.core_engine.calls import CorrectionUnavailable, TurnCalls
from nm.core_engine.understanding import REFERENCE, select, source_catalogue
from nm.shared.citation_contracts import (
    ProvisionKeyState,
    bind_provision_key,
    instrument_key,
    statute_title,
)
from nm.shared.clock_contracts import IST
from nm.shared.model_port import (
    ModelError,
    Prompt,
    SchemaViolation,
    Tier,
    canonical_schema_data,
    require_schema,
)

#: v2 (23b): a draft's rounds are its writings and its reviews. No draft was ever saved under v1 (23a): no template was held and
#: nothing called it, so v1 is not read.
V2 = "core_draft_v2"
#: v3 (D383): as the words at the head of this file say.
V3 = "core_draft_v3"
#: v4: only a template part's own unresolved particulars can appear as markers.
V4 = "core_draft_v4"
#: v5: the figure check excludes only recognized calendar date spans.
V5 = "core_draft_v5"
CONTRACT = V5
CONTRACTS = (V2, V3, V4, V5)
OPERATION = "core_draft_writer"
REVIEW_OPERATION = "core_draft_review"
#: The rewrites a draft may make of its parts at fault, as an answer's section may (calls.SECTION_ALLOWANCE, P25), whether code or
#: the review found the fault.
REWRITES = 2
#: The two kinds of round a draft keeps.
WRITING, REVIEW = "writing", "review"
#: Where a particular not given would go, as the writer marks it: [[its id]].
_MARK = re.compile(r"\[\[([a-z0-9_]+)\]\]")
#: v3: where one paragraph names another that code numbers, as the writer marks it: [[part id.its place in that part]].
_REFERENCE = re.compile(r"\[\[([a-z0-9_]+)\.(\d{1,3})\]\]")
#: v3: one such reference, or several joined in a list, and the words before it that already say what it refers to.
_REFERENCES = re.compile(rf"{_REFERENCE.pattern}(?:(?:\s*(?:,|;|&|–|-|\band\b|\bto\b|\bor\b)\s*){{1,2}}{_REFERENCE.pattern.replace('(', '(?:')})*")
_SAYS_PARAGRAPH = re.compile(r"(?:\bparagraphs?|\bparas?\.?|¶)\s*$", re.I)
#: v3: a number a writer put at the head of a paragraph code numbers.
_LEADING_NUMBER = re.compile(r"^\s*(?:\(\d{1,3}\)|\d{1,3}(?:\.\d{1,2})*[.)])\s+")
#: The draft's status until the advocate has reviewed it (SEQ.7).
FOR_REVIEW = "for_advocate_review"
#: 23d4: the versions of one dispute's draft a matter keeps - a bound on what its record holds; a change beyond it is not made.
MOST_VERSIONS = 20
#: What every saved draft keeps; from 23d4 also how many messages the advocate had added when it was written ("added"), and, for a
#: version that changes the one before, the change asked ("change").
_KEYS = frozenset({"contract", "template", "rounds", "stopped", "parts", "beside", "reviewed", "state"})
#: What the review may find of a part, and how the writer and the advocate are told it.
FINDS = {"adds": "states what nothing given bears out",
         "leaves_out": "leaves out what it needs and the conversation gives",
         "frames": "presents something otherwise than the papers or the advocate do",
         "contradicts": "says the opposite of what the papers, the advocate or the held law say"}

STRING = {"type": "string"}
STRINGS = {"type": "array", "items": STRING}


def _object(fields):
    return {"type": "object", "additionalProperties": False, "required": list(fields), "properties": fields}


PARAGRAPH = _object({"text": STRING, "source_ids": STRINGS,
                     "particulars": {"type": "array", "items": _object({"particular_id": STRING, "words": STRING,
                                                                       "source_id": STRING})},
                     "missing": STRINGS})
SCHEMA = _object({"parts": {"type": "array", "items": _object({"part_id": STRING, "paragraphs": {"type": "array",
                                                                                                "items": PARAGRAPH}})}})
REVIEW_SCHEMA = _object({"findings": {"type": "array", "items": _object({
    "part_id": STRING, "kind": {"type": "string", "enum": list(FINDS)}, "said": STRING, "why": STRING, "source_ids": STRINGS})}})
#: v3: what a paragraph's contents rest on for the person who swears to it, as a verification says it; NOT_GIVEN where nothing given
#: shows how they would know.
BASES = {"knowledge": "true to my own knowledge", "record": "based on the records and believed by me to be true",
         "information": "based on information received and believed by me to be true",
         "law": "submissions of law made on legal advice"}
NOT_GIVEN = "not_given"
SCHEMA_BASED = _object({"parts": {"type": "array", "items": _object({"part_id": STRING, "paragraphs": {
    "type": "array", "items": _object({**PARAGRAPH["properties"], "basis": {
        "type": "array", "items": {"type": "string", "enum": [*BASES, NOT_GIVEN]}}})}})}})
REVIEW_SCHEMA_V3 = _object({"findings": {"type": "array", "items": _object({
    "part_id": STRING, "paragraph": STRING, "kind": {"type": "string", "enum": list(FINDS)}, "said": STRING, "why": STRING,
    "material": {"type": "boolean"}, "source_ids": STRINGS})}})

WRITER = """You are an Indian advocate's junior, drafting a document for the advocate to review before it goes out. You receive the document to be drafted, set out as its parts - what each part is for and the particulars it states - the conversation with the advocate (their messages and the papers they sent, each passage under its ID), the held law our research admitted, each passage under its ID, and the time limits code worked out from the Act and the papers.

Purpose: a draft the advocate can send after their own review: each part doing what it is for, in the formal legal language of such a document, every fact in it the papers' or the advocate's own and every provision the held law's.

The language and the tone: write in the formal legal English of Indian practice, as pleadings, affidavits and notices are written before the High Court for the State of Telangana and the courts below it, keeping each document's established form and formulae - a petition's cause title and 'states as follows', and its prayer in the customary form ('it is therefore prayed that this Hon'ble Court may be pleased to ...'); an affidavit in the first person with the oath its court prescribes ('I make oath and say' for what the deponent knows, 'I am informed by ... and verily believe it to be true' for what another told them, naming the source); a notice's formal demand and its consequence ('Take notice that ...', 'calls upon you', 'constrained to', 'at your risk as to costs and consequences'). Use the terms of art of the law and the court, set out the facts in numbered paragraphs in their order of time, and give dates, sums and numbers in figures and in words. The formality never loosens precision: state each fact as the papers give it and attribute what is another's account, claim no more certainty than the papers give, and threaten nothing the law does not provide.

Outcome: each part, in the order given, as its paragraphs. For each paragraph give the IDs of the passages it rests on. For each particular it states, give the particular's words exactly as the papers or the advocate's messages write them, and the ID of the passage they stand in, and write those words into the paragraph as they stand. Where a particular is given nowhere, do not supply it: write [[its id]] where it would go and list its id under missing. Give a date only as the papers, the advocate or the time limits give it; work none out. Where you are shown faults found in an earlier draft of a part, write that part again so that none of them remains. Where you are told that the advocate asked, in one of their messages, for parts of the draft to be changed, write those parts again as that message asks, as far as the papers, the advocate's words and the held law bear it out. A part shown with its set wording is there so you see how the document runs: its particulars are filled in from the parts you write, so it is not yours to write. A part said to be used only when something holds is given only where the papers or the advocate show that it does.

Work in a loop: draft each part, check each particular and each date against the passage you cite, correct what does not stand there, then give the whole."""

REVIEWER = """You are a senior Indian advocate, reviewing a junior's draft of a document before it goes to the advocate who asked for it. You receive the document as its parts - what each part is for and the particulars it states - the conversation with the advocate (their messages and the papers they sent, each passage under its ID), the held law our research admitted, each passage under its ID, the time limits code worked out from the Act and the papers, and the complete draft, each paragraph under its ID.

Purpose: the advocate can take the draft as a sound starting point for their own review: nothing in it that the papers, the advocate or the held law do not bear out; nothing left out that the document needs and the conversation gives; nothing presented otherwise than the papers or the advocate present it; nothing that contradicts them or the held law.

Where you are told that the advocate asked, in one of their messages, for this draft to be changed, the draft should do as that message asks.

Outcome: each problem you find, as the part it is in (its part_id); what kind it is - adds (states what nothing given bears out), leaves_out (leaves out what the part needs and the conversation gives), frames (presents something otherwise than the papers or the advocate do: an allegation as established, say, or one party for another), contradicts (says the opposite of the papers, the advocate or the held law); the words of the draft that carry it, copied exactly (nothing, for what is left out); why it matters to the advocate; and the IDs of the passages that show it. Where the draft says a particular is needed, the papers and the advocate do not give it and the advocate will supply it - unless the conversation does give it, which the draft then leaves out.

Work in a loop: read the conversation and its papers first, then the draft part by part against them and the held law; check each problem against the passages before you give it, and drop any they do not bear out. List only what you find: no problems means the draft can go to the advocate as it is."""

WRITER_V3 = """Message: You are an Indian advocate's junior. You receive the document to be drafted, set out as its parts and the particulars each part states, the original messages and papers under their source IDs, the held law under its passage IDs, checked time limits, and any checked analysis of the dispute (case_account).

Purpose: a draft the advocate can send after their own review: each part doing what it is for, in the formal legal language of such a document, every fact in it the papers' or the advocate's own and every proposition of law the held law's.

Look for: Before writing a part, resolve each particular listed for that part against the original messages and papers. Look across those sources even where a detail is absent from the checked analysis or an earlier draft. Identify the person, thing, event or capacity the field calls for, and check that the source gives the value for that referent. Use an identified value only to the extent the sources support it, keeping its attribution and any limits on what it establishes or how current it is. Leave a listed particular blank with its template marker where the value it needs is absent, ambiguous or materially conflicting. Treat a previous marker as unresolved only after this same check. If an unlisted fact is material and remains uncertain, state the uncertainty in ordinary words where it belongs in the document.

The language and the tone: write in the formal legal English of Indian practice, as pleadings, affidavits and notices are written before the High Court for the State of Telangana and the courts below it, keeping each document's established form and formulae - a petition's cause title and 'states as follows', and its prayer in the customary form ('it is therefore prayed that this Hon'ble Court may be pleased to ...'); an affidavit in the first person with the oath its court prescribes ('I make oath and say' for what the deponent knows, 'I am informed by ... and verily believe it to be true' for what another told them, naming the source); a notice's formal demand and its consequence ('Take notice that ...', 'calls upon you', 'constrained to', 'at your risk as to costs and consequences'). Use the terms of art of the law and the court, set out the facts in their order of time, and give dates, sums and numbers in figures and in words. The formality never loosens precision: state each fact as the papers give it and attribute what is another's account, claim no more certainty than the papers give, and threaten nothing the law does not provide.

The facts: each is stated as the passage it rests on gives it, with whose statement it is where it is someone's account. What a paper says and what a person says stay apart, and neither is put as settled where the other side may dispute it.

The law: state a proposition only as far as the passage you rest it on states it - its terms, its conditions and its exceptions - and apply each condition only to facts the papers or the advocate give; where a fact a condition needs is not given, say so, or leave its particular marked as needed, rather than assume it. Cite the passage for each provision a paragraph names. Where a ground rests on a judgment, name the judgment as it is given, with a report citation only where a passage given gives one, and say what the passage decides no more widely than it does. Put words in quotation marks only as they stand in a passage you cite for that paragraph.

Outcome: return the requested parts in order, each as its paragraphs. Give each paragraph the IDs of the passages it rests on. For each supported particular, give its template ID, its exact value as a continuous span of original words, and their passage ID. Select only the words that express the requested value, including any qualifier that belongs to it. Code may insert those words verbatim in set wording. Write the surrounding explanation in the paragraph itself. For each unresolved particular use [[its id]] at its place and list that ID under missing. Use only IDs from the current part's particulars for these markers. In the paragraph, name a paper, a provision or a judgment as the document's reader would know it. Use dates supplied by the papers, the advocate or the checked time limits. Leave numbering to code, and refer to another numbered paragraph as [[part_id.n]], with n its position in that part. Rewrite only the requested parts and address the supplied findings, retaining supported wording and corrections already made (corrected_before). Apply requested changes as far as the original sources and held law support them. Return a conditional part only where its stated condition is supported. Leave set wording for code to compose.

Where the form asks for a paragraph's basis, and its part is said to state it, say what its contents rest on for the person who swears to the document: knowledge (what the papers or that person's own account show they themselves did, saw, received or underwent), record (a document), information (what another told them, named in the paragraph), law (a submission made on legal advice) - each that holds - or not_given where nothing given shows how they would know it. What the advocate says that person told them is that person's own account, which they will confirm before they swear: state it in the first person, on the footing the account gives - what they saw, did or underwent as their knowledge, what somebody told them as information from whoever told them. A person knows who they are, and what they themselves did or did not do. What another person told the advocate, or the advocate says of the matter without saying the account is that person's, does not show that the person who swears knows it. Elsewhere leave the basis empty.

Work in a loop: draft each part, check each fact, particular, date, quotation and proposition of law against the passage you cite, correct what does not stand there, then give the whole."""

REVIEWER_V3 = """You are a senior Indian advocate, reviewing a junior's draft of a document before it goes to the advocate who asked for it. You receive the document as its parts - what each part is for and the particulars it states - the conversation with the advocate (their messages and the papers they sent, each passage under its ID), the held law our research admitted, each passage under its ID, the time limits code worked out from the Act and the papers, where we have one our own checked account of what the law requires of this dispute and how the papers stand on it (case_account), and the complete draft: each paragraph under its ID, with the number it carries, the passages it rests on, and, where it is sworn to, what the person swearing is said to know it from.

Purpose: the advocate can take the draft as a sound starting point for their own review: nothing in it that the papers, the advocate or the held law do not bear out; nothing left out that the document needs and the conversation gives; nothing presented otherwise than the papers or the advocate present it; nothing that contradicts them or the held law.

Read each paragraph against the passages it rests on. For a fact: is it what that passage says, and is it given as the account of whoever gives it there? For a proposition of law: is it what that passage states, no wider; are its conditions and exceptions kept; is each condition met only from facts the papers or the advocate give? For what a paragraph is sworn on: do the papers, or that person's own account, show that the person swearing would know it that way? What the advocate says that person told them is their own account, which they confirm before they swear: the document states it in the first person, and that no signed statement of it is among the papers is no fault of the draft. Somebody else who instructed the advocate, or told us of the matter, is not for that reason the one who knows.

Where you are shown what the review before found of a part (found_before), that part has been written again to meet it: judge it as it now stands against the passages, and that it does what that review asked is not itself a problem.

Where you are told that the advocate asked, in one of their messages, for this draft to be changed, the draft should do as that message asks.

Outcome: each problem you find, as the part it is in (its part_id); the paragraph it is in (its ID; nothing where it is of the part as a whole); what kind it is - adds (states what nothing given bears out), leaves_out (leaves out what the part needs and the conversation gives), frames (presents something otherwise than the papers or the advocate do: an allegation as established, say, or one party for another), contradicts (says the opposite of the papers, the advocate or the held law); the words of the draft that carry it, copied exactly (nothing, for what is left out); why it matters to the advocate; whether it is material - whether, left as it is, the document would put before the court or the other side something untrue, unsupported or contrary to the law on a point that counts in the case or to the person swearing to it, or would go without something it cannot properly go without; a matter of style, order or emphasis is not; and the IDs of the passages that show it. Where the draft says a particular is needed, the papers and the advocate do not give it and the advocate will supply it - unless the conversation does give it, which the draft then leaves out.

Work in a loop: read the conversation and its papers first, then the draft part by part against them and the held law; check each problem against the passages before you give it, and drop any they do not bear out. List only what you find: no problems means the draft can go to the advocate as it is."""


def _said_text(value):
    return isinstance(value, str) and bool(value.strip())


def check_template(template):
    """A template as drafting reads it: {"id", "version", "title", "law": {"act", "sections"}, "parts": [{"id", "title", "for",
    "particulars": [{"id", "said"}]}]} - every id once, the parts in order - with, where it has them (23d1), "computed": {id:
    {"from", "as", "said"}} (a value code works out, by a way of _COMPUTE, from a particular a written part states) and "notes" (fixed
    words for the advocate). A part may be set wording ("wording": its paragraphs, each [[id]] in them a particular of a written part
    or a computed value, the part itself stating none) or used only when something holds ("when": what must hold); at least one
    part is written. Any part may begin a page of its own in the Word file ("new_page": True; plan AN.70, D356) - a document drafted
    with the one it accompanies, as an affidavit with its petition. A template drafted only when asked ("asked_only": True; plan
    AN.71, D359) is never offered at a stop: the offer cannot tell which side the advocate acts for. D383: a part may be numbered by
    code ("numbered": the series its paragraphs are counted in, with every other part of it, in order); a computed value may be a
    verification of such a series ("from": the series, "as": a way of _VERIFIES), and set wording in that series says what it rests
    on ("basis")."""
    if (not isinstance(template, dict) or not {"id", "version", "title", "law", "parts"} <= set(template)
            or not set(template) <= {"id", "version", "title", "law", "parts", "computed", "notes", "forum", "word_layout",
                                     "asked_only"}
            or template.get("asked_only", True) is not True
            or not isinstance(template["id"], str) or not template["id"] or type(template["version"]) is not int
            or not _said_text(template["title"])
            or not isinstance(template["law"], dict) or set(template["law"]) != {"act", "sections"}
            or not isinstance(template["parts"], list) or not template["parts"]):
        raise ValueError("A template names itself, its version, its law and its parts")
    if "forum" in template and (not isinstance(template["forum"], list) or not template["forum"]
                                or not all(_said_text(name) for name in template["forum"])):
        raise ValueError("A court-specific template gives the exact accepted names of its forum")
    if "word_layout" in template and (not isinstance(template["word_layout"], str)
                                      or template["word_layout"] not in _WORD_LAYOUTS):
        raise ValueError("A template uses a registered Word layout")
    parts, particulars, written, marks, series = set(), set(), set(), set(), set()
    for part in template["parts"]:
        if (not isinstance(part, dict) or not {"id", "title", "for", "particulars"} <= set(part)
                or set(part) - {"id", "title", "for", "particulars", "new_page", "numbered", "basis"} not in ({"wording"}, {"when"}, set())
                or not _MARK.fullmatch(f"[[{part.get('numbered', 'none')}]]")
                or ("basis" in part and ("numbered" not in part or "wording" not in part or not isinstance(part["basis"], list)
                                         or not part["basis"] or not set(part["basis"]) <= set(BASES)))
                or part.get("new_page", True) is not True or part["id"] in parts
                or not _MARK.fullmatch(f"[[{part['id']}]]") or not all(_said_text(part[k]) for k in ("title", "for"))
                or not isinstance(part["particulars"], list) or ("when" in part and not _said_text(part["when"]))):
            raise ValueError("Each part of a template is named once and says what it is for")
        parts.add(part["id"])
        series |= {part["numbered"]} if "numbered" in part else set()
        if "wording" in part:
            if (part["particulars"] or not isinstance(part["wording"], list) or not part["wording"]
                    or not all(_said_text(text) for text in part["wording"])):
                raise ValueError("A part of set wording gives its paragraphs and states no particular of its own")
            marks |= {mark for text in part["wording"] for mark in _MARK.findall(text)}
            continue
        for item in part["particulars"]:
            if (not isinstance(item, dict) or set(item) != {"id", "said"} or item["id"] in particulars
                    or not _MARK.fullmatch(f"[[{item['id']}]]") or not _said_text(item["said"])):
                raise ValueError("Each particular of a template is named once and says what it is")
            particulars.add(item["id"])
            written.add(item["id"])
    computed = template.get("computed", {})
    if not any("wording" not in part for part in template["parts"]) or not isinstance(computed, dict):
        raise ValueError("A template has a part the writer writes")
    for name, how in computed.items():
        if (not _MARK.fullmatch(f"[[{name}]]") or name in particulars or not isinstance(how, dict)
                or set(how) != {"from", "as", "said"}
                or not (how["as"] in _COMPUTE and how["from"] in written or how["as"] in _VERIFIES and how["from"] in series)
                or not _said_text(how["said"])):
            raise ValueError("A computed value of a template says what it is and how code works it out")
    if not marks <= written | set(computed):
        raise ValueError("Set wording fills in only particulars the written parts state or code works out")
    notes = template.get("notes", [])
    if not isinstance(notes, list) or not all(_said_text(note) for note in notes):
        raise ValueError("A template's notes are words for the advocate")
    return template


def _written(template):
    """The ids of the parts the writer writes, in order: every part but those of set wording."""
    return [part["id"] for part in template["parts"] if "wording" not in part]


def _verified_series(template):
    """The series of numbered paragraphs a verification of the template speaks of: their paragraphs say what they rest on."""
    return {how["from"] for how in template.get("computed", {}).values() if how["as"] in _VERIFIES}


def _schema(template, contract):
    """The form a writing is given in."""
    return SCHEMA_BASED if contract != V2 and _verified_series(template) else SCHEMA


def _said(template):
    """What each particular and each computed value of a template is, by id."""
    return {**{item["id"]: item["said"] for part in template["parts"] for item in part["particulars"]},
            **{name: how["said"] for name, how in template.get("computed", {}).items()}}


_ONES = ("", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen",
         "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen")
_TENS = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety")
#: A sum in figures as Indian papers write it: digits alone, or grouped by commas in the Indian way (2,50,000) or in threes
#: (250,000), with paise after a point.
_FIGURES = re.compile(r"(?<![\d,])(\d+|\d{1,2}(?:,\d\d)*,\d{3}|\d{1,3}(?:,\d{3})+)(?:\.(\d{1,2}))?(?![\d,]|\.\d)")
#: The only words a sum in figures may carry for code to write it in words: the currency's names and "only". A sum that carries
#: any other word (lakh, thousand, its own words) is not one code turns into words.
_CURRENCY = {"rs", "inr", "rupee", "rupees", "re", "only"}


def _below_hundred(number):
    return _ONES[number] if number < 20 else " ".join(filter(None, (_TENS[number // 10], _ONES[number % 10])))


def _indian(number):
    """A whole number above nought in words in the Indian way: crore, lakh, thousand, hundred."""
    crore, number = divmod(number, 10 ** 7)
    lakh, number = divmod(number, 10 ** 5)
    thousand, number = divmod(number, 1000)
    hundred, number = divmod(number, 100)
    said = [f"{_indian(crore)} Crore" if crore else "", f"{_below_hundred(lakh)} Lakh" if lakh else "",
            f"{_below_hundred(thousand)} Thousand" if thousand else "", f"{_ONES[hundred]} Hundred" if hundred else "",
            _below_hundred(number) if number else ""]
    return " ".join(filter(None, said))


def rupees_in_words(words):
    """A sum of rupees given in figures, as it is written in words on an Indian cheque or notice ("Rs. 2,50,000/-": "Rupees Two
    Lakh Fifty Thousand only"); None where the words give no one sum in figures, carry any word but the currency's, or give
    nought - code then leaves the sum in words marked as needed rather than guess it."""
    found = list(_FIGURES.finditer(str(words)))
    if len(found) != 1 or re.search(r"\d", _FIGURES.sub(" ", str(words))):
        return None
    if not {word.lower() for word in re.findall(r"[A-Za-z]+", _FIGURES.sub(" ", str(words)))} <= _CURRENCY:
        return None
    rupees, paise = int(found[0].group(1).replace(",", "")), int((found[0].group(2) or "0").ljust(2, "0"))
    if not rupees and not paise:
        return None
    said = " and ".join(filter(None, (f"Rupees {_indian(rupees)}" if rupees else "", f"{_below_hundred(paise)} Paise" if paise
                                      else "")))
    return f"{said} only"


#: The ways code works out a template's computed value from the words of the particular it comes from.
_COMPUTE = {"rupees_in_words": rupees_in_words}


def _numbers(template, draft):
    """The number each paragraph of a numbered part carries, by (part id, its place): each series counted through the document, in
    its order, without a gap (D383)."""
    counted, numbers = {}, {}
    for part in template["parts"]:
        if "numbered" not in part:
            continue
        written = part["wording"] if "wording" in part else draft.get(part["id"], {"paragraphs": []})["paragraphs"]
        for at in range(1, len(written) + 1):
            counted[part["numbered"]] = counted.get(part["numbered"], 0) + 1
            numbers[(part["id"], at)] = counted[part["numbered"]]
    return numbers


def _listed(numbers):
    """Numbers as a verification names them: "1 to 4, 6 and 8"."""
    runs = []
    for number in sorted(set(numbers)):
        if runs and number == runs[-1][1] + 1:
            runs[-1][1] = number
        else:
            runs.append([number, number])
    said = [piece for first, last in runs for piece in ([str(first)] if first == last else [f"{first} to {last}"] if last > first + 1
                                                        else [str(first), str(last)])]
    return said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]


def _paragraphs(numbers):
    return f"paragraph{'s' if len(set(numbers)) > 1 else ''} {_listed(numbers)}"


def verified_paragraphs(template, series, draft, withheld):
    """What a verification says of a series of numbered paragraphs (D383), from what each says it rests on for the person swearing:
    each kind with the paragraphs it is of, whole, and in part those of more than one kind (D390); what nothing given shows how they
    know, and a paragraph withheld, marked and never verified. None where the series has no paragraph."""
    numbers = _numbers(template, draft)
    of, unknown, held = {basis: [] for basis in BASES}, [], []
    for part in template["parts"]:
        if part.get("numbered") != series:
            continue
        for (name, at), number in numbers.items():
            if name != part["id"]:
                continue
            given = part.get("basis", []) if "wording" in part else draft[name]["paragraphs"][at - 1].get("basis", [])
            if (name, at) in withheld:
                held.append(number)
                continue
            known = [basis for basis in given if basis in of]
            if not known:
                unknown.append(number)
            for basis in known:
                of[basis].append(number)
    several = {number for number in itertools.chain(*of.values()) if sum(number in found for found in of.values()) > 1}

    def named(found):
        whole, part = [number for number in found if number not in several], [number for number in found if number in several]
        return (f" of {_paragraphs(whole)}" if whole else "") + (f"{' and' if whole else ''}, in part, of {_paragraphs(part)}" if part else "")
    said = [f"{'those' if place else 'the contents'}{named(of[basis])} are {BASES[basis]}"
            for place, basis in enumerate(basis for basis in BASES if of[basis])]
    if unknown:
        said.append(f"[particular needed: how the deponent knows what {_paragraphs(unknown)} state{'' if len(set(unknown)) > 1 else 's'}]")
    if held:
        said.append(f"[To be completed: the verification of {_paragraphs(held)}, withheld for your review]")
    return "; ".join(said) if said else None


#: The ways code composes a template's verification of a series of numbered paragraphs.
_VERIFIES = {"verified_paragraphs": verified_paragraphs}


def _shared(context, sources, time_limits, case=None):
    """What every call of a draft sends first and alike: the conversation, the held law by their offered IDs and the time limits,
    so that each later call of the same step reads them from the provider's cache. case (D383): the dispute's checked case, as
    case_account gives it."""
    return {"original_context": answer_sources.shown_context(context, sources),
            "held_law": answer_sources.presentation(sources, aliased=True, compact=True),
            "time_limits": time_limits or [], **({"case_account": case} if case else {})}


def case_account(shown):
    """A dispute's checked case as a draft's writer and reviewer read it (D383): of the case as it is shown (case_gathered), each
    requirement of the law with its passage's words and how the papers stand on it, what is still to be got, and what the other side
    relies on and what answers it. None where there is no case."""
    if not shown or not shown.get("elements"):
        return None
    def laws(item):
        given = item.get("law") or []
        return [{"words": law["words"], "of": " ".join(filter(None, (law["title"], law["locator"])))}
                for law in (given if isinstance(given, list) else [given]) if law and law.get("found")]
    return {"the_law_requires": [{"requirement": item["element"], "law": laws(item), "who_proves": item["proves"],
                                  "papers": item["status"], "why": item["why"]} for item in shown["elements"]],
            "to_get": [{"what": ask["what"], "from_whom": ask["from_whom"], "why": ask["why"]} for ask in shown.get("to_get", ())],
            "other_side": [{"relies_on": item["relies_on"], "law": laws(item), "answer": item["answer"]}
                           for item in shown.get("other_side", ())]}


def _entry(part, verified=frozenset()):
    """A part as the writer and the reviewer read it: what it is for and the particulars it states, when it is used if only
    sometimes, and its set wording if it has some; D383: whether code numbers its paragraphs, and whether each says what it rests
    on for the person who swears to it (verified: the series a verification speaks of)."""
    return {"part_id": part["id"], "title": part["title"], "for": part["for"],
            "particulars": [{"id": item["id"], "is": item["said"]} for item in part["particulars"]],
            **({"used_only_when": part["when"]} if "when" in part else {}),
            **({"numbered": True} if "numbered" in part else {}),
            **({"states_basis": True} if part.get("numbered") in verified and "wording" not in part else {}),
            **({"set_wording": list(part["wording"])} if "wording" in part else {})}


def _document(template, asked):
    """The document as a call reads it: the parts asked for, and every part of set wording, so that the writer sees how the
    document runs and the reviewer what code wrote."""
    verified = _verified_series(template)
    return {"title": template["title"], "law": template["law"],
            "parts": [_entry(part, verified) for part in template["parts"] if part["id"] in asked or "wording" in part]}


def _sent(shared, payload):
    """A call's user text, and how much of it every call of its step sends alike."""
    user = json.dumps({**shared, **payload}, ensure_ascii=False, default=str)
    return user, len(json.dumps(shared, ensure_ascii=False, default=str)) - 1


def _asked(change, sources):
    """A change the advocate asked for (23d4), as the writer and the reviewer are told it: the message that asks it, by the ID they
    see it under, and the parts it asked to change."""
    shown = {identity: alias for alias, identity in answer_sources.aliases(sources).items()}
    return {"change_asked": {"in_message": shown.get(change["asked_in"], change["asked_in"]), "parts": list(change["parts"])}}


def _material(template, context, sources, time_limits, asked, earlier, change=None, case=None, beside=None):
    """What the writer reads: the shared material first; then the parts asked for, and for a rewrite the earlier draft of each with
    what code and the review found in it; for a change the advocate asked for (23d4), which message asks it, in every writing of it.
    beside (D383): the rest of the draft as it stands, for what a rewrite refers to."""
    return _sent(_shared(context, sources, time_limits, case),
                 {"document": _document(template, asked),
                  **({"earlier_draft": [{"part_id": part_id, **earlier[part_id]} for part_id in asked]} if earlier else {}),
                  **({"rest_of_the_draft": beside} if beside else {}),
                  **(_asked(change, sources) if change else {})})


def _needed(template):
    """A particular not given, as a reader is shown it where it goes: [particular needed: what it is]."""
    said = _said(template)
    return lambda text: _MARK.sub(lambda match: f"[particular needed: {said.get(match.group(1), match.group(1))}]", text)


def _rendered(template, numbers):
    """A paragraph's words as they are read (D383): the number of each paragraph it names, where it names it, and a particular not
    given shown as needed."""
    needed = _needed(template)

    def numbered(match):
        number = numbers.get((match.group(1), int(match.group(2))))
        return str(number) if number is not None else "[paragraph to be identified]"

    def referred(match):
        # D387: a paragraph is referred to as one - "paragraph 4" - where the words before do not already say so.
        named, before = _REFERENCE.findall(match.group(0)), match.string[:match.start()]
        filled = _REFERENCE.sub(numbered, match.group(0))
        if _SAYS_PARAGRAPH.search(before) or any((name, int(place)) not in numbers for name, place in named):
            return filled
        word = "paragraphs" if len(named) > 1 else "paragraph"
        return f"{word.capitalize() if not before.strip() or before.rstrip().endswith(('.', '?', '!')) else word} {filled}"
    return lambda text: needed(_REFERENCES.sub(referred, text))


def _read(template, draft):
    """The draft as its reviewer, and the writer of a part of it, read it (D383): each paragraph under its ID, with the number it
    carries, its words, the passages it rests on and, where it is sworn to, what it is said to be known from."""
    numbers = _numbers(template, draft)
    rendered = _rendered(template, numbers)
    return [{"part_id": part["id"], "paragraphs": [
        {"id": f"{part['id']}.{at}", **({"number": numbers[(part["id"], at)]} if (part["id"], at) in numbers else {}),
         "text": rendered(paragraph["text"]),
         "rests_on": list(dict.fromkeys([*paragraph["source_ids"], *(one["source_id"] for one in paragraph["particulars"])])),
         **({"sworn_on": paragraph["basis"]} if paragraph.get("basis") else {})}
        for at, paragraph in enumerate(draft[part["id"]]["paragraphs"], 1)]} for part in template["parts"] if part["id"] in draft]


def _review_material(template, context, sources, time_limits, draft, change=None, case=None, contract=V2, before=None):
    """What the reviewer reads: the shared material first, then the whole document and the whole draft, each paragraph under its
    ID (the part's id and the paragraph's place), a particular not given shown as needed; for a change the advocate asked for
    (23d4), which message asks it. v3 (D383): the draft as _read gives it, and what the review before found of each part (before;
    D387), so that a correction made as it asked is read as one."""
    needed = _needed(template)
    if contract != V2:
        return _sent(_shared(context, sources, time_limits, case),
                     {"document": _document(template, [part["id"] for part in template["parts"]]), "draft": _read(template, draft),
                      **({"found_before": [{"part_id": part_id, "found": list(map(_told, found))}
                                           for part_id, found in before.items() if found]} if before else {}),
                      **(_asked(change, sources) if change else {})})
    return _sent(_shared(context, sources, time_limits),
                 {"document": _document(template, [part["id"] for part in template["parts"]]),
                  "draft": [{"part_id": part["id"], "paragraphs": [{"id": f"{part['id']}.{at}", "text": needed(paragraph["text"])}
                                                                   for at, paragraph in enumerate(draft[part["id"]]["paragraphs"], 1)]}
                            for part in template["parts"]],
                  **(_asked(change, sources) if change else {})})


def _unstood(particular, known, text, sources, offered, at):
    """What code finds wrong in a particular a paragraph states (at: the paragraph's place), or None where it stands: a
    particular of its part, its words standing in an offered passage it cites and in the paragraph - v3 (D387; text None): only in
    the passage, the paragraph being the writer's own words."""
    name, words, cited = particular["particular_id"], particular["words"], particular["source_id"]
    if name not in known:
        return f"Paragraph {at} gives {name}, which is not a particular of this part."
    source = sources.get(offered.get(cited)) if cited in offered else None
    if source is None:
        return f"Paragraph {at} cites {cited} for {name}, which was not offered."
    if not response_writer.stands(source["text"], words):
        return f"The words given for {name} do not stand in {cited}: {words!r}."
    if text is not None and not response_writer.stands(text, words):
        return f"Paragraph {at} does not state {name} in the words given for it: {words!r}."
    return None


def _template_words(template):
    """A template's own words: what the document is about, whose provisions its paragraphs may name (D383)."""
    return " ".join([template["title"], template["law"]["act"], *template["law"]["sections"], *template.get("notes", ()), *(
        words for part in template["parts"] for words in (part["title"], part["for"], part.get("when", ""), *part.get("wording", ()),
                                                          *(item["said"] for item in part["particulars"])))])


def _particular_found(particular, known, said, sources, offered, at):
    """v3: what code finds of a particular a paragraph states, or None where it stands: its words stand in the passage cited, however
    the paragraph says them (D387, D388). Words that stand in another passage given may stand; words given nowhere may not."""
    fault = _unstood(particular, known, None, sources, offered, at)
    if fault is None:
        return None
    name, words = particular["particular_id"], particular["words"]
    elsewhere = next((alias for alias in offered if response_writer.stands(sources[offered[alias]]["text"], words)), None)
    if elsewhere is not None:
        return draft_checks.finding(at, f"{fault} They stand in {elsewhere}: cite it.",
                                    f"its words for {said[name]} ({words}) stand in a passage other than the one it cites", False)
    return draft_checks.finding(at, fault, f"its words for {said[name]} ({words}) stand in nothing given", True)


def _found(proposal, template, asked, context, sources, time_limits, contract):
    """v3 (D383): what code finds in each part a writer's proposal gives, by part id, each finding with the paragraph it is of
    (draft_checks.finding). A part asked for and not given, or given twice, is found at fault as in v2."""
    offered, found = answer_sources.aliases(sources), {part_id: [] for part_id in asked}
    given = draft_checks.Given(sources, offered, time_limits, _template_words(template), in_words=_indian,
                               exact_date_spans=contract == V5)
    check_markers = contract in (V4, V5)
    parts = {part["id"]: part for part in template["parts"]}
    said, verified = _said(template), _verified_series(template)
    times = [item["part_id"] for item in proposal["parts"]]
    for part_id in asked:
        if times.count(part_id) > 1 or (not times.count(part_id) and "when" not in parts[part_id]):
            found[part_id].append(draft_checks.finding(None, "This part was not given once.", "it was not written", False))
    for item in proposal["parts"]:
        part_id = item["part_id"]
        if part_id not in found or times.count(part_id) != 1:
            continue
        faults, part = found[part_id], parts[part_id]
        if not item["paragraphs"]:
            if "when" not in part:
                faults.append(draft_checks.finding(None, "This part has no paragraph.", "it was not written", False))
            continue
        known = {particular["id"] for particular in part["particulars"]}
        stated, missing = set(), set()
        markers = []
        for at, paragraph in enumerate(item["paragraphs"], 1):
            if not paragraph["text"].strip():
                faults.append(draft_checks.finding(at, f"Paragraph {at} has no words.", "it has no words", False))
            unknown = [identity for identity in paragraph["source_ids"] if identity not in offered]
            if unknown:
                faults.append(draft_checks.finding(at, f"Paragraph {at} rests on passages that were not offered: {', '.join(unknown)}.",
                                                   "it cites a passage that was not given", True))
            for particular in paragraph["particulars"]:
                fault = _particular_found(particular, known, said, sources, offered, at)
                if fault is None or not fault["withholds"]:
                    stated.add(particular["particular_id"])
                faults.extend([fault] if fault else [])
            marked = set(paragraph["missing"])
            if marked - known:
                faults.append(draft_checks.finding(at, f"Paragraph {at} marks as missing what is not a particular of this part: "
                                                       f"{sorted(marked - known)}.", "it marks as needed what is no particular of it",
                                                       check_markers))
            if check_markers and marked & known:
                markers.append((at, marked & known))
            missing |= marked & known
            if part.get("numbered") in verified and not paragraph.get("basis"):
                faults.append(draft_checks.finding(at, f"Paragraph {at} does not say what it rests on for the person swearing (basis).",
                                                   "it does not say how the deponent knows it", False))
            faults.extend(draft_checks.found(at, paragraph, given))
        for at, marked in markers:
            conflicting = marked & stated
            if conflicting:
                names = ", ".join(said[name] for name in sorted(conflicting))
                faults.append(draft_checks.finding(at, f"Paragraph {at} marks a source-backed particular as missing: {names}. "
                                                   "Use the supported value and state any remaining uncertainty in words.",
                                                   f"it marks a particular as missing even though the draft gives it: {names}",
                                                   True))
        left = known - stated - missing
        if left:
            faults.append(draft_checks.finding(None, "Neither stated nor marked as missing: " + ", ".join(sorted(left)) + ".",
                                               "it neither states nor marks as needed " + ", ".join(sorted(said[name] for name in left)),
                                               False))
        units = {"units": [{"id": f"{part_id}.{at}", "text": paragraph["text"]}
                           for at, paragraph in enumerate(item["paragraphs"], 1)]}
        for one in response_writer.dates_not_given(units, context, sources, time_limits, worded=True):
            for identity in one["unit_ids"]:
                at = int(identity.rsplit(".", 1)[1])
                faults.append(draft_checks.finding(at, f"Paragraph {at}: {one['mismatch']}",
                                                   f"it states a date nothing given gives: {'; '.join(one['words'])}", True))
    return found


def _unidentified(template, draft, part_id):
    """v3: each mark by which a paragraph of a part names another that is no numbered paragraph of the draft as it stands - read from
    the whole draft, since a part written again may move what another names."""
    numbers = _numbers(template, draft)
    return [draft_checks.finding(at, f"Paragraph {at} refers to [[{name}.{place}]], which is no numbered paragraph of this draft.",
                                 "it refers to a paragraph that cannot be identified", False)
            for at, paragraph in enumerate(draft[part_id]["paragraphs"], 1)
            for name, place in _REFERENCE.findall(paragraph["text"]) if (name, int(place)) not in numbers]


def _at_fault(template, draft, part_id):
    """v3: what code finds of a part of the draft as it stands."""
    return [*draft[part_id]["faults"], *_unidentified(template, draft, part_id)]


def _faults(proposal, template, asked, context, sources, time_limits, contract=V2):
    """What code finds wrong in each part a writer's proposal gives, by part id: nothing for a part that stands. A part asked for
    and not given, or given twice, is at fault - except that a part used only when something holds may be left out, or given
    with no paragraph, where it does not (23d1); a part not asked for is never taken. v3: as _found gives them."""
    if contract != V2:
        return _found(proposal, template, asked, context, sources, time_limits, contract)
    offered = answer_sources.aliases(sources)
    parts = {part["id"]: part for part in template["parts"]}
    given = [item["part_id"] for item in proposal["parts"]]
    found = {part_id: [] for part_id in asked}
    for part_id in asked:
        if given.count(part_id) > 1 or (not given.count(part_id) and "when" not in parts[part_id]):
            found[part_id].append("This part was not given once.")
    for item in proposal["parts"]:
        part_id = item["part_id"]
        if part_id not in found or given.count(part_id) != 1:
            continue
        faults, part = found[part_id], parts[part_id]
        if not item["paragraphs"] and "when" in part:
            continue
        known = {particular["id"] for particular in part["particulars"]}
        stated, missing = set(), set()
        if not item["paragraphs"]:
            faults.append("This part has no paragraph.")
        for at, paragraph in enumerate(item["paragraphs"], 1):
            text = paragraph["text"]
            if not text.strip():
                faults.append(f"Paragraph {at} has no words.")
            unknown = [identity for identity in paragraph["source_ids"] if identity not in offered]
            if unknown:
                faults.append(f"Paragraph {at} rests on passages that were not offered: {', '.join(unknown)}.")
            for particular in paragraph["particulars"]:
                fault = _unstood(particular, known, text, sources, offered, at)
                if fault is None:
                    stated.add(particular["particular_id"])
                else:
                    faults.append(fault)
            marked = set(_MARK.findall(text))
            listed = set(paragraph["missing"])
            if marked != listed:
                faults.append(f"Paragraph {at} marks {sorted(marked) or 'nothing'} as missing but lists "
                              f"{sorted(listed) or 'nothing'}.")
            if listed - known:
                faults.append(f"Paragraph {at} lists as missing what is not a particular of this part: {sorted(listed - known)}.")
            missing |= listed & known
        left = known - stated - missing
        if left:
            faults.append("Neither stated nor marked as missing: " + ", ".join(sorted(left)) + ".")
        units = {"units": [{"id": f"{part_id}.{at}", "text": paragraph["text"]}
                           for at, paragraph in enumerate(item["paragraphs"], 1)]}
        for finding in response_writer.dates_not_given(units, context, sources, time_limits):
            faults.append(finding["mismatch"])
    return found


def _placed(finding, part_id, draft, read):
    """v3: the paragraph a review's finding is of, by its place: the one it names, if the part has it, otherwise the only one its
    words stand in; None for a finding of the part as a whole, or that no paragraph can be told for."""
    name, _, place = finding["paragraph"].strip().rpartition(".")
    if name == part_id and place.isdecimal() and 1 <= int(place) <= len(draft[part_id]["paragraphs"]):
        return int(place)
    if not finding["said"].strip():
        return None
    where = [at for at, text in enumerate(read, 1) if response_writer.stands(text, finding["said"])]
    return where[0] if len(where) == 1 else None


def _admitted(returned, template, draft, sources, contract=V2):
    """What code takes of a review: (by part id, each finding the review gave of that part of the draft, with only the passages it
    cites that NM offered and its words only where they stand in the part; beside the draft, each finding that names no part of it
    or says no reason, kept for the advocate to read and never acted on). A review's slip never drops what it found (P29). v3: with
    the paragraph it is of and whether it is material; its words as the reviewer read them, the numbers filled in."""
    offered = answer_sources.aliases(sources)
    read = {} if contract == V2 else {part["part_id"]: [one["text"] for one in part["paragraphs"]] for part in _read(template, draft)}
    found = {part["id"]: [] for part in template["parts"]}
    beside = []
    for finding in returned["findings"]:
        item = {"part_id": finding["part_id"], "kind": finding["kind"], "said": finding["said"], "why": finding["why"],
                "source_ids": [identity for identity in finding["source_ids"] if identity in offered]}
        if contract != V2:
            item["material"] = finding["material"]
        if finding["part_id"] not in found or not finding["why"].strip():
            beside.append(item)
            continue
        if contract != V2:
            item["at"] = _placed(finding, finding["part_id"], draft, read[finding["part_id"]])
        text = "\n".join(paragraph["text"] for paragraph in draft[finding["part_id"]]["paragraphs"])
        text = text if contract == V2 else "\n".join(read[finding["part_id"]])
        if not (finding["said"].strip() and response_writer.stands(text, finding["said"])):
            item["said"] = ""
        found[finding["part_id"]].append(item)
    return found, beside


def _told(finding, *, cited=True):
    """A finding of the review as the writer and the advocate are told it: in the Word file without the IDs of the passages,
    which mean nothing there (cited False)."""
    words = f" (the words {finding['said']!r})" if finding["said"] else ""
    see = f" See {', '.join(finding['source_ids'])}." if cited and finding["source_ids"] else ""
    of = f"paragraph {finding['at']} of this part" if finding.get("at") else "this part"
    return f"An independent review found that {of} {FINDS[finding['kind']]}{words}: {finding['why'].strip()}{see}"


def _drafted(template, draft, proposal, faults):
    """The draft after a writing: each part the writing asked for as it now stands - its paragraphs as given (the last given, where
    a part was not given once; none, where a part used only sometimes was left out) with what code found in them."""
    draft = deepcopy(draft) if draft is not None else {}
    sometimes = {part["id"] for part in template["parts"] if "when" in part}
    given = {item["part_id"]: item["paragraphs"] for item in proposal["parts"]}
    for part_id, found in faults.items():
        before = draft.get(part_id, {"paragraphs": []})["paragraphs"]
        times = [item["part_id"] for item in proposal["parts"]].count(part_id)
        paragraphs = deepcopy(given[part_id]) if times == 1 else [] if not times and part_id in sometimes else before
        draft[part_id] = {"paragraphs": paragraphs, "faults": list(found)}
    return draft


def _composed(template, draft, sources, withheld=frozenset(), contract=V2):
    """The draft with its parts of set wording written by code (23d1): each [[id]] in their wording filled with the words a written
    part states for that particular - the first place the draft states it and code finds it stands - or with the value code works
    out from such words; left marked where neither is there. Each paragraph keeps, as a written one does, the passages it rests on,
    the particulars it states and what it leaves marked; a part of set wording is never at code's fault. v3 (D383): no paragraph
    withheld (by part id and place) gives it anything, a verification is composed from what the others rest on, and a particular
    stands where its words do in the passage it cites, however its paragraph says them (D387)."""
    offered = answer_sources.aliases(sources)
    values = {}
    for part in template["parts"]:
        if "wording" in part or part["id"] not in draft:
            continue
        known = {item["id"] for item in part["particulars"]}
        for at, paragraph in enumerate(draft[part["id"]]["paragraphs"], 1):
            for particular in paragraph["particulars"]:
                if (particular["particular_id"] not in values and (part["id"], at) not in withheld
                        and _unstood(particular, known, paragraph["text"] if contract == V2 else None, sources, offered, at) is None):
                    values[particular["particular_id"]] = (particular["words"], particular["source_id"])
    computed = template.get("computed", {})
    for name, how in computed.items():
        if how["as"] in _VERIFIES:
            made = _VERIFIES[how["as"]](template, how["from"], draft, withheld)
            if made is not None:
                values[name] = (made, None)
            continue
        made = _COMPUTE[how["as"]](values[how["from"]][0]) if how["from"] in values else None
        if made is not None:
            values[name] = (made, values[how["from"]][1])
    draft = dict(draft)
    for part in template["parts"]:
        if "wording" not in part:
            continue
        paragraphs = []
        for text in part["wording"]:
            used = list(dict.fromkeys(_MARK.findall(text)))
            paragraphs.append({
                "text": _MARK.sub(lambda match: values[match.group(1)][0] if match.group(1) in values else match.group(0), text),
                "source_ids": list(dict.fromkeys(values[name][1] for name in used if name in values and values[name][1] is not None)),
                "particulars": [{"particular_id": name, "words": values[name][0], "source_id": values[name][1]}
                                for name in used if name in values and name not in computed],
                "missing": [name for name in used if name not in values]})
        draft[part["id"]] = {"paragraphs": paragraphs, "faults": []}
    return draft


def _begun(template, earlier=None, change=None, contract=V2):
    """Where a draft's rounds begin: from nothing, every written part to be written; or, for a change the advocate asked for (23d4),
    from the version before it as saved - its parts, what code and its last review found in them, what that review said beside them
    and whether it was reviewed - the parts the change asked to be written first. contract: the rules the draft is written by; a
    change keeps its draft's."""
    if earlier is None:
        return {"contract": contract, "draft": None, "findings": {}, "beside": [], "rewrites": 0, "reviewed": False, "last": None,
                "changed": False, "begin": _written(template)}
    return {"contract": contract,
            "draft": {part["part_id"]: {"paragraphs": deepcopy(part["paragraphs"]), "faults": deepcopy(part["faults"])}
                      for part in earlier["parts"]},
            "findings": {part["part_id"]: deepcopy(part["findings"]) for part in earlier["parts"] if part["findings"]},
            "beside": deepcopy(earlier["beside"]), "rewrites": 0, "reviewed": earlier["reviewed"], "last": None,
            "changed": False, "begin": list(change["parts"])}


def _state(template, kept, sources, begun=None):
    """Where the kept rounds leave the draft: its parts, the findings of the last review that still bear on their words, what that
    review said beside them, the rewrites used, whether the draft as it stands was reviewed, and what the last round was and
    whether, a writing, it changed the draft. After each writing, the parts of set wording are composed again from it. begun:
    where the rounds began (_begun; a first draft where None). Every writing after a version's first is a rewrite."""
    state = deepcopy(begun) if begun is not None else _begun(template)
    for entry in kept:
        if entry["kind"] == WRITING:
            before = state["draft"]
            after = _composed(template, _drafted(template, before, entry["proposal"], entry["faults"]), sources,
                              contract=state["contract"])
            if state["last"] is not None:
                state["rewrites"] += 1
            changed = after != before
            if changed:
                state["reviewed"] = False
                # A finding is of the words it was found in: a part written again is no longer at the earlier review's fault.
                state["findings"] = {part_id: found for part_id, found in state["findings"].items()
                                     if before is not None and before.get(part_id) == after.get(part_id)}
            state.update(draft=after, last=WRITING, changed=changed)
        else:
            state.update(findings={part_id: found for part_id, found in entry["findings"].items() if found},
                         beside=entry["beside"], reviewed=True, last=REVIEW, changed=False)
    return state


def _usable(template, draft):
    """v3: whether a draft can be reviewed for what it says: every part that must be there has words."""
    return all(any(paragraph["text"].strip() for paragraph in draft[part["id"]]["paragraphs"])
               for part in template["parts"] if "wording" not in part and "when" not in part)


def _next_v3(template, state):
    """v3 (D383): what follows the rounds kept, as _next gives it. Every writing of a usable draft is reviewed as it stands, code's
    findings with it, so that the review's are known while a rewrite is left; only a draft that is not usable is written again on
    code's findings alone, and only where a rewrite would still be left after its review. After a review, the parts it or code found
    at fault are written again together, told both, while rewrites are left. The rounds end COMPLETE where neither finds anything,
    NOTHING_NEW where a rewrite changed nothing or only set wording is at fault, and BACKSTOP at the allowance."""
    draft, order = state["draft"], _written(template)
    if state["last"] is None:
        return WRITING, list(state["begin"])
    at_fault = [part_id for part_id in order if _at_fault(template, draft, part_id)]
    if state["last"] == WRITING:
        if not state["changed"] and state["reviewed"]:
            return None, runner.NOTHING_NEW
        if at_fault and state["changed"] and not _usable(template, draft) and state["rewrites"] + 1 < REWRITES:
            return WRITING, at_fault
        return REVIEW, None
    found = [part_id for part_id in order if part_id in at_fault or state["findings"].get(part_id)]
    if not found:
        return None, runner.NOTHING_NEW if state["findings"] else runner.COMPLETE
    if state["rewrites"] >= REWRITES:
        return None, runner.BACKSTOP
    return WRITING, found


def _next(template, state):
    """What follows the rounds kept: (WRITING, the parts to write), (REVIEW, None), or (None, why the rounds end). v3: _next_v3; what
    follows is v2's.

    The first writing writes every part - or, for a change (23d4), the parts it asked to change. After a writing, the parts code finds at fault are written again while rewrites are left
    and the writing changed something; otherwise the draft is reviewed - unless it was reviewed as it stands, a rewrite having
    changed nothing (NOTHING_NEW). After a review, the parts it or code found at fault are written again while rewrites are left; a
    review that finds nothing leaves the draft COMPLETE where code finds nothing either, and otherwise (code's faults, which the
    writer has already been told) ends the rounds as the writings did: NOTHING_NEW, or BACKSTOP at the allowance. Only the written
    parts are ever written; what the review finds in set wording alone ends the rounds as NOTHING_NEW, no rewrite being able to
    correct it - it is kept for the advocate."""
    if state["contract"] != V2:
        return _next_v3(template, state)
    draft = state["draft"]
    order = _written(template)
    if state["last"] is None:
        return WRITING, list(state["begin"])
    faulted = [part_id for part_id in order if draft[part_id]["faults"]]
    left = state["rewrites"] < REWRITES
    if state["last"] == WRITING:
        if not state["changed"] and state["reviewed"]:
            return None, runner.NOTHING_NEW
        if faulted and state["changed"] and left:
            return WRITING, faulted
        return REVIEW, None
    found = [part_id for part_id in order if draft[part_id]["faults"] or state["findings"].get(part_id)]
    if not found:
        return None, runner.NOTHING_NEW if state["findings"] else runner.COMPLETE
    if not left:
        return None, runner.BACKSTOP
    if not any(state["findings"].get(part_id) for part_id in order):
        return None, runner.NOTHING_NEW
    return WRITING, found


def _earlier(template, state, asked, kept=()):
    """The parts asked for again as the writer is shown them: their paragraphs, with what code found and what the review found; v3
    (D388), also what the reviews kept had found of each before and it now meets, so that a correction is not undone."""
    if state["contract"] != V2:
        def met(part_id):
            found = [finding for entry in kept if entry["kind"] == REVIEW for finding in entry["findings"].get(part_id, [])]
            return list(dict.fromkeys(_told(finding) for finding in found if finding not in state["findings"].get(part_id, [])))
        return {part_id: {"paragraphs": state["draft"][part_id]["paragraphs"],
                          "faults": [*(fault["said"] for fault in _at_fault(template, state["draft"], part_id)),
                                     *map(_told, state["findings"].get(part_id, []))],
                          **({"corrected_before": met(part_id)} if met(part_id) else {})} for part_id in asked}
    return {part_id: {"paragraphs": state["draft"][part_id]["paragraphs"],
                      "faults": [*state["draft"][part_id]["faults"], *map(_told, state["findings"].get(part_id, []))]}
            for part_id in asked}


def _failed(receipt, said):
    return ModelError(said, usage=receipt.usage, latency_ms=receipt.latency_ms, retries=receipt.retries)


def _write_call(model, template, context, sources, time_limits, asked, earlier, change=None, contract=V2, case=None, beside=None):
    """One writing: the whole draft first, at the writer's level; a rewrite of the parts at fault - or of the parts a change the
    advocate asked for names (23d4) - at a repair's (reasoning.py)."""
    user, shared = _material(template, context, sources, time_limits, asked, earlier, change, case, beside)
    system, schema = WRITER if contract == V2 else WRITER_V3, _schema(template, contract)
    prompt = Prompt(system=system, user=user, operation=OPERATION, cache_through=shared,
                    effort=reasoning.effort("repair" if earlier else "write"))
    writes = reasoning.room(model, Tier.HARD, system, user, json.dumps(schema))
    receipt = model.structured(prompt, schema, Tier.HARD, max_tokens=writes)
    if not receipt.usable or receipt.data is None:
        raise _failed(receipt, "The draft could not be written")
    proposal = canonical_schema_data(receipt.data, schema)
    require_schema(proposal, schema)
    return _taken_in(proposal, template, contract)


def _restated_mark(particular, paragraph):
    """D352: whether an entry among a paragraph's particulars only restates a particular the paragraph marks as not given - its
    words exactly its own mark, no source, and the paragraph both carrying that mark and listing it under missing."""
    name = particular["particular_id"]
    mark = f"[[{name}]]"
    return (particular["words"] == mark and not particular["source_id"].strip() and name in paragraph["missing"]
            and mark in paragraph["text"])


def _taken_in(proposal, template=None, contract=V2):
    """A writing as code takes it in (D352): an entry that only restates a particular marked as not given (_restated_mark) is left
    out - the particular is the missing one it already is, not a citation of a passage not offered. Every other entry stays, to be
    checked. A saved round keeps the writing as taken in, so a draft saved before reads as saved. v3 (D383): a number the writer put
    at the head of a paragraph code numbers is taken off, and what a paragraph is sworn on is kept only where its part states it; a
bracket of nothing but the IDs the paragraph cites is taken out (D387), its passages being what it rests on; and code settles the
bookkeeping (D388): what is missing is what is marked, and an entry for a particular the part does not state is only a passage the
paragraph rests on."""
    if contract != V2:
        proposal = {**proposal, "parts": [{**item, "paragraphs": [
            {**paragraph, "missing": list(dict.fromkeys(_MARK.findall(paragraph["text"])))} for paragraph in item["paragraphs"]]}
            for item in proposal["parts"]]}
    taken = {**proposal, "parts": [
        {**item, "paragraphs": [{**paragraph, "particulars": [particular for particular in paragraph["particulars"]
                                                             if not _restated_mark(particular, paragraph)]}
                                for paragraph in item["paragraphs"]]}
        for item in proposal["parts"]]}
    if contract == V2:
        return taken
    series = {part["id"]: part.get("numbered") for part in template["parts"]}
    verified = _verified_series(template)

    stated = {part["id"]: {item["id"] for item in part["particulars"]} for part in template["parts"]}

    def settled(part_id, paragraph):
        known = stated.get(part_id, set())
        others = [one["source_id"] for one in paragraph["particulars"] if one["particular_id"] not in known]
        return {**paragraph, "text": draft_checks.without_ids(paragraph),
                "source_ids": list(dict.fromkeys([*paragraph["source_ids"], *filter(None, others)])),
                "particulars": [one for one in paragraph["particulars"] if one["particular_id"] in known]}

    def as_numbered(part_id, paragraph):
        paragraph = settled(part_id, paragraph)
        if series.get(part_id) is None:
            return {**paragraph, **({"basis": []} if "basis" in paragraph else {})}
        return {**paragraph, "text": _LEADING_NUMBER.sub("", paragraph["text"]),
                **({"basis": list(dict.fromkeys(paragraph["basis"])) if series[part_id] in verified else []}
                   if "basis" in paragraph else {})}
    return {**taken, "parts": [{**item, "paragraphs": [as_numbered(item["part_id"], paragraph) for paragraph in item["paragraphs"]]}
                               for item in taken["parts"]]}


def _review_call(model, template, context, sources, time_limits, draft, change=None, contract=V2, case=None, before=None):
    """One review of the whole draft, on the judging tier at a review's level, as an answer's review is."""
    user, shared = _review_material(template, context, sources, time_limits, draft, change, case, contract, before)
    system, schema = (REVIEWER, REVIEW_SCHEMA) if contract == V2 else (REVIEWER_V3, REVIEW_SCHEMA_V3)
    prompt = Prompt(system=system, user=user, operation=REVIEW_OPERATION, cache_through=shared,
                    effort=reasoning.effort("review"))
    writes = reasoning.room(model, Tier.JUDGE, system, user, json.dumps(schema))
    receipt = model.structured(prompt, schema, Tier.JUDGE, max_tokens=writes)
    if not receipt.usable or receipt.data is None:
        raise _failed(receipt, "The draft could not be reviewed")
    returned = canonical_schema_data(receipt.data, schema)
    require_schema(returned, schema)
    return returned


def _round(template, context, sources, time_limits, state, entry):
    """A round as kept: a writing with what code finds of its proposal, or a review with what code admits of it."""
    if entry["kind"] == WRITING:
        return {**entry, "faults": _faults(entry["proposal"], template, entry["asked"], context, sources, time_limits,
                                           state["contract"])}
    found, beside = _admitted(entry["returned"], template, state["draft"], sources, state["contract"])
    return {**entry, "findings": found, "beside": beside}


def _run(model, template, context, sources, time_limits, begun, change, case=None):
    """The rounds of one version of a draft, from where they begin (begun), on the shared loop runner,
    as _next calls for them: (the rounds kept, how they stopped). A writer or reviewer that cannot be asked after the version's
    first writing leaves the draft as the rounds before left it, said why. case (D383): the dispute's checked case, as
    case_account gives it."""
    kept, contract = [], begun["contract"]

    def upcoming():
        return _next(template, _state(template, kept, sources, begun))

    def ask(done):
        state = _state(template, kept, sources, begun)
        kind, asked = _next(template, state)
        if kind == WRITING:
            earlier = _earlier(template, state, asked, kept) if state["draft"] is not None else None
            beside = ([part for part in _read(template, state["draft"]) if part["part_id"] not in asked]
                      if contract != V2 and earlier else None)
            return {"kind": WRITING, "asked": asked,
                    "proposal": _write_call(model, template, context, sources, time_limits, asked, earlier, change, contract, case,
                                            beside)}
        found = next((entry["findings"] for entry in reversed(kept) if entry["kind"] == REVIEW), begun["findings"])
        before = {part_id: items for part_id, items in found.items() if items}
        return {"kind": REVIEW, "returned": _review_call(model, template, context, sources, time_limits, state["draft"], change,
                                                         contract, case, before)}

    def admit(proposal, done):
        return _round(template, context, sources, time_limits, _state(template, kept, sources, begun), proposal), None

    def carry_out(entry, done):
        kept.append(entry)
        return upcoming()

    def spend():
        if upcoming() == (None, runner.BACKSTOP):
            raise runner.Backstop("The draft's rewrites are used")
    _, stopped = runner.run(ask, admit, carry_out, lambda outcome, done: outcome != (None, runner.NOTHING_NEW), spend=spend,
                            unavailable=(ModelError, SchemaViolation),
                            finished=lambda outcome, done: outcome == (None, runner.COMPLETE))
    return kept, stopped


def _count(context):
    """How many messages the advocate added while the matter waited (48h) the conversation carries."""
    return len(context.get("added", ()))


def written_from(record, context):
    """The conversation as a saved draft was written from it (23d4): with only the messages the advocate had added while the matter
    waited when it was written (its "added"), so that a later message - a change asked for, say - cannot unsettle what code found
    of it then (a date found not given, which the later message gives). Sources for validate are built from it. A draft saved
    before 23d4 keeps no count and is read against the conversation as it is. ValueError where the conversation has fewer."""
    if not isinstance(record, dict) or "added" not in record:
        return context
    count, added = record["added"], list(context.get("added", ()))
    if type(count) is not int or not 0 <= count <= len(added):
        raise ValueError("A saved draft was written from messages the conversation does not have")
    if count == len(added):
        return context
    return {**{key: value for key, value in context.items() if key != "added"}, **({"added": added[:count]} if count else {})}


def _change_of(template, change, context):
    """A change the advocate asked for (23d4) as a draft keeps it: {"parts": the written parts of the template it asked to change,
    in the template's order, each once; "asked_in": the advocate's message that asks it, one they added while the matter waited}.
    ValueError where it is not."""
    if not isinstance(change, dict) or set(change) != {"parts", "asked_in"}:
        raise ValueError("A change of a draft names its parts and the message that asked it")
    parts, written = change["parts"], _written(template)
    if not isinstance(parts, list) or not parts or parts != [part for part in written if part in parts]:
        raise ValueError("A change of a draft names, once each and in order, parts the writer writes")
    if change["asked_in"] not in {row["source_id"] for row in context.get("added", ())}:
        raise ValueError("A change of a draft was asked in a message the conversation does not hold")
    return change


def write(model, template, context, sources, *, time_limits=None, case=None):
    """A draft of template for the matter (D323), checked by code and reviewed independently (23b), as saved: {"contract",
    "template", "rounds": [{"kind": WRITING, "asked", "proposal", "faults"} | {"kind": REVIEW, "returned", "findings", "beside"}],
    "stopped", "parts": [{"part_id", "paragraphs", "faults", "findings"}], "beside", "reviewed", "state", "added"} - "added", from
    23d4, how many messages the advocate had added while the matter waited. The rounds follow _next. A first writing that cannot
    be made is ModelError: there is no draft. template is one the caller chose from TEMPLATES; validate reads a draft only of a
    template NM holds. v3 (D383): with "standing", the draft as every reader of it shows it (_standing). case: the dispute's case as
    it is shown (case_gathered), for the writer and the reviewer."""
    check_template(template)
    begun = _begun(template, contract=CONTRACT)
    kept, stopped = _run(model, template, context, sources, time_limits, begun, None, case_account(case))
    if not kept:
        raise ModelError("The draft could not be written")
    return _record(template, kept, stopped, sources, begun=begun, added=_count(context))


def change(model, earlier, context, sources, *, parts, asked_in, time_limits=None, case=None):
    """23d4: the next version of a draft (earlier: its latest version, as validate read it), changed as the advocate asked in their
    message asked_in (one they added while the matter waited, which context carries): the parts it names written again, the writer
    told which message asks it, then code's checks and the review of the whole draft with an allowance of rewrites of its own.
    Saved as write's record is, with "change": the parts asked and the message. A first writing that cannot be made is
    ModelError: the draft is not changed. ValueError where parts are not parts of the draft the writer writes."""
    template = check_template(earlier["template"])
    written = _written(template)
    if (not isinstance(parts, (list, tuple)) or not parts or len(set(parts)) != len(parts)
            or not all(isinstance(part, str) for part in parts) or not set(parts) <= set(written)):
        raise ValueError("A change of a draft names parts the writer writes")
    request = _change_of(template, {"parts": [part for part in written if part in parts], "asked_in": asked_in}, context)
    begun = _begun(template, earlier, request, earlier["contract"])
    kept, stopped = _run(model, template, context, sources, time_limits, begun, request, case_account(case))
    if not kept:
        raise ModelError("The draft could not be changed")
    return _record(template, kept, stopped, sources, begun=begun, change=request, added=_count(context))


def _label(row, messages):
    """What a passage a paragraph rests on is, in words (D383): the paper and its page, the message, the provision or the judgment."""
    if row["kind"] == "document":
        return f"{row['title']}, {row['locator']}"
    if row["kind"] == "account":
        return "your message" if len(messages) == 1 else f"your message {messages.index(row['id']) + 1}"
    if row["kind"] == "provision":
        title = statute_title(row["title"], row["source_identity"].get("act_id", ""))
        the = "" if title.casefold().startswith("the ") else "the "
        return f"{row['locator']} of {the}{title}" if row["locator"] else title
    if row["kind"] == "judgment":
        place = f"para {row['locator']}" if str(row["locator"]).isdecimal() else row["locator"]
        return f"{row['title']}, {place}" if place else row["title"]
    return "what NM had said in this conversation"


def _in_words(sources):
    """v3 (D390): what a review says, as the advocate is told it: each passage it names by the ID it read it under, said as what the
    passage is."""
    messages = [row["id"] for row in sources.values() if row["kind"] == "account"]
    named = {alias: _label(sources[identity], messages) for alias, identity in answer_sources.aliases(sources).items()}
    if not named:
        return lambda text: text
    ids = re.compile(rf"(?<![\w./-])(?:{'|'.join(map(re.escape, sorted(named, key=len, reverse=True)))})(?![\w/-])")
    return lambda text: ids.sub(lambda match: named[match.group(0)], text)


#: v3: what stands in the draft's text where a paragraph is withheld, and where something is left out.
WITHHELD = "[Withheld by NM: this paragraph did not stand. Its words and the reason are in the notes for your review.]"
TO_COMPLETE = "[To be completed: something the document needs is left out here. See the notes for your review.]"
TO_CHECK = "[To be checked: see the notes for your review.]"


def _standing(template, state, sources):
    """v3 (D383): the draft as every reader of it shows it - in the page, in the Word file, opened again: each part used, its
    paragraphs with the number each carries, its words as they stand, and in words what it rests on; and what is said of the part in
    the notes. What code still finds that nothing given bears out, and what the review still finds material, is withheld where it
    stands - that paragraph, or the part where no paragraph can be told - and its words and the reason go to the notes; what the
    review finds left out, and material, is marked where it goes, as is what it finds of a verification. Everything code writes - set wording, a verification - is composed
    again without what is withheld, so that nothing rests on it. Deterministic in the saved rounds, so that reading derives it again."""
    offered = answer_sources.aliases(sources)
    messages = [row["id"] for row in sources.values() if row["kind"] == "account"]
    draft, withheld, lacking, notes = state["draft"], {}, {}, {}
    in_words = _in_words(sources)
    verifications = {part["id"] for part in template["parts"] if any(
        template.get("computed", {}).get(name, {}).get("as") in _VERIFIES for text in part.get("wording", ()) for name in _MARK.findall(text))}
    for part in template["parts"]:
        part_id, places = part["id"], range(1, len(draft[part["id"]]["paragraphs"]) + 1)
        for fault in _at_fault(template, draft, part_id):
            if fault["withholds"]:
                for at in ([fault["at"]] if fault["at"] else places):
                    withheld.setdefault((part_id, at), []).append(f"NM's check: {fault['plain']}.")
            else:
                notes.setdefault(part_id, []).append((fault["at"], f"NM's check: {fault['plain']}."))
        for finding in state["findings"].get(part_id, []):
            said = in_words(_told({**finding, "at": None}, cited=False))
            if not finding["material"]:
                notes.setdefault(part_id, []).append((finding["at"], said))
            elif part_id in verifications:
                # D390: a verification's words are code's and its grounds each paragraph's own: marked, and what was found noted.
                lacking[(part_id, finding["at"] or places[-1])] = TO_CHECK
                notes.setdefault(part_id, []).append((finding["at"], said))
            elif finding["kind"] == "leaves_out":
                lacking[(part_id, finding["at"])] = TO_COMPLETE
                notes.setdefault(part_id, []).append((finding["at"], said))
            else:
                for at in ([finding["at"]] if finding["at"] else places):
                    withheld.setdefault((part_id, at), []).append(said)
    standing = _composed(template, draft, sources, frozenset(withheld), state["contract"])
    numbers = _numbers(template, standing)
    rendered = _rendered(template, numbers)
    shown_parts = []
    for part in template["parts"]:
        part_id, kept = part["id"], []
        for at, paragraph in enumerate(standing[part_id]["paragraphs"], 1):
            number, why = numbers.get((part_id, at)), withheld.get((part_id, at), [])
            words = rendered(paragraph["text"])
            cited = dict.fromkeys([*paragraph["source_ids"], *(one["source_id"] for one in paragraph["particulars"])])
            rests = sorted({numbers[(name, int(place))] for name, place in _REFERENCE.findall(paragraph["text"])
                            if (name, int(place)) in withheld and (name, int(place)) in numbers})
            kept.append({
                "at": at, "number": number, "withheld": list(dict.fromkeys(why)), "words": words if why else "",
                "text": WITHHELD if why else words + (f" {lacking[(part_id, at)]}" if (part_id, at) in lacking else ""),
                "rests_on": [] if why else list(dict.fromkeys(_label(sources[offered[alias]], messages)
                                                              for alias in cited if alias in offered)),
                "rests_on_withheld": [] if why else rests, "basis": list(paragraph.get("basis") or part.get("basis") or [])})
        if (part_id, None) in lacking:
            kept.append({"at": None, "number": None, "withheld": [], "words": "", "text": TO_COMPLETE, "rests_on": [],
                         "rests_on_withheld": [], "basis": []})
        said = notes.get(part_id, [])
        if kept or said:
            shown_parts.append({"part_id": part_id, "title": part["title"], "paragraphs": kept,
                                "notes": [{"at": at, "said": words} for at, words in dict.fromkeys(said)]})
    return shown_parts


def _record(template, kept, stopped, sources, *, begun, change=None, added=None):
    state = _state(template, kept, sources, begun)
    parts = [{"part_id": part["id"], **deepcopy(state["draft"][part["id"]]),
              "findings": deepcopy(state["findings"].get(part["id"], []))} for part in template["parts"]]
    beside = deepcopy(state["beside"])
    if state["contract"] != V2:
        in_words = _in_words(sources)
        beside = [{**finding, "why": in_words(finding["why"])} for finding in beside]
    return {"contract": state["contract"], "template": deepcopy(template), "rounds": kept, "stopped": stopped, "parts": parts,
            "beside": beside, "reviewed": state["reviewed"], "state": FOR_REVIEW,
            **({"standing": _standing(template, state, sources)} if state["contract"] != V2 else {}),
            **({"added": added} if added is not None else {}), **({"change": deepcopy(change)} if change is not None else {})}


_KEPT = {WRITING: ({"kind", "asked", "proposal", "faults"}, "proposal"),
         REVIEW: ({"kind", "returned", "findings", "beside"}, "returned")}


def validate(record, context, sources, *, time_limits=None, templates=None, earlier=None):
    """A saved draft checked again from what it kept (P46): its template one NM holds; each round the one _next gives after the
    rounds before it, a writing finding at fault what code finds in its proposal now and a review admitting what code admits of
    what it returned; the stop as the rounds end, and the parts, findings and review as they leave them. context: the conversation
    as the draft was written from it (written_from), sources built from it. earlier (23d4): for a version that changes the one
    before, that version as validate read it - the change's rounds begin from it; None for a first version. Returns the record."""
    held = TEMPLATES if templates is None else templates
    contract = record.get("contract") if isinstance(record, dict) else None
    keys = _KEYS | ({"standing"} if contract != V2 else set())
    if (contract not in CONTRACTS or not keys <= set(record) <= keys | {"added", "change"}
            or ("change" in record and "added" not in record) or record["state"] != FOR_REVIEW):
        raise ValueError("A saved draft is not one this code reads")
    if "added" in record and (type(record["added"]) is not int or record["added"] != _count(context)):
        raise ValueError("A saved draft is not read against the conversation it was written from")
    template = check_template(record["template"])
    if held.get((template["id"], template["version"])) != template:
        raise ValueError("A saved draft's template is not one NM holds")
    change = record.get("change")
    if (change is None) != (earlier is None):
        raise ValueError("A later version of a draft is a change of the one before it, and the first is not")
    if change is not None and (not isinstance(earlier, dict) or earlier.get("template") != template
                               or earlier.get("contract") != contract or _change_of(template, change, context) != change):
        raise ValueError("A change of a draft keeps the template of the version it changes")
    begun = _begun(template, earlier, change, contract)
    forms = {WRITING: _schema(template, contract), REVIEW: REVIEW_SCHEMA if contract == V2 else REVIEW_SCHEMA_V3}
    stopped, rounds = record["stopped"], record["rounds"]
    if (not isinstance(stopped, dict) or set(stopped) != {"why", "reason"} or stopped["why"] not in runner.STOPS
            or not isinstance(rounds, list) or not rounds):
        raise ValueError("A saved draft does not say how its rounds ended")
    for at, entry in enumerate(rounds):
        state = _state(template, rounds[:at], sources, begun)
        kind, asked = _next(template, state)
        if kind is None:
            raise ValueError("A draft's rounds go on after they ended")
        if not isinstance(entry, dict) or entry.get("kind") != kind:
            raise ValueError("A round of a draft is not the one its rounds before call for")
        (keys, field), schema = _KEPT[kind], forms[kind]
        if set(entry) != keys:
            raise ValueError("A round of a draft keeps what it asked for, what came back and what code found")
        try:
            returned = canonical_schema_data(entry[field], schema)
            require_schema(returned, schema)
        except SchemaViolation:
            raise ValueError("A round of a draft keeps what the writer's or reviewer's form does not hold") from None
        if returned != entry[field] or (kind == WRITING and entry["asked"] != asked):
            raise ValueError("A round of a draft differs from what code finds of it")
        if _round(template, context, sources, time_limits, state, {key: entry[key] for key in ("kind", field, "asked")
                                                                   if key in entry}) != entry:
            raise ValueError("A round of a draft differs from what code finds of it")
    # How the rounds ended: as the last round left them; otherwise at a writer or reviewer that could not be asked.
    kind, why = _next(template, _state(template, rounds, sources, begun))
    if kind is None:
        expected = stopped["why"] == why and (bool(stopped["reason"]) if why == runner.BACKSTOP else stopped["reason"] is None)
    else:
        expected = stopped["why"] == runner.UNAVAILABLE and bool(stopped["reason"])
    if not expected:
        raise ValueError("A saved draft does not end as its rounds do")
    if record != _record(template, rounds, stopped, sources, begun=begun, change=change, added=record.get("added")):
        raise ValueError("A saved draft's parts are not as its rounds leave them")
    return record


#: Said under a draft whose last form no review saw: the reviewer could not be asked.
NOT_REVIEWED = "This draft as it stands was not reviewed independently: the review could not be made."


def _used(part):
    """Whether a saved part of a draft is shown: not a part used only sometimes that the draft left out, with nothing found in it."""
    return bool(part["paragraphs"] or part["faults"] or part["findings"])


def _numbered_text(paragraph):
    """A paragraph that stands, as it is read (v3): with the number it carries."""
    return f"{paragraph['number']}. {paragraph['text']}" if paragraph["number"] is not None else paragraph["text"]


def _named(paragraph):
    """A paragraph as the notes name it (v3)."""
    if paragraph["number"] is not None:
        return f"paragraph {paragraph['number']}"
    return f"its paragraph {paragraph['at']}" if paragraph["at"] is not None else "this part"


def _part_notes(part):
    """What the notes say of a part that stands (v3), but for what is withheld: of which paragraph, where it is of one."""
    by_place = {one["at"]: one for one in part["paragraphs"] if one["at"] is not None}
    said = []
    for note in part["notes"]:
        of = by_place.get(note["at"])
        said.append(f"Of {_named(of)}: {note['said']}" if of else note["said"])
    said += [f"{_named(one)[0].upper()}{_named(one)[1:]} refers to {_paragraphs(one['rests_on_withheld'])}, withheld: check that it "
             "still stands." for one in part["paragraphs"] if one["rests_on_withheld"]]
    return said


def shown(record, earlier=None):
    """The draft as the advocate reads it on the page (23d3): each part's title and paragraphs, a particular not given written
    where it goes as [particular needed: what it is], whether code still finds the part at fault and what the review found in it -
    in the Word file's words (word), without the IDs of passages, which mean nothing to the advocate on the page either; a part
    used only sometimes that the draft leaves out, with nothing found in it, not shown; what the review said of no part; whether
    the draft as it stands was reviewed; and the template's notes for the advocate. Code's own words of each fault stay in the
    saved record. earlier (23d4): the version before it, where it changes one - "changed" then names, in order, the parts whose
    words differ from it ([] where none does); None for a first version. v3 (D383): the draft as it stands (_standing), each
    paragraph with the number it carries and, apart ("rests_on", in the same order), what it rests on; what is withheld, with its
    words and why ("withheld"); and what code and the review still say of the part ("found")."""
    template = record["template"]
    needed = _needed(template)
    titles = {part["id"]: part["title"] for part in template["parts"]}
    beside = [f"The review also said: {finding['why'].strip() or FINDS[finding['kind']]}" for finding in record["beside"]]
    before = {} if earlier is None else {part["part_id"]: part["paragraphs"] for part in earlier["parts"]}
    changed = None if earlier is None else [
        titles[part["part_id"]] for part in record["parts"]
        if [paragraph["text"] for paragraph in part["paragraphs"]]
        != [paragraph["text"] for paragraph in before.get(part["part_id"], [])]]
    if "standing" in record:
        return {"title": template["title"], "state": record["state"], "changed": changed,
                "parts": [{"part_id": part["part_id"], "title": part["title"],
                           "paragraphs": [_numbered_text(one) for one in part["paragraphs"]],
                           "rests_on": [one["rests_on"] for one in part["paragraphs"]],
                           "withheld": [{"paragraph": _named(one), "words": one["words"], "why": one["withheld"]}
                                        for one in part["paragraphs"] if one["withheld"]],
                           "faults": [], "found": _part_notes(part)} for part in record["standing"]],
                "beside": beside, "reviewed": None if record["reviewed"] else NOT_REVIEWED, "notes": list(template.get("notes", []))}
    return {"title": template["title"], "state": record["state"], "changed": changed,
            "parts": [{"part_id": part["part_id"], "title": titles[part["part_id"]],
                       "paragraphs": [needed(paragraph["text"]) for paragraph in part["paragraphs"]],
                       "faults": [STILL_AT_FAULT] if part["faults"] else [],
                       "found": [_told(finding, cited=False) for finding in part["findings"]]}
                      for part in record["parts"] if _used(part)],
            "beside": beside, "reviewed": None if record["reviewed"] else NOT_REVIEWED, "notes": list(template.get("notes", []))}


#: A particular not given, highlighted where it goes in the Word file, for the advocate to fill.
_HIGHLIGHT = '<w:rPr><w:highlight w:val="yellow"/></w:rPr>'
#: The heading of a part that begins a page of its own (D356): the heading itself is set to begin the page, so that no paragraph
#: is added for the break - a paragraph that held only a break, falling at the foot of a full page, would leave a blank page.
_NEW_PAGE_HEADING = '<w:p><w:pPr><w:pStyle w:val="Heading2"/><w:pageBreakBefore/></w:pPr>'
#: Said at the foot of a draft's Word file.
DRAFTED = ("Drafted by Nyaymalaw for your review from the conversation, its papers and the law NM holds. NM has not sent it: read it "
           "against the papers before it goes out.")
#: Said of a part code still finds at fault, in the Word file, where its own words name passages by IDs that mean nothing there.
STILL_AT_FAULT = "NM's own checks still find that this part does not stand as the papers and the held law give it; check it against them."


def _delhi_word_layout(document):
    """Main pleading format in Delhi High Court Practice Direction 90/Rules/DHC (10 Oct 2022)."""
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    root = ElementTree.fromstring(document)
    margins = root.find(f".//{namespace}pgMar")
    for name, value in {"left": "2268", "right": "2268", "top": "1134", "bottom": "1134"}.items():
        margins.set(namespace + name, value)
    for paragraph in root.iter(namespace + "p"):
        properties = paragraph.find(namespace + "pPr")
        ElementTree.SubElement(properties, namespace + "spacing", {
            namespace + "line": "360", namespace + "lineRule": "auto",
        })
    for run in root.iter(namespace + "r"):
        properties = run.find(namespace + "rPr")
        if properties is None:
            properties = ElementTree.Element(namespace + "rPr")
            run.insert(0, properties)
        font = ElementTree.Element(namespace + "rFonts", {
            namespace + name: "Times New Roman" for name in ("ascii", "hAnsi", "cs", "eastAsia")
        })
        properties.insert(0, font)
        properties.insert(1, ElementTree.Element(namespace + "sz", {namespace + "val": "28"}))
        properties.insert(2, ElementTree.Element(namespace + "szCs", {namespace + "val": "28"}))
    return ElementTree.tostring(root, encoding="unicode")


_WORD_LAYOUTS = {"delhi_a4_v1": _delhi_word_layout}


#: v3: what a reader must see in the draft's text: a particular not given, a paragraph withheld, something left out.
_PLACED = re.compile(r"\[(?:particular needed|Withheld by NM|To be completed): [^\]]*\]")
_NEEDED = re.compile(r"\[particular needed: ([^\]]*)\]")


def _highlighted(text):
    """A paragraph's words for the Word file (v3), what a reader must see in them highlighted."""
    pieces, at = [], 0
    for match in _PLACED.finditer(text):
        pieces += [research_note.runs(text[at:match.start()]), research_note.runs(match.group(0), _HIGHLIGHT)]
        at = match.end()
    return "".join([*pieces, research_note.runs(text[at:])])


def _word_v3(record, saved_at):
    """A v3 draft as a Word file (D383): the document as it stands; then, apart from it, the notes for the advocate - the template's,
    the particulars needed, each paragraph withheld with its words and why, what code and the review still say, what the review said
    of no part, whether the draft was reviewed - and what each paragraph rests on."""
    template = record["template"]
    moment = datetime.fromisoformat(saved_at).astimezone(IST)
    body = [research_note.paragraph("Title", template["title"]),
            research_note.paragraph("Meta", f"Draft for your review · saved {moment.day} {moment:%B %Y}")]
    notes, noted, rests = list(template.get("notes", [])), set(), []
    pages = {part["id"] for part in template["parts"] if part.get("new_page")}
    for part in record["standing"]:
        title = part["title"]
        body.append(_NEW_PAGE_HEADING + research_note.runs(title) + "</w:p>" if part["part_id"] in pages
                    else research_note.paragraph("Heading2", title))
        needed = []
        for one in part["paragraphs"]:
            text = _numbered_text(one)
            body.append(research_note.paragraph("Normal", "", _highlighted(text)))
            needed += _NEEDED.findall(one["text"])
            if one["rests_on"]:
                alone = one["number"] is None and len(part["paragraphs"]) == 1
                rests.append(f"{title}{'' if alone else f', {_named(one)}'}: {'; '.join(one['rests_on'])}.")
        notes += [f"{title}: the papers do not give {item}." for item in dict.fromkeys(needed) if item not in noted]
        noted |= set(needed)
        notes += [f"{title}: {_named(one)} is withheld. {' '.join(one['withheld'])} Its words were: “{one['words']}”"
                  for one in part["paragraphs"] if one["withheld"]]
        notes += [f"{title}: {said}" for said in _part_notes(part)]
    notes += [f"The review also said: {finding['why'].strip() or FINDS[finding['kind']]}" for finding in record["beside"]]
    notes += [] if record["reviewed"] else [NOT_REVIEWED]
    if notes or rests:
        body += [research_note.paragraph("Heading1", "For your review"),
                 research_note.paragraph("Meta", "Not part of the document: remove these notes before it is sent.")]
        body += [research_note.paragraph("Normal", f"• {note}") for note in notes]
    if rests:
        body.append(research_note.paragraph("Heading2", "What each paragraph rests on"))
        body += [research_note.paragraph("Normal", f"• {line}") for line in rests]
    body.append(research_note.paragraph("Meta", DRAFTED))
    name = f"Draft {moment:%Y-%m-%d} - " + (" ".join(re.sub(r"[^\w\s-]", "", template["title"]).split())[:60].strip() or "document")
    document = research_note.document_xml(body)
    layout = _WORD_LAYOUTS.get(template.get("word_layout"))
    return name, research_note.word_file(layout(document) if layout else document, name, saved_at)


def word(record, saved_at):
    """The saved draft as a Word file (23c), from what the draft saved and nothing else (record: a draft validate has read;
    saved_at: when it was saved): its title, each part's heading and paragraphs as they stand, a particular not given highlighted
    where it goes, and after the document, apart from it, what is still for the advocate to settle - the template's notes, the
    particulars needed (each once, under the first part that needs it), what code and the review still find, what the review said
    of no part, and whether the draft as it stands was reviewed. A part shown() leaves out is left out here too. The same saved
    draft always gives the same bytes. Returns (the file's name, without its extension; its bytes). v3 (D383): the draft as it
    stands (_standing), and in the notes what is withheld and why, and what each paragraph rests on."""
    if "standing" in record:
        return _word_v3(record, saved_at)
    template = record["template"]
    said = _said(template)
    titles = {part["id"]: part["title"] for part in template["parts"]}
    moment = datetime.fromisoformat(saved_at).astimezone(IST)
    body = [research_note.paragraph("Title", template["title"]),
            research_note.paragraph("Meta", f"Draft for your review · saved {moment.day} {moment:%B %Y}")]
    notes, noted = list(template.get("notes", [])), set()
    pages = {part["id"] for part in template["parts"] if part.get("new_page")}
    for part in filter(_used, record["parts"]):
        title = titles[part["part_id"]]
        body.append(_NEW_PAGE_HEADING + research_note.runs(title) + "</w:p>" if part["part_id"] in pages
                    else research_note.paragraph("Heading2", title))
        needed = []
        for paragraph in part["paragraphs"]:
            pieces, at = [], 0
            for match in _MARK.finditer(paragraph["text"]):
                pieces.append(research_note.runs(paragraph["text"][at:match.start()]))
                pieces.append(research_note.runs(f"[particular needed: {said.get(match.group(1), match.group(1))}]", _HIGHLIGHT))
                needed.append(said.get(match.group(1), match.group(1)))
                at = match.end()
            pieces.append(research_note.runs(paragraph["text"][at:]))
            body.append(research_note.paragraph("Normal", "", "".join(pieces)))
        notes += [f"{title}: the papers do not give {item}." for item in dict.fromkeys(needed) if item not in noted]
        noted |= set(needed)
        notes += [f"{title}: {STILL_AT_FAULT}"] if part["faults"] else []
        notes += [f"{title}: {_told(finding, cited=False)}" for finding in part["findings"]]
    notes += [f"The review also said: {finding['why'].strip() or FINDS[finding['kind']]}" for finding in record["beside"]]
    notes += [] if record["reviewed"] else [NOT_REVIEWED]
    if notes:
        body += [research_note.paragraph("Heading1", "For your review"),
                 research_note.paragraph("Meta", "Not part of the document: remove these notes before it is sent.")]
        body += [research_note.paragraph("Normal", f"• {note}") for note in notes]
    body.append(research_note.paragraph("Meta", DRAFTED))
    name = f"Draft {moment:%Y-%m-%d} - " + (" ".join(re.sub(r"[^\w\s-]", "", template["title"]).split())[:60].strip() or "document")
    document = research_note.document_xml(body)
    layout = _WORD_LAYOUTS.get(template.get("word_layout"))
    return name, research_note.word_file(layout(document) if layout else document, name, saved_at)



#: D330 (23 Nov 2026, the owner's word on Claude's recommendation): the demand notice under section 138 of the Negotiable
#: Instruments Act, 1881, version 1, in English. The demand, what follows if the amount is not paid and the close are set wording;
#: a drawer that is a company or firm has its part, used only where the papers show one; other sums only where the advocate asks
#: for them, apart from the cheque's amount; the advocate's name and office address marked as needed until their account holds
#: them. The notes say what the held text of section 138 and section 142 requires of the dates. A draft of it is for the
#: advocate's own review before anything is sent; the set wording is the owner's to correct, as a new version.
NI_138_V1 = {
    "id": "ni_138_demand_notice", "version": 1,
    "title": "Demand notice under section 138 of the Negotiable Instruments Act, 1881",
    "law": {"act": "Negotiable Instruments Act, 1881", "sections": ["138"]},
    "parts": [
        {"id": "heading", "title": "Notice", "for": "The opening of the notice: its date, how it is sent and the place it is sent from.",
         "particulars": [
             {"id": "notice_date", "said": "the date of the notice"},
             {"id": "modes", "said": "how the notice is sent (registered post, speed post, courier, e-mail or another way)"},
             {"id": "place", "said": "the place the notice is sent from"}]},
        {"id": "parties", "title": "From and to",
         "for": "Who sends the notice and for whom, and the drawer of the cheque, to whom it is addressed.",
         "particulars": [
             {"id": "advocate_name", "said": "the advocate's name"},
             {"id": "advocate_address", "said": "the advocate's office address"},
             {"id": "client_name", "said": "the name of the advocate's client, the payee or holder in due course of the cheque"},
             {"id": "client_address", "said": "the client's address"},
             {"id": "drawer_name", "said": "the name of the drawer of the cheque"},
             {"id": "drawer_address", "said": "the drawer's address"}]},
        {"id": "company", "title": "Those in charge of the drawer",
         "for": ("The persons the papers show were in charge of, and responsible to, the drawer for the conduct of its business "
                 "(section 141), to whom the notice is also addressed."),
         "when": "the papers show that the drawer is a company, a firm or another association of individuals",
         "particulars": [{"id": "persons_in_charge", "said": "the names, positions and addresses of those persons"}]},
        {"id": "debt", "title": "The debt",
         "for": ("The legally enforceable debt or other liability for whose discharge, in whole or in part, the cheque was drawn, "
                 "and how it arose, as the papers show it."),
         "particulars": [
             {"id": "debt_nature", "said": "what the debt or other liability is and how it arose"},
             {"id": "debt_amount", "said": "the amount of the debt or liability"}]},
        {"id": "cheque", "title": "The cheque",
         "for": "The cheque the drawer drew on their account and gave to the client for that debt or liability.",
         "particulars": [
             {"id": "cheque_number", "said": "the cheque's number"},
             {"id": "cheque_date", "said": "the date the cheque bears"},
             {"id": "cheque_amount", "said": "the cheque's amount in figures, as the cheque or the papers give it"},
             {"id": "drawee_bank", "said": "the bank and branch on which the cheque is drawn"}]},
        {"id": "dishonour", "title": "Its return unpaid",
         "for": ("How the cheque was presented and returned unpaid: when and through which bank it was presented, the reason the "
                 "bank gave in its own words, and when the client received the bank's information of its return."),
         "particulars": [
             {"id": "presented_on", "said": "when the cheque was presented"},
             {"id": "presented_through", "said": "the bank and branch through which the client presented the cheque"},
             {"id": "returned_on", "said": "the date of the bank's memo returning the cheque"},
             {"id": "return_reason", "said": "the reason for the return, in the words of the bank's memo"},
             {"id": "information_received",
              "said": "when the client received the bank's information that the cheque was returned unpaid"}]},
        {"id": "other_sums", "title": "Other sums claimed",
         "for": ("Each sum the advocate asks the notice to claim besides the cheque's amount, stated apart from it and on the basis "
                 "the advocate gives."),
         "when": "the advocate asks for interest, notice charges or another sum to be claimed besides the cheque's amount",
         "particulars": [{"id": "other_sums_claimed", "said": "each such sum and its basis"}]},
        {"id": "demand", "title": "Demand",
         "for": ("The demand for payment of the cheque's amount within fifteen days of the receipt of the notice (section 138, "
                 "provisos (b) and (c))."),
         "particulars": [],
         "wording": ["My client therefore calls upon you to pay the said amount of [[cheque_amount]] ([[amount_in_words]]), the "
                     "amount of the said cheque, to my client within fifteen days of the receipt of this notice."]},
        {"id": "consequence", "title": "If it is not paid", "for": "What follows if the amount is not paid within that time.",
         "particulars": [],
         "wording": ["Take notice that if you fail to pay the said amount to my client within fifteen days of the receipt of this "
                     "notice, my client shall be constrained to make a complaint against you for the offence punishable under "
                     "section 138 of the Negotiable Instruments Act, 1881, as section 142 of that Act provides, and to take such "
                     "other proceedings as the law allows, entirely at your risk as to costs and consequences."]},
        {"id": "close", "title": "Close", "for": "The close of the notice.", "particulars": [],
         "wording": ["A copy of this notice is retained in my office for further action.", "[[advocate_name]], Advocate",
                     "Place: [[place]]", "Date: [[notice_date]]"]},
    ],
    "computed": {"amount_in_words": {"from": "cheque_amount", "as": "rupees_in_words", "said": "the cheque's amount in words"}},
    "notes": [
        ("Section 138, proviso (a): the cheque must have been presented to the bank within six months from the date on which it "
         "is drawn or within the period of its validity, whichever is earlier. Check the date of presentation against both."),
        ("Section 138, proviso (b): this notice must be given in writing within thirty days of the receipt of information from "
         "the bank regarding the return of the cheque as unpaid. Check that it goes out within that time."),
        ("Section 138, proviso (c), and section 142(1)(b): the fifteen days for payment run from the drawer's receipt of this "
         "notice, and a complaint is to be made within one month of the date on which the cause of action arises under proviso "
         "(c). Keep proof of when the notice was sent and when it was received."),
        ("The demand, what follows if the amount is not paid and the close are set wording, with only the particulars filled in "
         "from the papers; correct it where the matter needs it."),
    ],
}

#: AN.68, D316. Ordinary English demand for payment between private contracting parties.
PRIVATE_PAYMENT_V1 = {
    "id": "private_contractual_payment_demand",
    "version": 1,
    "title": "Private contractual payment demand notice",
    "law": {"act": "Indian Contract Act, 1872", "sections": ["37", "73"]},
    "parts": [
        {
            "id": "heading", "title": "Date and delivery",
            "for": "State the notice date and the proposed delivery method, with no claim that service has occurred.",
            "particulars": [
                {"id": "notice_date", "said": "the date of the notice"},
                {"id": "delivery_method", "said": "the proposed method of delivery"},
            ],
        },
        {
            "id": "parties", "title": "Sender and recipient",
            "for": "Identify the advocate, the client claiming payment and the contracting party addressed.",
            "particulars": [
                {"id": "advocate", "said": "the advocate's name and correspondence address"},
                {"id": "claimant", "said": "the client's correct name and address"},
                {"id": "recipient", "said": "the recipient's correct legal name and service address"},
            ],
        },
        {
            "id": "agreement", "title": "Agreement and obligation",
            "for": "Summarise the agreement, the client's performance and the recipient's payment obligation in order. "
                   "Use the actual agreement, invoice or other identified record and attribute disputed facts.",
            "particulars": [
                {"id": "agreement_reference", "said": "the agreement or transaction giving rise to the demand"},
                {"id": "performance", "said": "what the claimant supplied or performed"},
                {"id": "payment_obligation", "said": "the payment term, including when the amount fell due"},
            ],
        },
        {
            "id": "account", "title": "Balance claimed",
            "for": "Explain the default and identify the amount the client claims is outstanding after supported "
                   "credits or payments. Preserve disputed amounts and never calculate a new balance.",
            "particulars": [
                {"id": "default_details", "said": "what remains unpaid and the basis for saying so"},
                {"id": "amount_due", "said": "the stated outstanding principal amount"},
            ],
        },
        {
            "id": "interest", "title": "Interest or additional sum",
            "for": "State the amount or rate, period and basis of any additional sum separately from the principal.",
            "when": "the advocate asks to include it and the papers or held law support its basis",
            "particulars": [
                {"id": "interest_basis", "said": "the basis, amount or rate, and period of the additional claim"},
            ],
        },
        {
            "id": "demand_amount", "title": "Demand",
            "for": "State the claimant's demand for the supported outstanding principal.",
            "particulars": [],
            "wording": ["On my client's instructions, I call upon you to pay the claimed outstanding principal "
                        "of [[amount_due]]."],
        },
        {
            "id": "reply_terms", "title": "Payment and response terms",
            "for": "Give only the supported payment or reply instructions. Identify any requested period as the "
                   "client's request unless a supported contractual term governs it.",
            "when": "the advocate gives payment instructions, requests a reply by a stated time, "
                    "or the papers establish an applicable notice or cure term",
            "particulars": [
                {"id": "response_terms", "said": "the stated payment instructions or response terms"},
            ],
        },
        {
            "id": "close", "title": "Close",
            "for": "Reserve the client's position without stating that any action will be taken.",
            "particulars": [],
            "wording": ["My client reserves the remedies available under the agreement and applicable law.",
                        "Yours faithfully,", "[[advocate]]"],
        },
    ],
    "notes": [
        "This template is for a private contractual payment demand. Check any applicable contract notice clause, "
        "cure period, special statutory procedure and limitation separately before issuing it.",
        "Check the parties, payment ledger and credits against original records. Confirm the delivery address and "
        "method, and retain proof of dispatch and receipt.",
    ],
}


def _reworded(template, version, wording):
    """A new version of a held template whose named parts of set wording say what is given, everything else as it was: the
    earlier version stays held, so that a draft saved under it reads as saved (P46)."""
    copy = deepcopy(template)
    copy["version"] = version
    for part in copy["parts"]:
        if part["id"] in wording:
            part["wording"] = list(wording[part["id"]])
    return copy


#: AN.71, D364 (the owner's word of 29 Nov 2026, D361: every draft in legal language). The payment demand's version 2: its demand
#: and close in the formal register; version 1 stays held, since a draft may have been saved under it in the browser check of 26
#: Nov 2026.
PRIVATE_PAYMENT_V2 = _reworded(PRIVATE_PAYMENT_V1, 2, {
    "demand_amount": ["Under instructions from my client, I hereby call upon you to pay the said outstanding principal sum of "
                      "[[amount_due]] to my client."],
    "close": ["Take notice that my client reserves all the remedies available under the said agreement and the law, including "
              "the right to institute appropriate proceedings against you for the recovery of the said sum, entirely at your "
              "risk as to costs and consequences.",
              "A copy of this notice is retained in my office for further action.", "Yours faithfully,", "[[advocate]]",
              "Advocate"],
})

def _written_part(identity, title, purpose, particulars, *, when=None):
    part = {"id": identity, "title": title, "for": purpose,
            "particulars": [{"id": field, "said": said} for field, said in particulars.items()]}
    if when is not None:
        part["when"] = when
    return part


def _fixed_part(identity, title, purpose, *paragraphs):
    return {"id": identity, "title": title, "for": purpose, "particulars": [], "wording": list(paragraphs)}


_DELHI_HIGH_COURT = ["High Court of Delhi", "Delhi High Court"]
_ARTICLE_226 = {"act": "Constitution of India, 1950", "sections": ["Article 226"]}

#: AN.69, D317. Civil writ petition under Article 226 in the High Court of Delhi.
DELHI_CIVIL_WRIT_V1 = {
    "id": "delhi_high_court_civil_writ", "version": 1,
    "title": "Civil writ petition under Article 226 in the High Court of Delhi",
    "forum": list(_DELHI_HIGH_COURT), "law": deepcopy(_ARTICLE_226),
    "word_layout": "delhi_a4_v1",
    "parts": [
        _fixed_part("court", "Cause title", "Identify the named forum and the jurisdiction.",
                    "IN THE HIGH COURT OF DELHI AT NEW DELHI", "CIVIL WRIT JURISDICTION",
                    "W.P.(C) No. ______ of ______"),
        _written_part("parties", "Memo of parties", "Identify and describe each party in its supported role.", {
            "petitioners": "each petitioner's name, description and service particulars",
            "respondents": "each respondent's name, designation and service particulars",
        }),
        _written_part("synopsis", "Synopsis and list of dates",
                      "Summarise the case and set out the necessary events in chronological order.", {
            "short_case": "the challenged act or omission and the relief sought",
            "dated_facts": "the material events and their supported dates",
        }),
        _written_part("facts", "Material facts", "Plead numbered, concise material facts and identify their annexures.", {
            "grounds_facts": "the material facts and their supporting records",
            "impugned_act": "the challenged decision, action or omission and the respondent responsible",
        }),
        _written_part("maintainability", "Jurisdiction and maintainability",
                      "Set out the basis of territorial jurisdiction and maintainability, including available "
                      "alternative remedies and any explanation the papers support.", {
            "venue_facts": "the material facts giving this court territorial jurisdiction",
            "remedy_position": "the basis for proceeding by writ and the position on alternative remedies",
            "delay_position": "the filing chronology and any explanation for delay",
        }),
        _written_part("grounds", "Grounds", "State each supported ground separately, tied to the facts and held law.", {
            "legal_grounds": "the grounds the advocate relies on and the supporting authority and facts",
        }),
        _written_part("previous", "Earlier proceedings",
                      "Disclose earlier or parallel proceedings for related relief. Do not assume that there were none.", {
            "prior_proceedings": "the stated position on related proceedings and any earlier petition and order",
        }),
        _written_part("prayer", "Prayer", "Identify the specific writ, direction or relief and the respondent it is sought against.", {
            "relief": "the exact final relief sought and against whom",
        }),
        _written_part("interim", "Interim relief", "State the supported interim request and its urgency separately.", {
            "interim_relief": "the precise interim relief and its factual basis",
        }, when="the advocate has asked for interim relief"),
        _written_part("filing", "Annexures and signatures", "Identify existing annexures and leave dispatch, signature and filing for review.", {
            "annexures": "the annexures relied on, including the challenged order where applicable",
            "signatures": "the petitioner and counsel who will sign and their filing particulars",
        }),
    ],
    "notes": [
        "Prepare the signed memo of parties, synopsis and chronology, indexed annexures and a separate attested "
        "supporting affidavit. Include relevant earlier petitions and orders where disclosed.",
        "Check advance service and proof, including service on nominated counsel where required by the "
        "Delhi High Court amended civil writ rules. Verify the current registry checklist before filing.",
    ],
}


def _new_page(part):
    return {**part, "new_page": True}


_WRIT_V1_PARTS = {part["id"]: part for part in cast(list, DELHI_CIVIL_WRIT_V1["parts"])}

#: AN.70, D356. Version 2 of the Delhi civil writ: the petition as version 1 writes it - its cause title now naming the parties
#: and the provision - and then the petitioner's supporting affidavit, on a page of its own. Delhi High Court Rules and Orders,
#: Vol. V, Ch. 4-F(b), Part II (Civil), Rule 1, as substituted by Notification 89/Rules/DHC of 29 October 2025: a petition under
#: Article 226 'shall be accompanied by an affidavit verifying the facts relied on'. The registry's civil writ objection 9: the
#: affidavit 'properly attested', the deponent's age given, the identification signed, in the language of the deponent. Version 1
#: stays held, so that drafts saved under it read as saved (P46).
DELHI_CIVIL_WRIT_V2 = {
    "id": "delhi_high_court_civil_writ", "version": 2,
    "title": "Civil writ petition under Article 226 in the High Court of Delhi, with its supporting affidavit",
    "forum": list(_DELHI_HIGH_COURT), "law": deepcopy(_ARTICLE_226),
    "word_layout": "delhi_a4_v1",
    "parts": [
        _fixed_part("court", "Cause title", "Identify the named forum, the jurisdiction, the parties and the provision invoked.",
                    "IN THE HIGH COURT OF DELHI AT NEW DELHI", "CIVIL WRIT JURISDICTION",
                    "W.P.(C) No. ______ of ______", "IN THE MATTER OF:", "[[cause_title]]",
                    "WRIT PETITION UNDER ARTICLE 226 OF THE CONSTITUTION OF INDIA"),
        _written_part("parties", "Memo of parties",
                      "Identify and describe each party in its supported role, and give the cause title that names them.", {
            "cause_title": "the cause title: the first petitioner and the first respondent by name, with 'and others' where "
                           "there are more",
            "petitioners": "each petitioner's name, description and service particulars",
            "respondents": "each respondent's name, designation and service particulars",
        }),
        *(deepcopy(_WRIT_V1_PARTS[name])
          for name in ("synopsis", "facts", "maintainability", "grounds", "previous", "prayer", "interim", "filing")),
        _new_page(_fixed_part("affidavit_court", "Affidavit: cause title",
                              "Open the supporting affidavit, on a page of its own, under the petition's cause title.",
                              "IN THE HIGH COURT OF DELHI AT NEW DELHI", "CIVIL WRIT JURISDICTION",
                              "W.P.(C) No. ______ of ______", "IN THE MATTER OF:", "[[cause_title]]", "AFFIDAVIT")),
        _written_part("affidavit_deponent", "Affidavit: deponent",
                      "Open the affidavit in the deponent's own words ('I, ..., do hereby solemnly affirm and state as under:'), "
                      "giving their name, parentage, age and address and the capacity in which they swear: as the petitioner, "
                      "or as the person authorised to swear for a petitioner that is a company, firm, society or other body, "
                      "with the authority that empowers them. The registry returns an affidavit that does not give the "
                      "deponent's age.", {
            "deponent": "the deponent's name, parentage, age and residential address",
            "deponent_capacity": "the capacity in which the deponent swears and, for a petitioner that is not an "
                                 "individual, the authority under which they do",
        }),
        _fixed_part("affidavit_declarations", "Affidavit: declarations",
                    "The deponent's declarations that they know the facts and instructed the petition.",
                    "That I am the deponent above-named, well conversant with the facts and circumstances of the present case, "
                    "and competent to swear this affidavit.",
                    "That the accompanying writ petition has been drafted by my counsel under my instructions, and its contents "
                    "have been read over and explained to me in a language known to me, and I have understood the same."),
        _written_part("affidavit_basis", "Affidavit: basis of the petition's contents",
                      "State the basis of what the petition says: which of its contents are true to the deponent's own "
                      "knowledge, which rest on records or on information received and believed to be true - naming that "
                      "record or its source - and which are submissions of law made on legal advice. Present as within the "
                      "deponent's own knowledge only what the papers show the deponent knows first-hand; what a record or "
                      "another person gives is stated as such.", {
            "knowledge_basis": "which contents of the petition are within the deponent's own knowledge, which rest on records "
                               "or information received and believed to be true, with their source, and which are "
                               "submissions of law",
        }),
        _fixed_part("affidavit_annexures", "Affidavit: annexures", "The deponent's statement that the annexures are true copies.",
                    "That the annexures filed with the writ petition are true copies of their respective originals."),
        _fixed_part("affidavit_signature", "Affidavit: signature", "Where the deponent signs the affidavit.", "DEPONENT"),
        _written_part("affidavit_verification", "Verification",
                      "Verify the affidavit in this form: verified at the place and on the date it is sworn that its contents "
                      "are true and correct - those stated to be within the deponent's own knowledge true to their knowledge, "
                      "and the rest true to their information and belief - that no part of it is false and that nothing "
                      "material has been concealed from it. Give the place and the date only as the advocate or the papers "
                      "give them.", {
            "verification_place": "the place where the deponent will swear and verify the affidavit",
            "verification_date": "the date on which the deponent will swear and verify it",
        }),
        _fixed_part("verification_signature", "Verification: signature", "Where the deponent signs the verification.",
                    "DEPONENT"),
    ],
    "notes": [
        "Prepare the signed memo of parties, the synopsis and list of dates, and the indexed annexures, with relevant earlier "
        "petitions and orders where disclosed (Rule 1 of Chapter 4-F(b), Part II (Civil), Volume V, Delhi High Court Rules "
        "and Orders, as substituted by Notification 89/Rules/DHC of 29 October 2025).",
        "Have the affidavit sworn before an Oath Commissioner or Notary and attested, give the deponent's age, have the "
        "identification signed, and file it in the language of the deponent (the registry's civil writ objection 9).",
        "Serve the petition and paper book in advance on the nominated counsel of a government or other public respondent "
        "and obtain the acknowledgement; service of the paper book by e-mail needs an affidavit of service (Rule 1-A). "
        "Verify the current registry checklist before filing.",
    ],
}


#: AN.70, D358. A respondent's counter-affidavit to a civil writ petition in the High Court of Delhi: court-specific like the writ
#: (drafted only where the request names the court and the research chose Article 226, never offered at a stop). It answers the
#: petition the papers hold, paragraph by paragraph, admitting nothing beyond the respondent's instructions or records and
#: replying to no paragraph the papers do not hold (D318). Rule 1-A's advance service applies mutatis mutandis to any filing.
DELHI_CIVIL_WRIT_COUNTER_V1 = {
    "id": "delhi_high_court_civil_writ_counter_affidavit", "version": 1,
    "title": "Counter-affidavit of a respondent to a civil writ petition in the High Court of Delhi",
    "forum": list(_DELHI_HIGH_COURT), "law": deepcopy(_ARTICLE_226),
    "word_layout": "delhi_a4_v1",
    "parts": [
        _fixed_part("court", "Cause title", "Identify the court, the petition answered and the respondent who answers it.",
                    "IN THE HIGH COURT OF DELHI AT NEW DELHI", "CIVIL WRIT JURISDICTION", "W.P.(C) No. [[petition_number]]",
                    "IN THE MATTER OF:", "[[cause_title]]", "COUNTER-AFFIDAVIT ON BEHALF OF [[answering_respondent]]"),
        _written_part("petition", "Petition and answering respondent",
                      "Identify the writ petition answered, by its number, year and cause title as the copy served gives them, "
                      "and the respondent on whose behalf this counter-affidavit is filed, by its number in the cause title.", {
            "petition_number": "the writ petition's number and year, as the copy served gives them",
            "cause_title": "the cause title: the first petitioner and the first respondent by name, with 'and others' where "
                           "there are more",
            "answering_respondent": "the respondent on whose behalf this counter-affidavit is filed, by its number in the "
                                    "cause title",
        }),
        _written_part("deponent", "Deponent",
                      "Open the counter-affidavit in the deponent's own words ('I, ..., do hereby solemnly affirm and state as "
                      "under:'), giving their name, parentage or designation, age and address, and the capacity in which they "
                      "swear for the answering respondent - for a public respondent, the officer authorised to swear on its "
                      "behalf, with that authority. The registry returns an affidavit that does not give the deponent's age.", {
            "deponent": "the deponent's name, parentage or designation, age and address",
            "deponent_capacity": "the capacity in which the deponent swears for the answering respondent, and the authority "
                                 "under which they do",
        }),
        _fixed_part("declarations", "Declarations", "The deponent's declarations that they know the facts and have read the petition.",
                    "That I am the deponent above-named, well conversant with the facts and circumstances of the present case, "
                    "and competent and duly authorised to swear this counter-affidavit on behalf of [[answering_respondent]].",
                    "That I have read the writ petition and understood the contents thereof."),
        _written_part("preliminary", "Preliminary submissions",
                      "Set out, in numbered paragraphs, the preliminary objections the answering respondent takes that the papers "
                      "and the held law bear out - such as an alternative remedy, delay, disputed questions of fact unsuited to "
                      "the writ jurisdiction, non-joinder, or no cause of action against the answering respondent - each tied to "
                      "its facts and law. Raise none they do not bear out.", {
            "preliminary_objections": "the preliminary objections the answering respondent takes and the facts they rest on",
        }),
        _written_part("facts", "The respondent's account of the facts",
                      "State, in numbered paragraphs, the answering respondent's account of the material facts, from its records "
                      "and the papers, attributing each fact to its source.", {
            "respondent_facts": "the answering respondent's account of the material facts and the records it rests on",
        }),
        _written_part("merits", "Reply on merits, paragraph by paragraph",
                      "Reply to the petition paragraph by paragraph, in its own order and numbering, from the copy of the petition "
                      "in the papers. For each paragraph say whether it is admitted, denied, not within the answering "
                      "respondent's knowledge, a matter of record, or a submission of law that needs no reply, and give the "
                      "respondent's own case where it differs. Admit nothing the respondent's instructions or records do not "
                      "admit. Where the copy in the papers does not hold a paragraph, say that it is not before you rather than "
                      "reply to it.", {
            "respondent_instructions": "the answering respondent's instructions on the petition's paragraphs: what it admits, "
                                       "denies or does not know",
        }),
        _fixed_part("prayer", "Prayer", "The order the answering respondent asks for.",
                    "It is, therefore, most respectfully prayed that this Hon'ble Court may be pleased to dismiss the writ "
                    "petition with costs, and pass such other order or orders as this Hon'ble Court may deem fit and proper in "
                    "the facts and circumstances of the case."),
        _fixed_part("signature", "Signature", "Where the deponent signs the counter-affidavit.", "DEPONENT"),
        _written_part("verification", "Verification",
                      "Verify the counter-affidavit in this form: verified at the place and on the date it is sworn that what it "
                      "states within the deponent's own knowledge is true to their knowledge, what rests on the answering "
                      "respondent's records is true to those records, and what is submission of law is believed true on legal "
                      "advice; that no part of it is false and that nothing material has been concealed from it. Give the place "
                      "and the date only as the advocate or the papers give them.", {
            "verification_place": "the place where the deponent will swear and verify the counter-affidavit",
            "verification_date": "the date on which the deponent will swear and verify it",
        }),
        _fixed_part("verification_signature", "Verification: signature", "Where the deponent signs the verification.",
                    "DEPONENT"),
    ],
    "notes": [
        "Serve a copy on the petitioner's counsel before filing and keep the proof: Rule 1-A's advance service applies mutatis "
        "mutandis to any filing in the proceedings (Chapter 4-F(b), Part II (Civil), Volume V, Delhi High Court Rules and "
        "Orders, as substituted by Notification 89/Rules/DHC of 29 October 2025).",
        "Have the counter-affidavit sworn before an Oath Commissioner or Notary and attested, give the deponent's age, have the "
        "identification signed, and file it in the language of the deponent (the registry's civil writ objection 9).",
        "File the documents relied on as indexed annexures that are true copies of their originals (objection 7), and check "
        "that every paragraph of the petition has its reply.",
    ],
}


#: AN.71, D360 (1). The notice section 80 of the Code of Civil Procedure requires before a suit against the Government or a public
#: officer: delivered to, or left at the office of, the officer the section names, stating the cause of action, the name,
#: description and place of residence of the plaintiff and the relief claimed; the suit only after two months. Drafted only when
#: asked (D359).
CPC_80_NOTICE_V1 = {
    "id": "cpc_section_80_notice", "version": 1,
    "title": "Notice to the Government or a public officer before a suit, under section 80 of the Code of Civil Procedure, 1908",
    "law": {"act": "Code of Civil Procedure, 1908", "sections": ["80"]},
    "asked_only": True,
    "parts": [
        _written_part("heading", "Date and delivery",
                      "State the notice's date and how it is to be delivered to, or left at the office of, the officer it is "
                      "addressed to, with no claim that it has been delivered.", {
            "notice_date": "the date of the notice",
            "delivery_method": "how the notice is to be delivered to, or left at the office of, the officer addressed",
        }),
        _written_part("addressee", "To",
                      "Address the officer section 80 names for this defendant: for the Central Government a Secretary to that "
                      "Government, or for a railway its General Manager; for a State Government a Secretary to that Government "
                      "or the Collector of the district; for a public officer sued for an act in their official capacity, that "
                      "officer at their office.", {
            "addressee": "the officer to whom the notice is addressed, as section 80 names them, with the office address",
        }),
        _written_part("sender", "From",
                      "Identify the advocate sending the notice and the client who will sue, with the client's name, description "
                      "and place of residence, which section 80 requires the notice to state.", {
            "advocate": "the advocate's name and office address",
            "plaintiff": "the client's name, description and place of residence",
        }),
        _written_part("cause_of_action", "Cause of action",
                      "State the cause of action in numbered paragraphs: what the Government or the public officer did or failed "
                      "to do, in an official capacity, and when, as the papers give it, each fact attributed to its source.", {
            "cause_of_action": "the facts that give rise to the claim against the Government or the public officer, and when "
                               "they arose",
        }),
        _written_part("relief", "Relief claimed",
                      "State the relief the client claims, plainly enough that the Government or the officer can grant it "
                      "without a suit.", {
            "relief": "the relief the client claims",
        }),
        _fixed_part("consequence", "What follows", "Say what the client may do once the period section 80 gives has passed.",
                    "Take notice that if the relief claimed above is not granted within two months of the delivery of this "
                    "notice, my client shall be constrained to institute a suit against you for the said relief, as section 80 "
                    "of the Code of Civil Procedure, 1908 permits, entirely at your risk as to costs and consequences."),
        _fixed_part("close", "Close", "Close the notice.", "A copy of this notice is retained in my office for further action.",
                    "Yours faithfully,", "[[advocate]]", "Advocate"),
    ],
    "notes": [
        "Deliver the notice to, or leave it at the office of, the officer section 80 names, and keep proof of delivery: the suit "
        "cannot be instituted until two months after delivery, unless the court gives leave for urgent or immediate relief "
        "under section 80(2).",
        "The plaint must state that the notice was so delivered or left (section 80(1)).",
        "Check whether the statute under which the claim arises requires a notice of its own, and the time limit for the suit.",
    ],
}


#: AN.71, D360 (2). A notice terminating a lease of immovable property under section 106 of the Transfer of Property Act, 1882:
#: the period the contract gives, or else section 106(1)'s (six months for a lease for agricultural or manufacturing purposes,
#: fifteen days for any other), running from the notice's receipt (106(2)); in writing, signed, and sent or delivered as 106(4)
#: provides. Whether a State rent control law governs the premises is checked first (its notes). Drafted only when asked (D359).
TPA_106_NOTICE_V1 = {
    "id": "tpa_section_106_notice", "version": 1,
    "title": "Notice terminating a lease of immovable property, under section 106 of the Transfer of Property Act, 1882",
    "law": {"act": "Transfer of Property Act, 1882", "sections": ["106"]},
    "asked_only": True,
    "parts": [
        _written_part("heading", "Date and delivery",
                      "State the notice's date and how it is to be sent or delivered as section 106(4) allows - by post to the "
                      "lessee, or tendered or delivered to them or to a member of their family or a servant at their residence, "
                      "or, where that is not practicable, affixed to a conspicuous part of the property - with no claim that it "
                      "has been received.", {
            "notice_date": "the date of the notice",
            "delivery_method": "how the notice is to be sent or delivered to the lessee",
        }),
        _written_part("parties", "From and to",
                      "Identify the advocate, the client giving the notice and the lessee it is to bind.", {
            "advocate": "the advocate's name and office address",
            "lessor": "the client giving the notice, with their address",
            "lessee": "the lessee the notice is to bind, with their address",
        }),
        _written_part("lease", "The lease",
                      "Identify the lease: the property, when the tenancy began, the rent and how it is paid, and the lease's "
                      "purpose, which decides the period of notice where no contract, local law or usage provides otherwise.", {
            "property": "the leased property, as the papers describe it",
            "lease_terms": "when the tenancy began, the rent and how it is paid, and the purpose of the lease",
        }),
        _written_part("termination", "Termination",
                      "Terminate the tenancy: give the period of notice the contract provides or, where none does, the one section "
                      "106(1) provides - six months for a lease for agricultural or manufacturing purposes, fifteen days for any "
                      "other - running from the day the notice is received (section 106(2)); and the day the tenancy will end, "
                      "only as the advocate or the papers give it.", {
            "notice_period": "the period of notice the contract gives, or the one section 106(1) applies to this lease",
            "end_date": "the day the tenancy will end, as the advocate or the papers give it",
        }),
        _fixed_part("possession", "Possession", "Call for the property's return when the tenancy ends.",
                    "My client therefore hereby calls upon you to quit and deliver vacant and peaceful possession of the said "
                    "premises to my client on the expiry of the said period, failing which my client shall be constrained to "
                    "institute appropriate proceedings against you for eviction and other reliefs, entirely at your risk as to "
                    "costs and consequences."),
        _written_part("arrears", "Rent or other sums claimed", "State any rent or other sum claimed, its period and its basis, "
                      "apart from the termination.", {
            "arrears": "the rent or other sums claimed, their period and their basis",
        }, when="the advocate asks to claim rent or other sums and the papers support them"),
        _fixed_part("close", "Close", "Close the notice.", "A copy of this notice is retained in my office for further action.",
                    "Yours faithfully,", "[[advocate]]", "Advocate"),
    ],
    "notes": [
        "Check first whether a State rent control law governs the premises: where one does, eviction is on the grounds, and "
        "through the forum, that law provides.",
        "Check the lease for its own term, notice clause or lock-in, which govern before section 106(1) does.",
        "Send the notice as section 106(4) allows - in writing, signed by or on behalf of the person giving it - and keep the "
        "proof. The period runs from the day it is received (section 106(2)); a notice that gives a shorter period is not "
        "invalid for that alone where the suit is filed after the period the section gives has expired (section 106(3)).",
    ],
}


#: AN.71, D360 (3). The drawer's reply to a demand notice under section 138 of the Negotiable Instruments Act, 1881: the notice
#: answered, the drawer's position on the debt and the cheque as their instructions give it - nothing admitted beyond them, each
#: disputed allegation denied specifically - and their defences reserved. It rests on section 138 as the payee's demand notice
#: does, so it is drafted only when asked (D359): the stop keeps offering the demand notice (D331).
NI_138_REPLY_V1 = {
    "id": "ni_138_reply_by_drawer", "version": 1,
    "title": "Reply on behalf of the drawer to a demand notice under section 138 of the Negotiable Instruments Act, 1881",
    "law": {"act": "Negotiable Instruments Act, 1881", "sections": ["138"]},
    "asked_only": True,
    "parts": [
        _written_part("heading", "Date and delivery",
                      "State the reply's date and how it is to be sent, with no claim that it has been received.", {
            "reply_date": "the date of the reply",
            "delivery_method": "how the reply is to be sent to the sender of the notice",
        }),
        _written_part("parties", "From and to",
                      "Identify the advocate, the drawer for whom they reply, and the advocate who sent the notice and the payee "
                      "for whom it was sent.", {
            "advocate": "the advocate's name and office address",
            "drawer": "the drawer's name and address",
            "notice_sender": "the advocate who sent the notice and the payee for whom it was sent",
        }),
        _written_part("notice", "The notice answered",
                      "Identify the notice answered - its date, who sent it and when the drawer received it - and the cheque and "
                      "the amount it demands, as the notice gives them.", {
            "notice_reference": "the demand notice answered: its date, its sender and when the drawer received it",
            "cheque_demanded": "the cheque and the amount the notice demands, as the notice gives them",
        }),
        _written_part("position", "The drawer's position",
                      "State, in numbered paragraphs, the drawer's position as their instructions give it: whether a legally "
                      "enforceable debt or other liability is owed, and how much; why and on what terms the cheque was given; and "
                      "what in the notice the drawer disputes. Deny each disputed allegation specifically, and admit nothing the "
                      "instructions do not admit.", {
            "drawer_instructions": "the drawer's instructions on the debt, the cheque and the notice",
        }),
        _written_part("payment", "Payment made or offered", "State the payment the drawer has made or offers, its amount and date.", {
            "payment": "the payment made or offered, its amount and its date",
        }, when="the drawer's instructions say they have paid, or will pay, all or part of the amount"),
        _fixed_part("reservation", "Reservation", "Reserve the drawer's defences.",
                    "This reply is issued without prejudice to all the rights and contentions of my client, who reserves every "
                    "defence available in law, including in any complaint or other proceeding that may be instituted."),
        _fixed_part("close", "Close", "Close the reply.", "A copy of this reply is retained in my office for further action.",
                    "Yours faithfully,", "[[advocate]]", "Advocate"),
    ],
    "notes": [
        "Section 138 does not require a reply, but what a reply says can be relied on in a complaint: send one only if it helps "
        "the drawer, and admit nothing they do not mean to admit.",
        "Payment of the cheque's amount within fifteen days of receiving the notice means the offence is not made out (section "
        "138, proviso (c)); keep proof of any payment.",
        "Before relying on a defect in the notice, check it against section 138: presentation within six months of the cheque's "
        "date or within its validity (proviso (a)), and the notice within thirty days of the bank's information of the return "
        "(proviso (b)).",
    ],
}


_TELANGANA_HIGH_COURT = ["High Court for the State of Telangana", "High Court of Telangana", "Telangana High Court",
                         "Telangana HC", "TS High Court"]
_TELANGANA_CAUSE_TITLE = ("IN THE HIGH COURT FOR THE STATE OF TELANGANA AT HYDERABAD", "(Special Original Jurisdiction)")

#: AN.69, D362 (the owner's word of 29 Nov 2026: the Telangana High Court is the primary forum). A writ petition under Article 226
#: in the High Court for the State of Telangana with its affidavit, in the forms of the Writ Proceedings Rules, 1977 of the High
#: Court at Hyderabad, which the High Court for the State of Telangana continued: the petition as Form No. 1 sets it (Rule 4), then
#: the affidavit Rule 5 requires - first person, chronological, numbered, the oath words of Rule 5(c) and (d), Rule 5(b)'s
#: statements each in a paragraph of its own. Court-specific (D317). No court-specific Word layout: Telangana's paper and format
#: requirements could not be read (its site refused connection) and are not invented.
TELANGANA_WRIT_V1 = {
    "id": "telangana_high_court_writ_petition", "version": 1,
    "title": "Writ petition under Article 226 in the High Court for the State of Telangana, with its affidavit",
    "forum": list(_TELANGANA_HIGH_COURT), "law": deepcopy(_ARTICLE_226),
    "parts": [
        _fixed_part("court", "Cause title", "The cause title in the form of Form No. 1 of the Writ Proceedings Rules, 1977.",
                    *_TELANGANA_CAUSE_TITLE, "WRIT PETITION No. ______ of ______", "Between:",
                    "[[petitioner_names]] ... Petitioner(s)", "And", "[[respondent_names]] ... Respondent(s)",
                    "PETITION UNDER ARTICLE 226 OF THE CONSTITUTION OF INDIA", "The Petitioner above-named states as follows:"),
        _written_part("parties", "Petition: the parties",
                      "State, in numbered paragraphs as Form No. 1 sets them, the description and address of each petitioner, the "
                      "petitioner's address for service of all notices, and the description and address of each respondent so far "
                      "as they can be ascertained (Rule 4(a)) - a respondent that is the State or an authority described as it is "
                      "represented ('The State of Telangana, represented by its Principal Secretary, ... Department, Secretariat, "
                      "Hyderabad'); and give the parties' names as the cause title is to name them.", {
            "petitioner_names": "the petitioners' names as the cause title is to give them",
            "respondent_names": "the respondents as the cause title is to give them",
            "petitioners": "each petitioner's description and address",
            "service_address": "the petitioner's address for service of all notices",
            "respondents": "each respondent's description and address, so far as can be ascertained",
        }),
        _written_part("prayer", "Petition: the prayer",
                      "State the relief in the customary form of Form No. 1: 'For the reasons set out in the affidavit filed "
                      "herewith, the petitioner prays that this Hon'ble Court may be pleased to issue a Writ, Order or Direction, "
                      "more particularly one in the nature of Writ of ...', setting out the writ, the declaration and the "
                      "consequential direction sought and against which respondent, and closing 'and pass such other order or "
                      "orders as this Hon'ble Court may deem fit and proper in the circumstances of the case.'", {
            "relief": "the writ, the declaration and the directions the petitioner seeks, and against which respondent",
        }),
        _written_part("petition_signature", "Petition: place, date and signature",
                      "Close the petition with its place and date, to be signed by the petitioner and by their counsel (Rule "
                      "4(b)).", {
            "petition_date": "the date of the petition",
            "counsel": "the counsel for the petitioner who signs it",
        }),
        _new_page(_fixed_part("affidavit_court", "Affidavit: cause title",
                              "The affidavit filed with the petition (Rule 4(b)), under the petition's cause title.",
                              *_TELANGANA_CAUSE_TITLE, "WRIT PETITION No. ______ of ______", "Between:",
                              "[[petitioner_names]] ... Petitioner(s)", "And", "[[respondent_names]] ... Respondent(s)",
                              "AFFIDAVIT FILED ON BEHALF OF THE PETITIONER")),
        _written_part("affidavit_deponent", "Affidavit: deponent",
                      "Open the affidavit in this Court's form - 'I, ..., S/o (D/o, W/o) ..., aged about ... years, Occupation: "
                      "..., R/o ..., do hereby solemnly and sincerely affirm and state on oath as follows:' - and say, as its first "
                      "paragraph, that the deponent is the petitioner herein (or the person authorised to swear for a petitioner "
                      "that is not an individual, with that authority) and as such well acquainted with the facts of the case.", {
            "deponent": "the deponent's name, parentage, age, occupation and residence",
            "deponent_capacity": "the capacity in which the deponent swears and, for a petitioner that is not an individual, "
                                 "the authority under which they do",
        }),
        _written_part("affidavit_facts", "Affidavit: facts",
                      "Set out succinctly, in the first person and in chronological order, all the relevant facts, in "
                      "consecutively numbered paragraphs each confined as nearly as may be to a distinct portion of the subject "
                      "(Rule 5(a)). Where the deponent speaks to facts within their own knowledge, do so directly and positively, "
                      "'I make oath and say' (Rule 5(c)); where a fact is not within their knowledge but stated on information, "
                      "say 'I am informed by (the source) and verily believe it to be true' and set out the grounds of that belief "
                      "(Rule 5(d)). Refer to each document relied on by its exhibit, Ex.P-1, P-2 and so on (Rule 6(a)(1)).", {
            "material_facts": "the relevant facts in their order of time, with the documents that show them",
            "impugned_action": "the order, action or omission challenged, its date and the respondent responsible",
        }),
        _written_part("affidavit_right", "Affidavit: right enforced or purpose",
                      "State, in a paragraph of its own, the particular right conferred by Part III of the Constitution sought to "
                      "be enforced, or the other purpose for which relief is sought (Rule 5(b)(i), (ii)).", {
            "right_or_purpose": "the Part III right sought to be enforced, or the other purpose for which relief is sought",
        }),
        _written_part("affidavit_law_impugned", "Affidavit: law impugned",
                      "State the particular law impugned, how it is not constitutionally valid, and whether it is a State law, a "
                      "Central law or both (Rule 5(b)(iii)).", {
            "impugned_law": "the law impugned, the ground of its invalidity, and whether it is a State or a Central law",
        }, when="the petition challenges the validity of a law"),
        _written_part("affidavit_remedy", "Affidavit: alternative remedy",
                      "State, in a separate paragraph, whether any alternative remedy for the relief sought is provided by or "
                      "under any other law for the time being in force, and whether it has been availed of and, if so, with what "
                      "result (Rule 5(b)(iv)).", {
            "alternative_remedy": "whether an alternative remedy exists for the relief sought, and whether it has been availed "
                                  "of and with what result",
        }),
        _written_part("affidavit_previous", "Affidavit: earlier proceedings",
                      "State, in a separate paragraph, whether the petitioner has already filed a writ petition in this Court, or "
                      "instituted any suit or other legal proceeding in any court of law or tribunal, for the same or "
                      "substantially the same relief, and if so its particulars and result (Rule 5(b)(v)). Do not assume that "
                      "there were none.", {
            "previous_proceedings": "whether a writ petition, suit or other proceeding for the same or substantially the same "
                                    "relief was filed before, with its particulars and result",
        }),
        _written_part("affidavit_grounds", "Affidavit: grounds",
                      "Set out the grounds on which the relief is sought (Rule 5(a)), each in a numbered paragraph of its own, in "
                      "the customary form ('It is respectfully submitted that ...'), tied to the facts and the held law.", {
            "legal_grounds": "the grounds relied on and the facts and law they rest on",
        }),
        _written_part("affidavit_interim", "Affidavit: interim relief",
                      "State the interim relief sought pending the writ petition and the facts that make it necessary; it is "
                      "sought by a separate Writ Miscellaneous Petition (Rule 3(b)), which states whether copies have been served "
                      "on the opposite party (Rule 7(b)).", {
            "interim_relief": "the interim relief sought and the facts that make it necessary",
        }, when="the advocate has asked for interim relief"),
        _written_part("affidavit_prayer", "Affidavit: prayer",
                      "Close the affidavit with the prayer in the customary form - 'It is therefore prayed that this Hon'ble Court "
                      "may be pleased to ...' - for the same relief as the petition's prayer, and 'pass such other order or orders "
                      "as this Hon'ble Court may deem fit and proper in the circumstances of the case.'", {}),
        _fixed_part("affidavit_signature", "Affidavit: signature", "Where the deponent signs the affidavit.", "DEPONENT"),
        _fixed_part("affidavit_attestation", "Affidavit: attestation", "The attestation of the oath (Form No. 12).",
                    "Solemnly and sincerely affirmed and signed before me on this the ______ day of ______, ______, at "
                    "Hyderabad.", "BEFORE ME", "ADVOCATE / NOTARY"),
        _written_part("affidavit_verification", "Verification",
                      "Verify the affidavit in the customary form - 'I, the deponent above-named, do hereby verify and state that "
                      "the contents of paragraphs ... of the above affidavit are true to my knowledge, those of paragraphs ... are "
                      "based on information received and believed to be true, and the rest are submissions of law on legal "
                      "advice, and that nothing material has been concealed. Hence verified on this the ... day of ... at ...' - "
                      "giving the paragraphs as the affidavit numbers them, and the place and the date only as the advocate or "
                      "the papers give them.", {
            "verification_place": "the place where the deponent will verify the affidavit",
            "verification_date": "the date on which the deponent will verify it",
        }),
        _fixed_part("verification_signature", "Verification: signature", "Where the deponent signs the verification.",
                    "DEPONENT"),
    ],
    "notes": [
        "The Writ Proceedings Rules, 1977 of the High Court at Hyderabad, as amended, which the High Court for the State of "
        "Telangana continued: the petition is signed by the petitioner or their advocate and its facts are verified by the "
        "affidavit filed with it (Rule 4(b)); the forms of the Appendix are used with suitable modifications (Rule 26). Check "
        "any amendment the High Court for the State of Telangana has made since 2019, and its e-filing requirements for paper "
        "and format.",
        "File the documents relied on - the order challenged or its certified copy, and the rules, bye-laws or notifications "
        "relied on - serially numbered as Ex.P-1, P-2 and so on, with copies certified by the party filing them to be true "
        "copies (Rule 6(a)(1)); authenticated copies of the petition, affidavit and documents for each party to be served and "
        "three more sets for the Court, stitched book-wise and indexed (Rule 6(a)(3), (4)); and the court fee and process fee "
        "(Rule 6(a)(4)).",
        "Where the petition is against the Government or an authority, serve copies of the petition, affidavit and documents "
        "on the Government Pleader or the Standing Counsel concerned and obtain the endorsement of service before filing (Rule "
        "7(a)); an application for an interim order states whether copies have been served on the opposite party (Rule 7(b)).",
        "Have the affidavit sworn and attested before an advocate, a notary or another person authorised to administer the "
        "oath.",
    ],
}


#: AN.70, D363 (the owner's word of 29 Nov 2026, D361). A respondent's counter-affidavit to a writ petition in the High Court for
#: the State of Telangana: court-specific like the Telangana writ. In the court's form - the customary general denial, preliminary
#: objections the papers bear out, the respondent's facts with its documents as the R series (Rule 13(b)), the reply paragraph by
#: paragraph to the petition's affidavit admitting nothing beyond the respondent's instructions or records and replying to no
#: paragraph the papers do not hold (D318), the customary prayer; within Rule 12's one hundred and twenty days.
TELANGANA_WRIT_COUNTER_V1 = {
    "id": "telangana_high_court_writ_counter_affidavit", "version": 1,
    "title": "Counter-affidavit of a respondent to a writ petition in the High Court for the State of Telangana",
    "forum": list(_TELANGANA_HIGH_COURT), "law": deepcopy(_ARTICLE_226),
    "parts": [
        _fixed_part("court", "Cause title", "The cause title, the petition answered and the respondent who answers it.",
                    *_TELANGANA_CAUSE_TITLE, "WRIT PETITION No. [[petition_number]]", "Between:",
                    "[[petitioner_names]] ... Petitioner(s)", "And", "[[respondent_names]] ... Respondent(s)",
                    "COUNTER-AFFIDAVIT FILED ON BEHALF OF [[answering_respondent]]"),
        _written_part("petition", "Petition and answering respondent",
                      "Identify the writ petition answered, by its number and year and the parties as its cause title names "
                      "them, and the respondent on whose behalf this counter-affidavit is filed, by its number in the cause "
                      "title.", {
            "petition_number": "the writ petition's number and year, as the copy served gives them",
            "petitioner_names": "the petitioners as the writ petition's cause title names them",
            "respondent_names": "the respondents as the writ petition's cause title names them",
            "answering_respondent": "the respondent on whose behalf this counter-affidavit is filed, by its number in the "
                                    "cause title",
        }),
        _written_part("deponent", "Deponent",
                      "Open the counter-affidavit in this Court's form - 'I, ..., S/o (D/o, W/o) ..., aged about ... years, "
                      "working as ..., do hereby solemnly and sincerely affirm and state on oath as follows:' - and say, as its "
                      "first paragraph, that the deponent is the answering respondent, or the officer authorised to swear on its "
                      "behalf (with that authority), well acquainted with the facts of the case (for an officer, as borne out by "
                      "the answering respondent's records), that they have read the writ petition and the affidavit filed in "
                      "support of it, and that they file this counter-affidavit on its behalf.", {
            "deponent": "the deponent's name, parentage or designation, age and address",
            "deponent_capacity": "the capacity in which the deponent swears for the answering respondent, and the authority "
                                 "under which they do",
        }),
        _fixed_part("denial", "General denial", "The customary denial of what is not specifically admitted.",
                    "I deny all the material averments made in the affidavit filed in support of the writ petition, save and "
                    "except those that are specifically admitted hereunder, and the petitioner is put to strict proof of the "
                    "same."),
        _written_part("preliminary", "Preliminary objections",
                      "Set out, in numbered paragraphs in the customary form ('It is respectfully submitted that the writ petition "
                      "is not maintainable ...'), the preliminary objections the answering respondent takes that the papers and "
                      "the held law bear out - such as an effective alternative remedy, delay and laches, disputed questions of "
                      "fact unsuited to the writ jurisdiction, non-joinder of necessary parties, or no cause of action against "
                      "the answering respondent - each tied to its facts and law. Raise none they do not bear out.", {
            "preliminary_objections": "the preliminary objections the answering respondent takes and the facts they rest on",
        }),
        _written_part("facts", "Facts",
                      "State, in numbered paragraphs in their order of time, the answering respondent's account of the material "
                      "facts as borne out by its records and the papers, attributing each fact to its source, and refer to each "
                      "document relied on by its exhibit in the R series - R-1, R-2 and so on (Rule 13(b)).", {
            "respondent_facts": "the answering respondent's account of the material facts and the records it rests on",
        }),
        _written_part("merits", "Reply to the affidavit, paragraph by paragraph",
                      "Reply to the affidavit filed in support of the writ petition paragraph by paragraph, in its own order and "
                      "numbering, in the customary form ('In reply to paragraph ... of the affidavit, it is submitted that ...'), "
                      "from the copy in the papers: say of each paragraph whether it is admitted, denied, not within the "
                      "answering respondent's knowledge, a matter of record, or a submission of law that needs no reply, and give "
                      "the respondent's own case where it differs. Admit nothing the respondent's instructions or records do not "
                      "admit. Where the copy in the papers does not hold a paragraph, say that it is not before you rather than "
                      "reply to it.", {
            "respondent_instructions": "the answering respondent's instructions on the affidavit's paragraphs: what it "
                                       "admits, denies or does not know",
        }),
        _fixed_part("prayer", "Prayer", "The prayer in the customary form.",
                    "In the circumstances stated above, it is therefore prayed that this Hon'ble Court may be pleased to dismiss "
                    "the writ petition with costs, and pass such other order or orders as this Hon'ble Court may deem fit and "
                    "proper in the circumstances of the case."),
        _fixed_part("signature", "Signature", "Where the deponent signs the counter-affidavit.", "DEPONENT"),
        _fixed_part("attestation", "Attestation", "The attestation of the oath (Form No. 12).",
                    "Solemnly and sincerely affirmed and signed before me on this the ______ day of ______, ______, at "
                    "Hyderabad.", "BEFORE ME", "ADVOCATE / NOTARY"),
        _written_part("verification", "Verification",
                      "Verify the counter-affidavit in the customary form - 'I, the deponent above-named, do hereby verify and "
                      "state that the contents of paragraphs ... are true to my knowledge, those of paragraphs ... are true as "
                      "borne out by the records of the answering respondent, and the rest are submissions of law on legal "
                      "advice, and that nothing material has been concealed. Hence verified on this the ... day of ... at ...' "
                      "- giving the paragraphs as the counter-affidavit numbers them, and the place and the date only as the "
                      "advocate or the papers give them.", {
            "verification_place": "the place where the deponent will verify the counter-affidavit",
            "verification_date": "the date on which the deponent will verify it",
        }),
        _fixed_part("verification_signature", "Verification: signature", "Where the deponent signs the verification.",
                    "DEPONENT"),
    ],
    "notes": [
        "File the counter-affidavit as soon as may be and in any event within one hundred and twenty days of the service of "
        "notice in the writ petition: one filed later is not received or used at the hearing unless the Court grants leave "
        "(Rule 12(i)(a) and (ii) of the Writ Proceedings Rules, 1977); the petitioner's reply affidavit follows within one "
        "month of receiving it (Rule 12(i)(b)).",
        "Serve it on the petitioner, then file it with authenticated copies of the documents relied on, stitched book-wise and "
        "indexed with continuous pagination (Rule 12(iii)), the documents marked as the R series by the respondent's rank "
        "(Rule 13(b)).",
        "Have the counter-affidavit sworn and attested before an advocate, a notary or another person authorised to administer "
        "the oath, and check that every paragraph of the petition's affidavit has its reply.",
        "These are the rules of the High Court at Hyderabad, which the High Court for the State of Telangana continued: check "
        "any amendment it has made since 2019.",
    ],
}


def _numbered(part, series, **more):
    """A part as it was, its paragraphs counted by code in a series (D383)."""
    return {**deepcopy(part), "numbered": series, **more}


def _revised(template, version, parts, **more):
    """A new version of a held template with these parts, everything else as it was: the earlier version stays held (P46)."""
    return {**deepcopy(template), "version": version, "parts": parts, **more}


def _parts(template):
    return {part["id"]: deepcopy(part) for part in template["parts"]}


def _verification(series):
    return {"verified": {"from": series, "as": "verified_paragraphs", "said": "what the paragraphs rest on for the deponent"}}


# D383 (AN.62's step 5). The documents whose paragraphs are numbered, each as its version before wrote it: code numbers the
# paragraphs, and an affidavit's verification is composed by code from what each paragraph rests on - the writer wrote both, and a
# saved writ repeated two numbers and verified the wrong paragraphs. Each affidavit's opening line stands apart from its first numbered
# paragraph. The place and date of a verification are left blank for the oath, as the attestation's are.
_T = _parts(TELANGANA_WRIT_V1)
TELANGANA_WRIT_V2 = _revised(TELANGANA_WRIT_V1, 2, [
    _T["court"],
    _numbered(_T["parties"], "petition", **{"for": _T["parties"]["for"].replace("State, in numbered paragraphs as", "State, each in a paragraph of its own as")}),
    _T["prayer"], _T["petition_signature"], _T["affidavit_court"],
    _written_part("affidavit_deponent", "Affidavit: deponent",
                  "Open the affidavit, in one line, in this Court's form - 'I, ..., S/o (D/o, W/o) ..., aged about ... years, Occupation: "
                  "..., R/o ..., do hereby solemnly and sincerely affirm and state on oath as follows:'.", {
        "deponent": "the deponent's name, parentage, age, occupation and residence",
    }),
    _numbered(_written_part("affidavit_capacity", "Affidavit: the deponent's capacity",
                            "Say that the deponent is the petitioner herein (or the person authorised to swear for a petitioner that "
                            "is not an individual, with that authority) and as such well acquainted with the facts of the case.", {
        "deponent_capacity": "the capacity in which the deponent swears and, for a petitioner that is not an individual, the "
                             "authority under which they do",
    }), "affidavit"),
    _numbered(_T["affidavit_facts"], "affidavit", **{"for": _T["affidavit_facts"]["for"].replace(
        "in consecutively numbered paragraphs each confined", "in paragraphs each confined")}),
    *(_numbered(_T[name], "affidavit") for name in ("affidavit_right", "affidavit_law_impugned", "affidavit_remedy",
                                                    "affidavit_previous")),
    _numbered(_T["affidavit_grounds"], "affidavit", **{"for": _T["affidavit_grounds"]["for"].replace(
        "each in a numbered paragraph of its own", "each in a paragraph of its own")}),
    _numbered(_T["affidavit_interim"], "affidavit"),
    _T["affidavit_prayer"], _T["affidavit_signature"], _T["affidavit_attestation"],
    _fixed_part("affidavit_verification", "Verification", "The verification, composed from what each paragraph says it rests on.",
                "I, the deponent above-named, do hereby verify and state that [[verified]], and that nothing material has been "
                "concealed therefrom. Hence verified on this the ______ day of ______, ______, at ______."),
    _T["verification_signature"],
], computed=_verification("affidavit"))

_T = _parts(TELANGANA_WRIT_COUNTER_V1)
TELANGANA_WRIT_COUNTER_V2 = _revised(TELANGANA_WRIT_COUNTER_V1, 2, [
    _T["court"], _T["petition"],
    _written_part("deponent", "Deponent",
                  "Open the counter-affidavit, in one line, in this Court's form - 'I, ..., S/o (D/o, W/o) ..., aged about ... years, "
                  "working as ..., do hereby solemnly and sincerely affirm and state on oath as follows:'.", {
        "deponent": "the deponent's name, parentage or designation, age and address",
    }),
    _numbered(_written_part("capacity", "The deponent's capacity",
                            "Say that the deponent is the answering respondent, or the officer authorised to swear on its behalf (with "
                            "that authority), well acquainted with the facts of the case (for an officer, as borne out by the "
                            "answering respondent's records), that they have read the writ petition and the affidavit filed in "
                            "support of it, and that they file this counter-affidavit on its behalf.", {
        "deponent_capacity": "the capacity in which the deponent swears for the answering respondent, and the authority under "
                             "which they do",
    }), "counter"),
    _numbered(_T["denial"], "counter", basis=["law"]),
    _numbered(_T["preliminary"], "counter", **{"for": _T["preliminary"]["for"].replace("Set out, in numbered paragraphs in", "Set out, each in a paragraph of its own, in")}),
    _numbered(_T["facts"], "counter", **{"for": _T["facts"]["for"].replace("State, in numbered paragraphs in their order", "State, in their order")}),
    _numbered(_T["merits"], "counter"),
    _T["prayer"], _T["signature"], _T["attestation"],
    _fixed_part("verification", "Verification", "The verification, composed from what each paragraph says it rests on.",
                "I, the deponent above-named, do hereby verify and state that [[verified]], and that nothing material has been "
                "concealed therefrom. Hence verified on this the ______ day of ______, ______, at ______."),
    _T["verification_signature"],
], computed=_verification("counter"))

_T = _parts(DELHI_CIVIL_WRIT_V2)
DELHI_CIVIL_WRIT_V3 = _revised(DELHI_CIVIL_WRIT_V2, 3, [
    _T["court"], _T["parties"], _T["synopsis"],
    _numbered(_T["facts"], "petition", **{"for": _T["facts"]["for"].replace("Plead numbered, concise", "Plead concise")}),
    *(_numbered(_T[name], "petition") for name in ("maintainability", "grounds", "previous")),
    _T["prayer"], _T["interim"], _T["filing"], _T["affidavit_court"], _T["affidavit_deponent"],
    _numbered(_T["affidavit_declarations"], "affidavit"),
    _numbered(_fixed_part("affidavit_basis", "Affidavit: basis of the petition's contents",
                          "What the petition's paragraphs rest on, composed from what each says it rests on.",
                          "That, of the accompanying writ petition, [[verified]]."), "affidavit"),
    _numbered(_T["affidavit_annexures"], "affidavit"),
    _T["affidavit_signature"],
    _fixed_part("affidavit_verification", "Verification", "The verification of the affidavit.",
                "Verified at ______ on this the ______ day of ______, ______, that the contents of the above affidavit are true and "
                "correct - those stated to be within my own knowledge true to my knowledge, and the rest true to my information and "
                "belief - that no part of it is false and that nothing material has been concealed therefrom."),
    _T["verification_signature"],
], computed=_verification("petition"))

_T = _parts(DELHI_CIVIL_WRIT_COUNTER_V1)
DELHI_CIVIL_WRIT_COUNTER_V2 = _revised(DELHI_CIVIL_WRIT_COUNTER_V1, 2, [
    _T["court"], _T["petition"], _T["deponent"], _numbered(_T["declarations"], "counter", basis=["knowledge"]),
    _numbered(_T["preliminary"], "counter", **{"for": _T["preliminary"]["for"].replace("Set out, in numbered paragraphs, the", "Set out, each in a paragraph of its own, the")}),
    _numbered(_T["facts"], "counter", **{"for": _T["facts"]["for"].replace("State, in numbered paragraphs, the", "State the")}),
    _numbered(_T["merits"], "counter"),
    _T["prayer"], _T["signature"],
    _fixed_part("verification", "Verification", "The verification, composed from what each paragraph says it rests on.",
                "Verified at ______ on this the ______ day of ______, ______, that [[verified]], that no part of it is false and that "
                "nothing material has been concealed therefrom."),
    _T["verification_signature"],
], computed=_verification("counter"))

_T = _parts(CPC_80_NOTICE_V1)
CPC_80_NOTICE_V2 = _revised(CPC_80_NOTICE_V1, 2, [
    _numbered(part, "notice", **{"for": part["for"].replace("State the cause of action in numbered paragraphs:", "State the cause of action:")})
    if part["id"] == "cause_of_action" else part for part in _T.values()])

_T = _parts(NI_138_REPLY_V1)
NI_138_REPLY_V2 = _revised(NI_138_REPLY_V1, 2, [
    _numbered(part, "reply", **{"for": part["for"].replace("State, in numbered paragraphs, the", "State the")})
    if part["id"] == "position" else part for part in _T.values()])


#: The templates NM drafts from, by id and version (AN.67: template selection is the owner's). A version, once a draft of it is
#: saved, stays held as it is so that the draft reads as saved (P46); a change is a new version.
TEMPLATES: dict[tuple[str, int], dict] = {
    (template["id"], template["version"]): check_template(template)
    for template in (NI_138_V1, PRIVATE_PAYMENT_V1, PRIVATE_PAYMENT_V2, DELHI_CIVIL_WRIT_V1, DELHI_CIVIL_WRIT_V2,
                     DELHI_CIVIL_WRIT_COUNTER_V1, CPC_80_NOTICE_V1, TPA_106_NOTICE_V1, NI_138_REPLY_V1, TELANGANA_WRIT_V1,
                     TELANGANA_WRIT_COUNTER_V1, TELANGANA_WRIT_V2, TELANGANA_WRIT_COUNTER_V2, DELHI_CIVIL_WRIT_V3,
                     DELHI_CIVIL_WRIT_COUNTER_V2, CPC_80_NOTICE_V2, NI_138_REPLY_V2)
}


def rests_on(record, *, requested=None):
    """The held templates a dispute's research rests on (plan AN.67, 23d2; D331), the latest version of each, in the order NM
    holds them: those whose Act, and a section of it the template names, the research's picks chose (research.chosen_candidates).
    The Act is matched by its instrument key - the one grouping of held copies
    (citation_contracts) - and the section is bound among the provisions chosen in that
    Act as the library binds a number, inside its own instrument (D365: the template's
    "Article 226" is the Constitution's held "226"); never by topic words or a near
    title. Court-specific templates additionally need an explicit selection with the
    named forum checked by the request reader, and so does a template drafted only when
    asked (D359): the request's choice (requested) is the only way to either. [] where
    none does."""
    chosen = {}
    for candidate in research.chosen_candidates(record):
        if candidate["kind"] != "provision":
            continue
        row = candidate.get("source") or {}
        title = statute_title(row.get("act_name") or row.get("title") or "", row.get("act_id") or "")
        section = str(row.get("section_number") or "").strip()
        if section:
            chosen.setdefault(instrument_key(title), set()).add(section)

    def rests(template):
        act = template["law"]["act"]
        keys = tuple(sorted(chosen.get(instrument_key(act), ())))
        bound = (bind_provision_key(section, keys, act).state == ProvisionKeyState.BOUND
                 for section in template["law"]["sections"])
        return bool(keys) and any(bound)

    def offered(template):
        asked = template.get("forum") or template.get("asked_only")
        return not asked or template["id"] == requested
    return [template for template in held() if offered(template) and rests(template)]


def held():
    """The latest version of each template NM holds, in the order NM holds them."""
    latest = {}
    for (identity, version), template in TEMPLATES.items():
        if identity not in latest or version > latest[identity]["version"]:
            latest[identity] = template
    return list(latest.values())


def law_said(template):
    """The law a template rests on, in words: "section 138 of the Negotiable Instruments Act, 1881"."""
    sections = template["law"]["sections"]
    if all(section.startswith("Article ") for section in sections):
        return f"{' or '.join(sections)} of the {template['law']['act']}"
    return f"{'section' if len(sections) == 1 else 'sections'} {' or '.join(sections)} of the {template['law']['act']}"


def forum_named(template, words):
    """The exact name of the court named in the original request, not a semantic routing rule."""
    names = template.get("forum")
    return not names or any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", words, flags=re.IGNORECASE) for name in names)


# Piece 23d5 (D331, D309): a draft asked for in the advocate's message. The understanding of the message, made already, marks each
# thing the advocate asks of NM with the kind of work it is (understanding.py); a request whose work is drafting is a deliverable of
# its own. Which held document it asks for, and for which disputes, is the model's reading of the request - one small call, made only
# where drafting is asked - never topic words; whether the law fits stays code's (rests_on).

def asked_drafting(interpretation):
    """The requests in the advocate's message whose work is drafting, as the understanding of it marked them: the advocate's words,
    what NM understood they mean and the result they want. [] where none is."""
    return [{"words": (unit.get("source") or {}).get("text") or "", "meaning": unit.get("meaning") or "",
             "wanted": unit.get("desired_result") or ""}
            for unit in (interpretation or {}).get("units") or ()
            if isinstance(unit, dict) and unit.get("kind") == "request" and unit.get("requested_work") == "drafting"]


ASKED_OPERATION = "core_draft_asked"

ASKED = """Message: You receive the advocate's attributed request selections, the matter's disputes and legal questions, and the
held document templates. In an independent request check you also receive the original conversation and latest instruction.

Purpose: Identify the editable legal document expressly requested and the disputes it is for.

Look for: Read the advocate's own instructions. A request to explain, review or outline a document does not authorise drafting
it. Quoted or reported instructions belong to their original speaker unless the advocate adopts them. A template with a
supporting document can serve the requested bundle if it covers both. Respect the named forum and scope.

Outcome: Return document as the matching held template ID, or none when a requested document has no matching template.
Return disputes as the IDs expressly selected, or an empty list for the whole matter. In an independent request check also
return quote as the exact continuous latest-message instruction, including the named forum where supplied. If the latest
message contains no express draft request, use not_requested with a null quote and no disputes."""


def _asked_refused(data, templates, ids, *, discovery=False):
    """Why a reading of the request cannot be admitted; None where it can."""
    choices = [*templates, "none", *(["not_requested"] if discovery else [])]
    if not isinstance(data, dict) or data.get("document") not in choices:
        return "document must be one of: " + ", ".join(choices)
    named = data.get("disputes")
    if (not isinstance(named, list) or not all(isinstance(name, str) for name in named) or len(set(named)) != len(named)
            or not set(named) <= set(ids)):
        return "disputes must name, once each, only these disputes: " + ", ".join(ids)
    return None


def asked_for(model, requests, disputes, *, original=None):
    """Which held document the advocate's request to draft asks for, and for which of the matter's disputes (23d5). requests:
    asked_drafting's; disputes: [{"id", "name", "legal_questions"}], in the matter's order. {"template": the held template asked for,
    or None where none of them is; "disputes": the ids asked, in the matter's order - [] where the request names none}. Asked once
    more, told why, where the reading cannot be admitted; None where it still cannot. A failure of the model raises, for the caller
    to say so."""
    templates = {template["id"]: template for template in held()}
    ids = [dispute["id"] for dispute in disputes]
    discovery = original is not None
    choices = [*templates, "none", *(["not_requested"] if discovery else [])]
    fields = {"document": {"type": "string", "enum": choices}, "disputes": STRINGS}
    if discovery:
        fields["quote"] = REFERENCE["properties"]["quote"]
    schema = _object(fields)
    given = {"asked": requests, "disputes": disputes,
             "documents_we_hold": [{"id": template["id"], "title": template["title"], "rests_on": law_said(template)}
                                   for template in templates.values()],
             **({"original": original} if discovery else {})}
    asked = dict(given)
    for attempt in range(2):
        user = json.dumps(asked, ensure_ascii=False)
        receipt = model.structured(Prompt(system=ASKED, user=user, operation=ASKED_OPERATION,
                                          effort=reasoning.effort("draft_asked")),
                                   schema, Tier.ROUTINE, max_tokens=reasoning.room(model, Tier.ROUTINE, ASKED, user, json.dumps(schema)))
        data = canonical_schema_data(receipt.data, schema) if receipt.usable and receipt.data is not None else None
        words = [request["words"] for request in requests]
        why = _asked_refused(data, templates, ids, discovery=discovery)
        if why is None and discovery:
            quote = data.get("quote")
            if data["document"] == "not_requested":
                if quote is None and not data["disputes"]:
                    return {"requested": False}
                why = "No drafting request must have a null quote and no disputes."
            elif not isinstance(quote, str) or not quote.strip():
                why = "Select the advocate's exact latest-message instruction for this document."
            else:
                try:
                    selected = select({"source_id": original["latest"]["source_id"], "quote": quote},
                                      source_catalogue(original))
                except SchemaViolation:
                    why = "The selected instruction does not identify one exact passage in the latest message."
                else:
                    words = [selected["text"]]
        if why is None:
            chosen = templates.get(data["document"])
            selection = {"template": chosen, "disputes": [name for name in ids if name in data["disputes"]]}
            if chosen is not None and not all(forum_named(chosen, word) for word in words):
                selection["forum_needed"] = chosen["forum"][0]
            return selection
        if attempt == 0 and isinstance(model, TurnCalls):
            try:
                model.spend(ASKED_OPERATION, mismatch=why)
            except CorrectionUnavailable:
                return None
        asked = {**given, "your_last_answer": data, "why_it_cannot_be_taken": why}
    return None
