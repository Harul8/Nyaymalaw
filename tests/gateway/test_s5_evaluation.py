"""S5 real P11/P12 and deliberately different synthetic response formats."""
from __future__ import annotations

from dataclasses import replace
from contextlib import closing
from datetime import timedelta
import json
import secrets

import pytest
from playwright.sync_api import expect, sync_playwright

from nm import records
from nm.checks import Checks
from nm.checks.calculation import Calculations
from nm.engine import Engine
from nm.engine.cards import HAND_IN
from nm.engine.instructions import LEAD, REVIEWER
from nm.engine.review import ASSESSMENT
from nm.engine.tools import Tools
from nm.gateway import Gateway
from nm.gateway.cards import version_fingerprint
from nm.gateway.evaluation import Evaluation, Identity, Invoice, Observation, Setting
from nm.records.evaluation import EvaluationLedger
from nm.shared import clock, identifiers
from nm.shared.cards import schema_of
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import hand_in
from standins.library import LibraryStandIn
from tests.test_s2_invariants import _screenshot, _served, disk  # noqa: F401
from tests.test_s34_browser import exercise as browser_sign_in, write
from tests.pg_rehearsal import publish, restore
from tests.test_s40_postgres import _attach, cluster, target  # noqa: F401
from nm.records.book import Book
from nm.shared.locking import Key


class AdapterA:
    spec = Identity("offline-a", "fixture-a", "gpt-6-luna", "revision-a1")

    def __init__(self, db):
        self.db = db
        self.started, self.invoices = [], {}
        self.lose = self.delay_invoice = False
        self.returned_revision = self.spec.revision
        self.after_start = lambda: None

    def identity(self):
        return self.spec

    def result(self):
        return dict(output="Synthetic evaluation", asks=[], working="", model=self.spec.model, tokens_in=10, tokens_out=4, cost=12)

    def begin(self, attempt):
        with self.db.reading() as read:
            assert tuple(read.execute("SELECT outcome FROM outgoing WHERE number=?", (attempt,)).fetchone()) == ("paused",)
            assert tuple(read.execute("SELECT maximum FROM evaluation_attempt WHERE id=?", (attempt,)).fetchone()) == (20,)
            assert tuple(read.execute("SELECT dispatch_state FROM evaluation_attempt WHERE id=?", (attempt,)).fetchone()) == ("started",)
        self.started.append(attempt)
        self.invoices[attempt] = Invoice(attempt, 1, "receipt1", self.spec.adapter + "-price1", "USD", 12, 12, True)
        self.after_start()
        if self.lose:
            raise TimeoutError("simulated missing acknowledgement")

    def invoke(self, attempt, call, output_limit):
        self.begin(attempt)
        return {"attempt": attempt, "actual": self.returned_revision, "answer": self.result(),
                "receipt": None if self.delay_invoice else self.invoices[attempt]}

    def decode(self, raw):
        return Observation(raw["attempt"], raw["actual"], raw["answer"], raw["receipt"])

    def billing(self, attempt):
        return self.invoices.get(attempt)


class AdapterB(AdapterA):
    spec = Identity("offline-b", "fixture-b", "gpt-6.1-terra", "revision-b7")

    def invoke(self, attempt, call, output_limit):
        self.begin(attempt)
        got = self.result()
        receipt = self.invoices[attempt]
        return ([self.returned_revision, attempt], (got["output"], got["asks"], got["working"], got["model"]),
                [got["tokens_in"], got["tokens_out"], got["cost"]],
                (receipt.receipt, receipt.revision, receipt.units, receipt.amount, receipt.final))

    def decode(self, raw):
        proof, output, usage, bill = raw
        result = dict(zip(("output", "asks", "working", "model", "tokens_in", "tokens_out", "cost"), (*output, *usage)))
        return Observation(proof[1], proof[0], result, Invoice(proof[1], bill[1], bill[0], "offline-b-price1", "USD", bill[2], bill[3], bill[4]))


def _call(scope, n=1, model="luna"):
    setting = dict(job="lead", model=model, effort="medium", instructions="Only invented evaluation.")
    return dict(**scope, **setting, version=version_fingerprint(**setting), step=f"{scope['turn']}/lead/{n}",
                material=["Invented material only."])


