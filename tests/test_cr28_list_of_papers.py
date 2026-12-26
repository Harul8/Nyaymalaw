"""CR-28: the list of the papers. It goes by paper and not by file, because one file often holds several. NM finds its way by it, and rests no point on it.
The matters, the people and their papers are invented; the lead, the reader and the library are stand-ins; the store and the reading of files are real."""
from __future__ import annotations

import base64
import json
import re
import sqlite3
from contextlib import closing, nullcontext
from types import SimpleNamespace

import pytest
from playwright.sync_api import expect

from nm import installation, paper_reader
from nm.checks import Calculations
from nm.engine.tools import Tools
from nm.matter_store.shape import NAME, PAPER_LIST_TABLES, SHAPE, SHOWN_FIRST_SHAPE
from nm.shared import database, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import find
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order, pretend
from standins.library import LibraryStandIn
from tests.engine.test_lead import Turn, read
from tests.pg_rehearsal import temporary_cluster
from tests.test_cr31_refusals import BOTH, _attach, _digest, _front_door, _live, _page
from tests.test_cr_shown_first import status
from tests.test_s11_review import _board, _run, decision
from tests.test_s14_corrections import _engine
from tests.test_s2_invariants import _private_absent, _screenshot
from tests.test_s35_intake import _pdf, _query, _request

GUIDE = "It is a guide for finding your way through them, and no evidence."
WORDS = "Can she be made to leave the flat?"
#: One PDF as advocates send them: six papers, not in the order of their dates, one page that is too faint to read, and an annexure that is not there.
BUNDLE = _pdf("LEGAL NOTICE dated 14 August 2026. From Anasuya Vemuri to Farida Khatun. Leave the flat within fifteen days.",
              "LEASE DEED dated 3 June 2024 between Anasuya Vemuri and Farida Khatun. The rent is payable by the fifth. The plan is Annexure A.",
              "Signed by both before two witnesses.",
              "REPLY dated 25 August 2026. From Farida Khatun to Anasuya Vemuri. The notice came on 20 August 2026.",
              "RENT RECEIPT dated 4 July 2026 for Rs 18,000.", "RENT RECEIPT dated 4 June 2026 for Rs 18,000.",
              "Letter of 1 July 2026 from the society about the lift.", "")
RECEIPT = b"\xff\xd8\xff\xe0 an invented photograph of a receipt"
LETTER = _pdf("Letter of 2 September 2026 from Anasuya Vemuri to Farida Khatun.", "The keys are to be handed over by 10 September 2026.")
NOTICE, LEASE, REPLY, OF_JULY, OF_JUNE, SOCIETY = (
    ("Legal notice", "D1.1", None, dict(from_whom="Anasuya Vemuri", to_whom="Farida Khatun", dated="14 August 2026")),
    ("Lease deed", "D1.2", "D1.3", dict(from_whom="Anasuya Vemuri", to_whom="Farida Khatun", dated="3 June 2024", missing="Annexure A, the plan of the flat")),
    ("Reply to the notice", "D1.4", None, dict(from_whom="Farida Khatun", to_whom="Anasuya Vemuri", dated="25 August 2026")),
    ("Rent receipt", "D1.5", None, dict(dated="4 July 2026")), ("Rent receipt", "D1.6", None, dict(dated="4 June 2026")),
    ("Letter about the lift", "D1.7", None, dict(from_whom="the society", dated="1 July 2026")))
#: A reply on papers names its source, or it goes back once for it.
YES = hand_in("Yes [D1.1].")
#: What a model says of the page that code could not read, and of the photograph.
FAINT = json.dumps({"text": "", "status": "unread", "reason": "The page is too faint to read."})
PHOTO = json.dumps({"text": "Received Rs 18,000 from Farida Khatun on 5 August 2026.", "status": "read", "reason": ""})


def paper(what, first, last=None, more=(), **fields):
    """One paper as the lead gives it: under a strict schema every field comes, and those that it does not use are null."""
    return dict.fromkeys(("entry", "from_whom", "to_whom", "dated", "missing", "dropped")) | {"what": what, "first": first, "last": last} | dict(more) | fields


def lists(*papers):
    return asks(("list_papers", {"papers": list(papers)}))


class Matter(Turn):
    """A matter whose messages bring files through the store, as the page sends them."""

    def __init__(self, case, words, files, *script, reads=()):
        self.case, self.store, self.account = case, case.store, case.account
        self.library, self.go_on = LibraryStandIn(self.store), GoOn(self.store)
        self.model = Scripted(lambda call: self.reads.pop(0) if call["job"] in ("page_reader", "transcriber") else self.lead(call))
        self.matter, self.revisions = "new", {}
        self.sends(words, files, *script, reads=reads)

    def sends(self, words, files, *script, reads=()):
        """The advocate's next message with its files, each by its name, and what the models then say. A file whose name is None comes without one."""
        self.reads, self.lead = list(reads), in_order(*script)
        self.model.given.clear()
        sent = self.uploads(files, lambda scope, started: self.store.paper_set_submit(**scope, **started, words=words, request=_request()))
        self.matter, self.turn = sent["matter"], sent["turn"]
        self.revisions[self.matter] = int(sent["entry"][1:])
        if self.turn in _waits(self.case):
            self.claim()

    def says(self, words, *script):
        """The advocate's next message without a paper."""
        self.lead = in_order(*script)
        self.model.given.clear()
        self.turn = self.write(words)["turn"]
        if self.turn in _waits(self.case):
            self.claim()

    def uploads(self, files, then):
        browser = "a" * 64
        current = self.store.view_current(account=self.account, browser=browser)["view"]
        view = self.store.view_open(account=self.account, browser=browser, matter=self.matter, previous=current, operation=_request())["view"]
        scope = dict(account=self.account, matter=self.matter, expected_revision=self.revisions.get(self.matter, 0), browser=browser, view=view, binding=view)
        files = list(files.items() if isinstance(files, dict) else files)
        about = [{"length": len(data), "digest": _digest(data)} for _, data in files]
        started = self.store.paper_set_start(**scope, request=_request(), files=[one | ({} if name is None else {"name": name})
                                                                                 for one, (name, _) in zip(about, files)])
        for one, its, (_, data) in zip(started["papers"], about, files):
            each = scope | its | {"paper": one}
            for place in range(0, len(data), paper_reader.PART):
                self.store.paper_part(**each, request=_request(), position=place // paper_reader.PART,
                                      chunk=base64.b64encode(data[place:place + paper_reader.PART]).decode())
            assert self.store.paper_finalise(**each, request=_request())["state"] == "cleared"
        return then(scope, {"root": started["root"], "papers": started["papers"]})

    def listed(self):
        """The list as a freshly opened page is given it; None where it has none."""
        return _board(self).get("papers")

    def rows(self):
        """The papers in the list: each by its number, what it is, and the pages that it stands on."""
        return [(one.get("entry"), one.get("what"), *(f"{part['file']}.{part['first']}-{part['last']}" for part in one["places"]))
                for one in self.listed()["papers"]]

    def originals(self):
        return self.store.paper_originals(account=self.account, matter=self.matter)

    def opens(self):
        """The advocate's page opens the matter, as every command of it needs."""
        browser = "a" * 64
        current = self.store.view_current(account=self.account, browser=browser)["view"]
        return dict(browser=browser, view=self.store.view_open(account=self.account, browser=browser, matter=self.matter, previous=current,
                                                               operation=_request())["view"])

    def corrects(self, entry, **fields):
        return self.store.correct_paper(account=self.account, matter=self.matter, entry=entry, request=_request(), **self.opens(), **fields)


