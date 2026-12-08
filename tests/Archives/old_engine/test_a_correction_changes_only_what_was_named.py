"""Plan AN.62 (D376): the one correction of a factual read-back changes only what its review, or code's own checks, named, with the
comparisons that rest on it, and adds what was missing. Every other item stays word for word as it was reviewed, whatever the writer
returns for it: code puts the changes into the reviewed draft. Offline: scripted models; every person and paper is invented. It proves
what code keeps, not how well the writer mends what was named."""
import json
from copy import deepcopy

import pytest

from nm.core_engine import research
from nm.shared.model_port import SchemaViolation, require_schema
from tests.read_backs import (
    ASHA,
    BELA,
    BUYER,
    DIFFER,
    MESSAGE,
    SELLER,
    changes,
    draft,
    fact,
    line,
    page,
    party,
    problem,
    read_back,
)

THIRD = "Chetan told me that he drove the van."
WIDER = f"{MESSAGE} {THIRD} I act for Asha. Please find whether she can recover the price. Do not write to Bela."
CHETAN = "According to Chetan: he drove the van."


def whole(**over):
    """A read-back with one of everything that a correction could touch."""
    return draft(**{
        "parties": [party("Asha", "F1", acts_for="I act for Asha."), party("Bela", "F2"), party("Chetan", "F3")],
        "facts": [*draft()["facts"], fact("F3", "Chetan", "he drove the van", THIRD)],
        "summary": [line("F1"), line("F1", "F2", comparison=DIFFER), line("F3")],
        "asked": ["Please find whether she can recover the price."], "ruled_out": ["Do not write to Bela."],
        "subjects": [{"identifier": "the timber", "what": "the timber Asha says she delivered", "words": SELLER}], **over})


def corrected(named, given, first=None, second=(), message=WIDER, documents=()):
    """The read-back after one correction of the items named, and what the second review was shown."""
    problems = [problem(*named)] if named else []
    proposal, plan, ctx, model = read_back([first or whole(), given], [problems, list(second)], message, documents)
    assert model.operations == ["core_intake_draft", "core_intake_review"] * 2
    return proposal["understanding"], json.loads(model.calls[3].user)["proposed_read_back"], plan


REWORDED = changes(
    facts=[fact("F1", "Bela", "she delivered it late", SELLER), fact("F2", "Asha", "it never came", BUYER, "disputed"),
           fact("F3", "Chetan", "he had driven the van", THIRD)],
    parties=[{"id": "P1", **party("Asha Traders", "F2")}, {"id": "P2", **party("Bela Devi", "F3", acts_for="I act for Asha.")},
             {"id": "P3", **party("Chetan K", "F1")}],
    summary=[{"id": "summary.1", **line("F2")}, {"id": "summary.2", **line("F2", "F3", comparison="They agree.")},
             {"id": "summary.3", **line("F1")}],
    subjects=[{"id": "S1", "identifier": "wood", "what": "some wood", "words": BUYER}],
    asked=[{"id": "A1", "asked": "Do not write to Bela."}], ruled_out=[{"id": "R1", "ruled_out": THIRD}],
    remove=["F1", "P1", "P3", "summary.1", "S1", "A1", "R1"])


# ----------------------------------------------------------------------------------------------------------- what was not named ---

def test_what_was_not_named_stays_word_for_word_whatever_the_writer_returns():
    before, _, _ = corrected(["F3"], changes())
    after, shown, _ = corrected(["F3"], REWORDED)
    assert after["facts"][:2] == before["facts"][:2]
    assert after["facts"][2] == {**before["facts"][2], "statement": "he had driven the van",
                                 "fact": "According to Chetan: he had driven the van."}
    assert [(held["who"], held["role_facts"], held["acts_for"]) for held in after["parties"]] == [
        ("Asha", ["F1"], "I act for Asha."), ("Bela", ["F2"], ""), ("Chetan", ["F3"], "")]
    assert after["summary_lines"] == before["summary_lines"]
    assert (after["subjects"], after["asked"], after["ruled_out"]) == (before["subjects"], before["asked"], before["ruled_out"])
    assert [held["id"] for held in shown["facts"]] == ["F1", "F2", "F3"], "the second review reads the whole of it"


def test_a_correction_that_changes_nothing_is_read_again_and_leaves_out_what_is_still_named():
    proposal, plan, *_ = read_back([whole()], [[problem("F3")]], WIDER)
    assert [held["id"] for held in proposal["understanding"]["facts"]] == ["F1", "F2"]
    assert research.withheld_said(plan) == [f'A statement, resting on "{THIRD}" (your message).']


