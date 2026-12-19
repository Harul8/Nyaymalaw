"""S19 independent schedule, coded alerts and original event clocks, on both disposable stores."""
from contextlib import closing
from datetime import datetime, timedelta
from hashlib import sha256
import json

import pytest

from nm import records
from nm.records.book import Book
from nm.records.journal import Journal, deadline
from nm.records.operations import PROBE_SECONDS, REPEAT_SECONDS
from nm.records.shape import NAME, PREVIOUS_SHAPE, SHAPE, upgrade
from nm.shared import clock, identifiers
from nm.shared.database import Database, create
from nm.shared.failures import Failure

LEAP = datetime(2024, 2, 29, 9, 0, tzinfo=clock.INDIA)
CUTOFF = LEAP.replace(year=2025, day=28)
RECEIPT = sha256(b"invented verified checkpoint receipt").hexdigest()
PRIVATE = "Confidential-invented-marker-S19"


@pytest.fixture
def operating(folder, monkeypatch):
    with closing(Book.in_folder("worker", folder.path)) as book:
        monkeypatch.setattr(records, "_book", book)
        yield book


def test_it19_omitted_entire_checkpoint_is_detected_without_mutating_the_public_probe(operating, capsys):
    book, op = operating, operating.operations
    due = LEAP + timedelta(hours=1)
    due_at = clock.written(due)
    original_deadline = due + timedelta(hours=4)
    with clock.set_to(LEAP):
        op.configure_checkpoint(due)
        assert op.observe().working
    with clock.set_to(original_deadline - timedelta(seconds=1)):
        assert op.observe().working
        book._database.write(lambda db: db.execute("DELETE FROM scheduled_work"))
    calls = []

    def unavailable(batch):
        calls.append(batch)
        raise RuntimeError(PRIVATE)

    with clock.set_to(original_deadline):
        op.configure_checkpoint(due)  # Idempotent configuration may not reset its anchor.
        assert not records.healthy()
        with book._database.reading() as db:
            assert db.execute("SELECT count(*) FROM scheduled_work").fetchone()[0] == 0
        missed = op.status().incidents[0]
        assert (missed.job, missed.due, missed.deadline, missed.detected) == (
            "checkpoint", due_at, clock.written(original_deadline), None)
        observed = op.observe(unavailable)
        assert not observed.working and observed.incidents[0].alert == "failed"
        assert len(calls) == 1 and calls[0][0].due == due_at
        assert not op.observe(unavailable).working and len(calls) == 1
        with pytest.raises(Failure, match="handover.refused"):
            op.complete("checkpoint", due_at, RECEIPT)  # No invented success without starting work.
        op.start("checkpoint", due_at)
        op.complete("checkpoint", due_at, RECEIPT)
        op.complete("checkpoint", due_at, RECEIPT)
        with pytest.raises(Failure, match="handover.refused"):
            op.complete("checkpoint", due_at, "f" * 64)
        assert records.healthy()
        recovered = op.status().incidents[0]
        assert recovered.finished == clock.written(original_deadline) and recovered.deadline == missed.deadline
        assert recovered.alert == "failed" and recovered.detected == clock.written(original_deadline)
        with book._database.reading() as db:
            assert db.execute("SELECT count(*) FROM scheduled_work WHERE receipt=?", (RECEIPT,)).fetchone()[0] == 1
            assert PRIVATE not in repr([tuple(row) for row in db.execute("SELECT * FROM event")])
            assert db.execute("SELECT count(*) FROM outgoing").fetchone()[0] == 0
    assert PRIVATE not in capsys.readouterr().err


def test_it19_stalled_worker_and_started_but_never_finished_are_independent(operating):
    op = operating.operations
    due = LEAP + timedelta(hours=1)
    due_at = clock.written(due)
    with clock.set_to(LEAP):
        op.configure_checkpoint(due)
        assert op.observe().working
    with clock.set_to(LEAP + timedelta(seconds=PROBE_SECONDS)):
        assert not op.status().working and not op.status().incidents
        assert op.observe().working
    with clock.set_to(due):
        op.start("checkpoint", due_at)
        assert op.observe().working
    called = []
    end = due + timedelta(hours=4)
    with clock.set_to(end):
        assert not op.observe(lambda batch: called.append(batch) or True).working
        assert len(called) == 1 and called[0][0].began == due_at
    with clock.set_to(end + timedelta(seconds=REPEAT_SECONDS - 1)):
        op.observe(lambda batch: called.append(batch) or True)
        assert len(called) == 1
    with clock.set_to(end + timedelta(seconds=REPEAT_SECONDS)):
        op.observe(lambda batch: called.append(batch) or True)
        assert len(called) == 2 and called[1][0].due == due_at


