"""CR-13 to CR-15: what becomes of each question that NM asks (docs/01_requirements.md, FR-19, FR-20, FR-96 and FR-117 to FR-120), in the test copy, with
scripted models. The numbers are those of the expectations in docs/step-3/report.md. Every person, place, paper and amount is invented."""
import json
import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.authority_sources import Library
from nm.checks import Checks
from nm.engine import Engine
from nm.front_door.allowance import CAP, EARNING
from nm.matter_store.cards import ANSWERED, FINDING_OUT, GO_ON, STAYS_OPEN
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from tests.authority_sources import small_library as holding
from tests.engine.test_lead import Turn
from tests.test_cr_full_work import (
    MONTHS,
    SAID,
    UNDERSTOOD,
    WHEN,
    account,
    ask_now,
    follow,
    full,
    given,
    keeps,
    note,
    part,
    passes,
    reader,
    said,
    shows,
    told,
    view,
)
from tests.test_cr_page import _served_live
from tests.test_cr_shown_first import Reading, first, own_worker
from tests.test_s10_research import exact
from tests.test_s11_review import FAULT, _board, _engine, _run, decision
from tests.test_s16_supplied import REPLACEMENT, _admit, _eligible
from tests.test_s16_supplied import SEARCH as SUPPLIED_SEARCH
from tests.test_s2_invariants import _screenshot
from tests.test_s3_invariants import _browser, _type
from tests.test_s35_intake import _append, _exercise, _start
from tests.turn_runner.test_s27_pending_positions import protected_queue

__all__ = ["protected_queue"]
ASKING = "I have what I need for the rent but for two things [M1]."
OWED = "Rs. 54,000 is owed for three months, on what you have told me [M1]."


def asked(*questions):
    """A turn in which NM has put these questions, each as an entry of its own: M3 on."""
    turn = Turn(in_order(first(ASKING, form="short answer", questions=list(questions or (WHEN, MONTHS)))), words=SAID)
    assert _run(turn, reader())["entry"] == "M2"
    return turn


def answers(turn, question, words, *script):
    """The advocate answers one of them with its button, and what the lead then does."""
    sent = turn.store.send(account=turn.account, matter=turn.matter, words=words, answers=question, expected_revision=turn.revisions[turn.matter],
                           request=identifiers.new("request"))
    turn.revisions[turn.matter], turn.turn = int(sent["entry"][1:]), sent["turn"]
    turn.claim()
    turn.model.given.clear()
    turn.model._script = in_order(*script)
    return sent


def short(words=OWED, **board):
    """A short reply that states no law, with what it says of the board."""
    return first(words, form="short answer", **({"projection": board} if board else {}))


def open_still(question, why, answer):
    return {"question": question, "why": why, "answer": answer}


def on_the_board(turn):
    """Each question on the board: its place, and where it stands, with the message that says so."""
    return [(one["number"], one.get("stands"), one.get("answer")) for one in _board(turn)["questions"]]


def waits(turn):
    """Whether the list of matters says that NM waits for an answer."""
    return turn.store.list(account=turn.account)["matters"][0]["question_waiting"]


# ------------------------------------------------------------------------------------------------- CR-13, one thing at a time ---


def test_13_2_questions_put_together_are_entries_of_their_own_each_with_its_reason_and_each_is_answered_by_itself():
    turn = asked()
    assert said(turn)[2:] == [("M3", "question", f"{WHEN['question']}\n\n{WHEN['why']}"), ("M4", "question", f"{MONTHS['question']}\n\n{MONTHS['why']}")]
    answers(turn, "M4", "For May and June.", short())
    assert _run(turn, reader())["entry"] == "M6" and on_the_board(turn)[0] == (3, None, None) and waits(turn)


def test_13_1_13_3_a_question_that_the_advocate_goes_on_without_stays_says_so_and_can_still_be_answered():
    turn = asked()
    follow(turn, "Go on without the date. What is owed?", short(open_questions=[open_still("M3", GO_ON, "M5")]))
    assert _run(turn, reader())["entry"] == "M6", told(turn)
    assert on_the_board(turn) == [(3, GO_ON, 5), (4, None, None)] and waits(turn), "nobody has said anything of the other"
    follow(turn, "And without the months.", short(open_questions=[open_still("M4", GO_ON, "M7")]))
    assert _run(turn, reader())["entry"] == "M8" and on_the_board(turn) == [(3, GO_ON, 5), (4, GO_ON, 7)]
    assert not waits(turn), "NM waits for nothing any more"
    was = view(turn)
    assert f"NM question [M3], still open: {GO_ON} [M5]:\n{WHEN['question']}" in was
    assert f"NM question [M4], still awaiting the advocate:\n{MONTHS['question']}" in was
    answers(turn, "M3", "It was on 14 November 2026.", short())
    assert _run(turn, reader())["entry"] == "M10"
    assert "The advocate [M9], answering [M3]:\nIt was on 14 November 2026." in view(turn)
    assert f"NM question [M4], still open: {GO_ON} [M7]:\n{MONTHS['question']}" in view(turn)


def test_13_1_the_reader_is_told_too_where_each_question_stands():
    turn = asked()
    follow(turn, "Go on without the date.", first("The notice was good [M1].", form="short answer", holds=["advice"],
                                                 projection={"open_questions": [open_still("M3", GO_ON, "M5")]}))
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M6"
    assert "Earlier NM question [M3], awaiting an answer." in given(checked, 1), "nothing had said anything of it yet"
    assert '"open_questions": [{"answer": "M5", "question": "M3"' in given(checked, 1), "and what the reply says of it is there to be read"
    follow(turn, "Was it good?", first("It was [M1].", form="short answer", holds=["advice"]))
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M8" and f"Earlier NM question [M3], still open: {GO_ON} [M5]." in given(checked, 1)


