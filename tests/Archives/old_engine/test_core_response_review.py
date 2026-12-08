"""Review ownership/coverage wiring with offline fixtures, not semantic accuracy."""
from copy import deepcopy
import json

import pytest

from nm.core_engine import reasoning, response_authorities, response_review
from nm.core_engine.answer_sources import build, select
from nm.core_engine.research import accept as accept_plan, retrieve, understanding_for_a_model
from tests.test_core_research import Model as ResearchModel, proposal as research_proposal
from nm.core_engine.response_review import (
    CONTRACT, LEGACY_CONTRACT, SCHEMA, _digest,
    review as review_checked, validate as validate_checked,
)
from nm.core_engine.response_writer import CONTRACT as WRITER_CONTRACT
from nm.core_engine.response_writer import LEGACY_CONTRACT as WRITER_LEGACY_CONTRACT, accept as _accept_draft


def accept_draft(proposal, *args, **kwargs):
    """Writer v5 (17 Oct 2026): each use names the words of its unit that it supports; a
    fixture's use supports its whole unit unless it names its own words. Writer v6 (18 Oct
    2026): each part returns its checklist, none unless the fixture gives one."""
    if kwargs.get("contract", WRITER_CONTRACT) == WRITER_CONTRACT:
        from tests.test_core_response_writer import linked
        for unit in proposal.get("units", []):
            for use in unit.get("uses", []):
                use.setdefault("words", unit["text"])
        linked(proposal.get("units"))  # writer v7: links in the unit's own words
        for unit in proposal.get("units", []):  # writer v8: code records the latest message as the address
            unit.pop("addresses", None)
        proposal.setdefault("checklists", [{"checklist": [], "time_limit_ids": []}
                                           for _ in kwargs.get("parts") or [None]])
    return _accept_draft(proposal, *args, **kwargs)
from nm.shared.budget_contracts import Completion
from nm.shared.model_port import ContextOverflow, ModelError, ModelResult, SchemaViolation, Tier, Usage
from tests.test_core_answer_sources import fixture as legal_fixture
from tests.test_core_understanding import context

pytestmark = pytest.mark.class_a


class Model:
    def __init__(self, proposal, *, budget=100_000, completion=Completion.COMPLETE):
        self.proposal, self.budget, self.completion = proposal, budget, completion
        self.calls = []

    def context_budget(self, tier): return self.budget

    def structured(self, prompt, schema, tier, **kwargs):
        self.calls.append((prompt, schema, tier, kwargs))
        return ModelResult(None, shaped(self.proposal, schema), tier, "synthetic", "fixture",
                           Usage(1, 1, 0), 0, completion=self.completion)


def shaped(proposal, schema):
    """A scripted review in the shape its call asks for: review v8 gives no verdict row for
    each paragraph (owner, 18 Oct 2026), so the fixtures' rows are left out; what they
    reject is named by their findings."""
    data = deepcopy(proposal)
    if isinstance(data, dict) and "units" not in schema.get("properties", {}):
        data.pop("units", None)
    return data


def review(model, context, research_record, sources, draft, execution=None):
    # Existing fixture tests exercise the current public boundary with owned,
    # offline authority evidence; no provider or corpus lookup is configured.
    authority = response_authorities.check(context, research_record, sources, draft)
    return review_checked(model, context, research_record, sources, draft, execution,
                          authority_evidence=authority)


def validate(record, context, research_record, sources, draft, execution=None):
    authority = response_authorities.check(context, research_record, sources, draft)
    return validate_checked(record, context, research_record, sources, draft, execution,
                            authority_evidence=authority)


def ref(row):
    return {"source_id": row.get("id", row.get("source_id")), "quote": row["text"]}


def setup(*, legal=False, text="Hello.", history=None, count=1):
    if legal:
        ctx, record = legal_fixture(history=history)
    else:
        ctx = context(text, history)
        record = retrieve(accept_plan(research_proposal(needs_research=False, words="Hello"), ctx), None, ctx,
                          model=ResearchModel())
    sources = build(ctx, record)
    proposal = {"units": [{"kind": "greeting", "text": "Hello. How can I help?",
        "addresses": [{"source_id": ctx["latest"]["source_id"]}], "uses": []} for _ in range(count)]}
    return ctx, record, sources, accept_draft(proposal, ctx, sources)


def positive(draft, *, requests=None, items=False):
    # Review v7 (18 Oct 2026): verdict rows for the units; items (review v6) rows too.
    reviewed = [unit["id"] for unit in draft["units"]] + ([
        item["id"] for part in draft.get("checklists", ()) for item in part["items"]] if items else [])
    return {"verdict": "accept", "units": [{"unit_id": identity,
        "verdict": "supported", "reason": "Fixture verdict for review wiring."}
        for identity in reviewed], "request_coverage": requests or [], "findings": []}


def request(ctx, draft, **changes):
    return {"request": ref(ctx["latest"]), "disposition": "addressed",
        "unit_ids": [draft["units"][0]["id"]], "reason": "Fixture coverage judgment.", **changes}


