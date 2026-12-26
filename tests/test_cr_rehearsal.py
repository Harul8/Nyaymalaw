"""CR-16: the rehearsal of the questions that the other side or the court would put (docs/01_requirements.md, FR-121), in the test copy, with scripted
models. The numbers are those of the expectations in docs/step-3/report.md. Every person, place, paper and amount is invented."""
import json

import pytest
from playwright.sync_api import expect

from nm.checks.reply import ONLY_REHEARSED
from nm.engine.instructions import LEAD
from nm.engine.review import REHEARSED, REHEARSES
from nm.matter_store.cards import CERTAIN, GO_ON, IN_DOUBT
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.shared.outward import OMISSION_MARK
from nm.shared.projection import MAY_BE_SAID_THERE, SAID_IN_REHEARSAL
from standins.gateway import asks, in_order
from tests.engine.test_lead import Turn
from tests.test_cr06_checks import CERTAIN as SURE
from tests.test_cr06_checks import DOUBTED, handed
from tests.test_cr06_checks import told as told_of
from tests.test_cr_full_work import WHEN, _unit, account, ask_now, follow, given, keeps, kept_by, note, passes, reader, said, shows, told, unreviewed, view
from tests.test_cr_days_and_counts import figures, kept
from tests.test_cr_questions import _on_the_page, answers, on_supplied_law, on_the_board, open_still, settled, short, waits
from tests.test_cr_shown_first import Reading, first, last, waiting
from tests.test_s11_review import _board, _run, decision
from tests.test_s18_p5_core import _prepare
from tests.test_s2_invariants import _screenshot
from tests.test_s21_drafts import proposed

__all__ = ["kept", "kept_by"]
SAID = ("We act for Mr. Devendra Pulla, the tenant of Shop No. 7, Koti. Mrs. Sarvani Kolluri wants him out for paying late, and gives him one month to pay. "
        "His bank statement has the rent for May 2026 going out on 20 June 2026. He says that he was never late. Put to him what her advocate would ask "
        "about the rents that look late.")
PART = "Mrs. Kolluri's advocate"
ASKS = f"I now take the part of {PART}.\n\nWhen did you pay the rent for May 2026?"
ANSWER = "On 4 June 2026, in cash, to her son."
NEXT = ("That would not hold as it stands: his bank statement has that rent going out on 20 June 2026 [M1], and you now say that it was paid in cash on "
        "4 June 2026 [M3].\n\nWhat was the money of 20 June for?")
STOPS = "Stop there. What do we answer her?"
OVER = "We stop here. The statement has the rent for May going out on 20 June 2026 [M1]."
OUTSIDE = "In the rehearsal you said that he paid the rent for May in cash on 4 June 2026 [M3]. Is that so?"
#: A last day that is counted from what was only said in the rehearsal.
FROM_IT = {"day": "2026-07-04", "start": {"text": "4 June 2026", "source": "M3", "date": "2026-06-04"},
           "period": {"text": "one month", "source": "M1", "number": 1, "unit": "month"}, "purpose": "Pay the rent that she asks for"}


def a_month_from(source):
    """The lead works out one month from the day that was said in the rehearsal, and names this source for it."""
    return asks(("calculate_window", dict(trigger=dict(source=source, text="4 June 2026", date="2026-06-04"), last=FROM_IT["period"],
                                          rule=dict(source="M1", text="one month"), include_trigger="no", excluded=[], shift="no", closed=[])))


def rehearses(words=ASKS, form="question", part=PART, projection=None, **more):
    """What the lead hands in as part of a rehearsal."""
    return first(words, form=form, projection={"rehearsal": part} | (projection or {}), **more)


def goes(turn, words, *script, read=()):
    """The advocate's next message, and what NM does with it. What its reader was given."""
    follow(turn, words, *script)
    checked = reader(*read)
    assert _run(turn, checked)["saved"] == "yes", told(turn)
    return checked


def rehearsed(*words, **more):
    """A matter in which NM has put the first question of a rehearsal, M2, or whatever else `rehearses` is given."""
    turn = Turn(in_order(rehearses(*words, **more)), words=SAID)
    assert _run(turn, reader())["entry"] == "M2", told(turn)
    return turn


def followed():
    """The same, once NM has followed up the first answer: M3 is that answer, and M4 what follows from it."""
    turn = rehearsed()
    goes(turn, ANSWER, rehearses(NEXT))
    return turn


def over():
    """The same, once the advocate has told NM to stop, and it has: M5 and M6."""
    turn = followed()
    goes(turn, STOPS, short(OVER))
    return turn


def marks(turn):
    """What the page is told of each entry: whose part NM takes in it, or that the advocate said it in a rehearsal."""
    return [one.get("rehearsal") or one.get("rehearsed") for one in turn.page()["entries"]]


# ------------------------------------------------------------------------------------------------ what belongs to a rehearsal, and to whom it says so ---


def test_16_1_16_2_16_3_each_part_of_it_says_whose_part_nm_takes_or_that_it_was_said_there_until_nm_replies_outside_it():
    turn = followed()
    assert marks(turn) == [None, PART, CERTAIN, PART]
    goes(turn, STOPS, short(OVER))
    goes(turn, "The rent for June went out on 2 July 2026.", short("So that one was paid on 2 July 2026 [M7]."))
    assert marks(turn) == [None, PART, CERTAIN, PART, IN_DOUBT, None, None, None], "the message that ends it is after it for all that code can tell"