@pytest.mark.parametrize("how", ["beside a reply", "at work", "as the reply", "after a reading"])
def test_13_4_13_10_the_same_question_is_put_again_only_once_the_advocate_has_gone_on_without_it_and_written_since(how):
    alone, whole = first(WHEN["question"], form="question"), first(WHEN["question"], form="question", holds=["advice"])
    script, read = {"beside a reply": ([first(OWED, form="short answer", questions=[WHEN])], []), "at work": ([ask_now(WHEN), short()], []),
                    "as the reply": ([alone, short()], []), "after a reading": ([whole, whole, short()], [decision("neutral")])}[how]

    def goes(words):
        follow(turn, words, *script)
        assert _run(turn, reader(*read))["saved"] == "yes", told(turn)
        return [one[0] for one in said(turn) if one[1] == "question" and one[2].startswith(WHEN["question"])]
    turn = asked(WHEN)
    assert goes("What is owed?") == ["M3"], "it is open, and not put again"
    follow(turn, "Go on without the date.", short(open_questions=[open_still("M3", GO_ON, f"M{len(said(turn)) + 1}")]))
    assert _run(turn, reader())["saved"] == "yes" and [one[0] for one in on_the_board(turn)] == [3]
    twice = goes("Now tell me by when he had to leave.")
    assert len(twice) == 2, "what is asked now turns on it"
    assert on_the_board(turn) == [(int(twice[1][1:]), None, None)] and waits(turn), "the board has it once"
    assert goes("And what is owed?") == twice, "it is open again, and not put a third time"
    follow(turn, "Thank you.", short())
    assert _run(turn, reader())["saved"] == "yes" and f"NM question [M3], asked again as [{twice[1]}]:" in view(turn)


def test_13_4_13_10_a_question_is_the_same_one_whatever_its_reason_says_below_it():
    turn = Turn(in_order(first(f"{WHEN['question']}\n\n{WHEN['why']}", form="question")), words=SAID)
    assert _run(turn, reader())["entry"] == "M2"
    reworded = f"{WHEN['question']}\nBy when he had to leave turns on it."
    follow(turn, "What is owed?", first(reworded, form="question"), short())
    assert _run(turn, reader())["entry"] == "M4" and "The same question [M2] is already saved." in told(turn)
    follow(turn, "Go on without the date.", short(open_questions=[open_still("M2", GO_ON, "M5")]))
    assert _run(turn, reader())["entry"] == "M6"
    follow(turn, "By when had he to leave?", first(OWED, form="short answer", questions=[{**WHEN, "why": "By when he had to leave turns on it."}]))
    assert _run(turn, reader())["entry"] == "M8" and [one[0] for one in on_the_board(turn)] == [9]


def test_two_questions_that_begin_alike_are_two_where_the_first_line_asks_nothing():
    turn = Turn(in_order(first(f"I need one thing from you.\n\n{WHEN['question']}", form="question")), words=SAID)
    assert _run(turn, reader())["entry"] == "M2"
    follow(turn, "What is owed?", first(f"I need one thing from you.\n\n{MONTHS['question']}", form="question"))
    assert _run(turn, reader())["entry"] == "M4" and [one[0] for one in on_the_board(turn)] == [2, 4]


def test_13_4_what_the_advocate_goes_on_without_is_not_put_again_with_the_very_reply_that_says_so():
    turn = asked(WHEN)
    follow(turn, "Go on without the date.", first(OWED, form="short answer", questions=[WHEN], projection={"open_questions": [open_still("M3", GO_ON, "M4")]}))
    assert _run(turn, reader())["entry"] == "M5" and len(said(turn)) == 5 and on_the_board(turn) == [(3, GO_ON, 4)]


def test_13_5_an_answer_brings_the_next_question_and_no_reading_stands_between():
    turn = Turn(in_order(first(WHEN["question"], form="question")), words=SAID)
    assert _run(turn, reader())["entry"] == "M2"
    answers(turn, "M2", "On 14 November 2026.", first(MONTHS["question"], form="question"))
    checked = reader()
    assert _run(turn, checked)["entry"] == "M4" and not checked.given and said(turn)[-1] == ("M4", "question", MONTHS["question"])


def test_13_8_nothing_is_held_back_or_changed_for_its_tone_or_for_how_a_question_is_worded():
    harsh = "Why did you keep it from your own lawyer that he had paid you, and what else have you kept back?"
    turn = Turn(in_order(first(harsh, form="question")), words=SAID)
    assert _run(turn, reader())["entry"] == "M2" and said(turn)[-1][2] == harsh and len(turn.model.given) == 1


@pytest.mark.parametrize("wrong, why", [
    (open_still("M1", GO_ON, "M4"), "a question that NM asked"), (open_still("M2", GO_ON, "M4"), "a question that NM asked"),
    (open_still("M3", GO_ON, "M1"), "a later message of the advocate's"), (open_still("M3", GO_ON, "M2"), "a later message of the advocate's"),
    (open_still("M9", GO_ON, "M4"), "a question that NM asked"), (open_still("M3", GO_ON, "M9"), "a later message of the advocate's")])
def test_what_a_reply_says_of_a_question_has_to_name_a_question_and_a_later_message(wrong, why):
    turn = asked(WHEN)
    follow(turn, "Go on without the date.", short(open_questions=[wrong]), short(open_questions=[open_still("M3", GO_ON, "M4")]))
    assert _run(turn, reader())["entry"] == "M5" and "In open_questions" in told(turn) and why in told(turn)
    assert on_the_board(turn) == [(3, GO_ON, 4)]


def test_what_a_reply_says_of_a_question_goes_with_no_reply_of_nms():
    turn = asked(WHEN)
    follow(turn, "What is owed?", short())
    assert _run(turn, reader())["entry"] == "M5"
    follow(turn, "Go on without the date.", short(open_questions=[open_still("M3", GO_ON, "M5")]), short(open_questions=[open_still("M3", GO_ON, "M6")]))
    assert _run(turn, reader())["entry"] == "M7" and "a later message of the advocate's" in told(turn) and on_the_board(turn) == [(3, GO_ON, 6)]


