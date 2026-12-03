"""Plan AN.62 (D378): an item of a factual read-back that stood through the first review, and that only the second names, has one
correction of its own before it can be left out. The third review decides on what that correction wrote or changed, on the items it
was made for, and on what it left unquoted; what stood through two reviews stands. Offline: scripted models; every person and paper
is invented. It proves what code asks, keeps and leaves out, not how well the writer mends or the reviewer reads."""
import json

import pytest

from nm.core_engine import matter_board, research
from nm.core_engine.calls import ALLOWANCE, CorrectionUnavailable, TurnCalls
from nm.shared.model_port import ProviderUnavailable
from tests.read_backs import (
    ASHA,
    BELA,
    DIFFER,
    MESSAGE,
    SELLER,
    Intake,
    changes,
    context,
    draft,
    fact,
    line,
    page,
    party,
    problem,
    read_back,
)

THIRD = "Chetan told me that he drove the van."
FOURTH = "Divya told me that it rained."
WIDER = f"{MESSAGE} {THIRD} {FOURTH} I act for Asha. Please find whether she can recover the price."
CHETAN = "According to Chetan: he drove the van."
DIVYA = "According to Divya: it rained."
TWICE = ["core_intake_draft", "core_intake_review"] * 2
THRICE = ["core_intake_draft", "core_intake_review"] * 3
#: The first correction, of F4 alone, and what the second review then names, F3: two items that have nothing to do with each other.
MENDED = changes(facts=[fact("F4", "Divya", "it rained hard", FOURTH)])
RAINED = "According to Divya: it rained hard."
DROVE = changes(facts=[fact("F3", "Chetan", "he drove the van to the yard", THIRD)])


def whole(**over):
    return draft(**{
        "facts": [*draft()["facts"], fact("F3", "Chetan", "he drove the van", THIRD), fact("F4", "Divya", "it rained", FOURTH)],
        "parties": [party("Asha", "F1", acts_for="I act for Asha."), party("Bela", "F2"), party("Chetan", "F3")],
        "summary": [line("F1"), line("F1", "F2", comparison=DIFFER), line("F3"), line("F4")],
        "asked": ["Please find whether she can recover the price."], **over})


def ran(second, again=None, third=(), first=("F4",), mended=MENDED, start=None, message=WIDER, documents=()):
    """The read-back when the first review names `first`, the second `second`, and the third `third`."""
    drafts = [start or whole(), mended, *([again] if again is not None else [])]
    reviews = [[problem(*first)], [problem(*second, said="A new problem.")] if second else [], *([list(third)] if again is not None else [])]
    proposal, plan, ctx, model = read_back(drafts, reviews, message, documents)
    return proposal, model


def texts(proposal):
    return [item["fact"] for item in proposal["understanding"]["facts"]]


def left(proposal):
    return [item["id"] for item in proposal.get("withheld", [])]


def asked(model):
    """What the third review was put to, beside the whole read-back."""
    return json.loads(model.calls[5].user)["proposed_read_back"]


def given_to(call):
    """The problems a correction's writer was given."""
    return json.loads(call.user.split("Proposed factual read-back and issues found:")[1])["problems"]


def named_in(call):
    return [name for one in given_to(call) for name in one["items"]]


# ---------------------------------------------------------------------------------------- what only the second review names ---

def test_it_is_corrected_and_shown_rather_than_left_out():
    proposal, model = ran(["F3"], DROVE)
    assert model.operations == THRICE
    assert texts(proposal) == [ASHA, BELA, "According to Chetan: he drove the van to the yard.", RAINED]
    assert left(proposal) == []


def test_a_second_review_that_names_nothing_new_makes_no_further_call():
    assert ran([])[1].operations == TWICE
    again = ran(["F4"])  # what the first review named, named again: it has had its correction
    assert again[1].operations == TWICE and left(again[0]) == ["F4"]


def test_the_writer_is_asked_for_the_items_named_now_and_no_others():
    proposal, model = ran(["F3"], DROVE)
    assert named_in(model.calls[4]) == ["F3"]
    assert named_in(model.calls[2]) == ["F4"]


def test_an_item_named_by_both_reviews_is_left_out_though_the_third_passes_it():
    proposal, model = ran(["F3", "F4"], changes(facts=[fact("F3", "Chetan", "he drove the van to the yard", THIRD),
                                                        fact("F4", "Divya", "it did not rain", FOURTH)]))
    assert model.operations == THRICE and named_in(model.calls[4]) == ["F3"]
    assert texts(proposal) == [ASHA, BELA, "According to Chetan: he drove the van to the yard."]
    assert left(proposal) == ["F4"]


