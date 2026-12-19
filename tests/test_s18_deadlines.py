"""S18 original-cutoff maintenance. All examples are invented."""
from contextlib import closing
from datetime import datetime, timedelta

import pytest

from nm import installation, matter_store
from nm.front_door.accounts import Accounts, NAME as ACCOUNTS
from nm.front_door.door import Door, Parts
from nm.matter_store.shape import NAME as MATTERS
from nm.shared import clock, database, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.protected_position import Positions
from nm.web_page.public import INVENTED_DEMONSTRATION
from standins.gateway import Scripted
from tests.registered import register
from tests.test_s18_p5_core import _body, _prepare, case, independent  # noqa: F401

F = datetime(2024, 2, 29, 12, tzinfo=clock.INDIA)
EMAIL = "invented-deadline@example.test"
PASSWORD = "riverfoot42"


def test_matter_original_cutoff_hides_receipt_even_during_protection_failure(case, monkeypatch):
    kept, key, store, witness = case
    owner = identifiers.new("user")
    with clock.set_to(F):
        body = _body(owner, "Invented frozen target")
        target = store.send(**body)
        survivor = store.send(**_body(owner, "Sibling remains"))
        cancelled = _prepare(store, key, owner, survivor["matter"])
        assert store.delete_cancel(**cancelled)["phase"] == "cancelled"
        abandoned = _prepare(store, key, owner, survivor["matter"])
        prepared = _prepare(store, key, owner, target["matter"])
        original = witness.commit
        def interrupted(*args):
            raise Failure("store.busy")
        monkeypatch.setattr(witness, "commit", interrupted)
        frozen = store.delete_confirm(**prepared)
        assert frozen["phase"] == "frozen"
        assert frozen["deadline"] == clock.written(F + timedelta(days=30))
    with clock.set_to(F + timedelta(days=30, microseconds=-1)):
        assert store.delete_status(account=owner, operation=prepared["operation"]) == frozen
        assert store.maintain_deletions(due=identifiers.new("job")) == {"archived": 0, "expired": 2, "pending": 1}
        with pytest.raises(Failure, match="access.not_yours"):
            store.delete_status(account=owner, operation=abandoned["operation"])
    with clock.set_to(F + timedelta(days=30)):
        for retry in (lambda: store.delete_status(account=owner, operation=prepared["operation"]),
                      lambda: store.delete_confirm(**prepared), lambda: store.delete_cancel(**prepared),
                      lambda: store.send(**body)):
            with pytest.raises(Failure, match="access.not_yours"):
                retry()
        assert store.delete_pending(account=owner, browser=prepared["browser"]) == {"receipts": []}
        assert store.maintain_deletions(due=identifiers.new("job"))["pending"] == 1
        assert store.open(account=owner, matter=survivor["matter"])["entries"][0]["words"] == "Sibling remains"
        monkeypatch.setattr(witness, "commit", original)
        assert store.maintain_deletions(due=identifiers.new("job"))["pending"] == 0
        assert witness.read("matter-denial/" + target["matter"]).payload["deadline"] == frozen["deadline"]
        with kept._database.reading() as db:
            assert db.execute("SELECT count(*) FROM matter WHERE id=?", (target["matter"],)).fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM deletion_intent WHERE phase='accepted'").fetchone()[0] == 1
    with clock.set_to(F.replace(year=2025, day=28)):
        assert store.maintain_deletions(due=identifiers.new("job"))["archived"] == 1


