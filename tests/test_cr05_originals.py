"""CR-05 (docs/01_requirements.md, Appendix C), in the scratch copy: before NM relies on what a model read from a photograph or a recording,
the original is looked at again. The lead, the readers and the independent reader are scripted; the papers and the store are real."""
import base64
import json
from contextlib import closing
from types import SimpleNamespace

import pypdfium2 as pdf
import pytest

from nm.engine import inquiry, lead
from nm.engine.instructions import LEAD, PAGE_READER, TRANSCRIBER
from nm.paper_reader import _typed_alone, compared_page, compared_recording, live, spelt
from nm.paper_reader.again import as_typed
from nm.paper_reader.formats import Ffmpeg
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from standins.gateway import Scripted, asks, hand_in, in_order
from standins.library import LibraryStandIn
from tests.engine.test_lead import Turn, read
from tests.test_dr046_formats import _made
from tests.test_s11_review import OPEN, SEARCH, _board, _run, decision
from tests.test_s23_folder import assessment, save
from tests.test_s35_intake import _append, _digest, _exercise, _request, _scope


pytestmark = pytest.mark.skipif(not live.FFMPEG.is_file(), reason="the project's own ffmpeg (DR-046) is not in .tools/ffmpeg")

SLIP = "INDIA POST, ABIDS\nArticle EN 482 115 907 IN\nDelivered on 13 December 2026 at 14:12\nTo: Tulasi Book House"
WRONG = SLIP.replace("13 December", "18 December")


def page(text, status="read", reason=""):
    return json.dumps({"text": text, "status": status, "reason": reason})


def look(day="13 December 2026", other="", by_hand=()):
    """What a second look lists. It spells every detail out, as the model is asked to."""
    rows = (("Abids", "the post office", ""), ("EN 482 115 907 IN", "the article's number", ""), (day, "the day it was delivered", other),
            ("14:12", "the time it was delivered", ""), ("Tulasi Book House", "the addressee", ""))
    return json.dumps({"details": [{"what": what, "by_hand": what in by_hand, "characters": "   ".join(" ".join(word) for word in words.split()),
                                    "other": also} for words, what, also in rows]})


def last_day(day):
    return hand_in(f"The slip shows delivery on {day} December 2026 [D1.1], so the last day to reply is "
                   f"{ {13: '28 December 2026', 18: '2 January 2027'}[day]}.", kind="specific request")


class WithPaper(Turn):
    """A first message sent with one paper through the store, as the page sends it. `reads` is what a model gives, in turn, for the paper."""

    def __init__(self, case, data, words, lead, *reads):
        self.store, self.account = case.store, case.account
        self.library, self.go_on, self.reads = LibraryStandIn(self.store), GoOn(self.store), list(reads)
        self.model = Scripted(lambda call: self._read() if call["job"] in ("page_reader", "transcriber") else lead(call))
        scope = {name: value for name, value in _scope(case, data).items() if name not in ("length", "digest")}
        about = {"length": len(data), "digest": _digest(data)}
        started = self.store.paper_set_start(**scope, files=[about], request=_request())
        one = dict(scope, paper=started["papers"][0], **about)
        _append(case, one, data)
        assert self.store.paper_finalise(**one, request=_request())["state"] == "cleared"
        sent = self.store.paper_set_submit(**scope, root=started["root"], papers=started["papers"], words=words, request=_request())
        self.matter, self.turn, self.revisions = sent["matter"], sent["turn"], {sent["matter"]: 1}
        self.claim()

    def _read(self):
        one = self.reads.pop(0)
        if isinstance(one, Exception):
            raise one
        return one

    def follow(self, words):
        self.turn = self.write(words)["turn"]
        self.claim()

    def page_kept(self):
        return self.store.paper_originals(account=self.account, matter=self.matter)["papers"][0]["pages"][0]

    def looks(self):
        return [step.split("/", 1)[1] for step in self.model.calls if step.split("/")[1] in ("reading", "look")]

    def lead_calls(self):
        return [call for call in self.model.given if call["job"] == "lead"]


@pytest.fixture(scope="module")
def photo(tmp_path_factory):
    return _made("-f", "lavfi", "-i", "color=c=white:s=800x600", "-frames:v", "1", ending="jpg", folder=tmp_path_factory.mktemp("photo"))


@pytest.fixture(scope="module")
def call(tmp_path_factory):
    return _made("-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-c:a", "libmp3lame", "-b:a", "48k", ending="mp3",
                 folder=tmp_path_factory.mktemp("call"))


@pytest.fixture
def case(tmp_path, photo, call):
    with _exercise(tmp_path, documents=(photo, call), deferred=True, ffmpeg=Ffmpeg(live.FFMPEG, tmp_path / "work")) as made:
        yield made


def reader(*answers):
    return Scripted(in_order(*answers), identity="stand-in-review")


TYPED = "BANK CONFIRMATION\nPaid to Neelakurinji Homes\n1 02 Dec 2026 500\n2 05 Dec 2026 6,25,000\nRemark: B-504 last instalment"
READ = "**BANK CONFIRMATION**\n\nPaid to Neelakurinji Homes\n\n| 1 | 02 Dec 2026 | 500 |\n| 2 | 05 Dec 2026 | 6,25,000 |\n\nRemark: B-504 last instalment"