@pytest.fixture
def exercise(tmp_path, pg_stores, monkeypatch):
    db = pg_stores.new("records", None)
    book = records.Book("worker", db, tmp_path / "emergency.jsonl")
    monkeypatch.setattr(records, "_book", book)
    trial, owner = identifiers.new("job"), secrets.token_urlsafe(32)
    scope = dict(account=identifiers.new("user"), matter=identifiers.new("matter"), turn=identifiers.new("turn"))
    a, b = AdapterA(db), AdapterB(db)
    settings = tuple(Setting.for_call(adapter.spec, _call(scope, model=model),
                     price=adapter.spec.adapter + "-price1", evidence="c" * 64, maximum=20, total=40)
                     for adapter, model in ((a, "luna"), (b, "terra")))
    ledger = EvaluationLedger(book)
    evaluation = Evaluation(trial=trial, owner_proof=owner, maximum=40, ledger=ledger,
                            adapters={adapter.spec.adapter: adapter for adapter in (a, b)}, settings=settings)
    gateway = Gateway(tmp_path, evaluation=evaluation)
    return gateway, evaluation, ledger, trial, owner, scope, a, b, settings, db


def change(evaluation, owner, setting, action, expected):
    return evaluation.manage(action=action, role=setting.role, proof=owner, digest=setting.digest, expected=expected)


def approve(evaluation, owner, setting, expected=0):
    proposal = change(evaluation, owner, setting, "propose", expected)
    assert proposal["manifest"] == setting.manifest()
    assert change(evaluation, owner, setting, "approve", expected+1)["state"] == "approved"


def test_completed_reviewer_requires_original_current_approval_at_release(exercise, tmp_path):
    _, _, ledger, trial, owner, scope, a, b, (lead, _), db = exercise
    call = _call(scope, model="terra")
    call.update(job="reviewer", step=identifiers.step_name(scope["turn"], "review", 1, 1))
    call["version"] = version_fingerprint(**{name: call[name] for name in ("job", "model", "effort", "instructions")})
    reviewer = Setting.for_call(b.spec, call, price="offline-b-price1", evidence="c" * 64, maximum=20, total=40)
    evaluation = Evaluation(trial=trial, owner_proof=owner, maximum=40, ledger=ledger,
                            adapters={a.spec.adapter: a, b.spec.adapter: b}, settings=(lead, reviewer))
    gateway = Gateway(tmp_path, evaluation=evaluation)
    proof = dict(**scope, step=call["step"])
    approve(evaluation, owner, lead)
    gateway.call_model(**_call(scope))
    assert gateway.validate_step(**scope, step=_call(scope)["step"], job="lead")
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.validate_step(**proof, job="lead")
    approve(evaluation, owner, reviewer)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.validate_review(**proof)
    gateway.call_model(**call)
    assert gateway.validate_review(**proof)
    for wrong in ({"account": identifiers.new("user")}, {"matter": identifiers.new("matter")},
                  {"step": _call(scope)["step"]}):
        with pytest.raises(Failure, match="gateway.not_allowed"):
            gateway.validate_review(**(proof | wrong))
    change(evaluation, owner, reviewer, "withdraw", 2)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.validate_review(**proof)
    approve(evaluation, owner, reviewer, 3)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.validate_review(**proof)
    assert len(a.started) == len(b.started) == 1
    assert ledger.used(trial) == 24
    with db.reading() as read:
        assert read.execute("SELECT count(*) FROM outgoing").fetchone() == (2,)


def test_two_adapter_formats_current_approval_and_reconciliation(exercise):
    gateway, evaluation, ledger, trial, owner, scope, a, b, (first, second), db = exercise
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope))
    assert not a.started and not b.started
    approve(evaluation, owner, first)
    a.lose = True
    with pytest.raises(Failure, match="gateway.provider_temporary"):
        gateway.call_model(**_call(scope))
    original, = a.started
    assert ledger.used(trial) == 20
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope))
    assert a.started == [original]
    assert evaluation.resolve(attempt=original) == {"state": "accepted", "used": 12}
    revised = replace(a.invoices[original], revision=2, receipt="revision2", units=7, amount=7)
    a.invoices[original] = revised
    assert evaluation.resolve(attempt=original) == {"state": "accepted", "used": 7}
    assert evaluation.resolve(attempt=original) == {"state": "unchanged", "used": 7}
    a.invoices[original] = replace(revised, revision=1, receipt="receipt1", units=12, amount=12)
    assert evaluation.resolve(attempt=original) == {"state": "unchanged", "used": 7}
    approve(evaluation, owner, second, 2)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope, n=2))
    assert gateway.call_model(**_call(scope, 2, model="terra"))["model"] == b.spec.model
    assert len(b.started) == 1 and ledger.used(trial) == 19
    with db.reading() as read:
        assert read.execute("SELECT count(*) FROM outgoing").fetchone() == (2,)
        assert read.execute("SELECT count(*) FROM evaluation_setting").fetchone() == (4,)
        assert read.execute("SELECT at FROM outgoing WHERE number=?", (original,)).fetchone()[0] == \
               read.execute("SELECT at FROM evaluation_attempt WHERE id=?", (original,)).fetchone()[0]
        assert read.execute("SELECT count(*) FROM evaluation_charge WHERE attempt=?", (original,)).fetchone() == (2,)


