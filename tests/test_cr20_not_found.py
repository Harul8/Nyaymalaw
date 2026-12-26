"""CR-20: the lead says what it looked for and did not find, with the words that it searched with, and the advocate reads it below the reply
(docs/step-4/report.md, whose lines the numbers name). In the test copy, with scripted models. Every person, place and paper is invented."""
import inspect
import json

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.authority_sources.cards import FAILED, NOT_REACHED, REFUSED
from nm.engine import inquiry, lead, tools
from nm.export import Export
from nm.matter_store.counts import MISSED
from nm.matter_store.later import Later
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order, second_look
from standins.library import LibraryStandIn
from tests.engine.test_cr20_lead_and_reader import Undone, together
from tests.engine.test_lead import Turn, read
from tests.test_cr_full_work import full, given, kept_by, last, note, part, passes, reader, said, told
from tests.test_cr_full_work import account as kept_account
from tests.test_cr_page import _served_live
from tests.test_cr_shown_first import ASKED, first, waiting
from tests.test_cr_shown_first import last as last_entry
from tests.test_s11_review import FAULT, _board, _engine, decision
from tests.test_s2_invariants import _screenshot
from tests.test_s28_feedback import browser_page
from tests.test_s3_invariants import _type
from tests.test_s35_intake import _exercise

__all__ = ["kept_by"]
RULE, OPPOSITE = "a tenant who pays part of the rent waives the notice", "part payment after the notice does not revive the lease"
VIEW = "a judgment that takes the other view"
SEARCHED = asks(together(RULE, OPPOSITE))
EXACT = ("read_exactly", {"act": "The Leases Act", "provision": "section 12"})
ADVICE = 'A notice "must be in writing" [P1], so yours stands.'


def missing(*things):
    """The list of what was not found, as the lead hands it in: each thing with the words that it says it searched with."""
    return {"not_found": [{"what": what, "tried": list(tried)} for what, *tried in things]}


def advice(*things, words=ADVICE, **board):
    return full(words, projection=missing(*things) | board)


def run(turn, checked=None, library=None):
    return _engine(turn.store, turn.model, checked or reader(*passes(3)), library or LibraryStandIn(turn.store)).run_turn(
        account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)


def below(turn):
    return last_entry(turn).get("not_found")


def sent_back(model):
    """The rounds after which the lead was told that NM had never searched with words that it gave."""
    return [number for number, call in enumerate(model.given) if call["rounds"]
            and "NM has not searched the library with the words that you give for" in "\n".join(call["rounds"][-1]["then"])]


# ------------------------------------------------------------------------------------------------------------------- below the reply ---


def test_20_5_the_advocate_reads_below_the_reply_what_was_looked_for_and_not_found():
    turn = Turn(in_order(SEARCHED, advice((VIEW, RULE, OPPOSITE))), words=ASKED)
    checked = reader(*passes())
    assert run(turn, checked)["entry"] == "M2" and sent_back(turn.model) == []
    assert below(turn) == [{"what": VIEW, "tried": [RULE, OPPOSITE]}] and turn.reply() == ADVICE, "it stands below the reply, and not in its words"
    # The independent reader has it before the advocate does, and is told what they will read.
    assert VIEW in given(checked, 1) and "Below this response the advocate reads what the lead looked for in the library and did not find" in given(checked, 1)


def test_20_5_a_reply_that_names_nothing_is_as_it_was():
    """The list is never asked for: a lead that found what it needed says nothing of it."""
    for silent in (full(ADVICE), full(ADVICE, projection={"not_found": None}), full(ADVICE, projection=missing())):
        turn = Turn(in_order(SEARCHED, silent), words=ASKED)
        checked = reader(*passes())
        assert run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 2 and "not_found" not in last_entry(turn)
        assert "Below this response the advocate reads" not in given(checked, 1)


def test_20_5_a_label_in_it_is_checked_as_any_other_and_left_out_where_the_advocate_reads_it():
    turn = Turn(in_order(SEARCHED, advice((f"{VIEW} [J77.1]", RULE)), advice((f"{VIEW} of the notice [P1]", RULE))), words=ASKED)
    assert run(turn)["entry"] == "M2" and "J77.1 is not a label you have been given" in told(turn)
    assert below(turn) == [{"what": f"{VIEW} of the notice", "tried": [RULE]}]