@pytest.mark.parametrize("reading,kept", [
    (READ, READ),
    (READ.replace("Neelakurinji", "Neelakurunji"), READ),             # one letter misread
    (READ.replace("Neelakurinji", "Neela kurinji"), READ),            # a word broken in two
    (READ.replace("Neelakurinji", "Neelakuri[?]ji"), READ),           # a letter the model was not sure of
    (READ.replace("6,25,000", "6,25,000 [?]"), READ),
    (READ.replace("6,25,000", "6,52,000"), None),                     # a figure that differs is never settled so
    (READ.replace("500", "TEMP").replace("6,25,000", "500").replace("TEMP", "6,25,000"), None),  # nor one in another's place
    (READ + "\n\nReceived 17 DEC 2026", None),                       # a stamp, which nobody typed
    (READ + "\n\n[unreadable]", None),
    (READ.replace("\n\nRemark: B-504 last instalment", ""), None),   # typed words that do not show in the picture
    ("", None),
])
def test_the_words_typed_in_the_file_bear_out_a_reading_or_leave_it_to_a_second_look(reading, kept):
    assert as_typed(reading, TYPED) == kept


def _ruled(*lines, drawn=""):
    """A typed page with a ruled box round its words, as a table has. Code alone does not take such words for what the page shows."""
    words = "".join(f"BT /F1 12 Tf 60 {690 - 24 * at} Td ({line}) Tj ET\n" for at, line in enumerate(lines))
    stream = f"0 0 0 RG 1 w 50 {680 - 24 * len(lines)} 400 {24 * len(lines) + 20} re S\n0 0 0 rg\n{words}{drawn}"
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>",
               f"<< /Length {len(stream)} >>\nstream\n{stream}endstream"]
    data, refs = "%PDF-1.4\n", ["0000000000 65535 f \n"]
    for number, one in enumerate(objects, 1):
        refs.append(f"{len(data):010} 00000 n \n")
        data += f"{number} 0 obj\n{one}\nendobj\n"
    return (f"{data}xref\n0 {len(refs)}\n{''.join(refs)}trailer\n<< /Root 1 0 R /Size {len(refs)} >>\nstartxref\n{len(data)}\n%%EOF\n").encode()


PICTURE = "q 60 0 0 40 480 60 cm BI /W 1 /H 1 /CS /G /BPC 8 /F /AHx ID 00> EI Q\n"


@pytest.mark.parametrize("drawn,alone", [
    ("", True),
    ("60 500 m 300 500 l S\n60 480 100 12 re f\n", True),                       # a rule and a filled heading
    ("60 500 m 64 508 l 70 498 l S\n", False),                                  # a line drawn by hand
    ("60 500 m 70 520 90 480 110 500 c S\n", False),                            # a signature
    (PICTURE, False),                                                            # a stamp or a logo
    ("BT /F1 12 Tf 60 300 Td 1 1 1 rg (Received on 17 December) Tj ET\n", False),  # white words, which may stand on a dark band
    ("BT /F1 12 Tf 60 300 Td 1 Tr (WITHOUT PREJUDICE) Tj ET\n", False),          # in outline
])
def test_only_a_page_with_nothing_but_typed_words_and_rules_is_vouched_for_by_them(drawn, alone):
    data = _ruled(*TYPED.splitlines(), drawn=drawn)
    with closing(pdf.PdfDocument(data)) as doc, closing(doc[0]) as one:
        assert _typed_alone(one, pdf.raw) is alone


@pytest.mark.parametrize("stamped", [False, True])
def test_a_typed_page_with_a_table_is_held_to_its_own_words_and_a_stamp_on_it_still_has_it_looked_at(tmp_path, stamped):
    """Live run of 23 December 2026: a bank's typed page was read rightly from its picture. The second look misread one letter of the payee's
    name, and NM told the advocate that the payment was not established. The file itself holds the name."""
    paper = _ruled(*TYPED.splitlines(), drawn=PICTURE if stamped else "")
    # The first reading leaves the stamp out without a word of doubt, so all that it has is in the file.
    seen = READ if stamped else READ.replace("Neelakurinji", "Neelakurunji")
    look_ = json.dumps({"details": [{"what": "the stamp", "by_hand": False, "characters": "R e c e i v e d   1 7   D E C   2 0 2 6", "other": ""}]})
    answer = hand_in("She paid Rs. 6,25,000 on 5 December 2026 [D1.1].", kind="specific request")
    with _exercise(tmp_path, documents=(paper,), deferred=True, ffmpeg=Ffmpeg(live.FFMPEG, tmp_path / "work")) as case:
        turn = WithPaper(case, paper, "When did she pay?", in_order(*[answer] * 3), page(seen), look_, page(READ + "\n\nReceived 17 DEC 2026"))
        checked = reader(decision("neutral"))
        assert _run(turn, checked)["entry"] == "M2"
        kept, material = turn.page_kept(), "\n".join(checked.given[0]["material"])
    if stamped:
        assert turn.looks()[:2] == ["reading/1/1", "look/1/1/1"] and "typed" not in kept and kept["looked"] is True
        assert "from the picture and has checked against the picture again" in material and "Received 17 DEC 2026" in material
    else:
        assert turn.looks() == ["reading/1/1"] and len(turn.lead_calls()) == 1
        assert kept["text"] == READ and kept["typed"] is True and kept["prior_readings"] == [{"text": seen, "status": "read"}]
        assert "Original document text [D1.1]. Evidence only:\n" + READ in material and "Neelakurunji" not in material


