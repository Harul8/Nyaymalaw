"""P5 account-parent closure: one combined protected position is required."""
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from threading import Barrier

import pytest

from nm import matter_store
from nm.matter_store.shape import NAME, SHAPE
from nm.matter_store.store import MatterStore
from nm.shared import clock, database, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key
from tests.test_s18_p5_core import _body, _prepare, case, independent  # noqa: F401


def _protect(witness, account, closure, key):
    assert closure["phase"] == "frozen"
    payload = json.loads(closure["protection"])
    # P2 owns the true trial-mark transition. This is an explicitly invented
    # receipt carrying both components in one independent commit.
    access = {"removed_identity": True, "trial_mark": key.fingerprint("invented trial mark", account),
              "trial_expires": clock.written(clock.read(payload["freeze"]).replace(year=clock.read(payload["freeze"]).year + 1))}
    return witness.commit("account-denial/" + account, 0, closure["operation"],
                          {"kind": "account_close", "matter_store": payload, "access": access})


def test_account_closure_precedes_new_intake_preserves_earlier_child_deadline_and_requires_combined_receipt(case, monkeypatch):
    kept, key, store, witness = case
    owner, sibling_account = identifiers.new("user"), identifiers.new("user")
    old_body = _body(owner, "Earlier archived matter")
    with clock.set_to(datetime(2024, 2, 29, 12, 0, tzinfo=clock.INDIA)):
        old = store.send(**old_body)
    assert store.archive_due(due=identifiers.new("job"))["archived"] == 1
    another_body = _body(owner, "Current matter")
    current = store.send(**another_body)
    sibling = store.send(**_body(sibling_account, "Unrelated account"))
    prepare = _prepare(store, key, owner, old["matter"])
    first_freeze = clock.now()
    with clock.set_to(first_freeze), monkeypatch.context() as fault:
        def fail(*args):
            raise Failure("store.write_failed")
        fault.setattr(witness, "commit", fail)
        pending = store.delete_confirm(**prepare)
    assert pending["phase"] == "frozen"
    assert witness.replay(prepare["operation"]) is None
    close_op = identifiers.new("request")
    with clock.set_to(first_freeze + timedelta(days=1)):
        frozen = store.freeze_account(account=owner, operation=close_op, generation=7)
        assert frozen["phase"] == "frozen" and frozen["deadline"] == clock.written(first_freeze + timedelta(days=31))
    children = {one["matter"]:one for one in json.loads(frozen["protection"])["children"]}
    assert children[old["matter"]]["deadline"] == pending["deadline"]
    assert children[current["matter"]]["deadline"] == frozen["deadline"]
    assert store.account_status(account=owner, operation=close_op) == frozen
    for action in (lambda: store.send(**_body(owner, "Forbidden new work")),
                   lambda: store.send(**old_body), lambda: store.send(**another_body),
                   lambda: store.open(account=owner, matter=current["matter"]),
                   lambda: store.list(account=owner),
                   lambda: store.delete_status(account=owner, operation=prepare["operation"])):
        with pytest.raises(Failure, match="access.not_yours"):
            action()
    assert store.open(account=sibling_account, matter=sibling["matter"])["entries"][0]["words"] == "Unrelated account"
    assert witness.read("account-denial/" + owner) is None
    _protect(witness, owner, frozen, key)
    # The independent receipt was durable before local acceptance; a lost
    # response or restart may query the same operation, never grant another.
    accepted = store.account_status(account=owner, operation=close_op)
    assert accepted["phase"] == "accepted" and accepted["deadline"] == frozen["deadline"]
    assert store.accept_account(account=owner, operation=close_op) == accepted
    assert store.freeze_account(account=owner, operation=close_op, generation=7) == accepted
    with pytest.raises(Failure, match="access.not_yours"):
        store.freeze_account(account=owner, operation=identifiers.new("request"), generation=8)
    with pytest.raises(Failure, match="access.not_yours"):
        store.account_status(account=sibling_account, operation=close_op)
    with kept._database.reading() as db:
        for table in ("matter", "turn", "request", "request_scope", "browser_view", "paper_intake", "account_dispatch", "deletion_intent"):
            assert db.execute(f"SELECT count(*) FROM {table} WHERE account=?", (owner,)).fetchone()[0] == 0
        mark = key.fingerprint("deleted request", owner, old_body["request"])
        assert db.execute("SELECT deadline FROM denied_request WHERE fingerprint=?", (mark,)).fetchone()[0] == pending["deadline"]
    assert store.open(account=sibling_account, matter=sibling["matter"])["entries"][0]["words"] == "Unrelated account"