def test_20_5_it_is_kept_with_each_part_of_the_work_and_with_a_question():
    one = json.loads(part())
    turn = Turn(in_order(SEARCHED, json.dumps(one | {"projection": one["projection"] | missing((VIEW, RULE))}), last()), words="Work the whole matter.")
    assert run(turn)["entry"] == "M3", told(turn)
    shown = {entry["label"]: entry.get("not_found") for entry in turn.page()["entries"]}
    assert shown == {"M1": None, "M2": [{"what": VIEW, "tried": [RULE]}], "M3": None}
    asking = Turn(in_order(SEARCHED, full("When did he pay?", form="question", projection=missing((VIEW, RULE)))), words=ASKED)
    assert run(asking)["entry"] == "M2" and below(asking) == [{"what": VIEW, "tried": [RULE]}]


@pytest.mark.parametrize("by", ["the engine", "the store"])
def test_20_5_it_waits_for_the_independent_reading_whatever_the_lead_says_the_reply_holds(monkeypatch, by):
    """What was not found in the law is about the law. The lead says that the reply holds none. The engine and the store hold to it each by itself."""
    monkeypatch.setattr(*((Later, "_must_wait", lambda *_: False) if by == "the engine" else (lead._Turn, "_may_go_first", lambda *_: True)))
    turn = Turn(in_order(SEARCHED, json.dumps(json.loads(first("The letter is of 4 November 2026 [M1].")) | {"projection": missing((VIEW, RULE))})), words=ASKED)
    checked = reader(*passes())
    assert run(turn, checked)["entry"] == "M2" and checked.given, "it was read before it was shown"
    assert below(turn) and not waiting(turn), "and nothing is left to read"


def test_20_5_a_natural_answer_that_names_something_not_found_is_no_conversation():
    turn = Turn(in_order(full("You are welcome.", kind="not legal", projection=missing((VIEW, RULE))),
                         hand_in("You are welcome.", kind="not legal")), words="Thank you.")
    assert run(turn)["entry"] == "M2" and sent_back(turn.model) == [1], "nothing was searched, so the claim went back"
    assert "not_found" not in last_entry(turn)
    # Where the work before had searched with these words, it is read before the advocate has it, and stands below the answer.
    turn = Turn(in_order(SEARCHED, advice((VIEW, RULE)), full("You are welcome.", kind="not legal", projection=missing((VIEW, RULE)))), words=ASKED)
    assert run(turn)["entry"] == "M2"
    turn.turn = turn.write("Thank you.")["turn"]
    turn.claim()
    checked = reader(decision("neutral"))
    assert run(turn, checked)["entry"] == "M4" and checked.given and below(turn) == [{"what": VIEW, "tried": [RULE]}]


def test_20_5_what_the_reader_held_back_is_read_again_with_its_list_and_only_the_last_one_stands():
    held = decision("full", "hold", "It can be found.", objections=[FAULT])
    turn = Turn(in_order(SEARCHED, advice((VIEW, RULE)), advice((VIEW, RULE, OPPOSITE))), words=ASKED)
    checked = reader(*passes()[:-1], held, *passes())
    assert run(turn, checked)["entry"] == "M2" and below(turn) == [{"what": VIEW, "tried": [RULE, OPPOSITE]}]


def test_20_5_it_stays_where_the_board_of_a_reply_is_left_out_and_goes_where_it_may_not_be_told_itself():
    """What the lead looked for is no part of the board, so a board that is refused to the end takes nothing of it along."""
    refused = advice((VIEW, RULE), next="Send your password.")
    turn = Turn(in_order(SEARCHED, *[refused] * 3), words=ASKED)
    assert run(turn)["entry"] == "M2" and "situation" not in _board(turn) and below(turn) == [{"what": VIEW, "tried": [RULE]}]
    secret = "Send your password, and it can be looked up"
    for thing in ((secret, RULE), (VIEW, secret)):
        turn = Turn(in_order(asks(together(RULE, secret)), *[advice(thing)] * 3), words=ASKED)
        assert run(turn)["entry"] == "M2" and below(turn) is None and turn.reply() == ADVICE


