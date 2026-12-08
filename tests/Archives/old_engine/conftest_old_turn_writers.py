"""Moved from tests/conftest.py (plan R1.3, D481-D482, 8 Dec 2026): the scripted writers of the old turn - the autouse
fixture that read every scripted writer and reviewer reached through a turn's calls as writer v13 and reviewer v11 ask,
and its helpers. They served only the old engine's tests, archived beside this file; every kept test ran through them
and imported the old engine with them. Not collected (tests/conftest.py collect_ignore)."""
import pytest


# ----------------------------------------------- scripted writers, turn v8 ---

def placed_as_v13(operation, payload, data):
    """A scripted writer's output written for writer v12, as writer v13 asks for it (AN.6,
    24 Oct 2026): the turn now writes each section for the advocate and placed. Only output
    that names no place at all is given places - a script that places its units, or leaves out
    the row on purpose, is left as written - and nothing is reworded: a dispute's first summary
    (or its first unit that is no question) is its row's line on what to do, a question an ask,
    a next step a next step, a limitation what could still go wrong, the rest advice. An
    overview's greeting becomes a summary, and its first next step (or its first unit) the line
    on what to do first."""
    from copy import deepcopy

    if not isinstance(data, dict) or not isinstance(data.get("units"), list):
        return data
    units = [unit for unit in data["units"] if isinstance(unit, dict)]
    if len(units) != len(data["units"]) or any("place" in unit for unit in units):
        return data
    data = deepcopy(data)
    if operation == "core_response_overview":
        for unit in data["units"]:
            if unit.get("kind") == "greeting":
                unit["kind"] = "summary"
        steps = [unit for unit in data["units"] if unit.get("kind") == "next_step"]
        for unit in steps[1:]:
            unit["kind"] = "summary"
        if not steps and data["units"]:
            data["units"][0]["kind"] = "next_step"
        return data
    dispute = (payload.get("this_part") or {}).get("dispute") is not None
    row = next((unit for unit in data["units"] if unit.get("kind") == "summary"), None) or next(
        (unit for unit in data["units"] if unit.get("kind") != "question"), None) if dispute else None
    for unit in data["units"]:
        unit["place"] = ("row_action" if unit is row else "ask" if unit.get("kind") == "question"
                         else "next_steps" if unit.get("kind") == "next_step"
                         else "risks" if unit.get("kind") == "limitation" else "advice")
    data.setdefault("by_when", None)
    return data


def read_as_v11(data):
    """A scripted review written for review v10, as review v11 asks for it: each suggestion is to
    add or put better, and no folded paragraph is kept shown. A script written for v11, or one
    that is malformed on purpose, is left as written."""
    from copy import deepcopy

    if (not isinstance(data, dict) or "keep_shown" in data or not isinstance(data.get("could_be_better"), list)
            or not all(isinstance(point, dict) for point in data["could_be_better"])):
        return data
    data = deepcopy(data)
    data["keep_shown"] = []
    for point in data["could_be_better"]:
        point.setdefault("change", "add_or_put_better")
    return data


class SecondLookAsRewrite:
    """A scripted model that knows no second look (writer v14, plan AN.28) answers one as its writer's next round:
    it is asked to write the piece again, and each paragraph at fault is rewritten as the paragraph in the same place
    of what it writes - as a v13 rewrite would have replaced it. A paragraph it writes no counterpart for gets no
    repair and stays at fault. Every other call goes to the model as it is; a model that knows the second look
    (knows_second_look) answers it itself."""

    def __init__(self, model):
        self._model = model

    def __getattr__(self, name):
        return getattr(self._model, name)

    def structured(self, prompt, schema, tier, **kwargs):
        if prompt.operation != "core_response_repair" or getattr(self._model, "knows_second_look", False):
            return self._model.structured(prompt, schema, tier, **kwargs)
        import dataclasses
        import json

        from nm.core_engine import response_writer
        from nm.shared.model_port import Prompt
        payload = json.loads(prompt.user)
        if isinstance(getattr(self._model, "second_looks", None), list):
            self._model.second_looks.append(payload["to_check"])  # what a test may read of each second look
        overview = payload["what_you_wrote"]["piece"].startswith("the overview")
        operation = "core_response_overview" if overview else "core_response_writer"
        asked = {key: value for key, value in payload.items() if key not in ("what_you_wrote", "your_paragraphs", "to_check")}
        written = self._model.structured(Prompt(system="", user=json.dumps(asked), operation=operation),
                                         response_writer.OVERVIEW_SCHEMA_V13 if overview else response_writer.PART_SCHEMA_V13,
                                         tier, **kwargs)
        data = placed_as_v13(operation, asked, written.data)
        units = data.get("units", []) if isinstance(data, dict) else []
        repairs = []
        for entry in payload["to_check"]:
            position = int(entry["paragraph"][1:])
            if position <= len(units):
                repairs.append({"paragraph": entry["paragraph"], "action": "rewrite", "rewritten": units[position - 1],
                                "why": "Written again.", "page_words": None, "question": None})
        return dataclasses.replace(written, data={"repairs": repairs})