def negative(draft, ctx, *, category="effect", sources=None):
    data = positive(draft)
    data["verdict"] = "reject"
    data["units"][0]["verdict"] = "rejected"
    data["findings"] = [{"category": category, "unit_ids": [draft["units"][0]["id"]],
        "sources": sources if sources is not None else [ref(ctx["latest"])],
        "mismatch": "The model states an executed effect; no model-authored effect claim is permitted."}]
    return data


def test_greeting_accepts_without_inventing_request_or_effect():
    args = setup()
    model = Model(positive(args[-1]))
    result = review(model, *args)
    assert result["contract"] == CONTRACT and result["accepted"] is True
    assert result["proposal"]["request_coverage"] == []
    assert validate(result, *args) == result and len(model.calls) == 1


def test_supported_attributed_summary_needs_no_fresh_write_receipt():
    ctx, record, sources, _ = setup(text="The meeting was on Tuesday. Summarise that.")
    original = {"source_id": ctx["latest"]["source_id"], "source_kind": "account"}
    draft = accept_draft({"units": [{"kind": "account",
        "text": "You report that the meeting was on Tuesday.",
        "addresses": [{"source_id": ctx["latest"]["source_id"]}],
        "uses": [original]}]}, ctx, sources)
    data = positive(draft, requests=[request(ctx, draft,
        request={"source_id": ctx["latest"]["source_id"], "quote": "Summarise that."})])
    result = review(Model(data), ctx, record, sources, draft,
                    {"operations": [], "record_changes": [], "persistence": "not_yet_committed"})
    assert result["accepted"]


def test_whole_originals_adjacent_legal_text_and_execution_are_separate_inputs():
    history = [{"source_id": "t1:advocate", "turn_id": "t1", "speaker": "advocate",
        "record_role": "original_account", "text": "The allegation is disputed. No external contact."},
        {"source_id": "t1:nm", "turn_id": "t1", "speaker": "nm",
         "record_role": "nm_interpretation", "text": "Earlier unverified NM interpretation."}]
    ctx, record, sources, draft = setup(legal=True, history=history)
    ctx["current_records"] = {"reported_document": "not supplied"}
    ctx["saved_work"] = [{"id": "earlier", "state": "pending"}]
    execution = {"contract": "core_read_only_execution_v1", "operations": [],
                 "record_changes": [], "external_actions": [], "searches": [],
                 "persistence": "not_yet_committed"}
    model = Model(positive(draft, requests=[request(ctx, draft)]))
    reviewed = review(model, ctx, record, sources, draft, execution)
    prompt, schema, tier, kwargs = model.calls[0]
    payload = json.loads(prompt.user)
    # The conversation as saved, every source ID shown by its short ID (16 Oct 2026).
    from nm.core_engine import answer_sources
    assert payload["original_context"] == answer_sources.shown_context(ctx, sources)
    assert payload["setting"]["advocate_practises_in"] == "Telangana, India"  # from code, 15 Oct 2026
    assert payload["owned_execution_evidence"] == execution
    shown = payload["complete_draft_proposal"]["units"]
    assert [row["text"] for row in shown] == [row["text"] for row in draft["units"]]
    named = answer_sources.aliases(sources)
    assert [select({**ref, "source_id": named.get(ref["source_id"], ref["source_id"])}, sources)
            for ref in shown[0]["addresses"]] == draft["units"][0]["addresses"]
    assert "proposal" not in payload["complete_draft_proposal"]  # No duplicate draft text.
    # v5: the understanding and each question's outcome, not the plan's bookkeeping.
    research = payload["research_proposal_and_results"]
    # D437: with the note saying whose "you" its summary carries, first.
    assert (research["understanding"] == understanding_for_a_model(record["plan"]["proposal"]["understanding"])
            and "plan_proposal" not in research)
    assert not any({"source_identity", "record_role"} & set(s) for s in payload["legal_sources"]["passages"])
    from nm.core_engine.answer_sources import aliases
    offered = aliases(sources)
    legal_aliases = {alias for alias in offered if alias[0] in "PJ"}
    assert {s["id"] for s in payload["legal_sources"]["passages"]} == legal_aliases
    assert {offered[a] for a in legal_aliases} == {s["id"] for s in sources.values() if s["kind"] in {"provision", "judgment"}}
    assert not any(tag in model.calls[0][0].user for tag in offered.values()), "legal passages travel by alias"
    assert any("Court rejected" in s["text"] for s in payload["legal_sources"]["passages"])
    assert all(s["kind"] in {"provision", "judgment"} for s in payload["legal_sources"]["passages"])
    assert tier is Tier.JUDGE and schema == SCHEMA and kwargs == {"max_tokens": reasoning.room(model, tier, prompt.system, prompt.user, json.dumps(schema))}
    assert prompt.operation == "core_response_review"
    assert validate(reviewed, ctx, record, sources, draft, execution) == reviewed


