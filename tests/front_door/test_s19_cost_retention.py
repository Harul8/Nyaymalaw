"""S19 original-cost retention and H72 crash recovery, invented receipts only."""
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from nm.front_door.allowance_cards import H72
from nm.gateway import Gateway
from nm.gateway.evaluation import Evaluation, Setting
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from tests.front_door.test_s26_independent import case, _enter, _register, _request
from tests.gateway.test_s5_evaluation import _call, approve, exercise


def _totals(ledger, account):
    with ledger._database.reading() as db:
        return ledger._expense_totals(db, account)


def test_original_expiry_compacts_exact_final_and_unresolved_aggregate(case):
    access, _, _ = case
    ledger = access.allowance
    initial = datetime(2024, 2, 29, 9, 0, tzinfo=clock.INDIA)
    cutoff = initial.replace(year=2025, day=28)
    with clock.set_to(initial):
        account = _enter(access, "cost-retention", "cost-retention@example.test")
        assert _register(access, account, _request())["standing"]["state"] == "active"
        before = ledger.balance(account)
        common = {"account": account, "revision": 1, "at": clock.written(initial)}
        final = dict(common, attempt=identifiers.new("sending"), amount=17, finality="final", fingerprint="a" * 64)
        pending = dict(common, attempt=identifiers.new("sending"), amount=0, finality="pending", fingerprint="b" * 64)
        assert ledger.apply_actual(**final)["applied"] == final
        assert ledger.apply_actual(**pending)["applied"] == pending
        correction = final | {"amount": 8, "revision": 2, "fingerprint": "c" * 64}
        assert ledger.apply_actual(**correction)["applied"] == correction
        assert ledger.apply_actual(**correction)["state"] == "unchanged"
        assert _totals(ledger, account) == {"known": 8, "pending": 1, "disputed": 0}
    with clock.set_to(cutoff - timedelta(microseconds=1)):
        assert ledger.retire_actual() == 0
        assert ledger.apply_actual(**correction)["state"] == "unchanged"
    with clock.set_to(cutoff):
        # Deny before the maintenance transaction, including late or lost response retries.
        with pytest.raises(Failure, match="handover.refused"):
            ledger.apply_actual(**correction)
        original_write = ledger._database.write
        def lose_after_commit(work):
            original_write(work)
            raise Failure("store.busy", kind="LostRetirementReceipt")
        ledger._database.write = lose_after_commit
        try:
            with pytest.raises(Failure, match="store.busy"):
                ledger.retire_actual()
        finally:
            ledger._database.write = original_write
        assert ledger.retire_actual() == 0
        with ledger._database.reading() as db:
            assert db.execute("SELECT count(*) FROM actual_expense WHERE account=?", (account,)).fetchone()[0] == 0
            assert tuple(db.execute("SELECT known,unresolved FROM actual_expense_total WHERE account=?", (account,)).fetchone()) == (8, 1)
        assert _totals(ledger, account) == {"known": 8, "pending": 0, "disputed": 1}
        with pytest.raises(Failure, match="handover.refused"):
            ledger.apply_actual(**correction)
        assert ledger.balance(account) == before


def test_lost_h72_receipt_then_expired_predecessor_does_not_erase_later_attempt(case, exercise, tmp_path):
    access, _, _ = case
    account = _enter(access, "trial-owner", "trial-owner@example.test")
    assert _register(access, account, _request())["standing"]["state"] == "active"
    allowance = access.allowance
    _, _, ledger, trial, owner, scope, adapter, _, _, db = exercise
    scope = scope | {"account": account}
    setting = Setting.for_call(adapter.spec, _call(scope), price="offline-a-price1", evidence="c" * 64, maximum=20, total=40)
    evaluation = Evaluation(trial=trial, owner_proof=owner, maximum=40, ledger=ledger,
                            adapters={adapter.spec.adapter: adapter}, settings=(setting,))
    gateway = Gateway(tmp_path, evaluation=evaluation)
    initial = clock.now() + timedelta(seconds=1)
    first_at = clock.written(initial)
    cutoff = clock.read(clock.year_deadline(first_at))
    next_at = initial + timedelta(days=1)
    next_cutoff = clock.read(clock.year_deadline(clock.written(next_at)))
    with clock.set_to(initial):
        before = allowance.balance(account)
        approve(evaluation, owner, setting)
        adapter.lose = True
        with pytest.raises(Failure, match="gateway.provider_temporary"):
            gateway.call_model(**_call(scope))
        first, = adapter.started

        def lose_reply(**position):
            allowance.apply_actual(**position)
            raise Failure("store.busy", kind="LostH72Receipt")
        ledger._apply_actual = H72.provides("apply", lose_reply)
        with pytest.raises(Failure, match="store.busy"):
            evaluation.resolve(attempt=first)
        assert _totals(allowance, account)["known"] == 12
        with db.reading() as read:
            assert read.execute("SELECT projected FROM evaluation_attempt WHERE id=?", (first,)).fetchone()[0] == 0
        ledger._apply_actual = allowance.apply_actual
        ledger.project_pending()
        ledger.project_pending()
        with db.reading() as read:
            assert read.execute("SELECT projected FROM evaluation_attempt WHERE id=?", (first,)).fetchone()[0] == 1
        assert _totals(allowance, account)["known"] == 12
        adapter.invoices[first] = replace(adapter.invoices[first], revision=2, receipt="invented-correction", units=7, amount=7)
        assert evaluation.resolve(attempt=first)["state"] == "accepted"
        original_position = ledger.actual_position(trial, first)
        fields = dict(attempt=first, proof=owner, expected=2, digest=setting.digest)
        assert evaluation.retry(**fields) == {"state": "allowed"}

    with clock.set_to(next_at):
        adapter.lose = False
        assert gateway.call_model(**_call(scope))["cost"] == 12
        assert len(adapter.started) == 2
        second = adapter.started[-1]
        assert ledger.used(trial) == 19
        assert _totals(allowance, account) == {"known": 19, "pending": 0, "disputed": 0}
    with clock.set_to(cutoff - timedelta(microseconds=1)):
        assert ledger.actual_position(trial, first) == original_position
        assert allowance.retire_actual() == 0
    with clock.set_to(cutoff):
        with pytest.raises(Failure, match="gateway.not_allowed"):
            ledger.actual_position(trial, first)
        with pytest.raises(Failure, match="handover.refused"):
            allowance.apply_actual(**original_position)
        assert allowance.retire_actual() == 1
        result = ledger._book.operations.expire()
        assert result["transfers"] == 1 and result["unresolved_expired_attempts"] == 0
        with db.reading() as read:
            for statement in ("SELECT id FROM evaluation_attempt WHERE id=?", "SELECT attempt FROM evaluation_charge WHERE attempt=?",
                              "SELECT previous FROM evaluation_retry WHERE previous=?", "SELECT number FROM outgoing WHERE number=?"):
                assert read.execute(statement, (first,)).fetchone() is None
            assert tuple(read.execute("SELECT previous,previous_expired FROM evaluation_attempt WHERE id=?", (second,)).fetchone()) == (None, 1)
            assert all(tuple(row) == ("{}", "") for row in read.execute("SELECT manifest,proof FROM evaluation_setting WHERE trial=?", (trial,)))
        assert ledger.used(trial) == 19
        assert ledger.actual_position(trial, second)["amount"] == 12
        with pytest.raises(Failure, match="gateway.not_allowed"):
            gateway.call_model(**_call(scope))
        assert len(adapter.started) == 2
        assert allowance.retire_actual() == 0
        assert ledger._book.operations.expire()["transfers"] == 0
        assert _totals(allowance, account)["known"] == 19
    with clock.set_to(next_cutoff):
        assert allowance.retire_actual() == 1
        assert ledger._book.operations.expire()["transfers"] == 1
        with db.reading() as read:
            for table in ("evaluation_attempt", "evaluation_charge", "evaluation_retry", "evaluation_setting", "evaluation_retired", "outgoing"):
                assert read.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        assert _totals(allowance, account) == {"known": 19, "pending": 0, "disputed": 0}
        assert allowance.balance(account) == before