@pytest.fixture
def case(request, tmp_path, monkeypatch):
    """NM as an advocate's own papers come to it, in a file of its own, or on PostgreSQL where a test asks for both (0.2)."""
    with (temporary_cluster() if getattr(request, "param", None) == "postgres" else nullcontext()) as target:
        with _live(tmp_path, monkeypatch, target=target) as made:
            yield made


ON_BOTH = pytest.mark.parametrize("case", ["sqlite", "postgres"], indirect=True)


def _leads(turn):
    """What the lead was called with. Its model reads pages as well."""
    return [call for call in turn.model.given if call["job"] == "lead"]


def _waits(case):
    return [turn for turn, in _query(case, "SELECT id FROM turn WHERE state='waiting' ORDER BY id")]


def six(*others):
    return [paper(*one) for one in (NOTICE, LEASE, REPLY, OF_JULY, OF_JUNE, SOCIETY, *others)]


def told(turn, call=-1):
    """What the lead's tools gave back to it in its last round but one."""
    return "\n\n".join(answer["words"] for answer in _leads(turn)[call]["rounds"][-1]["answers"])


# ------------------------------------------------------------------------------------------- what the brief asks to be tried first ---

@ON_BOTH
def test_the_briefs_own_case_one_file_of_six_papers_a_photograph_and_the_same_file_again_with_a_letter(case):
    turn = Matter(case, WORDS, {"Vemuri papers.pdf": BUNDLE, "receipt.jpg": RECEIPT},
                  lists(*six(("Rent receipt, a photograph", "D2.1", None, dict(to_whom="Farida Khatun", dated="5 August 2026")))), YES,
                  reads=[FAINT, PHOTO])
    turn.run()
    turn.sends("The landlady has written again.", {"Vemuri papers (2).pdf": BUNDLE, "letter.pdf": LETTER},
               lists(paper("Letter asking for the keys", "D3.1", "D3.2", from_whom="Anasuya Vemuri", to_whom="Farida Khatun", dated="2 September 2026")),
               hand_in("Hand over nothing yet [D3.2]."), reads=[FAINT])
    turn.run()
    listed = turn.listed()
    said = [one for one in listed["papers"] if "entry" in one]
    assert [(one["what"], one.get("from_whom"), one.get("to_whom"), one.get("dated")) for one in said] == [
        ("Legal notice", "Anasuya Vemuri", "Farida Khatun", "14 August 2026"), ("Lease deed", "Anasuya Vemuri", "Farida Khatun", "3 June 2024"),
        ("Reply to the notice", "Farida Khatun", "Anasuya Vemuri", "25 August 2026"), ("Rent receipt", None, None, "4 July 2026"),
        ("Rent receipt", None, None, "4 June 2026"), ("Letter about the lift", "the society", None, "1 July 2026"),
        ("Rent receipt, a photograph", None, "Farida Khatun", "5 August 2026"),
        ("Letter asking for the keys", "Anasuya Vemuri", "Farida Khatun", "2 September 2026")]
    # Each has its pages in the file that holds them, and each file its name and its message. Only the letter is new.
    assert turn.rows() == [(1, "Legal notice", "1.1-1"), (2, "Lease deed", "1.2-3"), (3, "Reply to the notice", "1.4-4"), (4, "Rent receipt", "1.5-5"),
                           (5, "Rent receipt", "1.6-6"), (6, "Letter about the lift", "1.7-7"), (None, None, "1.8-8"),
                           (7, "Rent receipt, a photograph", "2.1-1"), (8, "Letter asking for the keys", "3.1-2")]
    assert [one["entry"] for one in said if "new" in one] == [8]
    # The page that cannot be read and the annexure that is not there are shown, and the file that came twice stands there once.
    assert listed["files"] == [
        {"file": 1, "name": "Vemuri papers.pdf", "pages": 8, "came": 1, "again": [{"came": 3, "name": "Vemuri papers (2).pdf"}], "unread": [8]},
        {"file": 2, "name": "receipt.jpg", "pages": 1, "came": 1}, {"file": 3, "name": "letter.pdf", "pages": 2, "came": 3, "new": True}]
    assert said[1]["missing"] == "Annexure A, the plan of the flat"


def test_a_date_that_the_advocate_puts_right_changes_in_the_list_and_a_reply_still_cites_the_page_or_the_message(case):
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE}, lists(paper("Legal notice", "D1.1", "D1.2", dated="14 August 2025")), YES)
    turn.run()
    turn.corrects(1, dated="14 August 2026")
    one, = turn.listed()["papers"]
    assert (one["dated"], one["corrected"]) == ("14 August 2026", ["dated"])
    # The page says it, so a reply that gives the page for it stands. No other place can be given for it: the list has no label.
    turn.sends("When was it sent?", {"slip.pdf": LETTER}, hand_in("It is dated 14 August 2026 [D1.1]."))
    assert turn.run() == {"saved": "yes", "entry": "M4"}
    assert [one["label"] for one in turn.page()["entries"][-1]["cites"]] == ["D1.1"]


NOTICE_ALONE = _pdf("LEGAL NOTICE dated 14 August 2026.", "Leave the flat within fifteen days.")


# ------------------------------------------------------------------------------------------------------------ from the very start ---

def test_28_1_every_file_stands_in_it_before_the_lead_has_said_anything(case):
    turn = Matter(case, WORDS, {"Vemuri papers.pdf": BUNDLE, "a click.mp3": b"ID3 20 seconds"})
    assert turn.listed() == {
        "files": [{"file": 1, "name": "Vemuri papers.pdf", "pages": 8, "came": 1, "new": True},
                  {"file": 2, "name": "a click.mp3", "pages": 1, "recording": True, "came": 1, "new": True}],
        # Code does not say what a paper is, or its date, though the pages do (28.11).
        "papers": [{"places": [{"file": 1, "first": 1, "last": 8}], "new": True}, {"places": [{"file": 2, "first": 1, "last": 1}], "new": True}]}


