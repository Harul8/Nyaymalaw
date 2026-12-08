"""Plan AN.62 (D391): a fact whose place in the advocate's messages decides how its words read - beside what they ask of NM, inside a
sentence other facts rest on, or reported through others - is put to the review of the read-back one by one, and the review's form has
an answer for each. The answer is the model's reading, acted on as it is given: code never takes words neither way (AN.81 D400, D401);
a read-back saved by the build that did (D393, D395) reads as saved. Offline: scripted models and invented words; it proves what is
asked and what an answer does, not how well a model answers."""
import json
from copy import deepcopy

import pytest

from nm.core_engine import research
from nm.core_engine.calls import TurnCalls
from nm.core_engine.matter_board import board
from nm.shared.model_port import ContextOverflow, SchemaViolation
from tests.accounts import ASKED, MESSAGE as ACCOUNT, Matter, account, given
from tests.read_backs import BUYER, MESSAGE, Intake, changes, context, draft, fact, line, page, problem, read_back

ASKS, LATER = "Please set out who says what.", "No letter to Bela yet."
TOLD = f"{MESSAGE} {ASKS} {LATER}"
NOT_SENT = fact("F3", "the advocate", "no letter has been sent to Bela", LATER)
OWN_WORDS = {"words": LATER, "source": "t2:advocate", "document": "", "page": 0}


def told(**over):
    """The read-back that sets the line after the request out as a fact."""
    return draft(asked=[ASKS], facts=[*draft()["facts"], NOT_SENT], **over)


def answer(value, why="", identity="F3", problems=()):
    """The review's answer for one fact, as the model gives it."""
    return {"verdict": "revise" if problems else "sound", "problems": list(problems),
            "read_closely": {identity: {"answer": value, "why": why}}}


#: The reason the build of D393-D399 gave for words it took neither way; a read-back it saved keeps it (P46).
OLD_WHY = "Its sentence has no verb of its own: it can say what is so, or what the advocate wants done or not done."


@pytest.fixture
def saved_neither_way(monkeypatch):
    """Read-backs as the build of D393-D399 saved them: the fact resting on LATER, left out, kept as the advocate's own words with
    that build's reason. No read-back is made so now (D401); these are what P46 says must read as saved."""
    without = research._without

    def as_saved(draft, problems, context):
        kept, withheld = without(draft, problems, context)
        return kept, [{**item, "kind": research.EITHER, "problem": OLD_WHY} if item["kind"] == "fact" and item["words"] == LATER
                      else item for item in withheld]
    monkeypatch.setattr(research, "_without", as_saved)


def asked(call):
    return {row["id"]: row["asked"] for row in json.loads(call.user)["proposed_read_back"].get("read_closely", ())
            if "sentence" in row}


def sentences(call):
    return {row["id"]: row["sentence"] for row in json.loads(call.user)["proposed_read_back"].get("read_closely", ())
            if "sentence" in row}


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
    assert form["answer"]["enum"] == ["as_set_out", "otherwise"], "the model's reading, with no 'either way' to answer"
    assert list(form) == ["why", "answer"], "source assessment before the verdict, with no verb check (D401)"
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


def test_a_relay_is_read_closely_in_an_advocate_message_or_a_paper():
    message = "Asha tells me her driver heard from Chetan that the yard was locked."
    facts = [fact("F1", "Chetan", "the yard was locked", message, reported_by="the driver")]
    assert listed(message, facts) == {"F1": [research._THROUGH_OTHERS]}
    written = "Chetan told the driver that the yard was locked."
    assert listed("See the note.", [fact("F1", "Chetan", "the yard was locked", written, reported_by="the driver")],
                  [page(1, written)]) == {"F1": [research._THROUGH_OTHERS]}


def test_the_spaces_and_lines_of_a_message_do_not_hide_a_fact():
    broken = "No letter to\nBela yet."
    assert "F3" in listed(f"{MESSAGE}\n\n{ASKS}\n{broken}", [*draft()["facts"], {**NOT_SENT, "advocate_words": broken}], asked=[ASKS])


