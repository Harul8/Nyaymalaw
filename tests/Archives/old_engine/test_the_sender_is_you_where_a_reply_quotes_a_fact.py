"""D434 (plan AN.62, owner 7 Dec 2026: "All three, as recommended"): two replies quote a saved fact of the read-back to the advocate
- the answer to a question about it at the read-back (75beafbc) and the acknowledgement of a correction there. Each shows the fact as
the read-back card does (D426): code's head before the statement says "you" for the advocate, by the page's own rule; the
statement, the saved fact, the board's marking and what the model is given stay as saved."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from nm.core_engine import message_reader, steps
from tests.test_a_message_while_a_matter_waits import judged

APP = Path(__file__).resolve().parents[1] / "nm" / "app" / "app.js"
HEADS = [
    "According to the advocate: the goods arrived on Monday.",
    "According to the advocate, in note.pdf: the goods arrived on Monday.",
    "According to Arun, to the advocate: the goods arrived on Monday.",
    "According to Arun, through the advocate, in note.pdf: the goods arrived on Monday.",
    "According to Arun, to Meera, through the advocate: the goods arrived on Monday.",
    "According to Arun: the advocate said the goods arrived on Monday.",
    "According to the advocate general: the order stands.",
    "According to note.pdf: the goods arrived on Monday.",
    "According to a person not identified, through Chen: the goods arrived on Monday.",
]


def _the_pages_rule():
    """The page's yours() (D426), read from app.js and applied as the page applies it."""
    source = APP.read_text(encoding="utf-8")
    found = re.search(r"const yours = \(text\) => \{.*?\.replace\(/(.+?)/g, '\$1you'\)", source, re.S)
    assert found, "the page's rule is no longer where D434 reads it"
    pattern = re.compile(found.group(1))

    def yours(text):
        at = text.find(": ")
        return text if at < 0 else pattern.sub(r"\1you", text[:at]) + text[at:]
    return pattern, yours


def test_the_reply_and_the_card_follow_one_rule():
    pattern, yours = _the_pages_rule()
    assert pattern.pattern == message_reader._THE_SENDER_IN_A_HEAD.pattern
    for head in HEADS:
        assert message_reader._yours(head) == yours(head), head


def test_only_codes_head_changes():
    shown = {head: message_reader._yours(head) for head in HEADS}
    assert shown[HEADS[0]] == "According to you: the goods arrived on Monday."
    assert shown[HEADS[2]] == "According to Arun, to you: the goods arrived on Monday."
    assert shown[HEADS[3]] == "According to Arun, through you, in note.pdf: the goods arrived on Monday."
    for head in HEADS[5:]:
        assert shown[head] == head, head  # the statement's own words, another advocate, a paper, someone else
    for text in ("2026-03-02 The letter was sent, to the advocate, by post: it was received.", "the advocate", ""):
        assert message_reader._yours(text) == text  # no fact in code's own form


def _held(fact, after=steps.READ):
    return {"go": {"waiting": {"after": after}}, "stopped": {"code": "waiting"},
            "steps": {"understood": {"plan": {"proposal": {"understanding": {"facts": [{"id": "F1", "fact": fact}]}}}}}}


@pytest.mark.parametrize("fact, shown", [
    (HEADS[0], "According to you: the goods arrived on Monday."),
    (HEADS[3], "According to Arun, through you, in note.pdf: the goods arrived on Monday."),
    (HEADS[8], HEADS[8]),
])
def test_both_replies_at_the_read_back_show_the_fact_as_the_card_does(fact, shown):
    held = _held(fact)
    answer, why = message_reader.admitted(judged(kind="unclear", item="F1"), held, message="What does it say?")
    assert why is None and answer["said"] == f"From the factual read-back: {shown}"
    correction = "The goods arrived on Tuesday."
    acknowledged, why = message_reader.admitted(judged(kind="correction", item="F1", value=correction), held, message=correction)
    assert why is None and f'Your correction concerns "{shown}".' in acknowledged["said"]
    assert held == _held(fact), "the saved fact stays as saved"
    assert message_reader.read_items(held)["facts"] == [{"id": "F1", "fact": fact}], "the model is given the saved words"


def test_the_board_marking_quotes_the_board_as_it_stands():
    correction = "The goods arrived on Tuesday."
    marked, why = message_reader.admitted(judged(kind="correction", item="F1", value=correction), _held(HEADS[0], steps.ASKED),
                                          message=correction)
    assert why is None and f'On the board, "{HEADS[0]}" is marked as corrected by you' in marked["said"]