@ON_BOTH
def test_28_5_a_file_that_comes_again_is_there_once_and_its_pages_keep_their_labels(case):
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE, "letter.pdf": LETTER}, lists(paper("Legal notice", "D1.1", "D1.2")), YES)
    turn.run()
    before = turn.originals()["papers"]
    turn.sends("Here they are again, with the bundle.", {"letter.pdf": LETTER, "bundle.pdf": BUNDLE, "the notice.pdf": NOTICE_ALONE}, YES,
               reads=[FAINT])
    after = turn.originals()["papers"]
    assert after[:2] == before and [page["anchor"] for page in after[2]["pages"]] == [f"D3.{number}" for number in range(1, 9)]
    assert turn.listed()["files"] == [
        {"file": 1, "name": "notice.pdf", "pages": 2, "came": 1, "again": [{"came": 3, "name": "the notice.pdf"}]},
        {"file": 2, "name": "letter.pdf", "pages": 2, "came": 1, "again": [{"came": 3}]},
        {"file": 3, "name": "bundle.pdf", "pages": 8, "came": 3, "new": True}]
    # What the lead is given of the pages is there once, and it is told of the files that came again.
    turn.run()
    material = read(_leads(turn)[0])
    assert material.count("Original document text [D1.1]") == material.count("Original document text [D2.1]") == 1 and "came again with [M3]" in material
    # The rows that are left run from one within each upload, as a restored copy is checked for.
    assert _query(case, "SELECT bundle FROM paper_intake WHERE state='submitted' GROUP BY bundle HAVING max(ordinal)<>count(*)") == []
    assert _query(case, "SELECT order_no FROM paper_intake WHERE state='submitted' ORDER BY order_no") == [(1,), (2,), (3,)]
    assert _query(case, "SELECT count(*) FROM paper_intake") == [(3,)]


def test_a_message_that_brings_only_files_that_are_there_already_brings_no_new_paper(case):
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE}, YES)
    turn.run()
    turn.sends("Did you see this?", {"notice.pdf": NOTICE_ALONE}, hand_in("Yes, I have it [D1.1]."))
    assert turn.run()["saved"] == "yes"
    assert turn.listed()["files"] == [{"file": 1, "name": "notice.pdf", "pages": 2, "came": 1, "again": [{"came": 3}]}]
    assert _query(case, "SELECT count(*) FROM paper_intake") == [(1,)]


def test_papers_that_wait_for_an_instruction_are_compared_as_well(case):
    """Two uploads that wait can hold the same file, and either can hold one that the matter has."""
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE}, YES)
    turn.run()
    for name in ("letter.pdf", "a letter.pdf"):
        turn.uploads({name: LETTER, "notice.pdf": NOTICE_ALONE}, lambda scope, started: turn.store.paper_wait(**scope, **started, request=_request()))
    turn.write("Use what I sent.")
    assert [(one["file"], one["name"], one["came"], one.get("again")) for one in turn.listed()["files"]] == [
        (1, "notice.pdf", 1, [{"came": 3}, {"came": 3}]), (2, "letter.pdf", 3, [{"came": 3, "name": "a letter.pdf"}])]
    assert _query(case, "SELECT bundle FROM paper_intake GROUP BY bundle HAVING max(ordinal)<>count(*)") == []


def test_a_page_that_could_not_be_read_is_tried_once_more_when_its_file_comes_again(case):
    """Sending a paper again was the way to have it read again, and it stays so. What was read stays as it is, and so do the labels."""
    turn = Matter(case, WORDS, {"bundle.pdf": BUNDLE}, YES, reads=[FAINT])
    turn.run()
    assert turn.listed()["files"][0]["unread"] == [8]
    turn.sends("Try the last page again.", {"bundle.pdf": BUNDLE}, YES,
               reads=[json.dumps({"text": "Annexure A. Plan of the flat.", "status": "read", "reason": ""})])
    turn.run()
    pages = turn.originals()["papers"][0]["pages"]
    assert (pages[7]["anchor"], pages[7]["text"]) == ("D1.8", "Annexure A. Plan of the flat.") and "unread" not in turn.listed()["files"][0]
    assert [page["text"] for page in pages[:7]] == [page["text"] for page in case.reader.read(BUNDLE, case.reader.check(BUNDLE, _digest(BUNDLE)))[:7]]
    # What a model has read by now is not read and paid for once more.
    turn.sends("And once more.", {"bundle.pdf": BUNDLE}, YES)
    turn.run()
    assert turn.originals()["papers"][0]["pages"] == pages and {call["job"] for call in turn.model.given} == {"lead"}


def test_a_paper_that_cannot_be_opened_now_is_no_bar_to_its_fresh_copy(case, monkeypatch):
    """Where the copy that NM has can no longer be relied on, the advocate's way out is to send it again. It then comes as a new paper."""
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE}, YES)
    turn.run()
    first, kept = turn.originals()["papers"][0]["paper"], case.kept._current_paper

    def damaged(row, *about):
        if row["id"] == first:
            raise Failure("upload.unchecked")
        return kept(row, *about)
    monkeypatch.setattr(case.kept, "_current_paper", damaged)
    turn.sends("Here it is again.", {"notice.pdf": NOTICE_ALONE})
    assert _query(case, "SELECT order_no FROM paper_intake WHERE state='submitted' ORDER BY order_no") == [(1,), (2,)]


def test_28_4_new_is_what_the_newest_message_brought_while_its_work_goes_on(case):
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE}, lists(paper("Legal notice", "D1.1", "D1.2")), YES)
    turn.run()
    new = lambda: [one["file"] for one in turn.listed()["files"] if "new" in one]  # noqa: E731
    assert new() == [1] and turn.listed()["papers"][0]["new"] is True
    turn.sends("And this.", {"letter.pdf": LETTER})
    assert new() == [2]
    # A word that joins the same work does not take the mark away. A later message without papers does.
    turn.write("It came yesterday.")
    assert new() == [2]
    turn.lead = in_order(hand_in("Seen [D2.1]."))
    turn.run()
    turn.says("Go on.")
    assert new() == [] and not any("new" in one for one in turn.listed()["papers"])


# --------------------------------------------------------------------------------------------------------------- the file's name ---

def test_28_8_a_name_is_locked_like_the_paper_and_stands_in_no_record_and_no_receipt(tmp_path, monkeypatch, capfd):
    """28.10: nor does what an outside reading of a page gets have it."""
    with _live(tmp_path, monkeypatch) as case:
        turn = Matter(case, WORDS, {"Farida MAROON-7.pdf": BUNDLE, "MAROON-8.jpg": RECEIPT}, lists(paper("MAROON-9 deed", "D1.2", "D1.3")), YES,
                      reads=[FAINT, PHOTO])
        seen = []
        script = turn.model._script
        turn.model._script = lambda call: seen.append(call) or script(call)
        turn.run()
        turn.corrects(1, what="MAROON-10 lease")
        assert [one["name"] for one in turn.listed()["files"]] == ["Farida MAROON-7.pdf", "MAROON-8.jpg"]
        assert turn.listed()["papers"][1]["what"] == "MAROON-10 lease"
        # Only the lead, which reads the papers themselves, is given what they are called.
        named = {call["job"] for call in seen if "MAROON" in json.dumps({key: value for key, value in call.items() if key != "image"}, default=str)}
        assert named == {"lead"} and {call["job"] for call in seen} == {"lead", "page_reader"}
        for table in ("request", "step", "progress", "entry"):
            for row in _query(case, f"SELECT * FROM {table}"):
                assert not any("MAROON" in str(value) for value in row), table
    _private_absent(tmp_path, "MAROON", "Farida")
    assert "MAROON" not in "".join(capfd.readouterr())