def test_drift_revocation_and_denied_owner_proof(exercise):
    gateway, evaluation, ledger, trial, owner, scope, a, b, (first, second), db = exercise
    with pytest.raises(Failure, match="gateway.not_allowed"):
        change(evaluation, "x" * 32, first, "propose", 0)
    approve(evaluation, owner, first)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        change(evaluation, owner, first, "withdraw", 1)
    withheld = _call(scope)
    withheld["instructions"] += " Changed."
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**withheld)
    original = a.spec
    a.spec = replace(original, revision="different-actual")
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope))
    assert a.started == []
    a.spec = original
    a.returned_revision = "wrong-proof"
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope))
    # A discarded output still incurred this attributable synthetic expense.
    assert ledger.used(trial) == 12
    a.returned_revision = original.revision
    a.after_start = lambda: change(evaluation, owner, first, "withdraw", 2)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope, 2))
    assert ledger.used(trial) == 24
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope, 3))
    assert len(a.started) == 2 and b.started == []
    with db.reading() as read:
        assert read.execute("SELECT outcome FROM outgoing ORDER BY at").fetchall() == [("failed",), ("failed",)]


def test_withdrawal_after_response_validation_quarantines_before_h35_finality(exercise, monkeypatch):
    gateway, evaluation, ledger, trial, owner, scope, a, b, (first, second), db = exercise
    approve(evaluation, owner, first)
    complete = ledger.complete
    def withdraw(**fields):
        change(evaluation, owner, first, "withdraw", 2)
        return complete(**fields)
    monkeypatch.setattr(ledger, "complete", withdraw)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope))
    assert len(a.started) == 1 and ledger.used(trial) == 12
    with db.reading() as read:
        assert read.execute("SELECT outcome FROM outgoing").fetchall() == [("failed",)]


def test_pending_bill_holds_maximum_but_allows_matching_response(exercise, monkeypatch):
    gateway, evaluation, ledger, trial, owner, scope, a, b, (first, second), db = exercise
    approve(evaluation, owner, first)
    a.delay_invoice = True
    assert gateway.call_model(**_call(scope))["output"] == "Synthetic evaluation"
    assert ledger.used(trial) == 20
    assert gateway.call_model(**_call(scope, 2))["output"] == "Synthetic evaluation"
    assert ledger.used(trial) == 40
    with pytest.raises(Failure, match="access.allowance_used"):
        gateway.call_model(**_call(scope, 3))
    assert len(a.started) == 2
    first_attempt = a.started[0]
    assert evaluation.resolve(attempt=first_attempt)["used"] == 32
    # Conflicting same-revision evidence is disputed. It cannot free more capacity.
    a.invoices[first_attempt] = replace(a.invoices[first_attempt], amount=1)
    assert evaluation.resolve(attempt=first_attempt) == {"state": "disputed", "used": 40}
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope, 3))


def test_absent_intent_and_bounded_input_prevent_dispatch(exercise, monkeypatch):
    gateway, evaluation, ledger, trial, owner, scope, a, b, (first, second), db = exercise
    approve(evaluation, owner, first)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**(_call(scope) | {"material": ["x" * 65537]}))
    with monkeypatch.context() as patch:
        def unavailable(*args, **kwargs):
            raise Failure("records.unwritable")
        patch.setattr(db, "write", unavailable)
        with pytest.raises(Failure, match="records.unwritable"):
            gateway.call_model(**_call(scope))
    assert not a.started and not b.started and ledger.used(trial) == 0
    assert gateway.call_model(**_call(scope))["model"] == first.identity.model