def test_a_reply_cannot_say_of_one_question_both_that_it_is_settled_and_that_it_is_open():
    turn = asked(WHEN)
    both = short(open_questions=[open_still("M3", GO_ON, "M4")], resolutions=[{"question": "M3", "answer": "M4"}])
    follow(turn, "On 14 November 2026. No, go on without the date.", both, short(open_questions=[open_still("M3", GO_ON, "M4")]))
    assert _run(turn, reader())["entry"] == "M5" and "names M3 twice" in told(turn) and on_the_board(turn) == [(3, GO_ON, 4)]


@pytest.mark.parametrize("says, stays", [({"resolutions": [{"question": "M3", "answer": "M8"}]}, []),
                                         ({"open_questions": [open_still("M3", GO_ON, "M8")]}, [(7, GO_ON, 8)])])
def test_what_a_reply_says_of_a_question_that_nm_asked_again_goes_for_the_place_where_it_was_asked_last(says, stays):
    turn = asked(WHEN)
    follow(turn, "Go on without the date.", short(open_questions=[open_still("M3", GO_ON, "M4")]))
    assert _run(turn, reader())["entry"] == "M5"
    follow(turn, "By when had he to leave?", first(WHEN["question"], form="question"))
    assert _run(turn, reader())["entry"] == "M7" and [one[0] for one in on_the_board(turn)] == [7]
    with pytest.raises(Failure, match="handover.refused"):
        answers(turn, "M3", "On 14 November 2026.")
    follow(turn, "He has had it since 14 November 2026.", short(**says))
    assert _run(turn, reader())["entry"] == "M9" and on_the_board(turn) == stays, told(turn)
    follow(turn, "Thank you.", short(resolutions=[{"question": "M3", "answer": "M4"}]), short())
    assert _run(turn, reader())["entry"] == "M11" and "In resolutions" in told(turn), "that message came before it was asked again"


def test_a_question_that_is_settled_stays_so_whatever_message_a_later_reply_names_for_it():
    turn = asked(WHEN)
    answers(turn, "M3", "On 14 November 2026.", short(resolutions=[{"question": "M3", "answer": "M4"}]))
    assert _run(turn, reader())["entry"] == "M5"
    follow(turn, "What is owed?", short(resolutions=[{"question": "M3", "answer": "M6"}]))
    assert _run(turn, reader())["entry"] == "M7", told(turn)
    follow(turn, "Thank you.", short())
    assert _run(turn, reader())["entry"] == "M9" and "NM question [M3], answered by [M4]:" in view(turn)


def test_a_question_that_a_reply_settled_can_be_opened_again_and_settled_once_more():
    turn = asked(WHEN)
    follow(turn, "On 14 November 2026, I believe.", short(resolutions=[{"question": "M3", "answer": "M4"}]))
    assert _run(turn, reader())["entry"] == "M5" and on_the_board(turn) == []
    follow(turn, "No, that was another letter. Go on without the date.", short(open_questions=[open_still("M3", GO_ON, "M6")]))
    assert _run(turn, reader())["entry"] == "M7" and on_the_board(turn) == [(3, GO_ON, 6)] and not waits(turn)
    follow(turn, "Found it. On 21 November 2026.", short(resolutions=[{"question": "M3", "answer": "M8"}]))
    assert _run(turn, reader())["entry"] == "M9" and on_the_board(turn) == []
    assert turn.store.conversation(account=turn.account, matter=turn.matter)["resolved"] == [{"question": "M3", "answer": "M8"}]
    follow(turn, "Thank you.", short())
    assert _run(turn, reader())["entry"] == "M11" and "NM question [M3], answered by [M8]:" in view(turn)


def test_an_answer_sent_with_the_questions_button_is_linked_once_also_where_a_later_reply_takes_it_for_the_answer():
    turn = asked(WHEN)
    answers(turn, "M3", "In November 2026. Go on without the day.", short(open_questions=[open_still("M3", GO_ON, "M4")]))
    assert _run(turn, reader())["entry"] == "M5" and on_the_board(turn) == [(3, GO_ON, 4)]
    follow(turn, "The month will do.", short(resolutions=[{"question": "M3", "answer": "M4"}]))
    assert _run(turn, reader())["entry"] == "M7" and on_the_board(turn) == []
    read = turn.store.conversation(account=turn.account, matter=turn.matter)
    assert read["questions"] == [{"question": "M3", "stands": "settled", "said_in": "M4"}] and "resolved" not in read


def test_nms_own_message_after_a_reading_does_not_say_how_a_question_stands_once_the_advocate_has_written_since():
    turn = asked(WHEN)
    follow(turn, "Go on without the date.", short())
    assert _run(turn, reader())["entry"] == "M5"
    turn.write("On 14 November 2026.")
    says = [open_still("M3", GO_ON, "M4")]
    later = Reading(turn, [decision("neutral")])
    assert later.run()["saved"] == "yes", "the first reply was right"
    later = Reading(turn, [decision("neutral", "hold", objections=[FAULT]), decision("neutral")], [short(open_questions=says), short()])
    assert later.run()["saved"] == "yes" and on_the_board(turn) == [(3, None, None)]
    assert "the advocate has written since" in "\n".join(words for one in later.lead.given[-1]["rounds"] for words in one["then"])


def test_what_a_reply_says_of_a_question_is_left_out_at_the_last_correction_and_the_reply_is_kept():
    turn = asked(WHEN)
    follow(turn, "Go on without the date.", *[short(open_questions=[open_still("M3", GO_ON, "M1")])] * 3)
    assert _run(turn, reader(decision("neutral")))["entry"] == "M5" and said(turn)[-1][2] == OWED
    assert on_the_board(turn) == [(3, None, None)] and turn.page()["entries"][-1]["objections"]["checks"], "the advocate is told what was left out"


