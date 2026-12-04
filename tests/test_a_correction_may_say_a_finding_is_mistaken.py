"""Plan AN.81 (D403): the read-back's correction may keep an item a review named, where it believes the finding mistaken, and say why
from the originals; the next review is given the item, the finding and the reason, and weighs them. What it names again is left out as
before (D369, D378). Code admits a kept item only where an issue named it, a reason is given, and it says the same after the
correction. Offline: scripted models and invented words; it proves what is asked and what an answer does, not how well a model
weighs a reason."""
import json

from nm.core_engine import research
from tests.read_backs import MESSAGE, changes, draft, fact, problem, read_back

WHY = "Bela's own words say that no timber ever reached her yard; the fact gives them to her as she said them."
EXTRA = "The weather that day was fine and dry."


def reviews(model):
    return [json.loads(call.user)["proposed_read_back"] for call in model.calls if call.operation == "core_intake_review"]


def kept(**over):
    return changes(kept=[{"id": "F2", "why": WHY}], **over)


def test_a_kept_item_stands_where_the_next_review_finds_its_reason_holds():
    proposal, plan, _, model = read_back([draft(), kept()], [[problem("F2")], []])
    assert [fact["statement"] for fact in proposal["understanding"]["facts"]] == [
        "she delivered the timber on 4 March", "no timber ever reached her yard"], "word for word as it was reviewed"
    assert "withheld" not in proposal
    assert reviews(model)[1]["kept"] == [{"id": "F2", "problem": problem("F2")["problem"], "why": WHY}]
    assert "kept" not in reviews(model)[0]


def test_a_kept_item_the_next_review_names_again_is_left_out():
    proposal, _, _, _ = read_back([draft(), kept()], [[problem("F2")], [problem("F2", said="Bela said it of the gate, not the yard.")]])
    assert [item["id"] for item in proposal["withheld"]] == ["F2", "summary.2"], "with the comparison that rests on it (D372)"
    assert len(proposal["understanding"]["facts"]) == 1


def test_only_what_an_issue_named_can_be_kept_and_only_with_a_reason():
    for given in ([{"id": "F1", "why": WHY}], [{"id": "F2", "why": "  "}], [{"id": "F9", "why": WHY}]):
        _, _, _, model = read_back([draft(), changes(kept=given)], [[problem("F2")], []])
        assert "kept" not in reviews(model)[1], given


def test_an_item_the_correction_changed_or_removed_is_not_kept():
    reworded = fact("F2", "Bela", "no timber reached her yard", "Bela says that no timber ever reached her yard.")
    for correction in (kept(facts=[reworded]), kept(remove=["F2"])):
        _, _, _, model = read_back([draft(), correction], [[problem("F2")], []])
        assert "kept" not in reviews(model)[1]


def test_a_passage_found_missing_can_be_kept_and_is_listed_again_with_the_reason():
    message = f"{MESSAGE} {EXTRA}"
    _, _, _, model = read_back([draft(), changes(kept=[{"id": "U1", "why": "It says nothing of the matter."}])],
                               [[problem("U1", said="The weather is left out.")], []], message)
    second = reviews(model)[1]
    assert second["kept"] == [{"id": "U1", "problem": "The weather is left out.", "why": "It says nothing of the matter."}]
    assert [item["words"] for item in second["passages_not_quoted"]] == [EXTRA]


def test_a_fact_found_otherwise_can_be_kept_and_is_asked_about_again_beside_the_reason():
    asks, later = "Please set out who says what.", "No letter to Bela yet."
    told = draft(asked=[asks], facts=[*draft()["facts"], fact("F3", "the advocate", "no letter has been sent to Bela", later)])
    otherwise = {"verdict": "sound", "problems": [], "read_closely": {"F3": {"answer": "otherwise", "why": "It is an instruction."}}}
    correction = changes(kept=[{"id": "F3", "why": "The advocate reports that no letter has gone; nothing asks NM to write."}])
    proposal, _, _, model = read_back([told, correction], [otherwise, []], f"{MESSAGE} {asks} {later}")
    second = reviews(model)[1]
    assert [row["id"] for row in second["read_closely"]] == ["F3"] and [held["id"] for held in second["kept"]] == ["F3"]
    assert len(proposal["understanding"]["facts"]) == 3, "the second review answered as set out: it stands"


def test_the_third_review_weighs_what_its_own_correction_kept():
    """D378: what only the second review names has one correction of its own; what that keeps is put to the third review."""
    first = fact("F1", "Asha", "she brought the timber on 4 March", "Asha told me that she delivered the timber on 4 March.")
    proposal, _, _, model = read_back([draft(), changes(facts=[first]), kept()], [[problem("F1")], [problem("F2")], []])
    third = reviews(model)[2]
    assert "F2" in third["items_to_check"] and [held["id"] for held in third["kept"]] == ["F2"]
    assert len(proposal["understanding"]["facts"]) == 2 and "withheld" not in proposal


def test_the_prompts_say_what_kept_is_for():
    written, checked = (" ".join(prompt.split()) for prompt in (research.INTAKE, research.INTAKE_REVIEW))
    assert "Read each issue against the originals before you act on it." in written
    assert "leave the item as it is and give the id the issue names in kept, with why" in written
    assert "Where kept is given" in checked and "where the reason holds, the item stands and needs no problem" in checked
    assert "kept" in research.INTAKE_CHANGES["properties"] and "kept" not in research.INTAKE_SCHEMA["properties"]
