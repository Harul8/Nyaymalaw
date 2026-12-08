"""Fresh exact-source refusal through HTTP; scripted review is wiring evidence."""
import json
from copy import deepcopy
from dataclasses import replace

import pytest

from nm.core_engine.retrieval import _candidate
from tests.served_application import OWNER, send
from tests.test_current_brain_retrieval import Collection

pytestmark = pytest.mark.class_a


class ReadbackCollection(Collection):
    def __init__(self, outcome):
        super().__init__()
        self.outcome = outcome

    def read_provision(self, act_id, reference):
        result = {"state": self.outcome, "act_id": act_id, "reference": reference,
            "provision_key": None, "candidates": [], "sources": [],
            "legal_version": "not_assessed", "reason": "Synthetic readback outcome"}
        if self.outcome in {"unavailable", "ambiguous", "not_held"}:
            return result
        rows = [(position, deepcopy(row)) for position, row in self.rows.items()
                if row["act_id"] == act_id and row["section_number"] == reference]
        for position, row in rows:
            if self.outcome == "different_text":
                row["full_text"] = "Different owned readback words."
            revision = "different-revision" if self.outcome == "different_revision" else self.revision()
            result["sources"].append(_candidate("provision", position, row, revision,
                                                None, [], self.context(position, row)))
        result.update(state="found", provision_key=reference, candidates=[reference])
        return result


def use_statute(served, outcome):
    served.app.legal_search.collections["provision"] = ReadbackCollection(outcome)
    original = served.model.structured

    def structured(prompt, *args, **kwargs):
        result = original(prompt, *args, **kwargs)
        if prompt.operation != "core_response_writer":
            return result
        payload = json.loads(prompt.user)
        source = next(row for row in payload["held_passages"]["passages"]
                      if row["kind"] == "provision")
        output = deepcopy(result.data)
        unresolved = outcome in {"unavailable", "ambiguous", "not_held"}
        # Writer v7: the provision is linked from the writer's own words.
        output["units"][0].update(
            kind="limitation" if unresolved else "law",
            text=f"[The applicable provision]({source['id']}) remains unresolved in the available material."
                 if unresolved else f"[The selected provision]({source['id']}) includes a condition.",
            uses=[{"source_id": source["id"], "source_kind": "provision"}])
        return replace(result, data=output)

    served.model.structured = structured


@pytest.mark.parametrize("outcome", ["different_text", "different_revision"])
def test_exact_source_mismatch_is_withheld_before_positive_reviewer_or_save(served, outcome):
    use_statute(served, outcome)
    response = send(served)
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["code"] == "answer_withheld"
    assert detail["committed"] == "not_committed" and detail["retryable"] is False
    assert "saved conversation is unchanged" in detail["why"]
    assert "different_snapshot" not in response.text and "G-GROUND" not in response.text
    names = [operation for operation, _ in served.model.calls]
    # The interpretation and the matter's first understanding are written together (18 Oct 2026).
    assert sorted(names[:2]) == ["core_research_understand", "core_understanding"]
    assert names[-1] == "core_response_writer"
    assert sorted(names[2:-1]) == ["core_research_check", "core_research_judgment_phrases",
                                   "core_research_judgment_pick", "core_research_phrases", "core_research_pick"]
    # No answer is saved, and nothing of the withheld answer is kept (G-CORE); the message plan AN.41 saved at Send stays (D370).
    from tests.served_application import no_answer_saved
    from nm.core_engine.conversation import shown_of
    matter, = no_answer_saved(served, "source_unconfirmed")
    held = shown_of(matter)
    assert held["elements"] == [] and held["steps"]["understood"] is None and held["steps"]["parts"] == {}
    # A fresh source mismatch cannot be cleared by retrying the same turn or by
    # allowing the configured always-positive synthetic reviewer to run.
    retry = send(served)
    assert retry.status_code == 409 and retry.json()["detail"]["code"] == "answer_withheld"
    assert len(served.model.calls) == 8


@pytest.mark.parametrize("outcome", ["matched", "unavailable", "ambiguous", "not_held"])
def test_identical_source_or_honest_unresolved_limit_can_reach_independent_review(served, outcome):
    use_statute(served, outcome)
    response = send(served)
    assert response.status_code == 200, response.text
    assert response.json()["committed"] == "committed"
    assert len(served.model.calls) == 9
    payload = served.model.calls[-1][1]
    selected = payload["owned_authority_checks"]["units"][0]["selected_provisions"][0]
    assert selected["state"] == outcome
    assert selected["legal_version"] == "not_assessed"