@pytest.mark.parametrize("given,kept", [
    ("  My\tlease\r\ndeed .pdf ", "My lease deed .pdf"), ("lease\u202efdp.exe", "leasefdp.exe"), ("\u200b\u2060", None), ("", None), ("   ", None),
    ("\u0932\u0940\u091c.pdf", "\u0932\u0940\u091c.pdf"), ("x" * 300 + ".pdf", "x" * 255), ("half \ud83d.pdf", "half .pdf")])
def test_a_name_is_kept_on_one_line_without_what_nobody_sees_and_never_stops_a_paper(case, given, kept):
    turn = Matter(case, WORDS, {given: NOTICE_ALONE})
    if kept is None:
        assert turn.listed() is None
    else:
        assert turn.listed()["files"][0]["name"] == kept


def test_eight_long_names_pass_the_front_door(tmp_path, monkeypatch):
    name = "\u0932" * 251 + ".pdf"  # Three bytes for each letter: the longest that a computer lets a file be called.
    with _live(tmp_path, monkeypatch) as case, _front_door(case) as door:
        files = [{"length": 5, "digest": _digest(str(number).encode()), "name": name} for number in range(8)]
        assert door.act("set_start", matter="new", view=door.view(), expected_revision=0, files=files).status_code == 200
        data = NOTICE_ALONE
        assert door.act("start", matter="new", view=door.view(), expected_revision=0, length=len(data), digest=_digest(data), name=name).status_code == 200


def test_28_7_what_came_before_there_was_a_list_looks_as_it_did_until_the_lead_has_made_one(case):
    turn = Matter(case, WORDS, {None: NOTICE_ALONE}, YES)
    assert turn.listed() is None and "listed" not in turn.originals()
    turn.run()
    assert GUIDE not in read(turn.model.given[0]) and "papers" not in _board(turn)
    # A file from then takes the name with which it comes again.
    turn.sends("Here it is again.", {"notice.pdf": NOTICE_ALONE}, YES)
    turn.run()
    assert turn.listed()["files"] == [{"file": 1, "name": "notice.pdf", "pages": 2, "came": 1, "again": [{"came": 3}]}]


def test_the_lead_can_make_a_list_of_what_came_before_there_was_one(case):
    turn = Matter(case, WORDS, {None: NOTICE_ALONE}, YES)
    turn.run()
    # It may do so at any time. The files then stand in it as far as they are known.
    turn.sends("And now?", {None: LETTER}, lists(paper("Legal notice", "D1.1", "D1.2")), YES)
    turn.run()
    assert turn.listed() == {
        "files": [{"file": 1, "pages": 2, "came": 1}, {"file": 2, "pages": 2, "came": 3, "new": True}],
        "papers": [{"entry": 1, "places": [{"file": 1, "first": 1, "last": 2}], "what": "Legal notice"},
                   {"places": [{"file": 2, "first": 1, "last": 2}], "new": True}]}


# ------------------------------------------------------------------------------------------------- what the lead and its reader get ---

def test_28_3_it_stands_before_the_papers_for_the_lead_and_for_the_reader_and_says_what_it_is(case):
    turn = Matter(case, WORDS, {"Vemuri papers.pdf": BUNDLE}, lists(paper(*LEASE), paper(*NOTICE)), YES, reads=[FAINT])
    reader = Scripted(in_order(decision("neutral")), identity="stand-in-review")
    _run(turn, reader)
    turn.corrects(2, dated="15 August 2026")
    turn.sends("And these?", {"Vemuri papers.pdf": BUNDLE, "letter.pdf": LETTER}, hand_in("No [D1.1]."), reads=[FAINT])
    later = Scripted(in_order(decision("neutral")), identity="stand-in-review")
    _run(turn, later)
    for call, held in ((reader.given[0], False), (_leads(turn)[0], True), (later.given[0], True)):
        material = call["material"]
        at, = [place for place, one in enumerate(material) if one.startswith("The list of the papers.")]
        assert GUIDE in material[at] and "never on this list" in material[at]
        assert material[at + 1].startswith("Original document text [D1.1]") and not any(one.startswith("Original document text") for one in material[:at])
        if held:
            assert material[at].split("\n")[1:] == [
                "", "File 1, \"Vemuri papers.pdf\": 8 pages, [D1.1] to [D1.8]. It came with [M1]. The same file came again with [M3], and is given once.",
                "- Entry 2, [D1.1]: Legal notice. From Anasuya Vemuri. To Farida Khatun. Dated 15 August 2026. The advocate put right its date.",
                "- Entry 1, [D1.2] to [D1.3]: Lease deed. From Anasuya Vemuri. To Farida Khatun. Dated 3 June 2024. "
                "Mentioned there and not among the papers: Annexure A, the plan of the flat.",
                "- [D1.4] to [D1.8]: nothing is said of this yet.", "NM could not read [D1.8].",
                "", "File 2, \"letter.pdf\", new: 2 pages, [D2.1] to [D2.2]. It came with [M3].", "- Nothing is said of it yet."]


def test_what_runs_over_several_files_and_a_recording_are_told_as_what_they_are(case):
    turn = Matter(case, WORDS, {"one.pdf": LETTER, "two.pdf": NOTICE_ALONE, "call.mp3": b"ID3 20 seconds"},
                  lists(paper("Letter in photographs", "D1.2", "D2.1"), paper("Call with the landlady", "D3.1")), YES,
                  reads=[json.dumps({"text": "Leave.", "status": "read", "reason": ""})])
    turn.run()
    assert turn.rows() == [(None, None, "1.1-1"), (1, "Letter in photographs", "1.2-2", "2.1-1"), (None, None, "2.2-2"), (2, "Call with the landlady", "3.1-1")]
    turn.says("Go on.", YES)
    turn.run()
    listed = next(one for one in _leads(turn)[0]["material"] if one.startswith("The list of the papers."))
    assert "- Entry 1, [D1.2] to [D2.1]: Letter in photographs." in listed and "- [D2.1]: part of entry 1.\n- [D2.2]: nothing is said of this yet." in listed
    assert "File 3, \"call.mp3\": a recording, [D3.1]. It came with [M1]." in listed


def test_28_2_the_lead_says_it_in_the_round_in_which_it_does_its_other_work(case):
    """No call is made for the list, and what the tool says of it is told in the words of the matter's own labels."""
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE, "letter.pdf": LETTER},
                  asks(("search_the_library", {"looking_for": "notice to a tenant"}),
                       ("list_papers", {"papers": [paper("Legal notice", "D1.1", "D1.2"), paper("Letter", "D2.1", "D2.2")]})), YES)
    turn.run()
    assert len(turn.model.given) == 2 and list(turn.model.calls.values()) == [1, 1]
    assert told(turn).endswith("The list has them as entries 1 and 2.")
    assert "Listing the papers" in turn.page()["progress"]
    # It is offered in every round, so that the beginning of each call stays the same, and to nobody but the lead at its own work.
    assert all("list_papers" in {tool["name"] for tool in call["tools"]} for call in turn.model.given)
    tools = Tools(turn.library, Calculations(turn.store), turn.store)
    names = lambda offered: {one["name"] for one in offered}  # noqa: E731
    assert "list_papers" in names(tools.offered)
    assert not any("list_papers" in names(offered) for offered in (tools.compare_offered, tools.later_offered, tools.review_offered, tools.list_offered))