def test_expired_unapplied_downward_revision_leaves_visible_accounting_uncertainty(case, exercise, tmp_path):
    from nm import records
    from nm.owner_console import Console

    access, _, _ = case
    account = _enter(access, "uncertain-owner", "uncertain-owner@example.test")
    assert _register(access, account, _request())["standing"]["state"] == "active"
    access.designate_owner("uncertain-owner@example.test", "google")
    allowance = access.allowance
    _, _, ledger, trial, owner, scope, adapter, _, _, db = exercise
    scope = scope | {"account": account}
    setting = Setting.for_call(adapter.spec, _call(scope), price="offline-a-price1", evidence="c" * 64, maximum=20, total=40)
    ledger._apply_actual = allowance.apply_actual
    evaluation = Evaluation(trial=trial, owner_proof=owner, maximum=40, ledger=ledger,
                            adapters={adapter.spec.adapter: adapter}, settings=(setting,))
    gateway = Gateway(tmp_path, evaluation=evaluation)
    initial = clock.now() + timedelta(seconds=1)
    cutoff = clock.read(clock.year_deadline(clock.written(initial)))
    with clock.set_to(initial):
        approve(evaluation, owner, setting)
        gateway.call_model(**_call(scope))
        attempted, = adapter.started
        assert _totals(allowance, account)["known"] == 12
        assert records.actual_totals_status()["reconciled"]
        adapter.invoices[attempted] = replace(adapter.invoices[attempted], revision=2, receipt="lost-newer-bill", units=7, amount=7)
        def refuse(**position):
            raise Failure("store.busy", kind="ProjectionUnavailable")
        ledger._apply_actual = H72.provides("apply", refuse)
        with pytest.raises(Failure, match="store.busy"):
            evaluation.resolve(attempt=attempted)
        assert ledger.actual_position(trial, attempted)["amount"] == 7
        assert _totals(allowance, account)["known"] == 12
        assert not records.actual_totals_status()["reconciled"]
    with clock.set_to(cutoff):
        assert allowance.retire_actual() == 1
        assert ledger._book.operations.expire()["unresolved_expired_attempts"] == 1
        with db.reading() as read:
            assert read.execute("SELECT count(*) FROM actual_reconciliation_hold").fetchone()[0] == 1
            assert read.execute("SELECT 1 FROM evaluation_attempt WHERE id=?", (attempted,)).fetchone() is None
            assert read.execute("SELECT 1 FROM outgoing WHERE number=?", (attempted,)).fetchone() is None
        # Fresh owner view shows the last recorded subtotal, with explicit P12 uncertainty.
        session = access.enter("google", "uncertain-owner", "uncertain-owner@example.test",
                               confirmed=True, issuer="https://google.example.test")
        context,document="a"*32,"b"*32
        access.private.register(context,document,session)
        access.private.mode(context,document,session,"profile")
        current=access.private.owner_view(access.private.member(context,document,session))
        view = Console(access).overview(access.owner_proof(session),current)
        assert not view["actual_reconciled"] and view["accounts"][0]["actual"]["known"] == 12
        assert len(adapter.started) == 1
    with clock.set_to(cutoff.replace(year=cutoff.year + 1)):
        ledger._book.operations.expire()
        assert not records.actual_totals_status()["reconciled"]
        assert _totals(allowance, account)["known"] == 12
