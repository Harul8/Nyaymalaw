"""CR-31: what nobody can see on a page is not saved with its words, however the page was read, and nothing that can be seen goes with it.
Invented papers. What a model would read is written out here, and ffmpeg is played by a stand-in."""
from __future__ import annotations

import base64
import random
import unicodedata
from types import SimpleNamespace

import pytest

from nm import paper_reader
from nm.paper_reader import Clearance, MediaReading, Reader, TranslationReading, formats
from nm.paper_reader.hidden import JOINERS, shows_nothing, without_hidden
from nm.shared import identifiers
from tests.test_cr31_refusals import TAKEN, WORDS, _digest, _front_door, _live, _pdf_file, _word

#: Characters that Unicode counts among the unseen format characters, and that show all the same: the number signs of Arabic and others.
SEEN = {*range(0x600, 0x606), 0x6DD, 0x70F, 0x890, 0x891, 0x8E2, 0x110BD, 0x110CD}
#: Characters that it counts among letters, marks and signs, or has not given out yet, and that show nothing.
UNSEEN = {0x34F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x2800, 0x3164, 0xFFA0, *range(0x180B, 0x1810), *range(0x2060, 0x2070),
          *range(0xFDD0, 0xFDF0), *range(0xFE00, 0xFE10), *range(0xFFF0, 0xFFFC), *range(0xE0000, 0xE1000)}


def test_every_character_that_shows_nothing_is_known_and_no_other():
    for code in range(0x110000):
        letter = chr(code)
        nothing = (code in UNSEEN or code & 0xFFFE == 0xFFFE
                   or unicodedata.category(letter) in ("Cc", "Cf", "Cs", "Zl", "Zp") and code not in SEEN and letter not in "\t\n\r")
        assert shows_nothing(letter) == nothing, hex(code)
        if not nothing and letter != "\r":
            assert without_hidden(letter) == letter, hex(code)


@pytest.mark.parametrize("read,saved", [
    # Inside a name, before it and after it.
    ("Raghav\u200b Kap\u00adoor\u2060Mehta", "Raghav KapoorMehta"), ("\u200eRaghav Kapoor\u200f", "Raghav Kapoor"),
    ("\ufeffTo\u202a: M/s Neelakurinji\u202c Homes\x00", "To: M/s Neelakurinji Homes"), ("Ravi\ufe0f\U000e0061 Rao", "Ravi Rao"),
    # A joiner stays between two letters, or a letter and its sign, of a script that needs it.
    ("\u0915\u094d\u200d\u0937", "\u0915\u094d\u200d\u0937"), ("\u0915\u094d\u200c\u0937", "\u0915\u094d\u200c\u0937"),
    ("\u09b0\u200d\u09cd\u09af\u09be\u09ac", "\u09b0\u200d\u09cd\u09af\u09be\u09ac"), ("\u06a9\u06cc\u200c\u06af\u0626\u06cc", "\u06a9\u06cc\u200c\u06af\u0626\u06cc"),
    ("\u0c95\u0ccd\u200c\u0c94", "\u0c95\u0ccd\u200c\u0c94"), ("\u0d28\u0d4d\u200d\u0d31\u0d46", "\u0d28\u0d4d\u200d\u0d31\u0d46"),
    # Nowhere else: beside a space, a figure, an English letter, a picture or another script, or at either end; and of two in a row, one.
    ("\u0915\u094d\u200d \u0937", "\u0915\u094d \u0937"), ("\u0967\u200d\u0915", "\u0967\u0915"), ("Kap\u200door", "Kapoor"),
    ("\U0001f468\u200d\U0001f469", "\U0001f468\U0001f469"), ("\u0915\u200d\u0c95", "\u0915\u0c95"), ("\u200d\u0915\u200c", "\u0915"),
    ("\u0915\u094d\u200d\u200c\u0937", "\u0915\u094d\u200d\u0937"), ("\u0915\u094d\u200b\u200d\u00ad\u0937", "\u0915\u094d\u200d\u0937"),
    # The room between two words, and the end of a line, are there to be seen.
    ("Raghav\u2800Mehta\u3164Rao", "Raghav Mehta Rao"), ("one\r\ntwo\rthree\x0cfour\u2028five\x85six", "one\ntwo\nthree\nfour\nfive\nsix"),
    # A character that came as two halves is that character. A half alone is none.
    ("\ud835\udc1b\ud835 \udc1b", "\U0001d41b "),
])
def test_what_shows_nothing_goes_and_what_shows_stays(read, saved):
    assert without_hidden(read) == saved