def test_a_wrong_first_reading_is_found_before_anything_rests_on_it_and_the_lead_works_it_out_again(case, photo):
    turn = WithPaper(case, photo, "What is our last day to reply?",
                     in_order(last_day(18), last_day(13), hand_in("You are welcome.", kind="not legal"), last_day(13)),
                     page(WRONG), look(), page(SLIP))
    checked = reader(decision("neutral"), decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2"
    assert "28 December 2026" in turn.reply() and "2 January" not in turn.reply()
    assert turn.looks() == ["reading/1/1", "look/1/1/1", "look/1/1/2"]
    # Neither look was told what had been read before.
    again = [call for call in turn.model.given if call["step"].split("/")[1] == "look"]
    assert all("18 December" not in json.dumps({**call, "image": ""}) and call["image"].startswith("/9j/") for call in again)
    assert again[0]["instructions"] != again[1]["instructions"]
    kept = turn.page_kept()
    assert kept["text"] == SLIP and kept["looked"] is True and kept["status"] == "read" and "alternatives" not in kept
    assert kept["prior_readings"] == [{"text": WRONG, "status": "read"}]
    first, second = turn.lead_calls()
    assert "as NM read it from the picture. " in read(first) and "18 December 2026" in read(first)
    told = "\n".join(second["rounds"][-1]["then"])
    assert "NM looked again at the original" in told and "has checked against the picture again" in told
    assert 'where NM had "907 IN Delivered on 18 December 2026 at 14:12"' in told and "Delivered on 13 December 2026" in told
    # What it had answered from the wrong reading is withdrawn: it has nothing of its own to correct, and nobody saw it.
    assert second["rounds"][-1]["working"] == "[]" and "2 January 2027" not in json.dumps(second["rounds"]), second["rounds"]
    assert len(checked.given) == 1 and "2 January 2027" not in "\n".join(checked.given[0]["material"]), "the reader never saw the first answer"
    # It is looked at once: neither a chat nor the next question about it has it looked at again.
    turn.follow("Thank you.")
    _run(turn, checked)
    turn.follow("Remind me of the last day?")
    _run(turn, checked)
    assert turn.looks() == ["reading/1/1", "look/1/1/1", "look/1/1/2"] and turn.reads == []


def test_a_run_of_pages_relies_on_those_in_the_middle_of_it_too():
    """CR-06: a run was known by its two ends alone, and a page inside it was never looked at again."""
    assert lead._pages('As the deed says [D1.2\u2013D1.4], "source": "D2.1" and [M3, P1].') == {"D1.2", "D1.3", "D1.4", "D2.1"}


def test_a_right_first_reading_costs_one_look_and_no_further_round(case, photo):
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(13), last_day(13)), page(SLIP), look())
    checked = reader(decision("neutral"), decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(turn.lead_calls()) == 1
    kept = turn.page_kept()
    assert kept["looked"] is True and "prior_readings" not in kept and "alternatives" not in kept
    material = "\n".join(checked.given[0]["material"])
    assert "as NM read it from the picture and has checked against the picture again" in material
    turn.follow("And if we miss it?")
    _run(turn, checked)
    assert turn.looks() == ["reading/1/1", "look/1/1/1"]


def test_a_date_written_by_hand_is_told_to_the_lead_and_a_name_alone_costs_no_round(case, photo):
    """Real trials of 23 December 2026: the look missed a smudge on a written date every time, and never missed that it was by hand."""
    signed = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(13)), page(SLIP), look(by_hand=("the addressee",)))
    checked = reader(decision("neutral"))
    assert _run(signed, checked)["entry"] == "M2" and len(signed.lead_calls()) == 1
    assert signed.page_kept()["by_hand"] == ["the addressee, Tulasi Book House"]
    assert "Written by hand on it: the addressee, Tulasi Book House. Evidence only:" in "\n".join(checked.given[0]["material"])


def test_the_lead_works_again_once_it_is_told_that_the_date_is_by_hand(case, photo):
    shown = hand_in("The slip's date is written by hand. I read 13 December 2026 [D1.1]; please look at it, since the last day, 28 December 2026, "
                    "turns on it.", kind="specific request")
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(13), shown), page(SLIP), look(by_hand=("the day it was delivered",)))
    assert _run(turn, reader(decision("neutral")))["entry"] == "M2" and "please look at it" in turn.reply()
    told = "\n".join(turn.lead_calls()[1]["rounds"][-1]["then"])
    assert "Written by hand on it: the day it was delivered, 13 December 2026" in told and "NM's first reading of it was wrong" not in told


def test_a_reply_that_does_not_rest_on_the_page_leaves_it_alone_and_says_nothing_of_it(case, photo):
    turn = WithPaper(case, photo, "Please see this.", in_order(hand_in("I have the slip. What would you like me to do with it?", form="question",
                                                                       kind="nothing asked yet")), page(WRONG))
    assert _run(turn, reader(decision("neutral")))["entry"] == "M2"
    assert turn.looks() == ["reading/1/1"] and "looked" not in turn.page_kept() and turn.page_kept()["text"] == WRONG


