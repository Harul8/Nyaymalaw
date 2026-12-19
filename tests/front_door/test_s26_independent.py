"""Independent S26 adversarial integration using disposable stores and invented accounts."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Event

import pytest

from nm import matter_store, records
from nm.checks import Checks
from nm.engine import Engine
from nm.front_door import accounts, registration
from nm.gateway import Gateway
from nm.gateway.tries import Tries
from nm.matter_store.shape import NAME as MATTERS, SHAPE as MATTER_SHAPE
from nm.shared import clock, database, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.protected_position import Positions
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from nm.web_page.public import INVENTED_DEMONSTRATION
from standins.gateway import Scripted, hand_in, in_order
from standins.library import LibraryStandIn
from tests.gateway.conftest import answered, authorities, outside
from tests.test_s11_review import decision


@pytest.fixture(params=["sqlite", "postgres"])
def case(request, tmp_path):
    key = Key.new()
    witness = Positions.make(tmp_path / "independent.db", Key.new())
    options = dict(anyone=True, claims=lambda: INVENTED_DEMONSTRATION, positions=witness)
    if request.param == "postgres":
        stores = request.getfixturevalue("pg_stores")
        access = accounts.Accounts(stores.new("accounts", key), key, **options)
        kept = matter_store.MatterStore(stores.new("matters", key), key)
    else:
        database.create(tmp_path / accounts.NAME, accounts.SHAPE, key)
        database.create(tmp_path / MATTERS, MATTER_SHAPE, key)
        access = accounts.Accounts.in_folder(tmp_path, key, **options)
        kept = matter_store.MatterStore.in_folder(tmp_path, key)
    try:
        yield access, matter_store.asked_by_card(kept), witness
    finally:
        kept.close()
        access.close()
        witness.close()


def _request():
    return identifiers.new("request")


def _enter(access, subject, email, provider="google"):
    return access.who(access.enter(provider, subject, email, confirmed=True,
                                   issuer=f"https://{provider}.example.test"))


def _register(access, account, operation, name="Invented Review"):
    return access.registration.settle(account, operation=operation, action="register",
                                      fields={"name": name, "declaration": "advocate", "expected": 0,
                                              "accepted": dict.fromkeys(registration.NOTICES, 1)})


def _balance(ledger, account):
    balance = ledger.balance(account)
    return balance["settled"], balance["held"], balance["available"]


def _new(access, store):
    account = _enter(access, "invented-owner", "owner@example.test")
    assert _register(access, account, _request())["standing"]["state"] == "active"
    taken = store.send(account=account, matter="new", words="Summarise the invented request.",
                       expected_revision=0, request=_request())
    return account, taken


def _work(store, ledger, output, *, form="short answer", lost=False):
    lead = Scripted(in_order(hand_in(output, form=form)))
    reviewer = Scripted(in_order(decision("neutral")), identity="stand-in-review")

    # Use the worker's production lease and H26 original-unit guards on the Engine's actual path.
    def guard(account, turn, hold):
        if hold is None or store.renew(account=account, turn=turn, hold=hold, seconds=120)["held"] != "yes":
            raise Failure("access.not_yours", kind="WorkerChanged")
        ledger.guard(account, store.earning_origin(account=account, turn=turn)["unit"], hold)

    def finish(account, turn, entry):
        if lost:
            raise Failure("store.write_failed", kind="InventedLostSettlement")
        ledger.complete_checked(account, store.earning_origin(account=account, turn=turn)["unit"], entry)

    engine = Engine(store, lead, LibraryStandIn(store), Checks(store), GoOn(store),
                    reviewer=reviewer, before_model=guard, before_issue=guard, finish_work=finish)
    runner = Runner(store, engine, wait=0)
    work = runner.next_work()
    assert work is not None
    work.do()
    assert runner.next_work() is None
    assert len(lead.given) == len(reviewer.given) == 1
    return lead, reviewer


def test_h26_checked_issue_survives_lost_h70_settlement(case):
    access, store, witness = case
    account, accepted = _new(access, store)
    unit, matter = accepted["turn"], accepted["matter"]
    ledger = access.allowance
    lead, reviewer = _work(store, ledger, "The invented checked result is available.", lost=True)
    page = store.open(account=account, matter=matter)
    assert page["turn"] == "done" and page["entries"][-1]["whose"] == "reply"
    assert store.earning_witness(account=account, turn=unit) == {"entry": "M2"}
    assert _balance(ledger, account) == (100, 30, 70)
    ledger.reconcile_checked(store.earning_witness)
    assert _balance(ledger, account) == (91, 0, 91)
    ledger.reconcile_checked(store.earning_witness)
    assert _balance(ledger, account) == (91, 0, 91)
    with access._database.reading() as db:
        assert [tuple(row) for row in db.execute(
            "SELECT unit,state,earned FROM allowance_work WHERE account=?", (account,))] == [(unit, "earned", 9)]
    assert len(witness.history(f"allowance/{account}")) == 2
    assert len(lead.given) == len(reviewer.given) == 1
    assert store.open(account=account, matter=matter) == page


def test_h51_lost_trial_receipt_reserves_original_day_during_race(case, monkeypatch):
    access, _, witness = case
    monkeypatch.setattr(registration, "JOINS_A_DAY", 1)
    original_commit = witness.commit
    day = datetime(2026, 12, 31, 23, 59, tzinfo=clock.INDIA)
    committed, release = Event(), Event()
    first_op, other_op = _request(), _request()

    def lose_receipt(scope, expected, operation, payload):
        receipt = original_commit(scope, expected, operation, payload)
        if operation == f"activation/{first_op}":
            committed.set()
            assert release.wait(20), "The competing activation did not finish"
            raise Failure("store.busy", kind="InventedLostReceipt")
        return receipt

    with clock.set_to(day):
        first = _enter(access, "first", "first@example.test")
        other = _enter(access, "other", "other@example.test")
        monkeypatch.setattr(witness, "commit", lose_receipt)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(_register, access, first, first_op)
            try:
                assert committed.wait(20), "The protected activation did not commit"
                grant = witness.replay(f"activation/{first_op}")
                assert grant.payload["account"] == first
                assert grant.payload["amount"] == 100
                assert grant.payload["made"] == clock.written(day)
                with access._database.reading() as db:
                    assert db.execute("SELECT state FROM profile WHERE account=?", (first,)).fetchone()[0] == "registering"
                    assert db.execute("SELECT count(*) FROM activation").fetchone()[0] == 0
                    assert db.execute("SELECT made FROM registration_pending WHERE account=?", (first,)).fetchone()[0] == clock.written(day)
                    assert not db.execute("SELECT 1 FROM allowance WHERE account=?", (first,)).fetchone()
                with pytest.raises(Failure, match="access.joining_full"):
                    _register(access, other, other_op)
                assert witness.replay(f"activation/{other_op}") is None
            finally:
                release.set()
            with pytest.raises(Failure, match="store.busy"):
                pending.result(timeout=20)
        with pytest.raises(Failure, match="handover.refused"):
            _register(access, first, first_op, name="Altered registration")
    monkeypatch.setattr(witness, "commit", original_commit)
    with clock.set_to(day + timedelta(minutes=2)):
        assert _register(access, other, other_op)["standing"]["state"] == "active"
        receipt = _register(access, first, first_op)
        assert receipt["standing"]["state"] == "active"
        assert _register(access, first, first_op) == receipt
        assert access.registration.standing(first)["state"] == "active"
        assert _balance(access.allowance, first) == (100, 0, 100)
        assert _balance(access.allowance, other) == (100, 0, 100)
        with access._database.reading() as db:
            assert db.execute("SELECT made FROM activation WHERE account=?", (first,)).fetchone()[0] == clock.written(day)
            assert db.execute("SELECT count(*) FROM registration_pending").fetchone()[0] == 0
    with clock.set_to(day + timedelta(days=2)):
        separate = _enter(access, "other-issuer", "first@example.test", provider="microsoft")
        assert separate != first
        assert _register(access, separate, _request())["standing"]["state"] == "active"
        assert _balance(access.allowance, separate) == (0, 0, 0)
        assert witness.replay(f"activation/{first_op}") == grant
        assert len(witness.history(grant.scope)) == 1


def test_h26_linked_clarification_keeps_one_original_earning_unit(case):
    access, store, witness = case
    account, accepted = _new(access, store)
    original, matter = accepted["turn"], accepted["matter"]
    ledger = access.allowance
    _work(store, ledger, "Which desk do you represent, and in what capacity?", form="question")
    page = store.open(account=account, matter=matter)
    assert page["entries"][-1]["whose"] == "question"
    assert store.earning_witness(account=account, turn=original) == {"entry": None}
    assert _balance(ledger, account) == (100, 30, 70)
    linked = store.send(account=account, matter=matter, words="The receiving desk, as its authorised manager.",
                        answers="M2", expected_revision=page["revision"], request=_request())
    assert linked["turn"] != original
    assert store.earning_origin(account=account, turn=linked["turn"]) == {"unit": original}
    # The same lost-settlement recovery must use the original question's unit and the later answer's checked entry.
    _work(store, ledger, "The answer identifies the receiving desk.", lost=True)
    assert store.earning_witness(account=account, turn=original) == {"entry": "M4"}
    assert _balance(ledger, account) == (100, 30, 70)
    ledger.reconcile_checked(store.earning_witness)
    assert _balance(ledger, account) == (91, 0, 91)
    ledger.reconcile_checked(store.earning_witness)
    assert _balance(ledger, account) == (91, 0, 91)
    with access._database.reading() as db:
        assert [tuple(row) for row in db.execute(
            "SELECT unit,state,earned FROM allowance_work WHERE account=?", (account,))] == [(original, "earned", 9)]
    assert len(witness.history(f"allowance/{account}")) == 2



def test_h29_physical_retry_is_fenced_after_acknowledged_stop(case, outside):
    access, store, _ = case
    account, accepted = _new(access, store)
    turn, matter = accepted["turn"], accepted["matter"]
    ledger = access.allowance
    claim = store.claim(account=account, turn=turn, worker=records.run(), seconds=120)
    assert claim["got"] == "claimed"
    hold = claim["hold"]
    waited = []

    def guard(account, turn, hold):
        if hold is None or store.renew(account=account, turn=turn, hold=hold, seconds=120)["held"] != "yes":
            raise Failure("access.not_yours", kind="WorkerChanged")
        ledger.guard(account, store.earning_origin(account=account, turn=turn)["unit"], hold)

    def stop_during_wait(seconds):
        waited.append(seconds)
        assert len(outside.provider.asked) == 1
        assert store.stop(account=account, matter=matter, request=_request()) == {"turn": turn, "state": "stopped"}

    outside.gateway = Gateway(outside.folder, openai_at=outside.provider.at,
                              public_list=str(outside.authorities["public"].list),
                              tries=lambda: Tries(sleep=stop_during_wait), before_model=guard)
    with pytest.raises(Failure, match="access.not_yours"):
        outside.call((503, {}, b"Service unavailable"), answered("A second attempt must never leave."),
                     account=account, matter=matter, turn=turn, hold=hold)
    assert waited == [2.0]
    assert len(outside.provider.asked) == 1
    assert len(outside.provider.answers) == 1
    assert "hold" not in outside.provider.sent()
    assert store.open(account=account, matter=matter)["turn"] == "stopped"
    assert _balance(ledger, account) == (100, 30, 70)
    logged = outside.rows("SELECT outcome,code,size FROM outgoing ORDER BY rowid")
    assert len(logged) == 2
    assert logged[0]["outcome"] == "failed" and logged[0]["size"] > 0
    assert logged[1] == {"outcome": "refused", "code": "access.not_yours", "size": 0}
