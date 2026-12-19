"""Real P12 cumulative synthetic provider receipt projected through H72 into P2."""
from dataclasses import replace

from nm.front_door.allowance_cards import H72
from nm.gateway import Gateway
from nm.gateway.evaluation import Evaluation, Setting
from tests.front_door.test_s26_allowance import position  # noqa: F401 (fixture)
from tests.gateway.test_s5_evaluation import _call, approve, exercise  # noqa: F401 (fixture)


def test_it26_p12_cumulative_actual_receipt_changes_p2_total_without_user_debit(position, exercise, tmp_path):
    allowance, account, _, _, _ = position
    _, _, ledger, trial, owner, scope, adapter, _, _, _ = exercise
    scope = scope | {"account": account}
    setting = Setting.for_call(adapter.spec, _call(scope), price="offline-a-price1", evidence="c" * 64, maximum=20, total=40)
    ledger._apply_actual = H72.uses("apply", allowance.apply_actual)
    evaluation = Evaluation(trial=trial, owner_proof=owner, maximum=40, ledger=ledger,
                            adapters={adapter.spec.adapter: adapter}, settings=(setting,))
    gateway = Gateway(tmp_path, evaluation=evaluation)
    approve(evaluation, owner, setting)
    before = allowance.balance(account)
    gateway.call_model(**_call(scope))
    attempt, = adapter.started
    assert ledger.actual_position(trial, attempt)["amount"] == 12
    with allowance._database.reading() as db:
        assert allowance._expense_totals(db, account)["known"] == 12
    adapter.invoices[attempt] = replace(adapter.invoices[attempt], revision=2, receipt="invented-downward-revision", units=7, amount=7)
    assert evaluation.resolve(attempt=attempt)["state"] == "accepted"
    assert evaluation.resolve(attempt=attempt)["state"] == "unchanged"
    with allowance._database.reading() as db:
        assert allowance._expense_totals(db, account) == {"known": 7, "pending": 0, "disputed": 0}
    assert allowance.balance(account) == before
