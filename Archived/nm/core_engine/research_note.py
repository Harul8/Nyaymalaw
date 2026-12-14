"""A research note: one saved answer as a document the advocate keeps or sends (owner
decisions, 15 Oct 2026: Word by default, PDF as an option).

Built by code from the saved turn after its replay checks, with no model call:
nothing is added, summarised or reworded. The question is shown exactly as sent with
the documents that went with it, the answer in its order with its dispute headings and
any time limit's Working rows, each paragraph followed by the numbers of the sources
it cites, and each source quoted
exactly as saved (a judgment's stray line breaks closed up); passages of one provision,
judgment paragraph or document page share its number. The Word file is written here directly (a .docx is zipped XML); the
PDF is the browser's print of the same note. An answer laid out as the advocate reads it
(rendering v18, owner decisions P39-P41, P44 and O13, 24 Oct 2026) keeps its order: In short
as a line for each dispute with what to do, by when and what to have ready, then the line on
what to do first; each section's sub-headings, its points and numbered steps; "More on this"
opened out under its heading, as a document cannot fold; what NM needs by dispute; and "How
NM checked this answer" at the end.
"""
from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime
from xml.sax.saxutils import escape

from nm.shared.clock_contracts import IST

CONTRACT = "core_research_note_v1"
#: How a source is described; a judgment passage instead by what the court was doing in it.
KINDS = {"provision": "Statute", "judgment": "Judgment", "document": "Document you sent"}
PROVENANCE = ("Prepared by Nyaymalaw from the answer saved on {when}. Each source is quoted exactly as "
              "it is held, or as it was read from your document. Check that the law is current and "
              "applies before relying on it.")


class NoteUnavailable(ValueError):
    """This saved turn has no answer to keep as a note."""


def _when(response):
    moment = datetime.fromisoformat(response["at"]).astimezone(IST)
    return moment, f"{moment.day} {moment:%B %Y}, {moment:%I:%M %p}".replace(" 0", " ") + " IST"


#: v18: words of code's own that say what a line of the answer is, as the page shows them.
_LEADS = {"ROW_ACTION": "What to do: ", "ROW_READY": "Have ready: ", "DO_FIRST": "Do first: ",
          "RISK": "• ", "NEED_ITEM": "• ", "ASK": "• ", "NEED_CASE": "• ",
          # Plan AN.48 (D303): the line that what to get for a case is on the matter board.
          "NEED_BOARD": "• "}
#: Rendering v20 (plan AN.35, piece 35c3b): how each element of a dispute's case stands, in code's words.
_STANDS = {"shown": "Shown by the papers", "weak": "Shown only weakly", "missing": "Not yet shown"}
_PROVES = {"client": "for the client to prove", "other_side": "for the other side to prove"}
_CASE_STATES = {"unchecked": "NM's second look at this list could not be made, so it stands as first set out.",
                "unavailable": "NM could not set out what would make this case stronger this time.",
                # Plan AN.51 (D290): the second look was made, the independent review could not be.
                "unreviewed": "NM's independent review of this list could not be made, so it stands as NM set it out and "
                              "checked it."}
#: Plan AN.51 (D290): each item left out of a gathered account, by its kind and why, in code's words; the review's reason after it.
_LEFT_KIND = {"element": "A requirement", "to_get": "A thing to get", "other_side": "A point of the other side",
              "decides": "A thing said to decide the dispute"}
_LEFT_BY = {"review": "The independent review found it wrong: ",
            "law": "NM could not find the words of the law it names in the law it read.",
            "with": "It was to get only for what was left out."}


def case_checked_line(case):
    """How a dispute's case was checked, in code's words (plan AN.49, D185): the line the page shows wherever the account is
    (app.js, caseCheckedLine), said in the note too. A second look is claimed only where one was made. A gathered account carries
    code's own line (plan AN.51, D290: whether the independent review read it, and what was left out and why)."""
    if isinstance(case.get("said"), str):
        return case["said"]
    second = "a second look checked it and " if case.get("state") == "checked" else ""
    return (f"This is NM's working list: {second}code looked for each quotation of law in the passage it names. It did not "
            "go through the independent review that the sections of an answer do.")


