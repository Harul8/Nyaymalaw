"""Plan AN.62, step 2 (D372): what one source says is written once in a new matter's read-back, with who said it, who passed it on and
the original it stands in, and every view - the facts, each party's description, the summary - shows that one text by its identity.
The writer has no place to word an assertion a second time, so no view can change its speaker; code checks what each view chooses as
the read-back is made, as it is saved and as it is read. Offline: scripted models; every person and paper is invented. It proves the
mechanism, not the model's judgement of a speaker."""
import json
from copy import deepcopy

import pytest

from nm.core_engine import research
from nm.core_engine.matter_board import board
from nm.shared.model_port import SchemaViolation, require_schema
from tests.read_backs import (
    ASHA,
    BELA,
    BUYER,
    DIFFER,
    MESSAGE,
    SELLER,
    draft,
    fact,
    line,
    page,
    party,
    problem,
    read_back,
)
from tests.read_backs import understanding as planned


def seen(plan, message=MESSAGE, documents=()):
    """The board's own reading of a read-back, as its card is made from it."""
    row = {"turn_id": "t2", "message": message, "documents": list(documents), "records": {},
           "activities": {"research": {"contract": research.CONTRACT, "plan": plan, "searches": {}, "failures": {}, "picks": {}}},
           "response": {"at": "2026-12-03T00:00:00+00:00"}}
    return board([row])


# -------------------------------------------------------------------------------------------------------- one text, every view ---

def test_every_view_shows_the_same_text():
    proposal, plan, *_ = read_back([draft()], [[]])
    kept = proposal["understanding"]
    assert [held["fact"] for held in kept["facts"]] == [ASHA, BELA]
    assert [held["role"] for held in kept["parties"]] == [ASHA, BELA]
    assert kept["summary"] == f"{ASHA} {DIFFER}"
    assert kept["summary_lines"] == [line("F1"), line("F1", "F2", comparison=DIFFER)]
    read = seen(plan)
    assert (read["summary"], [held["role"] for held in read["parties"]], [held["fact"] for held in read["facts"]]) == (
        kept["summary"], [ASHA, BELA], [ASHA, BELA]), "the board reads the same text, unchanged"


def test_the_writer_is_given_no_place_to_word_an_assertion_again():
    form = research.INTAKE_SCHEMA["properties"]
    assert set(form["parties"]["items"]["properties"]) == {"who", "role_facts", "parts", "acts_for"}
    assert set(form["summary"]["items"]["properties"]) == {"facts", "comparison"}
    described = draft()
    described["parties"][1]["role"] = "buyer, who the advocate says refused the timber"
    with pytest.raises(SchemaViolation):
        require_schema(described, research.INTAKE_SCHEMA)


@pytest.mark.parametrize("told, document, said", [
    (("Asha", ""), "", "According to Asha: the van left at six."),
    (("the driver", "Kavya Rao"), "", "According to the driver, through Kavya Rao: the van left at six."),
    (("Imran Sheikh", ""), "email.pdf", "According to Imran Sheikh, in email.pdf: the van left at six."),
    (("the driver", "Imran Sheikh"), "email.pdf", "According to the driver, through Imran Sheikh, in email.pdf: the van left at six."),
    (("", ""), "email.pdf", "According to email.pdf: the van left at six."),
    (("", "Imran Sheikh"), "email.pdf", "According to a person not identified, through Imran Sheikh, in email.pdf: the van left at six."),
    (("", ""), "", "According to a person not identified: the van left at six."),
    (("", "Kavya Rao"), "", "According to a person not identified, through Kavya Rao: the van left at six."),
])
def test_the_text_says_who_said_it_who_passed_it_on_and_the_paper_and_never_supplies_an_identity(told, document, said):
    speaker, through = told
    assert research._as_told({"speaker": speaker, "reported_by": through, "statement": "the van left at six"}, document) == said