def test_the_stand_in_that_answers_by_itself_lists_each_file_as_a_paper_that_no_ai_has_read(case):
    """What the owner sees on the screen while NM is being built."""
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE, "letter, [D9.9] to [D9.10].pdf": LETTER})
    turn.lead = pretend
    turn.run()
    assert turn.rows() == [(1, "A paper that no AI has read", "1.1-2"), (2, "A paper that no AI has read", "2.1-2")]
    turn.sends("Go on.", {"receipt.pdf": _pdf("Receipt.", "Its back.")})
    turn.lead = pretend
    turn.run()
    assert [row[0] for row in turn.rows()] == [1, 2, 3] and _query(case, "SELECT count(*) FROM paper_list") == [(3,)]


def test_only_what_has_changed_is_given_again_while_the_lead_works(case):
    def writes(call, answers=iter((lists(paper("Legal notice", "D1.1", "D1.2")), YES, hand_in("No [D1.1].")))):
        if call["step"].endswith("/2"):
            turn.write("She has paid.")
        return next(answers)
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE})
    turn.lead = writes
    turn.run()
    then = turn.model.given[-1]["rounds"][-1]["then"]
    # The list says more than it did when the work began, and the pages say what they said.
    assert sum(one.startswith("The list of the papers.") for one in then) == 1 and not any(one.startswith("Original document text") for one in then)
    assert "- Entry 1, [D1.1] to [D1.2]: Legal notice." in next(one for one in then if one.startswith("The list of the papers."))


def test_nothing_is_told_twice_where_the_list_has_not_changed(case):
    def writes(call, answers=iter((YES, hand_in("No [D1.1].")))):
        if call["step"].endswith("/1"):
            turn.write("She has paid.")
        return next(answers)
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE})
    turn.lead = writes
    turn.run()
    assert not any("The list of the papers." in one or "Original document text" in one for one in turn.model.given[-1]["rounds"][-1]["then"])


# --------------------------------------------------------------------------------------------------------- what the lead keeps there ---

def test_an_entry_is_corrected_by_its_number_or_by_its_pages_and_what_says_nothing_new_is_not_kept_again(case):
    turn = Matter(case, WORDS, {"bundle.pdf": BUNDLE},
                  lists(paper("Notice", "D1.1"), paper("Rent receipt", "D1.5"), paper("Rent receipt", "D1.6")),
                  lists(paper("Legal notice", "[D1.1]", dated="14 August 2026"), paper("Lease deed", "D1.3", "D1.2", entry=2)),
                  lists(paper("Legal notice", "D1.1", dated="14 August 2026"), paper("", "D1.6", entry=3, dropped=True)), YES, reads=[FAINT])
    turn.run()
    assert [told(turn, call) for call in (-3, -2, -1)] == ["The list has them as entries 1, 2 and 3.", "The list has them as entries 1 and 2.",
                                                           "The list has it as entry 1.\nEntry 3 is out of the list now."]
    assert turn.rows() == [(1, "Legal notice", "1.1-1"), (2, "Lease deed", "1.2-3"), (None, None, "1.4-8")]
    assert turn.listed()["papers"][0]["dated"] == "14 August 2026"
    # Each keeps its earlier versions, and what was only said again made none.
    assert _query(case, "SELECT number,version FROM paper_list ORDER BY number,version") == [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1), (3, 2)]


def test_two_papers_on_one_page_stay_two(case):
    twice = (paper("Receipt for June", "D1.5"), paper("Receipt for July", "D1.5"))
    turn = Matter(case, WORDS, {"bundle.pdf": BUNDLE}, lists(*twice), lists(*twice), YES, reads=[FAINT])
    turn.run()
    assert [row for row in turn.rows() if row[0]] == [(1, "Receipt for June", "1.5-5"), (2, "Receipt for July", "1.5-5")]
    assert _query(case, "SELECT number,version FROM paper_list ORDER BY number,version") == [(1, 1), (2, 1)]


def test_what_cannot_be_listed_as_it_was_given_is_told_and_nothing_is_refused_for_its_form(case):
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE, "letter.pdf": LETTER},
                  lists(paper("Notice", "D7.1"), paper(" ", "D1.1"), paper("Notice", "the first page"), paper("Notice", "D1.1", "D1.9"),
                        paper("Legal notice [D1.1]", "page [D1.1] of the first file", "D1.2", entry=9, from_whom="  Anasuya\nVemuri ", to_whom="",
                              missing="\u200b"),
                        paper("Letter", "D2.1", "D2.2", dated="2 September 2026, as in [D2.1]")), YES)
    turn.run()
    assert told(turn).splitlines() == [
        "The list has them as entries 1 and 2.",
        "D7.1 is no page of the advocate's papers, so what you gave for it is not in the list.",
        "What you gave for D1.1 does not say what it is, so it is not in the list.",
        "the first page is no page of the advocate's papers, so what you gave for it is not in the list.",
        "D1.9 is no page of the advocate's papers, so what you gave for it is not in the list.",
        "There is no entry 9, so what you gave for it is entry 1."]
    # The advocate reads words, and no labels.
    assert turn.listed()["papers"] == [
        {"entry": 1, "places": [{"file": 1, "first": 1, "last": 2}], "what": "Legal notice", "from_whom": "Anasuya Vemuri", "new": True},
        {"entry": 2, "places": [{"file": 2, "first": 1, "last": 2}], "what": "Letter", "dated": "2 September 2026, as in", "new": True}]


@ON_BOTH
def test_after_a_crash_the_same_use_of_the_tool_keeps_nothing_twice(case):
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE}, lists(paper("Legal notice", "D1.1", "D1.2")), RuntimeError("the worker is gone"))
    with pytest.raises(RuntimeError):
        turn.run()
    turn.crashed()
    turn.lead = in_order(YES)
    turn.run()
    assert _query(case, "SELECT number,version FROM paper_list") == [(1, 1)] and told(turn) == "The list has it as entry 1."
    now = dict(account=turn.account, turn=turn.turn, step=f"{turn.turn}/library/9/1", expected_revision=1, papers=[paper("Notice", "D1.1")])
    assert case.store.list_papers(**now, hold=turn.hold + 1) == {"saved": "no"}
    assert _query(case, "SELECT number,version FROM paper_list") == [(1, 1)]


def test_what_is_saved_in_a_step_moves_the_open_page_and_is_answered_the_same_when_the_step_is_run_again(case):
    """The store can have saved it when the worker is lost, and the engine not have heard."""
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE})

    def says(place, *papers):
        return case.store.list_papers(account=turn.account, turn=turn.turn, hold=turn.hold, step=f"{turn.turn}/library/1/{place}", expected_revision=1,
                                      papers=list(papers))
    last, steps = turn.page()["last"], lambda: status(turn).get("board_steps", 0)
    assert steps() == 0 and says(1, paper("Legal notice", "D1.1", "D1.2"))["kept"] == [1] and steps() == 1 and turn.page()["last"] > last
    gone = says(2, paper("", "D1.1", "D1.2", dropped=True))
    last = turn.page()["last"]
    assert gone["gone"] == [1] and says(2, paper("", "D1.1", "D1.2", dropped=True)) == gone and steps() == 2 and turn.page()["last"] == last


