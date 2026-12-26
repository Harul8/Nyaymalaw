"""Where the line behind each source (CR-40) meets what the advocate has before its independent reading (CR-07, CR-08, CR-16 and CR-17), in the test copy,
with scripted models. The expectations were written before the two were joined. Every person, place, paper and amount is invented."""
import json

import pytest

from nm.engine.lead import ANOTHER_NAME, UNSHOWN
from nm.engine.review import RESTS_AT_WORK
from standins.gateway import asks, in_order
from tests.engine.test_lead import Turn
from tests.test_cr06_checks import DOUBTED, handed
from tests.test_cr06_checks import told as told_of
from tests.test_cr_full_work import ENDED, WHEN, given, issue, kept_by, passes, reader, said, told, unreviewed
from tests.test_cr_shown_first import ASKED, LIST, NOT_SAID, RIGHT, SAID_SO, WRONG_DATE, Reading, first, last, shown_first, waiting
from tests.test_s11_review import _board, _run, decision

__all__ = ["kept_by"]
UNDERSTOOD = "You act for the lady who let the shop. She has asked him to leave [M1]."
LET = {"source": "M1", "text": "She let Shop No. 7, Koti, to Mr. Devendra Pulla on 1 April 2023"}
RESTS = "What the lead rests this response on"


def showing(words=UNDERSTOOD, *questions, lines=()):
    """The lead shows what it has understood, with just these lines."""
    return asks(("show_understanding", {"words": words, "questions": list(questions) or None, "lines": list(lines)}))


def test_what_was_shown_at_work_comes_to_the_reader_with_its_own_lines_and_the_page_has_none_of_them():
    turn, checked = Turn(in_order(showing(lines=[SAID_SO]), handed("It was good [M1].", form="short answer")), words=ASKED), reader(*passes())
    assert _run(turn, checked)["entry"] == "M3" and said(turn)[1][2] == UNDERSTOOD
    rests = told_of(checked.given[0], RESTS)
    assert RESTS_AT_WORK in rests and {"for": "M2"} | SAID_SO in json.loads(rests.partition("\n")[2])
    assert not any("lines" in one for one in turn.page()["entries"])


def test_a_line_that_is_missing_there_is_asked_for_once_and_then_the_reader_is_told_to_open_the_source():
    turn, checked = Turn(in_order(showing(), showing(), handed("It was good [M1].")), words=ASKED), reader(*passes())
    assert _run(turn, checked)["entry"] == "M3" and told(turn).count("You gave no line for [M1].") == 1
    doubts = told_of(checked.given[0], DOUBTED)
    assert "Shown while NM worked [M2]: [M1]" in doubts and UNSHOWN in doubts and RESTS_AT_WORK not in told_of(checked.given[0], RESTS)


def test_the_reading_that_follows_a_reply_has_its_lines_and_what_code_doubts_as_any_reading_has():
    turn = shown_first("She wrote to him on 14 November 2026 [M1].", form="short answer", lines=[SAID_SO], questions=[WHEN])
    assert unreviewed(turn) == [2, 3]
    later = Reading(turn, [decision("neutral")])
    assert later.run()["saved"] == "yes" and unreviewed(turn) == []
    lines = json.loads(told_of(later.checked.given[0], RESTS).partition("\n")[2])
    assert SAID_SO in lines and {"for": "M3"} | SAID_SO in lines, "the reply's own, and those of what was asked beside it"
    # That NM said something itself is no evidence of it, and here nobody has read that first.
    turn = shown_first(asked=ASKED)
    turn.turn = turn.write("Say it once more.")["turn"]
    turn.claim()
    turn.model._script = in_order(first("As I said, it was 14 November 2026 [M2].", form="short answer"))
    assert _run(turn, reader())["entry"] == "M4"
    assert "[M2]" in told_of(_reads(turn, 1), DOUBTED)


def _reads(turn, which):
    """What the reader of this later reading was given first."""
    later = Reading(turn, [decision("neutral")], which=which)
    assert later.run()["saved"] == "yes"
    return later.checked.given[0]


def test_what_puts_a_shown_reply_right_rests_on_lines_too():
    turn = shown_first()
    wrong = first(RIGHT, form="short answer", lines=[NOT_SAID, {"source": "M2", "text": "4 November 2026: she wrote to him"}])
    right = first(RIGHT, form="short answer", lines=[SAID_SO])
    later = Reading(turn, [decision("neutral", "hold", objections=[WRONG_DATE]), decision("neutral")], [wrong, right])
    assert later.run() == {"saved": "yes"} and said(turn)[2:] == [("M3", "reply", RIGHT)] and unreviewed(turn) == []
    assert f"“{NOT_SAID['text']}”" in "\n".join(words for one in later.lead.given[-1]["rounds"] for words in one["then"])


def test_the_boards_name_of_an_issue_stays_when_nm_puts_a_shown_reply_right():
    turn = Turn(in_order(handed("It has ended [M1].", issues=[issue(ENDED)])), words=ASKED)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    turn.turn = turn.write("The dates in order, please.")["turn"]
    turn.claim()
    turn.model._script = in_order(first())
    assert _run(turn, reader())["entry"] == "M4"
    again = first(RIGHT.replace("[M2]", "[M4]"), form="short answer", holds=["law"], projection={"issues": [issue(ENDED) | {"label": "X1", "name": "The end of it all"}]})
    later = Reading(turn, [decision("neutral", "hold", objections=[WRONG_DATE]), *passes()], [again])
    assert later.run()["saved"] == "yes" and [one["name"] for one in _board(turn)["issues"]] == [ENDED]
    assert ANOTHER_NAME.format("The end of it all", ENDED) in told_of(later.checked.given[-1], DOUBTED)


@pytest.mark.parametrize("waits", [False, True])
def test_the_lines_of_a_reply_and_of_what_is_asked_beside_it_are_asked_for_together_once(waits):
    """The question names the letter, and the reply the lease. Neither has its line at first."""
    holds = ["advice"] if waits else []
    asked = first("It was let for good money [M1].", form="short answer", holds=holds, questions=[WHEN], lines=[])
    turn = Turn(in_order(asked, json.dumps(json.loads(asked) | {"lines": [LET]})), words=ASKED)
    checked = reader(*(passes() if waits else []))
    assert _run(turn, checked)["saved"] == "yes" and told(turn).count("You gave no line for") == 1, told(turn)
    assert [whose for _, whose, _ in said(turn)] == (["message", "question", "reply"] if waits else ["message", "reply", "question"])


def test_a_source_that_only_the_question_beside_a_reply_names_needs_its_line_as_well():
    asked = first("Nothing more is needed.", form="short answer", questions=[WHEN], lines=[])
    turn = Turn(in_order(asked, json.dumps(json.loads(asked) | {"lines": [SAID_SO]})), words=ASKED)
    assert _run(turn, reader())["saved"] == "yes" and "You gave no line for [M1]." in told(turn)
    assert [whose for _, whose, _ in said(turn)] == ["message", "reply", "question"]


def test_a_quotation_that_is_not_there_puts_the_question_into_the_reply_and_it_is_put_right_there():
    wrong = {"question": 'Is it so that he "got it that same day" [M1]?', "why": "The month runs from then."}
    turn = Turn(in_order(first(LIST, questions=[wrong]), first(LIST, questions=[WHEN])), words=ASKED)
    assert _run(turn, reader())["entry"] == "M2" and said(turn)[2][2].startswith(WHEN["question"]) and len(waiting(turn)) == 1
    assert "These words are not in M1" in told(turn) and last(turn)["whose"] == "question"