def test_the_writer_is_asked_for_the_changes_alone():
    _, _, _, model = read_back([whole()], [[problem("F3")], []], WIDER)
    assert set(research.INTAKE_CHANGES["properties"]) == {*research.INTAKE_SCHEMA["properties"], "remove", "kept"}
    for name in ("facts", "parties", "summary", "subjects", "asked", "ruled_out"):
        assert "id" in research.INTAKE_CHANGES["properties"][name]["items"]["properties"], name
    require_schema(REWORDED, research.INTAKE_CHANGES)
    with pytest.raises(SchemaViolation):
        require_schema(whole(), research.INTAKE_CHANGES)
    assert model.operations.count("core_intake_draft") == 2, "no call is added"


# --------------------------------------------------------------------------------------------------------------- what was named ---

def test_a_changed_assertion_shows_its_new_text_in_every_view_that_chooses_it():
    wrong = whole()
    wrong["facts"][1]["speaker"] = "Asha"
    after, _, _ = corrected(["F2"], changes(facts=[draft()["facts"][1]]), wrong)
    assert (after["facts"][1]["fact"], after["parties"][1]["role"]) == (BELA, BELA)
    assert after["facts"][1]["id"] == "F2" and after["summary_lines"][1]["facts"] == ["F1", "F2"]


def test_a_comparison_resting_on_a_changed_assertion_may_change_with_it_and_another_may_not():
    first = whole(summary=[line("F1", "F2", comparison=DIFFER), line("F1", "F3", comparison="Both speak of the same day.")])
    after, _, _ = corrected(["F2"], changes(facts=[fact("F2", "Bela", "the timber came short", BUYER)], summary=[
        {"id": "summary.1", **line("F1", "F2", comparison="They differ on how much came.")},
        {"id": "summary.2", **line("F1", "F3", comparison="They differ on the day.")}]), first)
    assert [held["comparison"] for held in after["summary_lines"]] == ["They differ on how much came.", "Both speak of the same day."]


def test_an_assertion_taken_out_leaves_every_view_with_what_rested_on_it():
    after, _, plan = corrected(["F2"], changes(remove=["F2"]))
    assert [held["fact"] for held in after["facts"]] == [ASHA, CHETAN]
    assert [held["role"] for held in after["parties"]] == [ASHA, "", CHETAN]
    assert after["summary_lines"] == [line("F1"), line("F2")], "renumbered: the van's is now the second assertion"
    assert research.withheld_said(plan) == [], "corrected, and not left out"


def test_a_comparison_rewritten_to_rest_on_what_stands_is_kept_when_an_assertion_goes():
    after, _, _ = corrected(["F2"], changes(remove=["F2"], summary=[
        {"id": "summary.2", **line("F1", "F3", comparison="Asha and Chetan both speak of the delivery.")}]))
    assert [held["comparison"] for held in after["summary_lines"]] == ["", "Asha and Chetan both speak of the delivery.", ""]


def test_a_line_left_with_nothing_goes_and_one_that_shows_more_keeps_the_rest():
    first = whole(summary=[line("F3"), line("F1", "F3")])
    after, _, plan = corrected(["F3"], changes(remove=["F3"]), first)
    assert after["summary_lines"] == [line("F1")] and research.withheld_said(plan) == []


def test_an_assertion_split_in_two_keeps_its_place_and_adds_the_other():
    after, _, _ = corrected(["F3"], changes(
        facts=[fact("F3", "Chetan", "he drove the van", THIRD, "uncertain"), fact("F9", "the advocate", "Chetan told them so", THIRD)]))
    assert [(held["id"], held["certainty"]) for held in after["facts"]] == [
        ("F1", "reported"), ("F2", "reported"), ("F3", "uncertain"), ("F4", "reported")]


# ----------------------------------------------------------------------------------------------------------------- the parties ---

def test_a_party_named_in_one_thing_changes_in_that_alone():
    given = changes(parties=[{"id": "P1", **party("Asha Traders", "F2", acts_for="I act for Asha.")}])
    after, _, _ = corrected(["P1.role"], given)
    assert (after["parties"][0]["who"], after["parties"][0]["role_facts"]) == ("Asha", ["F2"])
    after, _, _ = corrected(["P1.acts_for"], changes(parties=[{"id": "P1", **party("Asha Traders", "F2")}]))
    assert (after["parties"][0]["who"], after["parties"][0]["role_facts"], after["parties"][0]["acts_for"]) == ("Asha", ["F1"], "")
    assert "client" not in after["parties"][0]