def _case_blocks(element):
    """Rendering v20: what makes a dispute's case stronger, as the page shows it, in the note's own order: a sub-heading, then each
    element with how it stands and the law's words (or that NM could not find them in the law it read), what to get, and what the
    other side will rely on. THE NOTE IS THE DOCUMENT OF DETAIL (plan AN.49, D185-D186, 13 Nov 2026): the account in full, as
    the answer's own account on the page sets it out - code's line on how it was checked; each point of the papers with its
    pages, or that its words were not found on a page; an element called shown with no point found; that no element was set
    out; what each thing to get is for and what it helps; a law the library does not list as in force. A CASE OF THE GATHERED
    VERSION (plan AN.49, D233's note piece; core_case_v3) is set out as the board gathers it: what most decides the dispute,
    then each heading with how many of its requirements the papers show and its requirements under it; each thing to get with
    every requirement it serves; the heading each point of the other side goes against."""
    case = element.get("case") or {}
    blocks = [{"kind": "subheading", "text": element["text"], "refs": []}]

    def said(text):
        blocks.append({"kind": "paragraph", "refs": [], "text": text})
    if case.get("state") in _CASE_STATES:
        said(_CASE_STATES[case["state"]])
    elements, to_get, other = case.get("elements") or (), case.get("to_get") or (), case.get("other_side") or ()
    left = case.get("left_out") or ()
    if elements or to_get or other or left:
        said(case_checked_line(case))

    def law(given):
        # D293 (plan AN.49): a gathered case gives an item's law as a list of passages, each said as the one is.
        if isinstance(given, list):
            return "".join(law(one) for one in given)
        if not given:
            return ""
        if not given.get("found"):
            return f' NM could not find these words in the law it read: "{given["words"]}".'
        force = given["in_force"].strip() if isinstance(given.get("in_force"), str) else ""
        place = ", ".join(part for part in (given["title"], given["locator"], force) if part)
        return f' {place}: "{given["words"]}".'

    def points(given):
        for point in given or ():
            if not point.get("located"):
                said(f"Not found on a page, so it rests on nothing yet: {point['what']}")
                continue
            pages = "; ".join(f"{page['document']}, {page['page']}" for page in point.get("pages") or ())
            where = f" ({pages})" if pages else ""
            said(f"In the papers{where}: {point['what']}")
    def requirement(item):
        said(f"{_STANDS.get(item['status'], item['status'])}, {_PROVES.get(item['proves'], '')}: {item['element']}. {item['why']}"
             + law(item.get("law")))
        if item.get("called") and item["called"] != item["status"]:
            said("Called shown, but none of its points was found on its page.")
        points(item.get("points"))

    def named(numbers, items, key):
        return [items[number - 1][key] for number in numbers or () if isinstance(number, int) and 1 <= number <= len(items)]
    headings = case.get("headings") if isinstance(case.get("headings"), list) else None
    if headings is None:
        for item in elements:
            requirement(item)
    else:
        if case.get("decides"):
            said("Most needs attention now:")
        for item in case.get("decides") or ():
            concerns, theirs = named(item.get("elements"), elements, "element"), named(item.get("other_side"), other, "relies_on")
            said(f"• {item['what']}." + (f" {item['why']}" if item.get("why") else "")
                 + (f" It concerns: {'; '.join(concerns)}." if concerns else "")
                 + (f" The other side's: {'; '.join(theirs)}." if theirs else ""))
        for number, heading in enumerate(headings, 1):
            under = [item for item in elements if item.get("heading") == number]
            if under:
                said(f"{heading}: {sum(item['status'] == 'shown' for item in under)} of {len(under)} shown by the papers.")
                for item in under:
                    requirement(item)
        # Every requirement is set out: one under no heading of the list (the server puts none there) on its own.
        for item in elements:
            if not (isinstance(item.get("heading"), int) and 1 <= item["heading"] <= len(headings)):
                requirement(item)
    if not elements and any(entry.get("item") == "element" for entry in left):
        said("NM left out every requirement it set out for this dispute.")
    elif not elements and case.get("state") != "unavailable":
        said("NM set out no element for this dispute from the law it read. That is what this research returned, not a finding "
             "that the law requires nothing.")
    for ask in to_get:
        serving = ask.get("serves") or ([ask["for"]] if ask.get("for") else [])
        serves = f" (for: {'; '.join(serving)})" if serving else ""
        helps = f" {ask['helps']}" if ask.get("helps") else ""
        said(f"• To get, from {ask['from_whom']}: {ask['what']}{serves}. {ask['why']}{helps}")
    for item in other:
        answers = f" What answers it: {item['answer']}" if item.get("answer") else ""
        against = named([item.get("attacks")], [{"name": heading} for heading in headings or ()], "name")
        against = f" It goes against: {against[0]}." if against else ""
        said(f"The other side will rely on: {item['relies_on']}.{against}{answers}" + law(item.get("law")))
        points(item.get("points"))
    # Plan AN.51 (D290): what was left out of the account, item by item, and why - with the independent review's reason.
    if left:
        said("Left out of this list:")
    for entry in left:
        said(f"• {_LEFT_KIND.get(entry['item'], entry['item'])}: {entry['words']}. {_LEFT_BY.get(entry['by'], '')}"
             + (entry.get("why") or ""))
    return blocks


