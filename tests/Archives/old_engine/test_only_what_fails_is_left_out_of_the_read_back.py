"""Plan AN.62, step 1 (D369): the factual read-back of a new matter leaves out only the items still at fault after its one correction,
with what depends on them, and admits the rest as it was reviewed - it no longer refuses the whole message for one assertion. What
was left out is saved with the plan and said on the read-back card in code's words: the advocate's own words and where they stand,
never the assertion that failed. Offline: scripted models; every person and paper is invented. It proves the mechanism, not the
model's judgement of a speaker."""
import json
from copy import deepcopy

import pytest

from nm.core_engine import research
from nm.core_engine.calls import ReleaseWithheld
from nm.core_engine.matter_board import board
from nm.shared.model_port import SchemaViolation
from tests.read_backs import ASHA, BELA, BUYER, DIFFER, MESSAGE, changes, draft, fact, line, page, party, problem, read_back


def test_one_wrong_speaker_leaves_out_that_claim_and_admits_the_other():
    wrong = draft()
    wrong["facts"][1]["speaker"] = "the advocate"
    proposal, plan, ctx, model = read_back([wrong], [[problem("F2")]])
    kept = proposal["understanding"]
    written = {name: value for name, value in draft()["facts"][0].items() if name != "told_to"}  # D427: saved only where it names one
    assert kept["facts"] == [{**written, "fact": ASHA, "source": "t2:advocate"}], "the other claim as it was reviewed"
    assert [party["role"] for party in kept["parties"]] == [ASHA, ""], "out of the description that showed it, and no other"
    assert kept["summary"] == ASHA, "the summary keeps the claim that stands, and not the comparison that rested on the other"
    assert [(item["id"], item["words"]) for item in proposal["withheld"]] == [("F2", BUYER), ("summary.2", "")]
    said = research.withheld_said(plan)
    assert said == [f'A statement, resting on "{BUYER}" (your message).', "Part of the summary of the matter."]
    assert "the advocate" not in json.dumps([kept, said]), "never the assertion that failed, in any view"
    assert model.operations == ["core_intake_draft", "core_intake_review"] * 2, "one correction, as before"
    assert proposal["review_rounds"][-1]["verdict"] == "unavailable" and len(proposal["review_rounds"]) == 3


def test_the_correction_mends_the_claim_and_nothing_is_left_out():
    wrong = draft()
    wrong["facts"][1]["speaker"] = "the advocate"
    proposal, plan, _, model = read_back([wrong, changes(facts=[draft()["facts"][1]])], [[problem("F2")], []])
    assert proposal["understanding"]["facts"][1]["fact"] == BELA
    assert len(proposal["understanding"]["facts"]) == 2 and "withheld" not in proposal and research.withheld_said(plan) == []
    told = json.JSONDecoder().raw_decode(model.calls[2].user.split("issues found:\n")[1])[0]
    assert told["problems"][0]["items"] == ["F2"] and [fact["id"] for fact in told["draft"]["facts"]] == ["F1", "F2"]


def test_a_read_back_that_is_sound_is_saved_exactly_as_before():
    proposal, *_ = read_back([draft()], [[]])
    assert set(proposal) == {"understanding", "review_rounds", "failures", "statute_phrases", "judgment_phrases", "chronology",
                             "chronology_failures"}
    assert proposal["review_rounds"] == [{"code_problems": [], "verdict": "sound", "problems": []}]


def test_the_review_chooses_items_from_this_draft_s_own_identities_alone():
    _, _, _, model = read_back([draft()], [[]])
    offered = model.schemas[0]["properties"]["problems"]["items"]["properties"]["items"]
    assert offered["minItems"] == 1
    assert offered["items"]["enum"] == ["summary.1", "summary.2", "P1", "P1.role", "P2", "P2.role", "F1", "F2", "omitted"]
    shown = json.loads(model.calls[1].user)["proposed_read_back"]
    assert [(party["id"], party["role_id"]) for party in shown["parties"]] == [("P1", "P1.role"), ("P2", "P2.role")]
    assert "acts_for_id" not in shown["parties"][0], "no item where there is nothing"