def test_review_selectors_reconstruct_legacy_full_and_short_sources_without_repeated_proof():
    from nm.core_engine.response_review import _draft_presentation

    ctx, record, sources, _ = setup(legal=True)
    legal = next(row for row in sources.values() if row["kind"] == "judgment")
    proposal = {"units": [{"kind": "analysis", "text": "The reported position remains conditional.",
        "addresses": [{"source_id": ctx["latest"]["source_id"], "quote": None}],
        "uses": [{"source_id": legal["id"], "quote": None, "role": "party_submission",
            "speaker": "the submitting party", "treatment": "qualified",
            "treatment_source": {"source_id": legal["id"], "quote": legal["text"][:12]}}]}]}
    draft = accept_draft(proposal, ctx, sources, contract=WRITER_LEGACY_CONTRACT)
    originals = deepcopy((draft, sources))
    shown = _draft_presentation(draft, sources, aliased=True)
    unit, actual = shown["units"][0], draft["units"][0]
    assert (draft, sources) == originals
    assert (unit["id"], unit["kind"], unit["text"]) == ("U1", actual["kind"], actual["text"])  # 16 Oct 2026
    assert unit["uses"][0]["quote"] is None
    assert unit["uses"][0]["treatment_source"]["quote"] == legal["text"][:12]
    from nm.core_engine.answer_sources import aliases
    owned = aliases(sources)
    tag = lambda ref: {**ref, "source_id": owned.get(ref["source_id"], ref["source_id"])}
    for projected, original in zip(unit["uses"], actual["uses"]):
        assert projected["source_id"] in owned, "legal uses are shown by alias"
        resolved = select(tag({k: projected[k] for k in ("source_id", "quote")}), sources)
        assert resolved["text"] == original["text"]
        assert (resolved["start"], resolved["end"]) == (original["start"], original["end"])
        assert all(projected[k] == original[k] for k in ("role", "speaker", "treatment"))
        assert select(tag(projected["treatment_source"]), sources) == original["treatment_source"]
    model = Model(positive(draft))
    result = review(model, ctx, record, sources, draft)
    assert json.loads(model.calls[0][0].user)["complete_draft_proposal"] == shown
    assert validate(result, ctx, record, sources, draft) == result


def admitted(data, args, *, contract):
    """A review proposal admitted under a given version, as a saved review replays."""
    ctx, record, sources, draft = args
    authority = response_authorities.check(ctx, record, sources, draft)
    dependencies = response_review._dependencies(ctx, record, sources, draft, None, authority_evidence=authority,
                                                 contract=contract)
    return response_review._accept(data, dependencies, contract=contract)


@pytest.mark.parametrize("damage", ["omitted", "duplicate", "unknown"])
def test_every_draft_unit_needs_one_known_review_disposition(damage):
    # Review v7 gave each paragraph a verdict row; a saved v7 review is still held to it.
    args = setup(count=2)
    data = positive(args[-1])
    if damage == "omitted": data["units"].pop()
    elif damage == "duplicate": data["units"][1] = deepcopy(data["units"][0])
    else: data["units"][1]["unit_id"] = "another-turn:b1"
    with pytest.raises(SchemaViolation): admitted(data, args, contract=response_review.ROWS_CONTRACT)


def test_a_review_names_only_what_is_wrong():
    """Owner, 18 Oct 2026 ("Review lists only problems"): no verdict row for each paragraph,
    70 per cent of what a review wrote in the eighth live run. A paragraph no finding names
    is supported; one a finding other than an omission names is rejected."""
    args = setup(count=2)
    ctx, _, _, draft = args
    accepted = review(Model(positive(draft)), *args)
    assert accepted["contract"] == response_review.CONTRACT == "core_response_review_v8"
    assert accepted["accepted"] and "units" not in accepted["proposal"]
    assert "units" not in response_review.SCHEMA["properties"]
    words = " ".join(response_review.SYSTEM.split())
    assert "a unit no finding names is supported, so give no verdict for each unit" in words
    assert "one supported or rejected verdict" not in words
    rejected = review(Model(negative(draft, ctx)), *args)
    assert not rejected["accepted"] and validate(rejected, *args) == rejected
    # A review that still gives rows is refused: its schema has none.
    with pytest.raises(SchemaViolation):
        admitted(positive(draft), args, contract=response_review.CONTRACT)
    # A finding naming no known paragraph is refused as before.
    unknown = negative(draft, ctx)
    unknown["findings"][0]["unit_ids"] = ["foreign"]
    with pytest.raises(SchemaViolation):
        review(Model(unknown), *args)


def test_original_request_omitted_from_plan_can_be_explicitly_flagged():
    args = setup(text="Summarise the account and identify what remains unknown.")
    ctx, _, _, draft = args
    omitted = request(ctx, draft, disposition="missing", unit_ids=[])
    data = positive(draft, requests=[omitted])
    data.update(verdict="reject", findings=[{"category": "omission", "unit_ids": [],
        "sources": [{"source_id": ctx["latest"]["source_id"], "quote": "what remains unknown"}],
        "mismatch": "The requested uncertainty assessment is absent from the reply."}])
    result = review(Model(data), *args)
    assert result["accepted"] is False and not args[1]["plan"]["work"]
    assert validate(result, *args) == result


def test_multiple_requests_can_share_original_words_without_false_rejection():
    args = setup(text="Please do both.", count=2)
    ctx, _, _, draft = args
    requests = [request(ctx, draft), request(ctx, draft,
        unit_ids=[draft["units"][1]["id"]], reason="A separate requested result shares this instruction.")]
    assert review(Model(positive(draft, requests=requests)), *args)["accepted"]