def test_where_nothing_is_listed_the_review_is_asked_for_exactly_as_before():
    _, _, _, model = read_back([draft(summary=[line("F1")])], [[]])
    assert list(model.schemas[0]["properties"]) == ["verdict", "problems"]
    assert "read_closely" not in json.loads(model.calls[1].user)["proposed_read_back"]


def test_short_passage_labels_leave_the_complete_originals_available_to_review():
    qualification = "The receiver could inspect only the outer crate."
    long_page = ("The file lists the packages carried from the storage room to the delivery desk. " * 5
                 + qualification + " "
                 + "The entries give the sizes and positions of the packages on the trolley. " * 3)
    _, _, ctx, model = read_back([draft()], [[]], MESSAGE, [page(1, long_page)])
    view = json.loads(model.calls[1].user)
    labels = view["proposed_read_back"]["passages_not_quoted"]
    label, = [item for item in labels if item["source_id"] == ctx["documents"][0]["source_id"]]
    assert " … " in label["words"] and qualification not in label["words"]
    assert view["original"] == ctx
    assert view["original"]["documents"][0]["text"] == long_page


def test_an_intake_review_that_does_not_fit_sends_no_partial_input():
    ctx = context(MESSAGE)
    drafted = research.intake_draft(Intake([draft()], []), ctx)
    reviewer = Intake([], [[]])
    reviewer.budget = 1
    with pytest.raises(ContextOverflow):
        research._intake_review(reviewer, ctx, drafted, again=False)
    assert reviewer.calls == []


def test_an_explicitly_reviewed_summary_selection_can_follow_the_correction():
    later = "Asha checked her note and said she delivered it on 5 March, not 4 March."
    held = draft(summary=[line("F1"), line("F2")])
    amended = changes(facts=[fact("F3", "Asha", "she delivered it on 5 March, not 4 March", later)],
                      summary=[{"id": "summary.1", **line("F3")}, {"id": "summary.2", **line("F3")}])
    proposal, _, _, model = read_back([held, amended], [[problem("F1", "summary.1")], []], f"{MESSAGE} {later}")
    assert proposal["understanding"]["summary_lines"] == [line("F3"), line("F2")]
    assert len(proposal["understanding"]["facts"]) == 3
    assert model.operations == ["core_intake_draft", "core_intake_review"] * 2


def test_the_current_account_can_fault_a_summary_line_carried_from_a_standing_read_back():
    later = "Asha checked her note and said she delivered it on 5 March, not 4 March."
    before, current = context(MESSAGE), context(f"{MESSAGE}\n\n{later}")
    held = draft(summary=[line("F1"), line("F2")])
    standing = research.intake_draft(Intake([held], []), before)
    changed = {**held, "facts": [*held["facts"], fact("F3", "Asha", "she delivered it on 5 March, not 4 March", later)]}
    candidate = research.intake_draft(Intake([changed], []), current)
    since = research._Since({"understanding": standing}, before, current)
    reviewer = Intake([], [[problem("summary.1", said="The summary shows only Asha's earlier date.")]])
    result = research._intake_review(reviewer, current, candidate, again=False, since=since)
    view = json.loads(reviewer.calls[0].user)["proposed_read_back"]
    assert view["items_to_check"] == ["F3"]
    assert view["carried_summary_lines"] == ["summary.1", "summary.2"]
    assert [issue["items"] for issue in result["problems"]] == [["summary.1"]]


