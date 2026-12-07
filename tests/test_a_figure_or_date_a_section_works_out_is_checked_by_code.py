"""A figure or date a section works out is given with its working, and code checks it exactly (plan AN.62, D445; register item 56).

On 7 Dec 2026 an end-to-end matter's answer said a party's deduction was "not established" where the papers allowed the sum: the
section writer was told never to add, subtract or convert a figure, and the review struck out a remainder the papers' own reading had
raised, because code had not given it. Now a section may work out a figure or a date from those it was given, with its working in the
paragraph's worked; code checks that each figure and date the working starts from was given, that the working gives the figure and
that the figure stands in the paragraph - a working that fails is the paragraph's own fault for its second look. The time limits stay
code's. The matter, its figures and its dates are invented.
"""
import json
from fractions import Fraction

import pytest

from nm.core_engine import response_review, response_writer
from tests.test_core_response_writer import two_disputes
from tests.test_only_the_failing_piece_is_looked_at_again_and_blocked import V14, Looking, answered, para

pytestmark = pytest.mark.class_a

PAPERS = {"latest": {"text": "The balance is Rs. 9,75,000. The other side claims Rs. 1,20,000 and Rs. 15,500. The schedule was "
                             "3 March 2025; delivery was due within 14 days and was received on 2 April 2025. Damages are 2% of "
                             "Rs. 5,00,000 for every completed week."}}
SAID = ("On its own figures Rs. 8,39,500 remains. The period ended on 17 March 2025, 16 days before receipt: two completed weeks, "
        "so 2% a week comes to Rs. 20,000.")
WORKED = [{"figure": "Rs. 8,39,500", "working": "Rs. 9,75,000 - Rs. 1,20,000 - Rs. 15,500"},
          {"figure": "17 March 2025", "working": "3 March 2025 + 14 days"},
          {"figure": "16 days", "working": "2 April 2025 - 17 March 2025"},
          {"figure": "two completed weeks", "working": "16 // 7"},
          {"figure": "Rs. 20,000", "working": "2 * 2% * Rs. 5,00,000"}]


def test_each_kind_of_working_is_checked_and_kept_as_checked():
    assert response_writer._worked_checked(WORKED, SAID, PAPERS, {}) == WORKED


@pytest.mark.parametrize("entry, why", [
    ({"figure": "Rs. 8,39,500", "working": "Rs. 9,75,000 - Rs. 1,20,000"}, "it comes to 855000"),
    ({"figure": "Rs. 20,000", "working": "2 * 2% * Rs. 6,00,000"}, "it starts from 600000, which was not given"),
    ({"figure": "17 March 2025", "working": "3 March 2025 + 2 weeks"}, "only a whole number of days moves a date"),
    ({"figure": "17 March 2025", "working": "1 March 2025 + 14 days"}, "1 March 2025, which was not given"),
    ({"figure": "16 days", "working": "the days between the two dates"}, "code cannot read"),
    ({"figure": "Rs. 8,39,500", "working": "3 March 2025 * 2"}, "a date cannot be joined"),
])
def test_a_working_that_does_not_give_its_figure_from_what_was_given_is_the_paragraphs_own_fault(entry, why):
    with pytest.raises(response_writer.UnitFault) as refused:
        response_writer._worked_checked([entry], SAID, PAPERS, {})
    assert why in str(refused.value) and refused.value.words == [entry["figure"]]


def test_a_figure_no_longer_in_the_paragraph_is_passed_over():
    """A sentence cut after the second looks may take its figure with it: nothing is left to check, or to keep."""
    assert response_writer._worked_checked(WORKED[:1], "Nothing is worked out here.", PAPERS, {}) == []


def test_a_rounded_figure_is_borne_out_to_the_places_it_is_written_in():
    papers = {"latest": {"text": "Interest is 7.25% on Rs. 1,23,457."}}
    assert response_writer._worked_checked([{"figure": "Rs. 8,950.63", "working": "7.25% * Rs. 1,23,457"}],
                                           "It comes to Rs. 8,950.63.", papers, {})
    assert response_writer._figure_value("Rs. 8,950.63") == ("number", Fraction("8950.63"), 2)