def test_independent_omission_does_not_require_rejecting_a_supported_unit():
    args = setup(text="Summarise the account. Identify what remains unknown.")
    ctx, _, _, draft = args
    identity = ctx["latest"]["source_id"]
    answered = {"source_id": identity, "quote": "Summarise the account."}
    omitted = {"source_id": identity, "quote": "Identify what remains unknown."}
    data = positive(draft, requests=[request(ctx, draft, request=answered),
        request(ctx, draft, request=omitted, disposition="missing", unit_ids=[])])
    data.update(verdict="reject", findings=[{"category": "omission", "unit_ids": [],
        "sources": [omitted], "mismatch": "The independent uncertainty assessment is absent."}])
    reviewed = review(Model(data), *args)
    assert not reviewed["accepted"]
    assert not any(finding["unit_ids"] for finding in reviewed["proposal"]["findings"])  # the unit stands
    assert len(reviewed["proposal"]["request_coverage"]) == 2
    assert validate(reviewed, *args) == reviewed
    # These fixture verdicts demonstrate separate accounting, not semantic detection.


def earlier_evidence_rejection(*, count=1):
    earlier = {"source_id": "t1:advocate", "turn_id": "t1", "speaker": "advocate",
        "record_role": "original_account", "text": "The destination of the transfer is unknown."}
    args = setup(text="Summarise the reported transfer. Assess the remaining uncertainties.",
                 history=[earlier], count=count)
    ctx, _, _, draft = args
    data = negative(draft, ctx, category="grounding", sources=[ref(earlier)])
    data["findings"][0]["mismatch"] = "The unit strengthens the original account's certainty."
    data["request_coverage"] = [request(ctx, draft, disposition="missing")]
    return args, data


def test_missing_request_links_to_rejected_unit_finding_on_earlier_evidence():
    args, data = earlier_evidence_rejection()
    reviewed = review(Model(data), *args)
    assert reviewed["accepted"] is False
    assert reviewed["proposal"]["findings"][0]["sources"][0]["source_id"] == "t1:advocate"
    assert validate(reviewed, *args) == reviewed
    # This admits precise negative feedback for repair, never the rejected answer.


def test_unrelated_rejected_unit_does_not_cover_a_missing_request():
    args, data = earlier_evidence_rejection(count=2)
    data["request_coverage"][0]["unit_ids"] = [args[-1]["units"][1]["id"]]
    with pytest.raises(SchemaViolation):
        review(Model(data), *args)


def test_each_missing_row_needs_its_own_finding_relationship():
    args, data = earlier_evidence_rejection(count=2)
    other = deepcopy(data["request_coverage"][0])
    other.update(unit_ids=[args[-1]["units"][1]["id"]],
                 reason="A separate requested result is not delivered.")
    data["request_coverage"].append(other)
    with pytest.raises(SchemaViolation):
        review(Model(data), *args)


def test_omission_without_a_rejected_unit_still_needs_original_request_evidence():
    args, data = earlier_evidence_rejection()
    data["request_coverage"][0]["unit_ids"] = []
    with pytest.raises(SchemaViolation):  # a saved v7 review is held to its own rule
        admitted(deepcopy(data), args, contract=response_review.ROWS_CONTRACT)
    # v8 (forensic review, 18 Oct 2026): the missing request is recorded as the omission it states.
    derived = review(Model(deepcopy(data)), *args)
    omission = derived["proposal"]["findings"][-1]
    assert not derived["accepted"] and omission["category"] == "omission" and omission["unit_ids"] == []
    assert omission["sources"] == [data["request_coverage"][0]["request"]]
    assert omission["mismatch"] == data["request_coverage"][0]["reason"]
    assert validate(derived, *args) == derived
    data["findings"].append({"category": "omission", "unit_ids": [],
        "sources": [ref(args[0]["latest"])], "mismatch": "The requested assessment is missing."})
    reviewed = review(Model(data), *args)
    assert not reviewed["accepted"]
    assert validate(reviewed, *args) == reviewed


@pytest.mark.parametrize("damage", ["unowned_source", "changed_quote", "unowned_unit"])
def test_shared_rejected_unit_does_not_bypass_reference_ownership(damage):
    args, data = earlier_evidence_rejection()
    if damage == "unowned_source":
        data["findings"][0]["sources"][0]["source_id"] = "another-matter:advocate"
    elif damage == "changed_quote":
        data["findings"][0]["sources"][0]["quote"] = "The destination is known."
    else:
        data["request_coverage"][0]["unit_ids"] = ["another-turn:b1"]
    with pytest.raises(SchemaViolation):
        review(Model(data), *args)


def test_request_can_select_complete_original_source_without_copying_its_words():
    args = setup(text="Summarise this account without changing its uncertainty.")
    ctx, _, _, draft = args
    complete = {"source_id": ctx["latest"]["source_id"], "quote": None}
    data = positive(draft, requests=[request(ctx, draft, request=complete)])
    reviewed = review(Model(data), *args)
    assert reviewed["accepted"]
    assert reviewed["proposal"]["request_coverage"][0]["request"] == complete
    assert validate(reviewed, *args) == reviewed


