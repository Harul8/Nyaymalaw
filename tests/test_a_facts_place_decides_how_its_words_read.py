"""Plan AN.62 (D391): a fact whose place in the advocate's messages decides how its words read - beside what they ask of NM, inside a
sentence other facts rest on, or reported through others - is put to the review of the read-back one by one, and the review's form has
an answer for each. Words beside a request whose sentence has no verb of its own are shown as the advocate wrote them, and NM takes them
neither for what is so nor for what they want done (D393, D395). Offline: scripted models and invented words; it proves what is asked and what an answer
does, not how well a model answers."""
import json
from copy import deepcopy

import pytest

from nm.core_engine import research
from nm.core_engine.calls import TurnCalls
from nm.core_engine.matter_board import board
from nm.shared.model_port import SchemaViolation
from tests.accounts import ASKED, MESSAGE as ACCOUNT, Matter, account, given
from tests.read_backs import BUYER, MESSAGE, Intake, changes, draft, fact, line, page, party, problem, read_back

ASKS, LATER = "Please set out who says what.", "No letter to Bela yet."
TOLD = f"{MESSAGE} {ASKS} {LATER}"
NOT_SENT = fact("F3", "the advocate", "no letter has been sent to Bela", LATER)
OWN_WORDS = {"words": LATER, "source": "t2:advocate", "document": "", "page": 0}


def told(**over):
    """The read-back that sets the line after the request out as a fact."""
    return draft(asked=[ASKS], facts=[*draft()["facts"], NOT_SENT], **over)


def answer(value, why="", identity="F3", problems=(), **parts):
    """The review's answer for one fact; "either": its sentence has no verb of its own (D395)."""
    if value == "either":
        value, parts = "as_set_out", {"verb": "", **parts}
    return {"verdict": "revise" if problems else "sound", "problems": list(problems),
            "read_closely": {identity: {"answer": value, "why": why, **parts}}}


def asked(call):
    return {row["id"]: row["asked"] for row in json.loads(call.user)["proposed_read_back"].get("read_closely", ())}


def sentences(call):
    return {row["id"]: row["sentence"] for row in json.loads(call.user)["proposed_read_back"].get("read_closely", ())}


def listed(message, facts, documents=(), **over):
    """What the review is asked to read closely of these facts."""
    given_draft = draft(summary=[line(facts[0]["id"])], parties=[], facts=facts, **over)
    _, _, _, model = read_back([given_draft], [[]], message, documents)
    return asked(next(call for call in model.calls if call.operation == "core_intake_review"))


# ------------------------------------------------------------------------------------------------------- which facts are listed ---

def test_a_fact_given_to_the_advocate_beside_what_they_ask_is_read_closely():
    _, _, _, model = read_back([told()], [[]], TOLD)
    assert asked(model.calls[1]) == {"F3": [research._BESIDE_A_REQUEST]}
    form = model.schemas[0]["properties"]["read_closely"]["properties"]["F3"]["properties"]
    assert form["answer"]["enum"] == ["as_set_out", "otherwise"], "that words can be read either way is not answered: code finds it"
    assert list(form) == ["verb", "answer", "why"], "what its sentence is comes before what its words say"
    assert sentences(model.calls[1]) == {"F3": LATER}
    assert list(model.schemas[0]["properties"])[0] == "read_closely", "answered before the verdict is given"


@pytest.mark.parametrize("message, request_, ruled", [
    (f"{LATER} {ASKS} {MESSAGE}", [ASKS], []), (f"{MESSAGE} Do not call her. {LATER}", [], ["Do not call her."]),
    (f"{MESSAGE} Please set out who says what: no letter to Bela yet.", ["Please set out who says what"], [])])
def test_before_it_after_it_and_in_the_same_sentence(message, request_, ruled):
    words = LATER if LATER in message else "no letter to Bela yet."
    found = listed(message, [*draft()["facts"], {**NOT_SENT, "advocate_words": words}], asked=request_, ruled_out=ruled)
    assert research._BESIDE_A_REQUEST in found["F3"]