def test_no_implicit_retry_and_individually_authorised_successor_after_terminal_bill(exercise):
    gateway, evaluation, ledger, trial, owner, scope, a, b, (first, second), db = exercise
    approve(evaluation, owner, first)
    a.lose = True
    with pytest.raises(Failure, match="gateway.provider_temporary"):
        gateway.call_model(**_call(scope))
    original, = a.started
    fields = dict(attempt=original, proof=owner, expected=2, digest=first.digest)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        evaluation.retry(**fields)
    assert evaluation.resolve(attempt=original) == {"state": "accepted", "used": 12}
    a.lose = False
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope))
    with pytest.raises(Failure, match="gateway.not_allowed"):
        evaluation.retry(**(fields | {"proof": "x" * 32}))
    with pytest.raises(Failure, match="gateway.not_allowed"):
        evaluation.retry(**(fields | {"digest": second.digest}))
    assert evaluation.retry(**fields) == {"state": "allowed"}
    assert evaluation.retry(**fields) == {"state": "allowed"}
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**(_call(scope) | {"material": ["Changed premise."]}))
    assert a.started == [original]
    assert gateway.call_model(**_call(scope))["cost"] == 12
    assert len(a.started) == 2 and a.started[1] != original and ledger.used(trial) == 24
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope))
    with pytest.raises(Failure, match="gateway.not_allowed"):
        evaluation.retry(**(fields | {"attempt": a.started[1]}))
    with pytest.raises(Failure, match="gateway.not_allowed"):
        evaluation.retry(**fields)
    with db.reading() as read:
        assert read.execute("SELECT previous FROM evaluation_attempt WHERE id=?", (a.started[1],)).fetchone() == (original,)
        assert read.execute("SELECT count(*) FROM evaluation_retry").fetchone() == (1,)
        assert read.execute("SELECT count(*) FROM outgoing").fetchone() == (2,)
        assert read.execute("SELECT count(*) FROM evaluation_charge WHERE attempt=?", (original,)).fetchone() == (1,)


def test_withdrawal_after_reserving_prevents_physical_start_and_releases_exposure(exercise, monkeypatch):
    gateway, evaluation, ledger, trial, owner, scope, a, b, (first, second), db = exercise
    approve(evaluation, owner, first)
    start = ledger.start
    # Withdraw after the gateway's final local check but before P12's
    # authoritative start transaction. The attempted old epoch is refused.
    def withdraw(trial, attempt):
        change(evaluation, owner, first, "withdraw", 2)
        start(trial, attempt)
    monkeypatch.setattr(ledger, "start", withdraw)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope))
    assert not a.started and ledger.used(trial) == 0
    with db.reading() as read:
        assert read.execute("SELECT size,outcome FROM outgoing").fetchall() == [(0, "refused")]
        original = read.execute("SELECT number FROM outgoing").fetchone()[0]
    fields = dict(attempt=original, proof=owner, expected=2, digest=first.digest)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        evaluation.retry(**fields)
    monkeypatch.setattr(ledger, "start", start)
    approve(evaluation, owner, first, 3)
    fields["expected"] = 5
    assert evaluation.retry(**fields) == {"state": "allowed"}
    change(evaluation, owner, first, "withdraw", 5)
    approve(evaluation, owner, first, 6)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope))
    assert not a.started and ledger.used(trial) == 0
    fields["expected"] = 8
    assert evaluation.retry(**fields) == {"state": "allowed"}
    assert gateway.call_model(**_call(scope))["cost"] == 12
    assert len(a.started) == 1 and ledger.used(trial) == 12
    with db.reading() as read:
        assert read.execute("SELECT previous FROM evaluation_attempt WHERE id=?", (a.started[0],)).fetchone() == (original,)
        assert read.execute("SELECT amount FROM evaluation_charge WHERE attempt=?", (original,)).fetchone() == (0,)
        assert read.execute("SELECT count(*) FROM evaluation_retry").fetchone() == (2,)


def test_finality_missed_and_recreated_owner_do_not_authorise_new_dispatch(exercise):
    gateway, evaluation, ledger, trial, owner, scope, a, b, (first, second), db = exercise
    approve(evaluation, owner, first)
    recreated = Evaluation(trial=trial, owner_proof="x" * 32, maximum=40, ledger=ledger,
                           adapters={a.spec.adapter: a}, settings=(first,))
    with pytest.raises(Failure, match="gateway.not_allowed"):
        change(recreated, "x" * 32, first, "withdraw", 2)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        recreated.call(**_call(scope))
    a.lose = True
    with pytest.raises(Failure, match="gateway.provider_temporary"):
        gateway.call_model(**_call(scope))
    attempt, = a.started
    with clock.set_to(clock.now() + timedelta(seconds=61)):
        assert evaluation.resolve(attempt=attempt) == {"state": "disputed", "used": 20}
        with pytest.raises(Failure, match="gateway.not_allowed"):
            gateway.call_model(**_call(scope, 2))
    assert a.started == [attempt]