# ------------------------------------------------------------------------------------------------------- what the advocate puts right ---

@ON_BOTH
def test_28_6_what_the_advocate_corrects_stays_as_they_wrote_it(case):
    turn = Matter(case, WORDS, {"bundle.pdf": BUNDLE}, lists(paper(*NOTICE), paper(*LEASE)), YES, reads=[FAINT])
    turn.run()
    before = turn.page()["last"]
    assert turn.corrects(1, dated=" 15  August 2026 ", to_whom="") == {"corrected": "yes"}
    assert turn.page()["last"] > before, "the page is told that something changed"
    first = {"entry": 1, "places": [{"file": 1, "first": 1, "last": 1}], "what": "Legal notice", "from_whom": "Anasuya Vemuri", "dated": "15 August 2026",
             "corrected": ["to_whom", "dated"], "new": True}
    assert turn.listed()["papers"][0] == first
    # The lead goes on with the list, and writes over none of it. It is told what stays.
    turn.sends("Go on.", {"letter.pdf": LETTER},
               lists(paper("Notice to quit", "D1.1", entry=1, from_whom="the landlady", to_whom="Farida Khatun", dated="14 August 2026"),
                     paper("Lease", "D1.2", "D1.3", entry=2)), lists(paper("Notice to quit", "D1.1", entry=1, dropped=True)), YES, reads=[FAINT])
    turn.run()
    listed = turn.listed()["papers"]
    assert {key: value for key, value in listed[0].items() if key != "new"} == {
        **{key: value for key, value in first.items() if key != "new"}, "what": "Notice to quit", "from_whom": "the landlady"}
    assert listed[1]["what"] == "Lease" and "dated" not in listed[1]
    assert told(turn, -2).splitlines() == ["The list has them as entries 1 and 2.",
                                           "In entry 1 the advocate put right whom it is to, its date. That stays as they wrote it."]
    assert told(turn).splitlines() == ["Nothing in the list was changed.", "The advocate has corrected entry 1, so it stays in the list."]
    # They can put right what they wrote.
    turn.corrects(1, dated="16 August 2026", what="Notice")
    assert (turn.listed()["papers"][0]["dated"], turn.listed()["papers"][0]["what"], turn.listed()["papers"][0]["corrected"]) == (
        "16 August 2026", "Notice", ["what", "to_whom", "dated"])


def test_a_correction_needs_something_to_correct_and_brings_back_what_the_lead_dropped(case):
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE}, lists(paper("Legal notice", "D1.1", "D1.2")), YES)
    turn.run()
    for fields, code in ((dict(entry=2, what="Lease"), "access.not_yours"), (dict(entry=1), "handover.refused"), (dict(entry=1, what=" "), "handover.refused"),
                         (dict(entry=1, what="\u200b"), "handover.refused")):
        with pytest.raises(Failure) as refused:
            turn.corrects(**fields)
        assert refused.value.code == code
    assert _query(case, "SELECT number,version FROM paper_list") == [(1, 1)]
    turn.sends("Go on.", {"letter.pdf": LETTER}, lists(paper("", "D1.1", entry=1, dropped=True)))
    turn.lead = in_order(lists(paper("", "D1.1", entry=1, dropped=True)), YES)
    turn.run()
    assert turn.rows() == [(None, None, "1.1-2"), (None, None, "2.1-2")]
    # The advocate's page can still have it open to correct when the lead drops it. What they then say of it stands.
    turn.corrects(1, what="Notice to quit")
    assert turn.rows() == [(1, "Notice to quit", "1.1-2"), (None, None, "2.1-2")]


@ON_BOTH
def test_another_account_and_a_later_reading_change_nothing(case):
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE}, lists(paper("Legal notice", "D1.1", "D1.2")), YES)
    turn.run()
    stranger = identifiers.new("user")
    with pytest.raises(Failure) as refused:
        case.store.correct_paper(account=stranger, matter=turn.matter, entry=1, what="Mine", request=_request(), **turn.opens())
    assert refused.value.code == "access.not_yours"
    with pytest.raises(Failure) as refused:
        case.store.list_papers(account=stranger, turn=turn.turn, hold=turn.hold, step=f"{turn.turn}/library/8/1", expected_revision=1,
                               papers=[paper("Mine", "D1.1")])
    assert refused.value.code == "access.not_yours"
    assert turn.rows() == [(1, "Legal notice", "1.1-2")]


# ---------------------------------------------------------------------------------------------------------------- what it must not do ---

def test_28_9_nothing_can_rest_on_the_list(case):
    """An entry has no label. What only the list says is in no source, whichever is named for it, and the lead is sent back for it."""
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE},
                  lists(paper("Legal notice", "D1.1", "D1.2", dated="14 August 2026")), YES)
    turn.run()
    turn.corrects(1, dated="19 August 2026")
    rests = lambda text: json.loads(hand_in("The notice is of 19 August 2026 [D1.1].")) | {"lines": [{"source": "D1.1", "text": text}]}  # noqa: E731
    turn.sends("When was it sent?", {"letter.pdf": LETTER}, json.dumps(rests("dated 19 August 2026")), json.dumps(rests("dated 14 August 2026")))
    turn.run()
    back = "\n".join(turn.model.given[-1]["rounds"][-1]["then"])
    assert len(turn.model.given) == 2 and "19 August 2026" in back
    for label in ("Entry 1", "entry 1", "L1", "1"):
        with pytest.raises(Failure):
            case.store.resolve(account=turn.account, matter=turn.matter, label=label)
        with pytest.raises(Failure):
            case.store.put_on_board(account=turn.account, turn=turn.turn, hold=turn.hold, kind="date", words="The notice is of 19 August 2026.",
                                    quote={"text": "19 August 2026", "source": label})


@ON_BOTH
def test_28_8_it_goes_with_its_matter(case):
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE}, lists(paper("Legal notice", "D1.1", "D1.2")), YES)
    turn.run()
    assert _query(case, "SELECT count(*) FROM paper_list") == [(1,)]
    operation, seen = _request(), turn.opens()
    prepared = case.store.delete_prepare(account=turn.account, matter=turn.matter, operation=operation, revision=1, **seen)
    case.store.delete_confirm(account=turn.account, operation=operation, browser=seen["browser"], challenge=prepared["challenge"])
    assert _query(case, "SELECT count(*) FROM paper_list") == _query(case, "SELECT count(*) FROM paper_intake") == [(0,)]


