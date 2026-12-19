"""S18 receipt-gated anonymous records, actual local synthetic billing and stale replay."""
from contextlib import ExitStack, closing
from dataclasses import replace
from datetime import timedelta

import pytest

from nm import installation, matter_store, records
from nm.front_door.accounts import Accounts
from nm.front_door.door import Door, Parts
from nm.gateway import Gateway
from nm.gateway.evaluation import Evaluation, Setting
from nm.records.book import Book
from nm.records.evaluation import EvaluationLedger
from nm.records.journal import Journal
from nm.records.shape import SHAPE as RECORDS_SHAPE
from nm.shared import database
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.protected_position import Positions
from nm.web_page.public import INVENTED_DEMONSTRATION
from standins.gateway import Scripted
from tests.gateway.test_s5_evaluation import AdapterA, _call, approve
from tests.registered import register

EMAIL = "anonymous-closure@example.test"
PASSWORD = "riverfoot42"
ISSUER = "https://invented.example.test"


@pytest.fixture(params=["sqlite", "postgres"])
def protected_case(request, tmp_path, monkeypatch):
    folder = tmp_path / "invented"
    key = installation.make_store(folder)
    with ExitStack() as stack:
        witness = stack.enter_context(closing(Positions.make(tmp_path / "independent.db", Key.new())))
        opts = dict(anyone=True, claims=lambda: INVENTED_DEMONSTRATION, positions=witness)
        if request.param == "postgres":
            stores = request.getfixturevalue("pg_stores")
            book = stack.enter_context(closing(Book("worker", stores.new("records", None), tmp_path / "journal.jsonl")))
            monkeypatch.setattr(records, "_book", book)
            access = stack.enter_context(closing(Accounts(stores.new("accounts", key), key, **opts)))
            kept = stack.enter_context(closing(matter_store.MatterStore(stores.new("matters", key), key, positions=witness, restored=True)))
        else:
            book = stack.enter_context(closing(Book.in_folder("worker", folder)))
            monkeypatch.setattr(records, "_book", book)
            access = stack.enter_context(closing(Accounts.in_folder(folder, key, **opts)))
            kept = stack.enter_context(closing(matter_store.open_store(folder, key, positions=witness)))
        # Independent disposable old-copy records store, using the same actual backend.
        if request.param == "postgres":
            old_db = stores.new("records", None)
        else:
            old_path = tmp_path / "older-records.db"
            database.create(old_path, RECORDS_SHAPE)
            old_db = database.Database(old_path, RECORDS_SHAPE)
        old_book = stack.enter_context(closing(Book("older records", old_db, tmp_path / "older-journal.jsonl")))
        yield access, matter_store.asked_by_card(kept), book, witness, old_book


def _event(account, matter, turn):
    fields = dict(event=identifiers.new("event"), edge="end", belongs_to=turn, step="run", part="worker",
                  outcome="done", account=account, matter=matter)
    records.event(**fields)
    return fields


def _bill(book, access, scope, tmp_path):
    adapter = AdapterA(book._database)
    ledger = EvaluationLedger(book, apply_actual=access.allowance.apply_actual)
    trial, owner = identifiers.new("job"), "b" * 64
    call = _call(scope)
    setting = Setting.for_call(adapter.spec, call, price="offline-a-price1", evidence="c" * 64, maximum=20, total=40)
    evaluation = Evaluation(trial=trial, owner_proof=owner, maximum=40, ledger=ledger,
                            adapters={adapter.spec.adapter: adapter}, settings=(setting,))
    gateway = Gateway(tmp_path, evaluation=evaluation)
    approve(evaluation, owner, setting)
    assert gateway.call_model(**call)["cost"] == 12
    attempt, = adapter.started
    return ledger, trial, evaluation, adapter, attempt