@pytest.mark.parametrize("dimension", ["scope", "roles", "status"])
def test_a_failed_comparison_scope_leaves_the_source_facts_and_subject_intact(dimension):
    source = draft()["facts"][0]["advocate_words"]
    held = draft(subjects=[{"identifier": "timber", "what": "Timber Asha told the advocate she delivered.", "words": source}])
    issue = {"verdict": "sound", "problems": [],
             "read_closely": {"summary.2": {"why": "The comparison goes beyond the limited accounts.", dimension: "unsupported"}}}
    proposal, _, _, model = read_back([held], [issue, issue])
    given = json.loads(model.calls[1].user)["proposed_read_back"]["read_closely"]
    assert given == [{"id": name, "asked": [research._PROJECTION_SCOPE]} for name in ("S1", "summary.2")]
    assert [item["id"] for item in proposal["withheld"]] == ["summary.2"]
    assert len(proposal["understanding"]["facts"]) == 2 and len(proposal["understanding"]["subjects"]) == 1


@pytest.mark.parametrize("identity", ["R1", "N1"])
def test_a_factual_limit_can_be_retained_after_removing_it_from_instructions(identity):
    limit = "The receipt gives no date."
    direction = "Please do not write to the tenant."
    original = f"{MESSAGE} {limit} {direction}"
    proposal = draft(summary=[line("F1")], ruled_out=[limit, direction])
    amended = changes(remove=["R1"], facts=[fact(identity, "the advocate", "The receipt gives no date", limit)])
    issue = answer("account", "It describes the contents of the receipt.", identity="R1")
    accepted, plan, context, model = read_back([proposal, amended], [issue, []], original)
    requested = json.loads(model.calls[1].user)["proposed_read_back"]["read_closely"]
    assert requested == [{"id": identity, "asked": [research._INSTRUCTION_SCOPE]} for identity in ("R1", "R2")]
    assert accepted["understanding"]["ruled_out"] == [direction]
    assert any(fact["advocate_words"] == limit for fact in accepted["understanding"]["facts"])
    assert research.accept(deepcopy(accepted), context)["proposal"] == plan["proposal"]
    assert model.operations == ["core_intake_draft", "core_intake_review"] * 2


@pytest.mark.parametrize("identity", ["A2", "N1"])
def test_a_misfiled_restriction_can_move_while_the_requested_work_stands(identity):
    request = "Please analyse the agreement."
    restriction = "Do not contact the vendor."
    original = f"{MESSAGE} {request} {restriction}"
    proposed = draft(summary=[line("F1")], asked=[request, restriction])
    amended = changes(remove=["A2"], ruled_out=[{"id": identity, "ruled_out": restriction}])
    issue = answer("ruled_out", "This excludes an action rather than requesting it.", identity="A2")
    accepted, _, _, _ = read_back([proposed, amended], [issue, []], original)
    assert accepted["understanding"]["asked"] == [request]
    assert accepted["understanding"]["ruled_out"] == [restriction]


def test_a_correction_proposing_conflicting_destinations_does_not_place_the_item():
    restriction = "Do not contact the vendor."
    proposed = draft(summary=[line("F1")], asked=[restriction])
    ambiguous = changes(remove=["A1"], ruled_out=[{"id": "A1", "ruled_out": restriction}],
                        facts=[fact("A1", "the advocate", "The vendor has never been contacted", restriction)])
    issue = answer("ruled_out", "This excludes an action.", identity="A1")
    accepted, _, _, _ = read_back([proposed, ambiguous], [issue, []], f"{MESSAGE} {restriction}")
    settled = accepted["understanding"]
    assert settled["asked"] == settled["ruled_out"] == []
    assert len(settled["facts"]) == 2


def test_every_fact_listed_has_an_answer_or_the_review_is_not_admitted():
    class Silent(Intake):
        def structured(self, prompt, schema, tier, **kwargs):
            result = super().structured(prompt, schema, tier, **kwargs)
            if prompt.operation == "core_intake_review":
                result.data.pop("read_closely")
            return result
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