@pytest.mark.parametrize("message, facts", [
    (f"{ASKS} {MESSAGE} {LATER}", [*draft()["facts"], NOT_SENT]),  # not beside it
    (f"{MESSAGE} {ASKS}", draft()["facts"]),  # beside it, and somebody else's
    (f"{MESSAGE} {ASKS}", [fact("F1", "Bela", "no timber ever reached her yard", BUYER)])])
def test_a_fact_that_stands_apart_or_is_somebody_elses_is_not(message, facts):
    assert listed(message, facts, asked=[ASKS]) == {}


def test_a_fact_of_a_paper_is_not_listed_for_what_stands_in_a_message():
    paper = [page(1, f"{ASKS} {LATER}")]
    assert listed(f"{MESSAGE} {ASKS}", [*draft()["facts"], {**NOT_SENT, "advocate_words": LATER}], paper, asked=[ASKS]) == {}


CLAUSE = "Asha says that she delivered the timber and kept the weighbridge slip her contract requires."


def test_a_fact_given_to_the_advocate_in_a_sentence_of_somebody_elses_account_is_read_closely():
    facts = [fact("F1", "Asha", "she delivered the timber", "Asha says that she delivered the timber"),
             fact("F2", "the advocate", "her contract requires a weighbridge slip", "kept the weighbridge slip her contract requires.")]
    assert listed(CLAUSE, facts) == {"F2": [research._IN_A_SENTENCE.format(others="F1", rest="rests")]}


def test_one_that_opens_the_sentence_is_listed_where_another_is_somebody_elses():
    facts = [fact("F1", "the advocate", "Asha sells timber", "Asha, who sells timber,"),
             fact("F2", "Asha", "she delivered it", "Asha, who sells timber, says that she delivered it.")]
    assert set(listed("Asha, who sells timber, says that she delivered it.", facts)) == {"F1"}


def test_words_that_begin_inside_a_sentence_another_fact_rests_on_are_listed_whoever_says_them():
    message = "I have seen the receipt for the yard, which stands in Asha's name."
    facts = [fact("F1", "the advocate", "the advocate has seen a receipt", "I have seen the receipt"),
             fact("F2", "the advocate", "the yard stands in Asha's name", "for the yard, which stands in Asha's name.")]
    assert listed(message, facts) == {"F2": [research._IN_A_SENTENCE.format(others="F1", rest="rests")]}
    three = [*facts, fact("F3", "the advocate", "there is a yard", "the yard")]
    assert listed(message, three)["F2"] == [research._IN_A_SENTENCE.format(others="F1 and F3", rest="rest")]


def test_a_whole_sentence_of_its_own_and_one_fact_of_a_sentence_are_not():
    message = "The yard is Asha's. I saw the receipt for it."
    assert listed(message, [fact("F1", "the advocate", "the yard is Asha's", "The yard is Asha's."),
                            fact("F2", "the advocate", "the receipt is for it", "the receipt for it.")]) == {}


def test_a_fact_that_reached_the_advocate_through_others_is_read_closely_and_one_in_a_paper_is_not():
    message = "Asha tells me her driver heard from Chetan that the yard was locked."
    facts = [fact("F1", "Chetan", "the yard was locked", message, reported_by="the driver")]
    assert listed(message, facts) == {"F1": [research._THROUGH_OTHERS]}
    written = "Chetan told the driver that the yard was locked."
    assert listed("See the note.", [fact("F1", "Chetan", "the yard was locked", written, reported_by="the driver")],
                  [page(1, written)]) == {}


def test_the_spaces_and_lines_of_a_message_do_not_hide_a_fact():
    broken = "No letter to\nBela yet."
    assert "F3" in listed(f"{MESSAGE}\n\n{ASKS}\n{broken}", [*draft()["facts"], {**NOT_SENT, "advocate_words": broken}], asked=[ASKS])


def test_where_nothing_is_listed_the_review_is_asked_for_exactly_as_before():
    _, _, _, model = read_back([draft()], [[]])
    assert list(model.schemas[0]["properties"]) == ["verdict", "problems"]
    assert "read_closely" not in json.loads(model.calls[1].user)["proposed_read_back"]