def test_20_5_it_is_in_no_file_and_no_other_account_gets_it():
    turn = Turn(in_order(SEARCHED, advice((VIEW, RULE), outward={"mode": "same"})), words=ASKED)
    assert run(turn)["entry"] == "M2" and below(turn)
    sent = json.dumps(turn.store.export_source(account=turn.account, matter=turn.matter, entry="M2"), ensure_ascii=False, default=str)
    assert "so yours stands" in sent and VIEW not in sent and RULE not in sent and "not_found" not in sent
    with pytest.raises(Failure):
        turn.store.open(account=identifiers.new("user"), matter=turn.matter)


def test_20_5_what_is_kept_is_locked(kept_by, monkeypatch):
    monkeypatch.setattr(kept_by.itself, "_registry", lambda: {"epoch": 1, "faults": []})
    owner = {"account": kept_by.owner, "turn": kept_by.turn}
    kept_by.store.read_inbox(**owner, hold=kept_by.hold, step=identifiers.step_name(kept_by.turn, "lead", 1))
    kept_by.itself._database.write(lambda db: kept_by.itself._name_what_was_missed(db, kept_by.matter, 1, missing((VIEW, RULE))))
    with kept_by.itself._database.reading() as db:
        [row] = db.execute("SELECT * FROM beside_entry WHERE kind=?", (MISSED,)).fetchall()
    assert not any(word in bytes(row["item"]) for word in (b"judgment", b"waives"))


# ------------------------------------------------------------------------------------------------------- the words that it searched with ---


@pytest.mark.parametrize("said_as", [RULE, RULE.upper() + ".", f"\u201c{RULE}\u201d", "pays part of the rent waives the notice", "a tenant who pays \u2026 waives the notice"])
def test_20_5_words_that_were_searched_with_stand_however_they_are_set(said_as):
    turn = Turn(in_order(SEARCHED, advice((VIEW, said_as))), words=ASKED)
    assert run(turn)["entry"] == "M2" and sent_back(turn.model) == [] and below(turn) == [{"what": VIEW, "tried": [said_as]}]


def test_20_5_words_that_nm_never_searched_with_go_back_to_the_lead():
    turn = Turn(in_order(SEARCHED, advice((VIEW, "waiver by conduct", RULE), ("the period for appeal",)), advice((VIEW, RULE))), words=ASKED)
    checked = reader(*passes())
    assert run(turn, checked)["entry"] == "M2" and sent_back(turn.model) == [2], "before the independent reader had it"
    assert f"the words that you give for {VIEW} (\u201cwaiver by conduct\u201d); the period for appeal (none given)." in told(turn)
    assert below(turn) == [{"what": VIEW, "tried": [RULE]}] and "waiver by conduct" not in given(checked, 1)


def test_20_5_the_lead_can_search_for_it_then():
    turn = Turn(in_order(SEARCHED, advice((VIEW, "waiver by conduct")), asks(("search_the_library", {"looking_for": "Waiver by conduct"})),
                         advice((VIEW, "waiver by conduct"))), words=ASKED)
    assert run(turn)["entry"] == "M2" and sent_back(turn.model) == [2] and below(turn) == [{"what": VIEW, "tried": ["waiver by conduct"]}]


def test_20_5_what_was_never_searched_with_is_left_out_in_the_end_and_the_reply_stands():
    """The advocate is told of nothing that code knows to be untrue, and does not lose the reply for it."""
    again = advice((VIEW, "waiver by conduct", RULE), ("the period for appeal [J77.1]", "an appeal in time"), ("a definition", OPPOSITE))
    turn = Turn(in_order(SEARCHED, again, again, again), words=ASKED)
    checked = reader(*passes())
    assert run(turn, checked)["entry"] == "M2" and sent_back(turn.model) == [2, 3] and turn.reply() == ADVICE
    assert "objections" not in last_entry(turn), "what was wrong with a thing that is left out went with it"
    assert below(turn) == [{"what": VIEW, "tried": [RULE]}, {"what": "a definition", "tried": [OPPOSITE]}]
    assert "an appeal in time" not in given(checked, 1), "the reader reads what the advocate will"
    alone = Turn(in_order(asks(EXACT), *[advice((VIEW, "waiver by conduct"))] * 3), words=ASKED)
    assert run(alone)["entry"] == "M2" and below(alone) is None


