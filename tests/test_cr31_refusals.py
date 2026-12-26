"""CR-31: where NM cannot take a paper it says which one, why, and what the advocate can do; and what NM takes can be read before sending.
Invented papers and a scripted scan. ffmpeg is played by `_program`, so that these run where it is not installed."""
from __future__ import annotations

import base64
import functools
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
from cryptography.hazmat.decrepit.ciphers.algorithms import ARC4
from cryptography.hazmat.primitives.ciphers import Cipher
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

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
from nm.turn_runner.runner import Runner
from standins.gateway import ISSUERS, Scripted, hand_in, in_order
from tests import test_s2_invariants
from tests.registered import register_by_page
from tests.test_s11_review import SEARCH, decision
from tests.test_s14_corrections import _engine
from tests.test_s2_invariants import _private_absent, _screenshot, _served
from tests.test_s3_invariants import _browser, _type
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


def _protected():
    """A PDF that is protected and still opens without a password, as courts and banks protect theirs against copying."""
    def sealed(key, words):
        return Cipher(ARC4(key), None).encryptor().update(words)
    nobody = bytes.fromhex("28bf4e5e4e758a4164004e56fffa01082e2e00b6d0683e802f0ca9fe6453697a")  # What stands for no password.
    key = hashlib.md5(nobody + b"\x11" * 32 + b"\xfc\xff\xff\xff" + b"\x22" * 16).digest()[:5]
    made = _pdf_of(1, extra=(LOCKED % b"/Standard").replace(b"33" * 32, sealed(key, nobody).hex().encode()))
    words = re.search(rb"stream\n(.+?)\nendstream", made, re.DOTALL)[1]
    return made.replace(words, sealed(hashlib.md5(key + b"\x04\0\0\0\0").digest()[:10], words))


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
    "nothing to see.txt": ("\u200b\ufeff\u2060\u200b".encode("utf-8"), ("no words",)),
    "nothing to see.docx": (_word("\u200b", "\ufeff\u2060"), ("no words",)),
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
    "protected and open.pdf": _protected(),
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
def _live(tmp_path, monkeypatch, *, ffmpeg=True, target=None):
    """NM as it reads an advocate's own papers: any file of a kind it takes, and no list of approved ones. On PostgreSQL where `target` is given."""
    monkeypatch.setattr(formats, "subprocess", SimpleNamespace(run=_program, TimeoutExpired=subprocess.TimeoutExpired))
    folder = Path(tempfile.mkdtemp(dir=tmp_path))
    program = Ffmpeg(Path("ffmpeg"), folder / "work") if ffmpeg else None
    with _exercise(folder, select=live.cite, deferred=True, ffmpeg=program, target=target) as case:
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
        yield SimpleNamespace(act=act, up=up, view=view, me=me, web=web, headers=headers)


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
        assert not name.endswith(".pdf") or {page["text"] for page in pages} == {"The invented notice of 9 March."}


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
    """The store's card, the page and the words all keep to the reader's own figures."""
    length, files = H3.tasks["paper_start"].takes["length"], H3.tasks["paper_set_start"].takes["files"]
    assert length.kind.problem(paper_reader.LIMIT) is None and length.kind.problem(paper_reader.LIMIT + 1)
    assert files.kind.problem([{"length": paper_reader.LIMIT + 1, "digest": "0" * 64}])
    limits = paper_reader.limits()
    assert (limits["file"], limits["message"], limits["papers"], limits["pages"]) == (10 * 1024 * 1024, 25 * 1024 * 1024, 8, 100)
    assert f"PDF (up to {limits['pages']} pages)" in limits["kinds"] and f"{paper_reader.LONGEST // 60} minutes" in limits["kinds"]
    assert all(ending in limits["kinds"] for ending in limits["endings"] if ending != ".pdf")
    # The page has none of its own: not in its code, not in its words, and not in what its file choosers offer.
    files = Path(paper_reader.__file__).resolve().parents[1] / "web_page" / "files"
    for name in ("nm.js", "papers.js", "nm.html"):
        page = (files / name).read_text(encoding="utf-8")
        assert not re.search(r"\b(10|25) MB|\* 1024|\beight papers|\b100 pages|\bmp3", page), name