def test_once_is_enough_and_nothing_hidden_is_left():
    chance = random.Random(31)
    some = "aZ9. \n\t\r\u0915\u094d\u0937\u0c95\u0ccd\u06a9\u200c\u200d\u200b\u00ad\u2028\x0c\u3164\ud835\udc1b\U0001f468\ufeff"
    for _ in range(20_000):
        read = "".join(chance.choice(some) for _ in range(chance.randint(0, 9)))
        saved = without_hidden(read)
        assert without_hidden(saved) == saved, ascii(read)
        assert not any(shows_nothing(letter) and letter not in JOINERS or letter == "\r" for letter in saved), ascii(read)
        assert [one for one in saved if one in "aZ9.\u0915\u094d\u0937"] == [one for one in read if one in "aZ9.\u0915\u094d\u0937"], ascii(read)


# ----------------------------------------------------------------------------------------------------------- on a typed page ---

def _typed(drawing, called, narrow=None):
    """A typed page whose file says of some of its letters that they are other characters. A `narrow` character takes up no room on it, and
    every other one as much as an a, an n or a d does."""
    table = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /A def /CMapType 2 def 1 begincodespacerange <00> <FF> "
             b"endcodespacerange %d beginbfchar " % len(called)
             + b" ".join(b"<%02X> <%s>" % (ord(letter), other.encode("utf-16-be").hex().encode()) for letter, other in called.items())
             + b" endbfchar endcmap end end")
    return _pdf_file([b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[5 0 R]/Count 1>>",
                      b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding/ToUnicode 6 0 R%s>>" % (
                          b"" if narrow is None else b"/FirstChar 32/LastChar 126/Widths[%s]" % b" ".join(
                              b"0" if code == ord(narrow) else b"556" for code in range(32, 127))),
                      b"<</Length %d>>stream\n%s\nendstream" % (len(drawing), drawing),
                      b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F1 3 0 R>>>>/Contents 4 0 R>>",
                      b"<</Length %d>>stream\n%s\nendstream" % (len(table), table)])


def _lines(*lines):
    return b"BT /F1 12 Tf 72 700 Td 14 TL " + b" T* ".join(b"(%s) Tj" % one for one in lines) + b" ET"


SAME = {"~": "~"}


@pytest.mark.parametrize("drawing,called,read", [
    # A name broken at the end of a line keeps its hyphen and its line, whatever the file calls the hyphen.
    (_lines(b"Shri Raghav Kapoor-", b"Mehta, the complainant"), SAME, "Shri Raghav Kapoor-\nMehta, the complainant"),
    (_lines(b"Shri Raghav Kapoor-", b"Mehta, the complainant"), {"-": "\u00ad"}, "Shri Raghav Kapoor-\nMehta, the complainant"),
    (_lines(b"Complaint No. 12-34 of 2026"), {"-": "\u00ad"}, "Complaint No. 12-34 of 2026"),
    # Two words do not run together where the file calls the space between them by a character that shows nothing.
    *((_lines(b"Raghav Mehta"), {" ": other}, "Raghav Mehta") for other in ("\u200b", "\x00", "\u00ad", "\x03")),
    # A hidden character that comes with a letter goes, and the letter stays.
    (_lines(b"Raghav Mehta"), {"h": "h\u200b"}, "Raghav Mehta"), (_lines(b"Raghav Mehta"), {"h": "\u200bh"}, "Raghav Mehta"),
    # A joiner stays where it is needed.
    (_lines(b"abcd"), {"a": "\u0915", "b": "\u094d", "c": "\u200d", "d": "\u0937"}, "\u0915\u094d\u200d\u0937"),
    (_lines(b"Kapcoor"), {"c": "\u200d"}, "Kapoor"),
    # A character that comes as two halves is one that shows.
    (_lines(b"a b c"), {"b": "\U0001d41b"}, "a \U0001d41b c"),
    # A letter that shows, and that the file calls by a character that does not: only the page's picture can tell what it is.
    *((_lines(b"Raghav Mehta"), {"h": other}, None) for other in ("\u200b", "\x00", "\x0c", "\x1f", "\u2028", "\u2063")),
    # Nor is a page read whose every letter the file calls a joiner.
    (_lines(b"cccc"), {"c": "\u200d"}, None),
])
def test_a_typed_page_keeps_what_shows_on_it_and_nothing_else(tmp_path, monkeypatch, drawing, called, read):
    with _live(tmp_path, monkeypatch) as case:
        data = _typed(drawing, called)
        page, = case.reader.read(data, case.reader.check(data, _digest(data)))
        assert (page["text"], page["status"], page.get("waiting")) == ((read, "read", None) if read else ("", "unread", "page"))


