"""CR-19: the days left to each last day, the date of the law's text, and the counts of NM's own checks (docs/01_requirements.md, FR-17, FR-41 and
section 6), in the test copy, with scripted models. The numbers are those of the expectations in docs/step-3/report.md. Every person, place, paper and
amount is invented."""
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.authority_sources import Library
from nm.matter_store.cards import CHECKS
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.turn_runner.runner import Runner
from standins import matter_store as standin_store
from standins.gateway import ISSUERS, Scripted, asks, hand_in, in_order
from tests.authority_sources import small_library as holding
from tests.engine.test_lead import GOOD, SEARCH, WRONG, Turn
from tests.recent_work import close_board, open_board
from tests.registered import browser_private_headers, register
from tests.test_cr06_checks import handed, last, reader
from tests.test_cr40_source_lines import rests
from tests.test_cr_full_work import kept_by, shows, told
from tests.test_cr_page import LINED, TINTED, _parts, _served_live
from tests.test_cr_shown_first import first
from tests.test_s2_invariants import _screenshot
from tests.test_s3_invariants import _browser, _type
from tests.test_s10_research import exact, search
from tests.test_s11_review import FAULT, OPEN, _board, _engine, decision
from tests.test_s11_review import SEARCH as LOOK
from tests.test_s18_p5_core import _prepare
from tests.test_s21_drafts import proposed, run
from tests.test_s28_feedback import browser_page
from tests.test_s35_intake import _exercise

__all__ = ["kept_by"]
WORDS = "The notice came on 10 December 2026 and gives us fifteen days. What is the last day to answer it?"
#: With the words of a date and of a length of time the lead says what they mean, and code counts with that (CR-40).
START, FIFTEEN = {"text": "10 December 2026", "source": "M1", "date": "2026-12-10"}, {"text": "fifteen days", "source": "M1"}
PERIOD = FIFTEEN | {"number": 15, "unit": "day"}
ANSWER_IT = {"day": "2026-12-25", "start": START, "period": PERIOD, "purpose": "Answer the notice"}
UNTIL = "You have until 25 December 2026 to answer it [M1]."


def on(day, at="12:00"):
    """Every reading of NM's clock gives this moment in India."""
    return clock.set_to(datetime.fromisoformat(f"{day}T{at}").replace(tzinfo=clock.INDIA))


def left(*days, on):
    """What is kept beside a reply of the days that were left when it was made."""
    return {"on": on, "last_days": [{"day": day, "purpose": purpose, "left": number} for day, purpose, number in days]}


def goes_on(turn, words, *script):
    """The advocate's next message, and what the lead then does."""
    turn.turn = turn.write(words)["turn"]
    turn.claim()
    turn.model._script = in_order(*script)


def passes(count=1):
    return [one for _ in range(count) for one in (LOOK, OPEN, decision("full"))]


# ------------------------------------------------------------------------------------------------------- the days left, in a reply ---


def test_19_1_19_2_a_reply_keeps_how_many_days_were_left_when_it_was_made_and_that_never_changes():
    with on("2026-12-14"):
        turn = Turn(in_order(handed(UNTIL, last_days=[ANSWER_IT])), words=WORDS)
        assert run(turn, reader(decision("neutral")))["entry"] == "M2"
        was = last(turn)
        assert was["days_left"] == left(("2026-12-25", "Answer the notice", 11), on="2026-12-14")
        assert "days_left" not in turn.page()["entries"][0], "what the advocate wrote has nothing of NM's below it"
    with on("2026-12-20"):
        goes_on(turn, "Thank you. Who signs it?", handed("The person to whom it was sent [M1]."))
        assert run(turn, reader(decision("neutral")))["entry"] == "M4"
        assert turn.page()["entries"][1] == was and "days_left" not in last(turn), "19.10: this one gives no last day"


@pytest.mark.parametrize("at", ["00:00", "05:29", "23:59"])
def test_19_5_the_day_is_indias_at_every_hour(at):
    """Until half past five in the morning in India it is still the day before by the clock that the page went by."""
    with on("2026-12-14", at):
        turn = Turn(in_order(handed(UNTIL, last_days=[ANSWER_IT])), words=WORDS)
        assert run(turn, reader(decision("neutral")))["entry"] == "M2"
        assert last(turn)["days_left"] == left(("2026-12-25", "Answer the notice", 11), on="2026-12-14")