_SUGGESTED = {"better": "Could add or put better", "could_go": "Could go"}


def _row(element):
    """v18: a dispute's row in In short, as a line: its name, and by when as code worked it out,
    or why it is not shown in full or is still being written."""
    row = element.get("row") or {}
    if row.get("status") == "waiting":
        return f"{element['text']}: still being written and checked."
    if row.get("status") != "shown":
        return f"{element['text']}: not a full answer, because {row.get('why')}."
    by = row.get("by_when")
    if not by:
        return element["text"]
    if by.get("not_assessed"):
        return f"{element['text']}: by when not worked out ({by['not_assessed']})."
    if by.get("result") == "Conditional":
        return (f"{element['text']}. The calculated last day is {by['day']}. "
                "The applicable deadline remains conditional.")
    left = (f", {by['days']} {'day' if by['days'] == 1 else 'days'} {by['days_label'][5:]}"
            if isinstance(by.get("days"), int) and by.get("days_label") else "")
    since = f", as of {by['as_of']}" if by.get("as_of") else ""
    return f"{element['text']}: by {by['day']}{left}{since}."


def note(row, *, prepared_for):
    """The note of one checked saved turn."""
    response = row["response"]
    elements = response.get("elements") or []
    if not any(element.get("kind") != "HEADING" and element.get("text", "").strip() for element in elements):
        raise NoteUnavailable("This answer has nothing to keep as a research note.")
    documents = row.get("documents") or []
    pages = {f"{row['turn_id']}:d{index}p{page['number']}": (page, bool(document.get("recording")))
             for index, document in enumerate(documents, 1) for page in document["pages"]}
    numbers, sources, blocks, quoted, steps, folded = {}, [], [], set(), 0, False
    for element in elements:
        kind = element.get("kind")
        # v18: a section's numbered steps count from one; "More on this" heads its run once.
        steps = steps + 1 if kind == "STEP" else 0
        if kind != "MORE":
            folded = False
        # "What I need from you" (rendering v14) heads the questions gathered under it.
        if kind in ("HEADING", "NEEDS", "IN_SHORT"):
            blocks.append({"kind": "heading", "text": element["text"]})
            continue
        # A sub-heading carries no references; the page's note view draws it as a line of its own.
        if kind in ("SUBHEAD", "NEED_GROUP", "YOUR_CALL"):
            blocks.append({"kind": "subheading", "text": element["text"], "refs": []})
            continue
        if kind == "MORE" and not folded:
            blocks.append({"kind": "subheading", "text": "More on this", "refs": []})
            folded = True
        if kind == "ROW":
            blocks.append({"kind": "paragraph", "text": _row(element), "refs": []})
            continue
        if kind == "CASE":
            blocks.extend(_case_blocks(element))
            continue
        if kind == "CHECKED":
            blocks.append({"kind": "heading", "text": element["text"]})
            for part in element.get("checked") or []:
                blocks.append({"kind": "subheading", "text": part["part"], "refs": []})
                blocks.extend({"kind": "paragraph", "refs": [],
                               "text": f"{_SUGGESTED.get(said['kind'], 'Suggested')}: {said['text']}"}
                              for said in part["suggestions"])
            continue
        if element.get("kind") == "WORKING":
            # The same labelled rows and lists the answer showed (item 9).
            blocks.append({"kind": "working", "text": element["text"],
                           "rows": [list(row) for row in element["working"]["rows"]],
                           "lists": [[title, list(items)] for title, items in element["working"]["lists"]]})
            continue
        refs = []
        for source in element.get("sources") or []:
            title = source.get("title") or source.get("label") or ""
            key = (source["kind"], title, source.get("locator") or "")
            if key not in numbers:
                numbers[key] = len(sources) + 1
                recording = pages.get(source["id"], (None, False))[1]
                described = ((source.get("qualification") or "").rstrip(".")
                             if source["kind"] == "judgment" else
                             "Voice note you sent" if recording else KINDS.get(source["kind"], source["kind"]))
                if source.get("in_force"):
                    described += f", {source['in_force']}"  # P21 (19 Oct 2026)
                sources.append({"number": numbers[key], "kind": source["kind"], "title": title,
                                "locator": key[2], "described": described, "read_by_ai": False,
                                "recording": recording, "passages": []})
            entry = sources[numbers[key] - 1]
            if source["id"] not in quoted:
                quoted.add(source["id"])
                # A stored judgment breaks lines mid-sentence where its source page did;
                # its words are kept and closed up. Statute clauses and document pages
                # keep their own line breaks.
                text = source["text"]
                entry["passages"].append(" ".join(text.split()) if source["kind"] == "judgment" else text)
                page = pages.get(source["id"], (None, False))[0]
                entry["read_by_ai"] |= bool(page and page["read_by"] == "ai")
            if numbers[key] not in refs:
                refs.append(numbers[key])
        lead = f"{steps}. " if kind == "STEP" else _LEADS.get(kind, "")
        blocks.append({"kind": "paragraph", "text": lead + element["text"], "refs": refs})
    for source in sources:
        source["heading"] = _source_heading(source)
    moment, shown = _when(response)
    words = re.sub(r"[^\w\s-]", "", row["message"], flags=re.UNICODE).split()
    stem = " ".join(words[:8])[:60].strip() or "answer"
    return {"contract": CONTRACT, "title": "Research note", "question": row["message"],
            "documents": [{"name": document["name"], "pages_read": len(document["pages"]),
                           "pages_unread": len(document["unread"]),
                           "recording": bool(document.get("recording"))} for document in documents],
            "prepared_for": prepared_for, "prepared_at": shown, "blocks": blocks, "sources": sources,
            "provenance": PROVENANCE.format(when=shown),
            "file_name": f"Research note {moment:%Y-%m-%d} - {stem}"}


