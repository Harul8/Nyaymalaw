"""S25 local protection: current credentials survive an ordinary restart, earlier copies hold."""
from shutil import copy2

import pytest

from nm.front_door.accounts import Accounts, NAME, SHAPE
from nm.front_door.registration import NOTICES
from nm.shared import identifiers
from nm.shared.database import create
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.protected_position import Positions
from nm.web_page.public import INVENTED_DEMONSTRATION

EMAIL = "invented-custody@example.test"
PASSWORD = "riverfoot42"
CHANGED = "saffron88"
ISSUER = "https://invented.example.test"


def fresh(folder, key, positions):
    return Accounts.in_folder(folder, key, anyone=True, claims=lambda: INVENTED_DEMONSTRATION, positions=positions)


def test_s25_older_copy_cannot_restore_superseded_password_or_provider_authority(tmp_path):
    live, old = tmp_path / "live", tmp_path / "earlier"
    live.mkdir()
    old.mkdir()
    key = Key.new()
    witness = Positions.make(tmp_path / "independent.db", Key.new())
    create(live / NAME, SHAPE, key)
    accounts = fresh(live, key, witness)
    access = accounts.email_access()
    access.register(EMAIL, PASSWORD, PASSWORD, "loopback")
    secret = access.sign_in(EMAIL, PASSWORD, "", "loopback", "").session
    account = accounts.who(secret)
    accounts.registration.settle(account, operation=identifiers.new("request"), action="register",
                                 fields={"name": "Invented Advocate", "declaration": "advocate", "accepted": dict.fromkeys(NOTICES, 1), "expected": 0})
    operation = identifiers.new("request")
    linked = accounts.security.request(account, secret, operation=operation, expected=0, action="link", fields={"provider": "google"},
                                       password=PASSWORD, available=("password", "google"))
    accounts.security.claim(secret, "google", linked["check"])
    person = {"number": "invented-subject", "issuer": ISSUER, "email": EMAIL, "confirmed": True}
    assert accounts.security.finish(secret, "google", linked["check"], person, ("password", "google")) == {"saved": True}
    stale = accounts.new_check()
    accounts.close()
    copy2(live / NAME, old / NAME)

    accounts = fresh(live, key, witness)
    assert accounts.who(secret) == account
    operation = identifiers.new("request")
    fields = {"new_password": CHANGED, "password_again": CHANGED}
    assert accounts.security.request(account, secret, operation=operation, expected=1, action="password", fields=fields,
                                     password=PASSWORD, available=("password", "google")) == {"saved": True}
    assert [receipt.sequence for receipt in witness.history(accounts.security.scope(account))] == [1, 2]
    accounts.close()

    # Ordinary restart with the current copy is a positive control.
    accounts = fresh(live, key, witness)
    assert accounts.who(accounts.email_access().sign_in(EMAIL, CHANGED, "", "loopback", "").session) == account
    with pytest.raises(Failure, match="access.signin_failed"):
        accounts.email_access().sign_in(EMAIL, PASSWORD, "", "loopback", "")
    with pytest.raises(Failure, match="access.signin_failed"):
        accounts.enter("google", person["number"], EMAIL, confirmed=True, issuer=ISSUER, check=stale)
    assert accounts.who(accounts.enter("google", person["number"], EMAIL, confirmed=True, issuer=ISSUER, check=accounts.new_check())) == account
    accounts.close()

    restored = fresh(old, key, witness)
    assert restored.who(secret) is None
    with pytest.raises(Failure, match="access.signin_failed"):
        restored.email_access().sign_in(EMAIL, PASSWORD, "", "loopback", "")
    with pytest.raises(Failure, match="access.signin_failed"):
        restored.enter("google", person["number"], EMAIL, confirmed=True, issuer=ISSUER, check=restored.new_check())
    # The independently current position is unchanged; the old copy did not reissue anything.
    assert witness.read(restored.security.scope(account)).sequence == 2
    restored.close()
    witness.close()


def test_position_exact_replay_cas_and_ciphertext_integrity(tmp_path):
    store = Positions.make(tmp_path / "separate.db", Key.new())
    try:
        first = store.commit("invented-scope", 0, "op-1", {"value": "private marker"})
        assert store.commit("invented-scope", 0, "op-1", {"value": "private marker"}) == first
        assert store.commit("invented-scope", 1, "op-2", {"value": 5}).sequence == 2
        assert store.replay("op-1") == first
        assert [row.sequence for row in store.history("invented-scope", after=1)] == [2]
        with pytest.raises(Failure):
            store.commit("invented-scope", 0, "op-3", {"value": 9})
        with pytest.raises(Failure):
            store.commit("invented-scope", 0, "op-1", {"value": "different"})
        with store._db.reading() as db:
            raw = db.execute("SELECT payload FROM position WHERE operation='op-1'").fetchone()[0]
        assert b"private marker" not in bytes(raw)
        store._db.write(lambda db: db.execute("UPDATE position SET payload=? WHERE operation='op-1'", (b"broken",)))
        with pytest.raises(Failure):
            store.replay("op-1")
    finally:
        store.close()


def test_sensitive_change_waits_when_protection_is_unavailable(tmp_path):
    key = Key.new()
    create(tmp_path / NAME, SHAPE, key)
    witness = Positions.make(tmp_path / "separate.db", Key.new())
    accounts = fresh(tmp_path, key, witness)
    try:
        access = accounts.email_access()
        access.register(EMAIL, PASSWORD, PASSWORD, "loopback")
        secret = access.sign_in(EMAIL, PASSWORD, "", "loopback", "").session
        account = accounts.who(secret)
        accounts.registration.settle(account, operation=identifiers.new("request"), action="register",
                                     fields={"name": "Invented Advocate", "declaration": "advocate", "accepted": dict.fromkeys(NOTICES, 1), "expected": 0})
        accounts.close()
        accounts = fresh(tmp_path, key, None)
        with pytest.raises(Failure, match="store.busy"):
            accounts.security.request(account, secret, operation=identifiers.new("request"), expected=0, action="contact",
                                      fields={"email": "different@example.test"}, password=PASSWORD, available=("password",))
        assert accounts.security.overview(account, secret)["email"] == EMAIL
    finally:
        accounts.close()
        witness.close()
