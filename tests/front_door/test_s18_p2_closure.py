"""S18 combined closure, fresh proof and older access copy."""
from contextlib import closing
from datetime import datetime, timedelta
import sqlite3

import pytest

from nm import installation, matter_store
from nm.front_door.accounts import Accounts, NAME, SHAPE
from nm.front_door.door import Door, Parts
from nm.shared import clock, database, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.protected_position import Positions
from nm.web_page.public import INVENTED_DEMONSTRATION
from standins.gateway import Scripted
from tests.registered import register


EMAIL = "invented-closure@example.test"
PASSWORD = "riverfoot42"
ISSUER = "https://invented.example.test"


def _live_backup(source, destination):
    # Capture committed WAL contents of the still-open disposable stores.
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as reader, closing(sqlite3.connect(destination)) as writer:
        reader.backup(writer)
        assert writer.execute("PRAGMA integrity_check").fetchone() == ("ok",)


@pytest.mark.parametrize("lost", [False, True])
def test_combined_closure_is_terminal_with_anonymous_trial_and_old_restore(tmp_path, monkeypatch, lost):
    folder = tmp_path / "live"
    key = installation.make_store(folder)
    old = tmp_path / "old"
    old.mkdir()
    conflict = tmp_path / "conflict"
    conflict.mkdir()
    with closing(Positions.make(tmp_path / "independent.db", Key.new())) as witness:
        opts = dict(anyone=True, claims=lambda: INVENTED_DEMONSTRATION, positions=witness)
        with clock.set_to(datetime(2024, 2, 29, 12, tzinfo=clock.INDIA)):
            with closing(Accounts.in_folder(folder, key, **opts)) as accounts, closing(matter_store.open_store(folder,key,positions=witness)) as kept:
                access = accounts.email_access()
                access.register(EMAIL, PASSWORD, PASSWORD, "loopback")
                secret = access.sign_in(EMAIL, PASSWORD, "", "loopback", "").session
                account = accounts.who(secret)
                assert register(accounts, secret)["state"] == "active"
                sibling_secret = accounts.enter("google", "unrelated-person", "other-closure@example.test", confirmed=True, issuer=ISSUER)
                sibling = accounts.who(sibling_secret)
                assert register(accounts, sibling_secret)["state"] == "active"
                accounts._database.write(lambda db: db.execute("INSERT INTO actual_expense_total VALUES (?,7,1)", (account,)))
                store = matter_store.asked_by_card(kept)
                saved = store.send(account=account, matter="new", words="Invented matter", request=identifiers.new("request"), expected_revision=0)
                door = Door(Parts(store, accounts, Scripted().who_is, lambda:{}, frozenset({"http://localhost"}),email_access=lambda:access))
                _live_backup(folder / NAME, old / NAME)
                _live_backup(folder / NAME, conflict / NAME)
                with closing(sqlite3.connect(old / NAME)) as snapshot:
                    assert snapshot.execute("SELECT count(*) FROM account WHERE id IN (?,?)", (account, sibling)).fetchone() == (2,)
                    assert snapshot.execute("SELECT known,unresolved FROM actual_expense_total WHERE account=?", (account,)).fetchone() == (7,1)
                operation = identifiers.new("request")
                prepared = door.closure_prepare(account=account, session=secret, operation=operation)
                challenge = prepared["challenge"]
                wrong = identifiers.new("request")
                accounts.security.request(account,secret,operation=wrong,expected=prepared["expected"],action="close_proof",fields={},password=PASSWORD,available=("password",))
                with pytest.raises(Failure):
                    door.closure_confirm(account=account,session=secret,operation=operation,challenge=challenge,proof=wrong)
                proof = identifiers.new("request")
                proof_result = door.security_request(account=account,session=secret,operation=proof,expected=prepared["expected"],action="close_proof",
                    fields={"target":operation,"challenge":challenge},password=PASSWORD)
                commit = witness.commit
                if lost:
                    def lost_ack(scope, expected, operation, payload):
                        result = commit(scope,expected,operation,payload)
                        if scope.startswith("account-denial/"):
                            raise Failure("store.busy")
                        return result
                    monkeypatch.setattr(witness,"commit",lost_ack)
                receipt = door.confirm_fresh_proof(account,secret,proof_result)["closure"]
                assert receipt["phase"] == ("frozen" if lost else "accepted")
                assert accounts.who(secret) is None
                with pytest.raises(Failure):
                    store.conversation(account=account,matter=saved["matter"])
                monkeypatch.setattr(witness,"commit",commit)
                receipt = door.closure_status(operation=operation,token=prepared["token"])
                assert receipt["phase"] == "accepted"
                assert receipt["deadline"] == clock.written(clock.now()+timedelta(days=30))
                combined = witness.read("account-denial/"+account)
                assert combined.payload["access"]["freeze"] == combined.payload["matter_store"]["freeze"]
                for scope in (f"allowance/{account}", f"activation/{account}", f"account-security/{account}", "matter-denial/" + saved["matter"]):
                    with pytest.raises(Failure, match="access.not_yours"):
                        witness.commit(scope, 0, identifiers.new("request"), {"account": account, "stale": True})
                    assert witness.read(scope) is None
                trial_scope = "trial/" + accounts._address(EMAIL)
                with pytest.raises(Failure, match="access.not_yours"):
                    witness.commit(trial_scope, witness.read(trial_scope).sequence, identifiers.new("request"), {"account": account})
                assert witness.read("trial/"+accounts._address(EMAIL)).payload == {"version":1,"expires":clock.written(datetime(2025,2,28,12,tzinfo=clock.INDIA))}
                with accounts._database.reading() as db:
                    assert not db.execute("SELECT 1 FROM account WHERE id=?",(account,)).fetchone()
                    assert not db.execute("SELECT 1 FROM actual_expense_total WHERE account=?", (account,)).fetchone()
                    assert db.execute("SELECT count(*) FROM closed_trial_mark").fetchone()[0] == 1
            with closing(Accounts.in_folder(old,key,**opts)) as restored:
                assert restored.who(secret) is None
                with pytest.raises(Failure):
                    restored.email_access().sign_in(EMAIL,PASSWORD,"","loopback","")
                new = restored.enter("google","new-subject",EMAIL,confirmed=True,issuer=ISSUER)
                assert register(restored,new)["state"] == "active"
                assert restored.allowance.balance(restored.who(new))["available"] == 0
                assert restored.who(new) != account
            # A reused operation in an older copy cannot silently move the
            # closed account's terminal receipt onto an unrelated account.
            with closing(database.Database(conflict / NAME, SHAPE, key=key)) as prior:
                prior.write(lambda db: db.execute(
                    "INSERT INTO account_closure(operation,account,expected,status_mark,phase,expires) VALUES (?,?,0,?,'cancelled',?)",
                    (operation, sibling, "prior-sibling-mark", clock.written(clock.now()))))
            with pytest.raises(Failure, match="store.file_damaged"):
                Accounts.in_folder(conflict, key, **opts)
            with closing(database.Database(conflict / NAME, SHAPE, key=key)) as prior:
                with prior.reading() as db:
                    assert tuple(db.execute("SELECT account,phase,status_mark FROM account_closure WHERE operation=?", (operation,)).fetchone()) == (
                        sibling, "cancelled", "prior-sibling-mark")
                    assert db.execute("SELECT 1 FROM account WHERE id=?", (sibling,)).fetchone() is not None


