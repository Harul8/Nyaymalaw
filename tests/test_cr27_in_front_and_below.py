"""CR-27: what each AI has in front of it is not brought to it again, and the advocate sees below a reply which courts were searched for it
(docs/step-4/report.md, whose lines the numbers name). In the test copy, with scripted models. Every person, place and judgment is invented."""
import json

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.authority_sources import Library
from nm.authority_sources.courts import COMMON
from nm.matter_store.counts import COURTS
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from standins.library import LibraryStandIn
from tests.authority_sources.small_library import HC, JUDGED, OF_MORE_COURTS, Meanings, invented, make
from tests.engine.test_lead import Turn
from tests.test_cr_full_work import full, kept_by, reader, said
from tests.test_cr_page import _served_live
from tests.test_cr_shown_first import ASKED, LIST, Reading, first
from tests.test_cr_shown_first import last as last_entry
from tests.test_s11_review import FAULT, _engine, _run, decision
from tests.test_s2_invariants import _screenshot
from tests.test_s28_feedback import browser_page
from tests.test_s3_invariants import _type
from tests.test_s35_intake import _exercise

__all__ = ["kept_by"]
NOTICE, EMAIL = ("search_the_library", {"looking_for": "notice ending a lease in writing"}), ("search_the_library", {"looking_for": "sent by email"})
EXACT = ("read_exactly", {"act": "The Leases Act", "provision": "section 12"})
TELANGANA = "High Court for the State of Telangana"


def judgments(words="a notice by email", **more):
    return "search_the_library", {"looking_for": words, "kind": "judgments"} | more


def in_front(library):
    """What each search of it was told that its reader has already."""
    return [one.get("has") and sorted(one["has"]) for one in library.asked if "looking_for" in one]


BOTH = ["J1.17", "P1"]


# ---------------------------------------------------------------------------------------------------------------- what is in front of it ---

def test_27_17_the_lead_is_not_brought_again_what_its_rounds_have_in_full():
    turn = Turn(in_order(asks(EXACT), asks(NOTICE, EMAIL), asks(NOTICE), hand_in("Yes.")))
    assert turn.run()["saved"] == "yes"
    assert in_front(turn.library) == [["P1"], BOTH, BOTH], "what it has read exactly, and what another search gave it"


def test_27_17_after_a_crash_the_rounds_that_are_played_back_are_in_front_of_it_again():
    turn = Turn(in_order(asks(NOTICE), RuntimeError("the worker is gone"), asks(EMAIL), hand_in("Yes.")))
    with pytest.raises(RuntimeError):
        turn.run()
    turn.crashed()
    assert turn.run()["saved"] == "yes" and in_front(turn.library) == [None, BOTH]


def test_27_17_what_an_earlier_setting_found_is_carried_over_in_full_and_so_is_still_in_front_of_it():
    turn = Turn(in_order(asks(EMAIL), hand_in("Yes.")))
    owner, step = dict(account=turn.account, turn=turn.turn, hold=turn.hold), identifiers.step_name(turn.turn, "lead", 1)
    turn.store.read_inbox(**owner, step=step)
    turn.store.save_step(**owner, step=step, request=identifiers.new("request"), state="started")
    turn.store.save_step(**owner, step=step, request=identifiers.new("request"), state="done", working="[]", instructions="a" * 64, model="stand-in",
                         tokens_in=1, cost=25, produced=json.dumps({"output": "", "asks": asks(NOTICE)}))
    turn.crashed()
    assert turn.run()["saved"] == "yes" and in_front(turn.library) == [None, BOTH]
    assert "A notice ending a lease must be in writing" in "\n".join(turn.model.given[0]["material"])


def test_27_18_work_that_goes_on_without_its_earlier_rounds_starts_with_nothing_in_front_of_it():
    """The advocate changed their personal folder meanwhile, and with it goes all that the lead had worked out."""
    turn = Turn(in_order(asks(NOTICE), asks(EMAIL), hand_in("Yes.")))
    snapshot, searched = turn.store.folder_snapshot, turn.library.asked
    turn.store.folder_snapshot = lambda **whose: snapshot(**whose) | ({"position": "f" * 64} if searched else {})
    assert turn.run()["saved"] == "yes" and in_front(turn.library) == [None, None]
    assert not turn.model.given[1]["rounds"], "the lead has nothing of the first round"


def test_27_18_the_reader_starts_with_nothing_in_front_of_it_and_each_of_its_readings_does():
    turn = Turn(in_order(asks(NOTICE), hand_in("First."), hand_in("Second.")))
    held = decision("full", "hold", "The period is miscounted.", objections=[FAULT])
    checked = Scripted(in_order(asks(NOTICE), asks(EXACT, EMAIL), held, asks(NOTICE), asks(EXACT, EMAIL), decision("full")), identity="stand-in-review")
    library = LibraryStandIn(turn.store)
    assert _engine(turn.store, turn.model, checked, library).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)["saved"] == "yes"
    assert in_front(library) == [None, None, BOTH, None, BOTH], "the lead, and then each reading by itself"