@pytest.mark.parametrize("hidden", ["\u200b", "\u00ad", "\x00"])
def test_a_hidden_character_of_no_width_goes_though_the_next_letters_ink_is_where_it_stands(tmp_path, monkeypatch, hidden):
    """As a word processor writes one."""
    with _live(tmp_path, monkeypatch) as case:
        data = _typed(_lines(b"Dev Arora", b"By hand"), {" ": hidden}, narrow=" ")
        page, = case.reader.read(data, case.reader.check(data, _digest(data)))
        assert (page["text"], page["status"]) == ("DevArora\nByhand", "read")


# ------------------------------------------------------------------------------------------------------ however it was read ---

def _kept(one):
    """Every word kept with a page, wherever it stands."""
    if isinstance(one, str):
        return [one]
    return [words for value in (one.values() if isinstance(one, dict) else one if isinstance(one, list) else ()) for words in _kept(value)]


def _nothing_hidden(page):
    return not any(shows_nothing(letter) or letter == "\r" for words in _kept(page) for letter in words)


def test_no_hidden_character_is_saved_with_a_paper(tmp_path, monkeypatch):
    name, seen = "Raghav\u200b Kap\u00adoor\u2060", "Raghav Kapoor"
    with _live(tmp_path, monkeypatch) as case, _front_door(case) as door:
        for data in (_word(f"To: {name}", "By hand"), f"To: {name}\r\nBy hand".encode("utf-8"), _typed(_lines(b"To: Raghav Kapoor", b"By hand"), {"h": "h\u200b"})):
            scope, _ = door.up(data)
            matter = door.act("submit", **scope, words=WORDS).json()["matter"]
            (page,), = (paper["pages"] for paper in case.store.paper_originals(account=case.account, matter=matter)["papers"])
            assert (page["text"], page["status"], page["quote"]) == (f"To: {seen}\nBy hand", "read", f"To: {seen}\nBy hand")
            assert _nothing_hidden(page)

        # A photograph, as a model reads it, and as a second look at it is kept.
        scope, _ = door.up(TAKEN["receipt.jpg"])
        sent = door.act("submit", **scope, words=WORDS).json()
        held = {"account": case.account, "turn": sent["turn"], "hold": case.store.claim(account=case.account, turn=sent["turn"], worker=identifiers.new("job"),
                                                                                         seconds=120)["hold"]}

        def original():
            return case.store.paper_originals(account=case.account, matter=sent["matter"])["papers"][0]["pages"][0]
        case.store.papers_read(**held, paper=scope["paper"], readings=[{"anchor": "D1.1", "text": f"Paid to {name}", "status": "uncertain",
                                                                        "reason": f"The name {name} is faint."}])
        assert (original()["text"], original()["reason"]) == (f"Paid to {seen}", f"The name {seen} is faint.") and _nothing_hidden(original())
        case.store.paper_looked(**held, paper=scope["paper"], anchor="D1.1", text=f"Paid to Shri {name}", doubts=[f"{name}, or Raghu\u200b"],
                                by_hand=[f"{name}: the payer"])
        page = original()
        assert (page["text"], page["quote"], page["status"]) == (f"Paid to Shri {seen}", f"Paid to Shri {seen}", "read")
        assert (page["alternatives"], page["by_hand"]) == ([f"{seen}, or Raghu"], [f"{seen}: the payer"]) and _nothing_hidden(page)