@pytest.mark.parametrize("day, number", [("2026-12-24", 1), ("2026-12-25", 0), ("2026-12-28", -3)])
def test_19_4_a_last_day_that_is_that_day_or_has_passed_is_counted_as_well(day, number):
    with on(day):
        turn = Turn(in_order(handed(UNTIL, last_days=[ANSWER_IT])), words=WORDS)
        assert run(turn, reader(decision("neutral")))["entry"] == "M2"
        assert last(turn)["days_left"] == left(("2026-12-25", "Answer the notice", number), on=day)


def test_19_1_a_later_reply_that_writes_the_date_of_a_last_day_nm_has_carries_its_count_and_another_date_has_none():
    issue = {"name": "The rent", "state": "current", "priority": 1, "standing": "It is claimed [M1].", "last_days": [
        ANSWER_IT | {"day": "2027-01-10", "period": {"text": "one month", "source": "M1", "number": 1, "unit": "month"}, "purpose": "Pay the rent"}]}
    with on("2026-12-14"):
        turn = Turn(in_order(handed(UNTIL, last_days=[ANSWER_IT], issues=[issue])), words=WORDS + " It gives one month to pay the rent.")
        assert run(turn, reader(decision("neutral")))["entry"] == "M2"
        assert last(turn)["days_left"] == left(("2026-12-25", "Answer the notice", 11), ("2027-01-10", "Pay the rent", 27), on="2026-12-14")
    with on("2026-12-20"):
        goes_on(turn, "When is the rent due?", handed("By 10 January 2027 [M1]. The notice came on 10 December 2026 [M1]."))
        assert run(turn, reader(decision("neutral")))["entry"] == "M4"
        assert last(turn)["days_left"] == left(("2027-01-10", "Pay the rent", 21), on="2026-12-20"), "10 December is no last day"


def test_19_1_a_last_day_that_the_lead_put_on_the_board_while_it_worked_is_counted_once_the_reply_gives_it():
    put = asks(("put_on_board", {"kind": "last day", "words": "Answer the notice", "quote": FIFTEEN, "last_day": {name: ANSWER_IT[name] for name in (
        "day", "start", "period", "purpose")}, "instead_of": None}))
    with on("2026-12-14"):
        turn = Turn(in_order(put, handed(UNTIL)), words=WORDS)
        assert run(turn, reader(decision("neutral")))["entry"] == "M2"
        assert _board(turn)["in_steps"][0]["day"] == "2026-12-25"
        assert last(turn)["days_left"] == left(("2026-12-25", "Answer the notice", 11), on="2026-12-14")


def test_19_1_a_last_day_that_no_longer_holds_is_not_counted():
    with on("2026-12-14"):
        turn = Turn(in_order(handed(UNTIL, last_days=[ANSWER_IT])), words=WORDS)
        assert run(turn, reader(decision("neutral")))["entry"] == "M2"
        goes_on(turn, "They have withdrawn the notice.", handed("Then nothing has to be answered by 25 December 2026 [M3].", last_days=[]))
        assert run(turn, reader(decision("neutral")))["entry"] == "M4" and "days_left" not in last(turn)


def test_19_14_no_number_is_given_for_a_day_that_is_none(kept):
    """The lead cannot hand one in any more: it is asked for a real day (CR-40). A board from before can have one."""
    with on("2026-12-14"):
        none = handed("Answer it before the time runs out [M1].", last_days=[ANSWER_IT | {"day": "2026-02-31"}])
        turn = Turn(in_order(none, handed(UNTIL, last_days=[ANSWER_IT])), words=WORDS)
        assert run(turn, reader(decision("neutral")))["entry"] == "M2" and _board(turn)["last_days"][0]["day"] == "2026-12-25"
        assert "in day, it is not a date written YYYY-MM-DD" in told(turn)
        place, itself = (turn.matter, "reply", 2, "projection"), kept[0]
        with itself._database.reading() as db:
            board = json.loads(itself._unlock(db.execute("SELECT projection FROM reply WHERE matter=? AND number=2", (turn.matter,)).fetchone()["projection"], *place))
        board["last_days"][0]["day"] = "2026-02-31"
        itself._database.write(lambda db: db.execute("UPDATE reply SET projection=? WHERE matter=? AND number=2", (itself._lock(json.dumps(board), *place), turn.matter)))
        goes_on(turn, "By when, then?", handed("They say by 31 February 2026 [M3]."))
        assert run(turn, reader(decision("neutral")))["entry"] == "M4"
        assert _board(turn)["last_days"][0]["day"] == "2026-02-31" and "days_left" not in last(turn)


def test_19_1_a_question_that_gives_a_last_day_carries_its_count():
    with on("2026-12-14"):
        turn = Turn(in_order(handed("You have until 25 December 2026 [M1]. Has anything been sent already?", form="question", last_days=[ANSWER_IT])), words=WORDS)
        assert run(turn, reader(decision("neutral")))["entry"] == "M2" and last(turn)["whose"] == "question"
        assert last(turn)["days_left"] == left(("2026-12-25", "Answer the notice", 11), on="2026-12-14")


