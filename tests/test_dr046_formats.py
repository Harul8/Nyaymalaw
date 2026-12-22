"""DR-046: papers in more formats, up to 10 MB, the pages that need a model read by the worker before the lead starts."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import subprocess
import zipfile
from types import SimpleNamespace

import pytest

from nm import paper_reader
from nm.engine import lead
from nm.engine.instructions import LEAD, PAGE_READER, TRANSCRIBER
from nm.paper_reader import PART, Clearance, MediaReading, Reader, formats, live
from nm.paper_reader.formats import Ffmpeg, kind_of
from nm.shared import identifiers
from nm.shared.failures import Failure
from tests.test_s35_intake import _append, _exercise, _pdf, _request, _scope

pytestmark = pytest.mark.skipif(not live.FFMPEG.is_file(), reason="the project's own ffmpeg (DR-046) is not in .tools/ffmpeg")


def _ffmpeg(*arguments):
    done = subprocess.run([str(live.FFMPEG), "-hide_banner", "-loglevel", "error", "-y", *arguments, "-f", arguments[-1], "pipe:1"][:-3]
                          + ["pipe:1"], capture_output=True, check=True)
    return done.stdout


def _made(*arguments, ending, folder):
    file = folder / f"made.{ending}"
    subprocess.run([str(live.FFMPEG), "-hide_banner", "-loglevel", "error", "-y", *arguments, str(file)], check=True, capture_output=True)
    return file.read_bytes()


def _word(*paragraphs, hidden=""):
    made = io.BytesIO()
    body = "".join(f"<w:p><w:r><w:t>{words}</w:t></w:r></w:p>" for words in paragraphs)
    body += f"<w:p><w:r><w:rPr><w:vanish/></w:rPr><w:t>{hidden}</w:t></w:r></w:p>" if hidden else ""
    with zipfile.ZipFile(made, "w") as package:
        package.writestr("[Content_Types].xml", "<Types/>")
        package.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                                              f"<w:body>{body}</w:body></w:document>")
    return made.getvalue()


def _reader(tmp_path, approved=None):
    return Reader(approved, lambda data: Clearance(hashlib.sha256(data).hexdigest(), "s", "p", "clean"), scanner="s", policy="p",
                  cite=live.cite, deferred=True, ffmpeg=Ffmpeg(live.FFMPEG, tmp_path / "work"))


@pytest.fixture
def samples(tmp_path):
    photo = _made("-f", "lavfi", "-i", "color=c=white:s=1600x1200", "-frames:v", "1", ending="jpg", folder=tmp_path)
    call = _made("-f", "lavfi", "-i", "sine=frequency=440:duration=125", "-c:a", "libmp3lame", "-b:a", "48k", ending="mp3", folder=tmp_path)
    # A video whose index stands at its end, as a phone's often does: it cannot be read from a stream, only from a file.
    site = _made("-f", "lavfi", "-i", "testsrc=size=160x120:rate=5:duration=4", "-f", "lavfi", "-i", "sine=duration=4", "-c:v", "mpeg4",
                 "-c:a", "aac", ending="mov", folder=tmp_path)
    return {"photo": photo, "call": call, "site": site, "word": _word("Sale deed between the parties.", "Plot 17.", hidden="not shown"),
            "text": "Notice dated 3 March 2026.\r\n\r\nThe tenant shall vacate within thirty days.\n".encode("utf-8"),
            "pdf": _pdf("A notice that is on no list of approved files.", "Its second page.")}


def test_each_kind_is_told_by_its_bytes_and_anything_else_is_refused(samples, tmp_path):
    assert {name: kind_of(data) for name, data in samples.items()} == {
        "photo": "picture", "call": "sound", "site": "video", "word": "word", "text": "text", "pdf": "pdf"}
    reader = _reader(tmp_path)
    for refused in (b"MZ\x90\x00\x03 a program", b"\x00\x01\x02 bytes", b"PK\x03\x04 a zip with no document", "caf\u00e9".encode("latin-1")):
        with pytest.raises(Failure) as kind:
            reader.check(refused, hashlib.sha256(refused).hexdigest())
        assert kind.value.code == "paper.kind_not_read"
    # Without ffmpeg, a picture or a recording is refused rather than taken and left unread.
    bare = Reader(None, reader.scan, scanner="s", policy="p", cite=live.cite, deferred=True)
    with pytest.raises(Failure):
        bare.check(samples["photo"], hashlib.sha256(samples["photo"]).hexdigest())
    too_big = b"%PDF-" + b" " * paper_reader.LIMIT + b"%%EOF"
    with pytest.raises(Failure) as size:
        reader.check(too_big, hashlib.sha256(too_big).hexdigest())
    assert size.value.code == "handover.refused" and paper_reader.LIMIT == 10 * 1024 * 1024 and PART == 512 * 1024


def test_code_reads_text_and_leaves_pictures_and_recordings_waiting(samples, tmp_path):
    reader = _reader(tmp_path)
    read = {}
    for name, data in samples.items():
        proof = reader.check(data, hashlib.sha256(data).hexdigest())
        read[name] = (proof, reader.read(data, proof))
    # A text PDF keeps the label it had before DR-046, so that papers cleared then are still found to be the same.
    assert read["pdf"][0]["reading"] == "visible-text-2" and read["word"][0]["reading"] == "word-1"
    assert [page["text"] for page in read["pdf"][1]] == ["A notice that is on no list of approved files.", "Its second page."]
    assert [page["text"] for page in read["word"][1]] == ["Sale deed between the parties.\nPlot 17."]
    assert [page["text"] for page in read["text"][1]] == ["Notice dated 3 March 2026.\n\nThe tenant shall vacate within thirty days."]
    assert all(page["status"] == "read" and page["quote"] for name in ("pdf", "word", "text") for page in read[name][1])
    photo, = read["photo"][1]
    assert photo == {"text": "", "status": "unread", "reason": paper_reader.WAITING["page"], "waiting": "page", "quote": ""}
    # A recording is cut into minutes, a moment of context either side, read at 16 kHz.
    parts = read["call"][1]
    assert [(part["start_frame"], part["end_frame"]) for part in parts] == [(0, 960000), (960000, 1920000), (1920000, 2000000)]
    assert all(part["waiting"] == "recording" and part["sample_rate"] == 16000 and "audio" not in part for part in parts)
    assert parts[1]["context_start"] == 960000 - 4000 and parts[1]["context_end"] == 1920000 + 4000
    assert [part["waiting"] for part in read["site"][1]] == ["recording"]


def test_the_worker_gets_each_waiting_item_and_a_reading_is_checked_before_it_is_kept(samples, tmp_path):
    reader = _reader(tmp_path)
    data = samples["call"]
    proof = reader.check(data, hashlib.sha256(data).hexdigest())
    parts = reader.read(data, proof)
    sound = reader.recording(data, proof, parts[2])
    import wave
    with wave.open(io.BytesIO(sound)) as part:
        assert (part.getframerate(), part.getnchannels(), part.getnframes()) == (16000, 1, 2000000 - 1920000 + 4000)
    picture = reader.picture(samples["photo"], reader.check(samples["photo"], hashlib.sha256(samples["photo"]).hexdigest()), 0)
    assert picture.startswith(b"\xff\xd8\xff")
    page = dict(parts[0])
    reader.fill(page, MediaReading("The tenant said the keys were returned.", "read"), proof["digest"], 0)
    assert page["status"] == "read" and page["quote"] == "The tenant said the keys were returned." and "waiting" not in page
    for wrong in (MediaReading("", "read"), MediaReading("words", "uncertain"), MediaReading("x" * 12001, "read")):
        with pytest.raises(Failure):
            reader.fill(dict(parts[1]), wrong, proof["digest"], 1)
    with pytest.raises(Failure):  # a page must come with the picture that was read
        reader.fill({"text": "", "status": "unread", "reason": "r", "waiting": "page"}, MediaReading("words", "read"), proof["digest"], 0)
    with pytest.raises(Failure):  # and what has been read is not read again
        reader.fill(page, MediaReading("other words", "read"), proof["digest"], 0)


def test_a_scanned_pdf_is_counted_at_upload_and_its_pictures_are_made_by_the_worker(samples, tmp_path):
    import pypdfium2 as pdfium
    (tmp_path / "photo.jpg").write_bytes(samples["photo"])
    made = pdfium.PdfDocument.new()
    for _ in range(3):
        page = made.new_page(595, 842)
        image = pdfium.PdfImage.new(made)
        image.load_jpeg(str(tmp_path / "photo.jpg"), inline=False)
        image.set_matrix(pdfium.PdfMatrix().scale(595, 800))
        page.insert_obj(image)
        page.gen_content()
    kept = io.BytesIO()
    made.save(kept)
    data = kept.getvalue()
    reader = _reader(tmp_path)
    proof = reader.check(data, hashlib.sha256(data).hexdigest())
    pages = reader.read(data, proof)
    assert [page["waiting"] for page in pages] == ["page"] * 3 and not any("image" in page for page in pages)
    assert reader.picture(data, proof, 2).startswith(b"\xff\xd8\xff")


@pytest.fixture
def matter(tmp_path, samples):
    """An advocate's message with a photograph and a recording, through the store as the page sends it, and the turn claimed."""
    with _exercise(tmp_path, documents=(samples["photo"], samples["call"]), deferred=True,
                   ffmpeg=Ffmpeg(live.FFMPEG, tmp_path / "work")) as case:
        scope = _scope(case, samples["photo"])
        files = [{"length": len(samples[name]), "digest": hashlib.sha256(samples[name]).hexdigest()} for name in ("photo", "call")]
        set_scope = {key: value for key, value in scope.items() if key not in ("length", "digest")}
        started = case.store.paper_set_start(**set_scope, files=files, request=_request())
        for paper, name in zip(started["papers"], ("photo", "call")):
            data = samples[name]
            one = dict(set_scope, paper=paper, length=len(data), digest=hashlib.sha256(data).hexdigest())
            _append(case, one, data)
            assert case.store.paper_finalise(**one, request=_request())["state"] == "cleared"
        sent = case.store.paper_set_submit(**set_scope, root=started["root"], papers=started["papers"],
                                           words="Please read the receipt and the call.", request=_request())
        case.matter, case.turn = sent["matter"], sent["turn"]
        case.hold = case.store.claim(account=case.account, turn=sent["turn"], worker=identifiers.new("job"), seconds=120)["hold"]
        yield case