def test_every_fact_listed_has_an_answer_or_the_review_is_not_admitted():
    class Silent(Intake):
        def structured(self, prompt, schema, tier, **kwargs):
            result = super().structured(prompt, schema, tier, **kwargs)
            if prompt.operation == "core_intake_review":
                result.data.pop("read_closely")
            return result
    from tests.test_core_research import context
    with pytest.raises(SchemaViolation):
        research.intake(TurnCalls(Silent([told()], [[]])), context(TOLD))


def test_no_more_are_listed_than_a_form_takes():
    sentences = [f"Item {number} was not counted." for number in range(research.MOST_NAMED + 5)]
    facts = [fact(f"F{number}", "the advocate", f"item {number} was not counted", words) for number, words in enumerate(sentences, 1)]
    message = " ".join(f"{words} Say so of {number}." for number, words in enumerate(sentences))
    found = listed(message, facts, asked=[f"Say so of {number}." for number in range(len(sentences))])
    assert len(found) == research.MOST_NAMED


# -------------------------------------------------------------------------------------------------------- what an answer does ---

def test_as_set_out_changes_nothing():
    proposal, plan, _, model = read_back([told()], [answer("as_set_out")], TOLD)
    assert len(proposal["understanding"]["facts"]) == 3 and "withheld" not in proposal and research.either_way(plan) == []
    assert model.operations == ["core_intake_draft", "core_intake_review"]


def test_otherwise_is_a_fault_of_that_fact_and_is_corrected():
    why = "The advocate tells NM not to write to Bela yet."
    mended = changes(ruled_out=[{"id": "N1", "ruled_out": LATER}], remove=["F3"])
    proposal, _, _, model = read_back([told(), mended], [answer("otherwise", why), []], TOLD)
    assert proposal["understanding"]["ruled_out"] == [LATER] and len(proposal["understanding"]["facts"]) == 2
    issue, = json.JSONDecoder().raw_decode(model.calls[2].user.split("issues found:\n")[1])[0]["problems"]
    assert issue["problem"] == why and issue["items"] == ["F3"] and issue["fix"]
    assert proposal["review_rounds"][0] == {"code_problems": [], "verdict": "revise", "problems": [
        {"problem": why, "fix": issue["fix"]}]}, "the record says the review asked for a correction"
    assert "withheld" not in proposal


def test_one_still_found_otherwise_is_left_out_and_the_rest_stands():
    proposal, plan, _, _ = read_back([told()], [answer("otherwise", "It is an instruction.")], TOLD)
    assert [item["id"] for item in proposal["withheld"]] == ["F3"] and len(proposal["understanding"]["facts"]) == 2
    assert research.withheld_said(plan) == [f'A statement, resting on "{LATER}" (your message).'] and research.either_way(plan) == []


def test_an_answer_with_no_reason_still_asks_for_the_correction():
    _, _, _, model = read_back([told(), changes(remove=["F3"])], [answer("otherwise", "  "), []], TOLD)
    issue, = json.JSONDecoder().raw_decode(model.calls[2].user.split("issues found:\n")[1])[0]["problems"]
    assert issue["problem"].strip()


def test_a_fact_the_review_names_itself_is_not_named_twice():
    _, _, _, model = read_back([told(), changes(remove=["F3"])], [answer("otherwise", "Why.", problems=[problem("F3")]), []], TOLD)
    assert len(json.JSONDecoder().raw_decode(model.calls[2].user.split("issues found:\n")[1])[0]["problems"]) == 1


def test_words_that_can_be_read_either_way_are_shown_as_they_stand_and_no_correction_is_asked_for():
    given_draft = told(summary=[line("F1"), line("F3"), line("F1", "F3", comparison="Neither has written.")],
                       parties=[party("Asha", "F1"), party("Bela", "F2", "F3")])
    proposal, plan, ctx, model = read_back([given_draft], [answer("either", "Not yet sent, or not to be sent.")], TOLD)
    kept = proposal["understanding"]
    assert model.operations == ["core_intake_draft", "core_intake_review"], "no correction, and nothing is withheld as a fault"
    assert [item["fact"] for item in kept["facts"]] == [item["fact"] for item in read_back([draft()], [[]])[0]["understanding"]["facts"]]
    assert "letter" not in json.dumps([kept["summary"], kept["parties"], kept["facts"]]), "in no view, and no comparison rests on it"
    assert kept["ruled_out"] == [], "and it is not taken as an instruction either"
    assert research.either_way(plan) == [OWN_WORDS]
    assert [item["kind"] for item in proposal["withheld"]] == ["either", "summary"]
    assert research.withheld_said(plan) == ["Part of the summary of the matter."], "its words are said once, under their own heading"
    assert "unquoted" not in proposal
    assert proposal["review_rounds"][0] == {"code_problems": [], "verdict": "sound", "problems": []}
    assert research.accept(deepcopy(proposal), ctx)["proposal"] == proposal, "and is read again as it was saved"