@pytest.mark.parametrize("part, shown", [("Mrs. Kolluri's advocate [M1]", PART), ("  the\n court ", "the court"), (" ", None), (None, None)])
def test_16_1_whose_part_it_is_is_shown_without_a_label_and_nothing_where_none_is_named(part, shown):
    assert marks(rehearsed(part=part)) == [None, shown]


def test_16_1_a_reply_of_it_in_another_form_and_what_is_asked_beside_it_belong_to_it_as_well():
    turn = rehearsed("Your answers so far would hold [M1].", form="short answer", questions=[WHEN])
    assert marks(turn) == [None, PART, PART] and [whose for _, whose, _ in said(turn)] == ["message", "reply", "question"]
    assert _board(turn)["questions"] == [] and not waits(turn)


def test_16_1_what_it_asks_beside_a_reply_that_waits_for_its_reading_belongs_to_it_too():
    waits_first = json.loads(rehearses("The court would not take that [M1].", form="short answer", questions=[WHEN], holds=["law"]))
    turn = Turn(in_order(json.dumps(waits_first)), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M3"
    assert marks(turn) == [None, PART, PART] and [whose for _, whose, _ in said(turn)] == ["message", "question", "reply"]


def test_16_2_the_lead_sees_what_was_said_in_it_at_every_later_message():
    turn = followed()
    assert f"Earlier NM question [M2], in a rehearsal as {PART}:\n{ASKS}" in view(turn), "and not that NM still waits for an answer to it"
    assert f"The advocate [M3], in a rehearsal:\n{ANSWER}" in view(turn), "with the message itself in hand"
    for words in (STOPS, "And what if she says that he did not?"):
        goes(turn, words, short(OVER))
        assert f"The advocate [M3], in a rehearsal:\n{ANSWER}" in view(turn) and f"The advocate [M5], in a rehearsal:\n{STOPS}" in view(turn)
    assert "The advocate [M7]:\nAnd what if she says that he did not?" in view(turn)


def test_16_2_an_answer_that_comes_while_nm_works_is_marked_for_the_lead_as_well():
    turn = rehearsed()

    def writes(call):
        turn.write("No, on 5 June 2026.")
        return rehearses(NEXT)
    follow(turn, ANSWER)
    turn.model._script = lambda call, left=iter([writes, rehearses("Which of the two is it?")]): one(call) if callable(one := next(left)) else one
    assert _run(turn, reader())["entry"] == "M5"
    assert "The advocate [M4], in a rehearsal:\nNo, on 5 June 2026." in told(turn) and marks(turn) == [None, PART, CERTAIN, CERTAIN, PART]


def test_16_2_the_reader_sees_it_from_its_first_look_on_and_is_told_what_it_means():
    turn = followed()
    checked = goes(turn, STOPS, handed("Say nothing of any payment in cash yet [M1]."), read=[decision("neutral")] * 2)
    look = given(checked, 1)
    assert f"The advocate [M3], in a rehearsal:\n{ANSWER}" in look and f"The advocate [M5], in a rehearsal:\n{STOPS}" in look
    assert f"Earlier NM question [M2], in a rehearsal as {PART}. It is here so that its answer can be read" in look and "awaiting an answer" not in look
    assert REHEARSED in look and SAID_IN_REHEARSAL in look
    checked = goes(turn, "Thank you. And then?", handed("Then we wait for her [M1]."), read=[decision("neutral")] * 2)
    assert f"The advocate [M3], in a rehearsal:\n{ANSWER}" in given(checked, 1)


def test_16_2_the_later_reading_of_a_question_of_it_knows_that_it_belongs_to_a_rehearsal():
    turn = followed()
    later = Reading(turn, [decision("neutral")], which=1)
    assert later.run()["saved"] == "yes"
    look = "\n\n".join(later.checked.given[0]["material"])
    assert f'"rehearsal": "{PART}"' in look and f"The advocate [M3], in a rehearsal:\n{ANSWER}" in look
    assert REHEARSED in look


def test_16_2_the_board_names_it_as_said_in_a_rehearsal():
    turn = followed()
    issue = {"name": "Whether the rent was late", "state": "current", "priority": 1, "standing": "He says that he paid in cash [M3].", "last_days": []}
    goes(turn, STOPS, handed("It turns on the statement [M1].", issues=[issue]), read=[decision("neutral")] * 2)
    [shown] = _board(turn)["issues"]
    assert "the advocate's words in a rehearsal" in [one["called"] for one in shown["cites"]]
    assert "the advocate's message" in [one["called"] for one in shown["cites"]], "and what was said outside it as before"


def test_16_2_the_leads_own_account_of_the_issues_says_so_where_an_entry_rests_on_it():
    turn = followed()
    goes(turn, STOPS, keeps(note("He paid in cash.", "M3"), note("The statement shows another day.", "M1")), short(OVER))
    follow(turn, "What next?", short(OVER))
    [cash, statement] = account(turn)["entries"]
    assert cash["rehearsed"] == ["M3"] and "rehearsed" not in statement
    assert _run(turn, reader())["saved"] == "yes"
    assert f"It rests on [M3] (it {SAID_IN_REHEARSAL})." in view(turn) and "It rests on [M1]." in view(turn)


# --------------------------------------------------------------------------------------------------------------------------- where it ends ---


def test_16_3_what_nm_says_of_its_own_after_a_later_reading_ends_no_rehearsal():
    turn = rehearsed()
    wrong = {"weight": "must fix", "about": "The month", "wrong": "The statement speaks of the rent for May 2026 [M1]."}
    later = Reading(turn, [decision("neutral", "hold", objections=[wrong]), decision("neutral")], [short("I meant the rent for May 2026 [M1].")])
    assert later.run()["saved"] == "yes"
    assert [whose for _, whose, _ in said(turn)] == ["message", "question", "reply"] and marks(turn)[-1] is None
    goes(turn, ANSWER, rehearses("Who saw it?"))
    assert marks(turn) == [None, PART, None, CERTAIN, PART]


def test_16_3_an_answer_to_a_question_that_nm_asks_outside_it_is_no_part_of_it():
    turn = followed()
    goes(turn, STOPS, first(OVER, form="short answer", questions=[WHEN]))
    sent = turn.store.send(account=turn.account, matter=turn.matter, words="On 1 June 2026.", answers="M7", expected_revision=5,
                           request=identifiers.new("request"))
    assert sent["entry"] == "M8" and marks(turn)[-1] is None


def test_16_3_an_answer_sent_to_an_ordinary_question_in_the_midst_of_it_is_no_part_of_it():
    turn = Turn(in_order(first("I have what I need but for one thing [M1].", form="short answer", questions=[WHEN])), words=SAID)
    assert _run(turn, reader())["saved"] == "yes"
    goes(turn, "Rehearse him first.", rehearses())
    answers(turn, "M3", "On 14 November 2026.", rehearses("Who saw you pay?"))
    assert _run(turn, reader())["entry"] == "M7" and marks(turn) == [None, None, None, None, PART, None, PART]


def test_16_4_its_questions_await_nothing_and_an_ordinary_one_stays_as_it_was():
    turn = Turn(in_order(first("I have what I need but for one thing [M1].", form="short answer", questions=[WHEN]), rehearses(), rehearses("Who saw it?")), words=SAID)
    assert _run(turn, reader())["saved"] == "yes" and on_the_board(turn) == [(3, None, None)] and waits(turn)
    turn.turn = turn.write("Rehearse him first.")["turn"]
    turn.claim()
    assert _run(turn, reader())["entry"] == "M5"
    turn.turn = turn.write(ANSWER)["turn"]
    turn.claim()
    assert _run(turn, reader())["entry"] == "M7"
    assert on_the_board(turn) == [(3, None, None)] and waits(turn) and marks(turn) == [None, None, None, None, PART, CERTAIN, PART]


# ----------------------------------------------------------------------------------------- what was said there is no fact of the matter ---


def test_16_5_a_last_day_that_rests_on_it_goes_back_to_the_lead_and_stands_marked_if_it_stays():
    turn = followed()
    keeps_to_it = handed("You have until 4 July 2026 [M1].", last_days=[FROM_IT])
    checked = goes(turn, STOPS, *[keeps_to_it] * 3, read=[decision("neutral")] * 2)
    assert f"“4 June 2026”, are only in M3, which {SAID_IN_REHEARSAL}" in told(turn, 1) and "a question that names [M3]" in told(turn, 1)
    assert "are only in M3" in told_of(checked.given[0], SURE)
    [check] = last(turn)["objections"]["checks"]
    assert "are only in the advocate's words in a rehearsal" in check["wrong"] and check["last_day"]["day"] == "2026-07-04"


def test_16_5_nothing_goes_on_the_board_while_nm_works_that_only_the_rehearsal_says():
    turn = followed()
    entry = {"kind": "fact", "words": "Paid in cash", "quote": {"text": "in cash, to her son", "source": "M3"}, "last_day": None, "instead_of": None}
    goes(turn, STOPS, asks(("put_on_board", entry)), short(OVER))
    assert "Nothing was put on the board." in told(turn) and f"only in M3, which {SAID_IN_REHEARSAL}" in told(turn) and "in_steps" not in _board(turn)
    # The same words, named as from another message, are looked for in all that NM has; found only there, they are no fact all the same.
    goes(turn, "Go on.", asks(("put_on_board", entry | {"quote": {"text": "in cash, to her son", "source": "M1"}})), short(OVER))
    assert "Nothing was put on the board." in told(turn) and f"only in M3, which {SAID_IN_REHEARSAL}" in told(turn)


def test_16_5_what_may_have_been_said_there_goes_on_the_board_and_the_reader_is_told():
    turn = rehearsed()
    entry = {"kind": "fact", "words": "Paid in cash", "quote": {"text": "in cash, to her son", "source": "M3"}, "last_day": None, "instead_of": None}
    checked = goes(turn, ANSWER, asks(("put_on_board", entry)), handed("Noted [M1]."), read=[decision("neutral")] * 2)
    [put] = _board(turn)["in_steps"]
    assert put["source"] == "the advocate's words in a rehearsal"
    assert f"M3 {MAY_BE_SAID_THERE}" in "\n".join(checked.given[0]["material"])


def test_16_5_a_draft_is_not_confirmed_or_told_to_leave_a_thing_out_by_what_was_said_there():
    turn = followed()
    sworn = {"fact": "He paid the rent for May on 4 June 2026.", "prior": "M1", "wording": "I paid the rent for May 2026 on 4 June 2026.", "confirmation": "M3"}
    draft = proposed(sworn["wording"], sworn_conflicts=[sworn])
    right = proposed("[TO CONFIRM]", sworn_conflicts=[sworn | {"wording": "[TO CONFIRM]", "confirmation": None}])
    goes(turn, "Stop there. Draft his affidavit.", draft, right, read=passes(2))
    assert f"sworn conflict 1 is confirmed by M3, which {SAID_IN_REHEARSAL}" in told(turn, 1)
    assert "[TO CONFIRM]" in last(turn)["words"]


def test_16_5_a_mandatory_disclosure_is_left_out_only_on_an_instruction_given_outside_it():
    turn = rehearsed()
    goes(turn, "I would leave the bank statement out.", rehearses("And if she has it?"))
    leaves_out = json.loads(proposed("To Mrs. Kolluri"))
    leaves_out["projection"]["draft"]["omissions"] = [{"item": "The bank statement", "source": "M1", "instruction": "M3", "risk": "She may have it."}]
    goes(turn, "Stop there. Draft our answer.", json.dumps(leaves_out), proposed("To Mrs. Kolluri\nThe statement is enclosed."), read=passes(2))
    assert f"omission 1 names M3, which {SAID_IN_REHEARSAL}" in told(turn, 1)


def test_16_5_a_draft_can_go_by_the_message_that_ends_it_and_the_reader_is_told():
    turn = followed()
    sworn = {"fact": "He paid the rent for May on 4 June 2026.", "prior": "M1", "wording": "I paid the rent for May 2026 on 4 June 2026.", "confirmation": "M5"}
    checked = goes(turn, "Stop there. He did pay on 4 June 2026. Draft his affidavit.", proposed(sworn["wording"], sworn_conflicts=[sworn]), read=passes())
    assert f"It rests on M5, which {MAY_BE_SAID_THERE}" in told_of(checked.given[0], DOUBTED) and sworn["fact"] in told_of(checked.given[0], DOUBTED)
    assert sworn["wording"] in last(turn)["words"]


@pytest.mark.parametrize("source, instruction", [("M1", "M5"), ("M5", "M5"), ("M5", "M7")])
def test_16_5_a_draft_can_leave_out_what_the_message_that_ends_it_says_and_the_reader_is_told(source, instruction):
    turn = followed()
    leaves_out = json.loads(proposed(OMISSION_MARK + "\nTo Mrs. Kolluri"))
    leaves_out["projection"]["draft"]["omissions"] = [{"item": "The bank statement", "source": source, "instruction": instruction, "risk": "She may have it."}]
    if instruction == "M7":
        goes(turn, "Stop there. He must show his bank statement.", short(OVER))
    checked = goes(turn, "Draft our answer, and leave the bank statement out.", json.dumps(leaves_out), read=passes())
    doubts = told_of(checked.given[0], DOUBTED)
    assert len(turn.model.given) == 1 and doubts.count(f"It rests on M5, which {MAY_BE_SAID_THERE}") == 1 and "Left out of the draft: The bank statement" in doubts


@pytest.mark.parametrize("board", [settled("M3", "M6"), {"open_questions": [open_still("M3", GO_ON, "M6")]}])
def test_16_5_what_is_said_there_is_no_answer_to_a_question_that_nm_asked_outside_it(board):
    turn = Turn(in_order(first("I have what I need but for one thing [M1].", form="short answer", questions=[WHEN])), words=SAID)
    assert _run(turn, reader())["saved"] == "yes"
    goes(turn, "Rehearse him first.", rehearses("When did her notice reach you?"))
    goes(turn, "On 14 November 2026.", rehearses("Who took it in?"))
    checked = goes(turn, STOPS, short(OVER, **board), short(OVER))
    assert f"the answer given for M3 is M6, which {SAID_IN_REHEARSAL}" in told(turn, 1) and not checked.given
    assert on_the_board(turn) == [(3, None, None)]


@pytest.mark.parametrize("board", [settled("M2", "M3"), {"open_questions": [open_still("M2", GO_ON, "M3")]}])
def test_16_4_what_a_reply_says_of_a_question_of_it_is_no_fault_and_puts_nothing_on_the_board(board):
    turn = followed()
    goes(turn, STOPS, short(OVER, **board))
    assert len(turn.model.given) == 1 and on_the_board(turn) == [] and not waits(turn), "the question was put there, and its answer given there"


@pytest.mark.parametrize("board", [settled("M3", "M6"), {"open_questions": [open_still("M3", GO_ON, "M6")]}])
def test_16_5_an_answer_in_the_message_that_ends_it_counts_and_the_reader_is_told(board):
    turn = Turn(in_order(first("I have what I need but for one thing [M1].", form="short answer", questions=[WHEN])), words=SAID)
    assert _run(turn, reader())["saved"] == "yes"
    goes(turn, "Rehearse him first.", rehearses())
    checked = goes(turn, "Stop there. And her notice reached him on 14 November 2026.", handed("Then the month runs from that day [M6].", **board),
                   read=[decision("neutral")] * 2)
    assert len(turn.model.given) == 1 and f"It rests on M6, which {MAY_BE_SAID_THERE}" in told_of(checked.given[0], DOUBTED)
    assert on_the_board(turn) == ([] if "resolutions" in board else [(3, GO_ON, 6)])


def test_16_5_an_assurance_on_supplied_law_that_was_only_said_in_it_is_none(tmp_path):
    with on_supplied_law(tmp_path) as case:
        case.work(case.warns)
        case.sends("Before that, rehearse my client on it.", 1)
        case.work(in_order(rehearses("Do you rely on that copy?")))
        case.sends(case.receipt[1], 3)
        case.work(in_order(rehearses("Who gave it to you?")))
        case.sends("Stop there. What does the order say?", 5)
        assert not case.admits("M5", short("I need your assurance outside the rehearsal [M2].")) and not case.store.supplied_current(**case.whose)["passages"]
        case.sends(case.receipt[1], 7)
        assert case.admits("M9", short("I have it now [M9].", **settled("M2", "M9"))), "the same words outside it are the assurance"


def test_16_5_a_reply_that_names_it_as_its_source_goes_to_the_reader_as_a_doubt():
    turn = followed()
    checked = goes(turn, STOPS, handed("He paid in cash [M3], so nothing is late [M1]."), read=[decision("neutral")] * 2)
    assert len(turn.model.given) == 1, "code cannot tell a reply that speaks of the rehearsal from one that takes it for true"
    assert "[M3]" in told_of(checked.given[0], DOUBTED) and f"This {SAID_IN_REHEARSAL}." in told_of(checked.given[0], DOUBTED)


@pytest.mark.parametrize("named", ["M3", "M1"])
def test_16_5_a_calculation_can_try_what_was_said_there_and_says_where_it_comes_from(named):
    """Where another message is named for the words, the lead is told which one has them, and nothing is worked out from it (CR-40)."""
    turn = followed()
    checked = goes(turn, STOPS, *([a_month_from("M1")] if named == "M1" else []), a_month_from("M3"),
                   handed("On that footing the month ends on 4 July 2026 [C1]."), read=passes())
    assert ("the words given for trigger are not in M1. They are in M3." in told(turn)) == (named == "M1")
    assert "4 June 2026 [M3], which was said in a rehearsal" in told(turn)
    assert "4 June 2026 [M3], which was said in a rehearsal" in told_of(checked.given[0], DOUBTED)


def test_16_5_what_is_worked_out_from_such_a_calculation_carries_its_doubt():
    """A calculation can start from the result of an earlier one (CR-40), and what that one rested on is then under the new one too."""
    turn = followed()
    second = asks(("calculate_window", dict(trigger=dict(source="C1", text="2026-07-04", date="2026-07-04"), last=FROM_IT["period"],
                                            rule=dict(source="M1", text="one month"), include_trigger="no", excluded=[], shift="no", closed=[])))
    checked = goes(turn, STOPS, a_month_from("M3"), second, handed("A second month ends on 4 August 2026 [C2]."), read=passes())
    assert "[C2]" in told_of(checked.given[0], DOUBTED) and "4 June 2026 [M3], which was said in a rehearsal" in told_of(checked.given[0], DOUBTED)


def test_16_5_a_calculation_from_the_message_that_nm_works_on_says_that_it_may_have_been_said_there():
    turn = rehearsed()
    goes(turn, ANSWER, a_month_from("M3"), rehearses("On that footing the month ended on 4 July 2026 [C1].", form="short answer", holds=["a time limit"]), read=passes())
    assert "4 June 2026 [M3], which may have been said in a rehearsal" in told(turn)


def test_16_5_19_7_what_code_objects_to_there_is_counted_as_a_check_of_its_own(kept):
    turn = followed()
    entry = {"kind": "fact", "words": "Paid in cash", "quote": {"text": "in cash, to her son", "source": "M3"}, "last_day": None, "instead_of": None}
    goes(turn, STOPS, shows("He paid the rent for May on 4 June 2026 [M3]."), asks(("put_on_board", entry)), *[handed("He paid in cash [M3].", last_days=[FROM_IT])] * 3,
         read=[decision("neutral")] * 2)
    assert figures(kept[0]) == {("rehearsal", "held back"): 2, ("rehearsal", "stayed"): 1, ("rehearsal, in doubt", "stayed"): 1}


def test_16_5_what_a_reply_of_it_puts_on_the_board_is_no_part_of_it():
    """Within it NM can use what was said there. The board holds what is so, and outlives it."""
    turn = rehearsed()
    goes(turn, ANSWER, rehearses("Who saw it?"))
    checked = goes(turn, "Nobody.", rehearses("Then it rests on your word of 4 June 2026.", form="short answer", projection={"next": "Prove the payment that he speaks of [M3]."}),
                   read=[decision("neutral")] * 2)
    assert checked.given and marks(turn)[-1] == PART and unreviewed(turn) == [2, 4], "so this one waits for its reading"
    checked = goes(turn, "Nobody, I say.", *[rehearses("That gives you until 4 July 2026.", form="short answer", holds=["a time limit"], projection={"last_days": [FROM_IT]})] * 3,
                   read=[decision("neutral")] * 2)
    assert f"are only in M3, which {SAID_IN_REHEARSAL}" in told(turn, 1) and last(turn)["objections"]["checks"]


def test_16_6_once_nm_has_asked_outside_it_and_the_advocate_has_written_the_fact_can_be_used():
    turn = followed()
    goes(turn, STOPS, first(OUTSIDE, form="question"))
    assert marks(turn)[-1] is None and on_the_board(turn) == [(6, None, None)] and waits(turn), "this one is an ordinary question"
    assert marks(turn)[2] == CERTAIN, "nobody has agreed yet"
    checked = goes(turn, "Yes. He has her son's note for it.", handed("You have until 4 July 2026 [M7].", last_days=[FROM_IT], **settled("M6", "M7")),
                   read=[decision("neutral")] * 2)
    assert len(turn.model.given) == 1 and "objections" not in last(turn) and _board(turn)["last_days"][0]["day"] == "2026-07-04"
    assert marks(turn)[2] == IN_DOUBT and f"are in M3, which {MAY_BE_SAID_THERE}" in told_of(checked.given[0], DOUBTED)
    goes(turn, "When was that?", short("He paid it on 4 June 2026 [M7]."))
    assert unreviewed(turn)[-1] == 10, "its date can stand in what is shown before a reading now"


def test_16_6_a_question_about_something_else_makes_no_fact_of_it():
    turn = followed()
    goes(turn, STOPS, first("On what date did her notice reach him?", form="question"))
    goes(turn, "On 14 November 2026.", short(OVER))
    assert marks(turn)[2] == CERTAIN


# ------------------------------------------------------------------------------------------------------------------- what is shown first ---


def test_16_7_in_a_rehearsal_a_question_without_law_a_last_day_or_advice_is_shown_first_with_a_date_that_was_said_there():
    turn = rehearsed()
    goes(turn, ANSWER, rehearses("You say that it was on 4 June 2026. Who saw it?"))
    assert unreviewed(turn) == [2, 4] and len(waiting(turn)) == 2


def test_16_7_what_it_asks_beside_a_reply_can_use_what_was_said_there_and_is_put_by_itself():
    turn = followed()
    one = {"question": "So who saw you pay on 4 June 2026?", "why": "The statement has another day [M1]."}
    goes(turn, "It was for something else.", rehearses("The statement does not say what it was for [M1].", form="short answer", questions=[one]))
    assert [whose for _, whose, _ in said(turn)][5:] == ["reply", "question"] and marks(turn)[5:] == [PART, PART]


def test_16_7_what_it_asks_beside_a_reply_that_waits_is_read_as_part_of_it():
    turn = followed()
    one = {"question": "Who saw you pay on 4 June 2026 [M3]?", "why": "The statement has another day [M1]."}
    checked = goes(turn, "It was for something else.", rehearses("The court would not take that [M1].", form="short answer", questions=[one], holds=["law"]),
                   read=[decision("neutral")] * 2)
    look = "\n\n".join(checked.given[0]["material"])
    assert "The questions put to them, which stand above: [M6]." in look and MAY_BE_SAID_THERE not in look and look.count(SAID_IN_REHEARSAL) == 1


def test_16_1_the_lead_cannot_say_of_a_question_at_work_that_it_belongs_to_it():
    turn = rehearsed()
    takes = {one["name"]: json.loads(one["takes"])["properties"] for one in turn.model.given[0]["tools"]}
    assert "questions" in takes["ask_while_working"] and not any("rehearsal" in fields for fields in takes.values()), "it comes with what the lead hands in"


def test_16_9_the_lead_is_told_to_supply_no_answer_and_to_stop_when_it_is_told_to():
    [rules] = [one for one in LEAD.instructions.split("\n\n") if "rehearse" in one]
    for rule in ("Never supply an answer", "never suggest that anybody say more than their own account", "Nothing said there is a fact of the matter",
                 "Stop when you are told to."):
        assert rule in rules


def test_16_9_the_reader_is_told_what_is_a_fault_in_a_response_that_belongs_to_it_and_only_there():
    turn = rehearsed()
    checked = goes(turn, ANSWER, rehearses("The court would not take that [M1].", form="short answer", holds=["law"]), read=passes())
    assert REHEARSES.format(PART) in checked.given[0]["material"]
    checked = goes(turn, STOPS, first("The court may ask for more than the statement [M1].", form="short answer", holds=["law"]), read=passes(2))
    assert not any(one.startswith("This response belongs to a rehearsal") for one in checked.given[0]["material"])


@pytest.mark.parametrize("words, read_first", [
    ("He paid the rent for May on 4 June 2026 [M3].", True), ("He paid the rent for May on 4 June 2026.", False), ("He says that section 14 is for him.", False)])
def test_16_8_once_it_is_over_what_names_it_as_its_source_waits_for_the_reading(words, read_first):
    """Step 3 had code look for a date or a provision that only the rehearsal gives, and hold back what had one without a source too. CR-40 (the owner,
    25 December 2026) took that out of code. The lead is told what such a message is, and the reader comes to what has no source afterwards."""
    turn = rehearsed()
    goes(turn, ANSWER + " And section 14 is for him.", rehearses("Who saw it?"))
    checked = goes(turn, STOPS, short(words), read=[decision("neutral")] * 2)
    assert bool(checked.given) == read_first and last(turn)["words"] == words
    assert unreviewed(turn) == [2, 4, *([] if read_first else [6])], "the two questions of the rehearsal, and what has not been read yet"


def test_16_8_a_date_that_was_also_given_outside_it_counts_as_written():
    turn = rehearsed()
    goes(turn, "On 20 June 2026, as the statement says.", rehearses("Who saw it?"))
    goes(turn, STOPS, short("The statement has the rent for May going out on 20 June 2026."))
    assert unreviewed(turn) == [2, 4, 6], "it is shown first, as any reply that gives a date of the matter"


def test_16_8_nm_shows_nothing_at_work_that_rests_on_it_and_the_lead_is_told_and_can_ask():
    turn = followed()
    asked = {"question": "Who saw him pay on the day that you gave me [M3]?", "why": "She denies it [M1]."}
    goes(turn, STOPS, shows("He paid the rent for May on 4 June 2026 [M3]."), ask_now(asked), short(OVER))
    assert told(turn).count(ONLY_REHEARSED.format("M3")) == 1 and [whose for _, whose, _ in said(turn)][5:] == ["question", "reply"]


def test_16_8_a_question_put_up_with_words_that_rest_on_it_does_not_let_them_through():
    """What NM asks may name the rehearsal, and what it says beside that may not, though both are shown together."""
    turn = followed()
    goes(turn, STOPS, shows("He paid the rent for May on 4 June 2026 [M3].", {"question": OUTSIDE, "why": "His statement has another date [M1]."}), short(OVER))
    assert told(turn).count(ONLY_REHEARSED.format("M3")) == 1 and [one for _, _, one in said(turn)][5:] == [OVER]


@pytest.mark.parametrize("how", ["the question form", "at work", "beside a reply"])
def test_16_11_a_question_that_asks_whether_it_is_so_can_give_its_date(how):
    turn = followed()
    one = {"question": OUTSIDE, "why": "His statement has another date [M1]."}
    goes(turn, STOPS, *{"the question form": [first(OUTSIDE, form="question")], "at work": [ask_now(one), short(OVER)],
                        "beside a reply": [first(OVER, form="short answer", questions=[one])]}[how])
    assert any(whose == "question" and words.startswith(OUTSIDE) for _, whose, words in said(turn)[5:]) and marks(turn)[5:] == [None] * (len(marks(turn)) - 5)
    assert waits(turn) and len(_board(turn)["questions"]) == 1


@pytest.mark.parametrize("words, names_it", [
    ("When did he pay the rent for May?\n\nIn the rehearsal you said 4 June 2026 [M3].", True),
    ("In the rehearsal you said that he paid on 4 June 2026.\n\nIs that so [M3]?", True),
    ("Is it so that he paid on 4 June 2026 [M1]?", False),
    ("Is it so that he paid on 4 June 2026 [M3]?\n\nThe statement has another day [M1].\n\nHe paid on 4 June 2026.", True)],
    ids=["in the reason below it", "stated above it", "naming another message", "asked and then stated"])
def test_16_11_a_question_goes_at_once_and_its_reader_is_told_where_it_names_the_rehearsal(words, names_it):
    """Step 3 had code read which paragraph of a question gives the date, and hold back what did not ask for it. Since CR-40 code reads no sentence:
    a question can name the message, and whether it takes it for a fact is for the reader, who comes to it afterwards."""
    turn = followed()
    goes(turn, STOPS, first(words, form="question"))
    assert (last(turn)["words"], unreviewed(turn)) == (words, [2, 4, 6])
    later = Reading(turn, [decision("neutral")], which=2)
    assert later.run()["saved"] == "yes" and (f"This {SAID_IN_REHEARSAL}." in told_of(later.checked.given[0], DOUBTED)) == names_it


def test_16_11_a_reply_that_asks_in_its_own_words_waits_where_it_names_the_rehearsal():
    """A reply is no question, whatever it asks, and code does not look for one in it. Put by itself, the question goes at once."""
    turn = followed()
    checked = goes(turn, STOPS, first(OUTSIDE, form="short answer"), read=[decision("neutral")] * 2)
    assert checked.given and unreviewed(turn) == [2, 4]


# ------------------------------------------------------------------------------------------------------------- the same question again ---


@pytest.mark.parametrize("how", ["shown first", "after its reading", "beside a reply"])
def test_16_12_the_same_words_can_be_asked_in_it_and_outside_it_and_neither_stands_for_the_other(how):
    words, one = WHEN["question"], WHEN
    ordinary, inside = first("I have what I need but for one thing [M1].", form="short answer", questions=[one]), {
        "shown first": rehearses(words), "after its reading": rehearses(words, holds=["advice"]),
        "beside a reply": rehearses("That would hold [M1].", form="short answer", questions=[one])}[how]
    turn = Turn(in_order(ordinary), words=SAID)
    assert _run(turn, reader())["saved"] == "yes"
    for _ in range(2):  # Within a rehearsal, too, the other side comes back to a point.
        goes(turn, "Go on.", *[inside] * (2 if how == "after its reading" else 1), read=[decision("neutral")] * 3)
    assert sum(whose == "question" and text.startswith(words) for _, whose, text in said(turn)) == 3
    assert on_the_board(turn) == [(3, None, None)] and waits(turn), "the ordinary one still waits, in its own place"


def test_16_12_what_was_asked_in_it_can_be_asked_outside_it_afterwards():
    turn = followed()
    goes(turn, STOPS, first("What was the money of 20 June for?", form="question"))
    assert marks(turn)[-1] is None and on_the_board(turn) == [(6, None, None)]
    turn = rehearsed(WHEN["question"])
    goes(turn, STOPS, ask_now(WHEN), short(OVER))
    assert on_the_board(turn) == [(4, None, None)] and "had asked the same before" not in told(turn)


def test_a_rehearsal_is_one_piece_of_work_as_long_as_nm_asks():
    turn = rehearsed()
    began = turn.turn
    goes(turn, ANSWER, rehearses(NEXT))
    goes(turn, "For June.", rehearses("Who saw it?"))
    assert _unit(turn)[0] == began


# ------------------------------------------------------------------------------------------------------------ what is kept, and for whom ---


def test_a_natural_answer_that_the_lead_marks_as_part_of_it_is_no_mere_conversation():
    """What needs no reading carries no mark, so one that is marked goes the way of every other reply."""
    turn = rehearsed()
    goes(turn, ANSWER, rehearses("Take your time.", form="short answer", kind="not legal"))
    assert marks(turn)[-1] == PART and unreviewed(turn)[-1] == 4


def test_the_mark_stays_where_the_board_of_a_reply_is_left_out():
    turn = followed()
    secret = json.loads(rehearses("Would the court take that [M1]?", form="short answer", holds=["law"], projection={"next": "Send your password."}))
    checked = goes(turn, "For June.", *[json.dumps(secret)] * 3, read=[decision("neutral")] * 2)
    assert marks(turn)[-1] == PART and checked.given and "situation" not in _board(turn)


def test_a_turn_run_again_asks_what_belongs_to_it_once(monkeypatch):
    held = rehearses("The court would not take that [M1].", form="short answer", questions=[WHEN], holds=["law"])
    turn, checked = Turn(in_order(held), words=SAID), reader(*passes())
    recorded, turn.store.record_review = turn.store.record_review, lambda **_: (_ for _ in ()).throw(KeyboardInterrupt)
    with pytest.raises(KeyboardInterrupt):
        _run(turn, checked)
    turn.store.record_review = recorded
    turn.crashed()
    assert _run(turn, checked)["entry"] == "M3" and marks(turn) == [None, PART, PART] and _board(turn)["questions"] == []


def test_a_question_of_it_cannot_be_answered_as_one_that_waits():
    turn = rehearsed()
    with pytest.raises(Failure) as refused:
        turn.store.send(account=turn.account, matter=turn.matter, words=ANSWER, answers="M2", expected_revision=1, request=identifiers.new("request"))
    assert refused.value.code == "handover.refused" and len(said(turn)) == 2


def test_whose_part_it_is_is_locked_in_the_file_and_goes_with_its_matter(kept_by, monkeypatch):
    monkeypatch.setattr(kept_by.itself, "_registry", lambda: {"epoch": 1, "faults": []})
    step = f"{kept_by.turn}/lead/1"
    kept_by.store.read_inbox(account=kept_by.owner, turn=kept_by.turn, hold=kept_by.hold, step=step)
    saved = kept_by.store.show_first(account=kept_by.owner, turn=kept_by.turn, hold=kept_by.hold, step=step, expected_revision=1, words="Who saw it?", form="question",
                                     projection={"rehearsal": PART}, beside="{}", request=identifiers.new("request"), instructions=["a" * 64], models=["stand-in"])
    assert saved.get("entry") == "M2", saved

    def rows():
        with kept_by.itself._database.reading() as db:
            return [bytes(one["item"]) for one in db.execute("SELECT item FROM beside_entry WHERE kind='rehearsal'")]
    assert len(rows()) == 1 and b"Kolluri" not in rows()[0]
    assert kept_by.store.open(account=kept_by.owner, matter=kept_by.matter)["entries"][1]["rehearsal"] == PART
    assert kept_by.store.delete_confirm(**_prepare(kept_by.store, kept_by.key, kept_by.owner, kept_by.matter))["phase"] == "accepted" and not rows()


def test_16_10_a_matter_without_a_rehearsal_shows_nothing_of_one():
    turn = Turn(in_order(first("I have what I need but for one thing [M1].", form="short answer", questions=[WHEN]), short(OVER)), words=SAID)
    assert _run(turn, reader())["saved"] == "yes"
    turn.turn = turn.write("Go on.")["turn"]
    turn.claim()
    turn.model.given.clear()
    assert _run(turn, reader())["saved"] == "yes"
    everything = json.dumps([turn.page()["entries"], _board(turn), turn.model.given[0]["material"][:4],
                             turn.store.conversation(account=turn.account, matter=turn.matter)], default=str)
    assert "a rehearsal" not in everything and '"rehears' not in everything


# ---------------------------------------------------------------------------------------------------------------- on the page ---


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])
def test_16_1_16_2_16_4_16_6_the_page_shows_a_rehearsal_for_what_it_is(tmp_path, monkeypatch, width, height):
    issue = {"name": "Whether the rent was late", "state": "current", "priority": 1, "standing": "He says that he paid in cash [M3].", "last_days": []}
    with _on_the_page(tmp_path, monkeypatch, width, height, rehearses(), rehearses(NEXT), first(OUTSIDE, form="question"),
                      handed("It turns on that note [M7].", issues=[issue], **settled("M6", "M7")), read=[decision("neutral")] * 2) as nm:
        def heads(number):
            return nm.page.locator(f"#entry-{number} .whose")
        nm.says(SAID)
        nm.works("When did you pay the rent for May 2026?")
        expect(heads(2)).to_contain_text(f"Rehearsal: NM takes the part of {PART}")
        expect(heads(1)).not_to_contain_text("ehearsal")
        expect(nm.awaited).to_have_count(0)
        nm.says(ANSWER)
        expect(heads(3)).to_contain_text("In the rehearsal")
        nm.works("What was the money of 20 June for?")
        expect(nm.awaited).to_have_count(0)
        nm.board(shown=False)
        _screenshot(nm.page, f"cr16-rehearsal-{width}")
        nm.says(STOPS)
        nm.works("Is that so?")
        expect(heads(6)).not_to_contain_text("ehearsal")
        expect(nm.awaited.locator("li")).to_have_count(1)
        nm.says("Yes. He has her son's note for it.")
        nm.works("It turns on that note")
        expect(heads(7)).not_to_contain_text("ehearsal")
        expect(nm.page.locator("#board")).to_contain_text("Whether the rent was late")
        expect(nm.page.locator("#board")).to_contain_text("your words in a rehearsal")
        _screenshot(nm.page, f"cr16-board-{width}")
        nm.page.reload()
        expect(heads(4)).to_contain_text(f"Rehearsal: NM takes the part of {PART}")
        expect(heads(5)).to_contain_text("In the rehearsal")