def test_an_item_named_by_both_is_the_same_where_its_number_changed():
    """The correction takes F1 out, so what was F4 is F3 after it; the first review named it and the second names it again."""
    proposal, model = ran(["F3"], None, first=("F1", "F4"), mended=changes(
        facts=[fact("F4", "Divya", "it rained hard", FOURTH)], remove=["F1"]))
    assert model.operations == TWICE
    assert texts(proposal) == [BELA, CHETAN] and left(proposal) == ["F3"]


def test_what_the_first_correction_wrote_or_changed_has_had_its_correction():
    added = changes(facts=[fact("F4", "Divya", "it rained hard", FOURTH), fact("N1", "Asha", "she was paid nothing", SELLER)])
    proposal, model = ran(["F5"], mended=added)
    assert model.operations == TWICE and left(proposal) == ["F5"]
    proposal, model = ran(["summary.4"], first=("summary.4",), mended=changes(summary=[{"id": "summary.4", **line("F4", "F3", comparison="They differ.")}]))
    assert model.operations == TWICE


def test_a_view_whose_statement_changed_has_had_its_correction():
    proposal, model = ran(["P3.role"], first=("F3",), mended=changes(facts=[fact("F3", "Chetan", "he hired the van", THIRD)]))
    assert model.operations == TWICE and left(proposal) == ["P3.role"]


def test_a_view_whose_statement_stood_is_corrected():
    proposal, model = ran(["P3.role"], changes(parties=[{"id": "P3", **party("Chetan", "F4")}]))
    assert model.operations == THRICE
    assert [one["role_facts"] for one in proposal["understanding"]["parties"]][2] == ["F4"]


def test_a_passage_or_an_omission_alone_is_noted_as_now_and_makes_no_call():
    proposal, model = ran(["omitted"])
    assert model.operations == TWICE and left(proposal) == ["omitted"]


def test_one_of_two_items_alike_named_first_is_not_named_only_now():
    twice = whole(summary=[line("F1"), line("F1", "F2", comparison=DIFFER), line("F1", "F2", comparison=DIFFER)])
    proposal, model = ran(["summary.3"], start=twice, first=("summary.2",), mended=changes())
    assert model.operations == TWICE and left(proposal) == ["summary.3"]


def test_a_party_named_whole_has_its_own_items_with_it():
    proposal, model = ran(["P3"], changes(parties=[{"id": "P3", **party("Chetan Rao", "F3")}]))
    assert model.operations == THRICE
    assert [one["who"] for one in proposal["understanding"]["parties"]] == ["Asha", "Bela", "Chetan Rao"]


def test_a_party_whose_description_was_named_first_is_still_one_named_only_now_as_a_whole():
    proposal, model = ran(["P3"], changes(parties=[{"id": "P3", **party("Chetan Rao", "F3")}]), first=("P3.role",), mended=changes())
    assert model.operations == THRICE
    assert [one["who"] for one in proposal["understanding"]["parties"]][2] == "Chetan Rao"


# ------------------------------------------------------------------------------------------------------------ the third review ---

def test_the_third_review_is_asked_of_what_changed_and_of_nothing_else():
    proposal, model = ran(["F3"], DROVE)
    assert asked(model)["items_to_check"] == ["summary.3", "P3.role", "F3"]
    allowed = model.schemas[2]["properties"]["problems"]["items"]["properties"]["items"]["items"]["enum"]
    assert allowed == ["summary.3", "P3.role", "F3", "omitted"]
    assert "items_to_check" not in json.loads(model.calls[3].user)["proposed_read_back"]


def test_the_third_review_sees_the_whole_read_back_and_the_whole_message():
    proposal, model = ran(["F3"], DROVE)
    assert [one["id"] for one in asked(model)["facts"]] == ["F1", "F2", "F3", "F4"]
    assert WIDER in json.dumps(json.loads(model.calls[5].user)["original"])


def test_a_name_the_third_review_was_not_asked_of_is_refused_and_the_second_review_s_read_back_stands():
    proposal, model = ran(["F3"], DROVE, third=[problem("F1")])
    assert model.operations == THRICE
    assert texts(proposal) == [ASHA, BELA, RAINED] and "F3" in left(proposal)