def test_a_relayed_account_in_a_paper_keeps_its_speaker_its_reporter_and_its_page():
    words = "The driver told me that the van left at six."
    given = draft(summary=[line("F1")], parties=[party("the driver", "F1")], facts=[
        fact("F1", "the driver", "the van left at six", words, reported_by="Imran Sheikh")])
    documents = [page(2, words, "email.pdf")]
    proposal, *_ = read_back([given], [[]], "See the paper.", documents)
    kept, = proposal["understanding"]["facts"]
    said = "According to the driver, through Imran Sheikh, in email.pdf: the van left at six."
    assert kept == {"id": "F1", "fact": said, "speaker": "the driver", "reported_by": "Imran Sheikh",
                    "statement": "the van left at six", "certainty": "reported", "advocate_words": words, "source": "t1:d1p2"}
    assert proposal["understanding"]["parties"][0]["role"] == proposal["understanding"]["summary"] == said


def test_conflicting_papers_are_two_assertions_and_the_comparison_rests_on_both():
    first, second = "Received 40 bags in good order.", "Only 12 bags were received."
    documents = [page(1, first, "Receipt"), page(3, second, "Survey", document=2)]
    differ = "The two papers differ on how many bags were received."
    given = draft(parties=[], summary=[line("r", "s", comparison=differ)], facts=[
        fact("r", "", "40 bags were received in good order", first), fact("s", "", "only 12 bags were received", second)])
    proposal, *_ = read_back([given], [[]], "See the papers.", documents)
    kept = proposal["understanding"]
    assert [held["fact"] for held in kept["facts"]] == ["According to Receipt: 40 bags were received in good order.",
                                                        "According to Survey: only 12 bags were received."]
    assert kept["summary"] == differ and kept["summary_lines"][0]["facts"] == ["F1", "F2"]


# ------------------------------------------------------------------------------------------------------- an identity code owns ---

def test_each_assertion_has_an_identity_code_gives_and_the_views_follow_it():
    given = draft(summary=[line("the buyer's")], parties=[party("Bela", "the buyer's")], facts=[
        fact("seller's", "Asha", "she delivered the timber on 4 March", SELLER),
        fact("the buyer's", "Bela", "no timber ever reached her yard", BUYER)])
    proposal, *_ = read_back([given], [[]])
    kept = proposal["understanding"]
    assert [held["id"] for held in kept["facts"]] == ["F1", "F2"]
    assert kept["parties"][0]["role_facts"] == ["F2"] and kept["summary"] == BELA


def test_the_same_assertion_given_twice_is_one():
    given = draft(summary=[line("F2", "F3")], parties=[party("Bela", "F3")])
    given["facts"].append({**given["facts"][1], "id": "F3"})
    proposal, *_ = read_back([given], [[]])
    kept = proposal["understanding"]
    assert [held["id"] for held in kept["facts"]] == ["F1", "F2"]
    assert kept["summary"] == kept["parties"][0]["role"] == BELA, "shown once where both its ids were chosen"


@pytest.mark.parametrize("change", ["unheld", "shared"])
def test_a_choice_of_what_is_no_one_assertion_is_left_out_alone(change):
    given = draft(summary=[line("F1")], parties=[party("Asha", "F1"), party("Bela", "F9")])
    if change == "shared":
        given["parties"][1] = party("Bela", "F2")
        given["facts"].append(fact("F2", "Bela", "she never ordered any timber", BUYER))
    proposal, plan, _, model = read_back([given], [[]])
    assert proposal["understanding"]["parties"][1]["role"] == "" and proposal["understanding"]["parties"][0]["role"] == ASHA
    assert proposal["understanding"]["summary"] == ASHA
    assert research.withheld_said(plan) == ["The description of Bela."]
    assert model.operations == ["core_intake_draft", "core_intake_review"] * 2, "corrected once first"