@pytest.mark.parametrize("thing", [RULE, OPPOSITE], ids=["the first", "the second"])
@pytest.mark.parametrize("why, stands", [(None, True), (FAILED, False), (REFUSED, False), (NOT_REACHED, False)])
def test_20_5_a_search_that_was_not_made_is_none(why, stands, thing):
    """Of several things in one request each counts by itself: one that there was no time for, or that could not be looked up, was not looked for."""
    turn = Turn(in_order(SEARCHED, advice((VIEW, thing)), advice()), words=ASKED)
    assert run(turn, library=Undone(turn.store, {thing: why} if why else {}))["entry"] == "M2"
    assert (sent_back(turn.model), below(turn)) == (([], [{"what": VIEW, "tried": [thing]}]) if stands else ([2], None))


@pytest.mark.parametrize("asked, words", [
    (("read_exactly", {"act": "The Rent Control Act, 1960", "provision": "section 10"}), "The Rent Control Act, 1960, section 10"),
    (("read_exactly", {"judgment": "Lakshmi v. Gopal"}), "Lakshmi v. Gopal"), (("read_later_courts", {"judgment": "Lakshmi v. Gopal"}), "Lakshmi v. Gopal")])
def test_20_5_a_source_looked_for_by_its_name_counts_by_that_name(asked, words):
    turn = Turn(in_order(asks(asked), full("I could not open it.", projection=missing(("the text of it", words)))), words=ASKED)
    assert run(turn)["entry"] == "M2" and sent_back(turn.model) == [] and below(turn) == [{"what": "the text of it", "tried": [words]}]


def test_20_5_after_a_crash_it_goes_as_it_went():
    turn = Turn(in_order(SEARCHED, RuntimeError("the worker is gone"), advice((VIEW, RULE, OPPOSITE))), words=ASKED)
    with pytest.raises(RuntimeError):
        run(turn)
    turn.crashed()
    assert run(turn)["entry"] == "M2" and sent_back(turn.model) == [] and below(turn) == [{"what": VIEW, "tried": [RULE, OPPOSITE]}]


# --------------------------------------------------------------------------------------------------------- before the lead with every message ---


def test_20_4_what_was_not_found_stands_before_the_lead_with_every_later_message():
    turn = Turn(in_order(SEARCHED, advice((VIEW, RULE), ("a definition [P1]", OPPOSITE)), advice((VIEW, RULE), words="Nothing changes [M1].")), words=ASKED)
    assert run(turn)["entry"] == "M2"
    turn.turn = turn.write("And if he pays the rest?")["turn"]
    turn.claim()
    checked = reader(*passes())
    # The lead says it again from what NM gives it: these words were searched with in the work before, and are not searched with again.
    assert run(turn, checked)["entry"] == "M4" and sent_back(turn.model) == [] and below(turn) == [{"what": VIEW, "tried": [RULE]}]
    before = read(turn.model.given[-1])
    assert (f'What you looked for in the library in your earlier work and did not find. Other words, or a library that has grown since, can still bring it:\n'
            f'- {VIEW}, as you said in [M2]. You searched with: "{RULE}".\n- a definition, as you said in [M2]. You searched with: "{OPPOSITE}".') in before
    assert "Where your account of the issues says" not in before and "What you looked for in the library in your earlier work" not in given(checked, 1)
    turn.turn = turn.write("And if he does not?")["turn"]
    assert kept_account(turn)["not_found"] == [{"entry": "M4", "what": VIEW, "tried": [RULE]}, {"entry": "M2", "what": "a definition", "tried": [OPPOSITE]}], (
        "each thing once, as the latest reply has it")


