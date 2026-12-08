"""Code-owned rendering of the exact independently accepted response version."""
from __future__ import annotations

from copy import deepcopy
from datetime import date
import re

from nm.core_engine import answer_sections, calculation, checklist, copy_figures, limitation, research, response_authorities
from nm.core_engine import response_review, response_writer
from nm.core_engine.understanding import advocate_messages
from nm.shared.citation_contracts import case_short_names, statute_title
from nm.shared.model_port import USAGE_LIMIT_WORDS

LEGACY_CONTRACT = "core_response_rendering_v1"
#: Authority-bound rendering with each source under its stored title.
STORED_TITLE_CONTRACT = "core_response_rendering_v2"
#: v2 with statutes under their shown names (owner decisions, 10-11 Oct 2026).
SHOWN_NAME_CONTRACT = "core_response_rendering_v3"
#: v3 linking each source at the words that cite it, never a whole paragraph;
#: sources not cited by name follow the paragraph as markers (11 Oct 2026).
CITED_WORDS_CONTRACT = "core_response_rendering_v4"
#: v4 with a heading before each dispute's part when a reply answers more than one
#: dispute, in the understanding's own name for it (owner decision, 15 Oct 2026).
HEADINGS_CONTRACT = "core_response_rendering_v5"
#: v5 linking the shorter case names an answer writes ('Bachhaj Nahar v Nilima Mandal',
#: 'Hero Vinoth') to the judgment the paragraph used (owner decision, 15 Oct 2026).
SHORT_NAME_CONTRACT = "core_response_rendering_v6"
#: v6 also showing each page of a document the advocate sent that a paragraph cites,
#: under the document's name and page (owner decisions, 15 Oct 2026).
DOCUMENT_PAGES_CONTRACT = "core_response_rendering_v7"
#: v7 with a code-owned Working box for each time limit worked out (item 9, 15 Oct 2026).
WORKING_CONTRACT = "core_response_rendering_v8"
#: v8 with the date each limit's standing was worked out, so a reopened answer never
#: shows its days left or passed as if counted today (open items round, 16 Oct 2026).
AS_OF_CONTRACT = "core_response_rendering_v9"
#: v9 that may release an answer with sections held back (owner decision, 17 Oct 2026;
#: gate G-SECTION): what the review or the date check still found after the rewrites is
#: confined to sections, so those are left out and code says so in their place. Each
#: paragraph shown names its own draft paragraph.
HELD_CONTRACT = "core_response_rendering_v10"
#: v10 with each source linked at the words its use names and no markers after a
#: paragraph, and each dispute's summary opening the answer under "In short" (owner
#: decisions, 17 Oct 2026; writer v5).
WORDS_CONTRACT = "core_response_rendering_v11"
#: v11 listing after a paragraph each source it uses but does not link (18 Oct 2026, writer
#: v7, where a source is linked from the writer's own words only where it chose to).
LISTED_CONTRACT = "core_response_rendering_v12"
#: v12 that may also hold back a section code's own checks still refused after the
#: rewrites NM may make, named in the saved release record (owner, 18 Oct 2026: "withhold
#: only the failed part and pass the remaining part"); the answer is otherwise v12's.
SECTIONS_CONTRACT = "core_response_rendering_v13"
#: v13 laid out as the readability design shows it (owner, 18 Oct 2026: "exactly the way
#: your artifact has presented"): each dispute's time limits at the end of its own part (a
#: limit no part names after "In short", as before), and every question to the advocate
#: gathered at the end of the answer under "What I need from you".
LAID_OUT_CONTRACT = "core_response_rendering_v14"
#: v14 in which what the review still finds after the rewrites only in a dispute's checklist
#: does not hold the section back (owner, 18 Oct 2026: "withhold only the failed part and
#: pass the remaining part"; the fourth live run's consignment section was held for two
#: item statuses and an item left out): the items it names are left out, an omission that
#: names only the dispute's summary (how the review names an item its checklist leaves out)
#: is said beside the answer, and both are said in code's words.
CONFINED_CONTRACT = "core_response_rendering_v15"
#: v15 with each ask that opens a checklist item carried on its question or summary with the
#: item as the answer admitted it (writer v11; the readability design as the owner approved
#: it, 18 Oct 2026), a question that opens one listing no sources beneath it (the item shows
#: the law that requires it); "In short" holding the disputes' summaries alone (an opening part's
#: summary, which the writer is asked not to write, is shown where it was written as part of
#: the opening: the live run of 19 Oct 2026); and code's notices about a dispute's checklist
#: said at the end of that dispute's part, naming each item left out, not atop the answer.
CONTRACT = "core_response_rendering_v16"
#: v17 (owner decisions P25-P27, 19 Oct 2026; turn v6): an answer written dispute by dispute.
#: Atop it, any correction after the check across the sections that changed the advice, and
#: a notice where that check could not be made; then the overview (its summary shown as the
#: opening), "In short" with each section's summary, and the time limits no section names;
#: then each dispute's section, most urgent first, under its heading: an "Edited" label with
#: the original where the check across the sections corrected it, its paragraphs, its time
#: limits and code's notes on what was left out and why - or, where nothing of it survived,
#: the note code builds in its place; and every question to the advocate gathered at the end
#: under "What I need from you". Each paragraph names its section and its place in it.
BY_DISPUTE_CONTRACT = "core_response_rendering_v17"
#: v18 (owner decisions P39-P41 and P44, 24 Oct 2026; plan AN.6; writer v13, review v11): an
#: answer laid out as the advocate reads it. Atop it, code's notices as v17; then "In short": a
#: row for each dispute, most urgent first - its name, the writer's two row lines (what to do,
#: what to have ready) and by when as code worked it out, or why a dispute is not shown in full
#: or is still being written - and under the rows the overview's line on what to do first and
#: what ties the disputes together. Then each dispute's section under a heading of its name and
#: what to do: the basis, the advice (with any folded paragraph the review keeps shown), where,
#: "What could still go wrong", "Next steps", its time limits, code's notes and the warnings that
#: stay visible, and "More on this" folded last. Then the time limits no section names; "What I
#: need from you", each dispute's asked checklist items once and its questions that ask for no
#: item as written, then the advocate's choices under "Your call"; and last, folded, "How NM
#: checked this answer" with the independent check's remaining suggestions by part.
PRESENTED_CONTRACT = "core_response_rendering_v18"
#: v19 (plan AN.28, D2, 31 Oct 2026): v18 for sections whose failing pieces got a second look and were
#: then blocked one by one (writer v14, review v12): each note says, in a plain sentence, how many
#: statements were left out of a section and why, never repeating them.
REPAIRED_CONTRACT = "core_response_rendering_v19"
#: v20 (plan AN.35, D31-D32; piece 35c3b, 2 Nov 2026): v19 for sections written by writer v15, which writes no checklist. Beside each
#: dispute's section, before "More on this", what makes its case stronger (case_strength): what the law requires, element by
#: element, with how the papers stand on each, what to get and what the other side will rely on - or that it could not be set out;
#: and under "What I need from you", for each dispute, what to get from the client, then its questions as written.
CASED_CONTRACT = "core_response_rendering_v20"
#: The versions whose asks open the checklist items they ask for.
_ASKED = (CONTRACT,)
#: The versions in which what concerns only a dispute's checklist holds no section back.
_CONFINED = (CONFINED_CONTRACT, CONTRACT)
#: The versions laid out as the design shows them.
_LAID_OUT = (LAID_OUT_CONTRACT, *_CONFINED)
#: The versions that may name the sections code's own checks held back.
_SECTIONED = (SECTIONS_CONTRACT, *_LAID_OUT)
#: The versions that list after a paragraph each source it does not link.
_LISTED = (LISTED_CONTRACT, *_SECTIONED)
#: The versions that link each source at its own words and open with "In short".
_WORDED = (WORDS_CONTRACT, *_LISTED)
_HOLDS = (HELD_CONTRACT, *_WORDED)
_AS_OF = (AS_OF_CONTRACT, *_HOLDS)
_WORKING = (WORKING_CONTRACT, *_AS_OF)
_CITED = (CITED_WORDS_CONTRACT, HEADINGS_CONTRACT, SHORT_NAME_CONTRACT, DOCUMENT_PAGES_CONTRACT, *_WORKING)
_LEGAL = {"provision", "judgment"}
_ROLES = {"provision": "legislative_text", "court_disposition": "court_conclusion",
          "court_reasoning": "court_reasoning", "party_submission": "party_submission",
          "quoted_authority": "quoted_authority", "uncertain": "unclear"}
_ROLE_LABELS = {"original_account": "Original account", "opposing_account": "Opposing account",
    "contract": "Quoted contract terms", "provision": "Legislative text",
    "party_submission": "Party submission", "court_reasoning": "Court reasoning",
    "court_disposition": "Court disposition", "quoted_authority": "Quoted authority",
    "uncertain": "Unresolved source role", "supplied_document": "Document the advocate sent"}


def _statement(unit, use):
    treatment = use["treatment_source"]
    return {"assertion_statement": unit["text"],
        "assertion_role": _ROLES.get(use["role"], use["role"]),
        "source_role": use["role"], "support_excerpt": use["text"],
        "owner_label": use["speaker"], "owner_excerpt": "", "scope_excerpt": "",
        "source_treatment": use["treatment"].replace("_", " "),
        "treatment_excerpt": treatment["text"] if treatment else "", "reason": ""}


def _title(row, shown_names):
    """The reader's name for a source; statute words are never renamed."""
    if shown_names and row["kind"] == "provision":
        return statute_title(row["title"], row["source_identity"].get("act_id", ""))
    return row["title"]


def _sources(unit, catalogue, shown_names=False, documents=False):
    statements = {}
    labels = {}
    shown = _LEGAL | ({"document"} if documents else set())
    for use in unit["uses"]:
        identity = use["source_id"]
        if catalogue[identity]["kind"] in shown:
            statements.setdefault(identity, []).append(_statement(unit, use))
            labels.setdefault(identity, _ROLE_LABELS[use["role"]])
        treatment = use["treatment_source"]
        if treatment is not None and catalogue[treatment["source_id"]]["kind"] in _LEGAL:
            identity = treatment["source_id"]
            # The exact treatment is selected independently. Its statement role is
            # not inferred from proximity, parser metadata or a party's own label.
            statements.setdefault(identity, []).append({
                "assertion_statement": treatment["text"], "assertion_role": "unclear",
                "source_role": "treatment_support", "support_excerpt": treatment["text"],
                "owner_label": None, "owner_excerpt": "", "scope_excerpt": "",
                "source_treatment": "not applicable", "treatment_excerpt": "", "reason": ""})
            labels.setdefault(identity, "Passage selected for court treatment")

    rendered = []
    for identity, uses in statements.items():
        row = catalogue[identity]
        verification = deepcopy(uses[0])
        related = []
        for related_id, related_uses in statements.items():
            source = catalogue[related_id]
            source_title = _title(source, shown_names)
            for index, statement in enumerate(related_uses):
                if related_id == identity and index == 0:
                    continue
                related.append({**deepcopy(statement), "source_id": related_id,
                    "title": source_title, "locator": source["locator"],
                    "assertion_statement": " · ".join(filter(None, [source_title,
                        source["locator"]])) + ": " + statement["assertion_statement"]})
        verification["context_statements"] = related
        title = _title(row, shown_names)
        rendered.append({"brain": True, "id": identity, "digest": row["digest"],
            "kind": row["kind"], "label": title, "title": title,
            # This is a reader label, never an invented paragraph/section number.
            "locator": row["locator"] or "Saved passage", "text": row["text"],
            "qualification": labels[identity] + ".", "verification": verification})
        if "in_force" in row:
            # P21 (19 Oct 2026): the store's mark that India Code does not list the Act as in
            # force goes wherever the passage is shown.
            rendered[-1]["in_force"] = row["in_force"]
    return rendered


def _unique_span(text, phrase):
    if not phrase:
        return None
    start = text.find(phrase)
    if start < 0 or text.find(phrase, start + 1) >= 0:
        return None
    end = start + len(phrase)
    word = lambda char: char.isalnum() or char == "_"
    if (start and word(phrase[0]) and word(text[start - 1])
            or end < len(text) and word(phrase[-1]) and word(text[end])):
        return None
    return start, end