@pytest.mark.parametrize("kind", ["account", "judgment"])
def test_negative_finding_can_select_complete_owned_evidence(kind):
    args = setup(legal=True)
    ctx, _, sources, draft = args
    row = next(row for row in sources.values() if row["kind"] == kind)
    complete = {"source_id": row["id"], "quote": None}
    data = negative(draft, ctx, category="grounding", sources=[complete])
    reviewed = review(Model(data), *args)
    assert not reviewed["accepted"]
    assert reviewed["proposal"]["findings"][0]["sources"] == [complete]
    assert validate(reviewed, *args) == reviewed


def test_whole_source_selection_does_not_admit_an_unowned_source():
    args = setup()
    data = negative(args[-1], args[0], sources=[{"source_id": "unowned", "quote": None}])
    with pytest.raises(SchemaViolation):
        review(Model(data), *args)


def test_earlier_original_request_is_reviewable_without_being_in_latest_plan():
    earlier = {"source_id": "t1:advocate", "turn_id": "t1", "speaker": "advocate",
               "record_role": "original_account", "text": "Summarise the account."}
    args = setup(text="Continue.", history=[earlier])
    ctx, _, _, draft = args
    requests = [request(ctx, draft, request=ref(earlier))]
    assert review(Model(positive(draft, requests=requests)), *args)["accepted"]


@pytest.mark.parametrize("damage", ["nm_source", "unknown_source", "altered_quote", "unknown_unit"])
def test_request_coverage_cannot_use_model_interpretation_or_unowned_references(damage):
    prior = {"source_id": "t1:nm", "turn_id": "t1", "speaker": "nm",
             "record_role": "nm_interpretation", "text": "Please update the record."}
    args = setup(text="Review that.", history=[prior])
    ctx, _, _, draft = args
    item = request(ctx, draft)
    if damage == "nm_source": item["request"] = ref(prior)
    elif damage == "unknown_source": item["request"]["source_id"] = "other-matter"
    elif damage == "altered_quote": item["request"]["quote"] = "Review  that."
    else: item["unit_ids"] = ["invented"]
    with pytest.raises(SchemaViolation): review(Model(positive(draft, requests=[item])), *args)


@pytest.mark.parametrize("damage", ["positive_with_finding", "negative_without_finding",
    "missing_without_finding", "rejected_without_finding", "finding_supported_unit",
    "finding_no_target", "unknown_finding_unit", "unknown_category", "blank_reason",
    "unsupported_request_limit"])
def test_inconsistent_or_unaccountable_review_is_not_an_admission(damage):
    args = setup()
    ctx, _, _, draft = args
    data = positive(draft)
    if damage == "positive_with_finding":
        data = negative(draft, ctx)
        data["verdict"] = "accept"
    elif damage == "negative_without_finding": data["verdict"] = "reject"
    elif damage == "missing_without_finding":
        data["request_coverage"] = [request(ctx, draft, disposition="missing", unit_ids=[])]
    elif damage == "rejected_without_finding": data["units"][0]["verdict"] = "rejected"
    elif damage == "finding_supported_unit":
        data = negative(draft, ctx)
        data["units"][0]["verdict"] = "supported"
    elif damage == "finding_no_target":
        data = negative(draft, ctx)
        data["findings"][0].update(unit_ids=[], sources=[])
    elif damage == "unknown_finding_unit":
        data = negative(draft, ctx)
        data["findings"][0]["unit_ids"] = ["foreign"]
    elif damage == "unknown_category":
        data = negative(draft, ctx)
        data["findings"][0]["category"] = "style_preference"
    elif damage == "blank_reason": data["units"][0]["reason"] = "  "
    else: data["request_coverage"] = [request(ctx, draft, disposition="justified_limit", unit_ids=[])]
    with pytest.raises(SchemaViolation):
        if damage in ("rejected_without_finding", "finding_supported_unit", "blank_reason", *CODE_DECIDES):
            admitted(deepcopy(data), args, contract=response_review.ROWS_CONTRACT)  # v7 and its rules
        else:
            review(Model(data), *args)
    if damage in CODE_DECIDES:
        # v8 (forensic review, 18 Oct 2026): code decides what it can - a verdict beside a
        # finding is a rejection, a missing request states its own omission, a finding naming
        # no paragraph concerns the whole answer, a justified limit needs no paragraph.
        reviewed = review(Model(data), *args)
        assert reviewed["accepted"] is (damage == "unsupported_request_limit")
        assert validate(reviewed, *args) == reviewed


CODE_DECIDES = ("positive_with_finding", "missing_without_finding", "finding_no_target", "unsupported_request_limit")


@pytest.mark.parametrize("category", ["grounding", "attribution", "quotation", "omission", "framing", "effect"])
def test_typed_negative_findings_are_bound_without_a_second_answer_or_local_retry(category):
    args = setup()
    ctx, _, _, draft = args
    model = Model(negative(draft, ctx, category=category, sources=[]))
    reviewed = review(model, *args)
    assert not reviewed["accepted"] and len(model.calls) == 1
    assert reviewed["proposal"]["findings"][0]["category"] == category
    assert validate(reviewed, *args) == reviewed


