"""Documents an advocate adds: what a received document records and what reaches a
question (owner decisions, 15 Oct 2026). No storage, network or model here.

A document is read only after the malware check clears it. Every page keeps its own
text and who read it (this installation's reader, or the AI for a scanned page); a
page not read keeps its reason. The material a question receives is the documents
sent with it, page by page and apart from what the advocate reports. Nothing is cut
silently: documents too large for one question are refused plainly.

A voice note is received the same way (owner decisions, 15 Oct 2026): its one unit
is the recording, transcribed by the AI; video is not read.
"""
from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy

CONTRACT = "core_document_v1"
MAX_BYTES = 16 * 1024 * 1024
#: A recording may be as large as the transcription service takes.
MAX_AUDIO_BYTES = 25 * 1024 * 1024
#: Recordings by format, with the media type the transcription service is told.
AUDIO = {"mp3": "audio/mpeg", "m4a": "audio/mp4", "wav": "audio/wav", "webm": "audio/webm"}
#: The page text one question may carry from its documents.
MAX_TURN_CHARACTERS = 400_000
#: Documents one message can carry.
MAX_TURN_DOCUMENTS = 10
FORMATS = ("pdf", "docx", "text", "image", *AUDIO)
CHECK_STATES = ("clear", "held", "unavailable")
#: Plan AN.60 (D280): a paper the malware check could not be made of - no checker runs just now. It is kept sealed and read once a
#: later check clears it; until then nothing of it is read, shown or sent.
UNCHECKED = "unavailable"


class DocumentRefused(ValueError):
    """The advocate is told plainly why a document was not taken or not used."""


def document_name(raw):
    """The file's own name as the advocate's computer gave it, without any folder."""
    name = re.split(r"[\\/]", raw or "")[-1].strip()
    if not name or len(name) > 200 or any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
        raise DocumentRefused("A document needs its file name (at most 200 characters).")
    return name


def max_bytes(fmt):
    return MAX_AUDIO_BYTES if fmt in AUDIO else MAX_BYTES


def document_format(name, data):
    """'pdf', 'docx', 'text', 'image' or a recording's format from the file's own
    signature, else None. A video container is not taken as a recording."""
    lowered = (name or "").lower()
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "wav"
    if data.startswith(b"ID3") or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0
                                   and lowered.endswith(".mp3")):
        return "mp3"
    if data[4:8] == b"ftyp" and lowered.endswith(".m4a"):
        return "m4a"
    if data.startswith(b"\x1aE\xdf\xa3") and lowered.endswith(".webm"):
        return "webm"
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04") and lowered.endswith(".docx"):
        return "docx"
    if data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff"):
        return "image"
    if lowered.endswith(".txt"):
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return None
        return "text"
    return None


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def _set_aside(page):
    """A page's text that would not show, and why that check could not be made, where present (R3.6): checked here and set
    aside, so the rest of the page is checked as before. Such text is never the page's text."""
    if "hidden" in page and (not isinstance(page["hidden"], list) or not page["hidden"] or not all(
            isinstance(run, dict) and set(run) == {"why", "text"}
            and all(isinstance(run[key], str) and run[key].strip() for key in run) for run in page["hidden"])):
        raise ValueError("A page's text that does not show is kept run by run, each with why it does not show")
    if "unchecked" in page and (not isinstance(page["unchecked"], str) or not page["unchecked"].strip()):
        raise ValueError("A page whose text could not be checked for what does not show says why")
    if ("hidden" in page or "unchecked" in page) and page.get("state") == "unread" and page.get("code") != "scanned":
        raise ValueError("Only a page whose text layer was read carries what in it does not show")
    return {key: value for key, value in page.items() if key not in ("hidden", "unchecked")}


def _page(page):
    if (not isinstance(page, dict) or type(page.get("number")) is not int or page["number"] < 1
            or page.get("state") not in ("read", "unread")):
        raise ValueError("A document page needs its number and whether it was read")
    _checked_page(_set_aside(page))
    return page