def test_a_choice_never_falls_on_another_assertion_that_took_the_number():
    given = draft(summary=[], parties=[party("Bela", "F1")], facts=[fact("a", "Asha", "she delivered the timber on 4 March", SELLER)])
    proposal, *_ = read_back([given], [[]])
    assert proposal["understanding"]["parties"][0]["role"] == "", "the writer named no such assertion, though code's first is F1"


@pytest.mark.parametrize("shows", [line("F1", comparison=DIFFER), line(comparison=DIFFER), line()])
def test_a_comparison_rests_on_two_assertions_and_a_line_on_one(shows):
    proposal, plan, *_ = read_back([draft(summary=[line("F2"), shows])], [[]])
    assert proposal["understanding"]["summary"] == BELA
    assert research.withheld_said(plan) == ["Part of the summary of the matter."]


def test_a_comparison_is_said_in_words_and_not_by_the_ids_of_statements():
    given = draft(summary=[line("F1"), line("F1", "F2", comparison="F1 reports a delivery that F2 denies.")])
    proposal, plan, *_ = read_back([given], [[]])
    assert proposal["understanding"]["summary"] == ASHA
    assert research.withheld_said(plan) == ["Part of the summary of the matter."]


def test_words_that_name_another_party_do_not_say_the_advocate_acts_for_this_one():
    message = f"{MESSAGE} I appear for Asha."
    given = draft(parties=[party("Asha", "F1"), party("Advocate", acts_for="I appear for Asha.")])
    proposal, plan, ctx, _ = read_back([given], [[]], message)
    assert research.acting_for(proposal["understanding"], ctx) == [], "left open, so NM asks"
    assert "client" not in proposal["understanding"]["parties"][1]
    for named in (party("Asha", "F1", acts_for="I appear for Asha."), party("the seller", "F1", acts_for="I appear for Asha.")):
        proposal, *_ = read_back([draft(parties=[named, party("Bela", "F2")])], [[]], message)
        assert proposal["understanding"]["parties"][0]["client"] is True, "in their name, or by a name no other party has"


@pytest.mark.parametrize("speaker, said", [("advocate", "the advocate"), ("The Advocate", "the advocate"), ("Advocate Rao", "Advocate Rao")])
def test_the_advocate_is_called_one_thing_and_is_no_go_between_in_their_own_message(speaker, said):
    message = "I confirm that the lease began on 1 June. Chetan told me that the rent was doubled."
    given = draft(summary=[], parties=[], facts=[
        fact("F1", speaker, "the lease began on 1 June", "I confirm that the lease began on 1 June.", "confirmed"),
        fact("F2", "Chetan", "the rent was doubled", "Chetan told me that the rent was doubled.", reported_by="advocate")])
    proposal, *_ = read_back([given], [[]], message)
    assert [held["fact"] for held in proposal["understanding"]["facts"]] == [
        f"According to {said}: the lease began on 1 June.", "According to Chetan: the rent was doubled."]


# ------------------------------------------------------------------------------------------------------ the whole display reviewed ---

def test_the_review_reads_each_text_once_with_who_said_it_and_every_view_by_identity():
    _, _, _, model = read_back([draft()], [[]])
    shown = json.loads(model.calls[1].user)["proposed_read_back"]
    assert json.dumps(shown).count(ASHA) == json.dumps(shown).count(BELA) == 1
    assert shown["facts"][0] == {"id": "F1", "shown": ASHA, "speaker": "Asha", "reported_by": "", "certainty": "reported",
                                 "statement": "she delivered the timber on 4 March", "source_words": SELLER,
                                 "source": "t2:advocate", "shown_from": "advocate message"}
    assert shown["summary"] == [{"id": "summary.1", **line("F1")}, {"id": "summary.2", **line("F1", "F2", comparison=DIFFER)}]
    assert [(held["role_id"], held["role_facts"]) for held in shown["parties"]] == [("P1.role", ["F1"]), ("P2.role", ["F2"])]