@pytest.mark.parametrize("backend", ["sqlite", "postgres"])
def test_account_maintenance_closure_expiry_and_no_trial_revival(tmp_path, request, monkeypatch, backend):
    folder = tmp_path / "live"
    key = installation.make_store(folder)
    old = tmp_path / "old"
    old.mkdir()
    with closing(Positions.make(tmp_path / "independent.db", Key.new())) as witness:
        opts = dict(anyone=True, claims=lambda: INVENTED_DEMONSTRATION, positions=witness)
        if backend == "sqlite":
            accounts = Accounts.in_folder(folder, key, **opts)
            kept = matter_store.open_store(folder, key, positions=witness)
        else:
            pg = request.getfixturevalue("pg_stores")
            accounts = Accounts(pg.new("accounts", key), key, **opts)
            kept = matter_store.MatterStore(pg.new("matters", key), key, positions=witness)
        with closing(accounts), closing(kept), clock.set_to(F):
            access = accounts.email_access()
            access.register(EMAIL, PASSWORD, PASSWORD, "loopback")
            session = access.sign_in(EMAIL, PASSWORD, "", "loopback", "").session
            owner = accounts.who(session)
            register(accounts, session)
            store = matter_store.asked_by_card(kept)
            body = _body(owner, "Invented account matter")
            matter = store.send(**body)
            if backend == "sqlite":
                from tests.front_door.test_s18_p2_closure import _live_backup
                _live_backup(folder / ACCOUNTS, old / ACCOUNTS)
                _live_backup(folder / MATTERS, old / MATTERS)
            door = Door(Parts(store, accounts, Scripted().who_is, lambda: {}, frozenset({"http://localhost"}), email_access=lambda:access))
            other_session = accounts.enter("google", "invented-sibling", "invented-sibling@example.test",
                                           issuer="https://invented.example.test", confirmed=True)
            other = accounts.who(other_session)
            register(accounts, other_session)
            unrelated = store.send(**_body(other, "Unrelated preparation"))
            view = store.view_open(account=other, browser=accounts.page_value(other_session), matter=unrelated["matter"],
                                   operation=identifiers.new("request"))["view"]
            selection = identifiers.new("request")
            assert door.delete_prepare(account=other, session=other_session, operation=selection, matter=unrelated["matter"],
                                       revision=1, view=view)["phase"] == "prepared"
            operation = identifiers.new("request")
            prepared = door.closure_prepare(account=owner, session=session, operation=operation)
            assert door.closure_cancel(account=owner, session=session, operation=operation, challenge=prepared["challenge"])["phase"] == "cancelled"
            operation = identifiers.new("request")
            prepared = door.closure_prepare(account=owner, session=session, operation=operation)
            proof = door.security_request(account=owner, session=session, operation=identifiers.new("request"), action="close_proof",
                                          expected=prepared["expected"], fields={"target": operation, "challenge":prepared["challenge"]}, password=PASSWORD)
            original = witness.commit
            def interrupted(scope, expected, operation, payload):
                if scope.startswith("account-denial/"):
                    raise Failure("store.busy")
                return original(scope, expected, operation, payload)
            monkeypatch.setattr(witness, "commit", interrupted)
            frozen = door.confirm_fresh_proof(owner, session, proof)["closure"]
            assert frozen["phase"] == "frozen"
            assert frozen["deadline"] == clock.written(F + timedelta(days=30))
            at = F + timedelta(days=30)
            with clock.set_to(at - timedelta(microseconds=1)):
                assert door.closure_status(operation=operation, token=prepared["token"]) == frozen
            with clock.set_to(at):
                for action in (lambda: door.closure_status(operation=operation, token=prepared["token"]),
                               lambda: store.account_status(account=owner, operation=operation),
                               lambda: store.send(**body)):
                    with pytest.raises(Failure, match="access.not_yours"):
                        action()
                accounts.closure.maintain(store)
                assert accounts.who(session) is None
                with accounts._database.reading() as db:
                    assert db.execute("SELECT phase FROM account_closure WHERE operation=?", (operation,)).fetchone()[0] == "frozen"
                    assert db.execute("SELECT count(*) FROM account_closure WHERE phase='cancelled'").fetchone()[0] == 0
                    assert db.execute("SELECT count(*) FROM closure_callback").fetchone()[0] == 0
                    assert db.execute("SELECT count(*) FROM deletion_selection WHERE operation=?", (selection,)).fetchone()[0] == 0
                    assert db.execute("SELECT count(*) FROM account WHERE id=?", (other,)).fetchone()[0] == 1
                assert store.maintain_deletions(due=identifiers.new("job"))["expired"] == 1
                assert store.open(account=other, matter=unrelated["matter"])["entries"][0]["words"] == "Unrelated preparation"
                monkeypatch.setattr(witness, "commit", original)
                accounts.closure.maintain(store)
                assert witness.read("account-denial/" + owner).payload["access"]["deadline"] == clock.written(at)
                with accounts._database.reading() as db:
                    assert db.execute("SELECT 1 FROM account WHERE id=?", (owner,)).fetchone() is None
                    assert db.execute("SELECT count(*) FROM closed_trial_mark").fetchone()[0] == 1
                with pytest.raises(Failure, match="access.not_yours"):
                    door.closure_status(operation=operation,token=prepared["token"])
            anniversary = F.replace(year=2025, day=28)
            trial_scope = "trial/" + accounts._address(EMAIL)
            with clock.set_to(anniversary - timedelta(microseconds=1)):
                accounts.closure.maintain(store)
                assert witness.read(trial_scope).payload["expires"] == clock.written(anniversary)
                with accounts._database.reading() as db:
                    assert db.execute("SELECT count(*) FROM closed_trial_mark").fetchone()[0] == 1
            with clock.set_to(anniversary):
                accounts.closure.maintain(store)
                assert witness.read(trial_scope) is None
                assert witness.read("account-denial/" + owner) is not None
                with accounts._database.reading() as db:
                    assert db.execute("SELECT count(*) FROM closed_trial_mark").fetchone()[0] == 0
                new = accounts.enter("google","invented-new-subject",EMAIL,issuer="https://invented.example.test",confirmed=True)
                register(accounts,new)
                new_owner = accounts.who(new)
                assert accounts.allowance.balance(new_owner)["available"] == 100
            if backend == "sqlite":
                with clock.set_to(anniversary + timedelta(days=1)), closing(Accounts.in_folder(old, key, **opts)) as restored, \
                        closing(matter_store.MatterStore.in_folder(old, key, positions=witness, restored=True)) as restored_kept:
                    restored_store = matter_store.asked_by_card(restored_kept)
                    assert restored.who(session) is None
                    with pytest.raises(Failure, match="access.not_yours"):
                        restored_store.open(account=owner, matter=matter["matter"])
                    with pytest.raises(Failure, match="access.not_yours"):
                        restored.closure.lookup(operation, prepared["token"])
                    assert witness.read(trial_scope).payload["account"] == new_owner
