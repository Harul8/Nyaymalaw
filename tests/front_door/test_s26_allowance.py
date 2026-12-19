"""Exact invented S26 arithmetic, with a real disposable account database."""
from datetime import datetime, timedelta

import pytest

from nm.front_door import accounts, allowance
from nm.shared import clock, identifiers
from nm.shared.database import Database, create
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.web_page.public import INVENTED_DEMONSTRATION


@pytest.fixture
def position(tmp_path):
    shape = accounts.SHAPE
    key = Key.new()
    create(tmp_path / accounts.NAME, shape, key)
    database = Database(tmp_path / accounts.NAME, shape, key=key)
    owner = accounts.Accounts(database, key, anyone=True, claims=lambda: INVENTED_DEMONSTRATION)
    session = owner.enter("google", "invented-subject", "invented@example.test", issuer="https://one.example.test", confirmed=True)
    account = owner.who(session)
    database.write(lambda db: allowance.grant_trial(db, account, clock.now(), key.fingerprint("email", "invented@example.test")))
    ledger = allowance.Allowance(database, key)
    try:
        yield ledger, account, database, owner, key
    finally:
        owner.close()


def _work(ledger, account):
    unit = identifiers.new("request")
    held = ledger.reserve(account, unit)
    assert (held["settled"], held["held"], held["available"]) == (100, 30, 70)
    return unit


def _settle(ledger, account, unit):
    return ledger.finish(account, unit, outcome="earned", amount=9, rule=allowance.RULE, evidence="invented-checked-result")


def test_ft26_exact_reservation_earning_retry_and_credit(position):
    ledger, account, _, _, _ = position
    unit = _work(ledger, account)
    with pytest.raises(Failure, match="records.balance_differs"):
        ledger.finish(account, unit, outcome="earned", amount=30, rule=allowance.RULE, evidence="invented-checked-result")
    uncertain = ledger.finish(account, unit, outcome="uncertain", amount=0, rule=allowance.RULE, evidence="invented-unknown")
    assert uncertain["available"] == 70 and uncertain["held"] == 30
    result = _settle(ledger, account, unit)
    assert (result["settled"], result["held"], result["available"]) == (91, 0, 91)
    assert _settle(ledger, account, unit) == result
    same = ledger.reserve(account, unit)
    assert same["state"] == "earned" and same["earned"] == 9 and same["available"] == 91
    op = identifiers.new("request")
    arguments = dict(operation=op, authorize=lambda _: "invented-owner", expected=result["revision"], action="credit",
                     reason="Invented full credit", amount=9, unit=unit)
    credited = ledger.adjust(account, **arguments)
    assert credited["available"] == 100
    assert ledger.adjust(account, **arguments) == credited
    with pytest.raises(Failure, match="records.balance_differs"):
        ledger.adjust(account, **(arguments | {"operation": identifiers.new("request"), "expected": credited["revision"]}))


def test_ft26_cancel_releases_original_cap(position):
    ledger, account, _, _, _ = position
    unit = _work(ledger, account)
    cancelled = ledger.finish(account, unit, outcome="cancelled", amount=0, rule=allowance.RULE, evidence="invented-proven-cancellation")
    assert (cancelled["settled"], cancelled["held"], cancelled["available"]) == (100, 0, 100)
    assert ledger.finish(account, unit, outcome="cancelled", amount=0, rule=allowance.RULE, evidence="invented-proven-cancellation") == cancelled


def test_ft26_monthly_once_with_hold_and_zero_increment(position):
    ledger, account, db, _, _ = position
    day = datetime(2026, 12, 31, 23, 59, tzinfo=clock.INDIA)
    db.write(lambda conn: conn.execute("UPDATE allowance SET settled=90, plan=100, plan_begins='2027-01-01', plan_ends='2027-03-31' WHERE account=?", (account,)))
    with clock.set_to(day):
        reserved = ledger.reserve(account, identifiers.new("request"))
        assert reserved["available"] == 60
    with clock.set_to(day + timedelta(minutes=1)):
        balance = ledger.balance(account)
        assert (balance["settled"], balance["held"], balance["available"]) == (100, 30, 70)
        assert balance["funded"] == 100
        assert ledger.balance(account) == balance
        db.write(lambda conn: conn.execute("UPDATE allowance SET settled=120 WHERE account=?", (account,)))
    with clock.set_to(day + timedelta(days=32)):
        balance = ledger.balance(account)
        assert balance["settled"] == 120
        assert balance["funded"] == 100, "a zero adjustment must preserve the funding denominator"
        db.write(lambda conn: conn.execute("UPDATE allowance SET settled=80 WHERE account=?", (account,)))
        assert ledger.balance(account)["settled"] == 80
    with db.reading() as conn:
        assert [tuple(row) for row in conn.execute("SELECT month, amount FROM monthly_adjustment ORDER BY month")] == [("2027-01", 10), ("2027-02", 0)]


def test_ft26_single_trial_shared_across_issuers_and_covered_at_zero(position):
    ledger, account, db, owner, key = position
    other = owner.who(owner.enter("microsoft", "another-subject", "invented@example.test", issuer="https://two.example.test", confirmed=True))
    db.write(lambda conn: allowance.grant_trial(conn, other, clock.now(), key.fingerprint("email", "invented@example.test")))
    assert other != account and ledger.balance(other)["available"] == 0
    unit = _work(ledger, account)
    _settle(ledger, account, unit)
    db.write(lambda conn: conn.execute("UPDATE allowance SET settled=0 WHERE account=?", (account,)))
    with pytest.raises(Failure, match="access.allowance_used"):
        ledger.reserve(account, identifiers.new("request"))
    covered = ledger.reserve(account, identifiers.new("request"), original=unit)
    assert covered["available"] == 0 and covered["cap"] == 0
    result = ledger.finish(account, covered["unit"], outcome="earned", amount=0, rule=allowance.RULE, evidence="invented-checked-recheck")
    assert result["available"] == 0
    with pytest.raises(Failure, match="access.not_yours"):
        ledger.reserve(other, identifiers.new("request"), original=unit)