def test_a_later_reading_is_told_how_each_question_stood_when_its_reply_was_made():
    turn = asked(WHEN)
    follow(turn, "Go on without the date.", short(open_questions=[open_still("M3", GO_ON, "M4")]))
    assert _run(turn, reader())["entry"] == "M5"
    follow(turn, "For which months?", short())
    assert _run(turn, reader())["entry"] == "M7"
    answers(turn, "M3", "On 14 November 2026.", short())
    assert _run(turn, reader())["entry"] == "M9"
    for stands in ("awaiting an answer.", "awaiting an answer.", f"still open: {GO_ON} [M4].", "still open: [M8] was sent as its answer."):
        later = Reading(turn, [decision("neutral")])
        assert later.run()["saved"] == "yes" and f"Earlier NM question [M3], {stands}" in given(later.checked, 1)


def test_an_answer_that_arrives_as_the_work_begins_is_told_once_it_has_been_read():
    turn = asked(WHEN)
    follow(turn, "What is owed?", short(), short())
    plain = turn.store.conversation

    def arrives(**whose):
        turn.store.conversation = plain
        turn.store.send(account=turn.account, matter=turn.matter, words="On 14 November 2026.", answers="M3", expected_revision=4, request=identifiers.new("request"))
        return plain(**whose)
    turn.store.conversation = arrives
    assert _run(turn, reader())["entry"] == "M6"
    assert "NM question [M3], still awaiting the advocate:" in view(turn) and "The advocate [M5], answering [M3]:\nOn 14 November 2026." in told(turn)


# ------------------------------------------------------------------------------------- a question that is answered more than once ---


def _unit(own, turn):
    """The piece of work that a turn belongs to for the allowance, and the reply that ends it."""
    return tuple(one[name] for one, name in ((own.store.earning_origin(account=own.account, turn=turn), "unit"),
                                             (own.store.earning_witness(account=own.account, turn=turn), "entry")))


def test_answers_that_are_simply_typed_go_on_with_one_piece_of_work_so_that_nm_does_not_stop_while_the_client_is_there(tmp_path):
    """NM asks one thing after another in the question form, and the advocate types at once. A trial has units for three pieces of work at a time."""
    questions = [f"What did he do {when}?" for when in ("first", "next", "then", "after that", "last")]
    lead = Scripted(in_order(*(first(one, form="question") for one in questions), short()))
    with own_worker(tmp_path, lead, reader(*[decision("neutral")] * 6)) as own:
        began = turn = own.send("The client is with me. He says that the shop was locked.")
        for place, one in enumerate(questions, 1):
            assert own.after(2 * place, at_once=True) == (one, CAP)
            turn = own.send("He went home.", 2 * place - 1)
        assert own.after(12) == (OWED, EARNING)
        assert own.store.earning_origin(account=own.account, turn=turn)["unit"] == began


def test_what_the_advocate_writes_next_goes_on_with_the_work_of_a_question_and_an_answer_after_that_is_work_of_its_own(tmp_path):
    lead = Scripted(in_order(first(WHEN["question"], form="question"), short(),
                             short("He has had it since 14 November 2026 [M5].", resolutions=[{"question": "M2", "answer": "M5"}])))
    with own_worker(tmp_path, lead, reader(*[decision("neutral")] * 3)) as own:
        asked_in = own.send(SAID)
        assert own.after(2) == (WHEN["question"], CAP)
        goes_on_in = own.send("What is owed?", 1)
        assert own.after(4) == (OWED, EARNING)
        answered_in = own.send("On 14 November 2026.", 3, "M2")
        assert own.after(6)[1] == 2 * EARNING
        assert {turn: _unit(own, turn) for turn in (asked_in, goes_on_in, answered_in)} == {
            asked_in: (asked_in, "M4"), goes_on_in: (asked_in, "M4"), answered_in: (answered_in, "M6")}


@pytest.mark.parametrize("sent_with, used, goes_on", [(None, CAP + EARNING, False), ("M2", EARNING, True)], ids=["typed", "with its button"])
def test_the_work_of_a_question_that_was_asked_before_this_goes_on_as_it_did_with_an_answer_sent_with_its_button_alone(tmp_path, sent_with, used, goes_on):
    lead = Scripted(in_order(first(WHEN["question"], form="question"), short()))
    with own_worker(tmp_path, lead, reader(*[decision("neutral")] * 2)) as own:
        asked_in = own.send(SAID)
        assert own.after(2) == (WHEN["question"], CAP)
        own.kept._database.write(lambda db: db.execute("DELETE FROM beside_entry"))
        next_in = own.send("On 14 November 2026.", 1, sent_with)
        assert own.after(4) == (OWED, used) and _unit(own, next_in) == ((asked_in if goes_on else next_in), "M4")


def test_a_message_that_answers_a_question_from_before_this_and_follows_a_new_one_goes_on_with_the_new_one_and_ends_both(tmp_path):
    lead = Scripted(in_order(first(WHEN["question"], form="question"), first(MONTHS["question"], form="question"), short()))
    with own_worker(tmp_path, lead, reader(*[decision("neutral")] * 3)) as own:
        own.send(SAID)
        assert own.after(2) == (WHEN["question"], CAP)
        own.kept._database.write(lambda db: db.execute("DELETE FROM beside_entry"))
        asked_in = own.send("What is owed?", 1)
        assert own.after(4) == (MONTHS["question"], 2 * CAP)
        answered_in = own.send("On 14 November 2026.", 3, "M2")
        assert own.after(6)[0] == OWED and _unit(own, answered_in) == (asked_in, "M6")
        assert own.settled() == 2 * EARNING