@pytest.mark.parametrize("named", [[], ["F9"]])
def test_a_review_that_names_no_item_of_the_draft_is_not_admitted(named):
    with pytest.raises(SchemaViolation):
        read_back([draft()], [[problem(*named)]])


def test_an_expressly_confirmed_claim_stays_beside_a_relayed_claim_left_out():
    message = "I confirm that the lease began on 1 June. Chetan told me that the rent was doubled."
    given = draft(summary=[], parties=[], facts=[
        fact("F1", "the advocate", "the lease began on 1 June", "I confirm that the lease began on 1 June.", "confirmed"),
        fact("F2", "the advocate", "the rent was doubled", "Chetan told me that the rent was doubled.", "confirmed")])
    proposal, plan, *_ = read_back([given], [[problem("F2", said="A relayed account is given as confirmed.")]], message)
    kept, = proposal["understanding"]["facts"]
    assert (kept["id"], kept["certainty"]) == ("F1", "confirmed")
    assert research.withheld_said(plan) == [
        'A statement, resting on "Chetan told me that the rent was doubled." (your message).']


def test_conflicting_papers_leave_out_the_one_misattributed_and_say_its_page():
    first, second = "Received 40 bags in good order.", "Only 12 bags were received."
    documents = [page(1, first, "Receipt"), page(3, second, "Survey", document=2)]
    given = draft(summary=[], parties=[], facts=[
        fact("F1", "", "40 bags were received in good order", first),
        fact("F2", "the storekeeper who signed the Receipt", "only 12 bags were received", second)])
    proposal, plan, *_ = read_back([given], [[problem("F2", said="The Survey says this, not the Receipt.")]], "See the papers.", documents)
    assert proposal["understanding"]["facts"][0]["fact"] == "According to Receipt: 40 bags were received in good order."
    assert [fact["id"] for fact in proposal["understanding"]["facts"]] == ["F1"]
    left, = proposal["withheld"]
    assert (left["document"], left["page"], left["source"]) == ("Survey", 3, "t1:d2p3")
    assert research.withheld_said(plan) == [f'A statement, resting on "{second}" (Survey, page 3).']


def test_an_ambiguous_identity_takes_its_party_with_it_and_never_says_the_name():
    given = draft(parties=[party("Asha", "F1"), party(
        "Bela Traders", "F2", parts=[{"proceeding": "Suit 1", "part": "defendant", "words": BUYER}])])
    proposal, plan, *_ = read_back([given], [[problem("P2", "P2.role", said="Bela and Bela Traders may differ.")]])
    assert [party["who"] for party in proposal["understanding"]["parties"]] == ["Asha"]
    assert [item["id"] for item in proposal["withheld"]] == ["P2", "summary.2"], "said once, with the comparison, which may name them"
    assert [held["fact"] for held in proposal["understanding"]["facts"]] == [ASHA, BELA], "what was said stands, and who said it"
    assert "Bela Traders" not in " ".join(research.withheld_said(plan))


def test_a_party_s_role_alone_is_left_out_and_the_party_stays():
    given = draft(parties=[party("Asha", "F1"), party("Bela", "F1")])
    proposal, plan, *_ = read_back([given], [[problem("P2.role", said="What Asha says does not describe Bela.")]])
    assert proposal["understanding"]["parties"][1] == {"who": "Bela", "role": "", "role_facts": [], "parts": [], "acts_for": ""}
    assert len(proposal["understanding"]["facts"]) == 2 and proposal["understanding"]["summary"] == f"{ASHA} {DIFFER}"
    assert research.withheld_said(plan) == ["The description of Bela."], "and nothing else"