def _anchors(text, sources):
    owners = {}
    for index, source in enumerate(sources):
        title, locator = source["title"], source["locator"]
        phrases = {title, f"{title} {locator}", f"{title} · {locator}"}
        # Bare numbers cannot identify a cited passage rather than a date/amount.
        if locator and not locator.isdecimal() and locator != "Saved passage":
            phrases.add(locator)
        for phrase in phrases:
            if phrase:
                owners.setdefault(phrase, set()).add(index)
    candidates = []
    for phrase, indices in owners.items():
        span = _unique_span(text, phrase)
        if len(indices) == 1 and span is not None:
            candidates.append((span[0], span[1], phrase, next(iter(indices))))
    chosen, linked = [], set()
    for start, end, phrase, index in sorted(candidates, key=lambda c: (-(c[1] - c[0]), c[0], c[3])):
        if index in linked or any(start < prior[1] and end > prior[0] for prior in chosen):
            continue
        chosen.append((start, end, phrase, index))
        linked.add(index)
    if not chosen and sources:
        chosen = [(0, len(text), text, 0)]
    return [{"text": phrase, "source_id": sources[index]["id"], "source_index": index}
            for _, _, phrase, index in sorted(chosen)]


def _span(text, phrase):
    """The one place a phrase occurs, ignoring case, on word boundaries."""
    if not phrase or not phrase.strip():
        return None
    found = [m.span() for m in re.finditer(r"(?<![\w])" + re.escape(phrase) + r"(?![\w])", text, re.I)]
    return found[0] if len(found) == 1 else None


def _names(source):
    title = source["title"]
    names = {title}
    if title[:4].casefold() == "the ":
        names.add(title[4:])
    return {name for name in names if name.strip()}


# A sentence ends at terminal punctuation followed by space and a capital letter;
# "s. 170", "No. 5" and "Rs. 50,000" therefore stay inside their sentence.
_SENTENCE_END = re.compile(r"[.!?](?=\s+[A-Z(\"'“])")


def _sentence(text, start, end):
    begin = max((m.end() for m in _SENTENCE_END.finditer(text, 0, start)), default=0)
    after = _SENTENCE_END.search(text, end)
    return text[begin:after.start() + 1 if after else len(text)]


def _short_names(source):
    """v6: the shorter names an advocate writes for a used judgment (one owner:
    nm/shared/citation_contracts.py)."""
    return case_short_names(source["title"]) if source["kind"] == "judgment" else set()


def _worded(unit, sources, *, listed=False):
    """v11 (owner decisions, 17 Oct 2026): each shown source is linked at the words of the
    paragraph its use names, where they stand; no marker follows the paragraph. Where two
    sources name overlapping words the first keeps the link, and the reading pane opened
    from it offers the others. listed (v12): each shown source left without a link follows
    the paragraph as a marker, which the page folds under "Sources"."""
    index = {source["id"]: number for number, source in enumerate(sources)}
    candidates = sorted((use["words"]["start"], use["words"]["end"], index[use["source_id"]])
                        for use in unit["uses"] if use.get("words") and use["source_id"] in index)
    chosen, linked = [], set()
    for start, end, number in candidates:
        if number in linked or any(start < prior[1] and end > prior[0] for prior in chosen):
            continue
        chosen.append((start, end, number))
        linked.add(number)
    markers = [{"source_id": source["id"], "source_index": number} for number, source in enumerate(sources)
               if listed and number not in linked]
    return [{"text": unit["text"][start:end], "source_id": sources[number]["id"], "source_index": number,
             "start": start, "end": end} for start, end, number in chosen], markers


def _cited_words(text, sources, authority, *, short=False):
    """v4: link a source at the words that cite it and list the rest as markers.

    Words come from the authority checks (a case citation matched to one used
    judgment; a provision reference binding one used provision whose Act is
    named in the same sentence) and from a source's own name or locator found
    once, ignoring case. A name shared by several used sources, a bare number or
    the whole paragraph never becomes a link.
    """
    index = {source["id"]: number for number, source in enumerate(sources)}
    candidates = []
    for row in authority["case_associations"]:
        matched = {index[i] for i in row["matching_source_ids"] if i in index}
        if row["association"] == "matched" and len(matched) == 1:
            candidates.append((row["start"], row["end"], matched.pop(), 0))
    for row in authority["prose_provisions"]:
        matched = sorted(index[i] for i in row["candidate_source_ids"] if i in index)
        if row["key_match"] != "one_used_identity" or not matched:
            continue
        sentence = _sentence(text, row["start"], row["end"])
        if any(re.search(r"(?<![\w])" + re.escape(name) + r"(?![\w])", sentence, re.I)
               for name in _names(sources[matched[0]])):
            candidates.append((row["start"], row["end"], matched[0], 0))
    owners, proper = {}, set()
    for number, source in enumerate(sources):
        locator = source["locator"]
        phrases = set(_names(source))
        if short:
            names = _short_names(source)
            phrases |= names
            # A one-word party name links only where it is written as a name.
            proper |= {name.casefold() for name in names if len(name.split()) == 1}
        if locator and locator != "Saved passage":
            phrases |= {f"{name}{joint}{locator}" for name in _names(source) for joint in (" ", " · ")}
            if not locator.isdecimal():
                phrases.add(locator)
        for phrase in phrases:
            owners.setdefault(phrase.casefold(), (phrase, set()))[1].add(number)
    for phrase, numbers in owners.values():
        span = _span(text, phrase)
        if span is not None and phrase.casefold() in proper and not text[span[0]].isupper():
            span = None
        if len(numbers) == 1 and span is not None:
            candidates.append((span[0], span[1], next(iter(numbers)), 1))
    chosen, linked = [], set()
    for start, end, number, rank in sorted(candidates, key=lambda c: (c[3], -(c[1] - c[0]), c[0], c[2])):
        if (number in linked or (start, end) == (0, len(text))
                or any(start < prior[1] and end > prior[0] for prior in chosen)):
            continue
        chosen.append((start, end, number))
        linked.add(number)
    anchors = [{"text": text[start:end], "source_id": sources[number]["id"],
                "source_index": number, "start": start, "end": end}
               for start, end, number in sorted(chosen)]
    markers = [{"source_id": source["id"], "source_index": number}
               for number, source in enumerate(sources) if number not in linked]
    return anchors, markers


#: Shown elements that are not draft paragraphs: v5 headings, v8 Working boxes, v10 code's
#: notices about sections held back, and v17 code's notes on a section, the note standing in
#: a section's place and the label of a section edited after it was checked.
NOT_PARAGRAPHS = frozenset({"HEADING", "WORKING", "NOTICE", "HELD", "NEEDS", "NOTE", "FALLBACK", "EDITED",
                            "WAITING",
                            # v18: code's labels and rows, the items asked for and the checks folded.
                            "IN_SHORT", "ROW", "SUBHEAD", "NEED_GROUP", "NEED_ITEM", "YOUR_CALL", "CHECKED",
                            # Research v14 (plan AN.33, piece 33m): what the papers record, folded at the end.
                            "PAPERS",
                            # v20 (plan AN.35, piece 35c3b): what makes a dispute's case stronger, and what to get for it.
                            "CASE", "NEED_CASE",
                            # Plan AN.48 (D303): code's line that what to get for a dispute's case is on the matter board.
                            "NEED_BOARD"})
#: v14: the heading under which every question to the advocate is gathered.
NEEDS = "What I need from you"


def unit_index(elements, element):
    """The draft paragraph a rendered element shows. Headings (v5), Working boxes (v8,
    17 Oct 2026: they had been counted as paragraphs) and notices have no paragraph of
    their own; from v10 each paragraph names its own, as held sections are left out; from
    v17 its place in its own section's draft, which the paragraph names too."""
    if not 0 <= element < len(elements) or elements[element].get("kind") in NOT_PARAGRAPHS:
        raise IndexError("This rendered element shows no draft paragraph")
    if "unit" in elements[element]:
        return elements[element]["unit"]
    return element - sum(1 for item in elements[:element] if item.get("kind") in NOT_PARAGRAPHS)


#: What a held section was to cover when it answers no single dispute.
OPENING = "the opening and the points not tied to one dispute"
#: What the check found, in plain words, by its fixed category; {where} is the section or
#: the answer.
_FOUND = {"grounding": "a statement was not supported by the words it relies on",
          "attribution": "a statement was attributed to a judgment from a passage that is not the court's own reasoning",
          "quotation": "a quotation did not match its source word for word",
          "omission": "something {where} needed was missing",
          "framing": "{where} framed the matter in a way its sources do not support",
          "effect": "{where} claimed an outcome that was not established"}
_DATE_FOUND = ("a date was stated that is not in your messages or documents, the sources or the time "
               "limits code worked out")
#: The short IDs the models are shown, as words a reader can follow.
_SHORT_IDS = re.compile(r"\b(?:U|DOC|M|P|J|C|K)\d+\b")
_SHORT_WORDS = {"U": "a paragraph", "DOC": "a document page", "M": "a message", "P": "a provision", "J": "a judgment",
                "C": "a checklist item", "K": "an item on the matter's checklist"}


def checklist_findings(draft, review):
    """v15 (owner, 18 Oct 2026): what the review still finds that concerns only a dispute's
    checklist. A finding naming only checklist items leaves those items out; an omission
    naming only a dispute part's summary paragraph - how the review is told to name an item
    the checklist leaves out - is noted beside the answer. Returns the items left out and
    the omissions noted, by part, and every other finding."""
    if review["accepted"]:
        return {}, {}, []
    items = {item["id"]: index for index, part in enumerate(draft.get("checklists") or [])
             for item in part["items"]}
    summaries, start = {}, 0
    for index, part in enumerate(draft.get("parts") or []):
        for unit in draft["units"][start:start + part["units"]]:
            if unit["kind"] == "summary" and part["dispute_id"] is not None:
                summaries[unit["id"]] = index
        start += part["units"]
    left_out, noted, rest = {}, {}, []
    for finding in review["proposal"]["findings"]:
        ids = finding["unit_ids"]
        if ids and all(identity in items for identity in ids):
            for identity in ids:
                if identity not in left_out.setdefault(items[identity], []):
                    left_out[items[identity]].append(identity)
        elif finding["category"] == "omission" and len(ids) == 1 and ids[0] in summaries:
            noted.setdefault(summaries[ids[0]], []).append(finding)
        else:
            rest.append(finding)
    return left_out, noted, rest


def held_sections(draft, review, date_findings=(), *, confined=False):
    """G-SECTION (owner decision, 17 Oct 2026): the sections (one dispute's part each) of
    an answer that what the review or the date check still finds is confined to. [] when
    nothing is found; None when what is found is not confined - a finding that names no
    paragraph concerns the whole answer, an answer not written in sections has none to
    hold, and an answer that would keep no dispute's section has nothing to release.
    confined (v15): what concerns only a dispute's checklist holds nothing back."""
    findings = [*([] if review["accepted"] else checklist_findings(draft, review)[2] if confined
                  else review["proposal"]["findings"]), *date_findings]
    if not findings:
        return []
    parts = draft.get("parts") or []
    if not parts or any(not finding["unit_ids"] for finding in findings):
        return None
    affected = {identity for finding in findings for identity in finding["unit_ids"]}
    held = [index for index, ids in enumerate(response_writer.part_ids(draft)) if ids & affected]
    if all(part["dispute_id"] is None or index in held for index, part in enumerate(parts)):
        return None
    return held


#: What code's own checks found in a section they held back (v13), in plain words.
_CODE_FOUND = {"quotation": _FOUND["quotation"],
               "checks": "what was written did not pass NM's own checks of its form and sources"}