SEEN = "I have not seen the weighbridge slip."


@pytest.mark.parametrize("words, verb, taken", [
    (LATER, "", True), (LATER, "   ", True), (LATER, " . ", True),  # whoever sets it out supplies the verb
    (LATER, "has been sent", True), (LATER, "let", True),  # the reader's verb is not the sentence's
    (SEEN, "have seen", False), (SEEN, "have", False), (SEEN, "HAVE Seen", False), ("Spoke to Bela once.", "spoke", False),
    (SEEN, "have seen it", True), (SEEN, "saw", True), (SEEN, "slips", True)])  # every word of it is the sentence's, or it is not its verb
def test_words_beside_a_request_are_taken_neither_way_where_their_sentence_has_no_verb(words, verb, taken):
    held = draft(asked=[ASKS], facts=[*draft()["facts"], fact("F3", "the advocate", "something of the matter", words)])
    _, plan, _, model = read_back([held], [answer("as_set_out", verb=verb)], f"{MESSAGE} {ASKS} {words}")
    assert [item["words"] for item in research.either_way(plan)] == ([words] if taken else [])
    assert model.operations == ["core_intake_draft", "core_intake_review"]


def test_a_verb_of_another_sentence_is_not_this_ones():
    message = f"{MESSAGE} {ASKS} {LATER} No letter has been sent before."
    _, plan, _, _ = read_back([told()], [answer("as_set_out", verb="has been sent")], message)
    assert [item["words"] for item in research.either_way(plan)] == [LATER]


def test_words_with_no_verb_are_taken_neither_way_whatever_else_is_answered():
    _, plan, _, model = read_back([told()], [answer("otherwise", "It is an instruction.", verb="")], TOLD)
    assert research.either_way(plan) == [OWN_WORDS] and model.operations == ["core_intake_draft", "core_intake_review"]


RECEIPTS = "The receipts are signed by the landlord Bela."


def two_of_one_sentence(first, second, sentence=RECEIPTS):
    """A read-back with two facts of one sentence beside a request, and the verb the review gives for each."""
    facts = [fact("F3", "the advocate", "the receipts are signed", sentence), fact("F4", "the advocate", "Bela is the landlord", "the landlord Bela")]
    parts = {"F3": first, "F4": second}
    review = {"verdict": "sound", "problems": [], "read_closely": {name: {"verb": verb} for name, verb in parts.items()}}
    return draft(asked=[ASKS], facts=[*draft()["facts"], *facts]), review, f"{MESSAGE} {ASKS} {sentence}"


@pytest.mark.parametrize("first, second, taken", [("are", "", 0), ("", "are", 0), ("", "", 2), ("were", "", 2)])
def test_a_verb_found_by_one_answer_is_the_sentences_for_every_fact_that_rests_on_it(first, second, taken):
    held, review, message = two_of_one_sentence(first, second)
    _, plan, _, _ = read_back([held], [review], message)
    assert len(research.either_way(plan)) == taken


def test_a_verb_found_by_an_earlier_review_is_the_sentences_still():
    held, review, message = two_of_one_sentence("are", "")
    review = {**review, "verdict": "revise", "problems": [problem("F4")]}
    mended = changes(facts=[{**held["facts"][3], "statement": "Bela is the landlord of the yard"}])
    again = {"verdict": "sound", "problems": [], "read_closely": {"F4": {"verb": ""}}}
    proposal, plan, _, model = read_back([held, mended], [review, again], message)
    assert [set(asked(call)) for call in model.calls if call.operation == "core_intake_review"] == [{"F3", "F4"}, {"F4"}]
    assert research.either_way(plan) == [] and "withheld" not in proposal