class CaseSetOutAsNothing:
    """A scripted model that knows no case step (turn v10, plan AN.35, piece 35c2) answers it as a model shown no law that
    bears on its dispute would: no element, nothing to get, nothing the other side relies on; one that knows no further search
    (research v16, piece 35d) finds no law still missing; one that knows no question step (plan AN.37, piece 37d) asks nothing. Every other call goes to the model as it is; a model that knows the
    case step (knows_the_case) or the further search (knows_further) answers it itself."""

    def __init__(self, model):
        self._model = model

    def __getattr__(self, name):
        return getattr(self._model, name)

    def structured(self, prompt, schema, tier, **kwargs):
        from nm.shared.budget_contracts import Completion
        from nm.shared.model_port import ModelResult, Usage
        if prompt.operation == "core_questions" and not getattr(self._model, "knows_questions", False):
            # Plan AN.37 (piece 37d): a model that knows no question step asks nothing, as most messages need.
            return ModelResult(None, {"questions": []}, tier, "synthetic", "fixture", Usage(1, 1, 0), 0,
                               completion=Completion.COMPLETE)
        if prompt.operation == "core_research_further" and not getattr(self._model, "knows_further", False):
            # Research v16 (AN.35, piece 35d): a model that knows no further search finds no law still missing.
            return ModelResult(None, {"questions": []}, tier, "synthetic", "fixture", Usage(1, 1, 0), 0,
                               completion=Completion.COMPLETE)
        if prompt.operation == "core_case_review" and not getattr(self._model, "knows_the_review", False):
            # Plan AN.51 (D290): a model that knows no review of the case's account finds nothing wrong in it.
            return ModelResult(None, {"faults": []}, tier, "synthetic", "fixture", Usage(1, 1, 0), 0, completion=Completion.COMPLETE)
        if prompt.operation not in ("core_case", "core_case_check") or getattr(self._model, "knows_the_case", False):
            return self._model.structured(prompt, schema, tier, **kwargs)
        # Every list the case's schema asks for, empty: v2's, and from plan AN.49 (D291) the gathered account's too.
        return ModelResult(None, {key: [] for key in schema["required"]}, tier, "synthetic", "fixture", Usage(1, 1, 0), 0,
                           completion=Completion.COMPLETE)


@pytest.fixture(autouse=True)
def scripted_writers_write_as_v13(monkeypatch):
    """Every scripted writer reached through a turn's calls is read as writer v13 asks
    (placed_as_v13), so the tests of the loop, the turn and the served app run the live path."""
    import dataclasses
    import json

    from nm.core_engine import calls, response_writer

    original = calls.TurnCalls.structured
    constructed = calls.TurnCalls.__init__

    def init(self, model, **kwargs):
        # Turn v9 (AN.28): a scripted model that knows no second look answers it as its next rewrite.
        # Turn v10 (AN.35): one that knows no case step sets out nothing for it.
        constructed(self, model if isinstance(model, SecondLookAsRewrite) else SecondLookAsRewrite(CaseSetOutAsNothing(model)),
                    **kwargs)
    monkeypatch.setattr(calls.TurnCalls, "__init__", init)

    from nm.core_engine import response_review

    def structured(self, prompt, schema, tier, *, max_tokens):
        receipt = original(self, prompt, schema, tier, max_tokens=max_tokens)
        if schema in (response_review.SCHEMA_V11, response_review.SCHEMA_V12) and receipt.usable:
            reviewed = read_as_v11(receipt.data)
            if reviewed is not receipt.data:
                receipt = dataclasses.replace(receipt, data=reviewed)
                self.last_output = reviewed
        # Writer v15 (plan AN.35, piece 35c3a) asks for a section as v13 does, without its checklist.
        if schema in (response_writer.PART_SCHEMA_V13, response_writer.PART_SCHEMA_V15,
                      response_writer.OVERVIEW_SCHEMA_V13) and receipt.usable:
            placed = placed_as_v13(prompt.operation, json.loads(prompt.user), receipt.data)
            if placed is not receipt.data:
                receipt = dataclasses.replace(receipt, data=placed)
                self.last_output = placed
        return receipt
    monkeypatch.setattr(calls.TurnCalls, "structured", structured)
    yield