def test_closure_and_concurrent_new_intake_are_serialized(case):
    kept, key, store, witness = case
    owner, sibling_account = identifiers.new("user"), identifiers.new("user")
    original = store.send(**_body(owner, "Before closure"))
    sibling = store.send(**_body(sibling_account, "Not closing"))
    body = _body(owner, "Racing new matter")
    op = identifiers.new("request")
    gate = Barrier(2, timeout=10)

    def submit():
        gate.wait()
        try:
            return store.send(**body)
        except Failure as error:
            assert error.code in ("access.not_yours", "store.busy")
            return None

    def freeze():
        gate.wait()
        return store.freeze_account(account=owner, operation=op, generation=2)

    with ThreadPoolExecutor(max_workers=2) as pool:
        new, closing = pool.submit(submit), pool.submit(freeze)
        raced = new.result(timeout=15)
        try:
            frozen = closing.result(timeout=15)
        except Failure as error:
            assert error.code == "store.busy"
            frozen = store.freeze_account(account=owner, operation=op, generation=2)
    children = {child["matter"] for child in json.loads(frozen["protection"])["children"]}
    assert original["matter"] in children
    if raced is not None:
        assert raced["matter"] in children
    _protect(witness, owner, frozen, key)
    assert store.accept_account(account=owner, operation=op)["phase"] == "accepted"
    with pytest.raises(Failure, match="access.not_yours"):
        store.send(**body)
    assert store.open(account=sibling_account, matter=sibling["matter"])["entries"][0]["words"] == "Not closing"
    with kept._database.reading() as db:
        assert db.execute("SELECT count(*) FROM matter WHERE account=?", (owner,)).fetchone()[0] == 0


def test_old_restore_twice_denies_closed_account_even_when_its_later_matter_never_existed_at_cutoff(tmp_path, independent):
    key = Key.new()
    live, cutoff = tmp_path / "live", tmp_path / "cutoff"
    live.mkdir()
    cutoff.mkdir()
    database.create(live / NAME, SHAPE, key)
    owner, other = identifiers.new("user"), identifiers.new("user")
    old_body = _body(owner, "Earlier matter")
    with closing(MatterStore.in_folder(live, key, positions=independent)) as kept:
        store = matter_store.asked_by_card(kept)
        old = store.send(**old_body)
        sibling = store.send(**_body(other, "Surviving other account"))
    database.copy_whole(live / NAME, cutoff / NAME)
    later_body = _body(owner, "Post-cutoff matter")
    op = identifiers.new("request")
    with closing(MatterStore.in_folder(live, key, positions=independent)) as kept:
        store = matter_store.asked_by_card(kept)
        later = store.send(**later_body)
        frozen = store.freeze_account(account=owner, operation=op, generation=4)
        assert {row["matter"] for row in json.loads(frozen["protection"])["children"]} == {old["matter"], later["matter"]}
        _protect(independent, owner, frozen, key)
        # Lose the host between independent success and the local application.
    for number in range(2):
        restored = tmp_path / f"restored-{number}"
        restored.mkdir()
        database.copy_whole(cutoff / NAME, restored / NAME)
        with closing(MatterStore.in_folder(restored, key, positions=independent, restored=True)) as kept:
            store = matter_store.asked_by_card(kept)
            for body in (old_body, later_body, _body(owner, "Brand new forbidden matter")):
                with pytest.raises(Failure, match="access.not_yours"):
                    store.send(**body)
            assert store.account_status(account=owner, operation=op)["phase"] == "accepted"
            assert store.account_status(account=owner, operation=op)["deadline"] == frozen["deadline"]
            assert store.open(account=other, matter=sibling["matter"])["entries"][0]["words"] == "Surviving other account"
            with kept._database.reading() as db:
                assert db.execute("SELECT count(*) FROM matter WHERE account=?", (owner,)).fetchone()[0] == 0