def test_a_wrong_speaker_is_one_fault_and_goes_from_every_view():
    wrong = draft(summary=[line("F2"), line("F1")])
    wrong["facts"][1]["speaker"] = "Asha"
    proposal, plan, *_ = read_back([wrong], [[problem("F2")]])
    assert "no timber" not in json.dumps({name: proposal["understanding"][name] for name in ("facts", "parties", "summary")})
    assert proposal["understanding"]["summary"] == ASHA
    assert research.withheld_said(plan) == [f'A statement, resting on "{BUYER}" (your message).']


def test_the_correction_is_given_the_draft_in_the_identities_it_answers_in():
    _, _, _, model = read_back([draft()], [[problem("F2")], []])
    told = json.JSONDecoder().raw_decode(model.calls[2].user.split("issues found:\n")[1])[0]["draft"]
    assert [held["id"] for held in told["facts"]] == ["F1", "F2"]
    assert [held["role_facts"] for held in told["parties"]] == [["F1"], ["F2"]]
    assert told["facts"][1]["advocate_words"] == BUYER


# ----------------------------------------------------------------------------------------------------------- the advocate's own words ---

def test_what_the_advocate_asks_and_rules_out_are_their_own_words():
    message = f"{MESSAGE} Please find whether Asha can recover the price. Do not write to Bela."
    given = draft(asked=["Please find whether Asha can recover the price.", "Advise Asha to sue."], ruled_out=["Do not write to Bela."])
    proposal, plan, *_ = read_back([given], [[]], message)
    assert proposal["understanding"]["asked"] == ["Please find whether Asha can recover the price."]
    assert proposal["understanding"]["ruled_out"] == ["Do not write to Bela."]
    assert proposal["understanding"]["summary"] == f"{ASHA} {DIFFER}" and len(proposal["understanding"]["facts"]) == 2
    assert research.withheld_said(plan) == ["Something read as what you ask."]


def test_a_paper_s_words_are_not_what_the_advocate_asks():
    given = draft(asked=["Please return the timber."])
    proposal, *_ = read_back([given], [[]], MESSAGE, [page(1, "Please return the timber.", "Letter")])
    assert proposal["understanding"]["asked"] == []


def test_a_request_left_out_shows_the_advocate_the_words_it_rested_on():
    message = f"{MESSAGE} Bela wants the price returned."
    proposal, plan, *_ = read_back([draft(asked=["Bela wants the price returned."])], [[problem("A1", said="Bela's wish.")]], message)
    assert proposal["understanding"]["asked"] == []
    assert research.withheld_said(plan) == ['Something read as what you ask, resting on "Bela wants the price returned." (your message).']


# ------------------------------------------------------------------------------------------------------- code's checks of its words ---

def test_a_paper_s_name_is_not_a_figure_the_writer_worked_out():
    words = "The timber was not received."
    given = draft(summary=[line("F1")], parties=[], facts=[fact("F1", "", "the timber was not received", words)])
    proposal, plan, *_ = read_back([given], [[]], "See the paper.", [page(1, words, "Notice for Rs. 40,000")])
    assert "withheld" not in proposal and proposal["understanding"]["summary"].startswith("According to Notice for Rs. 40,000: ")


def test_a_figure_worked_out_in_a_statement_is_its_own_fault_alone():
    given = draft()
    given["facts"][1]["statement"] = "timber worth Rs. 30,000 never reached her yard"
    proposal, plan, *_ = read_back([given], [[]])
    assert [held["id"] for held in proposal["understanding"]["facts"]] == ["F1"]
    assert [item["id"] for item in proposal["withheld"]] == ["F2", "summary.2"]


# ------------------------------------------------------------------------------------------------------------ as saved and as read ---

def forged(change):
    proposal, _, ctx, _ = read_back([draft()], [[]])
    again = deepcopy(proposal)
    change(again["understanding"])
    return again, ctx