@ON_BOTH
def test_a_later_reading_has_the_list_as_it_stood(case):
    """CR-17: what was shown first is read on the matter as it stood then, whatever has come since."""
    turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE}, lists(paper("Legal notice", "D1.1", "D1.2")),
                  json.dumps(json.loads(hand_in("The notice is of 14 August 2026 [D1.1].", form="chronology", kind="specific request")) | {"holds": []}))
    reader = Scripted(in_order(decision("neutral")), identity="stand-in-review")
    _run(turn, reader)
    assert not reader.given
    turn.sends("And this.", {"notice.pdf": NOTICE_ALONE, "letter.pdf": LETTER}, lists(paper("Letter", "D2.1", "D2.2")), hand_in("Noted [D2.1]."))
    _run(turn, Scripted(in_order(decision("neutral")), identity="stand-in-review"))
    turn.corrects(1, what="Notice to quit")
    turn.turn, = _waits(case)
    turn.claim()
    with pytest.raises(Failure) as refused:
        case.store.list_papers(account=turn.account, turn=turn.turn, hold=turn.hold, step=f"{turn.turn}/library/1/1", expected_revision=1,
                               papers=[paper("Notice", "D1.1")])
    assert refused.value.code == "handover.refused"
    _run(turn, reader)
    listed = next(one for one in reader.given[0]["material"] if one.startswith("The list of the papers."))
    assert "- Entry 1, [D1.1] to [D1.2]: Legal notice." in listed and "notice.pdf\", new: 2 pages" in listed
    assert "letter.pdf" not in listed and "[M3]" not in listed


# ------------------------------------------------------------------------------------------------------------- the file and the door ---

def test_a_matters_file_of_the_shape_before_is_updated_in_one_step_that_only_adds(tmp_path, monkeypatch):
    with _live(tmp_path, monkeypatch) as case:
        turn = Matter(case, WORDS, {None: NOTICE_ALONE}, YES)
        turn.run()
        looks = lambda: [str(turn.page()), str(_board(turn)), str(turn.originals()), str(case.store.list(account=turn.account))]  # noqa: E731
        before, folder = looks(), case.folder

        def is_now(shape):
            with closing(sqlite3.connect(folder / NAME, isolation_level=None)) as db:
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # the store is open beside it, so what was written may still wait
            return database.matches_shape(folder / NAME, shape, find(folder / installation.KEY))
        # The same file as it was before this step: the step only adds, so without what it adds this is the file of the shape before.
        with closing(sqlite3.connect(folder / NAME, isolation_level=None)) as db:
            for one in PAPER_LIST_TABLES:
                name = re.match(r"CREATE TABLE (\w+)", one)[1]
                assert db.execute(f"SELECT count(*) FROM {name}").fetchone() == (0,)
                db.execute(f"DROP TABLE {name}")
            db.execute("UPDATE about SET version=?,shape=?", (SHOWN_FIRST_SHAPE.version, SHOWN_FIRST_SHAPE.fingerprint))
        assert (SHOWN_FIRST_SHAPE.version, SHAPE.version) == (17, 18) and is_now(SHOWN_FIRST_SHAPE) and not is_now(SHAPE)
        upgrade = ["installation", "--upgrade-matters", "--data", str(folder)]
        assert installation.work(upgrade) == "The matters file was updated" and installation.work(upgrade) == "The matters file is already current"
        assert is_now(SHAPE) and looks() == before
        # The list can be made in it from now on.
        turn.sends("Go on.", {None: LETTER}, lists(paper("Letter", "D2.1", "D2.2")), YES)
        turn.run()
        assert turn.rows() == [(None, None, "1.1-2"), (1, "Letter", "2.1-2")]


def test_the_front_door_takes_a_correction_only_as_the_page_sends_it(tmp_path, monkeypatch):
    with _live(tmp_path, monkeypatch) as case, _front_door(case) as door:
        turn = Matter(case, WORDS, {"notice.pdf": NOTICE_ALONE}, lists(paper("Legal notice", "D1.1", "D1.2")), YES)
        turn.run()
        view = door.web.post("/api/view", headers=door.headers, json={
            "version": 3, "matter": turn.matter, "previous": door.web.get("/api/view").json().get("view"), "operation": _request()}).json()["view"]

        def sends(entry=1, matter=turn.matter, **given):
            # As the page writes it: a half of a letter that is none goes escaped.
            return door.web.post(f"/api/matters/{matter}/papers/{entry}", content=json.dumps({"version": 3, "view": view} | given),
                                 headers=door.headers | {"content-type": "application/json"})
        assert sends(what="Notice to quit", dated="15 August 2026").json() == {"corrected": "yes"}
        assert (turn.listed()["papers"][0]["what"], turn.listed()["papers"][0]["dated"]) == ("Notice to quit", "15 August 2026")
        for refused in (sends(), sends(pages="1"), sends(what=7), sends(what=""), sends(entry=2, what="Lease"), sends(what="x", view="0" * 64),
                        sends(what="\ud83d"), sends(matter=identifiers.new("matter"), what="Lease"), sends(what="x" * 9000)):
            assert 400 <= refused.status_code < 500 and "Notice" not in refused.text
        assert _query(case, "SELECT count(*) FROM paper_list") == [(2,)]


# ------------------------------------------------------------------------------------------------------------------ in a browser ---

@pytest.mark.browser
@BOTH
def test_the_advocate_sees_the_list_above_the_pages_and_corrects_it(tmp_path, monkeypatch, width, height):
    with _live(tmp_path, monkeypatch) as case, _page(case, monkeypatch, width, height) as page:
        posted = []
        page.on("request", lambda request: posted.append((request.url, request.post_data or "")))
        words, send = page.get_by_label("Write to NM"), page.get_by_role("button", name="Send")
        words.fill(WORDS)
        _attach(page, **{"Vemuri papers.pdf": BUNDLE, "letter.pdf": LETTER})
        send.click()
        expect(page.locator(".yours .words")).to_have_text([WORDS], timeout=20_000)
        # The name goes with the beginning of its upload, once, and with nothing after it.
        assert [url.rsplit("/", 1)[1] for url, given in posted if "Vemuri papers.pdf" in given] == ["set_start"]
        lead = Scripted(in_order(lists(*[paper(*one) for one in (NOTICE, LEASE)]),
                                 hand_in("She can stay until the notice is good [D1.1].", kind="specific request")))
        reads = lead._script
        lead._script = lambda call: FAINT if call["job"] == "page_reader" else reads(call)
        Runner(case.store, _engine(case.store, lead, Scripted(in_order(decision("neutral")), identity="stand-in-review")), wait=0).next_work().do()
        rows = page.locator("#paper-list li")
        expect(rows).to_have_count(4, timeout=20_000)
        assert page.locator("#paper-list").evaluate("one => one.compareDocumentPosition(document.getElementById('paper-pages'))") & 4, "above the pages' buttons"
        first, second, third, fourth = rows.all_inner_texts()
        for fact in ("Legal notice", "New", "From Anasuya Vemuri", "To Farida Khatun", "14 August 2026", "Page 1 of \u201cVemuri papers.pdf\u201d", "message 1"):
            assert fact in first, first
        assert "Pages 2 to 3 of \u201cVemuri papers.pdf\u201d" in second
        assert "Mentioned there and not among the papers: Annexure A, the plan of the flat" in second
        assert "Pages 4 to 8" in third and "NM has not said yet what this is" in third and "could not read page 8" in third
        assert "\u201cletter.pdf\u201d" in fourth and "Correct" not in fourth
        assert not re.search(r"\bD\d|\bentry\b", "".join(rows.all_inner_texts()), re.IGNORECASE), "no label and no number of NM's own"
        _screenshot(page, f"CR28-list-{width}")
        # Only what is changed is sent, and the advocate sees at once that it has been taken.
        rows.nth(0).get_by_role("button", name="Correct").click()
        date = rows.nth(0).get_by_label("Its date")
        expect(date).to_have_value("14 August 2026")
        _screenshot(page, f"CR28-form-{width}")
        date.fill("15 August 2026")
        rows.nth(0).get_by_role("button", name="Save").click()
        expect(rows.nth(0)).to_contain_text("15 August 2026", timeout=20_000)
        expect(rows.nth(0)).to_contain_text("You put right its date")
        sent = [json.loads(given) for url, given in posted if re.search(r"/papers/1$", url)]
        assert [set(one) for one in sent] == [{"version", "view", "dated"}]
        kept = case.store.paper_originals(account=case.account, matter=_query(case, "SELECT id FROM matter")[0][0])["listed"]["papers"][0]
        assert kept["dated"] == "15 August 2026"
        _screenshot(page, f"CR28-corrected-{width}")
        # It opens the page that it names, and its message.
        rows.nth(1).get_by_role("button", name="Pages 2 to 3").click()
        expect(page.locator("#paper-pages")).to_contain_text("LEASE DEED dated 3 June 2024", timeout=20_000)
        # The same file again: it stands there once, and what the advocate put right is still theirs.
        words.fill("Here it is again.")
        _attach(page, **{"Vemuri papers.pdf": BUNDLE, "receipt.jpg": RECEIPT})
        send.click()
        expect(page.locator(".yours .words")).to_have_text([WORDS, "Here it is again."], timeout=20_000)
        expect(rows.nth(0)).to_contain_text("came again with", timeout=20_000)
        expect(rows).to_have_count(5)
        assert "New" not in rows.nth(0).inner_text() and "New" in rows.nth(4).inner_text() and "15 August 2026" in rows.nth(0).inner_text()
        page.reload()
        expect(rows).to_have_count(5, timeout=20_000)
        assert "15 August 2026" in rows.nth(0).inner_text()


