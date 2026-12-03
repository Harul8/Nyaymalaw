"""Plan AN.62 (D374): what a factual read-back leaves out. Code lists every stretch of the advocate's messages and the papers that no
item of it quotes - it does not say whether one matters - and the independent review is given each by its own identity. One it names is
given to the correction; one still named is said with its place, and its words where they are short, and takes nothing with it; the
others are saved and shown as parts the read-back does not quote. No call is added. Offline: scripted models; every person and paper is
invented. It proves what the review is asked and what becomes of its answer, not its judgement of what matters."""
import json
from copy import deepcopy

import pytest

from nm.core_engine import research
from nm.core_engine.matter_board import board
from nm.shared.model_port import SchemaViolation, require_schema
from tests.read_backs import BUYER, MESSAGE, SELLER, draft, fact, line, page, party, problem, read_back

LIMIT = "Do not write to Bela before the 9th."
WHOLE = f"{MESSAGE} {LIMIT}"


def one(words, **over):
    """A read-back of one statement, resting on these words."""
    return draft(summary=[line("F1")], parties=[], facts=[fact("F1", "Asha", "she delivered the timber", words)], **over)


def listed(words, message, documents=()):
    proposal, *_ = read_back([one(words)], [[]], message, documents)
    return [(item["words"], item["source"]) for item in proposal.get("unquoted", ())]


def given(call):
    return json.loads(call.user)["proposed_read_back"].get("passages_not_quoted")


# ----------------------------------------------------------------------------------------------- what the review is asked about ---

def test_the_review_is_given_each_passage_nothing_rests_on_and_can_name_it():
    proposal, plan, _, model = read_back([draft()], [[]], WHOLE)
    assert given(model.calls[1]) == [{"id": "U1", "source_id": "t2:advocate", "words": LIMIT}]
    assert "U1" in model.schemas[0]["properties"]["problems"]["items"]["properties"]["items"]["items"]["enum"]
    assert proposal["unquoted"] == [{"source": "t2:advocate", "words": LIMIT, "document": "", "page": 0}]
    assert model.operations == ["core_intake_draft", "core_intake_review"], "no call is added"
    assert "withheld" not in proposal and research.withheld_said(plan) == []


def test_a_read_back_that_quotes_everything_is_asked_and_saved_as_before():
    proposal, _, _, model = read_back([draft()], [[]])
    assert given(model.calls[1]) is None and "unquoted" not in proposal


def test_what_a_quotation_cuts_off_is_listed():
    message = "Asha says she delivered the timber, unless she is wrong about the day."
    assert listed("Asha says she delivered the timber", message) == [("unless she is wrong about the day.", "t2:advocate")]


@pytest.mark.parametrize("message, quoted, left", [
    ("Asha delivered it, he said.", "Asha delivered it", []),                          # two words left over
    ("Asha delivered it.\n\n12", "Asha delivered it.", []),                            # a page's number
    ("Asha delivered it. [Keep this back.]", "Asha delivered it.", ["Keep this back.]"]),  # the advocate's own brackets
    ("Was no timber sent? No.", "Was no timber sent?", ["No."]),                        # a short sentence answers something
    ("Asha delivered it. Pay her 400.", "Asha delivered it.", ["Pay her 400."]),
    ("Was no timber sent? No", "Was no timber sent?", ["No"]),                          # and the same word is in what is quoted
])
def test_what_is_too_little_to_list_and_what_is_not(message, quoted, left):
    assert [words for words, _ in listed(quoted, message)] == left


def test_the_reader_s_own_notes_on_a_page_are_not_its_words():
    documents = [page(1, "Forty bags came.\n\n[handwritten note, unsigned]"), page(2, "[stamp] Two were torn. [illegible]")]
    assert listed("Forty bags came.", "See them.", documents) == [("See them.", "t2:advocate"), ("Two were torn.", "t1:d1p2")]


def test_a_running_head_is_listed_once_and_a_repeat_of_what_is_quoted_is_not():
    head = "IN THE COURT OF THE CIVIL JUDGE"
    documents = [page(1, f"{head}\n\nForty bags came in good order."), page(2, f"{head}\n\nThe driver signed for them."),
                 page(1, "Forty bags came in good order, she wrote.", "Copy", 2)]
    assert listed("Forty bags came in good order.", "See the papers.", documents) == [
        ("See the papers.", "t2:advocate"), (head, "t1:d1p1"), (f"{head}\n\nThe driver signed for them.", "t1:d1p2"),
        ("Forty bags came in good order, she wrote.", "t1:d2p1")]
    again = [page(1, f"{head}\n\nForty bags came in good order."), page(2, f"{head}\n\nThe driver signed for them."),
             page(3, head)]
    assert (head, "t1:d1p3") not in listed("Forty bags came in good order.", "See the papers.", again)