def _release(draft, review, held, layout=None, *, confined=False):
    """The saved release record checked against the review and the date findings it
    carries (the date check reads today's date, so its findings are kept, not redone).
    From v13 (layout given) it may also name, as "unwritten", the sections code's own
    checks held back: exactly the parts of the answer's layout the draft does not hold,
    in order (dispute None: the opening), each with what code found; and, as "trimmed", the
    sections shown without checklist items code's checks refused, in order, each with how
    many and what code found."""
    if held is None:
        return [], [], [], [], {}, {}
    known = {unit["id"] for unit in draft["units"]}.union(*response_writer.part_ids(draft))
    optional = (({"unwritten", "trimmed"} | ({"left_out", "noted"} if confined else set())) & set(held)
                if layout is not None and isinstance(held, dict) else set())
    if (not isinstance(held, dict) or set(held) != {"parts", "date_findings"} | optional
            or not isinstance(held["date_findings"], list) or any(
                not isinstance(f, dict) or f.get("category") != "grounding" or not f.get("unit_ids")
                or not set(f["unit_ids"]) <= known or not isinstance(f.get("mismatch"), str)
                for f in held["date_findings"])):
        raise ValueError("Unknown release record")
    unwritten, trimmed = held.get("unwritten", []), held.get("trimmed", [])
    shown = [part["dispute_id"] for part in draft.get("parts") or []]
    if layout is not None:
        missing = [part["dispute_id"] for part in layout if part["dispute_id"] not in shown]
        if ("unwritten" in held or missing) and (
                not isinstance(unwritten, list) or not unwritten or any(
                    not isinstance(entry, dict) or set(entry) != {"dispute_id", "found"}
                    or entry["found"] not in _CODE_FOUND for entry in unwritten)
                or [entry["dispute_id"] for entry in unwritten] != missing
                or not any(identity is not None for identity in shown)):
            raise ValueError("Unknown release record")
        if "trimmed" in held and (
                not isinstance(trimmed, list) or not trimmed or any(
                    not isinstance(entry, dict) or set(entry) != {"dispute_id", "items", "found"}
                    or entry["dispute_id"] is None or entry["dispute_id"] not in shown
                    or type(entry["items"]) is not int or entry["items"] < 1 or entry["found"] not in _CODE_FOUND
                    for entry in trimmed)
                or [entry["dispute_id"] for entry in trimmed]
                != [identity for identity in shown if identity in {entry["dispute_id"] for entry in trimmed}]):
            raise ValueError("Unknown release record")
    expected = held_sections(draft, review, held["date_findings"], confined=confined)
    left_out, noted = {}, {}
    if confined:
        # v15: the items left out and the omissions noted are exactly what the review still
        # found only in the checklists of the sections shown.
        found_out, found_noted, _ = checklist_findings(draft, review)
        shown_parts = draft.get("parts") or []
        left_out = {index: ids for index, ids in found_out.items() if expected is not None and index not in expected}
        noted = {index: rows for index, rows in found_noted.items() if expected is not None and index not in expected}
        record = ([{"dispute_id": shown_parts[index]["dispute_id"], "items": ids} for index, ids in sorted(left_out.items())],
                  [shown_parts[index]["dispute_id"] for index in sorted(noted)])
        if (held.get("left_out", []), held.get("noted", [])) != record or ("left_out" in held and not left_out) or (
                "noted" in held and not noted):
            raise ValueError("Unknown release record")
    if expected is None or expected != held["parts"] or not (expected or unwritten or trimmed or left_out or noted):
        raise ValueError("Held sections differ from what the checks found")
    return held["parts"], held["date_findings"], unwritten, trimmed, left_out, noted


def _dispute_names(research_record):
    """The understanding's own name for each dispute, by its id."""
    names = {}
    if research_record.get("contract") in research.QUESTION_PLANS:
        for dispute in research_record["plan"]["proposal"]["understanding"]["disputes"]:
            names.setdefault(dispute["id"], dispute["name"])
    return names


def _part_names(research_record, draft):
    """Each section's name: the understanding's own name for its dispute, or OPENING."""
    names = _dispute_names(research_record)
    return [OPENING if part["dispute_id"] is None else names.get(part["dispute_id"], "") or "this dispute"
            for part in draft.get("parts") or []]


def _notice(kind, text, **extra):
    return {"kind": kind, "text": text, "source": None, "sources": [], "refs": [], "inline_citations": [],
            "citation_markers": [], "disclosure": True, **extra}


def found_words(findings, date_findings=(), *, where="the section"):
    """What the check found, in plain words (owner decision, 17 Oct 2026). Nothing that
    failed is shown: an omission says what is missing, so the check's own explanation
    follows it (short IDs shown as words); every other finding concerns words that were
    wrong, so only its category is said, in code's words; a date found nowhere likewise."""
    found = [_FOUND.get(f["category"], f["category"]).format(where=where)
             + (": " + _SHORT_IDS.sub(lambda m: _SHORT_WORDS[m.group().rstrip("0123456789")], f["mismatch"].strip())
                if f["category"] == "omission" else "")
             for f in findings]
    if date_findings:
        found.append(_DATE_FOUND)
    return " ".join(item if item.endswith(".") else item + "." for item in
                    (item[0].upper() + item[1:] for item in dict.fromkeys(found)))


def _held_notice(index, name, draft, findings, date_findings):
    """In a held section's place: what it was to cover and what the check found."""
    ids = response_writer.part_ids(draft)[index]
    said = found_words([f for f in findings if set(f["unit_ids"]) & ids],
                       [f for f in date_findings if set(f["unit_ids"]) & ids])
    return _notice("HELD", f"Held back: {name}. After the rewrites NM may make, the independent check still "
                   f"found a problem in this section, so it is not shown. What the check found: {said}",
                   held={"part": index, "section": name,
                         "retry": f"Please try the held-back section on {name} again."})


def _headings(research_record, draft, also=()):
    """Where each dispute's part begins, with the understanding's name for that dispute;
    none when the reply answers one dispute or was written whole. An opening part (no
    dispute) has no heading. also: the disputes of sections held back by code's checks,
    which the answer still covers (v13)."""
    parts = draft.get("parts") or []
    if len(({part["dispute_id"] for part in parts} | set(also)) - {None}) < 2:
        return {}
    names = {}
    if research_record.get("contract") in research.QUESTION_PLANS:
        for dispute in research_record["plan"]["proposal"]["understanding"]["disputes"]:
            names.setdefault(dispute["id"], dispute["name"])
    headings, start = {}, 0
    for part in parts:
        if part["dispute_id"] is None:
            start += part["units"]
            continue
        if part["dispute_id"] not in names or not names[part["dispute_id"]].strip():
            raise ValueError("A part of the reply names no dispute of its research")
        if part["dispute_id"] not in headings.values():
            headings[start] = part["dispute_id"]
        start += part["units"]
    return {position: names[identity] for position, identity in headings.items()}


_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
#: "taken" (time-limit step v7, P36): the facts say the step was taken but not when, so whether
#: it was in time is not known and no days are counted.
_RESULTS = {"early": "Early", "in_time": "In time", "late": "Late", "open": "Open", "expired": "Passed",
            "taken": "Taken; its date not given, so whether in time is not known", "conditional": "Conditional"}
_DAYS = {"early": "Days before the earliest day", "in_time": "Days to spare", "late": "Days late",
         "open": "Days left", "expired": "Days since the last day"}
_COURT_CLOSED = "Limitation Act s.4 not applied: the court calendar is not held"


def _date(iso):
    """'14 September 2026 (Monday)', the same everywhere it is shown."""
    day = date.fromisoformat(iso)
    return f"{day.day} {_MONTHS[day.month - 1]} {day.year} ({_WEEKDAYS[day.weekday()]})"


def _result(standing):
    """The result in words. D342 (calculation v9): a step taken on or before a later paper's date, whether in time not
    known, says by when it had been taken."""
    if standing["state"] == "taken" and standing.get("on_or_before"):
        return f"Taken on or before {_date(standing['on_or_before'])}; whether in time is not known"
    return _RESULTS[standing["state"]]


def _days_label(standing):
    """The days' label; D342 (calculation v9): counted from a later paper's date, they are the least there can be."""
    label = _DAYS.get(standing["state"])
    return f"{label}, at least" if label and standing.get("on_or_before") else label


def _last_day_label(standing):
    return "Calculated last day" if standing["state"] == "conditional" else "Last day"


def limit_rows(entry):
    """A dispute's time limit on the board (18 Oct 2026), in the Working box's own labelled
    rows: its last day and where it stands as of the day it was worked out, or why it was
    not assessed."""
    if "not_assessed" in entry:
        return [["Not assessed", entry["not_assessed"]]]
    standing = entry["standing"]
    rows = [[_last_day_label(standing), _date(entry["last_day"])]]
    if entry.get("as_of"):
        rows.append(["As of", _date(entry["as_of"])])
    rows.append(["Result", _result(standing)])
    if standing["state"] == "conditional":
        rows.append(["Condition", standing["condition"]])
    return rows + ([[_days_label(standing), str(standing["days"])]] if standing["days"] is not None else [])


def _shown(working, earlier, as_of=None):
    """A Working box's labelled rows and lists: fixed labels over saved values, no
    sentences (owner, 15 Oct 2026). The screen and the research note both show these."""
    if "not_assessed" in working:
        return [["Not assessed", working["not_assessed"]]], []
    rows, start = [], working["runs_from"]

    def row(label, value):
        if value not in (None, ""):
            rows.append([label, str(value)])

    row("Provision", f"{working['provision']}, {working['act']}")
    row("Period", f"“{working['period']}”")
    if working["words"] and working["words"] != working["period"]:
        row("The Act’s words", f"“{working['words']}”")
    other = working.get("other_period")
    if other and other.get("words"):
        # D340 (plan AN.79): the rest of the Act's clause, where it makes this the earlier or later of two periods.
        row("The Act goes on", f"“…{other['words']}”")
    row("Runs from", _date(start["date"]))
    if start.get("after"):
        row("Starts the day after", earlier.get(start["after"], start["after"]))
    row("Event", start.get("event"))
    if start.get("quote"):
        row("Whose words", f"“{start['quote']}”")
    agreed = start.get("agreed")
    if agreed:
        # P34 (21 Oct 2026): the event is the end of a period the facts set, counted by code.
        row("Period the facts set", f"“{agreed['period_words']}”")
        row("Whose words for the period", f"“{agreed['period']['quote']}”")
        row("Counted from", _date(agreed["runs_from"]["date"]))
        row("Whose words for that date", f"“{agreed['runs_from']['quote']}”")
    row("Counting starts after", _date(working["counting_starts_after"]))
    row("Period ends", _date(working["period_end"]))
    for copy in working["copies"]:
        row("Copy applied for / ready", f"{_date(copy['applied'])} / {_date(copy['ready'])}")
    if working["copy_days"]:
        row("Copy time left out (days)", working["copy_days"])
    standing = working["standing"]
    row(_last_day_label(standing), _date(working["last_day"]))
    if working["earliest_day"]:
        row("Earliest day", _date(working["earliest_day"]))
    taken = working["step_taken"]
    if taken and taken.get("counted", True):
        # D342 (calculation v9): dated by a later paper, it was taken on or before that day.
        row("Taken on or before" if taken.get("on_or_before") else "Taken on",
            _date(taken["date"]) if taken["date"] else "Not given")
        row("Whose words", f"“{taken['quote']}”")
    elif taken:
        # D335 (calculation v8): what was done may fall short of the step the Act requires, so the limit is counted as
        # still to be taken; what was done stays beside it.
        row("Done, not counted as the step", taken.get("what") or "Not named")
        row("Done on or before" if taken.get("on_or_before") else "Done on",
            _date(taken["date"]) if taken["date"] else "Not given")
        row("Whose words", f"“{taken['quote']}”")
        row("Why it may not count", taken.get("falls_short"))
    if as_of:
        row("As of", _date(as_of))
    row("Result", _result(standing))
    if standing["state"] == "conditional":
        row("Condition", standing["condition"])
    if standing["days"] is not None:
        row(_days_label(standing), standing["days"])
    row("Court closed on the last day", _COURT_CLOSED)
    lists = [[title, list(items)] for title, items in (
        ("Owner’s ruling applied", working["owner_rulings"]),
        ("Another period the Act names (not counted)", [other["said"]] if other else []),
        ("Assumed", working["assumptions"]),
        ("Still needed", working["missing"]), ("May extend time (not counted)", working["may_extend"])) if items]
    return rows, lists