def _checked_page(page):
    if page["state"] == "read":
        if (not isinstance(page.get("text"), str) or not page["text"].strip()
                or page.get("read_by") not in ("local", "ai")):
            raise ValueError("A read page carries its text and who read it")
        if page["read_by"] == "local" and set(page) != {"number", "state", "text", "read_by"}:
            raise ValueError("A page read here carries only its text")
        # A page the AI read keeps which model read it, how much was legible and any note - and, where it was read again
        # against its image (plan AN.28, piece 4a), its first reading beside the second.
        if page["read_by"] == "ai" and (
                not {"number", "state", "text", "read_by", "model", "legible"} <= set(page)
                <= {"number", "state", "text", "read_by", "model", "legible", "note", "first_reading"}
                or not isinstance(page["model"], str) or not page["model"].strip()
                or page["legible"] not in ("all", "part")
                or ("note" in page and (not isinstance(page["note"], str) or not page["note"].strip()))
                or ("first_reading" in page and (not isinstance(page["first_reading"], str)
                                                 or not page["first_reading"].strip()))):
            raise ValueError("A page the AI read carries the model, its legibility and any note")
    elif (set(page) != {"number", "state", "code", "reason"} or not str(page["reason"]).strip()
          or page["code"] not in ("scanned", "audio", "unreadable", "not_checked")):
        raise ValueError("An unread page carries why it was not read")


def receipt(*, document_id, name, fmt, sha256, size, received_at, check, pages, observed_pages, failure=None):
    """The immutable record of one received document; its digest names it."""
    if fmt not in FORMATS or not isinstance(name, str) or not name.strip():
        raise ValueError("A document needs its name and a supported format")
    if (not isinstance(check, dict) or set(check) != {"state", "reason", "checker"}
            or check["state"] not in CHECK_STATES or not str(check["reason"]).strip()):
        raise ValueError("A document needs its malware-check outcome")
    if check["state"] != "clear" and pages:
        raise ValueError("Nothing is read from a document the malware check did not clear")
    numbers = [page["number"] for page in pages]
    if len(numbers) != len(set(numbers)) or numbers != sorted(numbers):
        raise ValueError("Document pages are listed once each, in order")
    return {"contract": CONTRACT, "document_id": document_id, "name": name.strip(), "format": fmt,
            "sha256": sha256, "size": size, "received_at": received_at, "check": deepcopy(check),
            "observed_pages": observed_pages, "pages": [_page(deepcopy(p)) for p in pages],
            "failure": failure}


def reference(record):
    """What the browser holds and sends back: the document and its exact record."""
    return f"{record['document_id']}-{_digest(record)}"


def checked(record, ref):
    """A stored record is used only if it is exactly the one its reference names."""
    if (not isinstance(record, dict) or record.get("contract") != CONTRACT
            or reference(record) != ref):
        raise DocumentRefused("This document's saved record could not be verified.")
    receipt(**{key: record[key] for key in ("document_id", "name", "sha256", "size", "received_at",
                                            "check", "pages", "observed_pages", "failure")},
            fmt=record["format"])
    return deepcopy(record)


def needs_transcription(record):
    """What waits for the AI (owner decisions, 15 Oct 2026): scanned pages to read, or
    a recording to transcribe."""
    return [page["number"] for page in record["pages"]
            if page["state"] == "unread" and page["code"] in ("scanned", "audio")]


def summary(record):
    """What the advocate is shown about a document, without its text."""
    read = [page for page in record["pages"] if page["state"] == "read"]
    unread = [{"number": page["number"], "reason": page["reason"]} for page in record["pages"]
              if page["state"] == "unread"]
    if record["check"]["state"] == UNCHECKED:
        state = "unchecked"
    elif record["check"]["state"] != "clear":
        state = "held"
    elif not read:
        state = "not_read"
    elif unread or record["failure"]:
        state = "partly_read"
    else:
        state = "read"
    return {"document_ref": reference(record), "name": record["name"], "format": record["format"],
            "recording": record["format"] in AUDIO,
            "state": state, "check": deepcopy(record["check"]), "pages_total": record["observed_pages"],
            "pages_read": len(read), "pages_read_by_ai": sum(page["read_by"] == "ai" for page in read),
            "pages_partly_legible": sum(page.get("legible") == "part" for page in read),
            "waiting_for_ai": len(needs_transcription(record)),
            "unread": unread, "failure": record["failure"]}