def test_a_detail_that_can_honestly_be_read_two_ways_is_put_to_the_lead_and_stays_with_the_page(case, photo):
    asked = hand_in("The slip's day can be read as 13 or 18 December 2026 [D1.1]. Which is it?", form="question", kind="specific request")
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(13), asked), page(SLIP), look(other="18 December 2026"))
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and turn.reply().endswith("Which is it?")
    assert turn.page_kept()["alternatives"] == ["the day it was delivered: 13 December 2026 or 18 December 2026"]
    assert turn.page_kept()["status"] == "read" and turn.page_kept()["text"] == SLIP
    for given in ("\n".join(turn.lead_calls()[1]["rounds"][-1]["then"]), "\n".join(checked.given[0]["material"])):
        assert "These can be read in more than one way: the day it was delivered: 13 December 2026 or 18 December 2026" in given


@pytest.mark.parametrize("answer, doubted", [
    (hand_in('The slip\'s day can be read as "13 December 2026" or "18 December 2026" [D1.1]. Which is it?', form="question", kind="specific request"), False),
    (hand_in('The slip says "21 December 2026" [D1.1].', kind="specific request"), True)])
def test_either_possible_reading_can_be_quoted_from_the_page_and_anything_else_is_put_to_the_reader(case, photo, answer, doubted):
    """Real run of 23 December 2026: the check that a quotation is in its source knew only the page's first reading, and withheld the other.

    CR-06 (C4, the owner, 23 December 2026): words that the page does not have in any reading used to go back to the lead, and then be withheld. NM can
    have misread the page, so that is a doubt now, and the independent reader's to settle."""
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(13), answer), page(SLIP), look(other="18 December 2026"))
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(turn.lead_calls()) == 2 and turn.reply() == json.loads(answer)["reply"]
    assert ("21 December 2026" in next((one for one in checked.given[0]["material"] if "could not tell whether these are right" in one), "")) is doubted


def test_where_no_two_readings_agree_with_the_look_the_first_stands_and_the_doubt_is_shown(case, photo):
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(18), last_day(18)), page(WRONG), look(), page(WRONG))
    _run(turn, reader(decision("neutral")))
    kept = turn.page_kept()
    assert kept["text"] == WRONG and "prior_readings" not in kept and kept["alternatives"] == ["the day it was delivered: 13 December 2026"]


FAINT = "The name of the post office is faint."


def test_a_page_that_was_first_read_with_a_small_doubt_can_be_relied_on_once_it_was_looked_at_again(case, photo):
    """Real run of 23 December 2026: a few faint letters in one name made a whole notice unusable, NM hedged every word of it, and the turn
    ended in a pause when a sum was worked out from it."""
    count = ("calculate_window", dict(trigger=dict(source="[D1.1]", text="13 December 2026", date="2026-12-13"), last=dict(source="M1", text="fifteen days", number=15, unit="day"),
                                      rule=dict(source="M1", text="fifteen days"), include_trigger="no", excluded=[], shift="no", closed=[]))
    turn = WithPaper(case, photo, "It gives us fifteen days. What is our last day to reply?", in_order(asks(count), last_day(13)),
                     page(SLIP, "uncertain", FAINT), look())
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and "withheld" not in turn.reply() and "28 December 2026" in turn.reply()
    first, second = turn.lead_calls()
    assert f"Reading uncertain: {FAINT}" in read(first) and "unavailable as exact evidence" not in read(first)
    assert "Final window 2026-12-14 to 2026-12-28" in json.dumps(second["rounds"])
    kept = turn.page_kept()
    assert kept["status"] == "read" and kept["text"] == SLIP and kept["prior_readings"] == [{"text": SLIP, "status": "uncertain", "reason": FAINT}]
    told = "\n".join(checked.given[0]["material"])
    assert "has checked against the picture again. Before that check, NM's first reading was unsure of part of it: The name of the post office is faint. Evidence" in told
    assert "first reading of it was wrong" not in told


def test_a_count_from_an_original_that_stays_uncertain_says_so_and_the_reader_is_told(case, photo):
    """CR-06 (C1 and C4, the owner, 23 December 2026): the calculator used to refuse such a page, "could not be read well enough to be used as exact
    evidence". Code cannot tell there, so it counts from the lead's own reading, says that it did, and leaves it to the reader. The turn goes on."""
    count = ("calculate_window", dict(trigger=dict(source="D1.1", text="13 December 2026", date="2026-12-13"), last=dict(source="M1", text="fifteen days", number=15, unit="day"),
                                      rule=dict(source="M1", text="fifteen days"), include_trigger="no", excluded=[], shift="no", closed=[]))
    turn = WithPaper(case, photo, "It gives us fifteen days. What is our last day to reply?",
                     in_order(asks(count), hand_in("If the slip says 13 December, the last day is 28 December 2026 [C1]. Please send a clearer photograph of it.",
                                                   form="question", kind="specific request")),
                     page(SLIP, "uncertain", FAINT), '{"details": [{"words"')
    checked = reader(SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M2"
    counted = "13 December 2026 [D1.1], where the reading is uncertain"
    assert counted in turn.lead_calls()[1]["rounds"][0]["answers"][0]["words"]
    assert f"[C1]\", \"wrong\": \"This was worked out from words that code could not check by itself: {counted}." in "\n".join(checked.given[0]["material"])


def test_the_look_comes_before_a_date_is_put_on_the_board_and_the_board_never_shows_the_wrong_one(case, photo):
    def put(day):
        return asks(("put_on_board", {"kind": "date", "words": f"Notice delivered on {day} December 2026",
                                      "quote": {"text": f"Delivered on {day} December 2026", "source": "D1.1"}}))
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(put(18), put(13), last_day(13)), page(WRONG), look(), page(SLIP))
    _run(turn, reader(decision("neutral")))
    refused = turn.lead_calls()[1]["rounds"][0]["answers"][0]["words"]
    assert refused.startswith("A note from NM, not from the advocate. ") and "NM looked again at the original" in refused and "13 December 2026" in refused and "could not be done" in refused
    assert [one["words"] for one in _board(turn)["in_steps"]] == ["Notice delivered on 13 December 2026"]
    assert len(turn.lead_calls()) == 3 and turn.looks() == ["reading/1/1", "look/1/1/1", "look/1/1/2"]