def _working(record, *, as_of=False):
    """One code-owned Working box per time limit: code's arithmetic as data and as
    labelled rows; the answer's own words explain it. From v9 each says the date its
    standing was worked out."""
    boxes, earlier = [], {entry["id"]: entry["what"] for entry in record["calculations"]}
    for entry in record["calculations"]:
        provision, worked = entry["provision"], entry["working"]
        working = {"what": entry["what"], "provision": entry["provision_name"], "act": provision["act"],
                   "period": provision["period_words"], "words": provision.get("words") or provision.get("from"),
                   **({"other_period": deepcopy(provision["other_period"])} if provision.get("other_period") else {}),
                   "runs_from": deepcopy(entry["start"]), "copies": deepcopy(entry["copies"]),
                   "step_taken": deepcopy(entry["done"]), "earliest_day": entry["earliest"],
                   "counting_starts_after": worked["start"], "period_end": worked["period_end"],
                   "copy_days": worked["copy_days"], "last_day": worked["last_day"],
                   "owner_rulings": [limitation.RULINGS[r] for r in worked["rulings"]],
                   "standing": deepcopy(entry["standing"]),
                   "assumptions": list(entry["assumptions"]), "missing": list(entry["missing"]),
                   "may_extend": list(entry["may_extend"])}
        boxes.append({"kind": "WORKING", "text": entry["what"], "source": None, "sources": [],
                      "refs": [], "inline_citations": [], "citation_markers": [], "working": working})
    for item in record["not_assessed"]:
        boxes.append({"kind": "WORKING", "text": item["what"], "source": None,
                      "sources": [], "refs": [], "inline_citations": [], "citation_markers": [],
                      "working": {"what": item["what"], "not_assessed": item["why"]}})
    for box in boxes:
        box["working"]["rows"], box["working"]["lists"] = _shown(
            box["working"], earlier, record.get("today") if as_of else None)
    return boxes


def _laid_out(elements, ends, draft, held_parts, time_limits, closing=None):
    """v14, as the readability design shows an answer (owner, 18 Oct 2026): each dispute's
    time limits close its own part, by the IDs its part names (T1, T2...: the worked-out
    limits, then those not assessed, in code's order); a limit no part shown names follows
    "In short", as before; and every question to the advocate is gathered, in order, at the
    end of the answer under "What I need from you" - from each part that shows something
    else of its own, so that no part is left a bare heading. Nothing is dropped or reworded.
    closing (v16): code's notices about a dispute's checklist, by part, said after its time
    limits."""
    out = list(elements)
    ranges, start = [], 0
    for part in draft.get("parts") or []:
        ranges.append(range(start, start + part["units"]))
        start += part["units"]

    def part_of(element):
        return next((index for index, units in enumerate(ranges) if element.get("unit") in units), None)
    claimed, placed, closing = {}, set(), closing or {}
    if time_limits is not None:
        boxes = _working(time_limits, as_of=True)
        for index, part in enumerate(draft.get("checklists") or []):
            if index in held_parts or index not in ends:
                continue
            for name in part.get("time_limit_ids") or []:
                number = int(name[1:]) if name[:1] == "T" and name[1:].isdigit() else 0
                if 1 <= number <= len(boxes) and number not in placed:
                    placed.add(number)
                    claimed.setdefault(index, []).append(boxes[number - 1])
    ending = {index: claimed.get(index, []) + closing.get(index, []) for index in {*claimed, *closing} if index in ends}
    for index in sorted(ending, key=lambda index: ends[index], reverse=True):
        out[ends[index]:ends[index]] = ending[index]
    out[0:0] = [notice for index, notices in sorted(closing.items()) if index not in ends for notice in notices]
    if time_limits is not None:
        rest = [box for number, box in enumerate(boxes, 1) if number not in placed]
        summaries = [i for i, element in enumerate(out) if element["kind"] == "SUMMARY"]
        first = summaries[-1] if summaries else next(
            (i for i, element in enumerate(out) if element["kind"] not in NOT_PARAGRAPHS), 0)
        out[first + 1:first + 1] = rest
    shown = {part_of(element) for element in out
             if element["kind"] not in NOT_PARAGRAPHS and element["kind"] not in ("QUESTION", "SUMMARY")}
    asks = [element for element in out if element["kind"] == "QUESTION" and part_of(element) in shown - {None}]
    if asks:
        out = [element for element in out if not any(element is ask for ask in asks)]
        out.append({"kind": "NEEDS", "text": NEEDS, "source": None, "sources": [], "refs": [],
                    "inline_citations": [], "citation_markers": []})
        out.extend(asks)
    return out


def render(context, research_record, sources, draft, review, execution=None, *,
           authority_evidence=None, contract=CONTRACT, time_limits=None, held=None):
    """No new prose; the declared version owns its exact reviewed dependencies. From v10,
    held (the saved release record) leaves out the sections G-SECTION holds back."""
    if contract not in {LEGACY_CONTRACT, STORED_TITLE_CONTRACT, SHOWN_NAME_CONTRACT, *_CITED}:
        raise ValueError("Unknown response rendering contract")
    checked_draft = response_writer.validate(draft, context, sources)
    if contract == LEGACY_CONTRACT:
        if authority_evidence is not None or review.get("contract") != response_review.LEGACY_CONTRACT:
            raise ValueError("Legacy rendering requires its original review without authority enrichment")
        checked_review = response_review.validate(review, context, research_record,
            sources, checked_draft, execution=execution)
    else:
        if authority_evidence is None or review.get("contract") not in {
                response_review.AUTHORITY_CONTRACT, response_review.ALIAS_CONTRACT,
                response_review.RESPECTED_CONTRACT, response_review.PARTS_CONTRACT,
                response_review.CHECKLIST_CONTRACT, response_review.ROWS_CONTRACT, response_review.CONTRACT}:
            raise ValueError("Current rendering requires an authority-bound current review")
        checked_authorities = response_authorities.validate(authority_evidence, context,
            research_record, sources, checked_draft)
        # v13: the review was told the sections code's checks held back; the release
        # record that names them is checked in full below.
        unwritten_ids = ([entry.get("dispute_id") for entry in held["unwritten"] if isinstance(entry, dict)]
                         if contract in _SECTIONED and isinstance(held, dict)
                         and isinstance(held.get("unwritten"), list) else [])
        shortened = ([[entry.get("dispute_id"), entry.get("items")] for entry in held["trimmed"]
                      if isinstance(entry, dict)]
                     if contract in _SECTIONED and isinstance(held, dict) and isinstance(held.get("trimmed"), list)
                     else [])
        checked_review = response_review.validate(review, context, research_record,
            sources, checked_draft, execution=execution, authority_evidence=checked_authorities,
            time_limits=calculation.for_answer(time_limits) if time_limits is not None else None,
            held_back=unwritten_ids or None, shortened=shortened or None)
    if contract == WORDS_CONTRACT and checked_draft["contract"] not in response_writer.WORDED:
        # Otherwise every source would be shown unlinked, with nothing to say so.
        raise ValueError("A v11 rendering links each source at the words its use names, "
                         "which only a writer v5 or v6 draft gives")
    if contract in _LISTED and checked_draft["contract"] not in response_writer.LINKED:
        raise ValueError("A v12 rendering lists the sources a paragraph does not link, as a writer v7 or later "
                         "draft leaves them")
    if held is not None and contract not in _HOLDS:
        raise ValueError("Only a v10 or later rendering may hold sections back")
    if contract in _LAID_OUT and checked_draft["contract"] not in response_writer.LINKED:
        raise ValueError("A v14 rendering places each dispute's time limits by the IDs its part names, as a "
                         "writer v7 or later draft gives them")
    layout = response_writer.parts(research_record) if contract in _SECTIONED else None
    held_parts, date_findings, unwritten, trimmed, left_out, noted = _release(
        checked_draft, checked_review, held, layout, confined=contract in _CONFINED)
    if not checked_review["accepted"] and not held_parts and not (left_out or noted):
        raise ValueError("A response without accepted independent review cannot be rendered")
    authorities = ({row["unit_id"]: row for row in checked_authorities["units"]}
                   if contract in _CITED else {})
    headings = (_headings(research_record, checked_draft, also=[entry["dispute_id"] for entry in unwritten])
                if contract in (HEADINGS_CONTRACT, SHORT_NAME_CONTRACT, DOCUMENT_PAGES_CONTRACT, *_WORKING) else {})
    held_at, held_units, start = {}, set(), 0
    for index, part in enumerate(checked_draft.get("parts") or []):
        if index in held_parts:
            held_at[start] = index
            held_units.update(range(start, start + part["units"]))
        start += part["units"]
    names = _part_names(research_record, checked_draft) if held_parts else []
    findings = [] if checked_review["accepted"] else checked_review["proposal"]["findings"]
    # v13: each section code's checks held back goes where it stands in the answer's
    # layout, before the first section shown that follows it (or at the end).
    unwritten_at, disputes = {}, (_dispute_names(research_record) if unwritten or trimmed or left_out or noted else {})
    if unwritten:
        order = {part["dispute_id"]: index for index, part in enumerate(layout)}
        starts, start = [], 0
        for part in checked_draft["parts"]:
            starts.append((order[part["dispute_id"]], start))
            start += part["units"]
        for entry in unwritten:
            at = next((position for index, position in starts if index > order[entry["dispute_id"]]),
                      len(checked_draft["units"]))
            unwritten_at.setdefault(at, []).append(entry)

    def unwritten_notices(entries):
        out = []
        for entry in entries:
            name = OPENING if entry["dispute_id"] is None else disputes.get(entry["dispute_id"]) or "this dispute"
            if headings and entry["dispute_id"] is not None:
                out.append({"kind": "HEADING", "text": name, "source": None, "sources": [], "refs": [],
                            "inline_citations": [], "citation_markers": []})
            said = _CODE_FOUND[entry["found"]]
            out.append(_notice("HELD", f"Held back: {name}. After the rewrites NM may make, NM's own checks still "
                               f"found a problem in this section, so it is not shown. What the checks found: "
                               f"{said[0].upper()}{said[1:]}.",
                               held={"part": None, "section": name,
                                     "retry": f"Please try the held-back section on {name} again."}))
        return out

    elements = []
    held_count = len(held_parts) + len(unwritten)
    if held_count:
        many = held_count > 1
        found_by = ("the independent check still found" if not unwritten else "a check still found")
        elements.append(_notice("NOTICE", f"This answer is incomplete: {held_count} of its "
            f"{len(checked_draft['parts']) + len(unwritten)} sections {'are' if many else 'is'} held back below, "
            f"because {found_by} a problem in {'them' if many else 'it'} after the rewrites NM may "
            "make. The sections shown were checked by the independent review."))
    # v16: code's notices about a dispute's checklist close that dispute's part, by its index.
    closing = {}

    def say(index, text):
        if contract in _ASKED:
            closing.setdefault(index, []).append(_notice("NOTICE", text))
        else:
            elements.append(_notice("NOTICE", text))
    needs = {item["id"]: item["need"] for part in checked_draft.get("checklists") or [] for item in part["items"]}
    for index, ids in sorted(left_out.items()):
        # v15: the checklist items the review still found wrong after the rewrites; from v16
        # each named by what it needed.
        name = disputes.get(checked_draft["parts"][index]["dispute_id"]) or "this dispute"
        said = found_words([finding for finding in checked_review["proposal"]["findings"]
                            if set(finding["unit_ids"]) <= set(ids)], where="the item").rstrip(".")
        many = len(ids) > 1
        if contract in _ASKED:
            named = "; ".join(f"“{needs[identity]}”" for identity in ids)
            say(index, f"Left out of the checklist for {name}: {named}, because the independent check still found "
                f"a problem in {'them' if many else 'it'} after the rewrites NM may make: {said[0].lower()}{said[1:]}. "
                "The rest of this section is shown, checked by the independent review.")
            continue
        say(index, f"Left out of the checklist for {name}: {len(ids)} "
            f"{'items' if many else 'item'}, because the independent check still found a problem in "
            f"{'them' if many else 'it'} after the rewrites NM may make: {said[0].lower()}{said[1:]}. The rest of that "
            "section is shown, checked by the independent review.")
    for index, rows in sorted(noted.items()):
        # v15: what the review found the checklist leaves out, in its own explanation.
        name = disputes.get(checked_draft["parts"][index]["dispute_id"]) or "this dispute"
        for finding in rows:
            said = _SHORT_IDS.sub(lambda m: _SHORT_WORDS[m.group().rstrip("0123456789")], finding["mismatch"].strip())
            say(index, f"The independent check found that the checklist for {name} may leave something out: {said}")
    for entry in trimmed:
        # v13: what a section shown goes without (owner, 18 Oct 2026).
        name, said, many = disputes.get(entry["dispute_id"]) or "this dispute", _CODE_FOUND[entry["found"]],             entry["items"] > 1
        say(next(index for index, part in enumerate(checked_draft["parts"]) if part["dispute_id"] == entry["dispute_id"]),
            f"Left out of the checklist for {name}: {entry['items']} "
            f"{'items' if many else 'item'}, because NM's own checks still found a problem in {'them' if many else 'it'} "
            f"after the rewrites NM may make: {said}. The rest of that section is shown, checked by the independent "
            "review.")
    # v16: the paragraphs of the disputes' parts, and each ask that opens an item of one -
    # with the item as this answer admitted it - unless the item was left out.
    in_disputes, asks, start = set(), {}, 0
    for part in checked_draft.get("parts") or []:
        if part["dispute_id"] is not None:
            in_disputes.update(range(start, start + part["units"]))
        start += part["units"]
    if contract in _ASKED and checked_draft["contract"] in response_writer.ASKED:
        called, left = _dispute_names(research_record), {identity for ids in left_out.values() for identity in ids}
        for index, part in enumerate(checked_draft["checklists"]):
            identity = checked_draft["parts"][index]["dispute_id"]
            for item in part["items"]:
                if index in held_parts or item["id"] in left or not item["asked"]:
                    continue
                kept = checklist.kept(item, context, sources)
                for ask in item["asked"]:
                    asks.setdefault(ask["unit_id"], []).append({
                        "start": ask["start"], "end": ask["end"], "text": ask["text"],
                        "dispute": {"id": identity, "name": called.get(identity) or "this dispute"},
                        "item": deepcopy(kept)})

    def paragraph(position, unit):
        legal_sources = _sources(unit, sources, shown_names=contract in {SHOWN_NAME_CONTRACT, *_CITED},
                                 documents=contract in (DOCUMENT_PAGES_CONTRACT, *_WORKING))
        kind = unit["kind"].upper()
        if contract in _ASKED and kind == "SUMMARY" and position not in in_disputes:
            kind = "OPENING"  # v16: an opening part's summary is part of the opening
        element = {"kind": kind, "text": unit["text"],
            "source": deepcopy(legal_sources[0]) if legal_sources else None,
            "sources": legal_sources,
            "refs": list(dict.fromkeys(source["locator"] for source in legal_sources))}
        if contract in _WORDED:
            element["inline_citations"], element["citation_markers"] = _worded(
                unit, legal_sources, listed=contract in _LISTED)
        elif contract in _CITED:
            element["inline_citations"], element["citation_markers"] = _cited_words(
                unit["text"], legal_sources, authorities[unit["id"]],
                short=contract in (SHORT_NAME_CONTRACT, DOCUMENT_PAGES_CONTRACT, *_WORKING))
        else:
            element["inline_citations"] = _anchors(unit["text"], legal_sources)
        if contract in _HOLDS:
            element["unit"] = position
        if contract in _ASKED and kind in ("QUESTION", "SUMMARY"):
            element["asks"] = sorted(asks.get(unit["id"], []), key=lambda ask: ask["start"])
            if kind == "QUESTION" and element["asks"]:
                # An ask lists no sources beneath it, as the design's "What I need from you"
                # shows: the item it opens shows the law that requires it.
                element["citation_markers"] = []
        return element

    # v11: each dispute's summary, in order, under "In short": after the answer's opening
    # and before the first dispute's part. A reply with no dispute part keeps any summary
    # where it was written.
    lift_at, start = None, 0
    for part in checked_draft.get("parts") or []:
        if part["dispute_id"] is not None:
            lift_at = start
            break
        start += part["units"]
    lifted = [position for position, unit in enumerate(checked_draft["units"])
              if contract in _WORDED and lift_at is not None and unit["kind"] == "summary"
              and position not in held_units and (contract not in _ASKED or position in in_disputes)]
    # v14: where each part's elements end, so its time limits can close it.
    begins, start = {}, 0
    for index, part in enumerate(checked_draft.get("parts") or []):
        begins[start] = index
        start += part["units"]
    ends, current = {}, None
    for position, unit in enumerate(checked_draft["units"]):
        if position in begins:
            if current is not None:
                ends[current] = len(elements)
            current = begins[position]
        here = unwritten_at.get(position, [])
        # A held opening comes first; "In short" then opens the disputes.
        elements.extend(unwritten_notices([entry for entry in here if entry["dispute_id"] is None]))
        if position == lift_at:
            elements.extend(paragraph(lifted_at, checked_draft["units"][lifted_at]) for lifted_at in lifted)
        elements.extend(unwritten_notices([entry for entry in here if entry["dispute_id"] is not None]))
        if position in headings:
            elements.append({"kind": "HEADING", "text": headings[position], "source": None, "sources": [],
                             "refs": [], "inline_citations": [], "citation_markers": []})
        if position in held_at:
            elements.append(_held_notice(held_at[position], names[held_at[position]], checked_draft,
                                         findings, date_findings))
        if position in held_units or position in lifted:
            continue
        elements.append(paragraph(position, unit))
    if current is not None:
        ends[current] = len(elements)
    elements.extend(unwritten_notices(unwritten_at.get(len(checked_draft["units"]), [])))
    if contract in _LAID_OUT:
        elements = _laid_out(elements, ends, checked_draft, held_parts, time_limits, closing)
    if held_count:
        many = held_count > 1
        elements.append(_notice("NOTICE", f"Shall I try the held-back {'sections' if many else 'section'} again, "
            f"or continue without {'them' if many else 'it'}? If {'they' if many else 'it'} may need a fact, a "
            "document or a narrower question, tell me and I will use it."))
    if contract in _WORKING and time_limits is not None and contract not in _LAID_OUT:
        # The Working boxes follow the answer's opening paragraph; from v11, "In short".
        summaries = [i for i, element in enumerate(elements) if element["kind"] == "SUMMARY"]
        first = summaries[-1] if contract in _WORDED and summaries else next(
            (i for i, element in enumerate(elements) if element["kind"] not in NOT_PARAGRAPHS), 0)
        elements[first + 1:first + 1] = _working(time_limits, as_of=contract in _AS_OF)
    return elements