def turn_material(records):
    """The documents one question carries, page by page, with the pages not read and why.

    Refused, never cut: a document the malware check did not clear, more than ten
    documents, or more page text than one question can carry."""
    if len(records) > MAX_TURN_DOCUMENTS:
        raise DocumentRefused(f"At most {MAX_TURN_DOCUMENTS} documents can be sent with one message.")
    if len({record["document_id"] for record in records}) != len(records):
        raise DocumentRefused("The same document was attached twice.")
    material, total = [], 0
    for record in records:
        if record["check"]["state"] == UNCHECKED:
            raise DocumentRefused(f'"{record["name"]}" could not be checked for malware yet, so it is not read. It is kept: '
                                  "send it again once the check is running.")
        if record["check"]["state"] != "clear":
            raise DocumentRefused(f'"{record["name"]}" was not cleared by the malware check, so it is not read.')
        # A page's first reading stays with the document (piece 4a): the question carries the page's text as it was read last.
        # Text that does not show stays with the document too, never among what the question carries; the question carries only
        # that the page has some (R3.6, R3.1).
        pages = [{**{key: value for key, value in page.items() if key not in ("state", "first_reading", "hidden", "unchecked")},
                  **_hides(page)} for page in record["pages"] if page["state"] == "read"]
        total += sum(len(page["text"]) for page in pages)
        material.append({"document_ref": reference(record), "name": record["name"], "pages": pages,
                         "unread": [{"number": page["number"], "reason": page["reason"], **_hides(page)}
                                    for page in record["pages"] if page["state"] == "unread"],
                         # Only a recording says so: earlier saved documents keep their shape.
                         **({"recording": True} if record["format"] in AUDIO else {})})
    if total > MAX_TURN_CHARACTERS:
        raise DocumentRefused("These documents are too long to read for one question "
                              f"({total:,} characters; the limit is {MAX_TURN_CHARACTERS:,}). "
                              "Send fewer, or the relevant pages.")
    return checked_material(material)


def _hides(page):
    """A saved page's mark that its text layer carries text that does not show (R3.6): the mark only, never that text."""
    return {"hidden_text": True} if page.get("hidden") else {}


def _marked(page):
    """A question's page without its mark of text that does not show, which may only be True; ValueError otherwise."""
    if "hidden_text" in page and page["hidden_text"] is not True:
        raise ValueError("A page's mark of text that does not show is True or absent")
    return {key: value for key, value in page.items() if key != "hidden_text"}


def checked_material(material):
    """A saved question's documents, exactly in the shape turn_material gives them."""
    if not isinstance(material, list) or not material:
        raise ValueError("A question's documents are a nonempty list")
    for document in material:
        if (not isinstance(document, dict)
                or set(document) - {"recording"} != {"document_ref", "name", "pages", "unread"}
                or document.get("recording", True) is not True
                or not isinstance(document["name"], str) or not document["name"].strip()
                or not isinstance(document["document_ref"], str) or not document["document_ref"].startswith("doc_")
                or not isinstance(document["pages"], list) or not isinstance(document["unread"], list)):
            raise ValueError("A question's document carries its reference, name, pages and unread pages")
        numbers = []
        for page in document["pages"]:
            _page({**_marked(page), "state": "read"})
            numbers.append(page["number"])
        for page in document["unread"]:
            if (not isinstance(page, dict) or set(_marked(page)) != {"number", "reason"} or type(page["number"]) is not int
                    or page["number"] < 1 or not isinstance(page["reason"], str) or not page["reason"].strip()):
                raise ValueError("An unread page carries its number and why")
            numbers.append(page["number"])
        if len(numbers) != len(set(numbers)):
            raise ValueError("A page is listed once")
    return deepcopy(material)