def test_a_sentence_found_with_no_verb_has_none_for_a_fact_set_out_on_it_later():
    first = {"verdict": "revise", "problems": [problem("F2")], "read_closely": {"F3": {"verb": ""}}}
    mended = changes(facts=[{**draft()["facts"][1], "statement": "no timber came to her yard"},
                            fact("N1", "the advocate", "Bela is owed a letter", "letter to Bela")])
    proposal, plan, _, model = read_back([told(), mended], [first, {"verdict": "sound", "problems": [], "read_closely": {
        "F4": {"verb": ""}}}], TOLD)
    assert [set(asked(call)) for call in model.calls if call.operation == "core_intake_review"] == [{"F3"}, {"F4"}]
    assert len(research.either_way(plan)) == 2 and len(proposal["understanding"]["facts"]) == 2


def test_a_verb_of_one_sentence_is_not_another_ones():
    held, review, message = two_of_one_sentence("are", "")
    later = fact("F5", "the advocate", "no letter has been sent to Bela", LATER)
    review["read_closely"]["F5"] = {"verb": ""}
    _, plan, _, _ = read_back(
        [{**held, "asked": [ASKS, "Say so."], "facts": [*held["facts"], later]}], [review], f"{message} Say so. {LATER}")
    assert [item["words"] for item in research.either_way(plan)] == [LATER]


def test_a_fact_not_asked_for_its_verb_is_as_it_was_answered():
    facts = [fact("F1", "Asha", "she delivered the timber", "Asha says that she delivered the timber"),
             fact("F2", "the advocate", "her contract requires a weighbridge slip", "kept the weighbridge slip her contract requires.")]
    _, plan, _, _ = read_back([draft(summary=[line("F1")], parties=[], facts=facts)], [[]], CLAUSE)
    assert research.either_way(plan) == []


def test_only_words_beside_a_request_are_asked_for_their_verb():
    facts = [fact("F1", "Asha", "she delivered the timber", "Asha says that she delivered the timber"),
             fact("F2", "the advocate", "her contract requires a weighbridge slip", "kept the weighbridge slip her contract requires.")]
    _, _, _, model = read_back([draft(summary=[line("F1")], parties=[], facts=facts)], [[]], CLAUSE)
    form = model.schemas[0]["properties"]["read_closely"]["properties"]["F2"]["properties"]
    assert list(form) == ["answer", "why"] and sentences(model.calls[1]) == {"F2": CLAUSE}


def test_the_sentence_shown_is_the_whole_of_what_the_words_stand_in():
    words = "kept the slip. No letter to Bela yet."
    message = f"Asha kept the slip. No letter to Bela yet. {ASKS}"
    held = draft(asked=[ASKS], summary=[line("F1")], parties=[], facts=[fact("F1", "the advocate", "two things", words)])
    _, _, _, model = read_back([held], [[]], message)
    assert sentences(model.calls[1]) == {"F1": "Asha kept the slip. No letter to Bela yet."}


def test_the_words_alone_are_shown_where_nothing_else_is_left_out():
    proposal, plan, _, _ = read_back([told()], [answer("either", "Two ways.")], TOLD)
    assert research.either_way(plan) == [OWN_WORDS] and research.withheld_said(plan) == []
    assert proposal["review_rounds"][-1]["code_problems"] == [
        {"problem": f'Your words "{LATER}" can be read more than one way; NM has taken neither.', "fix": ""}]


def test_a_fault_the_review_also_names_in_it_asks_for_no_correction_of_it():
    proposal, plan, _, model = read_back([told()], [answer("either", "Two ways.", problems=[problem("F3")])], TOLD)
    assert model.operations == ["core_intake_draft", "core_intake_review"] and research.either_way(plan) == [OWN_WORDS]
    assert [item["kind"] for item in proposal["withheld"]] == ["either"]