@pytest.mark.parametrize("damage", ["draft_text", "source_text", "current_records", "saved_work",
                                   "execution", "proposal", "accepted", "contract", "extra_field"])
def test_review_receipt_cannot_be_replayed_on_changed_dependencies(damage):
    args = list(setup())
    execution = {"operations": [], "persistence": "not_yet_committed"}
    reviewed = review(Model(positive(args[-1])), *args, execution)
    if damage == "draft_text":
        proposal = deepcopy(args[-1]["proposal"])
        proposal["units"][0]["text"] = "A different reply."
        args[-1] = accept_draft(proposal, args[0], args[2])
    elif damage == "source_text": args[2][args[0]["latest"]["source_id"]]["text"] = "Changed words"
    elif damage == "current_records": args[0]["current_records"] = {"changed": True}
    elif damage == "saved_work": args[0]["saved_work"] = [{"id": "changed"}]
    elif damage == "execution": execution["operations"] = [{"id": "unexpected"}]
    elif damage == "proposal": reviewed["proposal"]["verdict"] = "reject"
    elif damage == "accepted": reviewed["accepted"] = False
    elif damage == "contract": reviewed["contract"] = "future_unknown_version"
    else: reviewed["fresh_seal"] = "not owned"
    with pytest.raises((ValueError, SchemaViolation)): validate(reviewed, *args, execution)


def test_changed_draft_projection_is_rejected_before_review_model_call():
    args = list(setup())
    args[-1]["units"][0]["text"] = "A changed projection."
    model = Model(positive(args[-1]))
    with pytest.raises(ValueError): review(model, *args)
    assert not model.calls


def test_budget_failure_keeps_complete_context_and_avoids_provider_call():
    args = setup()
    model = Model(positive(args[-1]), budget=1)
    with pytest.raises(ContextOverflow): review(model, *args)
    assert not model.calls


def test_incomplete_model_review_cannot_be_admitted_or_salvaged():
    args = setup()
    model = Model(positive(args[-1]), completion=Completion.LENGTH_LIMITED)
    with pytest.raises(ModelError): review(model, *args)
    assert len(model.calls) == 1


def test_negative_effect_verdict_is_wiring_evidence_not_real_model_detection():
    args = list(setup(text="Correct the date."))
    proposal = deepcopy(args[-1]["proposal"])
    proposal["units"][0].update(kind="limitation", text="I have corrected and saved the date.")
    args[-1] = accept_draft(proposal, args[0], args[2])
    reviewed = review(Model(negative(args[-1], args[0])), *args, {"operations": []})
    assert reviewed["accepted"] is False
    # The fixture deliberately rejects this sentence. Only a real-model evaluation
    # can show whether the reviewer reliably detects it or over-rejects safe prose.


def test_gap_scope_rule_reaches_the_review_call():
    # An 11 Oct answer said the held material lacked a lien provision the corpus
    # holds, and review accepted it. This proves only that the rule is delivered;
    # a pinned-model replay measures detection and over-rejection.
    args = setup()
    model = Model(positive(args[-1]))
    review(model, *args)
    system = " ".join(model.calls[0][0].system.split())
    assert "no such source is held nor that no such law exists" in system
    assert "a gap stated as what this research returned is supported" in system


def authority_setup():
    from tests.test_core_response_authorities import Reader
    ctx, research_record, sources, _ = setup(legal=True)
    selected = next(row for row in sources.values() if row["kind"] == "provision")
    draft = accept_draft({"units": [{"kind": "law", "text": "The selected text contains a qualification.",
        "addresses": [{"source_id": ctx["latest"]["source_id"]}],
        "uses": [{"source_id": selected["id"], "source_kind": "provision"}]}]}, ctx, sources)
    args = (ctx, research_record, sources, draft)
    return args, response_authorities.check(*args, provision_reader=Reader(research_record))


def test_fresh_review_requires_authority_evidence_even_when_no_legal_claim_is_made():
    args = setup()
    model = Model(positive(args[-1]))
    with pytest.raises(ValueError, match="requires bound authority"):
        review_checked(model, *args)
    assert model.calls == []


def test_authority_checks_are_separate_compact_model_input_and_full_bound_evidence():
    args, authority = authority_setup()
    execution = {"operations": [], "persistence": "not_yet_committed"}
    model = Model(positive(args[-1]))
    receipt = review_checked(model, *args, execution, authority_evidence=authority)
    payload = json.loads(model.calls[0][0].user)
    assert receipt["contract"] == CONTRACT == "core_response_review_v8"
    assert authority["readbacks"]
    from nm.core_engine.answer_sources import aliases
    from nm.core_engine.response_review import _aliased
    from nm.core_engine.response_review import unit_aliases
    shown = {tag: alias for alias, tag in aliases(args[2]).items()}
    shown.update({tag: alias for alias, tag in unit_aliases(args[3]).items()})
    assert payload["owned_authority_checks"] == {
        "contract": authority["contract"], "units": _aliased(authority["units"], shown)}
    assert not any(tag in json.dumps(payload["owned_authority_checks"]) for tag in shown)
    assert "readbacks" not in payload["owned_authority_checks"]
    assert payload["owned_execution_evidence"] == execution
    assert validate_checked(receipt, *args, execution, authority_evidence=authority) == receipt
    assert len(model.calls) == 1