def test_increased_or_reopened_final_bill_disputes_trial(exercise):
    gateway, evaluation, ledger, trial, owner, scope, a, b, (first, second), db = exercise
    approve(evaluation, owner, first)
    assert gateway.call_model(**_call(scope))["cost"] == 12
    attempt, = a.started
    a.invoices[attempt] = replace(a.invoices[attempt], revision=2, receipt="higher", units=15, amount=15)
    assert evaluation.resolve(attempt=attempt) == {"state": "disputed", "used": 20}
    with db.reading() as read:
        assert read.execute("SELECT amount FROM evaluation_charge WHERE attempt=?", (attempt,)).fetchall() == [(12,)]
        saved = json.loads(read.execute("SELECT conflict FROM evaluation_attempt WHERE id=?", (attempt,)).fetchone()[0])
        assert saved["reason"] == "reopened-final" and saved["amount"] == 15
    with pytest.raises(Failure, match="gateway.not_allowed"):
        gateway.call_model(**_call(scope, 2))
    assert a.started == [attempt]


def test_target_restore_reconciles_same_original_bill_without_renewing_approval(target, tmp_path, monkeypatch):
    cluster, key, accounts, kept, store, body, receipt, session = target
    book = records._book
    a = AdapterA(book._database)
    scope = dict(account=body["account"], matter=receipt["matter"], turn=receipt["turn"])
    first = Setting.for_call(a.spec, _call(scope), price="offline-a-price1", evidence="d" * 64, maximum=20, total=40)
    trial, owner = identifiers.new("job"), secrets.token_urlsafe(32)
    def make(ledger):
        return Evaluation(trial=trial, owner_proof=owner, maximum=40, ledger=ledger, adapters={a.spec.adapter: a}, settings=(first,))
    ledger = EvaluationLedger(book)
    evaluation = make(ledger)
    approve(evaluation, owner, first)
    assert evaluation.call(**_call(scope))["cost"] == 12 and ledger.used(trial) == 12
    original, = a.started
    files, package, bkey = tmp_path / "files", tmp_path / "package", Key.new()
    _attach(cluster, files, key, receipt["matter"])
    publish(cluster, package, bkey, files, lambda: {})
    a.invoices[original] = replace(a.invoices[original], revision=2, receipt="corrected", units=7, amount=7)
    assert evaluation.resolve(attempt=original) == {"state": "accepted", "used": 7}
    recovered, _ = restore(cluster, package, bkey)
    with closing(Book.on_target("worker", recovered.target("records"), tmp_path)) as recovered_book:
        fresh_ledger = EvaluationLedger(recovered_book)
        restarted = make(fresh_ledger)
        assert change(restarted, owner, first, "inspect", 0)["state"] == "withdrawn"
        with pytest.raises(Failure, match="gateway.not_allowed"):
            restarted.call(**_call(scope, 2))
        assert restarted.resolve(attempt=original) == {"state": "accepted", "used": 7}
        assert restarted.resolve(attempt=original) == {"state": "unchanged", "used": 7}
        with recovered_book._database.reading() as db:
            assert db.execute("SELECT count(*) FROM outgoing").fetchone() == (1,)
            assert db.execute("SELECT count(*) FROM evaluation_attempt").fetchone() == (1,)
            assert db.execute("SELECT count(*) FROM evaluation_charge").fetchone() == (2,)
            approved_at, withdrawn_at = db.execute("SELECT at FROM evaluation_setting WHERE revision IN (2,3) ORDER BY revision").fetchall()
            assert approved_at == withdrawn_at
    assert a.started == [original]