def test_another_item_at_fault_is_corrected_and_the_words_are_shown_as_they_stand():
    mended = changes(facts=[{**draft()["facts"][1], "statement": "no timber came to her yard"}])
    first = answer("either", "Two ways.", problems=[problem("F2", "F3")])
    proposal, plan, _, model = read_back([told(), mended], [first, [problem("F3")]], TOLD)
    issue, = json.JSONDecoder().raw_decode(model.calls[2].user.split("issues found:\n")[1])[0]["problems"]
    assert issue["items"] == ["F2"], "the correction is asked for the other alone"
    assert research.either_way(plan) == [OWN_WORDS] and len(proposal["understanding"]["facts"]) == 2
    assert proposal["understanding"]["facts"][1]["statement"] == "no timber came to her yard"


def test_a_fact_whose_words_code_cannot_place_is_left_out_as_before_and_never_shown_as_the_advocates():
    proposal, plan, _, model = read_back([told()], [answer("either", "Two ways.")], f"{TOLD} {LATER}")
    assert asked(model.calls[1]) == {}, "what code cannot place stands nowhere to be read closely"
    assert [item["kind"] for item in proposal["withheld"] if item["id"] == "F3"] == ["fact"] and research.either_way(plan) == []


def test_a_read_back_of_nothing_but_such_words_and_what_is_asked_is_still_shown():
    only = draft(summary=[], parties=[], asked=[ASKS], facts=[{**NOT_SENT, "id": "F1"}])
    proposal, plan, _, _ = read_back([only], [answer("either", "Two ways.", identity="F1")], f"{ASKS} {LATER}")
    assert proposal["understanding"]["asked"] == [ASKS] and proposal["understanding"]["facts"] == []
    assert research.either_way(plan) == [OWN_WORDS]


def test_one_answered_is_not_asked_about_again_while_it_says_the_same():
    mended = changes(facts=[{**draft()["facts"][1], "statement": "no timber came to her yard"}])
    _, _, _, model = read_back([told(), mended], [answer("as_set_out", problems=[problem("F2")]), []], TOLD)
    assert [set(asked(call)) for call in model.calls if call.operation == "core_intake_review"] == [{"F3"}, set()]


def test_one_found_otherwise_is_asked_about_again_whether_it_changed_or_not():
    worded = changes(facts=[{**NOT_SENT, "statement": "nothing has been sent to Bela"}])
    for correction in (changes(), worded):
        _, _, _, model = read_back([told(), correction], [answer("otherwise", "Why."), answer("as_set_out")], TOLD)
        assert [set(asked(call)) for call in model.calls if call.operation == "core_intake_review"] == [{"F3"}, {"F3"}]


def test_one_changed_since_it_was_answered_is_asked_about_again():
    worded = changes(facts=[{**NOT_SENT, "statement": "nothing has been sent to Bela"}])
    _, _, _, model = read_back([told(), worded], [answer("as_set_out", problems=[problem("F3")]), []], TOLD)
    assert [set(asked(call)) for call in model.calls if call.operation == "core_intake_review"] == [{"F3"}, {"F3"}]


def test_one_only_the_second_review_finds_otherwise_has_its_one_correction():
    """D378's rule: what only that review finds has a correction of its own."""
    worded = changes(facts=[{**draft()["facts"][1], "statement": "no timber came to her yard"}],
                     asked=[{"id": "N1", "asked": ASKS}])
    out = changes(remove=["F3"], ruled_out=[{"id": "N1", "ruled_out": LATER}])
    first = draft(facts=[*draft()["facts"], NOT_SENT])  # beside no request until the correction sets the request out
    proposal, _, _, model = read_back([first, worded, out], [[problem("F2")], answer("otherwise", "It is an instruction."), []], TOLD)
    reviews = [call for call in model.calls if call.operation == "core_intake_review"]
    assert [set(asked(call)) for call in reviews] == [set(), {"F3"}, set()]
    assert proposal["understanding"]["ruled_out"] == [LATER] and len(proposal["understanding"]["facts"]) == 2
    assert "withheld" not in proposal