def test_what_the_third_review_still_names_is_left_out_alone():
    proposal, model = ran(["F3"], DROVE, third=[problem("F3")])
    assert texts(proposal) == [ASHA, BELA, RAINED]
    assert [one["role_facts"] for one in proposal["understanding"]["parties"]] == [["F1"], ["F2"], []]
    assert left(proposal) == ["F3"]


def test_an_item_the_writer_left_as_it_was_is_still_put_to_the_third_review():
    proposal, model = ran(["F3"], changes(), third=[problem("F3")])
    assert "F3" in asked(model)["items_to_check"]
    assert "F3" in left(proposal)


def test_a_comparison_resting_on_what_changed_is_read_again_and_another_is_not():
    start = whole(summary=[line("F1"), line("F1", "F3", comparison="These bear on each other."), line("F1", "F2", comparison=DIFFER)])
    proposal, model = ran(["F3"], DROVE, start=start)
    assert {"summary.2", "P3.role", "F3"} <= set(asked(model)["items_to_check"])
    assert "summary.3" not in asked(model)["items_to_check"]


def test_a_changed_subject_puts_every_comparison_to_the_third_review():
    start = whole(subjects=[{"identifier": "the van", "what": "the van Chetan drove", "words": THIRD}])
    proposal, model = ran(["S1"], changes(subjects=[{"id": "S1", "identifier": "the van", "what": "the van named by Chetan",
                                                     "words": THIRD}]), start=start)
    assert {"S1", "summary.2"} <= set(asked(model)["items_to_check"])


def test_an_item_the_third_review_names_that_the_second_correction_added_is_left_out_alone():
    added = changes(facts=[*DROVE["facts"], fact("N1", "Asha", "she was paid nothing", SELLER)])
    proposal, model = ran(["F3"], added, third=[problem("F5")])
    assert "According to Asha: she was paid nothing." not in texts(proposal)
    assert "According to Chetan: he drove the van to the yard." in texts(proposal)


def test_a_passage_the_correction_leaves_unquoted_is_put_to_the_third_review():
    proposal, model = ran(["F3"], changes(remove=["F3"]))
    assert [one["words"] for one in asked(model)["passages_not_quoted"]] == [THIRD]
    passage = asked(model)["passages_not_quoted"][0]["id"]
    allowed = model.schemas[2]["properties"]["problems"]["items"]["properties"]["items"]["items"]["enum"]
    assert passage in allowed
    proposal, model = ran(["F3"], changes(remove=["F3"]), third=[problem("U1")])
    assert left(proposal) == ["U1"] and proposal["withheld"][0]["words"] == THIRD


def test_a_passage_that_was_unquoted_before_is_not_put_to_it():
    proposal, model = ran(["F3"], DROVE, message=f"{WIDER} Only the hall door is blue.")
    assert asked(model).get("passages_not_quoted") is None


def test_where_the_correction_leaves_nothing_to_check_the_whole_is_read():
    """The line that is taken out shows only what another line shows: nothing is changed and no words are left unquoted."""
    start = whole(summary=[line("F1"), line("F1", "F2", comparison=DIFFER), line("F3"), line("F4"), line("F2")])
    proposal, model = ran(["summary.5"], changes(remove=["summary.5"]), start=start)
    assert "items_to_check" not in asked(model)
    assert model.operations == THRICE and left(proposal) == []


def test_an_item_of_a_party_the_first_review_named_whole_has_had_its_correction():
    proposal, model = ran(["P3.role"], first=("P3",), mended=changes())
    assert model.operations == TWICE and left(proposal) == ["P3.role"]


def test_a_problem_with_nothing_named_only_now_is_not_put_to_the_writer():
    reviews = [[problem("F4")], [problem("F3", said="It is wrong."), problem("F4", said="Still wrong.")], []]
    proposal, plan, ctx, model = read_back([whole(), MENDED, DROVE], reviews, WIDER)
    given = given_to(model.calls[4])
    assert [(one["problem"], one["items"]) for one in given] == [("It is wrong.", ["F3"])]


def test_a_view_of_an_item_whose_speaker_alone_changed_is_read_again():
    proposal, model = ran(["F3"], changes(facts=[fact("F3", "Chetan Rao", "he drove the van", THIRD)]))
    assert asked(model)["items_to_check"] == ["summary.3", "P3.role", "F3"]