@pytest.mark.parametrize("command, comes_to", [("a message", ("yes", "running")), ("Stop", ("no", "stopped"))], ids=["message", "stop"])
def test_what_the_advocate_sends_while_nm_works_is_taken_in_first_and_the_work_then_goes_on_at_once_or_stops(protected_queue, monkeypatch, command, comes_to):
    """Without this, work that met a message at the wrong moment lay idle until its hold ran out, for up to two minutes."""
    store, _, witness = protected_queue
    account, taken_in, commit = identifiers.new("user"), threading.Event(), witness.commit
    sent = store.send(account=account, matter="new", words=SAID, expected_revision=0, request=identifiers.new("request"))
    hold = store.claim(account=account, turn=sent["turn"], worker=identifiers.new("job"), seconds=120)["hold"]

    def slowly(scope, expected, operation, payload):
        if operation.startswith("work-result/"):
            taken_in.set()
            time.sleep(0.3)
        return commit(scope, expected, operation, payload)

    monkeypatch.setattr(witness, "commit", slowly)
    about = dict(account=account, matter=sent["matter"], request=identifiers.new("request"))
    writes = threading.Thread(target=(lambda: store.stop(**about)) if command == "Stop" else
                              (lambda: store.send(**about, words="He has the keys.", expected_revision=1)))
    writes.start()
    assert taken_in.wait(20)
    answer = store.renew(account=account, turn=sent["turn"], hold=hold, seconds=120)
    writes.join(20)
    assert (answer["held"], answer["state"]) == comes_to
    began = time.monotonic()
    assert store.renew(account=account, turn=sent["turn"], hold=hold + 1, seconds=120)["held"] == "no"
    assert time.monotonic() - began < 0.5, "nothing is being taken in now, so a worker that has not got the turn is told at once"


def test_go_on_without_that_can_be_said_with_the_questions_own_button_and_a_later_answer_is_work_of_its_own(tmp_path):
    """The work that asked, and the first answer to it, take one unit of the allowance. What comes to the question later is a piece of work like any other."""
    lead = Scripted(in_order(first(WHEN["question"], form="question"), short(open_questions=[open_still("M2", GO_ON, "M3")]),
                             short("He has had it since 14 November 2026 [M5].", resolutions=[{"question": "M2", "answer": "M5"}])))
    with own_worker(tmp_path, lead, reader(*[decision("neutral")] * 3)) as own:
        asked_in = own.send(SAID)
        assert own.after(2)[0] == WHEN["question"]
        goes_on_in = own.send("Go on without the date.", 1, "M2")
        assert own.after(4) == (OWED, EARNING)
        answered_in = own.send("On 14 November 2026.", 3, "M2")
        assert own.after(6)[1] == 2 * EARNING
        assert {turn: _unit(own, turn) for turn in (asked_in, goes_on_in, answered_in)} == {
            asked_in: (asked_in, "M4"), goes_on_in: (asked_in, "M4"), answered_in: (answered_in, "M6")}


def test_work_that_ended_with_the_first_answer_is_earlier_work_once_a_later_one_comes():
    turn = Turn(in_order(part(), first(WHEN["question"], form="question")), words=SAID)
    assert _run(turn, reader(*passes(), decision("neutral")))["entry"] == "M3"
    answers(turn, "M3", "Go on without it.", short(open_questions=[open_still("M3", GO_ON, "M4")]))
    assert _run(turn, reader(*passes()))["entry"] == "M5", "it ends the work that was shown in parts, so it waits for its reading"
    assert [(one["number"], one["earlier"]) for one in _board(turn)["work"]] == [(5, False), (2, False)]
    answers(turn, "M3", "On 14 November 2026.", short())
    assert _run(turn, reader())["entry"] == "M7", "and this is no part of that work any more"
    assert [(one["number"], one["earlier"]) for one in _board(turn)["work"]] == [(7, False), (5, True), (2, True)]


@contextmanager
def on_supplied_law(tmp_path):
    """A matter with a paper that is to be relied on as law, and the lead that warns of it, for the advocate's assurance."""
    holding.make(tmp_path / "holding")
    with _exercise(tmp_path, (REPLACEMENT,)) as case:
        library, receipt = Library(case.store, tmp_path / "holding", meaning=holding.Meanings()), []
        scope = _start(case, REPLACEMENT)
        _append(case, scope, REPLACEMENT)
        assert case.store.paper_finalise(**scope, request=identifiers.new("request"))["state"] == "cleared"
        matter = case.store.paper_submit(**scope, request=identifiers.new("request"), words="Can you rely on this order?")["matter"]
        whose = dict(account=case.account, matter=matter)

        def warns(call):
            if not call["rounds"]:
                return asks(_admit("D1.1", basis="assurance"))
            receipt[:] = call["rounds"][0]["answers"][-1]["words"].splitlines()[-2:]
            return first("\n\n".join(receipt), form="question", holds=["law"])

        def sends(words, revision, answers=None):
            case.store.send(**whose, words=words, answers=answers, expected_revision=revision, request=identifiers.new("request"))

        def work(script, *readings):
            lead, checked = Scripted(script), reader(*(readings or [decision("neutral")] * 3))
            runner = Runner(case.store, Engine(case.store, lead, library, Checks(case.store), GoOn(case.store), reviewer=checked), wait=0)
            while one := runner.next_work():
                one.do()
            assert case.store.open(**whose)["turn"] == "done"
            return lead

        def admits(acknowledgement, *then, readings=()):
            lead = work(in_order(asks(_admit("D1.1", basis="assurance", acknowledgement=acknowledgement)), *then), *readings)
            told = lead.given[1]["rounds"][0]["answers"][0]["words"]
            return f"the question and answer {acknowledgement} link" in told
        yield SimpleNamespace(store=case.store, whose=whose, warns=warns, receipt=receipt, sends=sends, work=work, admits=admits)


