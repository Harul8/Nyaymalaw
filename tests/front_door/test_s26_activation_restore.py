"""A protected registration lost before its local activation still owns its original grant."""
from shutil import copy2

import pytest

from nm.front_door.accounts import Accounts, NAME, SHAPE
from nm.front_door.registration import NOTICES
from nm.shared import clock, identifiers
from nm.shared.database import create
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.protected_position import Positions
from nm.web_page.public import INVENTED_DEMONSTRATION


def test_s26_restore_existing_registering_account_recovers_original_protected_activation(tmp_path, monkeypatch):
    live, old = tmp_path / "live", tmp_path / "older"
    live.mkdir()
    old.mkdir()
    key = Key.new()
    positions = Positions.make(tmp_path / "independent.db", Key.new())
    create(live / NAME, SHAPE, key)

    def open(folder):
        return Accounts.in_folder(folder, key, anyone=True, claims=lambda: INVENTED_DEMONSTRATION, positions=positions)

    email = "invented-restore@example.test"
    accounts = open(live)
    secret = accounts.enter("google", "invented-subject", email, confirmed=True, issuer="https://one.example.test")
    account = accounts.who(secret)
    accounts.close()
    copy2(live / NAME, old / NAME)  # existing account before any of its registration was accepted
    accounts = open(live)
    original = positions.commit
    operation = identifiers.new("request")
    fields = {"name": "Invented Advocate", "declaration": "advocate", "accepted": dict.fromkeys(NOTICES, 1), "expected": 0}
    at = clock.written(clock.now())

    def lose(*args, **kwargs):
        original(*args, **kwargs)
        if args[2] == f"activation/{operation}":
            raise Failure("store.busy")
        raise AssertionError("unrelated position write")

    with monkeypatch.context() as patch:
        patch.setattr(positions, "commit", lose)
        with clock.set_to(clock.read(at)), pytest.raises(Failure, match="store.busy"):
            accounts.registration.settle(account, operation=operation, action="register", fields=fields)
    with accounts._database.reading() as db:
        assert db.execute("SELECT count(*) FROM registration_pending").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM activation").fetchone()[0] == 0
    receipt = positions.replay(f"activation/{operation}")
    assert receipt.payload["made"] == at and receipt.payload["registration"]["name"] == fields["name"]
    accounts.close()

    # The old local copy does not even contain a pending slot. The independent registration proves the exact admission.
    restored = open(old)
    try:
        assert restored.registration.standing(account)["state"] == "active"
        assert restored.registration.standing(account)["name"] == fields["name"]
        assert restored.allowance.balance(account)["available"] == 100
        with restored._database.reading() as db:
            assert db.execute("SELECT made FROM activation WHERE account=?", (account,)).fetchone()[0] == at
            assert db.execute("SELECT count(*) FROM acceptance WHERE account=?", (account,)).fetchone()[0] == 3
        other_secret = restored.enter("microsoft", "independent-subject", email, confirmed=True, issuer="https://two.example.test")
        other = restored.who(other_secret)
        assert other != account
        restored.registration.settle(other, operation=identifiers.new("request"), action="register", fields=fields)
        assert restored.allowance.balance(other)["available"] == 0
        assert restored.allowance.balance(account)["available"] == 100
        assert len(positions.history(receipt.scope)) == 1
    finally:
        restored.close()
        positions.close()