def test_ft19_each_original_event_survives_its_own_year_and_plain_transfers_keep_their_outcomes(operating, monkeypatch):
    book, op = operating, operating.operations
    turn = identifiers.new("turn")
    with clock.set_to(LEAP):
        first = identifiers.new("event")
        book.event(event=first, edge="start", belongs_to=turn, step="run", part="worker")
        failed = identifiers.new("event")
        with monkeypatch.context() as outage:
            def busy(*args):
                raise Failure("store.busy")
            outage.setattr(book._database, "write", busy)
            book.event(event=failed, edge="end", belongs_to=turn, step="H19 search",
                       part="authority sources", outcome="failed", code="library.unavailable")
        journal = Journal(book._emergency)
        journal.read(LEAP)
        witness = next(row for row in journal.rows if row["event"] == failed)
        assert witness["at"] == clock.written(LEAP) and deadline(witness["at"]) == clock.written(CUTOFF)
        assert op.inspect_turn(turn)["records_pending"]
        # This is reconciliation of the same original failure, not a new occurrence.
        book.event(event=failed, edge="end", belongs_to=turn, step="H19 search",
                   part="authority sources", outcome="failed", code="library.unavailable")
        assert not book._emergency.exists()
        for outcome, size, code in (("done", 8, None), ("failed", 8, "gateway.provider_temporary"),
                                    ("refused", 0, "gateway.not_allowed")):
            book.outgoing(belongs_to=turn, step="run", processor="test-service", material="a search query",
                          size=size, outcome=outcome, code=code)
    later = LEAP + timedelta(days=1)
    with clock.set_to(later):
        event = identifiers.new("event")
        book.event(event=event, edge="end", belongs_to=turn, step="H19 search", part="authority sources",
                   outcome="failed", code="library.unavailable")
    with clock.set_to(CUTOFF - timedelta(microseconds=1)):
        found = op.inspect_turn(turn)
        assert {row["event"] for row in found["events"]} == {first, failed, event}
        assert {row["state"] for row in found["transfers"]} == {"observed", "possible", "prevented"}
        assert next(row for row in found["events"] if row["event"] == failed)["at"] == witness["at"]
        assert found["known_subtotal"] == 0 and "Earlier activity may have expired" in found["window"]
        assert not op.expiry_due()
    with clock.set_to(CUTOFF):
        found = op.inspect_turn(turn)  # Cutoff is enforced even before the cleanup job.
        assert [row["event"] for row in found["events"]] == [event] and not found["transfers"]
        assert op.expiry_due()
        result = op.expire()
        assert result["transfers"] == 3 and result["events"] >= 2 and result["linked_expired_attempts"] == 0
        assert op.expire() == {"events": 0, "transfers": 0, "scheduled": 0, "linked_expired_attempts": 0, "unresolved_expired_attempts": 0}
        with book._database.reading() as db:
            assert db.execute("SELECT count(*) FROM event WHERE event IN (?,?)", (first, failed)).fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM outgoing WHERE belongs_to=?", (turn,)).fetchone()[0] == 0
        assert found == op.inspect_turn(turn)


def test_records_schema_conversion_leaves_original_clocks_and_occurrences(tmp_path):
    create(tmp_path / NAME, PREVIOUS_SHAPE)
    with clock.set_to(LEAP):
        with closing(Book("worker", Database(tmp_path / NAME, PREVIOUS_SHAPE), tmp_path / "emergency.jsonl")) as old:
            turn = identifiers.new("turn")
            identity = identifiers.new("event")
            old.event(event=identity, edge="end", belongs_to=turn, step="run", part="worker", outcome="done")
        assert upgrade(tmp_path) and not upgrade(tmp_path)
        with closing(Database(tmp_path / NAME, SHAPE)) as converted:
            with converted.reading() as db:
                assert tuple(db.execute("SELECT event,at FROM event").fetchone()) == (identity, clock.written(LEAP))
                assert db.execute("SELECT count(*) FROM schedule").fetchone()[0] == 0