@pytest.mark.parametrize("crash", [False, True])
def test_all_that_a_round_asked_for_from_a_corrected_page_is_handed_back_and_can_be_asked_for_again_as_it_was(case, photo, crash):
    """CR-06: only the first request was handed back, so that a second one of the same round put the wrong date on the board, with no more than a
    doubt. And where the correction had left its words alone, asking again was refused as a failed request repeated."""
    def entry(kind, words, text):
        return "put_on_board", {"kind": kind, "words": words, "quote": {"text": text, "source": "D1.1"}}
    sent = entry("fact", "The notice went as article EN 482 115 907 IN", "Article EN 482 115 907 IN")
    wrong = entry("date", "Notice delivered on 18 December 2026", "Delivered on 18 December 2026")
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(asks(sent, wrong), asks(sent), last_day(13)), page(WRONG), look(), page(SLIP))
    if crash:
        # Between the two requests: what the first was answered is saved by then, and the second is not.
        save, saved = turn.store.save_step, []
        def stops(**step):
            saved.append(step["step"].split("/", 1)[1])
            if saved[-1] == "library/1/2":
                raise Failure("store.busy")
            return save(**step)
        turn.store.save_step = stops
        with pytest.raises(Failure):
            _run(turn, reader(decision("neutral")))
        assert "library/1/1" in saved
        turn.store.save_step = save
        turn.crashed()
    _run(turn, reader(decision("neutral")))
    [round_one] = turn.lead_calls()[1]["rounds"]
    assert all("could not be done" in one["words"] for one in round_one["answers"]) and "could not be used" not in "\n".join(round_one["then"])
    assert [one["words"] for one in _board(turn)["in_steps"]] == ["The notice went as article EN 482 115 907 IN"]


def test_a_turn_run_again_neither_buys_a_look_twice_nor_loses_what_it_showed(case, photo):
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(18), last_day(13)),
                     page(WRONG), look(), Failure("gateway.provider_temporary"), page(SLIP))
    checked = reader(Failure("gateway.provider_temporary"), decision("neutral"))
    with pytest.raises(Failure):
        _run(turn, checked)                                          # it stops between the look and the fresh reading
    assert "looked" not in turn.page_kept()
    turn.crashed()
    with pytest.raises(Failure):
        _run(turn, checked)                                          # and again, after the lead's second answer
    turn.crashed()
    assert _run(turn, checked)["entry"] == "M2" and "28 December 2026" in turn.reply()
    calls = {step.split("/", 1)[1]: count for step, count in turn.model.calls.items()}
    assert calls == {"reading/1/1": 1, "lead/1": 1, "look/1/1/1": 1, "look/1/1/2": 2, "lead/2": 1}


def test_a_look_that_cannot_be_used_leaves_the_page_marked_as_not_checked_again(case, photo):
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(13)), page(SLIP), '{"details": [{"words"')
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and "looked" not in turn.page_kept()
    assert "not yet checked against the picture again" in "\n".join(checked.given[0]["material"])
    assert "not yet checked" not in "\n".join(turn.lead_calls()[0]["material"])


def test_a_recording_is_heard_again_and_a_third_hearing_settles_where_they_differ(case, call):
    right, wrong = "The bank sent the cheque back on 27 November.", "The bank sent the cheque back on 22 November."
    def told(day):
        return hand_in(f"The client said that the cheque came back on {day} November [D1.1].", kind="specific request")
    turn = WithPaper(case, call, "When did the client say the cheque came back?", in_order(told(22), told(27)), wrong, right, right)
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and "27 November" in turn.reply()
    assert turn.looks() == ["reading/1/1", "look/1/1/1", "look/1/1/2"] and turn.page_kept()["text"] == right
    heard = [call for call in turn.model.given if call["job"] == "transcriber"]
    assert all(base64.b64decode(one["recording"])[:4] == b"RIFF" and one["material"] == [] for one in heard)
    assert turn.store.passage(account=turn.account, matter=turn.matter, entry="M2", source=1)["called"] == "the advocate's paper 1, recording, 0:00 to 0:04"