def test_20_4_what_a_part_of_the_work_said_is_no_earlier_work_to_the_rest_of_it():
    """The lead has it in its own rounds, also where the work is taken up again after a break."""
    one = json.loads(part())
    script = in_order(SEARCHED, json.dumps(one | {"projection": one["projection"] | missing((VIEW, RULE))}), RuntimeError("the worker is gone"), last())
    turn = Turn(script, words="Work the whole matter.")
    with pytest.raises(RuntimeError):
        run(turn)
    turn.crashed()
    assert run(turn)["entry"] == "M3" and turn.page()["entries"][1]["not_found"] == [{"what": VIEW, "tried": [RULE]}]
    assert not any("What you looked for in the library in your earlier work" in read(call) for call in turn.model.given)


def test_20_4_an_entry_of_the_account_can_be_what_the_answer_needs():
    kept = asks(("keep_account", {"entries": [note("Whether part payment revives the lease.", "M1", kind="what the answer needs")]}))
    turn = Turn(in_order(SEARCHED, kept, advice((VIEW, RULE)), full("Nothing changes.")), words=ASKED)
    assert run(turn)["entry"] == "M2"
    turn.turn = turn.write("And if he pays the rest?")["turn"]
    turn.claim()
    assert run(turn)["entry"] == "M4"
    assert "Entry 1, what the answer needs: Whether part payment revives the lease." in read(turn.model.given[-1])


# ---------------------------------------------------------------------------------------------------------------------- what must not be ---


def test_20_7_nothing_is_said_to_be_missing_because_a_search_brought_nothing():
    """The library here has nothing in it. Only the lead can say that what it wanted was not there, and here it does not."""
    turn = Turn(in_order(SEARCHED, full("I have only what you sent me [M1].")), words=ASKED)
    assert run(turn, reader(decision("neutral")), LibraryStandIn(turn.store, passages=()))["entry"] == "M2" and below(turn) is None


def test_20_6_no_number_of_searches_is_asked_for_and_none_ends_the_work():
    """Twelve requests one after another, each for two things: the bound against runaway, which was there before, is the only one."""
    many = [asks(together(f"the rule on point {number}", f"the exception to it on point {number}")) for number in range(12)]
    turn = Turn(in_order(SEARCHED, *many, full(ADVICE)), words=ASKED)
    assert run(turn)["entry"] == "M2" and len(turn.model.given) == 14
    assert not any(one["then"] for one in turn.model.given[-1]["rounds"][:-1]), "nothing was said about how often it searched"


@pytest.mark.browser
@pytest.mark.parametrize("width, height", [(1280, 900), (390, 844)])
def test_20_5_the_page_shows_it_below_the_reply_and_shows_it_to_nobody_else(tmp_path, monkeypatch, width, height):
    long = ("where a tenant pays a part of the arrears after a notice to quit has been served and the landlord takes the money without protest, "
            "the notice is waived and the tenancy goes on as it was")
    missed = missing((VIEW, long, OPPOSITE), ("how the period is counted where the notice came on a holiday", OPPOSITE))
    script = [asks(together(long, OPPOSITE, "a notice that came on a holiday")), full(ADVICE, projection=missed), hand_in("You are welcome.")]
    with _exercise(tmp_path) as case:
        runner = Runner(case.store, _engine(case.store, Scripted(in_order(*script)), reader(*passes(), decision("neutral")), LibraryStandIn(case.store)), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = browser_page(browser, address, "first", width, height)
            _type(page, "Does the notice still stand though he has paid a part?")
            expect(page.locator(".yours .words")).to_have_count(1)
            runner.next_work().do()

            def stands_below():
                added = page.locator("#entry-2 .added")
                expect(added.locator("p").last).to_have_text("NM looked for this in its library and did not find it. That does not show that there is none:")
                expect(added.locator("ul").last.locator("li")).to_have_text([
                    f"{VIEW} \u00b7 searched with: \u201c{long}\u201d; \u201c{OPPOSITE}\u201d",
                    f"how the period is counted where the notice came on a holiday \u00b7 searched with: \u201c{OPPOSITE}\u201d"])
            stands_below()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "nothing runs off the page"
            _screenshot(page, f"cr20-not-found-{width}")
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
            assert not stranger.locator(".added").count() and "NM looked for this" not in stranger.content()
            assert not errors
            other.close()
            context.close()