def test_a_passage_left_unquoted_is_put_to_the_third_review_beside_what_changed():
    proposal, model = ran(["F3", "P2.role"], changes(parties=[{"id": "P2", **party("Bela", "F4")}], remove=["F3"]))
    assert "P2.role" in asked(model)["items_to_check"]
    assert [one["words"] for one in asked(model)["passages_not_quoted"]] == [THIRD]


def test_the_third_review_reads_as_hard_as_the_second():
    proposal, model = ran(["F3"], DROVE)
    assert model.calls[5].effort == model.calls[3].effort


def test_what_code_finds_in_the_second_correction_is_left_out_though_the_third_review_passes_it():
    proposal, model = ran(["F3"], changes(facts=[fact("F3", "Chetan", "he drove the van away", "he drove the van away at night")]))
    assert model.operations == THRICE
    assert left(proposal) == ["F3"] and RAINED in texts(proposal)


# ------------------------------------------------------------------------------------------------- what was at fault before it ---

def test_what_both_reviews_named_is_found_again_after_the_second_correction_renumbers():
    """The second correction takes out F1: the item both reviews named is F3 of that draft, and it alone is left out."""
    proposal, model = ran(["F1", "F4"], changes(remove=["F1"]))
    assert named_in(model.calls[4]) == ["F1"]
    assert texts(proposal) == [BELA, CHETAN] and "F3" in left(proposal)


def test_a_named_passage_stays_noted_unless_the_second_correction_quotes_it():
    """The second review names F3 and a passage that nothing quotes: the passage was no item of the correction, and is noted."""
    start = whole(facts=[*draft()["facts"], fact("F3", "Chetan", "he drove the van", THIRD)], summary=[line("F1"), line("F3")])
    reviews = [[problem("F1")], [problem("F3", said="It is wrong."), problem("U1", said="Missing.")], []]
    proposal, plan, ctx, model = read_back([start, changes(facts=[fact("F1", "Asha", "she sent the timber", SELLER)]), DROVE], reviews, WIDER)
    assert named_in(model.calls[4]) == ["F3"]
    assert left(proposal) == ["U1"] and proposal["withheld"][0]["words"] == FOURTH
    quoting = changes(facts=[*DROVE["facts"], fact("N1", "Divya", "it rained", FOURTH)])
    proposal, plan, ctx, model = read_back([start, changes(facts=[fact("F1", "Asha", "she sent the timber", SELLER)]), quoting], reviews, WIDER)
    assert left(proposal) == [] and "According to Divya: it rained." in texts(proposal)


def test_an_omission_named_by_the_second_review_is_noted_though_another_item_was_corrected():
    proposal, model = ran(["F3", "omitted"], DROVE)
    assert model.operations == THRICE and left(proposal) == ["omitted"]


def test_what_code_finds_stays_at_fault_until_it_is_mended():
    """The quoted words of S1 stand in no one place, which code finds in every draft: they are not among what only the second names."""
    start = whole(subjects=[{"identifier": "the gate", "what": "the gate", "words": "the gate"}])
    proposal, model = ran(["F3"], DROVE, start=start)
    assert model.operations == THRICE and named_in(model.calls[4]) == ["F3"]
    assert "S1" in left(proposal) and "According to Chetan: he drove the van to the yard." in texts(proposal)


# --------------------------------------------------------------------------------------------------------- when it is not made ---

def bound(drafts, reviews, **kwargs):
    model = Intake(drafts, reviews)
    calls = TurnCalls(model, **kwargs)
    return research.intake(calls, context(WIDER)), model, calls


def test_its_allowance_is_its_own_and_one():
    plan, model, calls = bound([whole(), MENDED, DROVE], [[problem("F4")], [problem("F3")], []])
    assert model.operations == THRICE
    assert (calls.used("guided_intake"), calls.used("guided_intake.again"), calls.corrections_used) == (1, 1, 2)


def test_a_turn_with_no_corrections_left_keeps_the_second_review_s_read_back():
    plan, model, calls = bound([whole(), MENDED, DROVE], [[problem("F4")], [problem("F3")], []], corrections_used=ALLOWANCE - 1)
    assert model.operations == TWICE
    assert left(plan["proposal"]) == ["F3"]