def test_every_reason_has_its_words_and_is_recorded_as_one_word():
    assert all(words[0].isupper() and words.endswith(".") for words in NOT_TAKEN.values())
    raised = {kind for file in ("paper_reader/__init__.py", "paper_reader/formats.py", "matter_store/papers.py")
              for kind in re.findall(r'"(Paper[A-Z][A-Za-z]+)"', (Path(paper_reader.__file__).parents[1] / file).read_text(encoding="utf-8"))}
    # The front door tells of a paper that is too large, and the page of a wrong ending. Each other reason is raised where it is found.
    assert raised | {"PaperLarge", "PaperEnding"} == set(NOT_TAKEN)
    assert all(seen(Failure("paper.unreadable_now", kind=kind)).kind == kind for kind in raised)
    # A failure of no such kind keeps the words that it had.
    assert TOLD["paper.unreadable_now"].startswith("The visible pages could not be confirmed.")


# ------------------------------------------------------------------------------------------------------------------ in a browser ---

BOTH = pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])


@contextmanager
def _page(case, monkeypatch, width, height, *, papers=True, **parts):
    monkeypatch.setattr(test_s2_invariants, "Parts", functools.partial(test_s2_invariants.Parts, papers_live=True,
                                                                       **{"paper_limits": case.reader.limits(), **parts}))
    with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda one: papers and one == case.account) as address, \
            sync_playwright() as play, play.chromium.launch() as browser:
        context, page, _, errors = _browser(browser, address)
        page.set_viewport_size({"width": width, "height": height})
        yield page
        assert not errors
        context.close()


def _attach(page, **papers):
    page.locator("#attach-file").set_input_files([{"name": name, "mimeType": "application/octet-stream", "buffer": data}
                                                  for name, data in papers.items()])


def _names(page):
    return page.locator("#attached li span").all_inner_texts()


def _cancelled(page):
    """Waits until the page has let go of so many uploads, and holds that each was there to let go of. Of a paper that the scan refused NM
    keeps nothing, and to ask for it would be recorded as someone asking for a paper that is not theirs. A test waits before it goes on,
    because NM holds back an answer that comes when the page has already gone on to another view."""
    answers = []
    page.on("response", lambda answer: answers.append(answer.status) if answer.url.endswith("cancel") else None)

    def let_go(times):
        for _ in range(400):
            if len(answers) >= times:
                break
            page.wait_for_timeout(50)
        assert answers == [200] * times
    return let_go


