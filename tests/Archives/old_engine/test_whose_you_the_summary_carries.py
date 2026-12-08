"""D433 (plan AN.62, owner 7 Dec 2026: "All three, as recommended"): the read-back's summary may address the advocate as "you" where
it compares their own words (fa190ee7). Every later model step that receives the saved summary - each itself addressed as "you" - is
told once, by one label from one place, whose "you" that is. The saved summary stays as written, and earlier saved summaries, which
say "the advocate", read the same under the label."""
from __future__ import annotations

import inspect
import json
from copy import deepcopy

from nm.core_engine import research, titles

LABEL = 'Matter, as read back to the advocate ("you" in it is the advocate): '
SUMMARY = "You later corrected the time of the meeting; the landlord's letter gives the earlier time."
UNDERSTANDING = {"summary": SUMMARY, "asked": ["Read it back to me."], "ruled_out": [], "disputes": [],
                 "parties": [{"who": "Asha Rao", "role": "tenant"}]}


def _plan(understanding=UNDERSTANDING):
    return {"proposal": {"understanding": understanding}, "work": []}


def test_the_label_is_one_and_says_whose_you_it_is():
    assert research.MATTER_SUMMARY == LABEL
    assert research.matter_summary(UNDERSTANDING) == LABEL + SUMMARY


def test_every_later_step_that_reads_the_matter_receives_the_label_once():
    given = {
        "matter (search phrases, the weighing of points)": research._matter_text(UNDERSTANDING, []),
        "provision picks": research._pick_text(_plan(), {}, {}),
        "judgment picks": research._judgment_pick_text(_plan(), {}, {}),
        "further search": research._further_text(_plan(), {}, {}, {}),
        "history title": json.dumps(titles.material({"conversation": [], "latest": {"text": "A message."}}, _plan()),
                                    ensure_ascii=False),
    }
    for step, text in given.items():
        assert text.count('"you" in it is the advocate') + text.count('\\"you\\" in it is the advocate') == 1, step
        assert SUMMARY in text, step
    for step in ("matter (search phrases, the weighing of points)", "provision picks", "judgment picks", "further search"):
        assert given[step].splitlines()[0] == LABEL + SUMMARY, step


def test_no_reader_hands_on_the_summary_without_the_label():
    for module in (research, titles):
        source = inspect.getsource(module)
        assert "Matter: {" not in source and "f\"Matter:" not in source, module.__name__
    assert inspect.getsource(titles.material).count("matter_summary(understanding)") == 1


def test_the_saved_summary_stays_as_written_and_an_earlier_one_reads_the_same():
    understanding = deepcopy(UNDERSTANDING)
    research._matter_text(understanding, [])
    titles.material({"conversation": [], "latest": {"text": "A message."}}, _plan(understanding))
    assert understanding == UNDERSTANDING
    draft = {"facts": [{"id": "F1", "fact": "According to you: the meeting was at four."}], "parties": [],
             "summary_lines": [{"facts": ["F1"], "comparison": SUMMARY}]}
    assert research._shown_once(draft)["summary"] == SUMMARY
    earlier = {**UNDERSTANDING, "summary": "The advocate later corrected the time of the meeting."}
    assert research.matter_summary(earlier) == LABEL + "The advocate later corrected the time of the meeting."
