"""D437 (plan AN.62, owner 7 Dec 2026: "Yes, after the run", then "yes, build D437"): D433 labelled the read-back's summary where a
later model step receives it as the matter line. Five more steps are given the saved understanding, or the read-back, as data - the
section writer, the overview writer, the section and overview reviews, and the planning of disputes on the verified read-back - and
each addresses its model as "you". Each is now given, with it and first, one note from research.py saying that "you" in its summary
and comparisons is the advocate. The saved records are not changed."""
from __future__ import annotations

import json
from copy import deepcopy

from nm.core_engine import research, steps
from tests.accounts import Matter
from tests.test_core_answer_sections import Scripted, answered
from tests.test_core_response_writer import two_disputes

NOTE = 'The summary and its comparisons were written to the advocate: "you" in them is the advocate.'


def _noted(value):
    """Every dict in a model's input that carries the note."""
    if isinstance(value, dict):
        if "read_back_note" in value:
            yield value
        for item in value.values():
            yield from _noted(item)
    elif isinstance(value, list):
        for item in value:
            yield from _noted(item)


def test_the_note_is_one_and_comes_first_on_a_copy():
    saved = {"summary": "You later corrected the time of the meeting.", "facts": [], "summary_lines": []}
    kept = deepcopy(saved)
    given = research.understanding_for_a_model(saved)
    assert research.READ_BACK_NOTE == NOTE
    assert list(given)[0] == "read_back_note" and given == {"read_back_note": NOTE, **kept}
    assert saved == kept, "the saved understanding is not changed"


def test_every_writer_and_review_of_the_answer_is_given_the_note_with_the_understanding():
    model = Scripted()
    _, _, activity, _ = answered(model)
    saved = two_disputes()[1]["plan"]["proposal"]["understanding"]
    for operation in ("core_response_writer", "core_response_overview", "core_response_review", "core_response_cross_check"):
        payloads = model.payloads(operation)
        assert payloads, operation
        for payload in payloads:
            noted = list(_noted(payload))
            assert noted == [{"read_back_note": NOTE, **saved}], operation
            assert json.dumps(payload, ensure_ascii=False).count('"you\\" in them is the advocate') == 1, operation
    assert "read_back_note" not in json.dumps(activity, ensure_ascii=False, default=str), "nothing saved carries it"


def test_the_disputes_are_planned_on_the_account_with_the_note(served):
    matter = Matter(served)
    matter.send()
    matter.to(steps.OFFER)
    read = matter.understood
    matter.press()
    account = matter.planned_on()
    assert list(account)[0] == "read_back_note" and account["read_back_note"] == NOTE
    assert account["summary"] == [{"id": f"summary.{number}", **line} for number, line in enumerate(read["summary_lines"], 1)]
    for operation in ("core_research_understand", "core_research_check"):
        for asked in matter.asked(operation):
            assert asked.count('"read_back_note"') == 1, operation
    assert "read_back_note" not in matter.understood and "read_back_note" not in json.dumps(matter.proposal, default=str)


def test_no_payload_gives_a_model_the_understanding_without_the_note():
    """A sweep guard: in the writer and the review, the understanding goes into a payload only through the note's one place. The
    whole-proposal path serves only research records v2-v6, made before any read-back compared in "you", and is left as it was."""
    import inspect
    import re

    from nm.core_engine import response_review, response_writer
    for module in (response_writer, response_review):
        lines = inspect.getsource(module).splitlines()
        handed = [line for line in lines if re.search(r'(\["understanding"\] = |"understanding": )\S*\["understanding"\]', line)]
        assert handed and all("understanding_for_a_model(" in line for line in handed), module.__name__
    source = inspect.getsource(research._proposal)
    assert "json.dumps(understanding_for_a_model(_identified(account))" in source