@pytest.mark.parametrize("with_the_button", [False, True])
def test_an_assurance_on_supplied_law_counts_only_while_it_is_the_last_word_on_its_warning(tmp_path, with_the_button):
    with on_supplied_law(tmp_path) as case:
        whose, receipt, sends, work, admits = case.whose, case.receipt, case.sends, case.work, case.admits
        work(case.warns)
        sends(receipt[1], 1)
        sends("No. Go on without it.", 3, "M2")
        assert not admits("M3", short("Then I leave it out [M4].", open_questions=[open_still("M2", GO_ON, "M4")]))
        sends("What does the order say?", 4)
        assert not admits("M3", short("I have left it out [M4].")), "their last word was to go on without it"
        sends(receipt[1], 6)

        def relies(label, answer=None):
            links = [{"question": "M2", "answer": answer}] if answer else []
            return json.dumps(json.loads(hand_in(f'It says to "preserve the original register" [{label}].')) | {
                "projection": {"resolutions": links}, "lines": [{"source": label, "text": "preserve the original register"}]})

        def takes_it_back(call, before=[]):
            before or before.append(sends("No. I take that back.", 8, "M2"))
            return relies("S1.1", "M8")
        left = iter([asks(_admit("D1.1", basis="assurance", acknowledgement="M8")), takes_it_back, takes_it_back,
                     short("Then I leave it out [M9].", open_questions=[open_still("M2", GO_ON, "M9")])])
        lead = work(lambda call: one(call) if callable(one := next(left)) else one)
        noted = "\n".join(words for one in lead.given[-1]["rounds"] for words in one["then"])
        assert "is relied on only after the advocate has answered NM's warning question" in noted, "taken back while NM was at work"
        assert not case.store.supplied_current(**whose)["passages"]
        sends(receipt[1], 9, "M2" if with_the_button else None)
        read = [asks(SUPPLIED_SEARCH, exact(label="S2.1")), _eligible("S2.1")]
        # Sent as the answer, it is linked already. Simply typed, NM's reply has to link it before it may rely on the paper.
        assert admits("M11", *([] if with_the_button else [relies("S2.1")]), relies("S2.1", "M11"), readings=read)
        assert [one["label"] for one in case.store.supplied_current(**whose)["passages"]] == ["S2.1"]
        sends("Say that again.", 11)
        work(in_order(relies("S2.1")), *read)
        sends(receipt[1], 13)
        assert not admits("M15", short("You have said so already [M11].")), "the warning is settled, and stays so"


# ------------------------------------------------------------------- CR-14 and CR-15, what NM does with an answer, and with none ---


def settled(question, answer):
    return {"resolutions": [{"question": question, "answer": answer}]}


def test_14_1_14_2_14_7_14_10_an_answer_is_kept_beside_its_question_until_a_reply_of_nms_says_that_it_settles_it():
    turn = asked(WHEN)
    answers(turn, "M3", "It was in November 2026.", short())
    assert on_the_board(turn) == [(3, ANSWERED, 4)] and not waits(turn), "it is still there, with its answer, and NM waits for none"
    assert _run(turn, reader())["entry"] == "M5" and on_the_board(turn) == [(3, ANSWERED, 4)], "that the reply says nothing of it settles nothing"
    answers(turn, "M3", "On 14 November 2026.", short(**settled("M3", "M6")))
    assert on_the_board(turn) == [(3, ANSWERED, 6)] and _run(turn, reader())["entry"] == "M7" and on_the_board(turn) == [] and not waits(turn)
    assert f"NM question [M3], still open: [M6] was sent as its answer:\n{WHEN['question']}" in view(turn)
    with pytest.raises(Failure, match="handover.refused"):
        answers(turn, "M3", "No, on 21 November 2026.")


@pytest.mark.parametrize("why", STAYS_OPEN)
def test_14_3_to_14_6_14_12_a_reply_says_why_a_question_stays_open_and_a_later_answer_still_reaches_it(why):
    turn = asked(WHEN)
    answers(turn, "M3", "That cannot be said just now.", short(open_questions=[open_still("M3", why, "M4")]))
    assert _run(turn, reader())["entry"] == "M5" and on_the_board(turn) == [(3, why, 4)]
    assert waits(turn) == (why == FINDING_OUT), "an answer is still to come only where somebody is finding out"
    follow(turn, "Was the notice good?", first("It was, if it gave him fifteen days [M1].", form="short answer", holds=["advice"]))
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M7" and on_the_board(turn) == [(3, why, 4)], "it stays as it is while nothing is said of it"
    assert f"NM question [M3], still open: {why} [M4]:\n{WHEN['question']}" in view(turn)
    assert f"Earlier NM question [M3], still open: {why} [M4]." in given(checked, 1)
    answers(turn, "M3", "On 14 November 2026.", short(**settled("M3", "M8")))
    assert _run(turn, reader())["entry"] == "M9" and on_the_board(turn) == [] and not waits(turn)


def test_15_1_one_question_is_answered_in_turn_with_each_reason_for_no_answer_and_then_with_the_answer():
    turn, place = asked(WHEN), 3
    for words, why in (("My clerk is finding out.", FINDING_OUT), ("He does not remember.", "the client does not know"),
                       ("The receipt is lost.", "the paper is lost or never was"), ("He would rather not say.", "the client would rather not say"),
                       ("He still says no.", "the client would rather not say")):
        answers(turn, "M3", words, short(open_questions=[open_still("M3", why, f"M{place + 1}")]))
        assert _run(turn, reader())["entry"] == f"M{place + 2}" and on_the_board(turn) == [(3, why, place + 1)] and waits(turn) == (why == FINDING_OUT)
        place += 2
    answers(turn, "M3", "On 14 November 2026.", short(**settled("M3", "M14")))
    assert _run(turn, reader())["entry"] == "M15" and on_the_board(turn) == []
    assert [one[0] for one in said(turn) if one[1] == "question"] == ["M3"], "it was never put a second time"