@pytest.mark.parametrize("value, stands", [("as_set_out", True), ("otherwise", False)])
def test_a_line_with_no_verb_beside_a_request_is_what_the_model_reads_it_as(value, stands):
    """D400: 'No letter to Bela yet.' beside a request is read by the model; its answer is acted on, and nothing is taken neither way."""
    proposal, plan, _, model = read_back([told()], [answer(value, "Read with what stands around it.")], TOLD)
    assert research.either_way(plan) == [] and not any(item["kind"] == research.EITHER for item in proposal.get("withheld", ()))
    assert (len(proposal["understanding"]["facts"]) == 3) == stands
    assert model.operations == ["core_intake_draft", "core_intake_review"] + (
        [] if stands else ["core_intake_draft", "core_intake_review"]), "otherwise asks for the one correction"


def test_a_problem_the_review_names_in_such_a_line_is_never_taken_off_it():
    """D401: code no longer takes the review's own problems off a fact it would have taken neither way."""
    _, _, _, model = read_back([told(), changes(remove=["F3"])], [answer("as_set_out", problems=[problem("F3")]), []], TOLD)
    issue, = json.JSONDecoder().raw_decode(model.calls[2].user.split("issues found:\n")[1])[0]["problems"]
    assert issue["items"] == ["F3"]


def test_a_read_back_saved_with_words_taken_neither_way_reads_as_it_was_saved(saved_neither_way):
    proposal, plan, ctx, _ = read_back([told()], [answer("otherwise", OLD_WHY)], TOLD)
    kept = proposal["understanding"]
    assert "letter" not in json.dumps([kept["summary"], kept["parties"], kept["facts"]]), "in no view"
    assert research.either_way(plan) == [OWN_WORDS] and [item["kind"] for item in proposal["withheld"]] == ["either"]
    assert research.withheld_said(plan) == [], "its words are said once, under their own heading"
    assert research.accept(deepcopy(proposal), ctx)["proposal"] == proposal, "and is read again as it was saved"


def test_no_fact_is_asked_for_a_verb():
    facts = [fact("F1", "Asha", "she delivered the timber", "Asha says that she delivered the timber"),
             fact("F2", "the advocate", "her contract requires a weighbridge slip", "kept the weighbridge slip her contract requires.")]
    _, _, _, model = read_back([draft(summary=[line("F1")], parties=[], facts=facts)], [[]], CLAUSE)
    form = model.schemas[0]["properties"]["read_closely"]["properties"]["F2"]["properties"]
    assert list(form) == ["why", "answer"] and sentences(model.calls[1]) == {"F2": CLAUSE}
    _, _, _, model = read_back([told()], [[]], TOLD)
    assert list(model.schemas[0]["properties"]["read_closely"]["properties"]["F3"]["properties"]) == ["why", "answer"]


def test_the_sentence_shown_is_the_whole_of_what_the_words_stand_in():
    words = "kept the slip. No letter to Bela yet."
    message = f"Asha kept the slip. No letter to Bela yet. {ASKS}"
    held = draft(asked=[ASKS], summary=[line("F1")], parties=[], facts=[fact("F1", "the advocate", "two things", words)])
    _, _, _, model = read_back([held], [[]], message)
    assert sentences(model.calls[1]) == {"F1": "Asha kept the slip. No letter to Bela yet."}


def test_a_fact_whose_words_code_cannot_place_is_left_out_as_before_and_never_shown_as_the_advocates():
    proposal, plan, _, model = read_back([told()], [answer("as_set_out")], f"{TOLD} {LATER}")
    assert asked(model.calls[1]) == {}, "what code cannot place stands nowhere to be read closely"
    assert [item["kind"] for item in proposal["withheld"] if item["id"] == "F3"] == ["fact"] and research.either_way(plan) == []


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
    assert "distinguish the person who wrote or signed the selected part from people it quotes" in written
    assert "signed that part of it" in checked
    assert "whatever it is said under or subject to" in written and "keeps what it is said under or subject to" in checked
    assert "that they may not be about the same needs the originals to leave that open" in checked
    for value in research.READ_CLOSELY:
        assert f"{value} where" in checked
    assert "either where" not in checked and "What else their sentence says is no fault of theirs." in checked
    fact_check, _, _ = checked.partition("For a subject or comparison")
    assert "verb" not in fact_check and "taken neither" not in checked, "D401: fact checks ask what the source means"
    assert "however briefly" not in written and "is theirs to you about this work" in written, "D400: the purpose, not where words stand"
    # D398: what the fact tells the advocate is weighed against what its words tell them, side by side before a fault is found
    assert "as_set_out where the fact, as it is shown, tells the advocate what those words tell them" in checked
    assert "otherwise where it tells them something else or gives them as somebody else's" in checked
    assert "set in why what the words say beside what the fact says instead, and read the two again" in checked
    assert "where they tell the advocate the same, however each is worded, it is as_set_out" in checked
    assert "with what and whose in why" not in checked