def test_the_section_writer_may_work_out_a_figure_with_its_working_and_the_time_limits_stay_codes():
    said = " ".join(response_writer.SYSTEM_V15.split())
    assert "give it in the paragraph's worked with its working: code checks each working exactly" in said
    assert "Test a party's claim against its own figures, dates and conduct in the papers" in said
    assert "never count a time limit's days, and give no last day of one that time_limits does not give" in said
    assert "do not add, subtract or convert" not in said
    # The instructions of drafts saved before keep their own words.
    assert "do not add, subtract or" in response_writer.SYSTEM_V13
    unit = response_writer.PART_SCHEMA_V15["properties"]["units"]["items"]
    assert "worked" in unit["required"] and "Never the last day of a time limit" in unit["properties"]["worked"]["description"]
    assert "worked" in response_writer.REPAIR_SCHEMA["properties"]["repairs"]["items"]["properties"]["rewritten"]["anyOf"][0][
        "required"]
    assert "worked" not in response_writer.SCHEMA_V13["properties"]["units"]["items"]["required"]


def test_the_review_counts_a_checked_working_as_borne_out_and_one_without_a_working_as_before():
    said = " ".join(response_review.SYSTEM_V12.split())
    assert "A figure or date a paragraph lists in its worked was checked by code" in said
    assert "One the piece worked out with no working there is not borne out." in said
    assert "or one the piece worked out itself, is not" not in said
    assert "adds, subtracts or converts figures" in " ".join(response_review.SYSTEM_V11.split())


def _section(text, worked):
    return [para("summary", "In short for D1.", "row_action"), para("limitation", "Nothing more is known.", "risks"),
            {**para("next_step", text, "next_steps"), "worked": worked}]


def test_a_paragraph_with_a_checked_working_is_admitted_with_it_shown_to_the_review_and_its_date_given():
    ctx, record, sources = two_disputes()
    told = ctx["latest"]["text"] + " " + PAPERS["latest"]["text"]
    ctx = {**ctx, "latest": {**ctx["latest"], "text": told}}
    sources = {**sources, ctx["latest"]["source_id"]: {**sources[ctx["latest"]["source_id"]], "text": told}}
    dispute = response_writer.parts(record)[1]["dispute_id"]
    proposal = {"units": _section(SAID, WORKED), "checklists": [{"checklist": [], "time_limit_ids": [], "by_when": None}]}
    draft = response_writer.accept(proposal, ctx, sources, contract=V14, parts=[{"dispute_id": dispute, "units": 3}], section=1)
    assert draft["units"][2]["worked"] == WORKED and "worked" not in draft["units"][0]
    shown = response_review._draft_presentation(draft, sources)
    assert shown["units"][2]["worked"] == WORKED and "worked" not in shown["units"][0]
    # 17 March 2025 is the paragraph's own, checked; without its working it is a date found nowhere.
    assert response_writer.dates_not_given(draft, ctx, sources) == []
    bare = json.loads(json.dumps(draft))
    del bare["units"][2]["worked"]
    (found,) = response_writer.dates_not_given(bare, ctx, sources)
    assert "17 March 2025" in found["mismatch"] and "paragraph's worked" in found["mismatch"]


def test_a_saved_paragraph_without_worked_reads_back_as_it_was_saved():
    ctx, record, sources = two_disputes()
    dispute = response_writer.parts(record)[1]["dispute_id"]
    proposal = {"units": [para("summary", "In short for D1.", "row_action"), para("limitation", "Nothing more.", "risks"),
                          para("next_step", "Write to the other side.", "next_steps")],
                "checklists": [{"checklist": [], "time_limit_ids": [], "by_when": None}]}
    draft = response_writer.accept(proposal, ctx, sources, contract=V14, parts=[{"dispute_id": dispute, "units": 3}], section=1)
    assert all("worked" not in unit for unit in draft["units"])


def test_a_working_code_cannot_confirm_gets_its_second_look_and_the_corrected_one_stands():
    """Through the live loop: the writer's 344 - 336 comes to 8, not 9; the second look gives the right figure."""
    wrong = _section("The two counts differ by 9 days.", [{"figure": "9 days", "working": "344 - 336"}])
    right = {**para("next_step", "The two counts differ by 8 days.", "next_steps"),
             "worked": [{"figure": "8 days", "working": "344 - 336"}]}
    model = Looking({"D1": lambda: wrong},
                    lambda dispute, round_, to_check: [{"paragraph": entry["paragraph"], "action": "rewrite", "rewritten": right,
                                                        "why": "Corrected.", "page_words": None, "question": None}
                                                       for entry in to_check])
    ctx, elements, activity = answered(model)
    (dispute, looked), = model.second_looks
    entry, = looked["to_check"]
    assert entry["paragraph"] == "U3" and entry["words_at_fault"] == ["9 days"] and "it comes to 8" in entry["why"][0]
    piece = activity["sections"][0]
    draft = piece["trims"][-1]["draft"] if piece["trims"] else piece["reviewed"]["draft"]
    assert draft["units"][2]["text"] == "The two counts differ by 8 days."
    assert draft["units"][2]["worked"] == [{"figure": "8 days", "working": "344 - 336"}]