@pytest.mark.parametrize("identity", ["P1.role", "P1.acts_for"])
def test_one_thing_of_a_party_can_be_taken_out(identity):
    after, _, _ = corrected([identity], changes(remove=[identity]))
    assert (after["parties"][0]["role_facts"], after["parties"][0]["acts_for"]) == (
        ([], "I act for Asha.") if identity == "P1.role" else (["F1"], ""))


def test_a_part_at_fault_changes_and_the_party_s_other_part_stands():
    message = "In O.S. 4 of 2024 Asha is the plaintiff. In O.S. 9 of 2025 Asha is the defendant."
    first, second = message.split(". In ")[0] + ".", "In O.S. 9 of 2025 Asha is the defendant."
    parts = [{"proceeding": "O.S. 4 of 2024", "part": "defendant", "words": first},
             {"proceeding": "O.S. 9 of 2025", "part": "defendant", "words": second}]
    read = draft(summary=[line("F1")], facts=[fact("F1", "the advocate", "Asha is in two suits", second)], parties=[party("Asha", "F1", parts=parts)])
    mended = [{**parts[0], "part": "plaintiff"}, {**parts[1], "part": "witness"}]
    after, _, _ = corrected(["P1.part1"], changes(parties=[{"id": "P1.part1", **party("Asha", "F1", parts=mended)}]), read, message=message)
    assert {held["proceeding"]: held["part"] for held in after["parties"][0]["parts"]} == {
        "O.S. 4 of 2024": "plaintiff", "O.S. 9 of 2025": "defendant"}
    gone, _, _ = corrected(["P1.part1"], changes(remove=["P1.part1"]), read, message=message)
    assert [held["proceeding"] for held in gone["parties"][0]["parts"]] == ["O.S. 9 of 2025"]


def test_a_party_named_as_a_whole_changes_as_a_whole_or_goes():
    after, _, _ = corrected(["P3"], changes(parties=[{"id": "P3", **party("Chetan, the driver", "F3")}]))
    assert [held["who"] for held in after["parties"]] == ["Asha", "Bela", "Chetan, the driver"]
    after, _, _ = corrected(["P3"], changes(remove=["P3"]))
    assert [held["who"] for held in after["parties"]] == ["Asha", "Bela"]
    assert [held["fact"] for held in after["facts"]] == [ASHA, BELA, CHETAN], "what was said stands"


def test_taking_out_a_party_takes_its_own_items_and_naming_it_opens_them():
    after, _, _ = corrected(["P1"], changes(parties=[{"id": "P1", **party("Asha", "F3")}]))
    assert (after["parties"][0]["role_facts"], after["parties"][0]["acts_for"]) == (["F3"], "")
    after, _, _ = corrected(["P1"], changes(remove=["P1.acts_for"]))
    assert (after["parties"][0]["role_facts"], after["parties"][0]["acts_for"]) == (["F1"], "")


# --------------------------------------------------------------------------------------------------------------- what was missing ---

def test_what_was_missing_is_added_and_nothing_that_stands_is_replaced_by_it():
    message = f"{MESSAGE} I act for Asha. Deepa saw the van. Please find whether she can recover the price. Do not write to Bela."
    after, _, plan = corrected(["U1"], changes(
        facts=[fact("n1", "the advocate", "Deepa saw the van", "Deepa saw the van.")],
        parties=[{"id": "n2", **party("Deepa", "n1")}, {"id": "P1", **party("Asha", "F1", acts_for="I act for Asha.")},
                 {"id": "n3", **party("bela", "F1", acts_for="I act for Asha.")}],
        summary=[{"id": "n4", **line("n1")}], asked=[{"id": "n5", "asked": "Please find whether she can recover the price."}],
        ruled_out=[{"id": "n6", "ruled_out": "Do not write to Bela."}],
        subjects=[{"id": "n7", "identifier": "the van", "what": "the van Deepa saw", "words": "Deepa saw the van."}]),
        draft(), message=message)
    assert [held["id"] for held in after["facts"]] == ["F1", "F2", "F3"]
    assert [(held["who"], held["role_facts"], held["acts_for"]) for held in after["parties"]] == [
        ("Asha", ["F1"], "I act for Asha."), ("Bela", ["F2"], ""), ("Deepa", ["F3"], "")]
    assert research.withheld_said(plan) == ['Bela as the party you act for, resting on "I act for Asha." (your message).'],         "the same person given again as if new is the party that stands, and what it had none of is checked like anything else"
    assert after["summary_lines"] == [line("F1"), line("F1", "F2", comparison=DIFFER), line("F3")]
    assert after["asked"] == ["Please find whether she can recover the price."] and after["ruled_out"] == ["Do not write to Bela."]
    assert [held["identifier"] for held in after["subjects"]] == ["the van"]