# -------------------------------------------------------------------------------------------------------- the date of the law's text ---


ACT = {"named": ["The Leases Act, 1901"], "version": "in force on 19 October 2026"}


def test_19_6_19_10_a_reply_that_rests_on_held_law_has_its_date_below_it_and_another_reply_has_none():
    turn = Turn(in_order(asks(SEARCH), hand_in(GOOD)))
    assert run(turn, reader(*passes()))["entry"] == "M2"
    # The stand-in library gives a date for its Act, and none for its judgment.
    assert last(turn)["law_as_of"] == [ACT, {"named": ["Judgments"]}] and "days_left" not in last(turn)
    goes_on(turn, "Thank you.", hand_in("You are welcome. Send it today, then."))
    assert run(turn, reader(decision("neutral")))["entry"] == "M4" and not {"law_as_of", "days_left"} & last(turn).keys()


def test_19_6_the_date_is_the_librarys_own_words_said_once_for_each_act_and_collection(tmp_path):
    root = tmp_path / "invented"
    holding.make(root)
    asked = [exact(act="The Leases Act, 1901", provision="section 12"), exact(act="The Leases Act, 1901", provision="section 13"),
             exact(act="The Periods Act, 1930", provision="Article 54"), exact(act="The Andhra Pradesh Godowns Act, 1960", provision="section 3"),
             exact(act="The Courts Code, 1908", provision="Order XXXIX, Rule 1"), search(looking_for="boundary in dispute", kind="judgments", states=["Telangana"])]
    # P1 to P5 are what was read, in that order. The second judgment has no paragraph numbers, and the library says how to cite it.
    turn = Turn(in_order(asks(*asked), hand_in("All of this bears on it [P1, P2, P3, P4, P5], and so do the courts [J2.passage.1, J1.3].")))
    turn.library = Library(turn.store, root, meaning=holding.Meanings())
    assert run(turn, reader(*passes()))["entry"] == "M2"
    code, own = "India Code's text of 19 October 2026", "The acquisition date is unknown. Later amendments may be missing."
    assert last(turn)["law_as_of"] == [
        {"named": ["The Leases Act, 1901", "The Periods Act, 1930"], "version": f"in force on 19 October 2026; {code}"},
        {"named": ["The Andhra Pradesh Godowns Act, 1960"], "version": f"in force on 19 October 2026; {own}"},
        {"named": ["The Courts Code, 1908"], "version": f"not in force on 19 October 2026; {own}"},
        {"named": ["Judgments"], "version": "The acquisition date is unknown. Later treatment or amendments may be missing."}]


def test_19_6_law_that_only_a_last_day_is_counted_from_is_law_that_the_reply_rests_on():
    period = PERIOD | {"text": "must be in writing", "source": "P1"}
    turn = Turn(in_order(asks(SEARCH), handed("Answer it before the time runs out [M1].", last_days=[ANSWER_IT | {"period": period}])), words=WORDS)
    assert run(turn, reader(*passes()))["entry"] == "M2" and last(turn)["law_as_of"] == [ACT]


def test_19_6_the_date_is_there_after_a_crash_and_for_law_that_was_read_in_an_earlier_turn():
    turn = Turn(in_order(asks(SEARCH), hand_in(GOOD)))
    checked, recorded = reader(*passes()), turn.store.record_review
    turn.store.record_review = lambda **_: (_ for _ in ()).throw(KeyboardInterrupt)
    with pytest.raises(KeyboardInterrupt):
        run(turn, checked)
    turn.store.record_review = recorded
    turn.crashed()
    asked = len(turn.library.asked)
    assert run(turn, checked)["entry"] == "M2" and last(turn)["law_as_of"][0] == ACT
    assert len(turn.library.asked) == asked, "what was read in this work came with its date, so nobody looks at it again"
    goes_on(turn, "And by hand?", rests("By hand too, if it is in writing [P1].", ("P1", "must be in writing")))
    assert run(turn, reader(decision("neutral")))["entry"] == "M4" and last(turn)["law_as_of"] == [ACT]
    assert [one.get("around") for one in turn.library.asked[asked:]] == [1, None], "opened for its reader, and looked at once by NM itself for its date"