def test_27_18_a_later_reading_and_the_message_that_puts_right_what_it_found_start_with_nothing():
    turn = Turn(in_order(asks(NOTICE), first(LIST)), words=ASKED)
    assert _run(turn, reader())["saved"] == "yes"
    wrong = {"weight": "must fix", "about": "The letter", "wrong": "It is of 14 November 2026."}
    later = Reading(turn, [asks(NOTICE), asks(EMAIL), decision("neutral", "hold", objections=[wrong]),
                           decision("neutral", "hold", objections=[wrong | {"about": "Who wrote"}]), decision("neutral")],
                    [asks(NOTICE), first("The letter is of 14 November 2026 [M1].", "short answer"), asks(EMAIL), first("She wrote it on 14 November 2026 [M1].", "short answer")])
    library = LibraryStandIn(turn.store)
    assert _engine(turn.store, later.lead, later.checked, library).run_turn(account=turn.account, matter=turn.matter, turn=later.turn, hold=later.hold)["saved"] == "yes"
    assert in_front(library) == [None, BOTH, None, None], "the reading, and then the lead for each message that puts something right"
    assert [words for _, whose, words in said(turn) if whose == "reply"][1:] == ["The letter is of 14 November 2026 [M1].", "She wrote it on 14 November 2026 [M1]."]


# ------------------------------------------------------------------------------------------------- what the advocate sees below a reply ---

@pytest.fixture
def held(tmp_path):
    """The library of the small file, with other courts in it than the first three judgments have."""
    make(tmp_path / "held", judged=OF_MORE_COURTS)
    return lambda turn: Library(turn.store, tmp_path / "held", meaning=Meanings())


def run_with(held, *script, reviewed=None):
    turn = Turn(in_order(*script), words=ASKED)
    turn.library = held(turn)
    if reviewed is None:
        assert turn.run()["saved"] == "yes"
    else:
        assert _engine(turn.store, turn.model, reviewed, turn.library).run_turn(
            account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)["saved"] == "yes"
    return last_entry(turn)


def test_27_9_the_advocate_sees_below_the_reply_which_courts_were_searched_and_up_to_which_year(held):
    entry = run_with(held, asks(judgments(states=["Telangana"])), hand_in("Yes."))
    assert entry["words"] == "Yes." and entry["courts"] == [
        "Supreme Court of India: judgments of 1999", f"{TELANGANA}: judgments of 2021", f"{COMMON}: judgments of 2004 to 2005"]
    # Where the lead named no State, that is said, and by code, whatever the lead wrote.
    entry = run_with(held, asks(judgments()), hand_in("I searched every High Court."))
    assert entry["courts"] == ["Supreme Court of India: judgments of 1999",
                               "The forum's own High Court: not searched, because no State was named for the search"]


def test_27_9_it_is_the_same_after_a_crash(held):
    turn = Turn(in_order(asks(judgments(states=["Telangana"])), RuntimeError("the worker is gone"), hand_in("Yes.")))
    turn.library = held(turn)
    with pytest.raises(RuntimeError):
        turn.run()
    turn.crashed()
    turn.library = held(turn)
    assert turn.run()["saved"] == "yes" and len(last_entry(turn)["courts"]) == 3


def test_27_9_what_is_not_held_or_only_persuades_is_said_and_several_searches_are_one_list(tmp_path):
    make(tmp_path / "held", judged=[*JUDGED, *invented(4, folder="Telangana HC", court=HC, first_year=1990)])
    entry = run_with(lambda turn: Library(turn.store, tmp_path / "held", meaning=Meanings()),
                     asks(judgments(states=["Telangana"], from_year=1980, to_year=1992), judgments("hire", states=["Telangana"], from_year=2004)),
                     asks(judgments(states=["Telangana"], from_year=1993, to_year=1999, other_states=[{"state": "Karnataka", "why": "Silent."}])), hand_in("Yes."))
    assert entry["courts"] == [
        "Supreme Court of India: judgments of 1999",
        f"{TELANGANA} (since 1 January 2019): not searched, because NM's library has none of its judgments",
        f"{COMMON}: judgments of 1991 to 1994 and 2004 to 2005",
        "High Court of Karnataka, whose judgments only persuade here: not searched, because NM's library has none of its judgments"]


def test_27_9_and_27_21_a_court_that_could_not_be_searched_is_not_said_to_be(held, tmp_path):
    (tmp_path / "held" / ".nm" / "retrieval" / "judgments.lineage.json").unlink()
    entry = run_with(held, asks(("search_the_library", {"looking_for": "a notice by email", "states": ["Telangana"]})), hand_in("I could not search the judgments."))
    assert entry["courts"][0] == "Supreme Court of India: not searched, because the library could not be read"
    assert len(entry["courts"]) == 3 and all("not searched" in one for one in entry["courts"])