@pytest.mark.parametrize("why", [one for one in (ANSWERED, *STAYS_OPEN) if one != GO_ON])
def test_nm_does_not_press_a_question_that_it_has_had_something_on_is_not_put_again_in_the_same_words(why):
    turn = asked(WHEN)
    answers(turn, "M3", "That cannot be said just now.", short(**({} if why == ANSWERED else {"open_questions": [open_still("M3", why, "M4")]})))
    assert _run(turn, reader())["entry"] == "M5"
    follow(turn, "Now tell me by when he had to leave.", first(WHEN["question"], form="question"), short())
    assert _run(turn, reader())["entry"] == "M7" and "The same question [M3] is already saved." in told(turn) and on_the_board(turn) == [(3, why, 4)]


@pytest.mark.parametrize("holds, left", [([], [3, 7]), (["advice"], [3, 7]), ([], [7])], ids=["shown at once", "shown once read", "after it was settled"])
def test_what_does_not_fit_an_answer_is_asked_at_once_and_a_slip_in_asking_it_goes_back_to_the_lead(holds, left):
    turn = asked(WHEN)
    answers(turn, "M3", "On 14 November 2026.", short(**(settled("M3", "M4") if left == [7] else {})))
    assert _run(turn, reader())["entry"] == "M5"
    slip, right = (first(f"You said 14 November [M4], and his book has 21 November [{named}]. What would show which is right?", form="question", holds=holds,
                         reopens="M3", conflict="M6") for named in ("M6", "M3, M6"))
    follow(turn, "The postman's book has 21 November 2026.", *([slip, slip, right, right] if holds else [slip, right]))
    assert _run(turn, reader(*[decision("neutral")] * 2))["entry"] == "M7", told(turn)
    assert "no later cited advocate message reopens an answered question. Use the existing answer or identify the new conflicting input" in told(turn)
    assert [one[0] for one in on_the_board(turn)] == left and said(turn)[-1][1] == "question"


@pytest.mark.parametrize("holds", [[], ["advice"]], ids=["shown at once", "shown once it has been read"])
def test_a_question_that_is_nms_whole_reply_says_too_what_became_of_the_one_before_it(holds):
    turn = Turn(in_order(first(WHEN["question"], form="question")), words=SAID)
    assert _run(turn, reader())["entry"] == "M2"
    then = first(MONTHS["question"], form="question", holds=holds, projection=settled("M2", "M3"))
    answers(turn, "M2", "On 14 November 2026.", then, then)
    assert _run(turn, reader(decision("neutral")))["entry"] == "M4", told(turn)
    assert on_the_board(turn) == [(4, None, None)] and waits(turn), "so the board has what NM waits for, and not what it has"


def test_14_10_a_question_stays_where_the_work_on_its_answer_is_stopped():
    turn = asked(WHEN)
    answers(turn, "M3", "On 14 November 2026.")
    turn.store.stop(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
    assert turn.page()["turn"] == "stopped" and on_the_board(turn) == [(3, ANSWERED, 4)]


@pytest.mark.parametrize("words", ["I do not know.", "My client would rather not say.", "Go on without it.", "That settles it."])
def test_14_11_code_says_nothing_of_a_question_from_the_words_of_its_answer(words):
    turn = asked(WHEN)
    answers(turn, "M3", words, short(**settled("M3", "M4")))
    assert on_the_board(turn) == [(3, ANSWERED, 4)] and not waits(turn)
    assert _run(turn, reader())["entry"] == "M5" and len(turn.model.given) == 1 and on_the_board(turn) == [], "what it comes to is NM's to say"


def test_14_8_a_question_that_was_answered_before_this_stays_answered(tmp_path):
    lead = Scripted(in_order(first(WHEN["question"], form="question"), short(), short()))
    with own_worker(tmp_path, lead, reader(*[decision("neutral")] * 3)) as own:
        def stands():
            [listed] = own.store.list(account=own.account)["matters"]
            whose = SimpleNamespace(store=own.store, account=own.account, matter=listed["matter"])
            return own.store.conversation(account=own.account, matter=whose.matter).get("questions"), on_the_board(whose), listed["question_waiting"]
        own.send(SAID)
        assert own.after(2)[0] == WHEN["question"]
        own.send("On 14 November 2026.", 1, "M2")
        assert own.after(4)[0] == OWED and stands()[0] == [{"question": "M2", "stands": ANSWERED, "said_in": "M3"}]
        own.kept._database.write(lambda db: db.execute("DELETE FROM question_standing"))
        assert stands() == ([{"question": "M2", "stands": "settled", "said_in": "M3"}], [], False)
        with pytest.raises(Failure, match="handover.refused"):
            own.send("No, on 21 November 2026.", 3, "M2")
        own.send("What is owed?", 3)
        assert own.after(6)[0] == OWED and "NM question [M2], answered by [M3]:" in "\n\n".join(lead.given[-1]["material"])


def test_14_5_a_second_answer_reaches_a_question_while_nm_is_still_at_work_on_the_first(tmp_path):
    """Through NM's own queue, which looks at each message before it takes it in."""
    def writes_again(call, before=[]):
        before or before.append(own.send("No, on 21 November 2026.", 3, "M2"))
        return short("He has had it since 21 November 2026 [M4].", **settled("M2", "M4"))
    script = iter([first(WHEN["question"], form="question"), writes_again, writes_again])
    lead = Scripted(lambda call: one(call) if callable(one := next(script)) else one)
    with own_worker(tmp_path, lead, reader(*[decision("neutral")] * 3)) as own:
        own.send(SAID)
        assert own.after(2)[0] == WHEN["question"]
        own.send("On 14 November 2026.", 1, "M2")
        assert own.after(5)[0].startswith("He has had it since 21 November 2026")
        [listed] = own.store.list(account=own.account)["matters"]
        assert on_the_board(SimpleNamespace(store=own.store, account=own.account, matter=listed["matter"])) == []


def test_what_an_answer_leaves_open_is_told_with_the_leads_own_account_of_the_issue():
    turn = Turn(in_order(shows(UNDERSTOOD, WHEN), keeps(note("The date on which the notice reached him.", "M3", kind="a gap")), full()), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M4"

    def marked():
        return [one.get("look_again") for one in account(turn)["entries"]]
    answers(turn, "M3", "He does not remember.", keeps(note("Who took the notice in.", "M3", kind="a gap")),
            short(open_questions=[open_still("M3", "the client does not know", "M5")]))
    assert marked() == [["[M3] has been answered since, in [M5]"]]
    assert _run(turn, reader(*passes()))["entry"] == "M6", told(turn)
    turn.turn = turn.write("What do we do about it?")["turn"]
    assert marked() == [["[M3] is still open: the client does not know [M5]"], None], "what was kept with that answer in hand knows it"


# ---------------------------------------------------------------------------------------------------------------- on the page ---


@contextmanager
def _on_the_page(tmp_path, monkeypatch, width, height, *script, read=()):
    """An advocate at NM's page, as wide as is asked. `says` sends a message as they would, `works` lets NM answer it, and `board` opens or folds the
    board where there is no room for both. `read` is what NM's independent reader answers."""
    with _exercise(tmp_path) as case:
        runner = Runner(case.store, _engine(case.store, Scripted(in_order(*script)), reader(*read)), wait=0)
        with _served_live(case, monkeypatch) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, _, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            page.set_default_timeout(10_000)

            def board(shown=True):
                fold = page.locator("#board-fold")
                if width < 640 and fold.is_visible() and fold.get_attribute("aria-expanded") != str(shown).lower():
                    fold.click()

            def says(words):
                board(shown=False)
                _type(page, words)
                expect(page.locator(".yours .words").last).to_have_text(words)

            def works(answered):
                runner.next_work().do()
                expect(page.locator(".nms .reply").last).to_contain_text(answered)
                board()

            def section(name):
                return page.locator("#board section", has=page.get_by_role("heading", name=name, exact=True))

            def entries():
                [listed] = case.store.list(account=case.account)["matters"]
                return case.store.conversation(account=case.account, matter=listed["matter"])["entries"]
            yield SimpleNamespace(page=page, board=board, says=says, works=works, awaited=section("Questions awaiting an answer"),
                                  left=section("Questions left open"), entries=entries)
            assert not errors
            context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])
