"""Plan AN.62 (D427): whom a statement was made to is kept. Where the originals name the person a speaker told, the writer gives them
(told_to) and code shows them after the speaker - "According to Chen, to Lena: ..." - in every view. The sender hearing it, or one who
passes it on, is no recipient, and an assertion that names none is saved, checked and shown exactly as before, as is every read-back
saved before. Offline: scripted models; every person and paper is invented. It proves the mechanism, not the writer's judgement of
whom a speaker told."""
import json
from copy import deepcopy

import pytest

from nm.core_engine import research
from nm.core_engine.matter_board import board
from nm.shared.model_port import SchemaViolation
from tests.read_backs import ASHA, MESSAGE, changes, context, draft, fact, line, page, party, problem, read_back

TOLD = "Chen separately confirmed to Lena that the gate was shut."
WIDER = f"{MESSAGE} {TOLD}"
TO_LENA = "According to Chen, to Lena: the gate was shut."
CHEN = "According to Chen: the gate was shut."


def told(told_to="Lena", speaker="Chen", reported_by=""):
    return fact("F3", speaker, "the gate was shut", TOLD, reported_by=reported_by, told_to=told_to)


def with_told(told_to="Lena", **over):
    """The timber read-back with Chen's telling added, chosen by Chen's description and by a line of the summary."""
    return draft(parties=[party("Asha", "F1"), party("Bela", "F2"), party("Chen", "F3")], summary=[line("F1"), line("F3")],
                 facts=[*draft()["facts"], told(told_to, **over)])


def kept(told_to="Lena", **over):
    proposal, *_ = read_back([with_told(told_to, **over)], [[]], WIDER)
    return proposal["understanding"]


def seen(plan, message=WIDER):
    """The board's own reading of a read-back, as its card is made from it."""
    row = {"turn_id": "t2", "message": message, "documents": [], "records": {},
           "activities": {"research": {"contract": research.CONTRACT, "plan": plan, "searches": {}, "failures": {}, "picks": {}}},
           "response": {"at": "2026-12-07T00:00:00+00:00"}}
    return board([row])


# ------------------------------------------------------------------------------------------------------------------- the text ---

@pytest.mark.parametrize("parts, document, said", [
    ({"speaker": "Chen", "told_to": "Lena", "reported_by": ""}, "", TO_LENA),
    ({"speaker": "Chen", "told_to": "Lena", "reported_by": "Omar"}, "", "According to Chen, to Lena, through Omar: the gate was shut."),
    ({"speaker": "Chen", "told_to": "Lena", "reported_by": ""}, "Ledger", "According to Chen, to Lena, in Ledger: the gate was shut."),
    ({"speaker": "", "told_to": "Lena", "reported_by": ""}, "Ledger",
     "According to a person not identified, to Lena, in Ledger: the gate was shut."),
    ({"speaker": "Chen", "reported_by": ""}, "", CHEN),
    ({"speaker": "", "reported_by": ""}, "Ledger", "According to Ledger: the gate was shut."),
], ids=["to", "to and through", "to in a paper", "to, the speaker unnamed", "saved before", "a paper alone"])
def test_the_text_names_whom_the_speaker_told_after_the_speaker(parts, document, said):
    assert research._as_told({**parts, "statement": "the gate was shut"}, document) == said


# ------------------------------------------------------------------------------------------------------- admitted and shown ---

def test_a_named_recipient_is_kept_and_every_view_shows_it():
    proposal, plan, *_ = read_back([with_told()], [[]], WIDER)
    understood = proposal["understanding"]
    assert understood["facts"][2] == {"id": "F3", "fact": TO_LENA, "speaker": "Chen", "reported_by": "", "told_to": "Lena",
                                      "statement": "the gate was shut", "certainty": "reported", "advocate_words": TOLD,
                                      "source": "t2:advocate"}
    assert understood["parties"][2]["role"] == TO_LENA and understood["summary"] == f"{ASHA} {TO_LENA}"
    read = seen(plan)
    assert (read["summary"], read["facts"][2]["fact"]) == (understood["summary"], TO_LENA), "the board reads the same text"


def test_the_same_words_told_to_two_people_are_two_assertions():
    given = with_told()
    given["facts"].append({**told("Omar"), "id": "F4"})
    given["summary"].append(line("F4"))
    understood = kept_from(given)
    assert [held["fact"] for held in understood["facts"][2:]] == [TO_LENA, "According to Chen, to Omar: the gate was shut."]
    assert understood["summary_lines"][1:] == [line("F3"), line("F4")]


def kept_from(given):
    proposal, *_ = read_back([given], [[]], WIDER)
    return proposal["understanding"]