# --- v17: an answer written dispute by dispute (owner decisions P25-P27, 19 Oct 2026) ----

#: The short IDs the models are shown, as words a reader can follow (v17: time limits too).
_V17_SHORT_IDS = re.compile(r"\b(?:U|DOC|M|P|J|C|K|T)\d+\b")
_V17_SHORT_WORDS = {**_SHORT_WORDS, "T": "a time limit"}
#: Why a section or the overview is not shown as written, in plain words.
_UNSHOWN = {"checks": "what NM wrote for it did not pass NM's own checks of its form and sources, after the "
                      "rewrites NM may make",
            "review": "its independent check could not be completed",
            "found": "after the rewrites NM may make, the checks still found problems in it that leaving statements "
                     "out could not settle",
            "service": "the AI service did not respond",
            # P51: the owner's words for an account with no credit left, said where a lost step is explained.
            "usage": USAGE_LIMIT_WORDS,
            "capacity": "it was longer than NM can check in one go",
            "interrupted": "NM stopped before finishing it"}
#: Why the check across the sections could not be made.
_UNCROSSED = {"review": "the check could not be completed", "service": "the AI service did not respond",
              "usage": USAGE_LIMIT_WORDS,
              "capacity": "the sections together were longer than NM can check in one go",
              "interrupted": "NM stopped before it was made"}
#: Atop an answer that stopped before it was finished (owner decision P27).
_INTERRUPTED = ("NM stopped before finishing this answer. What is shown below was each checked before it was "
                "shown; ask again to have the rest finished.")
#: How much of a held passage's own words a note code builds shows.
_NOTE_WORDS = 500


def _plainly(text):
    """A check's own words for the advocate, ending a sentence: the short IDs the models
    are shown, as words."""
    said = _V17_SHORT_IDS.sub(lambda m: _V17_SHORT_WORDS[m.group().rstrip("0123456789")], text.strip())
    return said if said.endswith((".", "?", "!", "”", '"')) else said + "."


def _shown_paragraph(unit, position, section, sources, asks, *, kind=None):
    """One paragraph of a section or the overview, shown as v16 shows a paragraph, naming its
    section (its part of the answer's layout, or the overview) and its place in that draft."""
    legal = _sources(unit, sources, shown_names=True, documents=True)
    kind = kind or unit["kind"].upper()
    element = {"kind": kind, "text": unit["text"], "source": deepcopy(legal[0]) if legal else None,
               "sources": legal, "refs": list(dict.fromkeys(source["locator"] for source in legal))}
    element["inline_citations"], element["citation_markers"] = _worded(unit, legal, listed=True)
    element["section"], element["unit"] = section, position
    # v18: an ask stands in a question (ASK) or the row's line on what to have ready.
    if kind in ("QUESTION", "SUMMARY", "ASK", "ROW_READY"):
        element["asks"] = sorted(asks.get(unit["id"], []), key=lambda ask: ask["start"])
        if kind in ("QUESTION", "ASK") and element["asks"]:
            # An ask lists no sources beneath it: the item it opens shows its law.
            element["citation_markers"] = []
    return element


def _given_words(words, context, version=research.EXACT_FINDER):
    """Whether a fact's quoted words are the advocate's own or a document's, as the board
    finds them (the one finder, research.Pages; plan AN.27, P3): only such words stand in a
    note code builds. version: the finder the research record was made under (research v14:
    the tolerant one; plan AN.33, piece 33m)."""
    pieces = research.fact_pieces(words)
    advocate = research._bare(" ".join(row["text"] for row in advocate_messages(context)))
    pages = research.Pages.of_context(context, version)
    return bool(pieces) and all(piece in advocate or pages.holding(piece) is not None for piece in pieces)


def _cut(text, limit=_NOTE_WORDS):
    """A held passage's own words, cut at the end of a word where it is long."""
    if len(text) <= limit:
        return text
    space = max(text.rfind(" ", 0, limit), text.rfind("\n", 0, limit))
    return text[:space if space > 0 else limit].rstrip() + " …"


def _fallback(saved, name, context, research_record, sources):
    """v17 (G-FALLBACK): in place of a section of which nothing survived, a note built by
    code alone and said to be no full answer: why; the facts as the advocate gave them; the
    provisions the research picked for the dispute, in their own words; and what NM's
    working understanding says is still open."""
    reason = saved["fallback"]["reason"]
    found = ""
    if reason == "found":
        piece = answer_sections.last(saved)
        said = found_words(answer_sections.review_faults(piece), piece["date_findings"], where="the section")
        found = f" What was found: {said}"
    understanding = (research_record["plan"]["proposal"]["understanding"]
                     if research_record.get("contract") in research.QUESTION_PLANS else {})
    dispute = next((dispute for dispute in understanding.get("disputes", [])
                    if dispute["id"] == saved["dispute_id"]), None)
    if dispute is None:
        return _notice("FALLBACK", f"NM could not give a reliable reply to this message: {_UNSHOWN[reason]}.{found} "
                       "You can send it again, or narrow it.",
                       fallback={"section": None, "why": _UNSHOWN[reason], "facts": [], "provisions": [],
                                 "still_needed": [], "questions": []})
    finder = research.TOLERANT_FINDER if research_record.get("contract") in research.SETTLED else research.EXACT_FINDER
    facts = [fact["advocate_words"] for fact in understanding["facts"]
             if fact["id"] in dispute["fact_ids"] and _given_words(fact["advocate_words"], context, finder)]
    # Research v10 keeps each dispute's picks apart; research.chosen reads every version's.
    picked, provisions, seen = research.chosen(research_record), [], set()
    for work in research_record["plan"]["work"]:
        if work["dispute"]["id"] != dispute["id"]:
            continue
        for identity in picked.get(work["id"], []):
            row = sources.get(identity)
            if row is None or row["kind"] != "provision" or identity in seen:
                continue
            seen.add(identity)
            provisions.append({"title": _title(row, True), "locator": row["locator"], "words": _cut(row["text"]),
                               **({"in_force": row["in_force"]} if "in_force" in row else {})})
    still = [need.strip().rstrip(".") for need in dispute["missing_facts"] if need.strip()]
    questions = [question["question"].strip() for question in dispute["legal_questions"]
                 if question["question"].strip()]
    lines = [f"Not a full answer on {name}: {_UNSHOWN[reason]}.{found} In its place, NM's code sets out what it can "
             "without writing the answer: the facts as you gave them, the provisions found for this dispute in their "
             "own words, and what NM's working understanding says is still open."]
    if facts:
        lines.append("What you told me: " + "; ".join(f"“{words}”" for words in facts) + ".")
    for provision in provisions:
        marked = f" ({provision['in_force']})" if provision.get("in_force") else ""
        lines.append(f"{provision['title']}, {provision['locator']}{marked}: “{provision['words']}”")
    if still:
        lines.append("Still needed, as NM understands it: " + "; ".join(still) + ".")
    if questions:
        lines.append("Open questions: " + " ".join(questions))
    return _notice("FALLBACK", "\n".join(lines), fallback={
        "section": name, "why": _UNSHOWN[reason], "facts": facts, "provisions": provisions,
        "still_needed": still, "questions": questions})