def test_valid_but_different_authority_snapshot_does_not_reuse_positive_review():
    args, authority = authority_setup()
    receipt = review_checked(Model(positive(args[-1])), *args, authority_evidence=authority)
    unavailable = response_authorities.check(*args)
    assert response_authorities.validate(unavailable, *args) == unavailable
    assert unavailable != authority
    with pytest.raises(ValueError, match="exact draft and evidence"):
        validate_checked(receipt, *args, authority_evidence=unavailable)


@pytest.mark.parametrize("damage", ["contract", "source_binding", "check_status"])
def test_altered_authority_evidence_is_refused_before_review_call(damage):
    args, authority = authority_setup()
    if damage == "contract": authority["contract"] = "future_authority_version"
    elif damage == "source_binding": authority["dependency_digest"] = "unowned"
    else: authority["units"][0]["selected_provisions"][0]["state"] = "unavailable"
    model = Model(positive(args[-1]))
    with pytest.raises(ValueError):
        review_checked(model, *args, authority_evidence=authority)
    assert model.calls == []


def test_saved_v1_review_reconstructs_exact_old_shape_without_fresh_authority(monkeypatch):
    args = setup()
    ctx, research_record, sources, draft = args
    proposal = positive(draft)
    execution = {"operations": [], "persistence": "not_yet_committed"}
    original_dependencies = {"original_context": deepcopy(ctx),
        "research_record": deepcopy(research_record), "sources": deepcopy(sources),
        "draft": deepcopy(draft), "execution": deepcopy(execution)}
    saved = {"contract": "core_response_review_v1", "proposal": proposal, "accepted": True,
        "bound_digest": _digest({"evidence": original_dependencies, "review_proposal": proposal})}
    def no_authority(*args, **kwargs):
        raise AssertionError("Legacy replay must not fetch or invent authority checks")
    monkeypatch.setattr(response_authorities, "check", no_authority)
    monkeypatch.setattr(response_authorities, "validate", no_authority)
    assert LEGACY_CONTRACT == saved["contract"]
    assert validate_checked(saved, *args, execution) == saved
    with pytest.raises(ValueError, match="Legacy review"):
        validate_checked(saved, *args, execution, authority_evidence={"contract": "invented"})


def test_v2_review_does_not_fall_back_to_legacy_when_authority_is_missing():
    args, authority = authority_setup()
    saved = review_checked(Model(positive(args[-1])), *args, authority_evidence=authority)
    with pytest.raises(ValueError, match="requires bound authority"):
        validate_checked(saved, *args)
    saved["contract"] = "future_review_version"
    with pytest.raises(ValueError, match="Unknown or malformed"):
        validate_checked(saved, *args, authority_evidence=authority)


def test_v3_findings_select_legal_passages_by_alias_and_replay():
    from nm.core_engine.answer_sources import aliases
    ctx, record, sources, draft = setup(legal=True)
    alias, tag = next(iter(aliases(sources).items()))
    data = negative(draft, ctx, category="grounding", sources=[{"source_id": alias, "quote": None}])
    receipt = review(Model(data), ctx, record, sources, draft)
    assert receipt["contract"] == CONTRACT and receipt["accepted"] is False
    assert receipt["proposal"]["findings"][0]["sources"] == [{"source_id": alias, "quote": None}]
    assert validate(receipt, ctx, record, sources, draft) == receipt
    exact = negative(draft, ctx, category="grounding", sources=[{"source_id": tag, "quote": None}])
    assert review(Model(exact), ctx, record, sources, draft)["accepted"] is False


def test_v3_refuses_an_unoffered_alias():
    ctx, record, sources, draft = setup(legal=True)
    data = negative(draft, ctx, category="grounding", sources=[{"source_id": "P99", "quote": None}])
    with pytest.raises(SchemaViolation):
        review(Model(data), ctx, record, sources, draft)


def test_saved_v2_review_replays_unchanged_with_owned_tags():
    from nm.core_engine.answer_sources import aliases
    from nm.core_engine.response_review import AUTHORITY_CONTRACT, _accept, _dependencies
    ctx, record, sources, draft = setup(legal=True)
    authority = response_authorities.check(ctx, record, sources, draft)
    alias, tag = next(iter(aliases(sources).items()))
    dependencies = _dependencies(ctx, record, sources, draft, None, authority_evidence=authority,
                                 contract=AUTHORITY_CONTRACT)
    saved = _accept(negative(draft, ctx, category="grounding", sources=[{"source_id": tag, "quote": None}]),
                    dependencies, contract=AUTHORITY_CONTRACT)
    assert saved["contract"] == "core_response_review_v2"
    assert validate(saved, ctx, record, sources, draft) == saved
    with pytest.raises(SchemaViolation):
        _accept(negative(draft, ctx, category="grounding", sources=[{"source_id": alias, "quote": None}]),
                dependencies, contract=AUTHORITY_CONTRACT)


def restriction_review(draft, ctx, disposition, unit_ids):
    data = positive(draft, requests=[request(ctx, draft, disposition=disposition, unit_ids=unit_ids,
        reason="The reply honours the restriction by not doing the restricted work.")])
    return data


