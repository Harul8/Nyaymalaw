"""The research check is told that counting figures is code's work (plan AN.27, P24; AN.29, D9; invariants I6 and S13).

In both replays of the reviewed bundle's first turn it was NM's own check that first said a purchase "does not reconcile" with two
papers - its own sum was wrong - and the revising step adopted it; the second replay's answer carried it. The writer's prompt already
says that counting is code's work for figures as it is for days; the check's did not. The check now has the same sentence, with its
point for a check: it does not report figures as disagreeing because they do not seem to add up, it says so where two papers give
different figures for the same thing, and it says that figures have not been added up where they might or might not. A prompt is pinned
here, not proved: what the model does with it is measured by a bounded replay. From research v13 and the writer v14 the rule is said of
figures of any kind - amounts and quantities of whatever unit (plan AN.28, D7).
"""
import pytest

from nm.core_engine import research, response_writer
from nm.core_engine.research import plan
from tests.test_core_research import Model
from tests.test_core_understanding import context

pytestmark = pytest.mark.class_a

COUNTING = "Counting is code's work for figures as it is for days: do not add, subtract or convert any amount or quantity yourself"


def words(prompt):
    return " ".join(prompt.split())


def test_the_check_is_told_what_the_writer_is_told_about_counting_figures():
    assert COUNTING in words(research.CHECK)
    assert COUNTING in words(response_writer.SYSTEM_V14), "one rule, said the same way to the step that writes and the step that checks"


def test_the_check_says_what_it_does_and_does_not_do_with_figures():
    check = words(research.CHECK)
    assert COUNTING + ", and do not report that figures disagree because they do not seem to add up." in check
    assert "Where two papers give different figures for the same thing, say so with each figure as it is given;" in check
    assert "where figures might or might not add up, say that they have not been added up." in check


def test_it_is_among_the_instructions_before_the_check_says_what_to_report():
    check = words(research.CHECK)
    assert check.index("Is research being started when the advocate has ruled it out") < check.index(COUNTING) < check.index(
        "Report only problems that matter")


def test_the_call_that_checks_the_understanding_is_given_it_as_its_system_prompt():
    model = Model()
    plan(model, context("Find the applicable law."))
    checks = [prompt for prompt in model.calls if prompt.operation == "core_research_check"]
    assert checks and all(prompt.system == research.CHECK and COUNTING in words(prompt.system) for prompt in checks)


def test_the_check_is_told_we_do_what_the_advocate_asks():
    """Plan AN.81 (D411, D406 (1)): D136 superseded AN.28's purpose that every matter is researched unless the advocate rules it
    out; the check is told D136's, and keeps what it said of the advocate's words and of inventing problems."""
    check = words(research.CHECK)
    assert ("Is research being started when the advocate has ruled it out or asked for nothing that needs it, or skipped when "
            "what they ask needs it? We do what the advocate asks, and never a step they did not ask for.") in check
    assert "Our purpose with every matter" not in check and "They do not have to ask for that" not in check
    assert "Do not report research as a problem because the advocate's words did not literally ask for advice" in check
    assert "Do not invent problems to have something to say." in check


def test_the_understandings_last_reading_of_whether_research_is_asked_for_stands():
    """Plan AN.81 (D411): code no longer sets research on wherever the last understanding lists legal questions with nothing
    ruled out (AN.28's override, retired with its purpose by D136). Its last reading, as checked and revised, stands; code's own
    check still tells the check and the revision that questions are listed under a plan marking research not needed."""
    from tests.test_core_research import understanding as scripted
    quiet = {**scripted(), "needs_research": False, "no_research_reason": "Confined to the papers."}
    made = plan(Model(quiet, revisions=[quiet]), context("Find the applicable law."))
    assert made["proposal"]["understanding"]["needs_research"] is False and made["work"] == []
    assert any("Research is marked as not needed" in problem["problem"]
               for round_ in made["proposal"]["review_rounds"] for problem in round_["code_problems"])
    ruled = {**quiet, "ruled_out": ["do not research yet"]}
    kept = plan(Model(ruled, revisions=[ruled]), context("Find the applicable law. Do not research yet."))
    assert kept["proposal"]["understanding"]["needs_research"] is False and kept["work"] == [], "what the advocate rules out stands"