def test_what_only_the_third_review_finds_to_be_read_either_way_is_shown_as_it_stands():
    first = draft(facts=[*draft()["facts"], NOT_SENT])  # beside no request until the second correction sets the request out
    worded = changes(facts=[{**draft()["facts"][1], "statement": "no timber came to her yard"}])
    again = changes(facts=[{**NOT_SENT, "statement": "nothing has been sent to Bela"}], asked=[{"id": "N1", "asked": ASKS}])
    proposal, plan, _, model = read_back([first, worded, again], [[problem("F2")], [problem("F3")], answer("either")], TOLD)
    reviews = [call for call in model.calls if call.operation == "core_intake_review"]
    assert [set(asked(call)) for call in reviews] == [set(), set(), {"F3"}]
    assert research.either_way(plan) == [OWN_WORDS] and len(proposal["understanding"]["facts"]) == 2


def test_the_third_review_is_asked_only_about_what_it_decides_on():
    stays = fact("F4", "the advocate", "no call has been made", "No call was made.")
    message = f"{TOLD} Say so. No call was made."
    whole = draft(asked=[ASKS, "Say so."], facts=[*draft()["facts"], NOT_SENT, stays])
    mended = changes(facts=[{**draft()["facts"][0], "statement": "she brought the timber on 4 March"}])
    again = changes(facts=[{**draft()["facts"][1], "statement": "no timber came to her yard"}])
    _, _, _, model = read_back([whole, mended, again], [[problem("F1")], [problem("F2")], []], message)
    reviews = [call for call in model.calls if call.operation == "core_intake_review"]
    assert [set(asked(call)) for call in reviews] == [{"F3", "F4"}, set(), set()]


# ------------------------------------------------------------------------------------------------------- the prompts' own words ---

def test_the_prompts_define_whose_words_and_what_they_are_subject_to():
    written, checked = (" ".join(prompt.split()) for prompt in (research.INTAKE, research.INTAKE_REVIEW))
    assert "whoever signs a part of it for what that part says" in written and "signed that part of it" in checked
    assert "whatever it is said under or subject to" in written and "keeps what it is said under or subject to" in checked
    assert "that they may not be about the same needs the originals to leave that open" in checked
    for value in research.READ_CLOSELY:
        assert f"{value} where" in checked
    assert "either where" not in checked and "left empty where it has none" in checked
    assert "whichever part of it the fact rests on" in checked and "What else their sentence says is no fault of theirs." in checked
    assert "taken neither for what is so nor for what they want done or not done" in checked
    # D398: what the fact tells the advocate is weighed against what its words tell them, side by side before a fault is found
    assert "as_set_out where the fact, as it is shown, tells the advocate what those words tell them" in checked
    assert "otherwise where it tells them something else or gives them as somebody else's" in checked
    assert "set in why what the words say beside what the fact says instead, and read the two again" in checked
    assert "where they tell the advocate the same, however each is worded, it is as_set_out" in checked
    assert "with what and whose in why" not in checked


# ----------------------------------------------------------------------------------------- a later message, the page and the board ---

def test_a_later_message_is_told_of_them_and_takes_off_what_it_settles(served):
    message = f"{ACCOUNT} {LATER}"
    whole = account(facts=[*account()["facts"], NOT_SENT])
    matter = Matter(served, message=message, writes=[whole], reviews=[answer("either", "Two ways.")])
    matter.send()
    card = matter.stop()["read_back"]
    assert card["either"] == [{"words": LATER, "source": "turn-1:advocate", "document": "", "page": 0}] and card["withheld"] == []
    assert not any("letter" in item["fact"] for item in card["facts"]) and card["asked"] == [ASKED]
    matter.say("Please go on.", kind="information")
    card = matter.stop()["read_back"]
    assert [item["words"] for item in card["either"]] == [LATER], "a message that does not touch it leaves it said"
    assert not any(LATER in item["words"] for item in card["unquoted"]), "and it is said once"
    left, = given(matter.asked("core_intake_draft")[-1])["left_out"]
    assert (left["id"], left["kind"], left["words"], left["why"]) == ("L1", "either", LATER, research.NO_VERB)
    matter.writes = [changes(ruled_out=[{"id": "N1", "ruled_out": "do not write to Bela"}], remove=["L1"])]
    matter.say("By that I meant: do not write to Bela.")
    card = matter.stop()["read_back"]
    assert card["either"] == [] and "do not write to Bela" in card["ruled_out"]


