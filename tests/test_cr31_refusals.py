"""CR-31: where NM cannot take a paper it says which one, why, and what the advocate can do; and what NM takes can be read before sending.
Invented papers and a scripted scan. ffmpeg is played by `_program`, so that these run where it is not installed."""
from __future__ import annotations

import base64
import hashlib
import io
import re
import subprocess
import sys
import tempfile
import threading
import zipfile
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pypdfium2 as pdf
import pytest
from fastapi.testclient import TestClient

from nm import paper_reader, web_server
from nm.front_door.addresses import SESSION
from nm.front_door.door import Parts
from nm.front_door.server import build
from nm.front_door.words import NOT_TAKEN, TOLD
from nm.gateway import spending
from nm.installation import make_store
from nm.matter_store.cards import H3
from nm.paper_reader import formats, live
from nm.paper_reader.formats import Ffmpeg
from nm.shared.failures import Failure, seen
from standins.gateway import ISSUERS, Scripted
from tests.registered import register_by_page
from tests.test_s35_intake import _exercise, _pdf, _query, _request

WORDS = "Is the notice in time?"
#: What the two old refusals said of any of these papers, and the page's own. None of it is told to an advocate again.
MISLEADING = ("could not be confirmed", "approved exercise papers", "Something went wrong", "could not accept this request")