def test_an_entry_already_on_the_board_goes_when_its_page_is_found_to_say_something_else(case, photo):
    """The board was filled before CR-05, from a reading that nobody had checked."""
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(13)), page(WRONG))
    using = SimpleNamespace(store=turn.store, settings=None, setting=LEAD, page_reader=PAGE_READER, transcriber=TRANSCRIBER, before_issue=None,
                            call_model=turn.model.call_model, may_i_go_on=lambda **_: {"answer": "go on"}, before_model=None)
    assert lead._Turn(using, account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)._read_papers()
    scope = dict(account=turn.account, turn=turn.turn, hold=turn.hold)
    turn.store.put_on_board(**scope, kind="date", words="Delivered on 18 December 2026", quote={"text": "Delivered on 18 December 2026", "source": "D1.1"})
    assert len(_board(turn)["in_steps"]) == len(turn.store.notes_on_board(account=turn.account, turn=turn.turn)["notes"]) == 1
    item, = turn.store.papers_waiting(**scope, again=True)["waiting"]
    assert turn.store.papers_waiting(**scope)["waiting"] == [] and item["kind"] == "page"
    turn.store.paper_looked(**scope, paper=item["paper"], anchor=item["anchor"], text=SLIP)
    assert "in_steps" not in _board(turn) and turn.store.notes_on_board(account=turn.account, turn=turn.turn) == {"notes": []}
    # What was kept once is not changed by a second telling.
    turn.store.paper_looked(**scope, paper=item["paper"], anchor=item["anchor"], text=WRONG)
    assert turn.page_kept()["text"] == SLIP and turn.store.papers_waiting(**scope, again=True)["waiting"] == []


def test_code_compares_words_and_figures_and_overlooks_only_how_they_are_written():
    def seen(*rows):
        return [dict(zip(("words", "what", "other"), (*row, "")[:3])) for row in rows]
    kept = "Rs.4,85,000/- payable to Naveen Timber Depot, dated 09-12-2026"
    assert compared_page(kept, seen(("Rs. 4,85,000", "sum"), ("NAVEEN TIMBER DEPOT", "payee"), ("9.12.2026", "date"))).text is None
    for wrong in (seen(("Rs. 4,35,000", "sum"), ("Naveen Timber Depot", "payee"), ("09-12-2026", "date")),
                  seen(("Rs. 4,85,000", "sum"), ("Navin Timber Depot", "payee"), ("09-12-2026", "date")),
                  seen(("Naveen Timber Depot", "payee"), ("09-12-2026", "date"))):
        assert compared_page(kept, wrong) is None, "a different or an unlisted figure or name needs a fresh reading"
    # The same day found twice where it is written once, and one name inside another, are not taken as agreement.
    assert compared_page("Booked 13 December, delivered 18 December", seen(("13 December", "booked"), ("13 December", "delivered"))) is None
    assert compared_page("Nityanand Rao", seen(("Anand Rao", "payer"))) is None
    # A look may run a detail's words or figures together, and a page may break them: that is no difference. One figure inside another is.
    run_on = seen(("HarithaVempaty", "name"), ("500029", "postal code"), ("Rs.24,000", "rent"))
    assert compared_page("Haritha\nVempaty, Hyderabad 500 029, Rs. 24,000", run_on).doubts == ()
    for wrong in ("Haritha Vempatty, Hyderabad 500 029, Rs. 24,000", "Haritha Vempaty, Hyderabad 500 029, Rs. 2,40,000"):
        assert compared_page(wrong, run_on) is None and len(compared_page(wrong, run_on, wrong).doubts) == 1
    # A nought before the next figure on the line is not taken for part of a sum that ends in noughts.
    assert compared_page("Rent 24,000.00 06-10-2026", seen(("24,000.00", "sum"), ("06-10-2026", "day"))).text is None
    assert compared_page("Rent 24,000.05 06-10-2026", seen(("24,000.00", "sum"), ("06-10-2026", "day"))) is None
    # In a script without capitals, a vowel sign makes another name.
    assert compared_page("రామ", seen(("రమ", "name"))) is None and compared_page("రామ ౧౩", seen(("రామ", "name"), ("13", "number"))).text is None
    assert compared_recording("Yes, on the 27th.", "yes on the 27th") is not None and compared_recording("fifteen", "fifty") is None
    assert compared_recording("I paid fifteen.", "", "").text is None and compared_recording("I paid fifteen.", "", "").doubts