def test_representation_left_out_leaves_open_whom_the_advocate_acts_for():
    message = f"{MESSAGE} I act for Asha."
    given = draft()
    given["parties"][0]["acts_for"] = "I act for Asha."
    proposal, plan, ctx, _ = read_back([given], [[problem("P1.acts_for", said="Only implied.")]], message)
    assert proposal["understanding"]["parties"][0] == {"who": "Asha", "role": ASHA, "role_facts": ["F1"], "parts": [], "acts_for": ""}
    assert research.acting_for(proposal["understanding"], ctx) == [], "so NM asks (AN.63)"
    assert research.withheld_said(plan)[0] == 'Asha as the party you act for, resting on "I act for Asha." (your message).'


def test_an_unanchored_fact_is_left_out_on_code_s_own_check_though_the_review_was_sound():
    given = draft()
    given["facts"][1]["advocate_words"] = "Bela signed for the timber."
    proposal, plan, *_ = read_back([given], [[]])
    assert [fact["id"] for fact in proposal["understanding"]["facts"]] == ["F1"]
    assert proposal["withheld"][0]["words"] == "", "words no original holds are never shown"
    assert research.withheld_said(plan)[0] == "A statement, resting on words NM could not place in one of your messages or papers."


def test_a_figure_worked_out_in_a_comparison_costs_that_line_of_the_summary_alone():
    message = f"{MESSAGE} The price was Rs. 40,000 and Rs. 10,000 was paid."
    given = draft(summary=[line("F1"), line("F1", "F2", comparison="Together they leave Rs. 30,000 owed.")])
    proposal, plan, *_ = read_back([given], [[]], message)
    assert proposal["understanding"]["summary"] == ASHA and len(proposal["understanding"]["facts"]) == 2
    assert research.withheld_said(plan) == ["Part of the summary of the matter."]


def test_something_the_read_back_omits_is_said_and_takes_nothing_with_it():
    proposal, plan, *_ = read_back([draft()], [[problem("omitted", said="The delivery place is not set out.")]])
    assert proposal["understanding"]["summary"] and len(proposal["understanding"]["facts"]) == 2
    assert research.withheld_said(plan) == ["Something in your message or papers that this read-back does not set out."]


def test_a_correction_that_comes_back_unusable_leaves_the_reviewed_draft_without_its_items_at_fault():
    contradictory = {"verdict": "sound", "problems": [problem("F1")]}
    proposal, _, _, model = read_back([draft()], [[problem("F2")], contradictory])
    assert [fact["id"] for fact in proposal["understanding"]["facts"]] == ["F1"]
    assert model.operations == ["core_intake_draft", "core_intake_review"] * 2


def test_a_read_back_with_nothing_of_the_account_left_is_withheld():
    with pytest.raises(ReleaseWithheld):
        read_back([draft()], [[problem("F1", "F2")]])


def test_what_was_left_out_is_checked_again_as_it_is_read_and_the_board_says_it_in_code_s_words():
    proposal, plan, ctx, _ = read_back([draft()], [[problem("F2", said="The wrong speaker said this.")]])
    again = research.accept(proposal, ctx)
    assert again["proposal"] == proposal
    forged = deepcopy(proposal)
    forged["withheld"][0]["words"] = "Bela admits that she took the timber."
    with pytest.raises(SchemaViolation):
        research.accept(forged, ctx)
    row = {"turn_id": "t2", "message": MESSAGE, "documents": [], "activities": {
        "research": {"contract": research.CONTRACT, "plan": plan, "searches": {}, "failures": {}, "picks": {}}}, "records": {},
        "response": {"at": "2026-12-03T00:00:00+00:00"}}
    seen = board([row])["understanding"]
    assert seen["confirmed"] is False
    assert seen["open_points"] == [f'NM left out: A statement, resting on "{BUYER}" (your message).',
                                   "NM left out: Part of the summary of the matter."]