def test_v4_admits_a_restriction_respected_by_absence_without_reply_units():
    ctx, record, sources, draft = setup()
    receipt = review(Model(restriction_review(draft, ctx, "respected", [])), ctx, record, sources, draft)
    assert receipt["contract"] == CONTRACT == "core_response_review_v8" and receipt["accepted"] is True
    assert validate(receipt, ctx, record, sources, draft) == receipt


def test_addressed_still_needs_reply_units_and_earlier_versions_have_no_respected():
    from nm.core_engine.response_review import ALIAS_CONTRACT, _accept, _dependencies
    ctx, record, sources, draft = setup()
    with pytest.raises(SchemaViolation, match="identify reply units"):  # up to v7
        admitted(restriction_review(draft, ctx, "addressed", []), (ctx, record, sources, draft),
                 contract=response_review.ROWS_CONTRACT)
    # v8: which paragraphs answer a request is the review's own accounting (18 Oct 2026).
    assert review(Model(restriction_review(draft, ctx, "addressed", [])), ctx, record, sources, draft)["accepted"]
    authority = response_authorities.check(ctx, record, sources, draft)
    dependencies = _dependencies(ctx, record, sources, draft, None, authority_evidence=authority,
                                 contract=ALIAS_CONTRACT)
    with pytest.raises(SchemaViolation):
        _accept(restriction_review(draft, ctx, "respected", []), dependencies, contract=ALIAS_CONTRACT)


def test_the_review_checks_a_time_limits_legal_analysis_and_leaves_counting_to_code():
    # 17 Oct 2026: the same split as the writer's, so the two never ask for opposite things.
    from nm.core_engine.response_review import SYSTEM
    words = " ".join(SYSTEM.split())
    assert "Counting is code's: the reply gives no last day or counted date of its own." in words
    assert "is legal analysis like any other: check it against the held provision and the facts" in words


def test_a_missing_request_without_its_finding_is_named_for_the_correction():
    """The tenth live run (18 Oct 2026): the review split an answered request into results
    it called missing, and raised omissions naming the paragraphs they belonged in without
    selecting the request's words, so it was refused twice and the answer withheld. A
    missing request naming no paragraph now states its own omission; one naming paragraphs
    no finding rejects is refused by name, and the review is told what missing is for."""
    args = setup(text="Summarise the account. Identify what remains unknown.", count=2)
    ctx, _, _, draft = args
    identity = ctx["latest"]["source_id"]
    omitted = {"source_id": identity, "quote": "Identify what remains unknown."}
    data = positive(draft, requests=[request(ctx, draft, request={"source_id": identity, "quote": "Summarise the account."}),
                                     request(ctx, draft, request=omitted, disposition="missing",
                                             unit_ids=[draft["units"][1]["id"]])])
    data.update(verdict="reject", findings=[{"category": "omission", "unit_ids": [draft["units"][0]["id"]],
        "sources": [], "mismatch": "The reply leaves the unknowns out of the summary."}])
    with pytest.raises(SchemaViolation, match="The missing request “Identify what remains unknown.” needs a finding"):
        review(Model(data), *args)
    words = " ".join(response_review.SYSTEM.split())
    assert "Missing is for a requested result the reply does not answer at all" in words
    assert "the facts they give with it are judged in how the reply uses them, not listed as requests" in words


def test_a_review_reference_is_placed_whatever_its_case_and_an_id_given_twice_names_one_unit():
    """The tenth live run (18 Oct 2026): the review quoted the advocate's "Our" as "our"
    and the answer was withheld. Code places the reference and keeps the advocate's words."""
    args = setup(text="Summarise the account. Identify what remains unknown.")
    ctx, _, sources, draft = args
    identity = ctx["latest"]["source_id"]
    slipped = request(ctx, draft, request={"source_id": identity, "quote": "summarise the account."})
    data = positive(draft, requests=[slipped])
    data.update(verdict="reject", findings=[{"category": "grounding", "unit_ids": [draft["units"][0]["id"]] * 2,
        "sources": [{"source_id": identity, "quote": "IDENTIFY what remains unknown."}],
        "mismatch": "The unit states what the advocate did not say."}])
    reviewed = review(Model(data), *args)
    assert not reviewed["accepted"] and reviewed["proposal"]["findings"][0]["unit_ids"] == [draft["units"][0]["id"]]
    assert validate(reviewed, *args) == reviewed


def test_a_time_limit_checklist_item_or_dispute_given_as_a_source_is_no_source():
    # Forensic review, 18 Oct 2026: as with U3 and C8 before, the review is shown these labels;
    # given among a finding's sources they are set aside, not taken as unknown sources.
    args = setup()
    ctx, _, _, draft = args
    data = negative(draft, ctx, sources=[ref(ctx["latest"]), {"source_id": "T1", "quote": None},
                                         {"source_id": "K2", "quote": None}, {"source_id": "D1", "quote": None}])
    reviewed = review(Model(data), *args)
    assert not reviewed["accepted"] and reviewed["proposal"]["findings"][0]["sources"] == [ref(ctx["latest"])]
    assert validate(reviewed, *args) == reviewed
