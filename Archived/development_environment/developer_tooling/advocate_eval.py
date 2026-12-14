"""Compare advocate latency receipts or grade independently labelled acceptance cases.

Run with the quality subcommand followed by an oracle and an observed-results file.
The oracle is an array of objects with id, criterion, expected and basis. Results
give id, observed and evidence. Decisions are release or withhold. Omit a result
when there is no evidence that the application made the decision.

Run with the latency subcommand followed by before and after receipts. Each receipt
identifies the exact fixture, source commit, model, effort and scope, and reports
elapsed checkpoints and provider usage for that scope.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

DECISIONS = ("release", "withhold")
MATCHED = ("fixture_sha256", "model", "effort", "scope", "first_useful_checkpoint")
TIMES = ("read_back_seconds", "first_useful_seconds", "total_seconds")
USAGE = ("model_calls", "input_tokens", "output_tokens", "cost_micro_usd")


def _index(rows, fields):
    if not isinstance(rows, list):
        raise ValueError("Quality cases must be an array.")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or any(not isinstance(row.get(name), str) or not row[name].strip() for name in fields):
            raise ValueError("Each quality case needs a stable ID and nonempty evidence fields.")
        identity = row["id"]
        if identity in result:
            raise ValueError(f"Duplicate quality case {identity!r}.")
        result[identity] = row
    return result


def grade_quality(oracle, observed):
    """Keep false acceptance, false rejection and absent evidence distinct."""
    expected = _index(oracle, ("id", "criterion", "expected", "basis"))
    actual = _index(observed, ("id", "observed", "evidence"))
    if not expected or actual.keys() - expected.keys():
        raise ValueError("Observed cases must belong to the independent oracle.")
    grades, counts = [], {}
    for identity, case in expected.items():
        found = actual.get(identity)
        label = found["observed"] if found else None
        if case["expected"] not in DECISIONS or found and label not in DECISIONS:
            raise ValueError(f"Unknown decision in quality case {identity!r}.")
        if found is None:
            result = "unobserved"
        elif label == case["expected"]:
            result = "correct_release" if label == "release" else "correct_withhold"
        else:
            result = "false_acceptance" if label == "release" else "false_rejection"
        criterion = counts.setdefault(case["criterion"], {})
        criterion[result] = criterion.get(result, 0) + 1
        grades.append({**case, "observed": label, "result": result,
                       "evidence": found["evidence"] if found is not None else None})
    return {"by_criterion": counts, "cases": grades}


def _latency_receipt(receipt):
    if not isinstance(receipt, dict):
        raise ValueError("A latency receipt must be an object.")
    for key in (*MATCHED, "commit"):
        value = receipt.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Missing matched-run field {key!r}.")
    if not re.fullmatch(r"[a-f0-9]{64}", receipt["fixture_sha256"]):
        raise ValueError("The fixture needs a SHA-256 of its complete inputs and actions.")
    if not re.fullmatch(r"[a-f0-9]{40}", receipt["commit"]):
        raise ValueError("The source commit needs its full Git identifier.")
    values = [receipt.get(key) for key in TIMES]
    if (any(type(value) not in (int, float) or not math.isfinite(value) or value < 0 for value in values)
            or values != sorted(values) or values[-1] == 0):
        raise ValueError("Elapsed checkpoints must be finite and ordered in a completed run.")
    if any(type(receipt.get(key)) is not int or receipt[key] < 0 for key in USAGE):
        raise ValueError("Provider usage must be measured as nonnegative integer counts.")
    return receipt


def compare_latency(before, after):
    """Calculate observed differences only for compatible, completed runs."""
    a, b = _latency_receipt(before), _latency_receipt(after)
    differing = [name for name in MATCHED if a[name] != b[name]]
    if differing:
        raise ValueError(f"Runs are incomparable because these fields differ: {', '.join(differing)}.")
    if a["commit"] == b["commit"]:
        raise ValueError("A before-and-after comparison needs two source revisions.")
    return {**{name: a[name] for name in MATCHED}, "before_commit": a["commit"], "after_commit": b["commit"],
            "measurements": {
                key: {"before": a[key], "after": b[key],
                      "change": round(b[key] - a[key], 3) if key in TIMES else b[key] - a[key]}
                for key in (*TIMES, *USAGE)}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", choices=("quality", "latency"))
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args(argv)
    report = grade_quality if args.report == "quality" else compare_latency
    try:
        first, second = (json.loads(path.read_text(encoding="utf-8")) for path in (args.first, args.second))
        result = report(first, second)
    except (OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