def _turn(case, answers):
    asked = []

    def call_model(**call):
        asked.append(call)
        return answers(call)
    using = SimpleNamespace(store=case.store, settings=None, setting=LEAD, page_reader=PAGE_READER, transcriber=TRANSCRIBER,
                            call_model=call_model, may_i_go_on=lambda **_: {"answer": "go on"}, before_issue=None, before_model=None)
    return lead._Turn(using, account=case.account, matter=case.matter, turn=case.turn, hold=case.hold), asked


def test_before_the_lead_starts_each_waiting_page_and_part_is_read_once_and_kept(matter):
    case = matter
    waiting = case.store.papers_waiting(account=case.account, turn=case.turn, hold=case.hold)["waiting"]
    assert [(item["anchor"], item["kind"]) for item in waiting] == [("D1.1", "page"), ("D2.1", "recording"), ("D2.2", "recording"),
                                                                    ("D2.3", "recording")]

    def answers(call):
        if call["job"] == "page_reader":
            assert base64.b64decode(call["image"]).startswith(b"\xff\xd8\xff") and json.loads(call["shape"])["required"]
            words = json.dumps({"text": "RECEIPT No 42\nReceived Rs. 5,00,000 [?]", "status": "uncertain", "reason": "The amount is faint."})
            return {"output": words, "asks": [], "working": "[]", "model": "gpt-6-luna", "tokens_in": 900, "tokens_out": 40, "cost": 110}
        assert call["job"] == "transcriber" and call["model"] == "transcribe" and base64.b64decode(call["recording"])[:4] == b"RIFF"
        minute = call["step"].rsplit("/", 1)[1]
        return {"output": "" if minute == "3" else f"Minute {minute} of the call.", "asks": [], "working": "[]", "model": "gpt-transcribe",
                "tokens_in": 0, "tokens_out": 0, "cost": 270}
    turn, asked = _turn(case, answers)
    assert turn._read_papers() is True
    assert [call["step"].split("/", 1)[1] for call in asked] == ["reading/1/1", "reading/2/1", "reading/2/2", "reading/2/3"]
    pages = {page["anchor"]: page for paper in case.store.paper_originals(account=case.account, matter=case.matter)["papers"]
             for page in paper["pages"]}
    assert pages["D1.1"]["status"] == "uncertain" and pages["D1.1"]["reason"] == "The amount is faint." and pages["D1.1"]["quote"] == ""
    assert base64.b64decode(pages["D1.1"]["image"]).startswith(b"\xff\xd8\xff")
    assert (pages["D2.1"]["text"], pages["D2.1"]["status"], pages["D2.1"]["quote"]) == ("Minute 1 of the call.", "read", "Minute 1 of the call.")
    assert pages["D2.3"]["status"] == "unread" and pages["D2.3"]["reason"].startswith("No speech")
    assert not any("waiting" in page for page in pages.values())
    assert case.store.papers_waiting(account=case.account, turn=case.turn, hold=case.hold)["waiting"] == []
    # Read once: a turn that starts again finds nothing waiting, and asks for nothing.
    again, asked_again = _turn(case, answers)
    assert again._read_papers() is True and asked_again == []
    # The reading is in the cost, and not in the calls a turn may make while it reasons.
    used = case.store.renew(account=case.account, turn=case.turn, hold=case.hold, seconds=120)
    assert used["cost"] == 110 + 3 * 270 and used["calls"] == 0


