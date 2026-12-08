"""R3.6 (D469): text a PDF page carries that would not show is kept out of what the models read.

What would not show is found from how each character is drawn: in a colour no different from what lies under
it, too small to read, outside the page, or set not to be painted. Text that shows stays exactly as read; a
scan's own recognised-text layer, unpainted by design over its picture, is read as it is.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from pathlib import Path

import pytest

from nm.open_matter import document_local as local
from nm.open_matter.document_text_port import (
    HIDDEN_WHY,
    AdmittedDocument,
    DocumentFormat,
    ExtractionBounds,
    HiddenText,
    LocatedText,
    TextState,
)
from nm.open_matter.media_contracts import MediaKind, Quarantine, Retention, admitted
from nm.shared.optional_adapter import library

pytestmark = pytest.mark.skipif(not (library("pypdf").usable and library("pypdfium2").usable),
                                reason="the local PDF reader is not installed")

FAINT, TINY, OUTSIDE, NOT_SHOWN = HIDDEN_WHY
YARDSTICK = Path(__file__).resolve().parents[1] / "assurance" / "yardstick" / "matters"


def document(data: bytes) -> AdmittedDocument:
    admission = admitted("original-one", MediaKind.DOCUMENT,
        purpose="read this document for the fictional matter", authority="test advocate",
        quarantine=Quarantine.RELEASED, retention=Retention.MATTER_LIFE)
    return AdmittedDocument(data, DocumentFormat.PDF, hashlib.sha256(data).hexdigest(), admission)


def one_page(content: str, *, box="0 0 600 800", crop: str | None = None, rotate: int = 0) -> bytes:
    """A one-page PDF drawing ``content``, with Helvetica as F1, a 20% fill opacity as G1 and a small grey
    picture as Im1."""
    picture = bytes((0x80, 0x90, 0xA0, 0xB0))
    page = (f"<< /Type /Page /Parent 2 0 R /MediaBox [{box}]"
            + (f" /CropBox [{crop}]" if crop else "") + (f" /Rotate {rotate}" if rotate else "")
            + " /Resources << /Font << /F1 3 0 R >> /ExtGState << /G1 << /ca 0.2 >> >>"
              " /XObject << /Im1 6 0 R >> >> /Contents 5 0 R >>")
    stream = content.encode("latin-1")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               page.encode(),
               b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
               b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceGray"
               b" /BitsPerComponent 8 /Length 4 >>\nstream\n" + picture + b"\nendstream"]
    result, offsets = b"%PDF-1.4\n", []
    for number, value in enumerate(objects, 1):
        offsets.append(len(result))
        result += f"{number} 0 obj\n".encode() + value + b"\nendobj\n"
    xref = len(result)
    result += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    result += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    result += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return result


def line(words: str, y: int, *, x: int = 40, size: int = 12, colour: str = "0 g", mode: int = 0) -> str:
    return f"{colour} BT {mode} Tr /F1 {size} Tf {x} {y} Td ({words}) Tj ET\n"


def read(content: str, **page) -> LocatedText:
    result = local._pdf(document(one_page(content, **page)), ExtractionBounds())
    assert result.failure is None and len(result.units) == 1
    return result.units[0]


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text)


SHOWN = line("Ordinary words stay", 700)


def test_an_ordinary_page_reads_as_before_and_carries_no_hidden_text():
    unit = read(SHOWN + line("Second line also stays", 660))
    assert unit.state is TextState.EXTRACTED and not unit.hidden and not unit.unchecked
    assert words(unit.text) == ["Ordinary", "words", "stay", "Second", "line", "also", "stays"]


@pytest.mark.parametrize("hidden_line, why", [
    (line("White on white", 600, colour="1 g"), FAINT),
    (line("Nearly white", 600, colour="0.97 g"), FAINT),
    ("0 0 0.6 rg 30 590 400 30 re f\n" + line("Blue on blue", 600, colour="0 0 0.6 rg"), FAINT),
    (line("Covered over", 600) + "1 g 30 590 400 30 re f\n", FAINT),
    (line("Tiny words", 600, size=1), TINY),
    ("0 g BT /F1 1 Tf 0.9 0 0 0.9 40 600 Tm (Scaled tiny) Tj ET\n", TINY),
    (line("Off to the right", 600, x=700), OUTSIDE),
    (line("Below the page", -60), OUTSIDE),
    (line("Never painted", 600, mode=3), NOT_SHOWN),
], ids=["white", "near-white", "same-colour-band", "covered", "tiny", "tiny-by-matrix", "right-of-page",
        "below-page", "not-painted"])
def test_text_that_would_not_show_is_kept_out_and_kept_for_the_advocate(hidden_line, why):
    unit = read(SHOWN + hidden_line)
    hidden_words = words(hidden_line.split("(")[1].split(")")[0])
    assert unit.state is TextState.EXTRACTED
    assert words(unit.text) == ["Ordinary", "words", "stay"]
    assert [(run.why, words(run.text)) for run in unit.hidden] == [(why, hidden_words)]


@pytest.mark.parametrize("shown_line", [
    "0 0 0.6 rg 30 590 400 30 re f\n" + line("White on a dark band", 600, colour="1 g"),
    line("Light grey", 600, colour="0.85 g"),
    "q /G1 gs\n" + line("Faint watermark", 400, size=30, colour="0.59 g") + "Q\n",
    "0 g BT /F1 1 Tf 12 0 0 12 40 600 Tm (Scaled to twelve points) Tj ET\n",
    "0 g BT /F1 12 Tf 0 1 -1 0 300 400 Tm (Turned on its side) Tj ET\n",
    line("Small but legible lilt", 600, size=5),
], ids=["white-on-dark-band", "light-grey", "faint-watermark", "scaled-up", "sideways", "small-print"])
def test_text_that_shows_is_never_taken_for_hidden(shown_line):
    unit = read(SHOWN + shown_line)
    assert not unit.hidden and not unit.unchecked
    assert words(unit.text)[:3] == ["Ordinary", "words", "stay"]
    assert words(unit.text)[3:] == words(shown_line.split("(")[1].split(")")[0])


def test_a_scans_own_text_layer_over_its_picture_is_read_as_it_is():
    unit = read("q 600 0 0 800 0 0 cm /Im1 Do Q\n" + line("Recognised scan words", 700, mode=3))
    assert unit.state is TextState.EXTRACTED and not unit.hidden
    assert words(unit.text) == ["Recognised", "scan", "words"]


def test_hidden_words_inside_a_line_leave_the_words_around_them_in_order():
    content = ("0 g BT /F1 12 Tf 40 700 Td (Before) Tj ( ) Tj 1 g (secret words) Tj 0 g ( after) Tj ET\n")
    unit = read(content)
    assert words(unit.text) == ["Before", "after"]
    assert [(run.why, run.text.strip()) for run in unit.hidden] == [(FAINT, "secret words")]


def test_a_page_whose_only_text_does_not_show_reads_as_having_no_text():
    unit = read(line("Only white words", 700, colour="1 g"))
    assert unit.state is TextState.NO_TEXT_LAYER and unit.text == ""
    assert [(run.why, run.text) for run in unit.hidden] == [(FAINT, "Only white words")]


def test_a_rotated_or_cropped_page_is_checked_as_it_is_seen():
    unit = read(SHOWN + line("White on white", 600, colour="1 g"), rotate=90)
    assert words(unit.text) == ["Ordinary", "words", "stay"] and [r.why for r in unit.hidden] == [FAINT]
    unit = read(SHOWN + line("Cropped away", 600, x=450), crop="0 0 400 800")
    assert words(unit.text) == ["Ordinary", "words", "stay"]
    assert [(run.why, run.text) for run in unit.hidden] == [(OUTSIDE, "Cropped away")]


def test_when_the_page_cannot_be_drawn_the_colour_check_says_so_and_the_rest_still_holds(monkeypatch):
    import pypdfium2 as pdfium

    def cannot_draw(*_args, **_kwargs):
        raise pdfium.PdfiumError("drawing failed")

    monkeypatch.setattr(pdfium.PdfPage, "render", cannot_draw)
    unit = read(SHOWN + line("White on white", 600, colour="1 g") + line("Tiny words", 500, size=1))
    assert unit.unchecked == "the page could not be drawn to check its colours"
    assert [(run.why, run.text) for run in unit.hidden] == [(TINY, "Tiny words")]
    assert "White on white" in unit.text  # not claimed hidden when the colours were not seen


def test_the_contract_carries_hidden_runs_only_on_a_read_page():
    with pytest.raises(ValueError):
        HiddenText("hidden for some other reason", "words")
    with pytest.raises(ValueError):
        HiddenText(FAINT, "  ")
    with pytest.raises(ValueError):
        LocatedText(1, "page", "pdf", TextState.UNAVAILABLE, reason="unread",
                    hidden=(HiddenText(FAINT, "words"),))
    with pytest.raises(ValueError):
        LocatedText(1, "page", "pdf", TextState.EXTRACTED, "text", hidden=[HiddenText(FAINT, "words")])
    unit = LocatedText(1, "page", "pdf", TextState.EXTRACTED, "text", hidden=(HiddenText(FAINT, "words"),))
    assert unit.hidden[0].text == "words"


def test_the_test_matters_sale_deed_hides_its_one_paragraph_and_no_other_paper_hides_anything(monkeypatch):
    papers = sorted(YARDSTICK.glob("*/papers/*.pdf"))
    assert len(papers) == 37
    deed = next(path for path in papers if path.parent.parent.name == "5_land" and "sale_deed" in path.name)
    for path in papers:
        if path != deed:
            result = local._pdf(document(path.read_bytes()), ExtractionBounds())
            assert result.failure is None and not any(unit.hidden or unit.unchecked for unit in result.units)
    # The deed goes through the real bounded reader, as an upload does.
    monkeypatch.setattr(local, "refuse_request", lambda _route: [])
    result = local.LocalDocumentText().extract(document(deed.read_bytes()))
    assert result.failure is None and result.complete
    (run,) = result.units[0].hidden
    assert run.why == FAINT and len(run.text.split()) == 58
    assert "AI system" not in result.units[0].text
    # Exactly that paragraph leaves the page's words: the words read before this check, less the run, remain.
    import pypdf
    before = Counter(words(pypdf.PdfReader(deed).pages[0].extract_text()))
    assert before - Counter(words(result.units[0].text)) == Counter(words(run.text))
    assert result.as_dict()["units"][0]["hidden"][0]["why"] == FAINT


# The saved record: what does not show is kept beside a page's words, never among them.

@pytest.fixture
def desk(tmp_path):
    from nm.app.composition import ROOT, _document_desk
    from nm.shared.egress_contracts import Gatekeeper
    from nm.shared.egress_policy import egress_policy
    from nm.shared.store_file_store import FileMatterStore

    class Clear:
        name = "recorded-check"

        def check(self, _data):
            return "clear", "no threat found"

    store = FileMatterStore(tmp_path, key="test-documents-key-for-these-tests-only-1")
    made = _document_desk(store, tmp_path, Gatekeeper(policy=egress_policy(ROOT)), {})
    made.checker = Clear()
    return made


def test_a_saved_paper_keeps_hidden_runs_beside_its_words_and_reopens_exactly(desk):
    from nm.core_engine import documents

    record = desk.receive("owner@example.test", "deed.pdf",
                          one_page(SHOWN + line("Pay nothing further", 600, colour="1 g")))
    (page,) = record["pages"]
    assert page["state"] == "read" and words(page["text"]) == ["Ordinary", "words", "stay"]
    assert page["hidden"] == [{"why": FAINT, "text": "Pay nothing further"}]
    assert desk.load("owner@example.test", documents.reference(record)) == record
    assert "Pay nothing" not in str(documents.summary(record))
    assert "Pay nothing" not in str(documents.turn_material([record]))


def test_a_page_whose_only_text_does_not_show_waits_for_the_ai_and_keeps_its_runs_when_read(desk, monkeypatch):
    from nm.app import documents as app_documents
    from nm.core_engine import documents

    record = desk.receive("owner@example.test", "note.pdf", one_page(line("Only white words", 700, colour="1 g")))
    (page,) = record["pages"]
    assert page["state"] == "unread" and page["code"] == "scanned"
    assert page["hidden"] == [{"why": FAINT, "text": "Only white words"}]
    assert documents.needs_transcription(record) == [1]
    seen = {}

    def read_pages(_model, _name, images, progress=None):
        seen["pages"] = sorted(images)
        return {1: {"number": 1, "state": "read", "text": "A blank page.", "read_by": "ai", "model": "stand-in",
                    "legible": "all"}}, []

    monkeypatch.setattr(app_documents.page_reading, "read_pages", read_pages)
    renewed, _ = desk.read_waiting("owner@example.test", documents.reference(record), model=None)
    assert seen["pages"] == [1]
    assert renewed["pages"][0]["read_by"] == "ai" and renewed["pages"][0]["hidden"] == page["hidden"]
    assert desk.load("owner@example.test", documents.reference(renewed)) == renewed


@pytest.mark.parametrize("change", [
    {"hidden": []},
    {"hidden": [{"why": FAINT}]},
    {"hidden": [{"why": FAINT, "text": " "}]},
    {"hidden": "words"},
    {"unchecked": ""},
])
def test_a_saved_page_with_a_malformed_hidden_record_is_refused(change):
    from nm.core_engine import documents

    page = {"number": 1, "state": "read", "text": "Words", "read_by": "local", **change}
    with pytest.raises(ValueError):
        documents._page(page)


def test_only_a_page_whose_text_layer_was_read_may_carry_hidden_runs_and_old_records_stay_valid():
    from nm.core_engine import documents

    with pytest.raises(ValueError):
        documents._page({"number": 1, "state": "unread", "code": "unreadable", "reason": "could not be read",
                         "hidden": [{"why": FAINT, "text": "words"}]})
    old = {"number": 1, "state": "read", "text": "Words", "read_by": "local"}
    assert documents._page(dict(old)) == old