@pytest.mark.browser
@pytest.mark.parametrize("marker,adapter_type,label", [
    ("KITE-44. The designer says the account was repaid. Please identify the missing record.", AdapterA, "M3"),
    ("INDIGO-27. The later rate offer is unsigned. Please identify the missing record.", AdapterB, "M4"),
])
def test_s5_browser_evaluation_held_then_scoped_approval(disk, marker, adapter_type, label, monkeypatch):
    folder, _, accounts, kept, store, book = disk
    adapter = adapter_type(book._database)
    result = adapter.result() | {"output": hand_in("Scripted evaluation only. A missing record would need confirmation.")}
    monkeypatch.setattr(adapter, "result", lambda: result)
    reader = (AdapterB if adapter_type is AdapterA else AdapterA)(book._database)
    assessment = reader.result() | {"output": json.dumps(dict(mode="neutral", outcome="pass",
                                        findings="A request to identify and obtain a missing record; no substantive conclusion.", objections=[]))}
    monkeypatch.setattr(reader, "result", lambda: assessment)
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, outside, errors = browser_sign_in(address, browser)
        if label == "M4":
            page.set_viewport_size({"width": 390, "height": 844})
        write(page, marker)
        expect(page.locator(".yours .words")).to_have_text([marker])
        matter = page.url.partition("#")[2]
        with kept._database.reading() as db:
            owner, turn = db.execute("SELECT account,id FROM turn WHERE matter=?", (matter,)).fetchone()
        source = LibraryStandIn(store)
        call = dict(**vars(LEAD), account=owner, matter=matter, turn=turn,
                    tools=Tools(source, Calculations(store), store).offered, shape=json.dumps(schema_of(HAND_IN), ensure_ascii=False))
        # The lead's own instructions and tools take more than the 64 KB that a trial allows unless it says otherwise.
        setting = Setting.for_call(adapter.spec, call, price=adapter.spec.adapter + "-price1", evidence="d" * 64, maximum=20, total=40, input_limit=131072)
        review_call = dict(**vars(REVIEWER), account=owner, matter=matter, turn=turn,
                           tools=Tools(source, Calculations(store), store).review_offered, shape=json.dumps(schema_of(ASSESSMENT)))
        review_setting = Setting.for_call(reader.spec, review_call, price=reader.spec.adapter + "-price1",
                                          evidence="e" * 64, maximum=20, total=40)
        trial, proof = identifiers.new("job"), secrets.token_urlsafe(32)
        ledger = EvaluationLedger(book)
        evaluation = Evaluation(trial=trial, owner_proof=proof, maximum=40, ledger=ledger,
                                adapters={adapter.spec.adapter: adapter, reader.spec.adapter: reader}, settings=(setting, review_setting))
        gateway = Gateway(folder, evaluation=evaluation)
        runner = Runner(store, Engine(store, gateway, source, Checks(store), GoOn(store), reviewer=gateway), wait=0)
        before = change(evaluation, proof, setting, "inspect", 0)
        assert before["state"] == "unavailable"
        assert before["manifest"] == setting.manifest()
        approve(evaluation, proof, setting)
        approve(evaluation, proof, review_setting)
        assert change(evaluation, proof, setting, "withdraw", 2)["state"] == "withdrawn"
        runner.next_work().do()
        expect(page.locator("#doing")).to_contain_text("paused")
        expect(page.locator(".nms .reply")).to_have_count(0)
        _screenshot(page, "S5-" + label + "-withdrawn")
        assert not adapter.started and not reader.started and ledger.used(trial) == 0
        approve(evaluation, proof, setting, 3)
        if label == "M4":
            change(evaluation, proof, review_setting, "withdraw", 2)
        page.get_by_role("button", name="Continue", exact=True).click()
        expect(page.get_by_role("button", name="Stop", exact=True)).to_be_visible()
        runner.next_work().do()
        if label == "M4":
            expect(page.locator("#doing")).to_contain_text("paused")
            expect(page.locator(".nms .reply")).to_have_count(0)
            assert len(adapter.started) == 1 and not reader.started and ledger.used(trial) == 12
            _screenshot(page, "S5-M4-review-withdrawn")
            approve(evaluation, proof, review_setting, 3)
            page.get_by_role("button", name="Continue", exact=True).click()
            expect(page.get_by_role("button", name="Stop", exact=True)).to_be_visible()
            runner.next_work().do()
        expect(page.locator(".nms .reply")).to_contain_text("Scripted evaluation only")
        page.reload()
        expect(page.locator(".yours .words")).to_have_text([marker])
        expect(page.locator(".nms .reply")).to_have_count(1)
        _screenshot(page, "S5-" + label + "-recovered")
        assert len(adapter.started) == len(reader.started) == 1 and ledger.used(trial) == 24
        assert not outside and not errors
        context.close()