def test_the_review_reads_number_identity_and_certainty_as_part_of_what_a_fact_says():
    """D420 (plan AN.62, 7 Dec 2026): a plural can say there were several things where the originals leave it open whether there were
    one or two, and a fact corrected by the same account can be shown as disputed. The review is told so as purpose, once each."""
    checked = " ".join(research.INTAKE_REVIEW.split())
    assert "what its wording implies about how many people or things there were and whether they are the same" in checked
    assert "Where the originals establish the events or records but leave that open, the item keeps them and leaves it open." in checked
    assert "the corrected value is current, and the earlier one, where it matters, is history rather than a dispute" in checked
    assert "A fact is disputed only while the originals still disagree about it" in checked
    fact_check, _, _ = checked.partition("For a source question")
    assert "The question points to one part of the fact. Answer for all the fact tells the advocate" in fact_check
    for said in ("how many people or things", "history rather than a dispute", "The question points to one part"):
        assert checked.count(said) == 1, said


# ----------------------------------------------------------------------------------------- a later message, the page and the board ---

def test_the_reviewer_reads_a_shared_source_as_separate_deliveries():
    original, later = MESSAGE, "Bela has corrected the delivery address."
    before = context(original)
    current = context(f"{original}\n\n{later}")
    stored = deepcopy(current)
    proposal, _, _, _ = read_back([draft()], [[]], message=original)
    since = research._Since(proposal, before, current)
    reviewer = Intake([], [[]])
    assert research._intake_review(reviewer, current, since.account, again=False, since=since,
                                   only=(["F2"], []))["verdict"] == "sound"
    reviewed = json.loads(reviewer.calls[0].user)["original"]["latest"]
    assert reviewed.pop("text_before_standing_read_back") == original
    assert reviewed.pop("text_sent_separately_since_standing_read_back") == later
    assert reviewed == {key: value for key, value in stored["latest"].items() if key != "text"}
    assert current == stored
    assert research._Since(proposal, before, before).review_original(before) == before


def test_a_later_message_is_told_of_them_and_takes_off_what_it_settles(served, saved_neither_way):
    message = f"{ACCOUNT} {LATER}"
    whole = account(facts=[*account()["facts"], NOT_SENT])
    matter = Matter(served, message=message, writes=[whole], reviews=[answer("otherwise", OLD_WHY)] * 2)
    matter.send()
    card = matter.stop()["read_back"]
    assert card["either"] == [{"words": LATER, "source": "turn-1:advocate", "document": "", "page": 0}] and card["withheld"] == []
    assert not any("letter" in item["fact"] for item in card["facts"]) and card["asked"] == [ASKED]
    matter.say("Please go on.", kind="information")
    card = matter.stop()["read_back"]
    assert [item["words"] for item in card["either"]] == [LATER], "a message that does not touch it leaves it said"
    assert not any(LATER in item["words"] for item in card["unquoted"]), "and it is said once"
    left, = given(matter.asked("core_intake_draft")[-1])["left_out"]
    assert (left["id"], left["kind"], left["words"], left["why"]) == ("L1", "either", LATER, OLD_WHY)
    matter.writes = [changes(ruled_out=[{"id": "N1", "ruled_out": "do not write to Bela"}], remove=["L1"])]
    matter.say("By that I meant: do not write to Bela.")
    card = matter.stop()["read_back"]
    assert card["either"] == [] and "do not write to Bela" in card["ruled_out"]