@pytest.mark.parametrize("told_to, reported_by", [
    ("the advocate", ""), ("Advocate", ""), ("  ", ""), ("chen", ""), ("LENA", "Lena")],
    ids=["the advocate", "advocate", "blank", "the speaker", "one who passes it on"])
def test_no_one_named_as_recipient_saves_the_assertion_exactly_as_before(told_to, reported_by):
    without = kept("", reported_by=reported_by)
    assert "told_to" not in without["facts"][2]
    assert kept(told_to, reported_by=reported_by) == without


def test_the_review_reads_whom_the_speaker_told_and_nothing_for_the_rest():
    _, _, _, model = read_back([with_told()], [[]], WIDER)
    shown = json.loads(model.calls[1].user)["proposed_read_back"]["facts"]
    assert (shown[2]["told_to"], shown[2]["shown"]) == ("Lena", TO_LENA)
    assert not any("told_to" in held for held in shown[:2])
    review = " ".join(research.INTAKE_REVIEW.split())
    assert "which code writes from its speaker, whom they said it to (told_to), its reported_by," in review


def test_the_writer_is_asked_for_it_and_the_saved_form_keeps_it_optional():
    written = " ".join(research.INTAKE.split())
    assert "- told_to: the person the speaker said it to, where the originals name them and they are not in reported_by." in written
    assert "The advocate hearing it is no recipient here. Leave it empty otherwise." in written
    for form in (research.INTAKE_SCHEMA, research.INTAKE_CHANGES):
        assert "told_to" in form["properties"]["facts"]["items"]["properties"]
    for form in (research.SCHEMA_V15, research.SCHEMA_V19):
        facts = form["properties"]["understanding"]["properties"]["facts"]["items"]
        assert "told_to" in facts["properties"] and "told_to" not in facts["required"]


# ------------------------------------------------------------------------------------------------------------ saved and read ---

def forged(change):
    proposal, _, ctx, _ = read_back([with_told()], [[]], WIDER)
    again = deepcopy(proposal)
    change(again["understanding"]["facts"][2])
    return again, ctx


def test_a_saved_recipient_is_accepted_again_exactly():
    again, ctx = forged(lambda held: None)
    assert research.accept(again, ctx)["proposal"] == again


CHANGES = {
    "the recipient taken out": lambda held: held.pop("told_to"),
    "another recipient": lambda held: held.update(told_to="Omar"),
    "the text without it": lambda held: held.update(fact=CHEN),
}


@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES)
def test_a_recipient_that_is_not_the_text_shown_is_refused_as_it_is_saved_and_read(change):
    again, ctx = forged(change)
    with pytest.raises(SchemaViolation):
        research.accept(again, ctx)


# ------------------------------------------------------------------------------------------------------------- the correction ---

def test_a_correction_keeps_a_recipient_it_was_not_asked_to_change():
    mended = changes(facts=[draft()["facts"][1], told("")])
    proposal, _, _, model = read_back([with_told(), mended], [[problem("F2")], []], WIDER)
    assert model.operations == ["core_intake_draft", "core_intake_review"] * 2
    assert proposal["understanding"]["facts"][2]["fact"] == proposal["understanding"]["parties"][2]["role"] == TO_LENA


@pytest.mark.parametrize("before, after, said", [("", "Lena", TO_LENA), ("Lena", "", CHEN)], ids=["given", "taken"])
def test_a_correction_of_the_assertion_named_gives_or_takes_its_recipient(before, after, said):
    proposal, *_ = read_back([with_told(before), changes(facts=[told(after)])], [[problem("F3")], []], WIDER)
    held = proposal["understanding"]["facts"][2]
    assert (held["fact"], held.get("told_to", "")) == (said, after)


# ------------------------------------------------------------------------------------------------------------ what stood before ---

@pytest.mark.parametrize("stood_to, given_to, source", [
    ("Lena", "Lena", "t1:d1p1"), ("", "the advocate", "t1:d1p1"), ("Lena", "", "")],
    ids=["the same recipient", "the advocate, as none", "another assertion"])
def test_an_assertion_that_stood_keeps_its_original_with_its_recipient(stood_to, given_to, source):
    ctx = {**context(WIDER), "documents": [page(1, TOLD, "Ledger")]}
    stood = {"speaker": "Chen", "reported_by": "", "statement": "the gate was shut", "certainty": "reported", "advocate_words": TOLD,
             "source": "t1:d1p1", **({"told_to": stood_to} if stood_to else {})}
    made = research._told_once(with_told(given_to), ctx, stood=[stood])
    assert made["facts"][2]["source"] == source, "the words stand in the message and in the paper alike"