def test_h36_h74_projection_keeps_original_clocks_and_refuses_private_fields(operating):
    from nm.records.cards import H74

    op = operating.operations
    inspect = H74.uses("inspect", records.operational_snapshot)
    due = LEAP + timedelta(hours=1)
    with clock.set_to(LEAP):
        op.configure_checkpoint(due)
        assert inspect()["health"]["worker"] == "missing"
        op.observe()
        health = inspect()["health"]
        assert health["worker"] == "current" and health["worker_at"] == clock.written(LEAP)
        from nm.shared.rehearsal import release
        assert health["worker_build"] == release()
        # A recent probe from an earlier admitted build must not certify this running build.
        retired = "0.1.0+" + "0" * 16
        op._db().write(lambda db: db.execute("UPDATE worker_probe SET build=? WHERE worker='worker'", (retired,)))
        mismatch = inspect()["health"]
        assert mismatch["worker"] == "build_mismatch" and mismatch["worker_build"] == retired
        assert not mismatch["working"] and not records.healthy()
        assert op.observe().working
    with clock.set_to(due + timedelta(hours=4)):
        view = inspect()
        assert view["health"]["worker"] == "stale"
        assert not view["health"]["working"]
        assert view["incidents"] == [{"job": "checkpoint", "due": clock.written(due),
                                     "deadline": clock.written(due + timedelta(hours=4)),
                                     "reason": "store.backup_failed", "began": None, "finished": None,
                                     "detected": None, "alert": "pending"}]
        private = view | {"incidents": [view["incidents"][0] | {"words": PRIVATE}]}
        with pytest.raises(Failure, match="handover.refused"):
            H74.provides("inspect", lambda: private)()



def test_unprojected_expired_cost_purges_detail_and_records_coded_gap_atomically(operating, tmp_path):
    from nm.gateway import Gateway
    from nm.gateway.evaluation import Evaluation, Setting
    from nm.records.evaluation import EvaluationLedger
    from tests.gateway.test_s5_evaluation import AdapterA, _call, approve

    ledger = EvaluationLedger(operating)
    db = operating._database
    adapter = AdapterA(db)
    trial = identifiers.new("job")
    owner = "b" * 64
    scope = dict(account=identifiers.new("user"), matter=identifiers.new("matter"), turn=identifiers.new("turn"))
    setting = Setting.for_call(adapter.spec, _call(scope), price="offline-a-price1", evidence="c" * 64, maximum=20, total=40)
    evaluation = Evaluation(trial=trial, owner_proof=owner, maximum=40, ledger=ledger,
                            adapters={adapter.spec.adapter: adapter}, settings=(setting,))
    gateway = Gateway(tmp_path, evaluation=evaluation)
    with clock.set_to(LEAP):
        approve(evaluation, owner, setting)
        assert gateway.call_model(**_call(scope))["cost"] == 12
        first, = adapter.started
    with clock.set_to(LEAP + timedelta(days=1)):
        assert gateway.call_model(**_call(scope, n=2))["cost"] == 12
        second = adapter.started[-1]
    with clock.set_to(CUTOFF):
        records.watch()
        assert not records.healthy()
        with db.reading() as read:
            assert read.execute("SELECT 1 FROM outgoing WHERE number=?", (first,)).fetchone() is None
            assert read.execute("SELECT 1 FROM evaluation_attempt WHERE id=?", (first,)).fetchone() is None
            assert read.execute("SELECT 1 FROM evaluation_charge WHERE attempt=?", (first,)).fetchone() is None
            assert tuple(read.execute("SELECT exposure,unresolved FROM evaluation_retired WHERE trial=?", (trial,)).fetchone()) == (12, 1)
            rows = read.execute("SELECT account,matter,belongs_to,code,error FROM event WHERE error='ExpiredUnreconciledCost'").fetchall()
            assert len(rows) == 1 and tuple(rows[0]) == (None, None, operating.run, "records.balance_differs", "ExpiredUnreconciledCost")
        view = operating.operations.inspect_turn(scope["turn"])
        assert [row["id"] for row in view["expenses"]] == [second]
        assert view["known_subtotal"] == 12 and view["records_pending"]
        records.watch()
        with db.reading() as read:
            assert read.execute("SELECT count(*) FROM event WHERE error='ExpiredUnreconciledCost'").fetchone()[0] == 1