@pytest.mark.parametrize("first, listed, fresh, put_right, doubts", [
    # The look bears the new sum out, and neither reading of the name: only the sum was wrong.
    ("Pay Naveen Stores Rs. 4,35,000 on demand", [("payee", "Nayeem Stores"), ("sum", "Rs. 4,85,000")], "Pay Nayeen Stores Rs. 4,85,000 on demand",
     [("Stores Rs. 4,35,000 on demand", "Stores Rs. 4,85,000 on demand")],
     ["payee: Nayeem Stores", '"Pay Naveen Stores Rs." or "Pay Nayeen Stores Rs."']),
    # An ordinary word that no look lists: which of the two readings has it right is not known.
    ("The tenant shall not sublet. Rent Rs. 9,000", [("rent", "Rs. 6,000")], "The tenant shall sublet. Rent Rs. 6,000",
     [("sublet. Rent Rs. 9,000", "sublet. Rent Rs. 6,000")],
     ['"The tenant shall not sublet. Rent Rs." or "The tenant shall sublet. Rent Rs."']),
    # The first reading had the day as the look has it, and the new one has not: there the new one is no correction.
    ("Received on 13 June, 24 bags of 46 kg", [("day", "13 June"), ("number", "21 bags"), ("weight", "40 kg")], "Received on 18 June, 21 bags of 40 kg",
     [("June, 24 bags of", "June, 21 bags of"), ("bags of 46 kg", "bags of 40 kg")],
     ["day: 13 June", '"Received on 13 June," or "Received on 18 June,"']),
    # A name that the page itself writes as the first reading had it is not called wrong; a day that also stands elsewhere is.
    ("SUNITA KAMATH, Advocate. Sent 18 June, received 18 June. Signed Sunita Kamath", [("head", "SUNITA KAMATH"), ("sent", "18 June"), ("received", "13 June"), ("signed", "Sunita Kamat")],
     "SUNITA KAMATH, Advocate. Sent 18 June, received 13 June. Signed Sunita Kamat", [("Sent 18 June, received 18 June. Signed Sunita", "Sent 18 June, received 13 June. Signed Sunita")],
     ['"June. Signed Sunita Kamath" or "June. Signed Sunita Kamat"']),
    # Real run of 23 December 2026: a break inside a name, and the reader's own mark, are no other reading of it.
    ("SUNITA KAMATH, Advocate. Rent Rs. 9,000", [("head", "SUNITA KAMATH"), ("rent", "Rs. 6,000")], "SUNITA KAMAT H, Advocate. Rent Rs. 6,000",
     [("Advocate. Rent Rs. 9,000", "Advocate. Rent Rs. 6,000")], []),
    ("Rent Rs. 9,000. Signed Sunita Kamat[h?]", [("rent", "Rs. 6,000"), ("signed", "Sunita Kamath")], "Rent Rs. 6,000. Signed Sunita Kamath",
     [("Rent Rs. 9,000. Signed Sunita Kamat[h?]", "Rent Rs. 6,000. Signed Sunita Kamath")], []),
    # A place of which the look bears out one half and not the other is not settled by the half.
    ("On 13 Sunit signed for Rs. 9,000", [("day", "13"), ("name", "Sunita"), ("sum", "Rs. 6,000")], "On 18 Sunita signed for Rs. 6,000",
     [("signed for Rs. 9,000", "signed for Rs. 6,000")], ["day: 13", '"On 13 Sunit signed for Rs." or "On 18 Sunita signed for Rs."']),
])
def test_a_new_reading_takes_the_first_ones_place_only_where_the_look_bears_it_out(first, listed, fresh, put_right, doubts):
    settled = compared_page(first, [dict(what=what, words=words, other="") for what, words in listed], fresh)
    assert settled.text == fresh and list(settled.doubts) == doubts
    page = {"anchor": "D1.1", "text": fresh, "status": "read", "image": "/9j/", "looked": True, "alternatives": doubts, "prior_readings": [{"text": first, "status": "read"}]}
    told = inquiry.original(page).partition(". These can be read in more than one way: ")
    assert told[0].partition("NM's first reading of it was wrong: ")[2].partition(". Evidence only:")[0] == "; ".join(f'where NM had "{one}", the picture has "{other}"' for one, other in put_right)
    assert told[2].partition(". Evidence only:")[0] == " / ".join(doubts)


def test_a_name_first_read_as_the_rest_of_what_was_sent_has_it_is_told_as_a_doubt(case, photo):
    """Real runs of 23 December 2026: a plain payee was read rightly at first and wrongly at both later looks, and NM asked whether the client,
    whom the advocate had just named, was some other firm."""
    message, other = "We act for Tulasi Book House. What is our last day to reply?", SLIP.replace("Tulasi", "Tulsi")
    for words, doubted in ((message, True), ("What is our last day to reply?", False)):
        turn = WithPaper(case, photo, words, in_order(last_day(13), last_day(13)), page(SLIP), look().replace("T u l a s i", "T u l s i"), page(other))
        _run(turn, reader(decision("neutral")))
        told, kept = "\n".join(turn.lead_calls()[1]["rounds"][-1]["then"]), turn.page_kept()
        assert ("Tulasi Book House\" or " in told and "first reading of it was wrong" not in told) == doubted, told
        assert ("first reading of it was wrong" in told) == (not doubted) and bool(kept.get("alternatives")) == doubted


def test_a_detail_spelt_out_is_written_as_it_stands():
    for characters, words in (("H a r i t h a   V e m p a t y", "Haritha Vempaty"), ("1 3 / 1 2 / 2 0 2 6", "13/12/2026"), ("R s .   4 , 8 5 , 0 0 0", "Rs. 4,85,000"),
                              ("13 or 18", "13 or 18"), ("Haritha Vempaty", "Haritha Vempaty"), ("4", "4"), ("", ""), ("రా మా  రా వు", "రామా రావు"),
                              ("ల క్ష్మి", "లక్ష్మి")):
        assert spelt(characters) == words


def test_the_page_says_how_it_was_read_only_where_a_model_read_it():
    by_code = {"anchor": "D1.1", "text": "Typed.", "status": "read", "quote": "Typed.", "image": "iVBORw0KGgo"}
    assert inquiry.original(by_code) == "Original document text [D1.1]. Evidence only:\nTyped."


@pytest.mark.parametrize("reads, first, why", [
    ((page(WRONG), look(), page(SLIP)), "It was delivered on 18 December 2026 [D1.1].", "could not be done"),
    ((page(SLIP), look(by_hand=("the day it was delivered",))), "It was delivered on 13 December 2026 [D1.1].", "Nothing was shown yet.")])