def _pdf_of(pages, says=None, kids=None, extra=b""):
    """A PDF of so many pages of one line, whose own count of them may say something else."""
    objects = [b"<</Type/Catalog/Pages 2 0 R>>",
               b"<</Type/Pages/Kids[%s]/Count %d>>" % (kids or b" ".join(b"%d 0 R" % (5 + n) for n in range(pages)), pages if says is None else says),
               b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
               b"<</Length 60>>stream\nBT /F1 12 Tf 72 700 Td (The invented notice of 9 March.) Tj ET   \nendstream",
               *[b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F1 3 0 R>>>>/Contents 4 0 R>>"] * pages]
    return _pdf_file(objects, extra)


def _pdf_file(objects, extra=b""):
    data, places = b"%PDF-1.7\n", []
    for number, one in enumerate(objects, 1):
        places.append(len(data))
        data += b"%d 0 obj\n%s\nendobj\n" % (number, one)
    return (data + b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % place for place in places)
            + b"trailer\n<</Size %d/Root 1 0 R%s>>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, extra, len(data)))


def _word(*paragraphs, document="word/document.xml", packing=zipfile.ZIP_DEFLATED, declared=""):
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w", packing) as package:
        package.writestr("[Content_Types].xml", "<Types/>")
        package.writestr(document, declared + '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                         + "".join(f"<w:p><w:r><w:t>{words}</w:t></w:r></w:p>" for words in paragraphs) + "</w:body></w:document>")
    return made.getvalue()


def _hurt(word):
    """The same Word file with a few bytes of its words overwritten, as a broken download leaves it."""
    at = word.index(b"word/document.xml") + 200
    return word[:at] + b"\xff" * 40 + word[at + 40:]


def _packed(word, way):
    """The same Word file, whose package says of its words that they are packed in another way."""
    at = word.rindex(b"PK\x01\x02") + 10
    return word[:at] + bytes([way]) + word[at + 1:]


def _sealed(word):
    """The same Word file with every part in its package marked as locked, as a zip program locks them."""
    data = bytearray(word)
    for mark, flags in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        for found in re.finditer(re.escape(mark), word):
            data[found.start() + flags] |= 1
    return bytes(data)


#: Protection that no password was given for; the second is of a make that no reader knows.
LOCKED = b"/ID[<%s><%s>]/Encrypt<</Filter%%s/V 1/R 2/O<%s>/U<%s>/P -4>>" % (b"22" * 16, b"22" * 16, b"11" * 32, b"33" * 32)
HOUR = 60 * 60
#: Kept as bytes, name by name: what each file is, and what must be told of it.
REFUSED = {
    "one page over.pdf": (_pdf_of(101), ("It has 101 pages", "up to 100 in one PDF", "in parts")),
    "far too long.pdf": (_pdf_of(132), ("It has 132 pages", "up to 100 in one PDF", "in parts")),
    # What the file says of its own pages is not taken on its word.
    "says 132 has 3.pdf": (_pdf_of(3, says=132), ("damaged", "save it again")),
    "says 132 has its first and last.pdf": (_pdf_of(2, kids=b"5 0 R " + b"99 0 R " * 130 + b"6 0 R", says=132), ("damaged", "save it again")),
    "says 500 has 101.pdf": (_pdf_of(101, says=500), ("damaged", "save it again")),
    "says 5 has 3.pdf": (_pdf_of(3, says=5), ("damaged", "save it again")),
    "no pages.pdf": (_pdf_of(0), ("damaged", "save it again")),
    "a page past all sizes.pdf": (_pdf_of(3).replace(b"[0 0 612 792]", b"[0 0 15000 9]"), ("damaged", "save it again")),
    "cut short.pdf": (_pdf_of(3)[:-300], ("damaged", "save it again")),
    "behind other bytes.pdf": (b"\r\n\x00\x00" + _pdf_of(3), ("damaged", "save it again")),
    "locked.pdf": (_pdf_of(1, extra=LOCKED % b"/Standard"), ("locked", "without a password", "NM never asks")),
    "locked another way.pdf": (_pdf_of(1, extra=LOCKED % b"/Invented.Protection"), ("locked", "without a password", "NM never asks")),
    "locked.docx": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600 + "EncryptedPackage".encode("utf-16-le") + b"\x00" * 90,
                    ("locked", "without a password", "NM never asks")),
    "locked inside.docx": (_sealed(_word("The invented agreement.")), ("locked", "without a password", "NM never asks")),
    "cut short.docx": (_word("The invented agreement.")[:-120], ("damaged", "save it again")),
    "cut early.docx": (_word("The invented agreement.")[:60], ("damaged", "save it again")),
    "hurt inside.docx": (_hurt(_word(*[f"Clause {n} of the invented agreement." for n in range(90)])), ("damaged", "save it again")),
    "packed in no known way.docx": (_packed(_word("The invented agreement."), 99), ("damaged", "save it again")),
    "packing hurt.docx": (_packed(_word(*["A clause of the agreement. " * 100] * 20, packing=zipfile.ZIP_STORED), zipfile.ZIP_LZMA),
                          ("damaged", "save it again")),
    "letters of no known kind.docx": (_word("The invented agreement.", declared='<?xml version="1.0" encoding="invented"?>'),
                                      ("damaged", "save it again")),
    "no words.docx": (_word("", "  "), ("no words",)),
    "blank.txt": (b"\r\n   \r\n\t\r\n", ("no words",)),
    "too long.docx": (_word(*["A clause of the agreement. " * 100] * 104), ("It comes to 104 pages", "3,000", "up to 100", "in parts")),
    "too long.txt": (b"x" * (3000 * 100 + 1), ("It comes to 101 pages", "3,000", "up to 100", "in parts")),
    "old encoding.txt": ("Paid \u00a35,000 to the caf\u00e9.".encode("latin-1"), ("UTF-8", "Save it again")),
    "a program.pdf": (b"MZ\x90\x00\x03\x00\x00\x00 an invented program", ("does not take", "PDF", "Word (.docx)", ".mp3", ".mp4")),
    "accounts.docx": (_word("Rent", document="xl/workbook.xml"), ("does not take", "PDF", "Word (.docx)", ".mp3", ".mp4")),
    "phone photo.jpg": (b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00 an invented photograph", ("does not take", ".jpg", ".png")),
    "photo.jpg": (b"\xff\xd8\xff\xe0 a broken photograph", ("damaged", "save it again")),
    "call.mp3": (b"ID3 a broken recording", ("no sound", "damaged")),
    "silent.mp4": (b"\x00\x00\x00\x18ftypisom 0 seconds", ("no sound", "damaged")),
    "a click.mp3": (b"ID3 half a sample", ("no sound", "damaged")),
    "call too long.mp3": (b"ID3 %d seconds" % (HOUR + 1), ("60 minutes", "in parts")),
    "program away.jpg": (b"\xff\xd8\xff\xe0 where no program runs", ("Try again",)),
}
TAKEN = {
    "a hundred pages.pdf": _pdf_of(100),
    "notice.docx": _word("The invented notice of 9 March."),
    "a hundred of NM's pages.txt": b"x" * (3000 * 100),
    "receipt.jpg": b"\xff\xd8\xff\xe0 an invented receipt",
    "an hour.mp3": b"ID3 %d seconds" % HOUR,
}


def _program(arguments, *, input, **_):
    """ffmpeg, as far as NM can tell: what it writes, and how it ends where it cannot open what it is given."""
    data = Path(arguments[arguments.index("-i") + 1]).read_bytes() if "-vn" in arguments else input
    if b"no program" in data:
        raise FileNotFoundError("ffmpeg")
    if b"broken" in data:
        return SimpleNamespace(returncode=69, stdout=b"")
    if "-vn" not in arguments:
        return SimpleNamespace(returncode=0, stdout=b"\xff\xd8\xff a grey picture")
    if b"half a sample" in data:
        return SimpleNamespace(returncode=0, stdout=b"\x01")
    seconds = min(int(re.search(rb"(\d+) seconds", data)[1]), float(arguments[arguments.index("-t") + 1]))
    return SimpleNamespace(returncode=0, stdout=bytes(int(seconds * paper_reader.RATE) * 2))


@contextmanager
def _live(tmp_path, monkeypatch, *, ffmpeg=True):
    """NM as it reads an advocate's own papers: any file of a kind it takes, and no list of approved ones."""
    monkeypatch.setattr(formats, "subprocess", SimpleNamespace(run=_program, TimeoutExpired=subprocess.TimeoutExpired))
    folder = Path(tempfile.mkdtemp(dir=tmp_path))
    program = Ffmpeg(Path("ffmpeg"), folder / "work") if ffmpeg else None
    with _exercise(folder, select=live.cite, deferred=True, ffmpeg=program) as case:
        case.reader.approved = None
        yield case


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _nothing_saved(case):
    for table in ("matter", "entry", "inbox", "turn"):
        assert _query(case, f"SELECT count(*) FROM {table}") == [(0,)], table
    assert _query(case, "SELECT count(*) FROM paper_intake WHERE state='submitted'") == [(0,)]


@contextmanager
def _front_door(case):
    """The front door as the page meets it: `act` sends one paper command, and `up` takes a file as far as NM will."""
    address = "https://example.test"
    app = build(Parts(case.store, case.accounts, Scripted().who_is, lambda: {}, frozenset({address}), papers_live=True,
                      paper_evaluator=lambda one: one == case.account, paper_limits=case.reader.limits()), threading.Event())
    with TestClient(app, base_url=address) as web:
        web.cookies.set(SESSION, case.accounts.enter("google", "google-first-advocate", "first.advocate@example.com", confirmed=True,
                                                     issuer=ISSUERS["google"]))
        assert register_by_page(web, address).status_code == 200
        me = web.get("/api/me").json()
        headers = {"origin": address, "x-nm-page": me["page_value"]}

        def act(action, **fields):
            return web.post("/api/papers/" + action, json=dict(fields, version=3, request=_request()), headers=headers)

        def view():
            current = web.get("/api/view").json().get("view")
            return web.post("/api/view", headers=headers, json={"version": 3, "matter": "new", "previous": current,
                                                                "operation": _request()}).json()["view"]

        def up(data):
            scope = dict(matter="new", view=view(), expected_revision=0, length=len(data), digest=_digest(data))
            scope["paper"] = act("start", **scope).json()["paper"]
            for position in range(0, len(data), paper_reader.PART):
                assert act("part", **scope, position=position // paper_reader.PART,
                           chunk=base64.b64encode(data[position:position + paper_reader.PART]).decode()).status_code == 200
            return scope, act("finalise", **scope)
        yield SimpleNamespace(act=act, up=up, view=view, me=me)


@pytest.mark.parametrize("name", REFUSED)
def test_each_refusal_says_why_and_what_to_do_before_anything_is_sent(tmp_path, monkeypatch, capfd, name):
    data, facts = REFUSED[name]
    with _live(tmp_path, monkeypatch) as case, _front_door(case) as door:
        scope, refused = door.up(data)
        told = refused.json()["told"]
        assert refused.status_code == 422 and set(refused.json()) == {"told"}
        assert all(fact in told for fact in facts), told
        assert not any(old in told for old in MISLEADING), told
        assert told[0].isupper() and told.endswith(".") and "{" not in told
        # The reason is recorded as one word of its own, and nothing of the paper with it.
        assert "OtherError" not in (record := capfd.readouterr().err) and "unclassified" not in record
        assert re.search(r"FAILED paper\.(kind_not_read|unreadable_now) \(Paper[A-Z][a-z]+ at ", record), record
        # It cannot be sent all the same, and it is gone once the page lets go of it.
        assert door.act("submit", **scope, words=WORDS).status_code == 400
        _nothing_saved(case)
        assert door.act("cancel", **scope).json()["state"] == "cancelled"
        assert _query(case, "SELECT count(*) FROM paper_intake WHERE packet IS NOT NULL") == [(0,)]


@pytest.mark.parametrize("name", TAKEN)
def test_what_is_within_the_limits_is_taken_and_read_as_before(tmp_path, monkeypatch, name):
    data = TAKEN[name]
    with _live(tmp_path, monkeypatch) as case, _front_door(case) as door:
        scope, cleared = door.up(data)
        assert (cleared.status_code, cleared.json()["state"]) == (200, "cleared")
        _nothing_saved(case)
        sent = door.act("submit", **scope, words=WORDS)
        assert sent.status_code == 200
        kept, = case.store.paper_originals(account=case.account, matter=sent.json()["matter"])["papers"]
        # What was read while the safety check was made is what the matter keeps: the same as reading it when it is sent.
        pages = case.reader.read(data, case.reader.check(data, _digest(data)))
        assert [page["anchor"] for page in kept["pages"]] == [f"D1.{number}" for number in range(1, len(pages) + 1)]
        assert [{key: value for key, value in page.items() if key != "anchor"} for page in kept["pages"]] == pages


def test_what_the_file_is_at_fault_for_is_told_apart_from_what_nm_is(tmp_path, monkeypatch):
    """A photograph or a recording that ffmpeg cannot open is damaged. A page that NM draws for itself is not, and a program that is missing
    says nothing of the paper."""
    monkeypatch.setattr(formats, "subprocess", SimpleNamespace(run=_program, TimeoutExpired=subprocess.TimeoutExpired))
    ffmpeg = Ffmpeg(Path("ffmpeg"), tmp_path / "work")
    for work, data, why in ((ffmpeg.picture, b"broken", "PaperDamaged"), (ffmpeg.sound, b"broken", "PaperUnheard"),
                            (lambda pixels: ffmpeg.grey_jpeg(pixels, 2, 3), b"broken", "PaperTrouble"),
                            (ffmpeg.picture, b"no program", "PaperTrouble"), (ffmpeg.sound, b"no program", "PaperTrouble")):
        with pytest.raises(Failure) as refused:
            work(data)
        assert (refused.value.code, refused.value.kind) == ("paper.unreadable_now", why)
    assert not list((tmp_path / "work").iterdir())


def test_a_pdf_that_opens_and_has_no_pages_is_damaged(tmp_path, monkeypatch):
    """PDFium opens no such file today. If it ever did, the paper would be kept with nothing in it."""
    with _live(tmp_path, monkeypatch) as case:
        data = _pdf("Page one.", "Page two.")
        proof = case.reader.check(data, _digest(data))
        monkeypatch.setattr(pdf.PdfDocument, "__len__", lambda _: 0)
        with pytest.raises(Failure) as refused:
            case.reader.read(data, proof)
        assert (refused.value.code, refused.value.kind) == ("paper.unreadable_now", "PaperDamaged")


def test_a_paper_is_read_once_on_its_way_in(tmp_path, monkeypatch):
    with _live(tmp_path, monkeypatch) as case, _front_door(case) as door:
        read, real = [], case.reader.read
        monkeypatch.setattr(case.reader, "read", lambda data, proof: read.append(_digest(data)) or real(data, proof))
        scope, cleared = door.up(TAKEN["notice.docx"])
        assert cleared.status_code == 200 and door.act("submit", **scope, words=WORDS).status_code == 200
        assert read == [_digest(TAKEN["notice.docx"])]


def test_too_many_too_much_and_the_same_paper_twice_are_told_apart(tmp_path, monkeypatch):
    with _live(tmp_path, monkeypatch) as case, _front_door(case) as door:
        def started(*lengths, digests=None):
            files = [{"length": length, "digest": digest} for length, digest in
                     zip(lengths, digests or [_digest(str(n).encode()) for n in range(len(lengths))])]
            answer = door.act("set_start", matter="new", view=door.view(), expected_revision=0, files=files)
            return answer.status_code, answer.json().get("told", "")

        most, together = paper_reader.LIMIT, paper_reader.MESSAGE
        assert started(*[1] * 8)[0] == started(most, most, together - 2 * most)[0] == 200
        for answer, facts in ((started(*[1] * 9), ("eight papers", "next message")),
                              (started(most, most, together - 2 * most + 1), ("25 MB", "next message")),
                              (started(5, 5, digests=[_digest(b"one")] * 2), ("The same paper is there twice", "Take one out")),
                              (started(most + 1), ("10 MB", "in parts"))):
            assert answer[0] == 400 and all(fact in answer[1] for fact in facts), answer
            assert not any(old in answer[1] for old in MISLEADING), answer
        assert started()[0] == 400  # and a set of no papers is none
        _nothing_saved(case)


def test_without_ffmpeg_nm_names_only_the_kinds_that_it_can_read(tmp_path, monkeypatch):
    with _live(tmp_path, monkeypatch, ffmpeg=False) as case, _front_door(case) as door:
        _, refused = door.up(TAKEN["receipt.jpg"])
        assert refused.status_code == 422 and "does not take" in refused.json()["told"] and "Word (.docx)" in refused.json()["told"]
        assert not any(kind in refused.json()["told"] for kind in (".jpg", ".mp3", ".mp4"))
        assert door.me["paper_evaluation"]["endings"] == [".pdf", ".docx", ".txt"]
        assert door.up(TAKEN["notice.docx"])[1].status_code == 200


@pytest.mark.parametrize("installed", [True, False], ids=["with ffmpeg", "without ffmpeg"])
def test_the_server_gives_the_page_what_its_own_reader_takes(tmp_path, monkeypatch, installed):
    folder, program, given, stopping = tmp_path / "data", tmp_path / "ffmpeg.exe", [], threading.Event()
    make_store(folder)
    spending.turn_on(folder, "1", "10")
    if installed:
        program.write_bytes(b"")
    stopping.set()
    monkeypatch.setattr(live, "FFMPEG", program)
    monkeypatch.setattr(sys, "argv", ["nm", "--data", str(folder)])
    monkeypatch.setattr(web_server.front_door, "build", lambda parts, stopping: given.append(parts))
    monkeypatch.setattr(web_server, "_serve", lambda app, stopping: None)
    web_server.work(stopping, gateway=Scripted(), sign_in_pages=dict)
    assert given[0].papers_live and given[0].paper_limits == paper_reader.limits(installed)


def test_the_limits_have_one_home():
    """The store's card and the words keep to the reader's own figures."""
    length, files = H3.tasks["paper_start"].takes["length"], H3.tasks["paper_set_start"].takes["files"]
    assert length.kind.problem(paper_reader.LIMIT) is None and length.kind.problem(paper_reader.LIMIT + 1)
    assert files.kind.problem([{"length": paper_reader.LIMIT + 1, "digest": "0" * 64}])
    limits = paper_reader.limits()
    assert (limits["file"], limits["message"], limits["papers"], limits["pages"]) == (10 * 1024 * 1024, 25 * 1024 * 1024, 8, 100)
    assert f"PDF (up to {limits['pages']} pages)" in limits["kinds"] and f"{paper_reader.LONGEST // 60} minutes" in limits["kinds"]
    assert all(ending in limits["kinds"] for ending in limits["endings"] if ending != ".pdf")


def test_every_reason_has_its_words_and_is_recorded_as_one_word():
    assert all(words[0].isupper() and words.endswith(".") for words in NOT_TAKEN.values())
    raised = {kind for file in ("paper_reader/__init__.py", "paper_reader/formats.py", "matter_store/papers.py")
              for kind in re.findall(r'"(Paper[A-Z][A-Za-z]+)"', (Path(paper_reader.__file__).parents[1] / file).read_text(encoding="utf-8"))}
    # The front door tells of a paper that is too large, and the page of a wrong ending. Each other reason is raised where it is found.
    assert raised | {"PaperLarge", "PaperEnding"} == set(NOT_TAKEN)
    assert all(seen(Failure("paper.unreadable_now", kind=kind)).kind == kind for kind in raised)
    # A failure of no such kind keeps the words that it had.
    assert TOLD["paper.unreadable_now"].startswith("The visible pages could not be confirmed.")