# --- the Word file ----------------------------------------------------------------

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_NOT_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


def _runs(text, properties=""):
    """Text as Word runs, its line breaks kept."""
    parts = []
    for index, line in enumerate(_NOT_XML.sub("", text).split("\n")):
        if index:
            parts.append(f"<w:r>{properties}<w:br/></w:r>")
        if line:
            parts.append(f'<w:r>{properties}<w:t xml:space="preserve">{escape(line)}</w:t></w:r>')
    return "".join(parts)


def _paragraph(style, text, extra=""):
    return f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr>{_runs(text)}{extra}</w:p>'


#: A paragraph of a Word file, and its text as runs, for another document NM makes in this file's styles (AN.67, the draft).
paragraph, runs = _paragraph, _runs
#: The A4 page every such file is set on.
_SECTION = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1418" w:right="1304" '
            'w:bottom="1418" w:left="1304" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>')


def document_xml(body):
    """A Word document of the paragraphs given, on the A4 page."""
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {_W}><w:body>'
            + "".join(body) + _SECTION + "</w:body></w:document>")


def _source_heading(source):
    locator = source["locator"]
    if source["kind"] == "judgment" and locator.isdecimal():
        locator = f"para {locator}"
    name = " · ".join(part for part in (source["title"], locator) if part)
    scan = ("" if not source["read_by_ai"] else
            " (transcribed by AI)" if source.get("recording") else " (read by AI from a scan)")
    return f"[{source['number']}] {name}" + (f" — {source['described']}" if source["described"] else "") + scan


