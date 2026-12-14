import pytest

from development_environment.developer_tooling.advocate_eval import compare_latency, grade_quality

pytestmark = pytest.mark.class_a


def test_quality_counts_false_acceptance_rejection_and_absent_evidence_separately():
    oracle = [{"id": key, "criterion": "source attribution", "expected": verdict, "basis": f"Independent label {key}"}
              for key, verdict in [("a", "withhold"), ("b", "release"), ("c", "release"), ("d", "withhold")]]
    observed = [{"id": key, "observed": decision, "evidence": f"Browser receipt {key}"}
                for key, decision in [("a", "release"), ("b", "withhold"), ("d", "withhold")]]
    report = grade_quality(oracle, observed)
    assert report["by_criterion"] == {"source attribution": {
        "false_acceptance": 1, "false_rejection": 1, "unobserved": 1, "correct_withhold": 1,
    }}
    assert report["cases"][2]["evidence"] is None
    with pytest.raises(ValueError, match="belong"):
        grade_quality(oracle, [{"id": "outside", "observed": "release", "evidence": "Unlabelled receipt"}])


def receipt(**changes):
    return {"fixture_sha256": "d" * 64, "commit": "a" * 40, "model": "pinned model", "effort": "medium",
            "scope": "through confirmation", "first_useful_checkpoint": "checked proposal", "read_back_seconds": 50.0,
            "first_useful_seconds": 100.0, "total_seconds": 102.0, "model_calls": 20, "input_tokens": 2500,
            "output_tokens": 500, "cost_micro_usd": 10000, **changes}


def test_latency_compares_matching_but_independently_measured_checkpoints():
    after = receipt(commit="b" * 40, read_back_seconds=20.0, first_useful_seconds=90.0, total_seconds=92.0,
                    model_calls=14, cost_micro_usd=8000)
    report = compare_latency(receipt(), after)
    assert report["measurements"]["read_back_seconds"] == {"before": 50.0, "after": 20.0, "change": -30.0}
    assert report["measurements"]["total_seconds"]["change"] == -10.0
    assert report["measurements"]["cost_micro_usd"]["change"] == -2000


@pytest.mark.parametrize("changed", [{"fixture_sha256": "c" * 64}, {"effort": "high"}, {"scope": "full matter"},
                                      {"first_useful_checkpoint": "first draft"}, {"model": "another pinned model"}])
def test_latency_rejects_incomparable_runs(changed):
    with pytest.raises(ValueError, match="incomparable"):
        compare_latency(receipt(), receipt(commit="b" * 40, **changed))


def test_latency_requires_ordered_checkpoints_and_counts():
    with pytest.raises(ValueError, match="checkpoints"):
        compare_latency(receipt(), receipt(commit="b" * 40, total_seconds=55.0))
    with pytest.raises(ValueError, match="integer counts"):
        compare_latency(receipt(), receipt(commit="b" * 40, model_calls=True))