@pytest.mark.browser
@BOTH
def test_the_page_names_every_refused_paper_and_the_message_can_go_without_them(tmp_path, monkeypatch, width, height):
    """Matter A: a notice of dismissal. One good paper between four that NM cannot take."""
    papers = {"attendance-MAROON-41.pdf": REFUSED["one page over.pdf"][0], "notice-MAROON-42.pdf": _pdf("The notice of dismissal, 2 April.", "Page two."),
              "salary-MAROON-43.pdf": REFUSED["locked.pdf"][0], "receipt-MAROON-44.jpg": REFUSED["photo.jpg"][0],
              "letter-MAROON-45.pdf": REFUSED["a program.pdf"][0]}
    with _live(tmp_path, monkeypatch) as case, _page(case, monkeypatch, width, height) as page:
        said, words, send = page.locator("#send-told"), page.get_by_label("Write to NM"), page.get_by_role("button", name="Send")
        posted = []
        page.on("request", lambda request: posted.append(request.url + (request.post_data or "")))
        words.fill(WORDS)
        _attach(page, **papers)
        assert _names(page) == list(papers)
        send.click()
        expect(said).to_contain_text("Nothing was sent", timeout=20_000)
        told = said.inner_text()
        for name, facts in (("attendance-MAROON-41.pdf", ("101 pages", "100")), ("salary-MAROON-43.pdf", ("locked",)),
                            ("receipt-MAROON-44.jpg", ("damaged",)), ("letter-MAROON-45.pdf", ("does not take",))):
            own = told.partition("Not taken: “" + name + "”.")[2].partition("Not taken:")[0]
            assert all(fact in own for fact in facts), told
        assert "MAROON-42" not in told and not any(old in told for old in MISLEADING)
        # What matters most comes first, and then each refused paper on a line of its own.
        assert [line.partition(".")[0].partition(":")[0] for line in told.splitlines()] == ["Nothing was sent", *["Not taken"] * 4]
        _screenshot(page, f"CR31-refused-{width}")
        # Nothing was sent or half-saved, and what the advocate wrote and attached is still there.
        _nothing_saved(case)
        expect(words).to_have_value(WORDS)
        assert _names(page) == list(papers)
        page.wait_for_function("() => !document.getElementById('send').disabled")
        for _ in range(100):
            if _query(case, "SELECT count(*) FROM paper_intake WHERE packet IS NOT NULL") == [(0,)]:
                break
            page.wait_for_timeout(50)
        assert _query(case, "SELECT count(*) FROM paper_intake WHERE packet IS NOT NULL") == [(0,)]
        # The same message goes once they are taken out.
        for name in list(papers):
            if "MAROON-42" not in name:
                page.get_by_role("button", name="Remove " + name).click()
        send.click()
        expect(page.locator(".yours .words")).to_have_text([WORDS], timeout=20_000)
        expect(said).to_be_hidden()
        expect(words).to_have_value("")
        assert _query(case, "SELECT count(*) FROM matter") == _query(case, "SELECT count(*) FROM paper_intake WHERE state='submitted'") == [(1,)]
        # What has gone does not wait in the box of the next matter.
        page.get_by_text("+ New matter").click()
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible(timeout=20_000)
        expect(words).to_have_value("")
        assert _names(page) == []
        # CR-28: a paper's name goes with the beginning of its upload and with nothing else, and NM keeps it locked as the paper itself is.
        named = {one.partition("/api/papers/")[2].partition("{")[0] for one in posted if "MAROON" in one}
        assert any("/api/papers/part" in one for one in posted) and named == {"set_start", "start"}
    _private_absent(tmp_path, "MAROON")  # NM is at rest now. While it saves, Windows lets nobody read its files.


@pytest.mark.browser
@BOTH
def test_a_refused_paper_never_leaves_the_message_box_dead(tmp_path, monkeypatch, width, height):
    """Matter B: a loan between two traders. The one paper is refused, by each way NM refuses one, and the words then go alone."""
    with _live(tmp_path, monkeypatch) as case, _page(case, monkeypatch, width, height) as page:
        said, words, send = page.locator("#send-told"), page.get_by_label("Write to NM"), page.get_by_role("button", name="Send")
        let_go = _cancelled(page)
        words.fill("The loan was repaid in May. What can the lender still claim?")
        # Let go of are the one that is too long, and the one that could not be scanned.
        for times, outcome, data, fact in ((1, "clean", REFUSED["far too long.pdf"][0], "It has 132 pages"),
                                           (1, "infected", _pdf("The loan of 5 May.", "Signed."), "The safety scan refused it"),
                                           (2, "offline", _pdf("The loan of 6 May.", "Signed."), "The safety scan could not be finished. Try again")):
            case.outcome = outcome
            _attach(page, **{"loan.pdf": data})
            send.click()
            expect(said).to_contain_text("Not taken: “loan.pdf”. " + fact, timeout=20_000)
            expect(said).to_contain_text("Nothing was sent. Your words and papers are still in the box.")
            _nothing_saved(case)
            let_go(times)
            page.get_by_role("button", name="Remove loan.pdf").click()
        send.click()
        expect(page.locator(".yours .words")).to_have_text(["The loan was repaid in May. What can the lender still claim?"], timeout=20_000)
        assert _query(case, "SELECT count(*) FROM paper_intake WHERE state='submitted'") == [(0,)]
        let_go(2)


# One paper and a set of them are submitted by addresses of their own.
ONE_AND_TWO = pytest.mark.parametrize("papers,submit", [(["loan.pdf"], "submit"), (["loan.pdf", "receipt.pdf"], "set_submit")], ids=["one", "two"])