def _checker(found, dated):
    """Which check found what was left out: the independent review, code's check of dates, or both."""
    return ("the independent check" if not dated else "NM's check of dates" if not found
            else "the independent check and NM's check of dates")


def _left_out(saved, where, name):
    """v17 (P25; G-GROUND, G-ATTRIB, G-QUOTE, G-EFFECT): what code left out of a section or the overview after its
    rewrites and what the independent check found there, in code's words; the items left
    out of a dispute's checklist named by what each needed, as v16 names them."""
    pieces = [saved["reviewed"], *saved["trims"]]
    units, items, unit_found, unit_dated, item_found, item_dated = [], [], [], [], [], []
    for before, after in zip(pieces, pieces[1:]):
        ids = set(after["draft"]["dropped"]) - set(before["draft"].get("dropped", ()))
        paragraphs = {unit["id"] for unit in before["draft"]["units"] if unit["id"] in ids}
        units += [unit for unit in before["draft"]["units"] if unit["id"] in ids]
        items += [item for part in before["draft"]["checklists"] for item in part["items"] if item["id"] in ids]
        for finding in answer_sections.review_faults(before):
            if set(finding["unit_ids"]) & paragraphs:
                unit_found.append(finding)
            if set(finding["unit_ids"]) & (ids - paragraphs):
                item_found.append(finding)
        for finding in before["date_findings"]:
            if set(finding["unit_ids"]) & paragraphs:
                unit_dated.append(finding)
            elif set(finding["unit_ids"]) & ids:
                item_dated.append(finding)
    notes = []
    if units:
        many = len(units) > 1
        them = "them" if many else "it"
        said = found_words(unit_found, unit_dated, where="the paragraph")
        notes.append(_notice("NOTE", f"Left out of {where}: {len(units)} {'paragraphs' if many else 'paragraph'}, "
                             f"because after the rewrites NM may make {_checker(unit_found, unit_dated)} still found a "
                             f"problem in {them}. What was found: {said} What remains was checked again without "
                             f"{them}."))
    if items:
        them = "them" if len(items) > 1 else "it"
        named = "; ".join(f"“{item['need']}”" for item in items)
        said = found_words(item_found, item_dated, where="the item")
        notes.append(_notice("NOTE", f"Left out of the checklist for {name}: {named}, because after the rewrites NM "
                             f"may make {_checker(item_found, item_dated)} still found a problem in {them}. What was "
                             f"found: {said} The rest of this section was checked again without {them}."))
    return notes


def _blocked_notes(saved, where, name):
    """v19 (plan AN.28, D2): what was blocked of a v14 section or the overview, in code's words - the statements
    taken out of its paragraphs, the paragraphs left out and the checklist items left out - each counted, with
    which check found the problem and what it found, never repeating what was taken out. What the writer
    withdrew on its second look is said so; a question it gave for a withdrawn point is among the asks."""
    pieces = [saved["reviewed"], *saved["trims"]]
    notes = []

    def counted(draft):
        """The sentences cut from a draft's paragraphs, and the IDs of its paragraphs and items left out."""
        dropped = set(draft.get("dropped", ()))
        paragraphs = {identity for identity in dropped if identity.rsplit(":", 1)[-1].lstrip("so0123456789")[:1] == "b"}
        return sum(len(removed) for removed in draft.get("cut", {}).values()), paragraphs, dropped - paragraphs

    def said(sentences, paragraphs):
        return " and ".join(
            ([f"{sentences} {'statements' if sentences > 1 else 'statement'} from its paragraphs"] if sentences else [])
            + ([f"{len(paragraphs)} {'paragraphs' if len(paragraphs) > 1 else 'paragraph'}"] if paragraphs else []))
    # What was blocked before the first review: what the writer withdrew on its second look, or what code's checks
    # still refused when no second look was left.
    sentences, paragraphs, items = counted(pieces[0]["draft"])
    if sentences or paragraphs:
        them = "them" if sentences + len(paragraphs) > 1 else "it"
        notes.append(_notice("NOTE", f"Left out of {where}: {said(sentences, paragraphs)}, because NM's checks found "
                             f"a problem in {them} that a second look could not settle. The rest was checked without "
                             f"{them}."))
    if items:
        many = len(items) > 1
        notes.append(_notice("NOTE", f"Left out of the checklist for {name}: {len(items)} "
                             f"{'items' if many else 'item'}, because the independent check found a problem in "
                             f"{'them' if many else 'it'}. The rest of this section was checked without "
                             f"{'them' if many else 'it'}."))
    # What each review after blocking still found, and what was blocked for it.
    for before, after in zip(pieces, pieces[1:]):
        had, now = counted(before["draft"]), counted(after["draft"])
        sentences, paragraphs = max(now[0] - had[0], 0), now[1] - had[1]
        items = [item for part in before["draft"]["checklists"] for item in part["items"] if item["id"] in now[2] - had[2]]
        found, dated = answer_sections.review_faults(before), list(before["date_findings"])
        if sentences or paragraphs:
            them = "them" if sentences + len(paragraphs) > 1 else "it"
            notes.append(_notice("NOTE", f"Left out of {where}: {said(sentences, paragraphs)}, because "
                                 f"{_checker(found, dated)} still found a problem in {them} after NM looked at "
                                 f"{them} again. What was found: {found_words(found, dated, where='the paragraph')} "
                                 f"What remains was checked again without {them}."))
        if items:
            them = "them" if len(items) > 1 else "it"
            named = "; ".join(f"“{item['need']}”" for item in items)
            notes.append(_notice("NOTE", f"Left out of the checklist for {name}: {named}, because "
                                 f"{_checker(found, dated)} found a problem in {them}. What was found: "
                                 f"{found_words(found, dated, where='the item')} The rest of this section was "
                                 f"checked again without {them}."))
    return notes


def _omitted(piece, where):
    """v17: what the independent check found a piece shown may leave out, in its own words;
    from review v10 (P29; G-NOTED), what it could add or put better, and what may mislead in it
    though the check tied it to no one paragraph."""
    if piece["review"]["contract"] != response_review.MISLEADS_CONTRACT:
        return [_notice("NOTE", f"The independent check found that {where} may leave something out: "
                        f"{_plainly(finding['mismatch'])}") for finding in answer_sections.beside(piece)]
    return [_notice("NOTE", f"The independent check suggests {where} could add or put this better: "
                    f"{_plainly(finding['mismatch'])}") if finding["category"] == response_review.BETTER
            else _notice("NOTE", f"The independent check found that {where} may mislead, in a way it did not tie to "
                         f"one paragraph, and the rewrites NM may make did not settle it: "
                         f"{_plainly(finding['mismatch'])} Read {where} with this in mind.")
            for finding in answer_sections.beside(piece)]


def _remarked(pieces):
    """v10 (P29; G-NOTED): what the independent check said about each worked-out time limit,
    by its number, as notes to show beside it."""
    notes = {}
    for piece in pieces:
        for finding in answer_sections.remarks(piece) if piece is not None else ():
            for name in finding["limits"]:
                said = re.sub(rf"\b{name}\b", "this time limit", finding["mismatch"])
                notes.setdefault(int(name[1:]), []).append(_notice(
                    "NOTE", f"The independent check remarked on this time limit: {_plainly(said)}"))
    return notes


def _edited(original, conflicts, numbers):
    """v17 (G-EDITED): the label of a section corrected after the check across the sections,
    saying what the check found, with the section as first shown kept to read."""
    said = " ".join(_plainly(conflicts[number]["mismatch"]) for number in numbers)
    return _notice("EDITED", f"Edited after a check across the sections. What it found: {said} The section as first "
                   "shown is kept below.",
                   edited={"why": said, "changes_advice": any(conflicts[number]["changes_advice"] for number in numbers),
                           "original": [{"kind": unit["kind"], "text": unit["text"]}
                                        for unit in original["draft"]["units"]]})