def test_an_addition_under_the_passage_s_own_name_is_an_addition():
    message = f"{MESSAGE} {THIRD}"
    after, _, _ = corrected(["U1"], changes(facts=[fact("U1", "Chetan", "he drove the van", THIRD)], summary=[
        {"id": "n1", **line("U1")}], remove=["U1"]), draft(), message=message)
    assert (after["facts"][2]["fact"], after["summary_lines"][2]["facts"]) == (CHETAN, ["F3"])


def test_a_request_that_stands_is_not_added_a_second_time():
    after, _, _ = corrected(["F3"], changes(asked=[{"id": "n1", "asked": "Please find whether she can recover the price."}]))
    assert after["asked"] == ["Please find whether she can recover the price."]


def test_an_added_assertion_at_fault_is_left_out_alone():
    given = changes(facts=[fact("n1", "Asha", "he drove the van twice", THIRD)], summary=[{"id": "n2", **line("n1")}])
    proposal, plan, *_ = read_back([draft(), given], [[problem("U1")], [problem("F3")]], f"{MESSAGE} {THIRD}")
    assert [held["fact"] for held in proposal["understanding"]["facts"]] == [ASHA, BELA]
    assert proposal["understanding"]["summary"] == f"{ASHA} {DIFFER}"
    assert research.withheld_said(plan) == [f'A statement, resting on "{THIRD}" (your message).']


# ------------------------------------------------------------------------------------------------------------- code's own checks ---

def test_what_code_found_at_fault_is_mended_and_the_rest_stands():
    first = whole()
    first["facts"][2]["advocate_words"] = "Chetan drove."
    proposal, _, _, _ = read_back([first, changes(facts=[fact("F3", "Chetan", "he drove the van", THIRD),
                                                          fact("F1", "Bela", "she delivered it late", SELLER)])], [[], []], WIDER)
    assert [held["fact"] for held in proposal["understanding"]["facts"]] == [ASHA, BELA, CHETAN]


def test_a_choice_of_nothing_held_stays_a_fault_until_it_is_mended():
    first = whole(summary=[line("F8")])
    proposal, plan, *_ = read_back([first, changes()], [[], []], WIDER)
    assert research.withheld_said(plan) == ["Part of the summary of the matter."]
    said = [held["problem"] for held in proposal["review_rounds"][1]["code_problems"]]
    assert any("['F8']" in text for text in said), "named as the writer named it, and not as code marked it"
    assert proposal["understanding"]["summary_lines"] == []
    after, _, _ = corrected([], changes(summary=[{"id": "summary.1", **line("F3")}]), first)
    assert after["summary_lines"] == [line("F3")]


def test_an_unusable_correction_leaves_the_reviewed_draft_without_what_was_named():
    proposal, plan, *_ = read_back([whole(), changes(facts=[{**fact("F3", "Chetan", "he drove", THIRD), "certainty": "reported"}])],
                                   [[problem("F3")], {"verdict": "sound", "problems": [problem("F1")]}], WIDER)
    assert [held["fact"] for held in proposal["understanding"]["facts"]] == [ASHA, BELA]
    assert research.withheld_said(plan) == [f'A statement, resting on "{THIRD}" (your message).']


def test_the_reviewed_draft_itself_is_not_altered():
    ctx = read_back([whole()], [[]], WIDER)[2]
    held = research._told_once(whole(), ctx)
    before = deepcopy(held)
    research._corrected(held, {"F1", "P1", "S1", "summary.2"}, REWORDED)
    assert held == before


def test_a_paper_s_assertion_is_kept_with_its_place():
    documents = [page(2, "Only 12 bags came.", "Survey")]
    first = draft(facts=[*draft()["facts"], fact("F3", "", "only 12 bags came", "Only 12 bags came.")])
    after, _, _ = corrected(["F2"], changes(facts=[fact("F2", "Bela", "none reached her yard", BUYER)]), first, message=MESSAGE,
                            documents=documents)
    assert (after["facts"][2]["fact"], after["facts"][2]["source"]) == ("According to Survey: only 12 bags came.", "t1:d1p2")