CHANGES = {
    "a description's speaker": lambda kept: kept["parties"][1].update(role=BELA.replace("Bela", "the advocate")),
    "the summary's speaker": lambda kept: kept.update(summary=kept["summary"].replace("Asha", "Bela", 1)),
    "a fact's text": lambda kept: kept["facts"][1].update(fact=BELA.replace("Bela", "the advocate")),
    "a fact's speaker": lambda kept: kept["facts"][1].update(speaker="the advocate"),
    "a fact's original": lambda kept: kept["facts"][1].update(advocate_words="No timber came."),
    "a choice of nothing held": lambda kept: kept["parties"][1].update(role_facts=["F9"]),
    "a fact without its parts": lambda kept: kept["facts"][1].pop("statement"),
    "a description that chose nothing": lambda kept: kept["parties"][1].update(role_facts=[]),
}


@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES)
def test_a_view_that_is_not_the_assertion_it_names_is_refused_as_it_is_saved_and_read(change):
    again, ctx = forged(change)
    with pytest.raises(SchemaViolation):
        research.accept(again, ctx)


def test_a_sound_read_back_is_accepted_again_exactly():
    again, ctx = forged(lambda kept: None)
    assert research.accept(again, ctx)["proposal"] == again


def test_a_plan_saved_without_them_reads_as_before_and_earlier_contracts_take_none():
    _, ctx = forged(lambda kept: None)
    before = {"understanding": {**planned(disputes=0, words=SELLER), "facts": [
        {"id": "F1", "fact": "Asha reported delivering the timber.", "advocate_words": SELLER, "certainty": "reported"}],
        "parties": [{"who": "Asha", "role": "seller"}], "summary": "Asha reports a delivery."},
        "review_rounds": [], "failures": [], "statute_phrases": [], "judgment_phrases": [], "chronology": [], "chronology_failures": []}
    assert research.accept(before, ctx)["proposal"] == before
    earlier = research.SCHEMA_V14["properties"]["understanding"]["properties"]
    assert "summary_lines" not in earlier and "statement" not in earlier["facts"]["items"]["properties"]
    for form in (research.UNDERSTANDING_V13, research.UNDERSTANDING):
        assert "summary_lines" not in form["properties"] and "statement" not in form["properties"]["facts"]["items"]["properties"]
        assert "role_facts" not in form["properties"]["parties"]["items"]["properties"]


def test_a_paper_named_as_its_own_speaker_is_said_once():
    documents = [page(1, "Received 40 bags in good order.", "Receipt.pdf")]
    for speaker, reported_by in (("Receipt.pdf", ""), ("", "receipt.PDF"), ("receipt.pdf", "Receipt.pdf")):
        given = draft(summary=[line("F1")], parties=[], facts=[
            fact("F1", speaker, "40 bags were received", "Received 40 bags in good order.", reported_by=reported_by)])
        proposal, *_ = read_back([given], [[]], "See the paper.", documents)
        held, = proposal["understanding"]["facts"]
        assert (held["fact"], held["speaker"], held["reported_by"]) == (
            "According to Receipt.pdf: 40 bags were received.", "", "")


def test_what_the_advocate_tells_nm_to_do_or_not_to_do_is_written_and_checked_as_that_and_never_as_a_fact():
    """D386: eight of the twelve unsupported assertions of the blind matters were one short instruction set out as a fact. D432: the
    writer is told so again, beside fa190ee7's sentences on keeping each direction under its own source."""
    written, checked = (" ".join(prompt.split()) for prompt in (research.INTAKE, research.INTAKE_REVIEW))
    assert ("What they tell you to do, not to do or not to do yet is theirs to you about this work: it belongs there, and is no fact of "
            "the matter.") in written
    assert written.index("is no fact of the matter") < written.index("Keep each independent request or restriction")
    assert "Put what the advocate expressly asked in asked, and what they expressly ruled out in ruled_out" in written
    assert "Preserve a direction to NM even if carrying it out belongs to another stage" in written
    assert "A reported direction may repeat the advocate's own instruction; preserve each under its actual source and purpose" in written
    assert "nothing the advocate tells NM to do or not to do is set out as a fact instead" in checked