def render_sections(context, research_record, sources, *, sections, cross_check, overview, time_limits,
                    waiting=(), contract=BY_DISPUTE_CONTRACT):
    """v17: an answer written dispute by dispute (turn v6), from its records as the turn
    validated them (answer_sections.validate). No new prose: every paragraph is a reviewed
    piece's own; every notice, note and label is code's. waiting (owner decision P26, while
    the turn works): the parts of the answer's layout still being written, each shown as a
    place it will fill; a saved answer has none. contract: v17, or v18 for sections written for
    the advocate and placed (writer v13, review v11)."""
    if contract in (PRESENTED_CONTRACT, REPAIRED_CONTRACT, CASED_CONTRACT):
        return _render_presented(context, research_record, sources, sections=sections, cross_check=cross_check,
                                 overview=overview, time_limits=time_limits, waiting=waiting,
                                 repaired=contract in (REPAIRED_CONTRACT, CASED_CONTRACT), cased=contract == CASED_CONTRACT)
    if contract != BY_DISPUTE_CONTRACT:
        raise ValueError("An answer written dispute by dispute is rendered as v17 or v18")
    names = _dispute_names(research_record)
    many = len(response_writer.parts(research_record)) > 1
    positions = answer_sections.order(sections, time_limits)
    pieces = [answer_sections.shown(saved) for saved in sections]
    conflicts = (cross_check["proposal"]["conflicts"] if isinstance(cross_check, dict) and "proposal" in cross_check
                 else [])

    def called(saved):
        return OPENING if saved["dispute_id"] is None else names.get(saved["dispute_id"]) or "this dispute"
    # Each ask that opens a checklist item of a section shown, with the item as admitted.
    asks = {}
    for saved, piece in zip(sections, pieces):
        for item in piece["draft"]["checklists"][0]["items"] if piece is not None else ():
            kept = checklist.kept(item, context, sources)
            for ask in item["asked"]:
                asks.setdefault(ask["unit_id"], []).append({
                    "start": ask["start"], "end": ask["end"], "text": ask["text"],
                    "dispute": {"id": saved["dispute_id"], "name": called(saved)}, "item": deepcopy(kept)})
    elements, questions = [], []
    for position in positions:
        edit = sections[position]["edit"]
        if answer_sections.edit_accepted(edit) and any(conflicts[number]["changes_advice"]
                                                       for number in edit["conflicts"]):
            name = called(sections[position])
            said = " ".join(_plainly(conflicts[number]["mismatch"]) for number in edit["conflicts"])
            elements.append(_notice("NOTICE", f"Corrected after a check across the sections: the advice on {name} "
                                    f"changed. What the check found: {said} The section on {name} below shows the "
                                    "correction, with the section as first shown kept under it."))
    if answer_sections.was_interrupted(sections, cross_check, overview):
        elements.append(_notice("NOTICE", _INTERRUPTED))
    if isinstance(cross_check, dict) and "unavailable" in cross_check and cross_check["unavailable"] != "interrupted":
        elements.append(_notice("NOTICE", "NM could not check the sections against each other this time ("
                                f"{_UNCROSSED[cross_check['unavailable']]}), so a conflict between them may not have "
                                "been caught. Each section was checked on its own."))
    if overview is not None:
        piece = answer_sections.shown(overview)
        if piece is None and overview["fallback"]["reason"] == "interrupted":
            pass  # said atop the answer
        elif piece is None:
            elements.append(_notice("NOTE", "NM's overview of how the disputes fit together is left out: "
                                    f"{_UNSHOWN[overview['fallback']['reason']]}. Each dispute's section below was "
                                    "checked on its own."))
        else:
            for index, unit in enumerate(piece["draft"]["units"]):
                element = _shown_paragraph(unit, index, response_writer.OVERVIEW, sources, asks,
                                           kind="OPENING" if unit["kind"] == "summary" else None)
                (questions if unit["kind"] == "question" else elements).append(element)
            elements.extend(_left_out(overview, "the overview", OPENING))
            elements.extend(_omitted(piece, "the overview"))
    # "In short": each dispute's summary, in the answer's order.
    for position in positions:
        saved, piece = sections[position], pieces[position]
        if piece is not None and saved["dispute_id"] is not None:
            elements.extend(_shown_paragraph(unit, index, saved["part"], sources, asks)
                            for index, unit in enumerate(piece["draft"]["units"]) if unit["kind"] == "summary")
    # Each time limit closes the first section shown that names it; the rest follow "In short"
    # (or, where there is none, the answer's first paragraph), as v14 to v16 place them.
    boxes = _working(time_limits, as_of=True) if time_limits is not None else []
    # What the independent check said about a time limit follows its box (v10, P29).
    remarked = _remarked([*pieces, answer_sections.shown(overview) if overview is not None else None])
    claimed, placed = {}, set()
    for position in positions:
        for name in pieces[position]["draft"]["checklists"][0]["time_limit_ids"] if pieces[position] else ():
            number = int(name[1:]) if name[:1] == "T" and name[1:].isdigit() else 0
            if 1 <= number <= len(boxes) and number not in placed:
                placed.add(number)
                claimed.setdefault(position, []).extend([boxes[number - 1], *remarked.get(number, [])])
    for position in positions:
        saved, piece = sections[position], pieces[position]
        name, where = called(saved), "this section" if many else "this answer"
        if many:
            elements.append({"kind": "HEADING", "text": name, "source": None, "sources": [], "refs": [],
                             "inline_citations": [], "citation_markers": []})
        if piece is None:
            elements.append(_fallback(saved, name, context, research_record, sources))
            continue
        edit = saved["edit"]
        edited = answer_sections.edit_accepted(edit)
        if edited:
            elements.append(_edited(answer_sections.shown(saved, edited=False), conflicts, edit["conflicts"]))
        body, asked = [], []
        for index, unit in enumerate(piece["draft"]["units"]):
            if unit["kind"] == "summary" and saved["dispute_id"] is not None:
                continue  # shown under "In short"
            element = _shown_paragraph(unit, index, saved["part"], sources, asks,
                                       kind="OPENING" if unit["kind"] == "summary" else None)
            (asked if unit["kind"] == "question" else body).append(element)
        if body:
            questions.extend(asked)
        else:
            body = asked  # a section that shows nothing else keeps its questions under its heading
        elements.extend(body)
        elements.extend(claimed.get(position, []))
        if not edited:
            elements.extend(_left_out(saved, where, name))
        elements.extend(_omitted(piece, where))
        if edit is not None and not edited:
            said = " ".join(_plainly(conflicts[number]["mismatch"]) for number in edit["conflicts"])
            elements.append(_notice("NOTE", f"A check across the sections found that {where} may not agree with "
                                    f"another: {said} NM's correction did not pass the independent check, so {where} "
                                    "is shown as first checked."))
    summaries = [index for index, element in enumerate(elements) if element["kind"] == "SUMMARY"]
    first = summaries[-1] if summaries else next(
        (index for index, element in enumerate(elements) if element["kind"] not in NOT_PARAGRAPHS), 0)
    elements[first + 1:first + 1] = [element for number, box in enumerate(boxes, 1) if number not in placed
                                     for element in (box, *remarked.get(number, []))]
    names_waiting = [OPENING if dispute_id is None else names.get(dispute_id) or "this dispute"
                     for dispute_id in (response_writer.parts(research_record)[index]["dispute_id"] for index in waiting)]
    for name in names_waiting:
        if many:
            elements.append({"kind": "HEADING", "text": name, "source": None, "sources": [], "refs": [],
                             "inline_citations": [], "citation_markers": []})
        elements.append(_notice("WAITING", f"Still being written and checked: {name}."))
    if questions:
        elements.append({"kind": "NEEDS", "text": NEEDS, "source": None, "sources": [], "refs": [],
                         "inline_citations": [], "citation_markers": []})
        elements.extend(questions)
    return elements


# --- v18: the answer as the advocate reads it (owner decisions P39-P41, P44; plan AN.6) ---

#: v18's labels, in code's words.
IN_SHORT = "In short"
_RISKS = "What could still go wrong"
_STEPS = "Next steps"
_YOUR_CALL = "Your call"
_CHECKED = "How NM checked this answer"
#: A section's paragraphs, by their place, as v18 shows them.
_SHOWN_AS = {"basis": "BASIS", "advice": "ADVICE", "where": "WHERE", "risks": "RISK", "next_steps": "STEP",
             "more": "MORE"}


def _label(kind, text, **extra):
    """One of code's labels or rows: structure, never a disclosure and never advice."""
    return {"kind": kind, "text": text, "source": None, "sources": [], "refs": [], "inline_citations": [],
            "citation_markers": [], **extra}


def _by_when(piece, boxes):
    """v18 (P40): the time limit a section names as answering "by when", as code worked it out
    and as of the day it did; why it was not worked out; or None where the section names none."""
    name = piece["draft"]["checklists"][0].get("by_when")
    number = int(name[1:]) if isinstance(name, str) and name[:1] == "T" and name[1:].isdigit() else 0
    if not 1 <= number <= len(boxes):
        return None
    working = boxes[number - 1]["working"]
    if "not_assessed" in working:
        return {"what": working["what"], "not_assessed": working["not_assessed"]}
    standing, rows = working["standing"], dict(working["rows"])
    return {"what": working["what"], "last_day": working["last_day"], "day": _date(working["last_day"]),
            "result": _result(standing), "days": standing["days"],
            "days_label": _days_label(standing), "as_of": rows.get("As of")}


def _on_the_board(count):
    """Code's line under "What I need from you" for a dispute's things to get (plan AN.48, D303)."""
    many = count != 1
    return (f"{'One thing' if not many else f'{count} things'} to get for this case {'are' if many else 'is'} on the matter "
            "board, under this dispute, where 'Tell NM about these' takes your answers.")


def _misleading_whole(piece):
    """What the independent check found may mislead though it tied it to no one paragraph."""
    return [finding for finding in answer_sections.beside(piece)
            if finding["category"] not in (*response_review.SUGGESTIONS, response_review.LEFT_OUT)]


def _placed(piece):
    """Whether the piece's review asked once where such a finding lives (review v13; plan AN.51, D201)."""
    return piece["review"]["contract"] == response_review.PLACED_CONTRACT


def _misleads_beside(piece, where):
    """v18 (P39): what the independent check found may mislead though it tied it to no one
    paragraph stays beside the piece, as v17 says it; its suggestions are folded at the end.
    A piece reviewed by v13 says it above the piece instead (_misleads_above)."""
    if _placed(piece):
        return []
    return [_notice("NOTE", f"The independent check found that {where} may mislead, in a way it did not tie to "
                    f"one paragraph, and the rewrites NM may make did not settle it: "
                    f"{_plainly(finding['mismatch'])} Read {where} with this in mind.")
            for finding in _misleading_whole(piece)]


def _misleads_above(piece, where):
    """Plan AN.51 (D201; the forensic review's F-06): a piece the independent review still finds misleading as a whole - asked
    once where it lives, it named no paragraph - is shown under code's own notice above it, in the review's own words. Only for
    a piece reviewed by v13; one reviewed before is shown as it was."""
    if not _placed(piece):
        return []
    return [_notice("NOTE", f"NM's independent review found that {where} may mislead as a whole: asked where, it could not tie "
                    f"this to any paragraph. {_plainly(finding['mismatch'])} Read {where} with this in mind.")
            for finding in _misleading_whole(piece)]


def _left_out_beside(piece, where):
    """v19 (AN.28, stage 5): what the independent check found a piece passes over of the papers' record that bears on it, which the
    rewrite NM made for it did not settle, said beside the piece in the check's own words - in one note for the piece."""
    left = [_plainly(finding["mismatch"]) for finding in answer_sections.beside(piece) if finding["category"] == response_review.LEFT_OUT]
    if not left:
        return []
    said = left[0] if len(left) == 1 else " ".join(f"({number}) {item}" for number, item in enumerate(left, 1))
    things = "something your papers record that bears" if len(left) == 1 else f"{len(left)} things your papers record that bear"
    return [_notice("NOTE", f"The independent check found that {where} does not take up {things} on it, and the rewrite NM made "
                    f"for it did not settle that: {said}")]


def _suggested(piece):
    """v18 (P39, P43): what the independent check still suggests could be added, put better or
    go, in its own words, for "How NM checked this answer"."""
    return [{"kind": finding["category"], "text": _plainly(finding["mismatch"])}
            for finding in answer_sections.beside(piece) if finding["category"] in response_review.SUGGESTIONS]


#: Research v14 (plan AN.33, D20; piece 33m): what the papers record, every point of it, folded at the end of the answer.
PAPERS = "What your papers record"
#: v20 (plan AN.35, piece 35c3b): the title of what makes a dispute's case stronger, beside its section.
CASE = "What makes the case stronger"


def weight_marks(proposal):
    """Research v14 (plan AN.33, D19; piece 33h): what the weighing found of each point it weighed, as the table of what the papers
    record and the board say it beside the point - its weight and effect, the dispute it bears on by its name, and whether it is a fact
    for the advocate. {} where nothing was weighed."""
    disputes = {dispute["id"]: dispute["name"] for dispute in proposal["understanding"]["disputes"]}
    return {entry["id"]: {**response_writer.weighing(entry), "dispute": disputes.get(entry["dispute"], entry["dispute"])}
            for entry in proposal.get("weights", ())}


def papers_record(research_record, context):
    """Research v14 (plan AN.33, D20; piece 33m; owner, 1 Nov 2026: "writer shouldnt ignore any legally meaningful point s"):
    every point the papers' reading set out, as the answer shows it folded at its end, so that none is lost whatever the advice
    takes up - each event once (research.events_once; copies found by code), in the plan's order, with its paper and pages,
    whether code found its words on the page, and a date whose numbers code finds nowhere in the papers shown undated with the
    reading's date beside it; every point read side by side, a difference between papers among them; what settling set aside
    as not in the papers, with why; and the stretches that could not be read. None before v14, or where the plan kept nothing
    of the papers. Code builds it all from the record; no model writes it."""
    if research_record.get("contract") not in research.SETTLED:
        return None
    proposal = research_record["plan"]["proposal"]
    events, together = proposal.get("chronology") or [], proposal.get("connections") or []
    aside, unread = proposal.get("withdrawn") or [], proposal.get("chronology_failures") or []
    if not (events or together or aside or unread):
        return None
    copied = copy_figures.copies(response_writer._copy_pages(context))
    recorded = {row["source_id"].rsplit("p", 1)[0] for row in context.get("documents", ()) if row["document"].get("recording")}
    marks = weight_marks(proposal)

    def marked(identity):
        return marks.get(identity, {})

    def shown(group):
        event, nowhere = group["event"], group["event"]["date_found"] == "nowhere"
        return {"id": event["id"], "date": "undated" if nowhere else event["date"], "dated": bool(event["sort"]) and not nowhere,
                **({"date_as_read": event["date"]} if nowhere else {}), "kind": event["kind"], "what": event["what"],
                "said_by": event["said_by"], "document": event["document"], "pages": list(event["pages"]),
                "words": event["words"], "located": event["anchored"],
                **({"recording": True} if event["source"] in recorded else {}),
                **({"also_in": [{"document": other["document"], "pages": list(other["pages"])} for other in group["also"]]}
                   if group["also"] else {}), **marked(event["id"])}
    return {"events": [shown(group) for group in research.events_once(events, copied)],
            "together": [{"id": item["id"], "kind": item["kind"], "point": item["point"], "why": item["why_it_matters"],
                          "located": item["anchored"],
                          "places": [{"document": place["document"], "page": place["page"]} for place in item["places"]],
                          **marked(item["id"])}
                         for item in together],
            "set_aside": [{"kind": item["kind"], "document": item["document"], "what": item["what"], "why": item["why"]}
                          for item in aside],
            "unread": [{"document": failure["document"], "pages": failure["pages"]} for failure in unread]}


