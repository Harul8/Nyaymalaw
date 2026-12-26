"""The checker (CR-40) as it is joined with steps 2 to 4 (docs/step-4/report.md, whose lines the numbers name): the line that the lead gives with a source is
looked for in whatever NM's own tools brought, and goes wherever its reply goes. With scripted models. Every person, judgment and paper here is
invented."""
import json

import pytest

from nm.engine.lead import NOT_LOOKED_AGAIN
from nm.paper_reader import live
from nm.shared import identifiers
from standins.gateway import Scripted, asks, hand_in, in_order
from standins.library import PASSAGES, LibraryStandIn
from tests.engine.test_cr22_lead_and_reader import LATER, OVERRULED
from tests.engine.test_cr23_read_before_relying import JUDGED, WHOLE
from tests.engine.test_lead import SEARCH, Turn
from tests.test_cr05_originals import SLIP, WithPaper, call, case, page, photo
from tests.test_cr06_checks import DOUBTED, handed, last, reader
from tests.test_cr06_checks import told as told_to_the_reader
from tests.test_cr23_account_of_the_law import law, point
from tests.test_cr40_source_lines import NOTICE, PRINTED, rests, shown_beside
from tests.test_cr_days_and_counts import figures, kept
from tests.test_cr_full_work import (FIRST, MONTHS, SAID, UNDERSTOOD, WHEN, coming, follow, full, given, issue, kept_by, part, passes, shows, told,
                                     unreviewed)
from tests.test_cr_full_work import last as last_part
from tests.test_cr_rehearsal import NEXT, STOPS, followed, goes
from tests.test_cr_shown_first import Reading, first, shown_first
from tests.test_s11_review import OPEN as OPENED
from tests.test_s11_review import SEARCH as SEARCH_OF_ITS_OWN
from tests.test_s11_review import _engine, _run, decision
from tests.test_s44_standing import BEFORE, E1, E2, EXACT, ISSUE, NEW, OLD, POINT, claim, compare

__all__ = ["call", "case", "kept", "kept_by", "photo"]
IN_TIME, ITS_LINE = "We have fifteen days to answer [M1].", ("M1", "gives us fifteen days")
A_LATER = {"kind": "J", "document": "LAKSHMI", "place": "18", "cites": ["RAMAYYA"], "words": OVERRULED,
           "points_to": "Lakshmi vs Gopal, (2011) 2 SCC 2 (Supreme Court of India, 2011), paragraph 18"}


def asked_for(turn, call=-1):
    """How often the lead was asked for a line that it had not given, by that call."""
    return told(turn, call).count("You gave no line for")


# ----------------------------------------------------------------------------------------------------- wherever the words came from ---


@pytest.mark.parametrize("asked, label, line", [
    (SEARCH, "P1", "A notice ending a lease must be in writing"), (WHOLE, "J1.17", "A notice sent by email is a notice in writing"),
    ((LATER, {"judgment": "K. Ramayya vs Sitamma"}), "J1.18", "The decision in Ramayya is not good law")],
    ids=["a page of results", "a judgment opened whole", "what a later court said"])
def test_40_2_a_line_is_looked_for_in_whatever_nms_tools_brought(asked, label, line):
    invented, right = (rests(f"This is what it comes to [{label}].", (label, words)) for words in (f"{line} in every case", line))
    turn = Turn(in_order(asks(asked), invented, right))
    turn.library = LibraryStandIn(turn.store, passages=(*JUDGED, A_LATER))
    assert turn.run()["saved"] == "yes" and len(turn.model.given) == 3
    assert f"The words of this line are not in {label}, nor in anything else you have been given." in told(turn)


def test_40_9_the_account_of_the_law_may_leave_out_the_number_of_a_printed_page_as_a_line_may(kept_by):
    kept_by.store.give_out(account=kept_by.owner, matter=kept_by.matter, library="held", passages=[
        {"kind": "J", "document": "PRINTED", "place": "16", "points_to": "Green Homes vs Devi, paragraph 16", "words": PRINTED}])
    right, figure = "the promoter shall repay the amount with interest", "the promoter shall repay the 15 amount with interest"
    assert kept_by.keep(1, point(law(right, "J1.16")))["left_out"] == []
    assert len(kept_by.keep(2, point(law(figure, "J1.16"), words="The promoter pays 15 of it."))["left_out"]) == 1