def test_combined_closure_applies_on_actual_postgresql_target(pg_stores, tmp_path):
    key = Key.new()
    with closing(Positions.make(tmp_path / "independent-postgresql.db", Key.new())) as witness:
        with closing(Accounts(pg_stores.new("accounts",key), key, anyone=True, claims=lambda: INVENTED_DEMONSTRATION,
                              positions=witness)) as accounts, closing(matter_store.MatterStore(pg_stores.new("matters",key),key,
                                                                                              positions=witness)) as kept:
            access = accounts.email_access()
            access.register(EMAIL,PASSWORD,PASSWORD,"loopback")
            secret = access.sign_in(EMAIL,PASSWORD,"","loopback","").session
            account = accounts.who(secret)
            register(accounts,secret)
            accounts._database.write(lambda db: db.execute("INSERT INTO actual_expense_total VALUES (?,7,1)", (account,)))
            store = matter_store.asked_by_card(kept)
            matter = store.send(account=account,matter="new",words="Invented target",request=identifiers.new("request"),expected_revision=0)
            door = Door(Parts(store,accounts,Scripted().who_is,lambda:{},frozenset({"http://localhost"}),email_access=lambda:access))
            operation = identifiers.new("request")
            prepare = door.closure_prepare(account=account,session=secret,operation=operation)
            proof = door.security_request(account=account,session=secret,operation=identifiers.new("request"),
                expected=prepare["expected"],action="close_proof",fields={"target":operation,"challenge":prepare["challenge"]},password=PASSWORD)
            assert door.confirm_fresh_proof(account,secret,proof)["closure"]["phase"] == "accepted"
            with accounts._database.reading() as db:
                assert db.execute("SELECT 1 FROM account WHERE id=?",(account,)).fetchone() is None
                assert not db.execute("SELECT 1 FROM actual_expense_total WHERE account=?", (account,)).fetchone()
            with pytest.raises(Failure):
                store.conversation(account=account,matter=matter["matter"])