@pytest.mark.parametrize("fault", ["before", "after"])
def test_h40_terminal_receipt_redacts_records_replays_and_late_costs(protected_case, tmp_path, monkeypatch, fault):
    access, store, book, witness, old_book = protected_case
    initial = clock.now() + timedelta(seconds=1)
    with clock.set_to(initial):
        mail = access.email_access()
        mail.register(EMAIL, PASSWORD, PASSWORD, "loopback")
        secret = mail.sign_in(EMAIL, PASSWORD, "", "loopback", "").session
        account = access.who(secret)
        assert register(access, secret)["state"] == "active"
        sibling_secret = access.enter("google", "other", "other-records@example.test", confirmed=True, issuer=ISSUER)
        sibling = access.who(sibling_secret)
        assert register(access, sibling_secret)["state"] == "active"
        closed = store.send(account=account, matter="new", words="Invented closed matter", expected_revision=0,
                            request=identifiers.new("request"))
        other = store.send(account=sibling, matter="new", words="Independent control matter", expected_revision=0,
                           request=identifiers.new("request"))
        own_event = _event(account, closed["matter"], closed["turn"])
        other_event = _event(sibling, other["matter"], other["turn"])
        crossed = _event(sibling, closed["matter"], other["turn"])
        scope = {"account": account, "matter": closed["matter"], "turn": closed["turn"]}
        ledger, trial, evaluation, adapter, attempt = _bill(book, access, scope, tmp_path)
        sibling_ledger, sibling_trial, _, _, sibling_attempt = _bill(
            book, access, {"account": sibling, "matter": other["matter"], "turn": other["turn"]}, tmp_path)
        old_position = ledger.actual_position(trial, attempt)
        with book._database.reading() as db:
            original = {name: value for name, value in dict(db.execute("SELECT * FROM event WHERE event=?", (own_event["event"],)).fetchone()).items()
                        if name != "rowid" and value is not None}
        # Capture the exact preclosure diagnostic rows into an independent same-backend
        # older copy. This isolates the receipt-replay check from actual backup qualification.
        tables = ("event", "outgoing", "evaluation_setting", "evaluation_attempt", "evaluation_charge", "evaluation_retry")
        with book._database.reading() as db:
            snapshot = [(table, [{name: value for name, value in dict(row).items() if name != "rowid"}
                                 for row in db.execute(f"SELECT * FROM {table}")]) for table in tables]
        def old_copy(db):
            for table, rows in snapshot:
                for row in rows:
                    db.execute(f"INSERT INTO {table} ({','.join(row)}) VALUES ({','.join('?' for _ in row)})", tuple(row.values()))
        old_book._database.write(old_copy)
        # Closure needs the combined receipt before P12 can see a terminal scope.
        assert original["account"] == account and original["matter"] == closed["matter"]
        door = Door(Parts(store, access, Scripted().who_is, lambda: {}, frozenset({"http://localhost"}),
                          email_access=lambda: mail))
        operation = identifiers.new("request")
        prepared = door.closure_prepare(account=account, session=secret, operation=operation)
        proof = door.security_request(account=account, session=secret, operation=identifiers.new("request"),
                                      action="close_proof", expected=prepared["expected"],
                                      fields={"target": operation, "challenge": prepared["challenge"]}, password=PASSWORD)
        # Fail before the P12 write or lose its acknowledgement after the real commit.
        # Neither fault can hold already protected P2 identity removal.
        original_anonymize = records.anonymize_closed
        def lose(**fields):
            if fault == "before":
                raise Failure("store.busy", kind="DiagnosticWriteUnavailable")
            receipt = original_anonymize(**fields)
            if receipt["state"] == "applied":
                raise Failure("store.busy", kind="LostDiagnosticReceipt")
            return receipt
        monkeypatch.setattr(records, "anonymize_closed", records.H40.provides("anonymize", lose))
        with clock.set_to(initial + timedelta(minutes=1)):
            assert door.confirm_fresh_proof(account, secret, proof)["closure"]["phase"] == "accepted"
            assert witness.read("account-denial/" + account).payload["access"]["freeze"] == clock.written(initial + timedelta(minutes=1))
            assert access.who(secret) is None
            with access._database.reading() as db:
                assert not db.execute("SELECT 1 FROM account WHERE id=?", (account,)).fetchone()
            with book._database.reading() as db:
                marked = db.execute("SELECT count(*) FROM diagnostic_denial").fetchone()[0]
                assert marked == (0 if fault == "before" else 2)
            with pytest.raises(Failure, match="access.not_yours"):
                access.allowance.apply_actual(**old_position)
            monkeypatch.setattr(records, "anonymize_closed", original_anonymize)
            access.closure.maintain(store)
            assert door.closure_status(operation=operation, token=prepared["token"])["phase"] == "accepted"
            # The local account is gone. An older authenticated H34 fallback line
            # is restored and replayed via the actual recorder; it cannot relink.
            Journal(book._emergency).append([original])
            records.event(**own_event)
            assert not book._emergency.exists()
            late = _event(account, closed["matter"], closed["turn"])
            adapter.invoices[attempt] = replace(adapter.invoices[attempt], revision=2, receipt="anonymous-later-revision", units=7, amount=7)
            assert evaluation.resolve(attempt=attempt)["state"] == "accepted"
            assert ledger.actual_position(trial, attempt)["account"] == ""
            assert ledger.actual_position(trial, attempt)["amount"] == 7
            assert sibling_ledger.actual_position(sibling_trial, sibling_attempt)["account"] == sibling
            assert len(adapter.started) == 1
            # The still-held old synthetic scope cannot recreate its manifest in a fresh trial.
            setting = Setting.for_call(adapter.spec, _call(scope), price="offline-a-price1", evidence="c" * 64, maximum=20, total=40)
            rejected_trial = identifiers.new("job")
            stale = Evaluation(trial=rejected_trial, owner_proof="b" * 64, maximum=40, ledger=ledger,
                               adapters={adapter.spec.adapter: adapter}, settings=(setting,))
            with pytest.raises(Failure, match="gateway.not_allowed"):
                stale.manage(action="propose", role=setting.role, proof="b" * 64, digest=setting.digest, expected=0)
            with book._database.reading() as db:
                assert not db.execute("SELECT 1 FROM evaluation_setting WHERE trial=?", (rejected_trial,)).fetchone()
            access.closure.maintain(store)
            with book._database.reading() as db:
                got = dict(db.execute("SELECT event,at,account,matter,outcome,belongs_to FROM event WHERE event=?", (own_event["event"],)).fetchone())
                assert got["event"] == original["event"] and got["at"] == original["at"] and got["outcome"] == original["outcome"]
                assert got["belongs_to"] == closed["turn"] and got["account"] is None and got["matter"] is None
                assert tuple(db.execute("SELECT account,matter FROM event WHERE event=?", (late["event"],)).fetchone()) == (None,None)
                assert tuple(db.execute("SELECT account,matter FROM event WHERE event=?", (other_event["event"],)).fetchone()) == (sibling, other["matter"])
                assert tuple(db.execute("SELECT account,matter FROM event WHERE event=?", (crossed["event"],)).fetchone()) == (sibling, None)
                assert not db.execute("SELECT 1 FROM event WHERE account=? OR matter=?", (account, closed["matter"])).fetchone()
                assert tuple(db.execute("SELECT account,matter,at FROM evaluation_attempt WHERE id=?", (attempt,)).fetchone()) == ("", "", old_position["at"])
                assert tuple(db.execute("SELECT account,matter FROM evaluation_attempt WHERE id=?", (sibling_attempt,)).fetchone()) == (sibling, other["matter"])
                assert [tuple(row) for row in db.execute("SELECT revision,amount FROM evaluation_charge WHERE attempt=? ORDER BY revision", (attempt,))] == [(1,12),(2,7)]
                assert all(tuple(row) == ("{}", "") for row in db.execute("SELECT manifest,proof FROM evaluation_setting WHERE trial=?", (trial,)))
                assert db.execute("SELECT count(*) FROM diagnostic_denial").fetchone()[0] == 2
            with access._database.reading() as db:
                assert not db.execute("SELECT 1 FROM account WHERE id=?", (account,)).fetchone()
                assert not db.execute("SELECT 1 FROM actual_expense WHERE account=?", (account,)).fetchone()
                assert access.allowance._expense_totals(db, sibling)["known"] == 12
            assert book.operations.inspect_turn(closed["turn"])["known_subtotal"] == 7
            assert book.operations.inspect_turn(other["turn"])["known_subtotal"] == 12
            # P2 is already accepted, yet an older P12 store still contains all old
            # links. The same combined receipt removes them before service.
            with monkeypatch.context() as restored:
                restored.setattr(records, "_book", old_book)
                access.closure.restore()
                with old_book._database.reading() as db:
                    assert not db.execute("SELECT 1 FROM event WHERE account=? OR matter=?", (account,closed["matter"])).fetchone()
                    assert tuple(db.execute("SELECT account,matter,at FROM evaluation_attempt WHERE id=?", (attempt,)).fetchone()) == ("","",old_position["at"])
                    assert tuple(db.execute("SELECT account,matter FROM evaluation_attempt WHERE id=?", (sibling_attempt,)).fetchone()) == (sibling,other["matter"])
                    assert db.execute("SELECT count(*) FROM diagnostic_denial").fetchone()[0] == 2
                assert old_book.operations.inspect_turn(closed["turn"])["known_subtotal"] == 12
                assert old_book.operations.inspect_turn(other["turn"])["known_subtotal"] == 12