def test_a_paid_reading_is_kept_even_when_a_later_one_fails_and_is_not_bought_again(matter):
    case = matter
    failing = {"now": True}

    def answers(call):
        if call["job"] == "transcriber" and call["step"].endswith("/2/2") and failing["now"]:
            raise Failure("gateway.provider_refused", kind="NothingLeftToSpend")
        if call["job"] == "page_reader":
            return {"output": json.dumps({"text": "RECEIPT", "status": "read", "reason": ""}), "asks": [], "working": "[]",
                    "model": "gpt-6-luna", "tokens_in": 9, "tokens_out": 2, "cost": 5}
        return {"output": "Words.", "asks": [], "working": "[]", "model": "gpt-transcribe", "tokens_in": 0, "tokens_out": 0, "cost": 270}
    turn, asked = _turn(case, answers)
    with pytest.raises(Failure):
        turn._read_papers()
    # The photograph's paper was finished before the recording began, so its reading is in place.
    waiting = case.store.papers_waiting(account=case.account, turn=case.turn, hold=case.hold)["waiting"]
    assert [item["anchor"] for item in waiting] == ["D2.1", "D2.2", "D2.3"]
    failing["now"] = False
    again, asked_again = _turn(case, answers)
    assert again._read_papers() is True
    # The first minute was paid for and saved as its step: it is not bought again.
    assert [call["step"].split("/", 1)[1] for call in asked_again] == ["reading/2/2", "reading/2/3"]


def test_how_far_the_papers_are_read_passes_the_store_and_the_front_door_and_nothing_else_does():
    """The live trial of 22 December 2026 found the front door refusing the page while the papers were read: it kept a list of its own."""
    from nm.front_door import cards as door
    from nm.matter_store import cards as store
    for progress in (store.READ_STATUS["progress"], door._status["progress"]):
        assert progress.kind.problem(["Reading what you wrote", "Reading your papers: 3 of 30"]) is None
        for unsafe in ("Reading your papers: the deposit receipt", "Reading your papers: 3 of 30 and more"):
            assert progress.kind.problem([unsafe]) is not None