@pytest.mark.browser
@ONE_AND_TWO
def test_what_stops_a_message_as_it_goes_turns_it_back_whole(tmp_path, monkeypatch, papers, submit):
    """The scan is asked again as the message goes, and may then answer otherwise. A connection can break before that. And there can be more
    words than NM takes with papers."""
    with _live(tmp_path, monkeypatch) as case, _page(case, monkeypatch, 1280, 900) as page:
        said, words, send = page.locator("#send-told"), page.get_by_label("Write to NM"), page.get_by_role("button", name="Send")
        let_go = _cancelled(page)
        for before, (action, broken, text, fact) in enumerate((
                (submit, lambda route: (setattr(case, "outcome", "infected"), route.continue_()), WORDS,
                 "The safety scan refused a paper. Use a copy from a source that you trust."),
                (submit, lambda route: (setattr(case, "outcome", "offline"), route.continue_()), WORDS,
                 "The safety scan could not be finished. Try again in a moment."),
                ("finalise", lambda route: route.abort(), WORDS, "The connection was interrupted. Try again in a moment."),
                (submit, lambda route: route.continue_(), "The trader paid the lender on that day too. " * 200,
                 "Your words are too long to go with papers. Send the papers with a short message, and then the rest."))):
            case.outcome = "clean"
            words.fill(text)
            _attach(page, **{name: _pdf("The paper " + name, "Signed.") for name in papers})
            page.route("**/api/papers/" + action, broken, times=1)
            send.click()
            expect(said).to_have_text("Nothing was sent. Your words and papers are still in the box. " + fact, timeout=20_000)
            _nothing_saved(case)
            expect(words).to_have_value(text)
            assert _names(page) == papers
            let_go(before + len(papers) - 1)  # none for the first of all, where it is a paper alone that the scan refused
            for name in papers:
                page.get_by_role("button", name="Remove " + name).click()
        # The same papers go with fewer words, and of the four attempts before them nothing is kept.
        words.fill(WORDS)
        _attach(page, **{name: _pdf("The paper " + name, "Signed.") for name in papers})
        send.click()
        expect(page.locator(".yours .words")).to_have_text([WORDS], timeout=20_000)
        assert _query(case, "SELECT count(*) FROM matter") == [(1,)]
        assert _query(case, "SELECT count(*) FROM paper_intake WHERE packet IS NOT NULL") == [(len(papers),)]
        let_go(3 if len(papers) == 1 else 4)


@pytest.mark.browser
@ONE_AND_TWO
def test_nm_never_says_that_nothing_was_sent_once_the_message_has_gone(tmp_path, monkeypatch, papers, submit):
    """The message is accepted, and the page is then refused its next look at the view."""
    with _live(tmp_path, monkeypatch) as case, _page(case, monkeypatch, 1280, 900) as page:
        gone = []
        page.route("**/api/papers/" + submit, lambda route: (gone.append(1), route.continue_()))
        page.route("**/api/view", lambda route: route.fulfill(status=403, json={"told": "This view cannot be read just now."})
                   if gone and route.request.method == "GET" else route.continue_())
        page.get_by_label("Write to NM").fill(WORDS)
        _attach(page, **{name: _pdf("The paper " + name, "Signed.") for name in papers})
        page.get_by_role("button", name="Send").click()
        expect(page.locator("#send-told")).to_have_text("This view cannot be read just now.", timeout=20_000)
        assert _query(case, "SELECT count(*) FROM matter") == [(1,)]