def test_h40_wrong_scope_previous_attempt_cannot_deny_sibling_matter(protected_case, tmp_path):
    access, store, book, witness, _ = protected_case
    mail = access.email_access()
    mail.register(EMAIL, PASSWORD, PASSWORD, "loopback")
    secret = mail.sign_in(EMAIL, PASSWORD, "", "loopback", "").session
    owner = access.who(secret)
    register(access, secret)
    sibling_secret = access.enter("google", "other", "other-records@example.test", confirmed=True, issuer=ISSUER)
    sibling = access.who(sibling_secret)
    register(access, sibling_secret)
    closed = store.send(account=owner, matter="new", words="Invented closed matter", expected_revision=0,
                        request=identifiers.new("request"))
    other = store.send(account=sibling, matter="new", words="Unrelated surviving matter", expected_revision=0,
                       request=identifiers.new("request"))
    valid_event = _event(sibling, other["matter"], other["turn"])
    crossed = _event(owner, other["matter"], closed["turn"])
    # An invented wrong-scope P12 position must not give the closing account
    # terminal authority over another account's matter.
    wrong = {"account": owner, "matter": other["matter"], "turn": closed["turn"]}
    ledger, trial, evaluation, adapter, wrong_attempt = _bill(book, access, wrong, tmp_path)
    sibling_scope = {"account": sibling, "matter": other["matter"], "turn": other["turn"]}
    sibling_ledger, sibling_trial, sibling_eval, sibling_adapter, sibling_attempt = _bill(book, access, sibling_scope, tmp_path)
    door = Door(Parts(store, access, Scripted().who_is, lambda: {}, frozenset({"http://localhost"}),
                      email_access=lambda: mail))
    operation = identifiers.new("request")
    prepared = door.closure_prepare(account=owner, session=secret, operation=operation)
    proof = door.security_request(account=owner, session=secret, operation=identifiers.new("request"),
                                  action="close_proof", expected=prepared["expected"],
                                  fields={"target": operation, "challenge": prepared["challenge"]}, password=PASSWORD)
    assert door.confirm_fresh_proof(owner, secret, proof)["closure"]["phase"] == "accepted"
    assert [one["matter"] for one in witness.read("account-denial/" + owner).payload["matter_store"]["children"]] == [closed["matter"]]
    access.closure.maintain(store)
    with book._database.reading() as db:
        assert tuple(db.execute("SELECT account,matter FROM event WHERE event=?", (crossed["event"],)).fetchone()) == (None, None)
        assert tuple(db.execute("SELECT account,matter FROM event WHERE event=?", (valid_event["event"],)).fetchone()) == (sibling, other["matter"])
        assert tuple(db.execute("SELECT account,matter FROM evaluation_attempt WHERE id=?", (wrong_attempt,)).fetchone()) == ("", "")
        assert db.execute("SELECT count(*) FROM diagnostic_denial").fetchone()[0] == 2
    adapter.invoices[wrong_attempt] = replace(adapter.invoices[wrong_attempt], revision=2, receipt="anonymous-correction", units=7, amount=7)
    assert evaluation.resolve(attempt=wrong_attempt)["state"] == "accepted"
    assert ledger.actual_position(trial, wrong_attempt)["account"] == ""
    sibling_adapter.invoices[sibling_attempt] = replace(sibling_adapter.invoices[sibling_attempt], revision=2, receipt="current-sibling-cost", units=8, amount=8)
    assert sibling_eval.resolve(attempt=sibling_attempt)["state"] == "accepted"
    assert sibling_ledger.actual_position(sibling_trial, sibling_attempt)["account"] == sibling
    # A new setting and actual synthetic reservation on the same surviving
    # matter remain eligible after the unrelated closure.
    _, _, _, _, new_attempt = _bill(book, access, sibling_scope, tmp_path)
    assert new_attempt != sibling_attempt
    assert store.open(account=sibling, matter=other["matter"])["entries"][0]["words"] == "Unrelated surviving matter"
