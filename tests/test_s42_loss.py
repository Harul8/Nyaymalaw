"""S42 feasibility only. H73 is simulated. Missing evidence after loss is a required negative result."""
from contextlib import closing
from datetime import datetime, timedelta
import json
import sqlite3

import pytest

from nm import installation
from nm.records.book import Book
from nm.records.journal import Journal, deadline
from nm.shared import clock, identifiers
from nm.shared.failures import Failure

C = datetime(2024, 2, 29, 8, tzinfo=clock.INDIA)
EVENT = C + timedelta(hours=1)
EXPIRY = datetime(2025, 2, 28, 9, tzinfo=clock.INDIA)
ATTEMPTS = {"confirmed": ("done", None), "uncertain": ("failed", "gateway.provider_temporary"),
            "prevented": ("refused", "gateway.not_allowed")}


def _lost_primary():
    raise Failure("store.write_failed")


def _timeline(rows, now):
    return {r["id"]: r for r in rows if r.get("at") and r["at"] <= clock.written(now) < deadline(r["at"])}


def _gap(expected, available):
    return {identity for identity, row in expected.items() if available.get(identity) != row}


@pytest.mark.parametrize("read", ["primary", "emergency", "none"])
@pytest.mark.parametrize("transfer", ["confirmed", "uncertain", "prevented", "none"])
def test_r3_local_only_loss(tmp_path, monkeypatch, read, transfer):
    """The comparison oracle survives. The restore gets the old cutoff and simulated receipts only."""
    live, package = tmp_path / "former", tmp_path / "cutoff.db"
    installation.make_store(live)
    turn = identifiers.new("turn")
    with clock.set_to(C):
        original = identifiers.new("event")
    with clock.set_to(EVENT):
        failed = identifiers.new("event")
    stamp = clock.written(EVENT)
    expected = []
    if read != "none":
        expected.append(dict(id=failed, category="H34", at=stamp, turn=turn, outcome="failed",
                             reason="library.unavailable", destination=None))
    if transfer != "none":
        expected.append(dict(id=identifiers.new("request"), category="H35", at=stamp, turn=turn, outcome=transfer,
                             reason=ATTEMPTS[transfer][1], destination="test-service"))
    with closing(Book.in_folder("worker", live)) as book:
        with clock.set_to(C):
            book.event(event=original, edge="start", belongs_to=turn, step="run", part="worker")
        with closing(sqlite3.connect(live / "records.db")) as db, closing(sqlite3.connect(package)) as cut:
            db.backup(cut)
        with clock.set_to(EVENT):
            if read != "none":
                with monkeypatch.context() as outage:
                    if read == "emergency":
                        outage.setattr(book._database, "writing", _lost_primary)
                    book.event(event=failed, edge="end", belongs_to=turn, part="worker", step="H19 search",
                               outcome="failed", code="library.unavailable")
                if read == "emergency":
                    items = (live / "records-emergency-worker.jsonl").read_text().splitlines()
                    assert json.loads(items[-1])["row"]["event"] == failed
            if transfer != "none":
                outcome, code = ATTEMPTS[transfer]
                # H35 records a synthetic result. The gateway is never called.
                book.outgoing(belongs_to=turn, step="run", processor="test-service", material="a search query",
                              size=0 if transfer == "prevented" else 8, outcome=outcome, code=code,
                              their_number=expected[-1]["id"])
    # Independent observer reads what was actually recorded before simulated loss.
    observed = []
    with closing(sqlite3.connect((live / "records.db").as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        journal = Journal(live / "records-emergency-worker.jsonl")
        journal.read(EVENT)
        rows = [*db.execute("SELECT * FROM event WHERE edge='end'"), *journal.rows]
        for item in rows:
            if item["belongs_to"] == turn:
                observed.append(dict(id=item["event"], category="H34", at=item["at"], turn=item["belongs_to"],
                                     outcome=item["outcome"], reason=item["code"], destination=None))
        for item in db.execute("SELECT * FROM outgoing"):
            status = {"done": "confirmed", "failed": "uncertain", "refused": "prevented"}[item["outcome"]]
            assert (item["size"] == 0) == (status == "prevented")
            observed.append(dict(id=item["their_number"], category="H35", at=item["at"], turn=item["belongs_to"],
                                 outcome=status, reason=item["code"], destination=item["processor"]))
    assert observed == expected
    # Host loss: former DB, WAL, journal, keys and app memory are excluded from all following queries.
    with closing(sqlite3.connect(package.as_uri() + "?mode=ro", uri=True)) as restored:
        assert restored.execute("SELECT event, belongs_to FROM event").fetchall() == [(original, turn)]
        assert restored.execute("SELECT count(*) FROM outgoing").fetchone() == (0,)
    oracle = {row["id"]: row for row in expected}
    assert _gap(oracle, {}) == set(oracle)
    assert _gap(oracle, {turn: {"cost": 0}}) == set(oracle)
    # Sensitivity controls only. A later destination receipt can never fill a missing read.
    attempts = [row.copy() for row in observed if row["category"] == "H35"]
    assert _gap(oracle, _timeline(attempts, EVENT)) == ({failed} if read != "none" else set())
    if transfer == "uncertain":
        wrong = _timeline(observed, EVENT)
        wrong[attempts[0]["id"]] = dict(attempts[0], outcome="confirmed")
        assert _gap(oracle, wrong) == {attempts[0]["id"]}
    if expected:
        before = EXPIRY - timedelta(microseconds=1)
        assert not _gap(oracle, _timeline(observed, before))
        assert _timeline(observed, EXPIRY) == _timeline(observed, EXPIRY + timedelta(seconds=1)) == {}
        print("missing after loss", len(oracle), "illustrative compact bytes",
              [len(json.dumps(row, separators=(",", ":")).encode()) for row in expected])


# Test-only state model. The package contains a running work unit with a prior issued note and linked chronology.
BASE = dict(revision=1, generation=4, stopped=False, debit=7, elapsed=11, trial=False,
            password=1, present=True, active=True, issues=1, declaration=1)
CHANGES = {
    "stop": {"generation": 5, "stopped": True},
    "correction": {"revision": 2},
    "deletion": {"present": False},
    "trial": {"trial": True},
    "password": {"password": 2},
    "closure": {"active": False, "present": False},
    "possible delivery": {"issues": 2, "delivery": "possible"},
    "confirmed delivery": {"issues": 2, "delivery": "confirmed"},
    "new declaration download": {"issues": 2, "declaration": 2, "delivery": "possible"},
    "new parent": {"post_cutoff_parent": True},
    "unacknowledged cost": {"debit": 9},
}


def _recover(snapshot, current, *, certain, authority=True, entitled=True):
    if not certain or current is None or not authority or not entitled:
        return "hold", snapshot.copy()
    state = snapshot | current
    if not state["active"] or not state["present"]:
        return "deny", state
    if state["stopped"]:
        return "explicit Continue", state
    if state["revision"] > snapshot["revision"]:
        return "warn and resupply", state
    if state.get("post_cutoff_parent") or state.get("delivery") == "possible":
        return "reconcile", state
    return "verified", state


@pytest.mark.parametrize("operation", CHANGES)
@pytest.mark.parametrize("loss", ["before local", "after local", "before protected", "lost protected reply", "after acknowledgement"])
def test_r3_interruption_positions(operation, loss):
    # A local-only acknowledgement is not a protected success. The old package alone cannot establish absence.
    effect = CHANGES[operation]
    local = BASE.copy()
    protected = {}
    if loss != "before local":
        local.update(effect)
    if loss in ("lost protected reply", "after acknowledgement"):
        protected[operation] = {key: value for key, value in local.items() if BASE.get(key) != value}
    del local
    # A missing reply is reconciled by operation identity, never by applying a second trial or debit.
    reply = protected.get(operation) if loss == "after acknowledgement" else None
    if reply is None:
        reply = protected.get(operation)
    action, recovered = _recover(BASE, reply, certain=reply is not None)
    if not reply:
        assert action == "hold"
        return
    assert recovered == BASE | effect
    assert _recover(BASE, protected[operation], certain=True) == (action, recovered)
    if operation in ("deletion", "closure"):
        assert action == "deny"
    elif operation == "correction":
        assert action == "warn and resupply" and recovered["revision"] == 2
    elif operation == "stop":
        assert action == "explicit Continue" and recovered["generation"] != BASE["generation"]
    elif operation in ("new parent", "possible delivery", "new declaration download"):
        assert action == "reconcile"
    else:
        assert action == "verified"


def test_r3_stop_resume_and_ordinary_crash():
    def resume(state, lease, generation, *, explicit=False):
        if lease != 2 or generation != state["generation"] or state.get("resumed"):
            return False
        if state["stopped"] and not explicit:
            return False
        state.update(stopped=False, resumed=True)
        return True

    action, state = _recover(BASE, CHANGES["stop"], certain=True)
    assert action == "explicit Continue"
    assert not resume(state, 1, 5) and not resume(state, 2, 5) and not resume(state, 2, 4, explicit=True)
    assert resume(state, 2, 5, explicit=True) and not resume(state, 2, 5, explicit=True)
    assert _recover(BASE, BASE, certain=False)[0] == "hold"
    assert _recover(BASE, BASE, certain=True, authority=False)[0] == "hold"
    assert _recover(BASE, BASE, certain=True, entitled=False)[0] == "hold"
    action, state = _recover(BASE, BASE, certain=True)
    assert action == "verified" and resume(state, 2, 4) and not resume(state, 2, 4)
    assert state["elapsed"] == 11 and state["debit"] == 7


def test_r3_correction_after_second_restore():
    originals = {1: "The hearing is on 5 April."}
    dependencies = {"hearing note": 1, "chronology": 1}
    for _ in range(2):
        action, state = _recover(BASE, CHANGES["correction"], certain=True)
        assert action == "warn and resupply" and state["revision"] not in originals
        assert {k for k, v in dependencies.items() if v != state["revision"]} == {"hearing note", "chronology"}
    originals[2] = "Correction. The hearing is on 7 April."
    dependencies.update({"hearing note": 2, "chronology": 2})
    assert originals[1] != originals[2] and all(r == state["revision"] for r in dependencies.values())
    # Post-restore fault invalidates both previously checked items.
    action, state = _recover(state, {"revision": 3}, certain=True)
    assert action == "warn and resupply" and all(r != state["revision"] for r in dependencies.values())