@pytest.mark.browser
@BOTH
def test_a_paper_refused_in_the_middle_of_a_matter_changes_nothing_in_it(tmp_path, monkeypatch, width, height):
    """NM has answered a question about a lease. The next comes with a register that NM cannot take, beside a notice that it can."""
    with _live(tmp_path, monkeypatch) as case, _page(case, monkeypatch, width, height) as page:
        said, words, send = page.locator("#send-told"), page.get_by_label("Write to NM"), page.get_by_role("button", name="Send")
        _type(page, "Can a notice ending a lease be sent by email?")
        expect(page.locator(".yours .words")).to_have_count(1, timeout=20_000)
        lead = Scripted(in_order(SEARCH, hand_in("A notice sent by email will do [P1].", kind="specific request")))
        Runner(case.store, _engine(case.store, lead, Scripted(in_order(decision("neutral")), identity="stand-in-review")), wait=0).next_work().do()
        expect(page.locator(".nms .reply")).to_contain_text("sent by email will do", timeout=20_000)

        def kept():
            return [_query(case, f"SELECT count(*) FROM {table}") for table in ("matter", "entry", "inbox", "turn")]
        before = kept()
        words.fill(WORDS)
        _attach(page, **{"notice.pdf": _pdf("The notice of 9 March.", "Page two."), "register.pdf": REFUSED["one page over.pdf"][0]})
        send.click()
        expect(said).to_contain_text("Not taken: “register.pdf”. It has 101 pages, and NM takes up to 100", timeout=20_000)
        # It is told once, by the message box, and not in the panel of the matter's papers as well.
        expect(page.locator("#papers")).to_be_visible()
        expect(page.locator("#paper-status")).to_be_hidden()
        assert kept() == before and _query(case, "SELECT count(*) FROM paper_intake WHERE state='submitted'") == [(0,)]
        expect(words).to_have_value(WORDS)
        page.get_by_role("button", name="Remove register.pdf").click()
        send.click()
        expect(page.locator(".yours .words")).to_have_text(["Can a notice ending a lease be sent by email?", WORDS], timeout=20_000)
        expect(words).to_have_value("")
        assert _names(page) == [] and _query(case, "SELECT count(*) FROM paper_intake WHERE state='submitted'") == [(1,)]
        assert _query(case, "SELECT count(*) FROM matter") == [(1,)]


@pytest.mark.browser
@BOTH
def test_what_nm_takes_can_be_read_before_sending_and_comes_from_the_program(tmp_path, monkeypatch, width, height):
    with _live(tmp_path, monkeypatch) as case, _page(case, monkeypatch, width, height) as page:
        shown = page.locator("#paper-limits")
        expect(shown).to_be_visible()
        assert not _names(page)
        for fact in ("eight papers", "10 MB each", "25 MB together", "PDF (up to 100 pages)", "Word (.docx)", ".txt", ".jpg", ".png", ".mp3", ".mp4", "60 minutes"):
            expect(shown).to_contain_text(fact)
        # All of it is on the screen, none cut off at its side, and none hidden behind the message box.
        assert shown.evaluate("""one => { const all = [...one.getClientRects()], box = document.getElementById("write").getBoundingClientRect();
            return document.documentElement.scrollWidth <= innerWidth && all.every(line => line.left >= 0 && line.right <= innerWidth && line.top >= box.bottom); }""")
        assert page.locator("#attach").get_attribute("aria-describedby") == "paper-limits"
        for chooser in ("#attach-file", "#paper-file"):  # an advocate's, and the evaluator's
            assert page.locator(chooser).get_attribute("accept") == ",".join(case.reader.limits()["endings"])
        expect(page.locator("#paper-choose")).to_have_text("Choose up to eight papers, 10 MB each and 25 MB together.")
        _screenshot(page, f"CR31-limits-{width}")
    # Where NM takes no paper at all, it does not say that it does.
    with _live(tmp_path, monkeypatch) as case, _page(case, monkeypatch, width, height, papers=False) as page:
        expect(page.locator("#write-notice")).to_be_visible()
        for part in ("#paper-limits", "#attach"):
            expect(page.locator(part)).to_be_hidden()

    # Change the program's figures, and the page's change with them: what it shows, what it offers and what it holds back.
    other = paper_reader.limits() | {"file": 3 * 1024 * 1024, "message": 4 * 1024 * 1024, "papers": 2, "endings": [".pdf"], "kinds": "PDF (up to 7 pages)"}
    with _live(tmp_path, monkeypatch) as case, _page(case, monkeypatch, width, height, paper_limits=other) as page:
        said = page.locator("#send-told")
        expect(page.locator("#paper-limits")).to_contain_text("up to two papers, 3 MB each and 4 MB together: PDF (up to 7 pages).")
        assert page.locator("#attach-file").get_attribute("accept") == ".pdf"
        _attach(page, **{"a.pdf": b"a" * 100, "note.txt": b"words", "large.pdf": b"b" * (3 * 1024 * 1024 + 1)})
        assert _names(page) == ["a.pdf"]
        expect(said).to_contain_text("“note.txt”")
        expect(said).to_contain_text("PDF (up to 7 pages)")
        expect(said).to_contain_text("“large.pdf”")
        expect(said).to_contain_text("up to 3 MB in one file")