def test_it26_independent_position_recovers_lost_reserve_and_settlement(position, tmp_path, monkeypatch):
    from nm.shared.protected_position import Positions

    _, account, db, _, key = position
    protected = Positions.make(tmp_path / "independent.db", Key.new())
    ledger = allowance.Allowance(db, key, protected)
    original = protected.commit
    lose = True

    def after_commit(*args, **kwargs):
        nonlocal lose
        receipt = original(*args, **kwargs)
        if lose:
            lose = False
            raise Failure("store.busy", kind="InventedLostReceipt")
        return receipt

    monkeypatch.setattr(protected, "commit", after_commit)
    unit = identifiers.new("request")
    try:
        with pytest.raises(Failure, match="store.busy"):
            ledger.reserve(account, unit)
        assert ledger.reserve(account, unit)["available"] == 70
        lose = True
        with pytest.raises(Failure, match="store.busy"):
            _settle(ledger, account, unit)
        balance = ledger.balance(account)
        assert (balance["settled"], balance["held"], balance["available"]) == (91, 0, 91)
        assert _settle(ledger, account, unit)["available"] == 91
        assert len(protected.history(f"allowance/{account}")) == 2
    finally:
        protected.close()


def test_it26_lost_trial_receipt_is_original_and_blocks_other_issuer(position, tmp_path, monkeypatch):
    from nm.shared.protected_position import Positions

    _, _, db, owner, key = position
    email = "new-trial@example.test"
    mark = key.fingerprint("email", email)
    first = owner.who(owner.enter("google", "new-trial-subject", email, issuer="https://one.example.test", confirmed=True))
    second = owner.who(owner.enter("microsoft", "different-trial-subject", email, issuer="https://two.example.test", confirmed=True))
    protected = Positions.make(tmp_path / "trial-independent.db", Key.new())
    original = protected.commit

    def after_commit(*args, **kwargs):
        original(*args, **kwargs)
        raise Failure("store.busy", kind="InventedLostReceipt")

    try:
        monkeypatch.setattr(protected, "commit", after_commit)
        with pytest.raises(Failure, match="store.busy"):
            db.write(lambda conn: allowance.grant_trial(conn, first, clock.now(), mark, protected))
        assert protected.read(f"trial/{mark}").payload["account"] == first
        monkeypatch.setattr(protected, "commit", original)
        db.write(lambda conn: allowance.grant_trial(conn, second, clock.now(), mark, protected))
        db.write(lambda conn: allowance.grant_trial(conn, first, clock.now(), mark, protected))
        ledger = allowance.Allowance(db, key, protected)
        assert ledger.balance(first)["available"] == 100
        assert ledger.balance(second)["available"] == 0
        with db.reading() as conn:
            assert conn.execute("SELECT grant_id FROM trial_mark WHERE mark=?", (mark,)).fetchone()[0] == protected.read(f"trial/{mark}").payload["grant"]
    finally:
        protected.close()


def test_st26_actual_cost_revision_never_changes_allowance(position):
    ledger, account, _, _, key = position
    unit = _work(ledger, account)
    _settle(ledger, account, unit)
    balance = ledger.balance(account)
    attempt, at = identifiers.new("sending"), clock.written(clock.now())
    def apply(revision, amount, finality, mark):
        return ledger.apply_actual(account=account, attempt=attempt, revision=revision, amount=amount,
                                   finality=finality, fingerprint=key.fingerprint("invented cost", mark), at=at)
    assert apply(1, 20, "pending", "first")["pending"] == 1
    assert apply(2, 18, "final", "second")["known"] == 18
    assert apply(3, 12, "final", "third")["known"] == 12
    assert apply(3, 12, "final", "third")["state"] == "unchanged"
    assert apply(2, 18, "final", "second")["known"] == 12
    assert apply(3, 30, "final", "conflicting-third")["disputed"] == 1
    assert ledger.balance(account) == balance


def test_it26_postgresql_aggregate_is_exact_integer_at_card_boundary(pg_stores, tmp_path):
    from nm.shared.protected_position import Positions
    from tests.registered import register

    key = Key.new()
    protected = Positions.make(tmp_path / "independent.db", Key.new())
    access = accounts.Accounts(pg_stores.new("accounts", key), key, anyone=True,
                               claims=lambda: INVENTED_DEMONSTRATION, positions=protected)
    try:
        session = access.enter("google", "invented-subject", "invented@example.test",
                               issuer="https://one.example.test", confirmed=True)
        account = access.who(session)
        assert register(access, session)["state"] == "active"
        position = access.allowance.read(account=account)
        assert position["available"] == 100 and type(position["available"]) is int
        unit = identifiers.new("turn")
        reserved = access.allowance.reserve_work(account=account, unit=unit, original=None)
        assert reserved["held"] == 30 and type(reserved["held"]) is int
        access.allowance.complete_checked(account, unit, "M2")
        assert access.allowance.read(account=account)["available"] == 91
    finally:
        access.close()
        protected.close()