@pytest.mark.browser
def test_a_form_that_is_open_keeps_what_was_typed_and_another_matter_has_none_of_it(tmp_path, monkeypatch):
    with _live(tmp_path, monkeypatch) as case, _page(case, monkeypatch, 1280, 900) as page:
        words, send = page.get_by_label("Write to NM"), page.get_by_role("button", name="Send")
        words.fill(WORDS)
        _attach(page, **{"notice.pdf": NOTICE_ALONE, "letter.pdf": LETTER})
        send.click()
        expect(page.locator(".yours .words")).to_have_text([WORDS], timeout=20_000)

        def works(*script):
            reader = Scripted(in_order(decision("neutral")), identity="stand-in-review")
            Runner(case.store, _engine(case.store, Scripted(in_order(*script)), reader), wait=0).next_work().do()
        works(lists(paper("Legal notice", "D1.1", "D1.2")), hand_in("Yes [D1.1].", kind="specific request"))
        rows = page.locator("#paper-list li")
        expect(rows).to_have_count(2, timeout=20_000)
        rows.nth(0).get_by_role("button", name="Correct").click()
        rows.nth(0).get_by_label("What it is").fill("Notice to quit, by hand")
        # NM goes on meanwhile, and the list grows on the page only once the form is closed.
        words.fill("Go on.")
        send.click()
        expect(page.locator(".yours .words")).to_have_count(2, timeout=20_000)
        works(lists(paper("Letter", "D2.1", "D2.2")), hand_in("Yes [D1.1].", kind="specific request"))
        expect(page.locator(".nms")).to_have_count(2, timeout=20_000)
        expect(rows.nth(0).get_by_label("What it is")).to_have_value("Notice to quit, by hand")
        rows.nth(0).get_by_role("button", name="Save").click()
        expect(rows.nth(0)).to_contain_text("Notice to quit, by hand", timeout=20_000)
        expect(rows.nth(1)).to_contain_text("Letter")
        page.get_by_text("+ New matter").click()
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible(timeout=20_000)
        expect(rows).to_have_count(0)


@pytest.mark.browser
def test_who_is_in_the_list_with_the_keyboard_keeps_their_place_and_only_a_change_is_drawn(tmp_path, monkeypatch):
    with _live(tmp_path, monkeypatch) as case, _page(case, monkeypatch, 1280, 900) as page:
        words, send, rows = page.get_by_label("Write to NM"), page.get_by_role("button", name="Send"), page.locator("#paper-list li")

        def says(said, *script, **papers):
            words.fill(said)
            if papers:
                _attach(page, **papers)
            send.click()
            expect(page.locator(".yours .words").last).to_have_text(said, timeout=20_000)
            return lambda: Runner(case.store, _engine(case.store, Scripted(lambda call: FAINT if call["job"] == "page_reader" else lead(call)),
                                                      Scripted(in_order(decision("neutral")), identity="stand-in-review")), wait=0).next_work().do()

        def stands_at():
            return page.evaluate("""() => { const one = document.activeElement, row = one.closest("#paper-list li");
                                            return row && [row.dataset.entry, one.textContent]; }""")
        lead = in_order(lists(*[paper(*one) for one in (NOTICE, LEASE)]), hand_in("Yes [D1.1].", kind="specific request"))
        says(WORDS, **{"papers.pdf": BUNDLE})()
        expect(rows).to_have_count(3, timeout=20_000)
        rows.nth(0).get_by_role("button", name="Correct").click()
        assert stands_at() == ["1", ""], "in the form that has opened"
        rows.nth(0).get_by_label("Its date").fill("15 August 2026")
        rows.nth(0).get_by_label("Its date").press("Enter")
        expect(rows.nth(0)).to_contain_text("You put right its date", timeout=20_000)
        assert stands_at() == ["1", "Correct"], "where they were before the form"
        rows.nth(0).get_by_role("button", name="Correct").press("Enter")
        rows.nth(0).get_by_role("button", name="Leave it as it was").press("Enter")
        assert stands_at() == ["1", "Correct"]
        # News that says nothing new of the papers leaves the list alone.
        lead = in_order(hand_in("Yes [D1.1].", kind="specific request"))
        works = says("Go on.")
        expect(rows.nth(1)).not_to_contain_text("New", timeout=20_000)
        rows.nth(1).get_by_role("button", name="Correct").focus()
        rows.nth(1).evaluate("one => { one.stood = true; }")
        works()
        expect(page.locator(".nms")).to_have_count(2, timeout=20_000)
        assert rows.nth(1).evaluate("one => one.stood === true") and stands_at() == ["2", "Correct"]
        # News that does draws it again, and they are still where they were.
        lead = in_order(lists(paper(*REPLY)), hand_in("Yes [D1.4].", kind="specific request"))
        works = says("What did she answer?")
        rows.nth(1).get_by_role("button", name="Correct").focus()
        works()
        expect(rows.nth(2)).to_contain_text("Reply to the notice", timeout=20_000)
        assert not rows.nth(1).evaluate("one => one.stood === true") and stands_at() == ["2", "Correct"]