def _document_xml(note):
    body = [_paragraph("Title", note["title"]),
            _paragraph("Meta", f"Prepared for {note['prepared_for']} · {note['prepared_at']}"),
            _paragraph("Heading1", "Question"), _paragraph("Quote", note["question"])]
    if note["documents"]:
        body.append(_paragraph("Heading2", "Documents sent with it"))
        for document in note["documents"]:
            unread = f", {document['pages_unread']} not read" if document["pages_unread"] else ""
            if document["recording"]:
                heard = "transcribed" if document["pages_read"] else "not transcribed"
                body.append(_paragraph("Normal", f"• {document['name']} — recording, {heard}"))
                continue
            body.append(_paragraph("Normal", f"• {document['name']} — {document['pages_read']} "
                                             f"page{'s' if document['pages_read'] != 1 else ''} read{unread}"))
    body.append(_paragraph("Heading1", "Answer"))
    for block in note["blocks"]:
        if block["kind"] == "heading":
            body.append(_paragraph("Heading2", block["text"]))
            continue
        if block["kind"] == "subheading":
            body.append(_paragraph("Heading3", block["text"]))
            continue
        if block["kind"] == "working":
            body.append(_paragraph("SourceTitle", f"Working: {block['text']}"))
            body.extend(f'<w:p><w:pPr><w:pStyle w:val="Working"/></w:pPr>{_runs(label + ": ", "<w:rPr><w:b/></w:rPr>")}'
                        f'{_runs(value)}</w:p>' for label, value in block["rows"])
            for title, items in block["lists"]:
                body.append(_paragraph("Working", title + ":"))
                body.extend(_paragraph("Working", f"• {item}") for item in items)
            continue
        refs = ("" if not block["refs"] else _runs(" [" + ", ".join(map(str, block["refs"])) + "]",
                                                   '<w:rPr><w:color w:val="555555"/><w:sz w:val="18"/></w:rPr>'))
        body.append(_paragraph("Normal", block["text"], refs))
    if note["sources"]:
        body.append(_paragraph("Heading1", "Sources"))
        for source in note["sources"]:
            body.append(_paragraph("SourceTitle", source["heading"]))
            body.extend(_paragraph("Quote", passage) for passage in source["passages"])
    body.append(_paragraph("Meta", note["provenance"]))
    return document_xml(body)


_STYLES = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles {_W}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Calibri" w:cs="Nirmala UI"/><w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="en-IN"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="160" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>
<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:spacing w:after="80"/></w:pPr><w:rPr><w:rFonts w:ascii="Cambria" w:hAnsi="Cambria"/><w:color w:val="185748"/><w:sz w:val="40"/><w:szCs w:val="40"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="320" w:after="120"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:color w:val="185748"/><w:sz w:val="28"/><w:szCs w:val="28"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="100"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:sz w:val="24"/><w:szCs w:val="24"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="160" w:after="60"/><w:outlineLvl w:val="2"/></w:pPr><w:rPr><w:b/><w:color w:val="555555"/><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="SourceTitle"><w:name w:val="Source title"/><w:basedOn w:val="Normal"/><w:next w:val="Quote"/><w:pPr><w:keepNext/><w:spacing w:before="200" w:after="60"/></w:pPr><w:rPr><w:b/><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Quote"><w:name w:val="Quote"/><w:basedOn w:val="Normal"/><w:pPr><w:pBdr><w:left w:val="single" w:sz="12" w:space="8" w:color="BBBBBB"/></w:pBdr><w:ind w:left="397"/></w:pPr><w:rPr><w:color w:val="333333"/><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Working"><w:name w:val="Working"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="40"/><w:ind w:left="397"/></w:pPr><w:rPr><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Meta"><w:name w:val="Meta"/><w:basedOn w:val="Normal"/><w:rPr><w:color w:val="666666"/><w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr></w:style>
</w:styles>'''

_TYPES = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/><Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/></Types>'''

_RELS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/><Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/></Relationships>'''

_DOCUMENT_RELS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>'''

_APP = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>Nyaymalaw</Application></Properties>'''


def _core(title, created):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties '
            'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{escape(_NOT_XML.sub("", title))}</dc:title><dc:creator>Nyaymalaw</dc:creator>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{created}</dcterms:created></cp:coreProperties>')


def docx(note, saved_at):
    """The note as a Word file; the same note always gives the same bytes."""
    return word_file(_document_xml(note), note["file_name"], saved_at)


def word_file(document, title, saved_at):
    """A Word file of document (document_xml) in this file's styles, titled title and dated saved_at - the moment what it holds was
    saved, never the moment it is made - so that the same document always gives the same bytes."""
    created = datetime.fromisoformat(saved_at).astimezone(IST).strftime("%Y-%m-%dT%H:%M:%S+05:30")
    parts = [("[Content_Types].xml", _TYPES), ("_rels/.rels", _RELS),
             ("word/_rels/document.xml.rels", _DOCUMENT_RELS), ("word/document.xml", document),
             ("word/styles.xml", _STYLES), ("docProps/core.xml", _core(title, created)), ("docProps/app.xml", _APP)]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in parts:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, text.encode("utf-8"))
    return out.getvalue()