def _render_presented(context, research_record, sources, *, sections, cross_check, overview, time_limits,
                      waiting=(), repaired=False, cased=False):
    """v18: an answer written dispute by dispute for the advocate (writer v13, review v11), laid
    out as PRESENTED_CONTRACT says. No new prose: every paragraph is a reviewed piece's own;
    every label, row, notice and note is code's. repaired: v19, for writer v14's pieces, whose
    notes say what was blocked (_blocked_notes)."""
    # v20 (cased): writer v15's pieces, each dispute's case beside its section.
    written = (response_writer.CASED_CONTRACT if cased else response_writer.REPAIRED_CONTRACT if repaired
               else response_writer.PRESENTED_CONTRACT)
    left_out = _blocked_notes if repaired else _left_out
    names = _dispute_names(research_record)
    many = len(response_writer.parts(research_record)) > 1
    positions = answer_sections.order(sections, time_limits)
    pieces = [answer_sections.shown(saved) for saved in sections]
    opening = answer_sections.shown(overview) if overview is not None else None
    if any(piece is not None and piece["draft"]["contract"] != written for piece in (*pieces, opening)):
        raise ValueError("Rendering v18 shows sections written by writer v13, v19 by writer v14 and v20 by writer v15")
    conflicts = (cross_check["proposal"]["conflicts"] if isinstance(cross_check, dict) and "proposal" in cross_check
                 else [])

    def called(saved):
        return OPENING if saved["dispute_id"] is None else names.get(saved["dispute_id"]) or "this dispute"
    # Each ask that opens a checklist item of a section shown, with the item as admitted (v16).
    asks = {}
    for saved, piece in zip(sections, pieces):
        for item in piece["draft"]["checklists"][0]["items"] if piece is not None else ():
            kept = checklist.kept(item, context, sources)
            for ask in item["asked"]:
                asks.setdefault(ask["unit_id"], []).append({
                    "start": ask["start"], "end": ask["end"], "text": ask["text"],
                    "dispute": {"id": saved["dispute_id"], "name": called(saved)}, "item": deepcopy(kept)})
    elements = []
    # Code's notices atop the answer, as v17 says them.
    for position in positions:
        edit = sections[position]["edit"]
        if answer_sections.edit_accepted(edit) and any(conflicts[number]["changes_advice"]
                                                       for number in edit["conflicts"]):
            name = called(sections[position])
            said = " ".join(_plainly(conflicts[number]["mismatch"]) for number in edit["conflicts"])
            elements.append(_notice("NOTICE", f"Corrected after a check across the sections: the advice on {name} "
                                    f"changed. What the check found: {said} The section on {name} below shows the "
                                    "correction, with the section as first shown kept under it."))
    if answer_sections.was_interrupted(sections, cross_check, overview):
        elements.append(_notice("NOTICE", _INTERRUPTED))
    if isinstance(cross_check, dict) and "unavailable" in cross_check and cross_check["unavailable"] != "interrupted":
        elements.append(_notice("NOTICE", "NM could not check the sections against each other this time ("
                                f"{_UNCROSSED[cross_check['unavailable']]}), so a conflict between them may not have "
                                "been caught. Each section was checked on its own."))
    boxes = _working(time_limits, as_of=True) if time_limits is not None else []
    # "In short" (P40): a row for each dispute, most urgent first, then the line on what to do first.
    rows = []
    for position in positions:
        saved, piece = sections[position], pieces[position]
        if saved["dispute_id"] is None:
            continue
        if piece is None:
            rows.append(_label("ROW", called(saved), row={"status": "note",
                                                          "why": _UNSHOWN[saved["fallback"]["reason"]]}))
            continue
        rows.append(_label("ROW", called(saved), row={"status": "shown", "by_when": _by_when(piece, boxes)}))
        rows.extend(_shown_paragraph(unit, index, saved["part"], sources, asks,
                                     kind="ROW_ACTION" if unit["place"] == "row_action" else "ROW_READY")
                    for index, unit in enumerate(piece["draft"]["units"]) if unit["place"] in response_writer.ROW)
    layout = response_writer.parts(research_record)
    still = [index for index in waiting if layout[index]["dispute_id"] is not None]
    rows.extend(_label("ROW", names.get(layout[index]["dispute_id"]) or "this dispute", row={"status": "waiting"})
                for index in still)
    calls = []
    if rows:
        elements.append(_label("IN_SHORT", IN_SHORT))
        elements.extend(rows)
    if overview is not None:
        if opening is None and overview["fallback"]["reason"] != "interrupted":
            elements.append(_notice("NOTE", "NM's line on what to do first is left out: "
                                    f"{_UNSHOWN[overview['fallback']['reason']]}. Each dispute's section below was "
                                    "checked on its own."))
        elif opening is not None:
            # The line on what to do first comes first under the rows, then what ties the disputes - under code's notice where
            # the review found the opening misleading as a whole (D201).
            elements.extend(_misleads_above(opening, "the opening"))
            units = list(enumerate(opening["draft"]["units"]))
            for place, kind in (("do_first", "DO_FIRST"), ("ties", "TIES"), ("ask", "ASK")):
                for index, unit in units:
                    if unit["place"] == place:
                        (calls if place == "ask" else elements).append(
                            _shown_paragraph(unit, index, response_writer.OVERVIEW, sources, asks, kind=kind))
            elements.extend(left_out(overview, "the opening", OPENING))
            elements.extend(_misleads_beside(opening, "the opening") + _left_out_beside(opening, "the opening"))
    # Each time limit closes the first section shown that names it, as v17 places them.
    remarked = _remarked([*pieces, opening])
    claimed, placed = {}, set()
    for position in positions:
        for name in pieces[position]["draft"]["checklists"][0]["time_limit_ids"] if pieces[position] else ():
            number = int(name[1:]) if name[:1] == "T" and name[1:].isdigit() else 0
            if 1 <= number <= len(boxes) and number not in placed:
                placed.add(number)
                claimed.setdefault(position, []).extend([boxes[number - 1], *remarked.get(number, [])])
    needs = []
    for position in positions:
        saved, piece = sections[position], pieces[position]
        name, where = called(saved), "this section" if many else "this answer"
        if piece is None:
            if many:
                elements.append(_label("HEADING", name))
            elements.append(_fallback(saved, name, context, research_record, sources))
            continue
        units = list(enumerate(piece["draft"]["units"]))
        action = next((unit["text"] for _, unit in units if unit["place"] == "row_action"), None)
        if many:
            elements.append(_label("HEADING", f"{name}: {action}" if action else name, dispute=name))
        edit = saved["edit"]
        edited = answer_sections.edit_accepted(edit)
        if edited:
            elements.append(_edited(answer_sections.shown(saved, edited=False), conflicts, edit["conflicts"]))
        # Plan AN.51 (D201): a section the review found misleading as a whole stands under code's notice.
        elements.extend(_misleads_above(piece, where))
        # A folded paragraph the review says the advice depends on is shown with the advice (P41).
        kept = set(answer_sections.kept_shown(piece))

        def shown_as(place, kind):
            return [_shown_paragraph(unit, index, saved["part"], sources, asks, kind=kind) for index, unit in units
                    if unit["place"] == place and unit["id"] not in kept
                    or place == "advice" and unit["id"] in kept]
        for place in ("basis", "advice", "where"):
            elements.extend(shown_as(place, _SHOWN_AS[place]))
        for place, title in (("risks", _RISKS), ("next_steps", _STEPS)):
            shown = shown_as(place, _SHOWN_AS[place])
            if shown:
                # Named by its section, so that each section's labels stay its own on the page.
                elements.append(_label("SUBHEAD", title, section=saved["part"]))
                elements.extend(shown)
        elements.extend(claimed.get(position, []))
        if not edited:
            elements.extend(left_out(saved, where, name))
        elements.extend(_misleads_beside(piece, where) + _left_out_beside(piece, where))
        if edit is not None and not edited:
            said = " ".join(_plainly(conflicts[number]["mismatch"]) for number in edit["conflicts"])
            elements.append(_notice("NOTE", f"A check across the sections found that {where} may not agree with "
                                    f"another: {said} NM's correction did not pass the independent check, so {where} "
                                    "is shown as first checked."))
        case = answer_sections.case_shown(saved, context, research_record, sources) if cased else None
        if cased and saved["dispute_id"] is not None:
            # v20 (plan AN.35, piece 35c3b): what makes this dispute's case stronger, before what folds under "More on this".
            elements.append(_label("CASE", CASE, case=case, dispute={"id": saved["dispute_id"], "name": name})
                            if case is not None else
                            _notice("NOTE", f"NM did not set out what would make the case on {name} stronger this time."))
        elements.extend(shown_as("more", "MORE"))
        # What I need from you (P44): the items this section asks for, each once, then its
        # questions that ask for no item, as written; from v20 what to get for its case, then its questions.
        group = [_label("NEED_ITEM", item["need"], item=deepcopy(checklist.kept(item, context, sources)),
                        dispute={"id": saved["dispute_id"], "name": name})
                 for item in piece["draft"]["checklists"][0]["items"] if item.get("asked")]
        # D303 (plan AN.48; the owner, 18 Nov 2026): what to get for the case is listed on the matter board, where 'Tell NM about
        # these' takes the advocate's answers, so the answer says only how many there are and where; its questions stay below.
        # An answer saved with each listed (NEED_CASE) is shown as saved (P46).
        to_get = (case or {}).get("to_get", ())
        group += [_label("NEED_BOARD", _on_the_board(len(to_get)), count=len(to_get),
                         dispute={"id": saved["dispute_id"], "name": name})] if to_get else []
        group += [_shown_paragraph(unit, index, saved["part"], sources, asks, kind="ASK") for index, unit in units
                  if unit["place"] == "ask" and not asks.get(unit["id"])]
        if group:
            needs.extend([_label("NEED_GROUP", name)] if many and saved["dispute_id"] is not None else [])
            needs.extend(group)
    # The time limits no section names follow the sections, outside them (P40: In short gives by when).
    elements.extend({**element, "outside": True} for number, box in enumerate(boxes, 1) if number not in placed
                    for element in (box, *remarked.get(number, [])))
    for index in waiting:
        name = OPENING if layout[index]["dispute_id"] is None else names.get(layout[index]["dispute_id"]) or "this dispute"
        if many:
            elements.append(_label("HEADING", name))
        elements.append(_notice("WAITING", f"Still being written and checked: {name}."))
    if needs or calls:
        elements.append(_label("NEEDS", NEEDS))
        elements.extend(needs)
        if calls:
            elements.append(_label("YOUR_CALL", _YOUR_CALL))
            elements.extend(calls)
    # How NM checked this answer (P39): what the check still suggests, by part, folded last.
    checked = [{"part": part, "suggestions": said} for part, said in (
        [("the opening", _suggested(opening))] if opening is not None else []) + [
        (called(sections[position]) if many else "this answer", _suggested(pieces[position]))
        for position in positions if pieces[position] is not None] if said]
    # Research v14 (plan AN.33, piece 33m): what the papers record, every point of it, folded before how NM checked the answer.
    papers = papers_record(research_record, context)
    if papers is not None:
        elements.append(_label("PAPERS", PAPERS, papers=papers))
    if checked:
        elements.append(_label("CHECKED", _CHECKED, checked=checked))
    return elements
