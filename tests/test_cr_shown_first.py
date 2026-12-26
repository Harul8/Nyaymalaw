"""CR-17: what a reply says decides whether it waits for its independent reading (docs/01_requirements.md, FR-25), in the test copy, with scripted
models. The numbers are those of the expectations in docs/step-3/report.md. Every person, place, paper and amount is invented."""
import json
import secrets
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from types import SimpleNamespace

import pytest
from playwright.sync_api import expect, sync_playwright

from nm import installation, matter_store, worker
from nm.front_door.accounts import Accounts
from nm.front_door.allowance import EARNING
from nm.matter_store.shape import ISSUE_ACCOUNT_SHAPE, NAME, PAPER_LIST_TABLES, SHAPE, SHOWN_FIRST_TABLES
from nm.matter_store.store import MatterStore
from nm.shared import database, identifiers, locking
from nm.shared.protected_position import Positions
from nm.turn_runner.runner import Runner
from nm.shared.failures import Failure
from nm.web_page.public import INVENTED_DEMONSTRATION
from standins.gateway import Scripted, asks, in_order
from standins.library import LibraryStandIn
from tests.engine.test_lead import Turn
from tests.registered import register
from tests.test_cr_full_work import (ENDED, MONTHS, SAID, UNDERSTOOD, WHEN, _unit, ask_now, follow, full, given, held, issue, kept_by, part, passes, reader, said, shows,
                                     told, unreviewed)
from tests.test_cr_full_work_reviewed import steps, the_file
from tests.test_cr_page import _served_live
from tests.test_s2_invariants import _screenshot
from tests.test_s3_invariants import _browser, _type
from tests.test_s35_intake import _exercise
from tests.test_s18_p5_core import _prepare
from tests.test_s11_review import FAULT, OPEN, SEARCH, TO_ADD, _board, _engine, _run, decision

__all__ = ["kept_by"]
ASKED = ("We act for Mrs. Sarvani Kolluri. She let Shop No. 7, Koti, to Mr. Devendra Pulla on 1 April 2023 at Rs. 18,000 a month. On 4 November 2026 "
         "she asked him for the rent that was due, and on 14 November 2026 she wrote to him to leave the shop. Give me the dates in order.")
#: A list with a wrong date in it. Both days are in the message, so that code cannot tell: the reader has to.
LIST = "1 April 2023: the shop was let [M1].\n\n4 November 2026: she wrote to him to leave the shop [M1]."
WRONG_DATE = {"weight": "must fix", "about": "The date of the letter", "wrong": "She wrote to him to leave on 14 November 2026 [M1], and not on 4 November."}
RIGHT = "In the dates that you have from me [M2], the letter telling him to leave is of 14 November 2026 and not of 4 November [M1]."


def first(words=LIST, form="chronology", **more):
    """What the lead hands in, saying that it holds no law, no last day and no advice."""
    return json.dumps({"reply": words, "form": form, "name": None, "kind": "specific request", "holds": []} | more)


def waiting(turn):
    """The matter's turns that wait in line, but for the one in hand."""
    return [one["turn"] for one in turn.store.waiting()["turns"] if one["matter"] == turn.matter and one["turn"] != turn.turn]


def readings(checked):
    """How often the reader has begun, and that nothing was asked of it twice."""
    assert max(checked.calls.values(), default=1) == 1
    return sum(not call["rounds"] for call in checked.given)


class Reading:
    """The later reading of what was shown first, as the runner takes it up: what its reader says, and what the lead then says."""

    def __init__(self, turn, checked=(), lead=(), which=0):
        self.of, self.turn = turn, waiting(turn)[which]
        self.checked, self.lead = reader(*checked), Scripted(steps(*lead))
        self.claim()

    def claim(self):
        self.hold = self.of.store.claim(account=self.of.account, turn=self.turn, worker=identifiers.new("job"), seconds=120)["hold"]

    def run(self):
        return _engine(self.of.store, self.lead, self.checked).run_turn(account=self.of.account, matter=self.of.matter, turn=self.turn, hold=self.hold)

    def crashed(self):
        self.of.store.set(account=self.of.account, turn=self.turn, hold=self.hold, state="waiting")
        self.claim()


def shown_first(words=LIST, asked=ASKED, *before, **more):
    """A turn that has shown the advocate something that no one has read yet."""
    turn = Turn(in_order(*before, first(words, **more)), words=asked)
    checked = reader()
    assert _run(turn, checked)["saved"] == "yes" and not checked.given
    return turn


def last(turn):
    return turn.page()["entries"][-1]


def status(turn):
    """What the open page is told of its matter."""
    browser = secrets.token_hex(32)
    view = turn.store.view_open(account=turn.account, matter=turn.matter, browser=browser, operation=identifiers.new("request"))["view"]
    return turn.store.status_in_view(account=turn.account, matter=turn.matter, browser=browser, view=view)


# ----------------------------------------------------------------------------------------------- which replies wait, and which do not ---


@pytest.mark.parametrize("form", ["short answer", "chronology", "question"])
def test_17_2_17_10_what_holds_no_law_no_last_day_and_no_advice_is_shown_at_once_and_loses_its_mark_with_its_reading(form):
    turn = shown_first(form=form)
    assert said(turn)[1:] == [("M2", "question" if form == "question" else "reply", LIST)] and unreviewed(turn) == [2]
    assert status(turn)["reading_later"] and "legal" in status(turn)
    later = Reading(turn, [decision("neutral")])
    assert unreviewed(turn) == [2], "that it is being read takes no mark from it"
    assert later.run()["saved"] == "yes" and not later.lead.given
    assert unreviewed(turn) == [] and not waiting(turn) and len(said(turn)) == 2, "nothing was wrong, so nothing more is said"