def test_19_6_where_the_library_cannot_be_read_the_reply_goes_out_and_says_that_its_date_is_not_known():
    turn = Turn(in_order(asks(SEARCH), hand_in(GOOD)))
    assert run(turn, reader(*passes()))["entry"] == "M2"
    turn.library = type(turn.library)(turn.store, unavailable=True)
    goes_on(turn, "And by hand?", rests("By hand too, if it is in writing [P1].", ("P1", "must be in writing")))
    assert run(turn, reader(decision("neutral")))["entry"] == "M4" and last(turn)["law_as_of"] == [{"named": ["The Leases Act, 1901"]}]


def test_19_11_nothing_of_it_is_in_the_words_of_a_reply_or_in_what_is_sent_to_others():
    instrument = "## Reply\nYour notice of 10 December 2026 is answered within fifteen days. A notice must be in writing [P1]."
    with on("2026-12-14"):
        turn = Turn(in_order(asks(SEARCH), json.dumps(json.loads(handed(UNTIL, last_days=[ANSWER_IT])) | {"reply": UNTIL + " It must be in writing [P1]."})),
                    words=WORDS)
        assert run(turn, reader(*passes()))["entry"] == "M2" and {"days_left", "law_as_of"} <= last(turn).keys()
        sent = turn.store.export_source(account=turn.account, matter=turn.matter, entry="M2")
        assert turn.reply() == UNTIL + " It must be in writing [P1]." and sent["text"].startswith("You have until 25 December 2026 to answer it")
        goes_on(turn, "Draft the answer, please.", asks(SEARCH), proposed(instrument, conflicts="None."))
        assert run(turn, reader(*passes()))["entry"] == "M4" and last(turn)["law_as_of"] == [ACT]
        draft = turn.store.export_source(account=turn.account, matter=turn.matter, entry="M4")
        assert draft["text"] == instrument
        for said in (json.dumps(sent, default=str), json.dumps(draft, default=str), turn.reply()):
            assert not any(one in said for one in ("days left", "in force on 19 October 2026", "days_left", "law_as_of"))


def test_19_13_a_reply_from_before_this_stays_as_it_was(kept):
    with on("2026-12-14"):
        turn = Turn(in_order(asks(SEARCH), handed(UNTIL + " It must be in writing [P1].", last_days=[ANSWER_IT])), words=WORDS)
        assert run(turn, reader(*passes()))["entry"] == "M2"
        now = last(turn)
        kept[0]._database.write(lambda db: db.execute("DELETE FROM beside_entry"))
        assert last(turn) == {name: one for name, one in now.items() if name not in ("days_left", "law_as_of")}


# --------------------------------------------------------------------------------------------------- the counts of NM's own checks ---


@pytest.fixture
def kept(monkeypatch):
    """The stores that a test makes, themselves: their rows can be looked at."""
    made, make = [], standin_store.make

    def keeps(*given, **named):
        made.append(make(*given, **named))
        return made[-1]
    monkeypatch.setattr(standin_store, "make", keeps)
    return made


def figures(itself):
    """How often each check objected, and what became of it."""
    with itself._database.reading() as db:
        return {(one["named"], one["outcome"]): one["times"]
                for one in db.execute("SELECT named,outcome,sum(times) AS times FROM check_figure GROUP BY named,outcome")}


NOT_READ = 'A notice "must be in writing" [P1].'
#: A last day that does not say what it counts from: NM's own count cannot tell whether it is right. Until CR-40 the doubt here was a quotation of which
#: the sentence did not say plainly where it comes from. Code no longer looks at one.
UNCOUNTED = [ANSWER_IT | {"start": None}]
DOUBTED = handed("Answer it in time [M1].", last_days=UNCOUNTED)


def as_handed(one):
    """What the lead hands in, where a test may give its words alone."""
    return one if one.startswith("{") else handed(one)


@pytest.mark.parametrize("handed_in, checked, counted", [
    ((WRONG, GOOD), passes(), {("quotation", "changed"): 1}),
    ((WRONG,) * 3, passes(), {("quotation", "stayed"): 1}),
    ((NOT_READ,) * 3, [LOOK, decision("neutral")], {("label", "found"): 1}),
    ((NOT_READ,) * 3, [decision("neutral")], {("label", "stayed"): 1}),
    ((DOUBTED,), [decision("neutral")], {("count, in doubt", "stayed"): 1}),
    ((DOUBTED, "Answer it in time [M1]."), [decision("neutral", "hold", objections=[FAULT]), decision("neutral")], {("count, in doubt", "changed"): 1}),
    ((handed(NOT_READ, last_days=UNCOUNTED), "Yes, you can [M1]."), [decision("neutral")], {("label", "changed"): 1}),
    (("Yes, you can [M1].",), [decision("neutral")], {})],
    ids=["put right", "stayed", "the reading found it", "nobody found it", "a doubt that the reader passed", "a doubt that the reader held to",
         "a doubt that went before the reader had it", "none"])