def test_a_long_passage_is_given_by_its_first_and_last_words_and_the_whole_of_it_stays_in_the_original():
    body = " ".join(f"word{number}" for number in range(1, 101))
    documents = [page(1, f"Forty bags came. {body}.")]
    proposal, _, ctx, model = read_back([one("Forty bags came.")], [[]], "See it.", documents)
    words = proposal["unquoted"][1]["words"]
    assert words.startswith("word1 word2") and " word30 … word86 " in words and words.endswith("word100.")
    assert given(model.calls[1])[1]["words"] == words and body in json.loads(model.calls[1].user)["original"]["documents"][0]["text"]
    assert research.accept(proposal, ctx)["proposal"] == proposal


def test_words_a_page_breaks_over_lines_are_still_found_on_it():
    documents = [page(1, "Forty bags\ncame in good order. Two were torn.")]
    assert listed("Forty bags came in good order.", "See the paper.", documents) == [
        ("See the paper.", "t2:advocate"), ("Two were torn.", "t1:d1p1")]


# ----------------------------------------------------------------------------------------------------- what it names as missing ---

MISSED = problem("U1", said="The limit on writing to Bela is not set out.")


def test_the_correction_is_given_the_passage_named_and_what_it_adds_is_admitted():
    mended = draft(facts=[*draft()["facts"], fact("F3", "the advocate", "Bela is not to be written to before the 9th", LIMIT)])
    proposal, plan, _, model = read_back([draft(), mended], [[MISSED], []], WHOLE)
    told = json.JSONDecoder().raw_decode(model.calls[2].user.split("issues found:\n")[1])[0]
    assert [(item["id"], item["words"]) for item in told["passages_not_quoted"]] == [("U1", LIMIT)]
    assert "source_id" in told["passages_not_quoted"][0], "and where it stands"
    assert [held["advocate_words"] for held in proposal["understanding"]["facts"]] == [SELLER, BUYER, LIMIT]
    assert "withheld" not in proposal and "unquoted" not in proposal and research.withheld_said(plan) == []


def test_only_the_passages_named_go_to_the_correction():
    _, _, _, model = read_back([draft()], [[problem("U1", "F2")]], f"{LIMIT} {MESSAGE} I attach nothing more today.")
    assert [item["id"] for item in given(model.calls[1])] == ["U1", "U2"]
    told = json.JSONDecoder().raw_decode(model.calls[2].user.split("issues found:\n")[1])[0]
    assert [(item["id"], item["words"]) for item in told["passages_not_quoted"]] == [("U1", LIMIT)]


def test_one_still_missing_is_said_with_its_words_and_takes_nothing_with_it():
    proposal, plan, ctx, model = read_back([draft()], [[MISSED]], WHOLE)
    assert len(proposal["understanding"]["facts"]) == 2 and proposal["understanding"]["summary"]
    left, = proposal["withheld"]
    assert (left["id"], left["kind"], left["words"], left["source"]) == ("U1", "omitted", LIMIT, "t2:advocate")
    assert "unquoted" not in proposal, "said once, as missing and not as a part that is not quoted"
    assert research.withheld_said(plan) == [
        f'Something in your message or papers that this read-back does not set out: "{LIMIT}" (your message).']
    assert model.operations == ["core_intake_draft", "core_intake_review"] * 2, "one correction, as before"
    assert research.accept(proposal, ctx)["proposal"] == proposal
    row = {"turn_id": "t2", "message": WHOLE, "documents": [], "activities": {
        "research": {"contract": research.CONTRACT, "plan": plan, "searches": {}, "failures": {}, "picks": {}}}, "records": {},
        "response": {"at": "2026-12-03T00:00:00+00:00"}}
    assert board([row])["understanding"]["open_points"] == [f"NM left out: {research.withheld_said(plan)[0]}"]


def test_one_on_a_page_is_said_with_its_page_and_a_long_one_by_its_page_alone():
    body = " ".join(f"word{number}" for number in range(1, 101))
    documents = [page(1, "Forty bags came. Two were torn.", "Receipt"), page(4, body, "Survey", 2)]
    proposal, plan, ctx, _ = read_back([one("Forty bags came.")], [[problem("U2", "U3", said="Not set out.")]], "See them.", documents)
    start = "Something in your message or papers that this read-back does not set out"
    assert research.withheld_said(plan) == [f'{start}: "Two were torn." (Receipt, page 1).', f"{start} (Survey, page 4)."]
    assert [item["words"] for item in proposal["unquoted"]] == ["See them."]
    assert research.accept(proposal, ctx)["proposal"] == proposal


def test_a_passage_missing_beside_a_wrong_speaker_takes_out_the_claim_alone():
    proposal, plan, *_ = read_back([draft()], [[problem("F2"), MISSED]], WHOLE)
    assert [held["id"] for held in proposal["understanding"]["facts"]] == ["F1"]
    assert [item["id"] for item in proposal["withheld"]] == ["F2", "U1", "summary.2"]