def test_a_page_whose_every_character_is_hidden_is_not_a_page_that_was_read(tmp_path, monkeypatch):
    with _live(tmp_path, monkeypatch) as case:
        data = TAKEN["receipt.jpg"]
        proof = case.reader.check(data, _digest(data))
        page, = case.reader.read(data, proof)
        case.reader.fill(page, MediaReading("\u200b\ufeff\u200b", "read"), proof["digest"], 0, "a picture")
        assert (page["text"], page["status"], page["quote"], page["reason"]) == ("", "unread", "", "No words could be read.")


def test_nothing_hidden_is_saved_with_a_translation_or_a_doubt():
    """The evaluator's own reader, which reads a picture and its English at once."""
    name, seen = "Raghav\u200b Kap\u00adoor", "Raghav Kapoor"

    def read(position, data):
        return MediaReading(f"\u0936\u094d\u0930\u0940 {name}", "uncertain", f"{name} is faint.", f"{name}", (f"{name}, or Raghu",),
                            TranslationReading("hi", f"Shri {name}", "uncertain", f"{name} is faint.", (f"Sri {name}",)))
    reader = Reader(None, lambda data: Clearance(_digest(data), "scan", "policy", "clean"), scanner="scan", policy="policy", cite=lambda text: text,
                    media=read, media_revision="stand-in-1")
    picture = base64.b64decode(paper_reader._preview(SimpleNamespace(width=8, height=8, stride=8, buffer=b"\xff" * 64)))
    page, = reader.read(picture, reader.check(picture, _digest(picture)))
    assert _nothing_hidden(page)
    assert (page["text"], page["reason"], page["speaker"], page["alternatives"]) == (
        f"\u0936\u094d\u0930\u0940 {seen}", f"{seen} is faint.", seen, [f"{seen}, or Raghu"])
    assert (page["translation"]["english"], page["translation"]["reason"], page["translation"]["alternatives"]) == (
        f"Shri {seen}", f"{seen} is faint.", [f"Sri {seen}"])


def test_a_long_paper_is_cut_into_the_same_pages_as_one_without_hidden_characters(tmp_path, monkeypatch):
    words = " ".join(f"Clause {number} of the invented agreement." for number in range(900))
    hidden = words.replace("agreement", "agree\u00adment\u200b")
    with _live(tmp_path, monkeypatch) as case:
        for data in (hidden.encode("utf-8"), _word(hidden)):
            pages = case.reader.read(data, case.reader.check(data, _digest(data)))
            assert [page["text"] for page in pages] == formats.text_pages(words) and len(pages) > 9


def test_a_reading_that_the_files_own_words_bear_out_is_not_put_right_for_a_hidden_character(tmp_path, monkeypatch):
    """A typed page with a table on it is read from its picture too, and then held to the words that the file has for it."""
    with _live(tmp_path, monkeypatch) as case:
        data = _typed(_lines(b"Raghav Kapcoor", b"By hand") + b" 60 640 400 80 re S", {"c": "\u200d"})
        proof = case.reader.check(data, _digest(data))
        page, = case.reader.read(data, proof)
        assert page["waiting"] == "page"
        case.reader.fill(page, MediaReading("Raghav Kapoor\nBy hand", "read"), proof["digest"], 0, "/9j/")  # as every JPEG begins
        case.reader.hold_to_file(page, data, proof, 0)
        assert page["typed"] is True and page["text"] == "Raghav Kapoor\nBy hand" and "prior_readings" not in page