def test_setting_the_words_themselves_out_takes_them_off(served, saved_neither_way):
    matter = Matter(served, message=f"{ACCOUNT} {LATER}", writes=[account(facts=[*account()["facts"], NOT_SENT])],
                    reviews=[answer("otherwise", OLD_WHY)] * 2)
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
    assert [row["id"] for row in matter.reviewed()[-1]["read_closely"]] == ["F3", "S1", "summary.2", "A1"]
    later = "Please add the notice date. No reply to Lata yet."
    matter.writes = [changes(asked=[{"id": "N1", "asked": "Please add the notice date."}],
                             facts=[fact("N2", "the advocate", "no reply has been sent to Lata", "No reply to Lata yet.")])]
    matter.reviews = [answer("as_set_out", identity="F4")]
    matter.say(later)
    card = matter.stop()["read_back"]
    assert matter.reviewed()[-1]["read_closely"] == [
        {"id": "F4", "sentence": "No reply to Lata yet.", "asked": [research._BESIDE_A_REQUEST]},
        {"id": "A2", "asked": [research._INSTRUCTION_SCOPE]},
    ], "what stood is not asked about"
    assert card["either"] == [] and any("no reply has been sent to Lata" in item["fact"] for item in card["facts"]), (
        "the model's reading stands")


def test_what_the_writer_is_told_was_left_out_is_named_by_the_id_it_has_there(served):
    whole = account(facts=[*account()["facts"], fact("F3", "Lata", "she wrote", "Lata wrote."), NOT_SENT | {"id": "F4"}])
    said = problem("F3", said="F3 gives Lata what she did not say; F30 does not.")
    matter = Matter(served, message=f"{ACCOUNT} Lata wrote. Tell me. {LATER}", writes=[whole], reviews=[[said], [said]])
    matter.send()
    matter.say("Please go on.", kind="information")
    left = given(matter.asked("core_intake_draft")[-1])["left_out"]
    assert [item["why"] for item in left] == ["L1 gives Lata what she did not say; F30 does not."]


def test_they_go_with_the_account_into_its_plan_and_are_the_same_when_the_matter_is_opened_again(served, saved_neither_way):
    from nm.core_engine import steps
    matter = Matter(served, message=f"{ACCOUNT} {LATER}", writes=[account(facts=[*account()["facts"], NOT_SENT])],
                    reviews=[answer("otherwise", OLD_WHY)] * 2)
    matter.send()
    card = matter.stop()["read_back"]
    assert matter.stop()["read_back"] == card, "opened again as it was shown"
    matter.to(steps.OFFER)
    held = matter.proposal["withheld"]
    matter.to(steps.PROPOSED)
    assert matter.proposal["withheld"] == held and [item["kind"] for item in held] == ["either"]


def test_the_board_says_what_was_taken_neither_way_and_never_the_reading(saved_neither_way):
    _, plan, _, _ = read_back([told()], [answer("otherwise", OLD_WHY)], TOLD)
    said = f'Your words "{LATER}" can be read more than one way; NM has taken neither.'
    plan["proposal"]["review_rounds"][-1]["code_problems"].append({"problem": said, "fix": ""})  # as that build's last round said it
    row = {"turn_id": "t2", "message": TOLD, "documents": [], "activities": {
        "research": {"contract": research.CONTRACT, "plan": plan, "searches": {}, "failures": {}, "picks": {}}}, "records": {},
        "response": {"at": "2026-12-04T00:00:00+00:00"}}
    shown = board([row])["understanding"]
    assert shown["open_points"] == [said]
    assert "has been sent" not in json.dumps(shown, ensure_ascii=False)