def test_a_passage_that_the_library_does_not_give_any_more_stops_no_work():
    """What a response rests on is opened for its reader (CR-24). An answer without a word in it counted for no look-up at all, so that the turn paused, and
    paused again after each Continue. The reader is told what became of the passage, and opens other law itself."""
    turn = Turn(in_order(rests("Pay it back in time [J1.16].", ("J1.16", "within ninety days"))), words=NOTICE)
    turn.store.give_out(account=turn.account, matter=turn.matter, library="held", passages=[
        {"kind": "J", "document": "PRINTED", "place": "16", "points_to": "Green Homes vs Devi, paragraph 16", "words": PRINTED}])
    checked = reader(SEARCH_OF_ITS_OWN, OPENED, decision("full"))
    assert _run(turn, checked)["entry"] == "M2"
    [gone] = [one for round_ in checked.raw[-1]["rounds"] for one in round_["then"] if one.startswith("[J1.16]")]
    assert "What comes near it: " in gone and "Library edition" in gone


# ------------------------------------------------------------------------------------------------------- wherever the reply goes ---


def test_40_3_a_reply_that_is_shown_first_takes_its_lines_to_the_reading_that_follows():
    turn = shown_first(lines=[{"source": "M1", "text": "She let Shop No. 7, Koti, to Mr. Devendra Pulla on 1 April 2023"}])
    later = Reading(turn, [decision("neutral")])
    assert later.run()["saved"] == "yes" and "She let Shop No. 7, Koti, to Mr. Devendra Pulla on 1 April 2023" in shown_beside(later.checked.given[0])


def test_40_3_the_reader_of_a_comparison_has_the_lines_that_it_rests_on():
    """What a changed library does to NM's earlier work is compared and checked by a work of its own (FR-83), and that rests on sources too."""
    turn = Turn(in_order(hand_in(BEFORE, form="short answer")), words=OLD)
    whose, library = dict(account=turn.account, matter=turn.matter), LibraryStandIn(turn.store, edition=E1)
    assert _engine(turn.store, turn.model, reader(SEARCH_OF_ITS_OWN, OPENED, decision("full")), library).run_turn(**whose, turn=turn.turn, hold=turn.hold)["entry"]
    library.edition, library._passages = E2, (*PASSAGES, NEW)
    job = turn.store.plan_standing(**whose, edition=E2, epoch=1)["standing"]["work"]
    checked = reader(ISSUE, EXACT, decision("full"))
    lead = Scripted(in_order(ISSUE, EXACT, json.dumps(json.loads(compare([POINT])) | {"lines": [{"source": "P3", "text": "may now be made electronically"}]})))
    assert _engine(turn.store, lead, checked, library).run_turn(**whose, turn=job, hold=claim(turn.store, turn.account, job))["saved"] == "yes"
    assert "may now be made electronically" in shown_beside(checked.given[0])


@pytest.mark.skipif(not live.FFMPEG.is_file(), reason="the project's own ffmpeg (DR-046) is not in .tools/ffmpeg")
def test_40_5_a_reply_on_an_original_that_could_not_be_looked_at_again_is_not_shown_first(case, photo):
    """The advocate is told of it below the reply, and that is kept with its reading."""
    turn = WithPaper(case, photo, "When was it delivered?", in_order(first("The slip shows delivery on 13 December 2026 [D1.1].", form="short answer")),
                     page(SLIP), '{"details": [{"words"')
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(checked.given) == 1 and unreviewed(turn) == []
    assert [(one["about"], one["wrong"]) for one in last(turn)["objections"]["checks"]] == [("Your paper 1, page or part 1", NOT_LOOKED_AGAIN)]


# ------------------------------------------------------------------------------------------------------------ asked for once ---


def test_40_4_a_further_part_of_the_work_is_asked_for_its_own_lines():
    ended, rent = {"issues": [issue("The end of the tenancy")]}, {"issues": [issue("The rent that is owed")]}
    bare, whole = ([full("He was told to go [M1].", still_to_come=coming("The rent that is owed"), projection=ended, lines=lines),
                    full("He owes rent [M1].", projection=rent, lines=lines)] for lines in ([], [{"source": "M1", "text": "wants him out and the rent that is due"}]))
    turn = Turn(in_order(bare[0], whole[0], bare[1], whole[1]), words=SAID)
    assert _run(turn, reader(*passes(2)))["entry"] == "M3" and len(turn.model.given) == 4 and asked_for(turn) == 2