def test_an_unusable_correction_leaves_the_second_review_s_read_back():
    class Wrong(Intake):
        def structured(self, prompt, schema, tier, **kwargs):
            if prompt.operation == "core_intake_draft" and len(self.operations) == 4:
                self.calls.append(prompt)
                raise research.SchemaViolation("not in the form")
            return super().structured(prompt, schema, tier, **kwargs)
    model = Wrong([whole(), MENDED], [[problem("F4")], [problem("F3")], []])
    plan = research.intake(TurnCalls(model), context(WIDER))
    assert left(plan["proposal"]) == ["F3"] and RAINED in texts(plan["proposal"])


def test_an_unusable_third_review_is_not_asked_for_twice_and_leaves_the_second_review_s_read_back():
    plan, model, calls = bound([whole(), MENDED, DROVE], [[problem("F4")], [problem("F3")], {"verdict": "sound", "problems": [problem("F3")]}])
    assert model.operations == THRICE and calls.corrections_used == 2
    assert left(plan["proposal"]) == ["F3"] and RAINED in texts(plan["proposal"])


def test_an_outage_in_it_stops_the_turn_as_one_in_the_first_correction_does():
    class Down(Intake):
        def structured(self, prompt, schema, tier, **kwargs):
            if len(self.operations) == 4:
                self.calls.append(prompt)
                raise ProviderUnavailable("down")
            return super().structured(prompt, schema, tier, **kwargs)
    with pytest.raises(ProviderUnavailable):
        research.intake(TurnCalls(Down([whole(), MENDED, DROVE], [[problem("F4")], [problem("F3")], []])), context(WIDER))


def test_a_first_slip_of_form_leaves_no_first_correction_and_so_none_of_the_second():
    """A slip of the first draft's form spends the first correction, as before this: what its review names is left out."""
    class Slip(Intake):
        def structured(self, prompt, schema, tier, **kwargs):
            if prompt.operation == "core_intake_review" and not getattr(self, "slipped", False):
                self.slipped = True
                self.calls.append(prompt)
                raise research.SchemaViolation("not in the form")
            return super().structured(prompt, schema, tier, **kwargs)
    model = Slip([whole()], [[problem("F3")]])
    plan = research.intake(TurnCalls(model), context(WIDER))
    assert model.operations == ["core_intake_draft", "core_intake_review", "core_intake_review"]
    assert "F3" in left(plan["proposal"])


def test_a_stop_by_the_release_boundary_is_not_taken_for_a_correction_that_cannot_be_made():
    class Ends(Intake):
        def structured(self, prompt, schema, tier, **kwargs):
            if len(self.operations) == 4:
                self.calls.append(prompt)
                raise CorrectionUnavailable("spent elsewhere")
            return super().structured(prompt, schema, tier, **kwargs)
    plan = research.intake(TurnCalls(Ends([whole(), MENDED, DROVE], [[problem("F4")], [problem("F3")], []])), context(WIDER))
    assert left(plan["proposal"]) == ["F3"]


# ----------------------------------------------------------------------------------------------------------- what is kept ---

def test_the_saved_rounds_hold_the_third_review_and_the_read_back_reads_as_confirmed():
    proposal, model = ran(["F3"], DROVE)
    assert [one["verdict"] for one in proposal["review_rounds"]] == ["revise", "revise", "sound"]
    assert matter_board._confirmed({"plan": {"proposal": proposal}}) == {"confirmed": True, "open_points": []}


def test_what_is_still_left_out_reads_as_not_confirmed():
    proposal, model = ran(["F3"], DROVE, third=[problem("F3")])
    assert [one["verdict"] for one in proposal["review_rounds"]] == ["revise", "revise", "revise", "unavailable"]
    assert not matter_board._confirmed({"plan": {"proposal": proposal}})["confirmed"]


def test_a_paper_s_statement_named_only_now_is_corrected_with_its_place():
    paper = page(1, "Goods were counted at the gate.")
    start = whole(facts=[*whole()["facts"], fact("F5", "", "goods were counted", "Goods were counted at the gate.")])
    mended = changes(facts=[fact("F4", "Divya", "it rained hard", FOURTH)])
    proposal, model = ran(["F5"], changes(facts=[fact("F5", "Ravi", "goods were counted", "Goods were counted at the gate.")]),
                          start=start, mended=mended, documents=[paper])
    assert "According to Ravi, in Delivery note: goods were counted." in texts(proposal)
    assert left(proposal) == []