def test_something_missing_that_no_passage_holds_is_still_said_in_code_s_words():
    _, plan, *_ = read_back([draft()], [[problem("omitted", said="The two accounts are not set side by side.")]], WHOLE)
    assert research.withheld_said(plan) == ["Something in your message or papers that this read-back does not set out."]


# -------------------------------------------------------------------------------------------------------- the form and the record ---

def test_a_passage_that_is_not_this_draft_s_is_not_admitted():
    with pytest.raises(SchemaViolation):
        read_back([draft()], [[problem("U2")]], WHOLE)


def test_a_bundle_with_more_passages_than_a_form_takes_is_still_held_to_its_own():
    documents = [page(number, f"Page {number} says something of its own.") for number in range(1, research.MOST_NAMED + 1)]
    proposal, _, _, model = read_back([draft()], [[]], MESSAGE, documents)
    assert len(proposal["unquoted"]) == research.MOST_NAMED
    named = model.schemas[0]["properties"]["problems"]["items"]["properties"]["items"]["items"]
    assert named == {"type": "string"}
    with pytest.raises(SchemaViolation):
        read_back([draft()], [[problem("U999")]], MESSAGE, documents)


@pytest.mark.parametrize("change", [
    {"words": "Bela admits it."}, {"words": "Do not write … on the 12th."}, {"source": "t9:advocate"}, {"page": 3},
    {"document": "Survey"}, {"words": ""}])
def test_what_is_not_quoted_is_checked_where_it_stands_as_it_is_read(change):
    proposal, _, ctx, _ = read_back([draft()], [[]], WHOLE)
    assert research.accept(proposal, ctx)["proposal"] == proposal
    forged = deepcopy(proposal)
    forged["unquoted"][0].update(change)
    with pytest.raises(SchemaViolation):
        research.accept(forged, ctx)


def test_a_read_back_saved_before_reads_as_it_did():
    proposal, _, ctx, _ = read_back([draft()], [[]], WHOLE)
    before = {name: value for name, value in proposal.items() if name != "unquoted"}
    assert research.accept(before, ctx)["proposal"] == before
    require_schema(before, research.SCHEMA_V15)


def test_the_words_an_item_rests_on_are_found_as_before_wherever_they_stand():
    rows = [page(1, "Forty bags\ncame in. \u201cTwo were torn,\u201d he wrote."), page(2, "Nothing here."), page(3, "Two were torn, twice. Two were torn, twice.")]
    assert [row["source_id"] for row in research._selected("Forty bags came in.", rows)] == ["t1:d1p1"]
    assert [row["text"] for row in research._selected("Forty bags came in.", rows)] == ["Forty bags\ncame in."]
    assert research._selected("Fortybags", rows) == [] and research._selected("  ", rows) == []
    assert research._selected("Two were torn, twice.", rows) == [], "words that stand twice on a page place nothing"


def test_representation_the_request_and_what_is_ruled_out_count_as_quoted_in_the_message_alone():
    message = f"{MESSAGE} I act for Asha. Please read this back."
    quoted = draft(asked=["Please read this back."], parties=[party("Asha", "F1", acts_for="I act for Asha."), party("Bela", "F2")])
    proposal, *_ = read_back([quoted], [[]], message)
    assert "unquoted" not in proposal
    documents = [page(1, "I act for Asha.")]
    proposal, *_ = read_back([quoted], [[]], message, documents)
    assert "unquoted" not in proposal, "the same words, in a paper, repeat what is quoted"


def test_a_quotation_inside_another_leaves_only_what_neither_holds():
    inside = one("Asha delivered the timber on 4 March at noon.")
    inside["facts"].append(fact("F2", "Asha", "it was timber", "the timber on 4 March"))
    proposal, *_ = read_back([inside], [[]], f"Asha delivered the timber on 4 March at noon. {LIMIT}")
    assert [item["words"] for item in proposal["unquoted"]] == [LIMIT]


def test_a_party_s_part_sets_out_what_it_quotes_and_a_subject_does_not():
    text = "In O.S. 4 of 2024 Asha is the plaintiff. Survey 12 was not inspected."
    read = one("Forty bags came.", subjects=[{"identifier": "Survey 12", "what": "the land", "words": "Survey 12 was not inspected."}])
    read["parties"] = [party("Asha", "F1", parts=[{"proceeding": "O.S. 4 of 2024", "part": "plaintiff",
                                                  "words": "In O.S. 4 of 2024 Asha is the plaintiff."}])]
    proposal, *_ = read_back([read], [[]], f"Forty bags came. {text}")
    assert [item["words"] for item in proposal["unquoted"]] == ["Survey 12 was not inspected."]