def test_40_4_what_is_handed_in_after_a_new_message_is_asked_for_its_own_lines():
    bare, right = rests(IN_TIME), rests(IN_TIME, ITS_LINE)

    def writes(call):
        turn.store.send(account=turn.account, matter=turn.matter, words="They have written again.", expected_revision=1,
                        request=identifiers.new("request"))
        return right
    turn = Turn(in_order(), words=NOTICE)
    turn.model._script = lambda call, left=iter([bare, writes, bare, right]): one(call) if callable(one := next(left)) else one
    assert _run(turn, reader(decision("neutral")))["entry"] == "M3" and len(turn.model.given) == 4 and asked_for(turn) == 2


# ------------------------------------------------------------------------------------------------------- what the reader has of it ---


def test_40_7_a_question_asked_in_this_work_is_read_whole_and_an_earlier_one_by_what_it_asks():
    """What NM gave as its reason can be a conclusion of its own, which belongs to the second look (CR-04). In the work in hand nobody has read it yet."""
    turn = Turn(in_order(shows(UNDERSTOOD, WHEN, MONTHS), full()), words=SAID)
    checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M5"
    assert all(f"{one['question']}\n\n{one['why']}" in given(checked, 1) for one in (WHEN, MONTHS))
    follow(turn, "Go on.", full())
    checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M7"
    assert WHEN["question"] in given(checked, 1) and WHEN["why"] not in given(checked, 1)
    assert WHEN["why"] in "\n\n".join(checked.given[-1]["rounds"][-1]["then"]), "it comes with the second look"


def test_40_7_a_further_part_is_read_with_the_questions_of_this_work_whole_and_in_as_many_rounds_as_the_first():
    """The first part's reading had them already. They belong to the same work all the same, so nothing of them waits for a second look."""
    turn = Turn(in_order(shows(UNDERSTOOD, WHEN, MONTHS), part(), last_part()), words=SAID)
    checked = reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M6" and len(checked.given) == 6
    for reading in (1, 2):
        assert all(f"{one['question']}\n\n{one['why']}" in given(checked, reading) for one in (WHEN, MONTHS))


def test_40_7_a_part_shown_before_a_question_ended_the_turn_comes_with_the_parts_and_not_again_in_the_second_look():
    """The work goes on with the answer to that question, and what the advocate has of it already is part of it still."""
    asks_which = full(MONTHS["question"], form="question", kind="nothing asked yet")
    turn = Turn(in_order(part(), asks_which), words=SAID)
    assert _run(turn, reader(*passes(), decision("neutral")))["entry"] == "M3", told(turn)
    turn.turn = turn.store.send(account=turn.account, matter=turn.matter, words="April and May.", expected_revision=1, answers="M3",
                                request=identifiers.new("request"))["turn"]
    turn.model._script = in_order(last_part())
    turn.claim()
    checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M5", told(turn)
    assert given(checked, 1).count(FIRST) == 1, "it stands among the parts of this work"
    later = ["\n\n".join(one["then"]) for one in checked.given[-1]["rounds"]]
    assert not any(FIRST in one for one in later), "and is no earlier work of NM's to compare with"


def test_40_7_what_nm_asked_as_the_other_side_is_read_whole():
    """It said that in the other side's place, so it is no conclusion of its own that the first look has to do without (CR-16)."""
    turn = followed()
    checked = goes(turn, STOPS, handed("Say nothing of any payment in cash yet [M1]."), read=[decision("neutral")] * 2)
    assert NEXT in given(checked, 1)


# ------------------------------------------------------------------------------------------------------------------ the counts ---


def test_40_6_a_line_that_is_not_there_is_counted_under_a_name_of_its_own(kept):
    invented = rests(IN_TIME, ("M1", "gives us fifty days"))
    turn = Turn(in_order(invented, rests(IN_TIME, ITS_LINE)), words=NOTICE)
    assert _run(turn, reader(decision("neutral")))["entry"] == "M2" and figures(kept[0]) == {("line", "changed"): 1}
    stays = Turn(in_order(*[invented] * 3), words=NOTICE)
    assert _run(stays, reader(decision("neutral")))["entry"] == "M2" and figures(kept[1]) == {("line", "stayed"): 1}