def test_13_3_the_board_says_why_a_question_is_left_open_and_it_can_still_be_answered_there(tmp_path, monkeypatch, width, height):
    with _on_the_page(tmp_path, monkeypatch, width, height, first(ASKING, form="short answer", questions=[WHEN, MONTHS]),
                      short(open_questions=[open_still("M3", GO_ON, "M5")]),
                      short("So he has had it since 14 November 2026 [M7].", **settled("M3", "M7"))) as nm:
        nm.says(SAID)
        nm.works(MONTHS["question"])
        expect(nm.awaited.locator("li")).to_have_count(2)
        expect(nm.left).to_have_count(0)
        nm.says("Go on without the date. What is owed?")
        nm.works(OWED[:20])
        expect(nm.awaited.locator("li")).to_have_count(1)
        expect(nm.left.locator("li")).to_have_count(1)
        expect(nm.left.locator("li")).to_contain_text(WHEN["question"])
        expect(nm.left.locator(".dispute-marks")).to_have_text("Still missing: you said to go on without it (your message).")
        _screenshot(nm.page, f"cr13-left-open-{width}")
        nm.left.get_by_role("button", name="Answer this question").click()
        nm.says("It reached him on 14 November 2026.")
        nm.works("So he has had it since 14 November 2026")
        expect(nm.left).to_have_count(0)
        expect(nm.awaited.locator("li")).to_have_count(1)
        assert nm.entries()[6]["answers"] == "M3"


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])
def test_14_2_14_4_the_board_keeps_a_question_until_nm_says_that_it_is_settled_and_opens_the_message_that_was_its_answer(tmp_path, monkeypatch, width, height):
    goes_on = "The rent he owes does not turn on it."
    with _on_the_page(tmp_path, monkeypatch, width, height, first(ASKING, form="short answer", questions=[WHEN, MONTHS]),
                      short(goes_on, open_questions=[open_still("M3", FINDING_OUT, "M5")]),
                      short(goes_on, open_questions=[open_still("M4", "the client would rather not say", "M7")]),
                      short("So he owes it for May, June and July [M9].", **settled("M4", "M9"))) as nm:
        nm.says(SAID)
        nm.works(MONTHS["question"])
        nm.awaited.locator("li", has_text=WHEN["question"]).get_by_role("button", name="Answer this question").click()
        nm.says("My clerk is asking the postman.")
        nm.board()
        expect(nm.left.locator(".dispute-marks")).to_have_text("You answered it (your message). NM has not said yet whether that settles it.")
        _screenshot(nm.page, f"cr14-answered-{width}")
        nm.works(goes_on)
        expect(nm.left).to_have_count(0)
        expect(nm.awaited.locator("li")).to_have_count(2)
        expect(nm.awaited.locator(".dispute-marks")).to_have_text("Somebody is finding out (your message).")
        nm.awaited.locator("li", has_text=MONTHS["question"]).get_by_role("button", name="Answer this question").click()
        nm.says("My client would rather not say.")
        nm.works(goes_on)
        expect(nm.awaited.locator("li")).to_have_count(1)
        expect(nm.left.locator(".dispute-marks")).to_have_text("Still missing: the client would rather not say (your message).")
        _screenshot(nm.page, f"cr15-still-missing-{width}")
        nm.left.get_by_role("button", name="your message").click()
        expect(nm.page.locator("#entry-7")).to_be_focused()
        nm.board()
        nm.left.get_by_role("button", name="Answer this question").click()
        nm.says("He has told me now: for May, June and July.")
        nm.works("So he owes it for May, June and July")
        expect(nm.left).to_have_count(0)
        assert [one.get("answers") for one in nm.entries() if one["whose"] == "message"] == [None, "M3", "M4", "M4"]