@pytest.mark.parametrize("holds", [None, ["law"], ["a time limit"], ["advice"], ["law", "a time limit", "advice"]])
def test_17_1_what_holds_law_a_last_day_or_advice_waits_and_so_does_what_says_nothing_of_it(holds):
    turn = Turn(in_order(first(holds=holds)), words=ASKED)
    checked = reader(SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M2" and len(checked.given) == 3
    assert unreviewed(turn) == [] and not waiting(turn)


DAYS = dict(source="M1", text="fifteen days", number=15, unit="day")
RULE = dict(source="M1", text="fifteen days")
COUNT = asks(("calculate_window", dict(trigger=dict(source="M1", text="14 November 2026", date="2026-11-14"), last=DAYS, rule=RULE, include_trigger="no", excluded=[],
                                       shift="no", closed=[])))


@pytest.mark.parametrize("words, before", [
    ("The notice must be in writing [P1].", SEARCH), ("The court takes an email for one [J1.17].", SEARCH),
    ("Fifteen days from it is 29 November 2026 [C1].", COUNT)])
def test_17_3_what_cites_more_than_messages_and_papers_waits_whatever_the_lead_calls_it(words, before):
    turn = Turn(in_order(before, first(words, form="short answer")), words=ASKED + " He has fifteen days.")
    checked = reader(SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M2" and len(checked.given) == 3 and not waiting(turn), told(turn)


def test_17_3_what_cites_an_issue_on_the_board_waits_whatever_the_lead_calls_it():
    turn = Turn(in_order(first(projection={"issues": [issue(ENDED)]})), words=ASKED)
    assert _run(turn, reader(*passes()))["entry"] == "M2" and len(_board(turn)["issues"]) == 1
    follow(turn, "Which one comes first?", first("The first is whether the lease has ended [X1].", form="short answer"))
    checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M4" and checked.given and not waiting(turn), told(turn)
    follow(turn, "And in the messages?", first("The letter of 14 November 2026 [M1].", form="short answer"))
    assert _run(turn, reader())["entry"] == "M6" and len(waiting(turn)) == 1, "what cites a message alone does not wait"


@pytest.mark.parametrize("words", ["It goes by section 106 of the Act.", "Article 67 is the one to look at.", "He got it on 16 November 2026 [M1].", "Rule 5A says so."])
def test_17_4_code_reads_no_provision_and_no_date_out_of_it_and_the_reading_that_follows_has_it(words):
    """Step 3 had code look for a provision or a date in these sentences, and one that nobody had written waited. CR-40 (the owner, 25 December
    2026) took that out of code: the lead says what its reply holds, the mark stands, and the reader comes to it afterwards."""
    turn = shown_first(words, form="short answer")
    later = Reading(turn, [decision("neutral")])
    assert later.run()["saved"] == "yes" and words in given(later.checked, 1) and unreviewed(turn) == []


SAID_SO = {"source": "M1", "text": "on 14 November 2026 she wrote to him to leave the shop"}
NOT_SAID = {"source": "M1", "text": "on 16 November 2026 he got it"}


def test_17_4_what_is_shown_first_rests_on_lines_that_are_there_and_one_that_is_not_is_put_right_before():
    wrong, right = first("He got it on 16 November 2026 [M1].", lines=[NOT_SAID]), first("She wrote to him on 14 November 2026 [M1].", lines=[SAID_SO])
    turn = Turn(in_order(wrong, right), words=ASKED)
    assert _run(turn, reader())["entry"] == "M2" and last(turn)["words"] == json.loads(right)["reply"] and unreviewed(turn) == [2]
    assert f"The line from [M1]: “{NOT_SAID['text']}”" in told(turn) and "not in M1, nor in anything else" in told(turn)
    turn, checked = Turn(in_order(*[wrong] * 3), words=ASKED), reader(*passes())
    assert _run(turn, checked)["entry"] == "M2" and checked.given and not waiting(turn), "one that stays waits for its reading"
    assert NOT_SAID["text"] in last(turn)["objections"]["checks"][0]["wrong"]


def test_17_4_a_source_without_a_line_is_asked_for_once_and_then_the_reply_waits_for_its_reading():
    turn = Turn(in_order(first(lines=None), first(lines=[SAID_SO])), words=ASKED)
    assert _run(turn, reader())["entry"] == "M2" and unreviewed(turn) == [2] and "You gave no line for [M1]." in told(turn)
    turn, checked = Turn(in_order(*[first(lines=None)] * 2), words=ASKED), reader(*passes())
    assert _run(turn, checked)["entry"] == "M2" and "gave no line of it" in given(checked, 1) and not waiting(turn), "code could not look whether it is there"


BY = {"day": "2026-11-29", "purpose": "Leave the shop", "start": {"text": "14 November 2026", "source": "M1", "date": "2026-11-14"}, "period": DAYS}


@pytest.mark.parametrize("board, waits", [
    ({"issues": [issue(ENDED)]}, True),
    ({"last_days": [BY]}, True), ({"urgent": "He may sell the stock [M1].", "next": "Write to him."}, True),
    ({"stage": "She has written to him [M1].", "next": "Ask when he got it.", "missing": "The letter itself."}, False), (None, False)])
def test_17_5_what_changes_an_issue_a_last_day_or_the_urgent_line_waits(board, waits):
    turn = Turn(in_order(first(projection=board)), words=ASKED + " He had fifteen days, until 29 November 2026.")
    checked = reader(*(passes() if waits else []))
    assert _run(turn, checked)["entry"] == "M2" and bool(checked.given) == waits and len(waiting(turn)) == (0 if waits else 1)


def test_17_5_leaving_the_urgent_line_out_so_that_it_would_go_waits_and_saying_it_again_does_not():
    urgent = {"stage": "She has written to him [M1].", "urgent": "He may sell the stock [M1].", "next": "Ask him.", "last_days": [BY]}
    turn = Turn(in_order(first(projection=urgent)), words=ASKED + " He had fifteen days, until 29 November 2026.")
    assert _run(turn, reader(*passes()))["entry"] == "M2" and _board(turn)["situation"]["urgent"] == urgent["urgent"]
    follow(turn, "The same again, please.", first(projection=urgent))
    assert _run(turn, reader())["entry"] == "M4" and len(waiting(turn)) == 1, "the urgent line and the last day stay as they are"
    follow(turn, "And once more.", first(projection={name: one for name, one in urgent.items() if name != "urgent"}))
    checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M6" and checked.given and len(waiting(turn)) == 1


@pytest.mark.parametrize("handed", [
    lambda: first(form="full advice"), lambda: first(form="brief"), lambda: first(form="hearing note"), lambda: first(form="draft examination"),
    lambda: first(cannot_wait="Go today."), lambda: first('He "has never paid her a single rupee of it" [M1].')])
def test_17_6_what_is_always_read_first_waits_and_so_does_what_code_is_certain_is_wrong(handed):
    turn = Turn(in_order(*[handed()] * 3), words=ASKED)
    checked = reader(SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M2" and checked.given and not waiting(turn)


def test_17_6_a_last_day_that_nms_own_count_does_not_come_to_waits_though_the_board_has_it_already():
    wrong = BY | {"day": "2026-11-30"}
    turn = Turn(in_order(*[first(form="short answer", projection={"last_days": [wrong]})] * 3), words=ASKED + " He had fifteen days, until 30 November 2026.")
    assert _run(turn, reader(*passes()))["entry"] == "M2" and last(turn)["objections"]["checks"]
    follow(turn, "Say it once more.", *[first(form="short answer", projection={"last_days": [wrong]})] * 3)
    checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M4" and checked.given and last(turn)["objections"]["checks"] and not waiting(turn)


def test_17_6_what_says_that_earlier_work_of_nms_has_changed_waits():
    changed = {"entry": "M2", "state": "changed", "reason": "He has paid since [M3].", "action": "Take that off what he owes.", "priority": 1}
    turn = Turn(in_order(first(form="short answer", holds=["advice"])), words=ASKED)
    assert _run(turn, reader(decision("neutral")))["entry"] == "M2"
    follow(turn, "He has paid since.", *[first("He has paid since [M3].", form="short answer", projection={"comparison": [changed]})] * 3)
    checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M4" and checked.given and not waiting(turn), told(turn)


def test_17_6_a_part_of_work_that_comes_in_parts_and_its_end_wait():
    parts = [json.dumps(json.loads(one) | {"holds": []}) for one in (part(), full("That is the whole of it [M1]."))]
    turn, checked = Turn(in_order(*parts), words=SAID), reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M3" and len(checked.given) == 6 and not waiting(turn) and unreviewed(turn) == []


# -------------------------------------------------------------------------------------------------------- a question that comes with more ---


def test_17_7_a_question_that_comes_with_advice_is_shown_while_the_advice_waits():
    """FR-25's own test: hold up the reading of advice that comes with a question, and the question is shown meanwhile."""
    seen = []

    def looks(call):
        seen.append((said(turn), unreviewed(turn)))
        return SEARCH
    turn = Turn(in_order(first("The notice was good [M1].", form="short answer", holds=["advice"], questions=[WHEN, MONTHS])), words=SAID)
    checked = Scripted(steps(looks, OPEN, decision("full")), identity="stand-in-review")
    assert _run(turn, checked)["entry"] == "M4"
    asked = [("M2", "question", f"{WHEN['question']}\n\n{WHEN['why']}"), ("M3", "question", f"{MONTHS['question']}\n\n{MONTHS['why']}")]
    assert seen == [([("M1", "message", SAID), *asked], [2, 3])], "both questions stand by themselves before the reading begins"
    assert said(turn)[1:] == [*asked, ("M4", "reply", "The notice was good [M1].")] and unreviewed(turn) == []
    assert all(one["question"] in given(checked, 1) for one in (WHEN, MONTHS)), "the reading has them before it, with the advice"


def test_17_7_a_question_beside_a_reply_that_is_shown_first_stands_by_itself_too_and_is_read_with_it():
    turn = shown_first(questions=[WHEN])
    assert [whose for _, whose, _ in said(turn)] == ["message", "reply", "question"] and unreviewed(turn) == [2, 3]
    later = Reading(turn, [decision("neutral")])
    assert later.run()["saved"] == "yes" and WHEN["question"] in given(later.checked, 1) and unreviewed(turn) == []


@pytest.mark.parametrize("asked, times", [({"question": "Did he get the fifteen days that the law asks for [P1]?", "why": "It ends the tenancy [M1]."}, 1),
                                          ({"question": 'Is it so that he "got the letter that same day" [M1]?', "why": "The month runs from then."}, 3)])
def test_17_7_a_question_that_cites_law_or_is_wrong_for_certain_waits_with_the_reply(asked, times):
    turn = Turn(in_order(SEARCH, *[first("The notice was good [M1].", form="short answer", holds=["advice"], questions=[asked])] * times), words=SAID)
    checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M2" and asked["question"] in given(checked, 1), told(turn)
    assert said(turn)[1:] == [("M2", "reply", f"The notice was good [M1].\n\n{asked['question']}\n\n{asked['why']}")]


def test_17_7_a_section_or_a_day_that_a_question_names_without_a_source_does_not_hold_it_back():
    """Step 3 had code read both out of the question, and it waited with the reply. That went with CR-40. The reader has it with the advice."""
    asked = {"question": "Did he get the time that section 106 asks for, until 29 November 2026?", "why": "It ends the tenancy [M1]."}
    turn = Turn(in_order(first("The notice was good [M1].", form="short answer", holds=["advice"], questions=[asked])), words=SAID)
    checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M3" and [whose for _, whose, _ in said(turn)] == ["message", "question", "reply"]
    assert asked["question"] in given(checked, 1)


def test_17_7_a_question_handed_in_with_law_in_it_goes_back_once_to_be_put_by_itself():
    whole = first("On what date did he get it? The law asks for time to leave.", form="question", holds=["law"])
    apart = first("The law asks for time to leave.", form="short answer", holds=["law"], questions=[WHEN])
    turn = Turn(in_order(whole, apart), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M3" and [whose for _, whose, _ in said(turn)] == ["message", "question", "reply"]
    assert "A question reaches the advocate at once" in told(turn)
    turn = Turn(in_order(whole, whole), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2" and [whose for _, whose, _ in said(turn)] == ["message", "question"], "it is told that once"


# ----------------------------------------------------------------------------------------------------------- the reading that follows it ---


def test_17_8_the_later_reading_is_for_the_messages_that_nm_had_then_and_has_the_reply_once():
    turn = shown_first()
    turn.write("He has now sent back the keys. The letter was of 20 November.")
    later = Reading(turn, [decision("neutral")], which=1) if waiting(turn)[0] == turn.turn else Reading(turn, [decision("neutral")])
    assert later.turn != turn.turn and later.run()["saved"] == "yes"
    had = given(later.checked, 1)
    assert ASKED in had and "sent back the keys" not in had and had.count(LIST) == 1
    assert "The advocate already has this response." in had and len(later.checked.given) == 1, "there is nothing earlier to compare it with"
    assert unreviewed(turn) == [], "it was read, though the advocate has written since"


def test_17_9_the_next_message_is_taken_up_beside_the_reading_and_the_reading_goes_on():
    turn = shown_first()
    seen, later = [], None

    def writes_meanwhile(call):
        turn.turn = turn.write("When did he last pay?")["turn"]
        turn.claim()
        turn.model._script = in_order(first("You have not said [M3].", form="short answer"))
        seen.append(_run(turn, reader())["entry"])
        return decision("neutral")
    later = Reading(turn)
    later.checked = Scripted(steps(writes_meanwhile), identity="stand-in-review")
    assert later.run()["saved"] == "yes" and seen == ["M4"], "the answer to it is there before the reading of the first is over"
    assert unreviewed(turn) == [4] and len(waiting(turn)) == 1
    assert Reading(turn, [decision("neutral")]).run()["saved"] == "yes" and unreviewed(turn) == []


def test_17_12_what_was_wrong_is_put_right_in_a_message_of_its_own_and_the_fault_stands_below_the_first():
    turn = shown_first()
    later = Reading(turn, [decision("neutral", "hold", objections=[WRONG_DATE]), decision("neutral")], [first(RIGHT, form="short answer")])
    assert later.run() == {"saved": "yes"}
    assert said(turn)[2:] == [("M3", "reply", RIGHT)]
    entries = {one["label"]: one for one in turn.page()["entries"]}
    assert entries["M2"]["objections"] == {"points": [WRONG_DATE]}, "it was not held back for it"
    assert WRONG_DATE["wrong"] in "\n".join(later.lead.given[0]["material"])
    assert unreviewed(turn) == [] and not waiting(turn), "the message of its own was shown first and then read too"


@pytest.mark.parametrize("holds", [[], ["a time limit"]])
def test_17_13_the_message_of_its_own_waits_for_a_reading_only_where_it_states_law_a_last_day_or_advice(holds):
    turn, seen = shown_first(), []

    def looks(call):
        seen.append((len(said(turn)), unreviewed(turn)))
        return decision("neutral")
    later = Reading(turn, lead=[first(RIGHT, form="short answer", holds=holds)])
    later.checked = Scripted(steps(decision("neutral", "hold", objections=[WRONG_DATE]), looks, looks), identity="stand-in-review")
    assert later.run()["saved"] == "yes" and readings(later.checked) == 2
    assert seen[0] == ((2, []) if holds else (3, [3])), "shown before its reading only where it holds none of them"
    assert said(turn)[-1][2] == RIGHT and unreviewed(turn) == []


def test_17_12_17_13_an_urgent_date_that_a_list_leaves_out_comes_in_a_message_of_its_own_once_that_has_been_read():
    """FR-25's own test: leave an urgent date out of a list, and NM says so in a message of its own. That one works out a last day, so it waits."""
    asked, seen = ASKED + " He had fifteen days to leave.", []
    turn = shown_first(LIST.replace("4 November 2026: she wrote to him to leave the shop", "14 November 2026: she wrote to him to leave the shop"), asked)
    left_out = {"weight": "must fix", "about": "What cannot wait", "wrong": "His fifteen days to leave run out on 29 November 2026, and the list does not say so."}
    urgent = "In the dates that you have from me [M2], this was missing: his fifteen days from the letter of 14 November 2026 run out on 29 November 2026 [M1]."

    def looks(call):
        seen.append(said(turn))
        return SEARCH
    later = Reading(turn, lead=[first(urgent, form="short answer", holds=["a time limit"])])
    later.checked = Scripted(steps(decision("neutral", "hold", objections=[left_out]), looks, OPEN, decision("full"), decision("full")), identity="stand-in-review")
    assert later.run()["saved"] == "yes" and len(seen[0]) == 2, "nobody sees the last day before it has been read"
    assert said(turn)[-1] == ("M3", "reply", urgent) and unreviewed(turn) == [] and left_out in turn.page()["entries"][1]["objections"]["points"]


def test_17_14_17_25_what_the_reading_would_only_add_stands_below_the_message_and_nothing_more_is_said():
    turn = shown_first()
    later = Reading(turn, [decision("neutral", objections=[TO_ADD])])
    assert later.run()["saved"] == "yes" and not later.lead.given and len(said(turn)) == 2
    assert last(turn)["objections"]["points"] == [TO_ADD] and not last(turn)["objections"].get("open") and unreviewed(turn) == []


def test_17_24_a_passage_is_read_three_times_at_most_and_then_stands_with_what_is_open():
    turn = shown_first()
    objects = decision("neutral", "hold", objections=[WRONG_DATE])
    later = Reading(turn, [objects] * 3, [first(f"{RIGHT} ({at})", form="short answer") for at in (1, 2)])
    assert later.run()["saved"] == "yes" and readings(later.checked) == 3 and len(later.lead.given) == 2
    assert [one["objections"]["points"] for one in turn.page()["entries"][1:]] == [[WRONG_DATE]] * 3 and unreviewed(turn) == [] and not waiting(turn)


def test_17_24_a_message_of_its_own_that_waits_counts_the_reading_of_what_it_puts_right():
    turn = shown_first()
    waits = [first(f"{RIGHT} ({at})", form="short answer", holds=["law"]) for at in (1, 2)]
    later = Reading(turn, [decision("neutral", "hold", objections=[WRONG_DATE]), decision("neutral", "hold", objections=[FAULT]),
                           decision("neutral", "hold", objections=[FAULT])], waits)
    assert later.run()["saved"] == "yes" and readings(later.checked) == 3 and len(later.lead.given) == 2
    assert said(turn)[-1][2] == f"{RIGHT} (2)" and len(said(turn)) == 3 and last(turn)["objections"] == {"points": [FAULT]}


def test_17_15_what_was_shown_at_work_towards_it_keeps_its_mark_until_the_reading_that_has_it_too():
    turn = shown_first(LIST, SAID + " " + ASKED, shows(UNDERSTOOD, WHEN))
    assert [label for label, _, _ in said(turn)] == ["M1", "M2", "M3", "M4"] and unreviewed(turn) == [2, 3, 4]
    later = Reading(turn, [decision("neutral")])
    assert later.run()["saved"] == "yes" and UNDERSTOOD in given(later.checked, 1) and unreviewed(turn) == []


def test_17_11_17_17_the_mark_stays_through_stop_and_continue_and_nothing_is_read_or_paid_twice():
    turn = shown_first()
    later = Reading(turn)

    def is_stopped(call):
        turn.store.stop(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
        return SEARCH
    later.checked = Scripted(steps(is_stopped), identity="stand-in-review")
    later.run()
    assert turn.page()["turn"] == "stopped" and unreviewed(turn) == [2] and len(said(turn)) == 2
    turn.store.continue_(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
    assert waiting(turn) == [later.turn] and unreviewed(turn) == [2]
    later.claim()
    later.checked = reader(decision("neutral"))
    assert later.run()["saved"] == "yes" and len(later.checked.given) == 1 and later.checked.given[0]["rounds"], "it went on after the search that it had made"
    assert unreviewed(turn) == [] and not waiting(turn)


def test_17_17_stop_stops_the_reading_with_the_work_in_hand_and_continue_takes_up_both():
    turn = shown_first()
    later = Reading(turn)
    turn.turn = turn.write("When did he last pay?")["turn"]
    turn.claim()

    def states():
        with_turns = {"waiting": turn.store.waiting()["turns"], "running": turn.store.running()["turns"]}
        return {state for state, turns in with_turns.items() for one in turns if one["turn"] in (turn.turn, later.turn)}, sum(map(len, with_turns.values()))
    assert states() == ({"running"}, 2)
    turn.store.stop(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
    assert states() == (set(), 0) and unreviewed(turn) == [2]
    turn.store.continue_(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
    assert states() == ({"waiting"}, 2)


@pytest.mark.parametrize("breaks", ["assess", "assessed", "said", "said, then read"])
def test_17_11_17_23_a_crash_anywhere_leaves_the_mark_and_reads_and_pays_once(breaks, monkeypatch):
    turn = shown_first()
    objects = decision("neutral", "hold", objections=[WRONG_DATE])
    script, lead = [objects, decision("neutral")], [first(RIGHT, form="short answer")]
    later = Reading(turn, script, lead)
    store, crashed = turn.store, []
    name = {"assess": "record_review", "assessed": "record_review", "said": "show_first", "said, then read": "record_review"}[breaks]
    plain, wanted = getattr(store, name), 2 if breaks == "said, then read" else 1

    def once(**given_to):
        crashed.append(1)
        if len(crashed) == wanted and breaks != "assess":
            plain(**given_to)
        if len(crashed) == wanted:
            raise RuntimeError("the worker is gone")
        return plain(**given_to)
    setattr(store, name, once)
    with pytest.raises(RuntimeError):
        later.run()
    setattr(store, name, plain)
    assert unreviewed(turn) == {"assess": [2], "assessed": [], "said": [3], "said, then read": []}[breaks]
    later.crashed()
    assert later.run()["saved"] == "yes"
    assert [whose for _, whose, _ in said(turn)] == ["message", "reply", "reply"] and unreviewed(turn) == [] and not waiting(turn)
    assert readings(later.checked) == 2 and len(later.lead.given) == 1, "nothing was asked of a model twice"


def test_17_16_what_is_shown_and_its_reading_are_one_piece_of_work_and_its_answer_another():
    turn = shown_first()
    checked = turn.turn
    assert _unit(turn) == (checked, "M2"), "the advocate has it, so it counts"
    later = Reading(turn, [decision("neutral", "hold", objections=[WRONG_DATE]), decision("neutral")], [first(RIGHT, form="short answer")])
    assert _unit(turn, later.turn)[0] == checked, "its reading asks for no second one"
    assert later.run()["saved"] == "yes" and _unit(turn) == (checked, "M2") and _unit(turn, later.turn)[0] == checked


@contextmanager
def own_worker(tmp_path, lead, checked):
    """NM's own worker at work on one matter, with a real allowance: `send` writes to it, and `after` waits until there are so many entries, all of them
    read and nothing waiting in line, and gives the last entry's words and what has been used. With `at_once` it does not wait for any reading."""
    folder, address, matter = tmp_path / "store", "invented-advocate@example.test", []
    key = installation.make_store(folder)
    with closing(Positions.make(tmp_path / "witness.db", locking.Key.new())) as witness:
        witness.commit("private-fault-gate", 0, "invented-clear", {"state": "clear"})
        options = dict(anyone=True, claims=lambda: INVENTED_DEMONSTRATION, positions=witness)
        with closing(Accounts.in_folder(folder, key, **options)) as access, closing(MatterStore.in_folder(folder, key, positions=witness)) as kept:
            session = access.enter("google", "invented-advocate", address, issuer="https://invented.example.test", confirmed=True)
            account, store = access.who(session), matter_store.asked_by_card(kept)
            register(access, session)
            had, stopping = access.allowance.balance(account)["available"], threading.Event()

            def send(words, revision=0, answers=None):
                sent = store.send(account=account, matter=matter[0] if matter else "new", words=words, answers=answers, expected_revision=revision,
                                  request=identifiers.new("request"))
                matter[:] = [sent["matter"]]
                return sent["turn"]

            program = threading.Thread(target=worker.work, args=(stopping, lead, LibraryStandIn), daemon=True,
                                       kwargs=dict(rehearsal=SimpleNamespace(folder=folder, mode="scripted"), positions=witness, reviewer=checked))

            def after(entries, at_once=False):
                until = time.monotonic() + 30
                while time.monotonic() < until:
                    page = store.open(account=account, matter=matter[0])
                    if len(page["entries"]) == entries and (at_once or not page.get("unreviewed") and not store.waiting()["turns"]):
                        return page["entries"][-1]["words"], had - access.allowance.balance(account)["available"]
                    time.sleep(0.05)
                raise AssertionError((page["entries"], store.waiting()["turns"]))

            def settled():
                """What is used once the worker has looked after the allowance, as it does every minute."""
                access.allowance.reconcile_checked(store.earning_witness)
                return had - access.allowance.balance(account)["available"]

            program.start()
            try:
                yield SimpleNamespace(send=send, after=after, settled=settled, store=store, account=account, kept=kept)
            finally:
                stopping.set()
                program.join(30)
            assert not program.is_alive()


def test_17_16_nms_own_worker_takes_one_unit_of_the_allowance_for_what_is_shown_and_its_reading_and_another_for_the_next_message(tmp_path):
    lead = Scripted(in_order(first(), first(RIGHT, form="short answer"), first("The shop was let on 1 April 2023 [M1].", form="short answer")))
    checked = reader(decision("neutral", "hold", objections=[WRONG_DATE]), *[decision("neutral")] * 3)
    with own_worker(tmp_path, lead, checked) as own:
        own.send(ASKED)
        assert own.after(3) == (RIGHT, EARNING)
        own.send("When was it let?", 1)
        assert own.after(5) == ("The shop was let on 1 April 2023 [M1].", 2 * EARNING)


def test_17_16_what_was_used_before_it_was_shown_counts_towards_the_limits_of_its_reading():
    turn = Turn(in_order(SEARCH, first()), words=ASKED, costs=300)
    assert _run(turn, reader())["entry"] == "M2"
    later = Reading(turn)
    renewed = turn.store.renew(account=turn.account, turn=later.turn, hold=later.hold, seconds=120)
    assert (renewed["calls"], renewed["cost"]) == (2, 600)


def test_17_18_replies_that_are_shown_one_after_another_are_read_one_after_another_each_once():
    turn = shown_first()
    [reads_first] = waiting(turn)
    follow(turn, "And the other way round, please.", first("The same dates, the other way round [M3].", form="short answer"))
    assert _run(turn, reader())["entry"] == "M4" and unreviewed(turn) == [2, 4] and len(waiting(turn)) == 2
    taken = turn.store.claim_next(worker=identifiers.new("job"), seconds=120, places_for_one=2, places=4, places_to_read=2)["selected"]
    assert taken["turn"] == reads_first and turn.store.claim_next(worker=identifiers.new("job"), seconds=120, places_for_one=2, places=4,
                                                                             places_to_read=2) == {}, "one matter, one reading at a time"
    turn.store.set(account=turn.account, turn=taken["turn"], hold=taken["hold"], state="waiting")
    for left in ([4], []):
        later = Reading(turn, [decision("neutral")])
        assert (later.turn == reads_first) == (left == [4]) and later.run()["saved"] == "yes" and unreviewed(turn) == left and readings(later.checked) == 1


def test_17_19_no_advocate_waits_for_the_place_of_a_later_reading():
    turn = shown_first()
    now = dict(worker=identifiers.new("job"), seconds=120, places_for_one=2, places=1)
    assert turn.store.claim_next(**now) == {}, "it has a place only where places are kept for such readings"
    other = turn.store.send(account=turn.account, matter="new", words="Another matter.", expected_revision=0, request=identifiers.new("request"))
    assert turn.store.claim_next(**now, places_to_read=1)["selected"]["turn"] == other["turn"], "what the advocate waits for goes first"
    assert turn.store.claim_next(**now, places_to_read=1)["selected"]["matter"] == turn.matter, "and it goes beside that, though the one place is taken"


def test_17_21_what_waits_is_nowhere_to_be_seen_before_its_reading():
    seen = []

    def looks(call):
        seen.append(json.dumps([turn.page(), _board(turn), status(turn)], default=str))
        return SEARCH
    turn = Turn(in_order(first("The notice was good [M1].", form="short answer", holds=["advice"], name="Kolluri against Pulla",
                               projection={"stage": "The notice stands [M1]."})), words=ASKED)
    assert _run(turn, Scripted(steps(looks, OPEN, decision("full")), identity="stand-in-review"))["entry"] == "M2"
    assert "The notice was good" not in seen[0] and "The notice stands" not in seen[0] and "Kolluri against Pulla" not in seen[0]


def test_17_22_there_is_no_file_and_no_copy_of_it_before_its_reading():
    turn = shown_first()
    assert not last(turn).get("export_state")
    with pytest.raises(Failure) as refused:
        the_file(turn, "M2")
    assert refused.value.kind == "ReviewMissing"
    assert Reading(turn, [decision("neutral")]).run()["saved"] == "yes"
    assert the_file(turn, "M2") and last(turn).get("export_state")


def test_17_26_a_reply_that_was_read_first_takes_no_mark_from_one_that_waits_for_its_reading():
    turn = shown_first()
    follow(turn, "Was the notice good?", full("The notice was good [M1]."))
    assert _run(turn, reader(*passes(2)))["entry"] == "M4" and unreviewed(turn) == [2]


def test_17_27_the_matter_takes_its_name_only_from_words_that_were_read():
    turn = shown_first(name="Kolluri against Pulla")
    assert "Kolluri" not in str(turn.store.list(account=turn.account))
    assert Reading(turn, [decision("neutral")]).run()["saved"] == "yes"
    assert "Kolluri against Pulla" in str(turn.store.list(account=turn.account))


# ----------------------------------------------------------------------------------------------------------------------- what is kept ---


def test_an_older_matters_file_is_updated_in_one_step_that_only_adds_and_all_in_it_looks_as_it_did(tmp_path):
    key = locking.Key.new()
    locking.keep(key, tmp_path / installation.KEY)
    database.create(tmp_path / NAME, SHAPE, key)

    class OnDisk(Turn):
        def __init__(self, kept):
            self.store, self.account = matter_store.asked_by_card(kept), identifiers.new("user")
            self.revisions = {}
            sent = self.write(SAID, "new")
            self.matter, self.turn = sent["matter"], sent["turn"]
            self.claim()
            self.model = Scripted(in_order(shows(UNDERSTOOD, WHEN), full(projection={"issues": [issue(ENDED)], "next": "File the suit [M1]."})))

    def looks(turn):
        return [str(turn.page()), str(_board(turn)), str(turn.store.list(account=turn.account)), unreviewed(turn)]
    with closing(matter_store.open_store(tmp_path, key)) as kept:
        turn = OnDisk(kept)
        assert _run(turn, reader(*held(TO_ADD), *passes()))["entry"] == "M4"
        before = looks(turn)
    # The same file as it was before this step: the step only adds, so without what it adds this is the file of the shape before.
    with closing(sqlite3.connect(tmp_path / NAME, isolation_level=None)) as db:
        # What NM showed as it worked has the lines that it rests on beside it (CR-40), and nothing had them in that file.
        assert {one[0] for one in db.execute("SELECT kind FROM beside_entry")} == {"lines"}
        db.execute("DELETE FROM beside_entry")
        for made in (*SHOWN_FIRST_TABLES, *PAPER_LIST_TABLES):
            kind, name = made.split()[1:3]
            assert kind in ("TABLE", "INDEX") and db.execute(f"SELECT count(*) FROM {name}" if kind == "TABLE" else "SELECT 0").fetchone() == (0,)
            if kind == "TABLE":
                db.execute(f"DROP TABLE {name}")
        db.execute("UPDATE about SET version=?,shape=?", (ISSUE_ACCOUNT_SHAPE.version, ISSUE_ACCOUNT_SHAPE.fingerprint))
    assert database.matches_shape(tmp_path / NAME, ISSUE_ACCOUNT_SHAPE, key) and not database.matches_shape(tmp_path / NAME, SHAPE, key)
    upgrade = ["installation", "--upgrade-matters", "--data", str(tmp_path)]
    assert installation.work(upgrade) == "The matters file was updated" and installation.work(upgrade) == "The matters file is already current"
    assert database.matches_shape(tmp_path / NAME, SHAPE, key)
    with closing(matter_store.open_store(tmp_path, key)) as kept:
        turn.store = matter_store.asked_by_card(kept)
        assert looks(turn) == before


def test_what_is_kept_of_a_later_reading_is_locked_and_goes_with_its_matter(kept_by, monkeypatch):
    monkeypatch.setattr(kept_by.itself, "_registry", lambda: {"epoch": 1, "faults": []})
    made = dict(instructions=["a" * 64], models=["stand-in"])
    kept_by.store.read_inbox(account=kept_by.owner, turn=kept_by.turn, hold=kept_by.hold, step=f"{kept_by.turn}/lead/1")
    saved = kept_by.store.show_first(account=kept_by.owner, turn=kept_by.turn, hold=kept_by.hold, step=f"{kept_by.turn}/lead/1", expected_revision=1, words=LIST,
                                     form="chronology", questions=[WHEN], beside=json.dumps({"doubts": ["a doubt"]}), request=identifiers.new("request"), **made)
    assert saved.get("entry") == "M2", saved

    def rows():
        with kept_by.itself._database.reading() as db:
            return db.execute("SELECT * FROM later_reading").fetchall()
    [row] = rows()
    assert (row["entry"], row["round"], row["revision"], json.loads(row["together"]), row["receipt"]) == (2, 1, 1, [3], None)
    assert b"doubt" not in bytes(row["given"])
    for ask in (lambda **who: kept_by.store.to_read(turn=row["turn"], hold=1, **who), lambda **who: kept_by.store.claim(turn=row["turn"], worker=identifiers.new("job"),
                                                                                                                      seconds=120, **who)):
        with pytest.raises(Failure) as refused:
            ask(account=identifiers.new("user"))
        assert refused.value.code == "access.not_yours"
    assert kept_by.store.delete_confirm(**_prepare(kept_by.store, kept_by.key, kept_by.owner, kept_by.matter))["phase"] == "accepted" and not rows()


# ------------------------------------------------------------------------------------------------------------------- what the page shows ---


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])
def test_17_20_the_page_says_that_a_reply_is_being_read_and_the_advocate_writes_meanwhile(tmp_path, monkeypatch, width, height):
    with _exercise(tmp_path) as case:
        def reads(call):
            expect(page.locator("#doing")).to_have_text("The marked reply is being read independently")
            expect(page.locator("#doing-more")).to_contain_text("You can write to NM meanwhile")
            expect(page.locator("#entry-2 .not-yet-reviewed")).to_be_visible()
            _screenshot(page, f"cr17-read-meanwhile-{width}")
            _type(page, "When did he last pay?")
            expect(page.locator(".yours .words")).to_have_count(2)
            runner.next_work().do()
            expect(page.locator("#entry-4 .reply")).to_contain_text("You have not said")
            expect(page.locator(".not-yet-reviewed")).to_have_count(2)
            return decision("neutral", "hold", objections=[WRONG_DATE])
        lead = Scripted(steps(first(projection={"stage": "She has written to him [M1].", "next": "Ask when he got it."}),
                              first("You have not said [M3].", form="short answer"), first(RIGHT, form="short answer")))
        checked = Scripted(steps(reads, *[decision("neutral")] * 4), identity="stand-in-review")
        runner = Runner(case.store, _engine(case.store, lead, checked), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            _type(page, ASKED)
            expect(page.locator(".yours .words")).to_have_count(1)
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("4 November 2026: she wrote to him to leave the shop")
            expect(page.locator("#entry-2 .not-yet-reviewed")).to_have_text(" \u00b7 Not yet reviewed")
            expect(page.locator("#doing")).to_have_text("The marked reply will now be read independently")
            expect(page.locator(".board-stands .step-mark")).to_have_text("Not yet reviewed")

            page.locator("#halt").click()
            expect(page.locator("#doing")).to_have_text("NM has stopped")
            expect(page.locator("#doing-more")).to_have_text("The marked reply has not been read independently. Continue to have it read.")
            assert not runner.next_work(), "it waits until the advocate continues"
            page.locator("#turn-control").click()
            expect(page.locator("#doing")).to_have_text("The marked reply will now be read independently")

            runner.next_work().do()
            for opened_again in (False, True):
                if opened_again:
                    page.reload()
                expect(page.locator("#entry-5 .reply")).to_contain_text("is of 14 November 2026 and not of 4 November")
                expect(page.locator("#entry-2 .objections")).to_contain_text("NM's independent reading raised:")
                expect(page.locator("#entry-2 .objections .fault li")).to_have_count(1)
                expect(page.locator(".not-yet-reviewed")).to_have_count(1)
                expect(page.locator("#entry-4 .not-yet-reviewed")).to_be_visible()
                expect(page.locator(".board-stands .step-mark")).to_have_count(0)
            _screenshot(page, f"cr17-put-right-{width}")
            runner.next_work().do()
            expect(page.locator(".not-yet-reviewed")).to_have_count(0)
            expect(page.locator("#progress")).to_be_hidden()
            assert not runner.next_work() and not errors
            context.close()