def test_19_7_19_8_each_objection_is_counted_once_with_what_became_of_it(kept, handed_in, checked, counted):
    searched = [asks(SEARCH, ("read_exactly", {"judgment": "K. Ramayya vs Sitamma"}))] if WRONG in handed_in else []
    turn = Turn(in_order(*searched, *map(as_handed, handed_in)), words=WORDS)
    assert run(turn, reader(*checked))["entry"] == "M2" and len(turn.model.given) == len(searched) + len(handed_in)
    assert figures(kept[0]) == counted


@pytest.mark.parametrize("day, counted", [("2026-12-25", {}), ("2026-12-26", {("count", "stayed"): 1})])
def test_19_7_nms_own_count_of_a_last_day_is_a_check_of_its_own(kept, day, counted):
    turn = Turn(in_order(*[handed("Answer it before the time runs out [M1].", last_days=[ANSWER_IT | {"day": day}])] * 3), words=WORDS)
    assert run(turn, reader(decision("neutral")))["entry"] == "M2" and figures(kept[0]) == counted


def test_19_7_what_goes_on_the_board_is_counted_by_the_check_that_objected(kept):
    issue = {"name": "The notice", "state": "current", "priority": 1, "standing": "Nobody knows.", "last_days": []}
    wrong = ANSWER_IT | {"period": {"text": "fifty days", "source": "M1", "number": 50, "unit": "day"}}
    turn = Turn(in_order(*[handed("Answer it [M1].", issues=[issue], last_days=[wrong])] * 3), words=WORDS)
    assert run(turn, reader(decision("neutral")))["entry"] == "M2"
    assert figures(kept[0]) == {("issue, in doubt", "stayed"): 1, ("last day", "stayed"): 1, ("count", "stayed"): 1}


@pytest.mark.parametrize("crash", [False, True], ids=["in one run", "after a crash"])
def test_19_7_19_8_an_objection_to_what_the_lead_would_show_or_put_up_while_it_works_is_counted_apart(kept, crash):
    """Nothing is shown there until it is changed, so that the lead changed it shows nothing."""
    entry = {"kind": "fact", "words": "The time to answer.", "quote": {"text": "fifty days", "source": "M1"}, "last_day": None, "instead_of": None}
    late = {"kind": "last day", "words": "Answer it", "quote": FIFTEEN, "last_day": ANSWER_IT | {"day": "2026-12-30"}, "instead_of": None}
    turn = Turn(in_order(shows("The notice of 10 December 2026 falls under section 12, and the 5 January 2027 matters [M1]."),
                         asks(("put_on_board", entry), ("put_on_board", late)), asks(("put_on_board", entry | {"words": "The time that is left."})),
                         handed("Answer it [M1].")), words=WORDS)
    checked, recorded = reader(decision("neutral")), turn.store.record_review
    if crash:
        turn.store.record_review = lambda **_: (_ for _ in ()).throw(KeyboardInterrupt)
        with pytest.raises(KeyboardInterrupt):
            run(turn, checked)
        turn.store.record_review = recorded
        turn.crashed()
    assert run(turn, checked)["entry"] == "M2"
    assert figures(kept[0]) == {("provision", "held back"): 1, ("date", "held back"): 1, ("quotation", "held back"): 1, ("count", "held back"): 1}