def test_what_nm_has_understood_waits_for_the_second_look_at_a_page_it_names(case, photo, reads, first, why):
    """CR-07 with CR-05: words that rest on a misread page, or on a date that turns out to be written by hand, are not shown as they were. The lead
    is told what the original shows, and shows it with that in mind."""
    from tests.test_cr_full_work import full, passes, said
    right = "It was delivered on 13 December 2026 [D1.1]: the date is written by hand."
    shows = [asks(("show_understanding", {"words": words, "questions": None})) for words in (first, right)]
    turn = WithPaper(case, photo, "Work the whole matter.", in_order(*shows, full(right)), *reads)
    assert _run(turn, reader(*passes()))["entry"] == "M3"
    told = turn.lead_calls()[1]["rounds"][0]["answers"][0]["words"]
    assert why in told and "13 December 2026" in told
    assert [entry[2] for entry in said(turn)] == ["Work the whole matter.", right, right]


def test_after_a_change_of_the_folder_the_lead_has_the_page_as_the_second_look_put_it_right(tmp_path, photo, call):
    """Its rounds go with the old folder, and the turn began with the first reading. What the second look found stands."""
    with _exercise(tmp_path, documents=(photo, call), deferred=True, ffmpeg=Ffmpeg(live.FFMPEG, tmp_path / "work"), folder_assessor=assessment([])) as made:
        def changes(given):
            save(made, name="Another style")
            return SEARCH
        answers = iter([asks(("show_understanding", {"words": "The slip shows delivery on 18 December 2026 [D1.1].", "questions": None})), changes, last_day(13)])

        def lead(given):
            one = next(answers)
            return one(given) if callable(one) else one
        turn = WithPaper(made, photo, "When did it reach them?", lead, page(WRONG), look(), page(SLIP))
        assert _run(turn, reader(SEARCH, OPEN, decision("full")))["entry"] == "M2"
        last = "\n\n".join(turn.lead_calls()[-1]["material"])
        assert last.index("Delivered on 18 December 2026") < last.index("Delivered on 13 December 2026")


def test_after_a_crash_what_was_put_off_says_nothing_of_what_else_the_round_asked_for(case, photo):
    """The date on the page is written by hand, so the understanding is put off until the lead has that in mind. The page reads as it did, so what
    the same round puts on the board from it goes up, whether or not the round was run again in between."""
    from tests.test_cr_full_work import full, passes
    words = "It was delivered on 13 December 2026 [D1.1]."
    both = asks(("show_understanding", {"words": words, "questions": None}),
                ("put_on_board", {"kind": "date", "words": "The slip came.", "quote": {"source": "D1.1", "text": "13 December 2026"}, "last_day": None, "instead_of": None}))
    turn = WithPaper(case, photo, "Work the whole matter.", in_order(both, full(words)), page(SLIP), look(by_hand=("the day it was delivered",)))
    saves, broken = turn.store.save_step, []

    def breaks(**given):
        if given["step"].endswith("/library/1/2") and not broken:
            broken.append(1)
            raise Failure("store.write_failed")
        return saves(**given)
    turn.store.save_step = breaks
    with pytest.raises(Failure):
        _run(turn, reader())
    turn.crashed()
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    first, second = (one["words"] for one in turn.lead_calls()[-1]["rounds"][0]["answers"])
    assert "Nothing was shown yet." in first and "before it looked at the original again" not in second
    assert [one["words"] for one in _board(turn)["in_steps"]] == ["The slip came."]


def test_an_entry_of_the_account_whose_page_cannot_be_opened_just_now_says_so_and_stays(case, photo, monkeypatch):
    from tests.test_cr_full_work import account, full, note, passes
    delivered = asks(("keep_account", {"entries": [note("It was delivered on 13 December 2026.", "D1.1")]}))
    turn = WithPaper(case, photo, "Work the whole matter.", in_order(delivered, full()), page(SLIP), look())
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    turn.follow("And the costs?")
    with monkeypatch.context() as now:
        def closed(*_):
            raise Failure("paper.unreadable_now")
        now.setattr(case.kept, "_current_paper", closed)
        assert account(turn)["entries"][0]["look_again"] == ["[D1.1] cannot be opened just now"]
    assert "look_again" not in account(turn)["entries"][0]


def test_an_entry_in_the_account_of_the_issues_waits_for_the_second_look_and_is_marked_when_its_page_reads_differently_later(case, photo):
    """CR-12 with CR-05. The first turn's look cannot be used, so the entry is kept from the first reading; the second turn's look puts that right."""
    from tests.test_cr_full_work import account, full, keeps, note, passes
    delivered = asks(("keep_account", {"entries": [note("It was delivered on 18 December 2026.", "D1.1")]}))
    turn = WithPaper(case, photo, "Work the whole matter.", in_order(delivered, full()), page(WRONG), "no list at all", look(), page(SLIP))
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    turn.follow("What is our last day to reply?")
    assert "look_again" not in account(turn)["entries"][0]
    lead_, marked = in_order(last_day(18), keeps(note("It was delivered on 13 December 2026.", "D1.1", entry=1)), last_day(13)), []

    def looks(call):
        marked.append(account(turn)["entries"][0].get("look_again"))
        return lead_(call)
    turn.model._script = lambda call: turn._read() if call["job"] in ("page_reader", "transcriber") else looks(call)
    assert _run(turn, reader(decision("neutral")))["entry"] == "M4" and marked == [None, ["[D1.1] reads differently now"], ["[D1.1] reads differently now"]]
    turn.follow("Thank you. And the costs?")
    assert [(one["words"], one.get("look_again")) for one in account(turn)["entries"]] == [("It was delivered on 13 December 2026.", None)]