@pytest.mark.browser
def test_the_page_tells_apart_what_it_can_see_for_itself(tmp_path, monkeypatch):
    with _live(tmp_path, monkeypatch) as case, _page(case, monkeypatch, 390, 844) as page:
        said, size = page.locator("#send-told"), 1024 * 1024
        _attach(page, **{"empty.pdf": b""})
        expect(said).to_have_text("Not attached: “empty.pdf”. NM cannot take an empty file. Check the original, and attach it again.")
        _attach(page, **{"scan.heic": b"x", "sheet.xlsx": b"x"})
        expect(said).to_contain_text("Not attached: “scan.heic” and “sheet.xlsx”. NM does not take this kind of file. It takes PDF (up to 100 pages), Word (.docx)")
        # A long name with no space in it, as a scanner gives one, is broken over the lines and does not run off a phone's screen.
        _attach(page, **{(scanned := "Scan_2026-04-02_10.35.12_" + "certified_copy_" * 8 + ".zip"): b"x"})
        expect(said).to_contain_text("“" + scanned + "”")
        assert said.evaluate("one => one.scrollWidth <= one.clientWidth && document.documentElement.scrollWidth <= innerWidth")
        # A character in a name that turns the direction of writing would turn the rest of the sentence round. An Urdu name stays as it is.
        for turning in "\u202e\u2067\u200f\u061c":
            _attach(page, **{f"invoice{turning}xslx.zip": b"x", "\u0646\u0648\u0679\u0633 14.zip": b"x"})
            expect(said).to_contain_text("Not attached: “invoicexslx.zip” and “\u0646\u0648\u0679\u0633 14.zip”. NM does not take this kind of file.")
        _attach(page, **{"deed.pdf": b"x" * (10 * size + 1)})
        expect(said).to_contain_text("Not attached: “deed.pdf” (10.1 MB). NM takes up to 10 MB in one file. Send a larger one in parts")
        assert _names(page) == []
        _attach(page, **{"one.pdf": b"1" * 10 * size, "two.pdf": b"2" * 10 * size, "three.pdf": b"3" * 6 * size, "four.pdf": b"4" * 4 * size})
        assert _names(page) == ["one.pdf", "two.pdf", "four.pdf"]
        expect(said).to_contain_text("Not attached: “three.pdf”. NM takes up to 25 MB of papers with one message. Send the rest with your next message.")
        _attach(page, **{"one.pdf": b"1" * 10 * size})
        expect(said).to_contain_text("Not attached: “one.pdf”. A file of the same name and size is attached already.")
        for name in _names(page):
            page.get_by_role("button", name="Remove " + name).click()
        _attach(page, **{f"{number}.txt": str(number).encode() for number in range(1, 11)})
        assert _names(page) == [f"{number}.txt" for number in range(1, 9)]
        expect(said).to_have_text("Not attached: “9.txt” and “10.txt”. NM takes up to eight papers with one message. Send the rest with your next message.")
        # The same paper under two names is found when the message is sent. Both are named, and nothing goes.
        page.get_by_role("button", name="Remove 8.txt").click()
        _attach(page, **{"copy.txt": b"3"})
        page.get_by_label("Write to NM").fill(WORDS)
        page.get_by_role("button", name="Send").click()
        expect(said).to_contain_text("“3.txt” and “copy.txt” are the same file. Take one out, then send again.")
        _nothing_saved(case)
        page.get_by_role("button", name="Remove copy.txt").click()
        # A file that has gone from the device since.
        (moved := tmp_path / "moved.txt").write_bytes(b"The lender's own note.")
        page.locator("#attach-file").set_input_files(moved)
        moved.unlink()
        page.get_by_role("button", name="Send").click()
        expect(said).to_contain_text("“moved.txt” can no longer be read from this device. It may have been moved or changed. Take it out, and attach it again.")
        _nothing_saved(case)
        page.get_by_role("button", name="Remove moved.txt").click()
        page.get_by_role("button", name="Send").click()
        expect(page.locator(".yours .words")).to_have_text([WORDS], timeout=20_000)
        assert _query(case, "SELECT count(*) FROM paper_intake WHERE state='submitted'") == [(7,)]