@pytest.mark.parametrize("breaks", ["record_review", "issue_checked"])
def test_19_8_a_crash_and_a_run_that_begins_again_count_nothing_twice(kept, breaks):
    turn = Turn(in_order(asks(SEARCH), handed(WRONG), handed(GOOD)), words=WORDS)
    checked, real = reader(*passes()), getattr(turn.store, breaks)
    setattr(turn.store, breaks, lambda **_: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        run(turn, checked)
    assert figures(kept[0]) == {}, "nothing is counted before the reply is there"
    setattr(turn.store, breaks, real)
    turn.crashed()
    assert run(turn, checked)["entry"] == "M2" and figures(kept[0]) == {("quotation", "changed"): 1}
    goes_on(turn, "And by hand?", asks(SEARCH), handed(WRONG), handed(GOOD))
    assert run(turn, reader(*passes()))["entry"] == "M4" and figures(kept[0]) == {("quotation", "changed"): 2}


def test_19_8_what_the_reading_found_stays_found_when_the_lead_changes_the_words_after_it(kept):
    """The reader opened the passage and held the reply for another reason. That the lead then left the passage out does not make the check right."""
    turn = Turn(in_order(*[handed(NOT_READ)] * 3, handed("Put it in writing [M1].")), words=WORDS)
    assert run(turn, reader(LOOK, decision("neutral", "hold", objections=[FAULT]), decision("neutral")))["entry"] == "M2"
    assert figures(kept[0]) == {("label", "found"): 1}


def test_19_8_a_reply_that_is_shown_first_counts_what_was_found_in_it(kept):
    """It names what NM itself said before, which is no evidence of a fact."""
    turn = Turn(in_order(handed("Answer it in time [M1].")), words=WORDS)
    assert run(turn, reader(decision("neutral")))["entry"] == "M2" and figures(kept[0]) == {}
    goes_on(turn, "Which notice?", first(which := "The one of 10 December 2026 [M2].", form="short answer"))
    assert run(turn, reader())["entry"] == "M4" and last(turn)["words"] == which
    assert figures(kept[0]) == {("label, in doubt", "stayed"): 1}


def test_19_9_19_12_the_figures_stay_when_a_matter_goes_and_hold_no_word_of_it(kept_by, monkeypatch):
    """What is kept is a day, the name of a check, what became of it and a number: no account, no matter, and none of the words."""
    monkeypatch.setattr(kept_by.itself, "_registry", lambda: {"epoch": 1, "faults": []})

    def rows(table):
        with kept_by.itself._database.reading() as db:
            return [dict(one) for one in db.execute(f"SELECT * FROM {table}")]
    engine = _engine(kept_by.store, Scripted(in_order(*[handed(UNTIL, last_days=[ANSWER_IT])] * 3)), reader(decision("neutral")))
    with on("2026-12-14"):
        assert engine.run_turn(account=kept_by.owner, matter=kept_by.matter, turn=kept_by.turn, hold=kept_by.hold)["entry"] == "M2"
        [beside] = rows("beside_entry")
        assert b"Answer the notice" not in bytes(beside["item"]), "what stands below the reply is locked, as the reply is"
        assert rows("check_figure") == [{"day": "2026-12-14", "named": "last day", "outcome": "stayed", "times": 1}]
        assert kept_by.store.delete_confirm(**_prepare(kept_by.store, kept_by.key, kept_by.owner, kept_by.matter))["phase"] == "accepted"
        assert not rows("beside_entry") and figures(kept_by.itself) == {("last day", "stayed"): 1}


def the_owner(case):
    """What the owner of NM shows whenever the console asks for something: that it is them, and the page they have open."""
    owner = case.accounts.enter("google", "google-second-advocate", "second.advocate@example.com", confirmed=True, issuer=ISSUERS["google"])
    register(case.accounts, owner)
    case.accounts.designate_owner("second.advocate@example.com", "google")
    private, context, document = case.accounts.private, "a" * 32, "b" * 32
    private.register(context, document, owner)
    private.mode(context, document, owner, "profile")
    return {"proof": case.accounts.owner_proof(owner), "owner_view": private.owner_view(private.member(context, document, owner))}


def works_on(case, handed_in, checked):
    """A matter of its own, in which the lead hands this in and the independent reader answers so."""
    sent = case.store.send(account=case.account, matter="new", words=WORDS, expected_revision=0, request=identifiers.new("request"))
    hold = case.store.claim(account=case.account, turn=sent["turn"], worker=identifiers.new("job"), seconds=120)["hold"]
    engine = _engine(case.store, Scripted(in_order(*map(as_handed, handed_in))), reader(*checked))
    assert engine.run_turn(account=case.account, matter=sent["matter"], turn=sent["turn"], hold=hold)["entry"] == "M2"


def test_19_7_19_12_the_owner_alone_is_given_the_figures_of_all_matters_together(tmp_path):
    with _exercise(tmp_path) as case:
        proven = the_owner(case)
        assert case.store.check_figures(**proven) == {"figures": []}
        for handed_in in ([DOUBTED], [NOT_READ] * 3, [DOUBTED]):
            works_on(case, handed_in, [decision("neutral")])
            # What was counted so far is of an earlier day now.
            case.kept._database.write(lambda db: db.execute("UPDATE check_figure SET day='2026-12-14' WHERE named='count, in doubt' AND NOT EXISTS ("
                                                            "SELECT 1 FROM check_figure WHERE day='2026-12-14')"))
        assert case.store.check_figures(**proven) == {"since": "2026-12-14", "figures": [
            {"check": "label", "certain": True, "outcome": "stayed", "times": 1}, {"check": "count", "certain": False, "outcome": "stayed", "times": 2}]}
        for wrong in (proven | {"proof": "a" * 64}, proven | {"owner_view": "b" * 64}):
            with pytest.raises(Failure):
                case.store.check_figures(**wrong)


def test_19_7_each_check_that_can_object_has_its_name_on_the_owners_page():
    named = Path("nm/web_page/files/owner.js").read_text(encoding="utf-8").partition("const OWN_CHECKS = {")[2].partition("};")[0]
    assert re.findall(r'^ *"([a-z ]+)": "[A-Z]', named, re.MULTILINE) == list(CHECKS)


def test_19_12_a_store_that_knows_no_owner_gives_the_figures_to_nobody():
    turn = Turn(in_order(DOUBTED), words=WORDS)
    with pytest.raises(Failure, match="access.not_yours"):
        turn.store.check_figures(proof="a" * 64, owner_view="b" * 64)


# ------------------------------------------------------------------------------------------------------------------- on the page ---


def written(day):
    """A day as an advocate writes it."""
    return f"{day.day} {day:%B %Y}"


@pytest.mark.browser
@pytest.mark.parametrize("width, height, at, minutes", [(1280, 900, "00:10", 24 * 60), (390, 844, "23:50", 20)])
def test_19_1_to_19_6_a_reply_keeps_its_count_and_the_boards_goes_on_with_indias_day(tmp_path, monkeypatch, width, height, at, minutes):
    """The device's own clock is years behind, and at ten past midnight in India it is still the day before elsewhere. Neither moves the count."""
    today = clock.today() + timedelta(days=1)
    came, given = today - timedelta(days=4), {"one day": "Object to it", "three days": "Ask for the papers", "four days": "Pay the rent",
                                              "five days": "Hand over the keys", "fifteen days": "Answer the notice"}
    days = dict(zip(given, [came + timedelta(days=number) for number in (1, 3, 4, 5, 15)], strict=True))
    said = f"The notice came on {written(came)}. It gives one day to object, three days, four days, five days and fifteen days for the rest. What is due when?"
    due = [{"day": days[period].isoformat(), "start": {"text": written(came), "source": "M1", "date": came.isoformat()},
            "period": {"text": period, "source": "M1", "number": (days[period] - came).days, "unit": "day"}, "purpose": purpose} for period, purpose in given.items()]
    below = [f"{written(days[period])} · {purpose} · {was}" for (period, purpose), was in zip(given.items(), (
        "passed 3 days before", "passed the day before", "the last day itself", "1 day left", "11 days left"), strict=True)]
    with on(today, at), _exercise(tmp_path) as case:
        lead = in_order(asks(SEARCH), handed("Pay today [M1]. What you answer must be in writing [P1].", last_days=due), hand_in("You are welcome."))
        runner = Runner(case.store, _engine(case.store, Scripted(lead), reader(*passes(), decision("neutral"))), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            page.clock.install(time=datetime(2020, 2, 28, 9))
            page.reload()
            count, added = page.locator(".board-last-days .days-left"), page.locator("#entry-2 .added")

            def stands_below():
                expect(added.locator("p")).to_have_text([f"Days left on {written(today)}, the day of this reply:", "Date of the law's text in NM's library:"])
                expect(added.locator("ul").first.locator("li")).to_have_text(below)
                expect(added.locator("ul").last.locator("li")).to_have_text(["The Leases Act, 1901: in force on 19 October 2026"])
            _type(page, said)
            expect(page.locator(".yours .words")).to_have_count(1)
            runner.next_work().do()
            stands_below()
            assert _parts(page, 2) == ["whose", "reply", "added"], "it is no part of the reply's own words"
            _screenshot(page, f"cr19-below-a-reply-{width}")
            _type(page, "Thank you.")
            expect(page.locator(".yours .words")).to_have_count(2)
            runner.next_work().do()
            expect(page.locator("#entry-4 .reply")).to_have_text("You are welcome.")
            assert _parts(page, 4) == ["whose", "reply"], "19.10: this one rests on no law and gives no last day"
            open_board(page)
            expect(count).to_have_text(["Passed 3 days ago", "Passed yesterday", "Today is the last day", "1 day left", "11 days left"])
            assert page.evaluate(TINTED) == [] and page.evaluate(LINED) == []
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "nothing runs off the page"
            _screenshot(page, f"cr19-board-{width}")
            # The page stays open, and the day goes on.
            next_day = ["Passed 4 days ago", "Passed 2 days ago", "Passed yesterday", "Today is the last day", "10 days left"]
            page.clock.fast_forward(minutes * 60 * 1000)
            expect(count).to_have_text(next_day)
            _screenshot(page, f"cr19-board-next-day-{width}")
            stands_below()
            matter = page.url
            with on(today + timedelta(days=1), "09:00"):
                page.reload()
                page.get_by_role("link", name="Continue with Google").click()   # NM signs an advocate out overnight
                page.get_by_role("link", name="first.advocate@example.com").click()
                expect(page.get_by_label("Write to NM")).to_be_visible()
                page.goto(matter)
                expect(count).to_have_text(next_day)
                stands_below()
                close_board(page)
            assert not errors
            context.close()


@pytest.mark.browser
def test_19_3_19_14_a_last_day_put_up_at_work_is_counted_too_and_a_day_that_is_none_does_not_come_on_the_board(tmp_path, monkeypatch):
    today = clock.today() + timedelta(days=1)
    came = {"text": written(today), "source": "M1", "date": today.isoformat()}
    put = asks(("put_on_board", {"kind": "last day", "words": "Answer the notice", "quote": FIFTEEN, "instead_of": None, "last_day": {
        "day": (today + timedelta(days=15)).isoformat(), "start": came, "period": PERIOD, "purpose": "Answer the notice"}}))
    none = {"day": f"{today.year + 1}-02-31", "start": came, "period": PERIOD, "purpose": "Pay the rent"}
    with on(today), _exercise(tmp_path) as case:
        # A day that is none is sent back to the lead (CR-40).
        lead = Scripted(in_order(put, handed("Answer it in time [M1].", last_days=[none]), handed("Answer it in time [M1].")))
        runner = Runner(case.store, _engine(case.store, lead, reader(decision("neutral"))), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            _type(page, f"The notice came on {written(today)} and gives us fifteen days. What is the last day to answer it?")
            expect(page.locator(".yours .words")).to_have_count(1)
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("Answer it in time")
            expect(page.locator(".board-last-days li")).to_have_count(0)
            expect(page.locator(".days-left")).to_have_text(["15 days left"])
            expect(page.locator(".board-step", has=page.locator(".days-left"))).to_contain_text("Answer the notice")
            assert "added" not in _parts(page, 2) and not errors
            context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])
def test_19_7_19_12_the_figures_have_a_page_in_the_owners_console_and_nobody_else_can_open_it(tmp_path, monkeypatch, width, height):
    with _exercise(tmp_path) as case:
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = browser_page(browser, address, "second", width, height)
            case.accounts.designate_owner("second.advocate@example.com", "google")
            page.reload()

            def figures_shown():
                page.get_by_role("button", name="NM's own checks").click()
                return page.locator("#owner-checks")
            page.get_by_role("button", name="Owner console").click()
            expect(figures_shown()).to_contain_text("No check has objected yet.")
            works_on(case, [DOUBTED], [decision("neutral")])
            works_on(case, [NOT_READ] * 3, [LOOK, decision("neutral")])
            works_on(case, [NOT_READ] * 3, [decision("neutral")])
            works_on(case, [DOUBTED, "Answer it in time [M1]."], [decision("neutral", "hold", objections=[FAULT]), decision("neutral")])
            shown = figures_shown()
            expect(shown.locator("tbody tr")).to_have_count(2)
            assert [one.locator("th, td").all_inner_texts() for one in shown.locator("tbody tr").all()] == [
                ["A source that NM names and was not given", "Certain", "2", "0", "1", "1", "0"],
                ["NM's own count of a last day", "In doubt", "2", "1", "0", "1", "0"]]
            assert [" ".join(one.split()) for one in shown.locator("thead th").all_inner_texts()] == [
                "Check", "Code was", "Objected", "Taken to be right NM then changed the point", "Known to be wrong the reading found its place",
                "Not known the point stayed as it was", "Not known not shown until it was changed"]
            expect(shown).to_contain_text(f"How often each check objected since {clock.today().day} ")
            expect(shown).to_contain_text("Never objected so far: Words in quotation marks that are not where NM says they are; The line that a point rests on, not in "
                                          "the source that NM names for it; NM's own translation, used without saying so; ")
            expect(shown).not_to_contain_text("Answer it in time")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "the table slides in a box of its own"
            _screenshot(page, f"cr19-owner-{width}")
            page.get_by_role("button", name="Back to your work").click()
            expect(page.locator("#owner-panel")).to_be_hidden()
            expect(page.locator("#owner-checks")).to_be_empty()
            assert not errors
            other, stranger, _, _ = browser_page(browser, address, "first", width, height)
            expect(stranger.get_by_role("button", name="Owner console")).to_have_count(0)
            assert "Never objected" not in stranger.content() and stranger.evaluate(ASKS_FOR_IT, browser_private_headers(stranger)) == 404
            other.close()
            context.close()


#: What the page of somebody who is not the owner gets when it asks for the figures by their address.
ASKS_FOR_IT = "async headers => (await fetch('/api/owner/panel/checks', {headers})).status"