def test_setting_the_words_themselves_out_takes_them_off(served):
    matter = Matter(served, message=f"{ACCOUNT} {LATER}", writes=[account(facts=[*account()["facts"], NOT_SENT])],
                    reviews=[answer("either", "Two ways.")])
    matter.send()
    matter.writes = [changes(ruled_out=[{"id": "N1", "ruled_out": LATER}])]
    matter.say("That last line is an instruction to you.")
    card = matter.stop()["read_back"]
    assert card["either"] == [] and card["ruled_out"] == [LATER]


def test_only_such_words_are_taken_off_by_their_id(served):
    third = "Their agent says that he kept the receipt."
    whole = account(facts=[*account()["facts"], fact("F3", "the owner", "he kept the receipt", third)])
    matter = Matter(served, message=f"{ACCOUNT} {third}", writes=[whole], reviews=[[problem("F3")], [problem("F3")]])
    matter.send()
    matter.writes = [changes(remove=["L1"])]
    matter.say("Please go on.", kind="information")
    assert third in matter.stop()["read_back"]["withheld"][0], "a fault left out stays said until it is set out"


def test_a_message_sent_later_is_read_closely_as_the_first_was(served):
    matter = Matter(served, message=f"{ACCOUNT} {LATER}", writes=[account(facts=[*account()["facts"], NOT_SENT])])
    matter.send()
    assert [row["id"] for row in matter.reviewed()[-1]["read_closely"]] == ["F3"]
    later = "Please add the notice date. No reply to Lata yet."
    matter.writes = [changes(asked=[{"id": "N1", "asked": "Please add the notice date."}],
                             facts=[fact("N2", "the advocate", "no reply has been sent to Lata", "No reply to Lata yet.")])]
    matter.reviews = [answer("either", "Two ways.", identity="F4")]
    matter.say(later)
    card = matter.stop()["read_back"]
    assert matter.reviewed()[-1]["read_closely"] == [{"id": "F4", "sentence": "No reply to Lata yet.", "asked": [
        research._BESIDE_A_REQUEST]}], "what stood is not asked about"
    assert [item["words"] for item in card["either"]] == ["No reply to Lata yet."]
    assert len(card["facts"]) == 3, "and it stands"


def test_what_the_writer_is_told_was_left_out_is_named_by_the_id_it_has_there(served):
    whole = account(facts=[*account()["facts"], fact("F3", "Lata", "she wrote", "Lata wrote."), NOT_SENT | {"id": "F4"}])
    said = problem("F3", said="F3 gives Lata what she did not say; F30 does not.")
    matter = Matter(served, message=f"{ACCOUNT} Lata wrote. Tell me. {LATER}", writes=[whole], reviews=[[said], [said]])
    matter.send()
    matter.say("Please go on.", kind="information")
    left = given(matter.asked("core_intake_draft")[-1])["left_out"]
    assert [item["why"] for item in left] == ["L1 gives Lata what she did not say; F30 does not."]


def test_they_go_with_the_account_into_its_plan_and_are_the_same_when_the_matter_is_opened_again(served):
    from nm.core_engine import steps
    matter = Matter(served, message=f"{ACCOUNT} {LATER}", writes=[account(facts=[*account()["facts"], NOT_SENT])],
                    reviews=[answer("either", "Two ways.")])
    matter.send()
    card = matter.stop()["read_back"]
    assert matter.stop()["read_back"] == card, "opened again as it was shown"
    matter.to(steps.OFFER)
    held = matter.proposal["withheld"]
    matter.to(steps.PROPOSED)
    assert matter.proposal["withheld"] == held and [item["kind"] for item in held] == ["either"]


def test_the_board_says_what_was_taken_neither_way_and_never_the_reading():
    _, plan, _, _ = read_back([told()], [answer("either", "Two ways.")], TOLD)
    row = {"turn_id": "t2", "message": TOLD, "documents": [], "activities": {
        "research": {"contract": research.CONTRACT, "plan": plan, "searches": {}, "failures": {}, "picks": {}}}, "records": {},
        "response": {"at": "2026-12-04T00:00:00+00:00"}}
    shown = board([row])["understanding"]
    assert shown["open_points"] == [f'Your words "{LATER}" can be read more than one way; NM has taken neither.']
    assert "has been sent" not in json.dumps(shown, ensure_ascii=False)