@pytest.mark.parametrize("script", [[], [asks(("search_the_library", {"looking_for": "a notice in writing", "kind": "Acts", "states": ["Telangana"]}))], [asks(EXACT)]])
def test_27_9_nothing_is_added_where_no_judgments_were_looked_for(held, script):
    assert "courts" not in run_with(held, *script, hand_in("Yes."))


def test_27_9_it_stands_with_a_reply_that_was_read_first_and_with_one_that_is_shown_first(held):
    entry = run_with(held, asks(judgments(states=["Telangana"])), full("Yes."), reviewed=reader(asks(NOTICE), asks(EXACT), decision("full")))
    assert len(entry["courts"]) == 3
    entry = run_with(held, asks(judgments(states=["Telangana"])), first("The letter is of 4 November 2026 [M1]."), reviewed=reader())
    assert len(entry["courts"]) == 3, "what the lead searched stands there from the start, and what its reader searches never does"


def test_27_9_what_is_kept_beside_a_reply_is_locked_and_no_other_account_gets_it(kept_by, monkeypatch):
    monkeypatch.setattr(kept_by.itself, "_registry", lambda: {"epoch": 1, "faults": []})
    own, said = kept_by.store, ["Supreme Court of India: judgments of 1950 to 2026"]
    owner = {"account": kept_by.owner, "turn": kept_by.turn}
    own.read_inbox(**owner, hold=kept_by.hold, step=identifiers.step_name(kept_by.turn, "lead", 1))
    assert own.save_reply(**owner, hold=kept_by.hold, expected_revision=1, words="Yes.", form="short answer", instructions=["a" * 64], models=["stand-in"],
                          request=identifiers.new("request"), courts=said)["saved"] == "yes"
    assert own.open(account=kept_by.owner, matter=kept_by.matter)["entries"][-1]["courts"] == said
    with pytest.raises(Failure):
        own.open(account=identifiers.new("user"), matter=kept_by.matter)
    with kept_by.itself._database.reading() as db:
        [kept] = db.execute("SELECT * FROM beside_entry WHERE kind=?", (COURTS,)).fetchall()
    assert not any(word in bytes(kept["item"]) for word in (b"Supreme", b"1950"))


@pytest.mark.browser
@pytest.mark.parametrize("width, height", [(1280, 900), (390, 844)])
def test_27_9_the_page_shows_where_nm_looked_for_judgments_and_shows_it_to_nobody_else(tmp_path, monkeypatch, width, height):
    make(tmp_path / "held", judged=[*OF_MORE_COURTS])
    given = [asks(judgments(states=["Telangana"], other_states=[{"state": "Goa", "why": "The courts that bind the forum are silent on this."}])),
             full("A notice by email will do [J1.1]."), hand_in("You are welcome.")]
    below = ["Supreme Court of India: judgments of 1999", f"{TELANGANA}: judgments of 2021", f"{COMMON}: judgments of 2004 to 2005",
             "High Court of Judicature at Bombay, whose judgments only persuade here: not searched, because NM's library has none of its judgments"]
    with _exercise(tmp_path) as case:
        library = Library(case.store, tmp_path / "held", meaning=Meanings())
        checked = reader(asks(NOTICE), asks(EXACT), decision("full"), decision("neutral"))
        runner = Runner(case.store, _engine(case.store, Scripted(in_order(*given)), checked, library), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = browser_page(browser, address, "first", width, height)
            _type(page, "Will a notice by email do? The matter is at Hyderabad.")
            expect(page.locator(".yours .words")).to_have_count(1)
            runner.next_work().do()

            def stands_below():
                added = page.locator("#entry-2 .added")
                expect(added.locator("p")).to_have_text(["Date of the law's text in NM's library:", "Where NM looked for judgments:"])
                expect(added.locator("ul").last.locator("li")).to_have_text(below)
            stands_below()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "nothing runs off the page"
            _screenshot(page, f"cr27-below-a-reply-{width}")
            _type(page, "Thank you.")
            expect(page.locator(".yours .words")).to_have_count(2)
            runner.next_work().do()
            expect(page.locator("#entry-4 .reply")).to_have_text("You are welcome.")
            expect(page.locator("#entry-4 .added")).to_have_count(0)
            page.reload()
            stands_below()
            other, stranger, _, _ = browser_page(browser, address, "second", width, height)
            stranger.goto(page.url)
            expect(stranger.get_by_label("Write to NM")).to_be_visible()
            assert not stranger.locator(".added").count() and "Where NM looked" not in stranger.content()
            assert not errors
            other.close()
            context.close()
