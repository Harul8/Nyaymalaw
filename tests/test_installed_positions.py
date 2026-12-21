"""An installed store's own protected positions (--protected-positions): the signed-in workspace needs them (the owner's live site,
21 December 2026). Without them the private view refuses every signed-in visitor with store.busy."""
from contextlib import closing

import pytest

from nm import installation
from nm.shared.place import WrongPlace


def test_an_installed_store_is_given_its_positions_once_and_its_programs_find_them(tmp_path):
    folder = tmp_path / "store"
    installation.make_store(folder)
    assert not installation.has_positions(folder), "a new store has none until the owner makes them"
    told = installation.work(["--protected-positions", "--data", str(folder)])
    assert "Restart NM" in told and installation.has_positions(folder)
    with closing(installation.open_rehearsal_positions(folder)) as positions:
        assert positions.read("private-fault-gate").payload == {"state": "clear"}
    with pytest.raises(WrongPlace, match="already has"):
        installation.work(["--protected-positions", "--data", str(folder)])


def test_the_owner_is_designated_by_password_and_grants_dollars_with_their_units(tmp_path):
    """DR-044, from the computer: the password owner, and a dollar grant that brings 100 units a dollar with it."""
    import hashlib

    from nm.front_door.accounts import Accounts
    from nm.gateway import spending
    from nm.shared import locking

    folder = tmp_path / "store"
    installation.make_store(folder)
    installation.work(["--protected-positions", "--data", str(folder)])
    email, password = "owner.advocate@example.test", "riverfoot42"
    salt = bytes(range(16))
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32).hex()
    known = Accounts.in_folder(folder, locking.find(folder / installation.KEY))
    try:
        assert known.email_access().import_legacy(email, f"scrypt:{salt.hex()}:{digest}")
    finally:
        known.close()
    grant = ["--grant-dollars", "5", "--to", email, "--reason", "the owner's own matters", "--data", str(folder)]
    with pytest.raises(WrongPlace, match="live calls are not on"):
        installation.work(grant)
    spending.turn_on(folder, "1", "10")
    assert "is now the owner's" in installation.work(["--designate-owner", email, "--provider", "password", "--data", str(folder)])
    with pytest.raises(WrongPlace):
        installation.work(["--designate-owner", "nobody@example.test", "--provider", "password", "--data", str(folder)])
    assert installation.work(grant) == "Granted. That account has $5.00 in all, and 100% left"
    for wrong in ("0", "1001", "five"):
        with pytest.raises(WrongPlace):
            installation.work(["--grant-dollars", wrong] + grant[2:])
    with pytest.raises(WrongPlace, match="no account"):
        installation.work(grant[:3] + ["nobody@example.test"] + grant[4:])
    with closing(installation.open_rehearsal_positions(folder)) as positions:
        known = Accounts.in_folder(folder, locking.find(folder / installation.KEY), positions=positions)
        try:
            account = known.account_by_email(email)
            assert known.allowance.balance(account)["available"] == 500
        finally:
            known.close()
    dollars = spending.Dollars(folder)
    try:
        assert dollars.standing(account) == {"granted": 5_000_000, "spent": 0, "left": 100}
    finally:
        dollars.close()


def test_a_folder_that_is_not_a_store_is_refused(tmp_path):
    with pytest.raises(WrongPlace):
        installation.work(["--protected-positions", "--data", str(tmp_path / "nothing")])
