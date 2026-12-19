"""S26 actual entry, owner commands and restricted self-service through P1/P2/P3 HTTP boundaries."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from anyio.from_thread import start_blocking_portal

from nm.front_door.accounts import Accounts, NAME, SHAPE
from nm.front_door.addresses import SESSION
from nm.front_door.registration import NOTICES
from nm.shared import clock, identifiers
from nm.shared.database import create
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.web_page.public import INVENTED_DEMONSTRATION
from tests.front_door.test_s24_registration import HOME, PASSWORD, Password, _headers, nm, register, rows, settle  # noqa: F401
from tests.front_door.test_s25_security import callback, check_of, command, overview
from tests.front_door.test_signed_in import Person
from tests.registered import private_mode


def balance(person):
    response = person.web.get("/api/allowance")
    assert response.status_code == 200
    return response.json()


def owner_and_user(nm):
    owner, user = Person(nm), Person(nm)
    owner.sign_in("second-advocate")
    user.sign_in()
    nm.accounts.designate_owner("second.advocate@example.com", "google")
    private_mode(owner.web,HOME,"profile")
    return owner, user


def owner_row(owner, email="first.advocate@example.com"):
    response = owner.web.get("/api/owner/accounts")
    assert response.status_code == 200
    return next(row for row in response.json()["accounts"] if row["email"] == email)


def adjust(owner, row, action, *, amount=0, operation=None, expected=None, **fields):
    body = {"operation": operation or identifiers.new("request"), "target": row["reference"],
            "expected": row["balance"]["revision"] if expected is None else expected, "action": action,
            "amount": amount, "reason": "Invented reviewed operation", "begins": "", "ends": ""}
    return owner.web.post("/api/owner/accounts", headers=_headers(owner), json=body | fields)


def settings(owner):
    response = owner.web.get("/api/owner/accounts")
    assert response.status_code == 200
    return response.json()["settings"]


def change_setting(owner, action, amount, expected, operation=None):
    return owner.web.post("/api/owner/settings", headers=_headers(owner),
                          json={"operation": operation or identifiers.new("request"), "expected": expected,
                                "action": action, "amount": amount, "reason": "Invented reviewed setting."})


def test_ft26_protected_registration_race_shared_trial_across_all_methods(nm):
    google, microsoft = Person(nm), Person(nm)
    google.sign_in(register=False)
    microsoft.sign_in(provider="microsoft", register=False)
    password = Password(nm, "first.advocate@example.com").join()
    participants=(google,microsoft,password)
    # Independent cookie clients share the actual server's single event loop.
    # Separate ephemeral TestClient portals cannot share an asyncio write lock.
    with start_blocking_portal() as portal:
        try:
            for person in participants:
                person.web.portal=portal
            with ThreadPoolExecutor(max_workers=3) as threads:
                results = [threads.submit(register, person) for person in participants]
                answers = [future.result() for future in results]
            for person, answer in zip(participants,answers):
                if answer.status_code != 200:
                    assert answer.status_code in (400, 409, 503)
                    assert register(person).status_code == 200
            assert len({person.me()["person"] for person in participants}) == 3
            assert sorted(balance(person)["available"] for person in participants) == [0, 0, 100]
        finally:
            for person in participants:
                person.web.portal=None
    assert rows(nm, "SELECT count(*) FROM trial_mark") == [(1,)]
    assert rows(nm, "SELECT count(*) FROM activation") == [(3,)]


def test_ft26_no_independent_witness_holds_new_registration_before_activation(tmp_path):
    key = Key.new()
    create(tmp_path / NAME, SHAPE, key)
    accounts = Accounts.in_folder(tmp_path, key, anyone=True, claims=lambda: INVENTED_DEMONSTRATION)
    try:
        secret = accounts.enter("google", "invented-subject", "invented@example.test", confirmed=True, issuer="https://invented.test")
        account = accounts.who(secret)
        with pytest.raises(Failure, match="access.keeping_failed"):
            accounts.registration.settle(account, operation=identifiers.new("request"), action="register",
                                         fields={"name": "Invented Advocate", "declaration": "advocate",
                                                 "accepted": dict.fromkeys(NOTICES, 1), "expected": 0})
        assert accounts.registration.standing(account)["state"] == "registering"
        with accounts._database.reading() as db:
            assert db.execute("SELECT count(*) FROM allowance").fetchone()[0] == 0
            assert db.execute("SELECT count(*) FROM activation").fetchone()[0] == 0
    finally:
        accounts.close()


def test_it26_owner_h59_h11_exact_grant_replay_and_no_matter_content(nm):
    owner, user = owner_and_user(nm)
    user.send("PRIVATE-MARKER-for-invented-matter")
    row = owner_row(owner)
    assert "PRIVATE-MARKER" not in owner.web.get("/api/owner/accounts").text
    assert "matters" not in row and "email" in row
    assert user.web.get("/api/owner/accounts").status_code == 404
    wrong_method = Password(nm, "second.advocate@example.com").join()
    assert register(wrong_method).status_code == 200
    assert wrong_method.web.get("/api/owner/accounts").status_code == 404
    assert adjust(user, row, "grant", amount=100).status_code == 404
    operation = identifiers.new("request")
    granted = adjust(owner, row, "grant", operation=operation, amount=7)
    assert granted.status_code == 200 and granted.json()["available"] == 107
    assert adjust(owner, row, "grant", operation=operation, amount=7).json() == granted.json()
    assert adjust(owner, row, "grant", operation=operation, amount=8).status_code == 400
    assert adjust(owner, row, "grant", amount=7).status_code == 400
    assert balance(user)["available"] == 107
    assert rows(nm, "SELECT count(*) FROM allowance_adjustment WHERE action='grant'") == [(1,)]
    latest = owner_row(owner)
    with clock.set_to(clock.now() + timedelta(minutes=11)):
        assert adjust(owner, latest, "grant", amount=5).status_code == 403
        assert balance(user)["available"] == 107


def test_ft26_owner_trial_daily_settings_use_current_proof_only_and_no_existing_grant_changes(nm):
    owner, user = owner_and_user(nm)
    original = settings(owner)
    operation = identifiers.new("request")
    assert change_setting(user, "daily", 0, original["revision"]).status_code == 404
    paused = change_setting(owner, "daily", 0, original["revision"], operation)
    assert paused.status_code == 200 and paused.json()["daily"] == 0
    assert change_setting(owner, "daily", 0, original["revision"], operation).json() == paused.json()
    assert change_setting(owner, "daily", 1, original["revision"], operation).status_code == 400
    new = Password(nm, "new-invented@example.test").join()
    assert register(new).status_code == 429
    assert user.send("Existing work remains permitted when joining is paused.").status_code == 200
    changed = change_setting(owner, "trial", 70, settings(owner)["revision"])
    assert changed.status_code == 200 and changed.json()["trial"] == 70
    assert change_setting(owner, "daily", 20, original["revision"]).status_code == 400
    resumed = change_setting(owner, "daily", 20, settings(owner)["revision"])
    assert resumed.status_code == 200
    assert register(new).status_code == 200
    assert balance(new)["available"] == 70
    assert balance(user)["available"] == 100


def test_st26_suspend_fresh_restricted_profile_and_only_user_closure_proof_then_lift(nm):
    owner, user = owner_and_user(nm)
    matter = user.send("Invented saved work survives suspension").json()["matter"]
    original = user.web.cookies[SESSION]
    old_callback = Person(nm)
    check = check_of(old_callback.web.get("/sign-in/google", follow_redirects=False).headers["location"])
    row = owner_row(owner)
    suspended = adjust(owner, row, "suspend")
    assert suspended.status_code == 200 and suspended.json()["suspended"]
    assert nm.accounts.who(original) is None and not user.me()["signed_in"]
    assert callback(old_callback, check).headers["location"] == "/app?sign-in=did-not-finish"
    assert user.sign_in(register=False).headers["location"] == "/app"
    me = user.me()
    assert me["restricted"] is True and me["account"]["notices"] == [] and me["account"]["needs"] == []
    restricted_secret = user.web.cookies[SESSION]
    assert user.web.get("/api/allowance").status_code == 403
    assert user.web.get("/api/matters").status_code == 403 and user.send().status_code == 403
    assert user.web.get("/api/owner/accounts").status_code == 403
    assert settle(user, "accept", accepted={"terms": 1}).status_code == 403
    assert settle(user, "edit", name="Invented corrected name", declaration="advocate", expected=me["account"]["revision"]).status_code == 200
    assert command(user, "link", {"provider": "microsoft"}, proof_provider="google").status_code == 403
    assert overview(user)["restricted"] and "devices" not in overview(user) and "methods" not in overview(user)
    op = identifiers.new("request")
    approved = command(user, "close_proof", {}, operation=op, proof_provider="google")
    assert approved.status_code == 200
    assert callback(user, check_of(approved.json()["page"])).headers["location"] == "/app?security=saved"
    account = nm.accounts.who(restricted_secret)
    expected = overview(user)["revision"]
    nm.accounts._database.write(lambda db: nm.accounts.security.consume_close_proof(db, account, restricted_secret, op, expected))
    with pytest.raises(Failure, match="access.signin_failed"):
        nm.accounts._database.write(lambda db: nm.accounts.security.consume_close_proof(db, account, restricted_secret, op, expected))
    assert user.me()["restricted"]  # proof is separate from S18 closure
    assert adjust(owner, owner_row(owner), "lift").status_code == 200
    assert nm.accounts.who(restricted_secret) is None
    user.sign_in()
    assert not user.me().get("restricted")
    assert user.read(matter).status_code == 200
    assert balance(user)["available"] == 100


def test_st26_lost_protected_suspension_acknowledgement_cannot_leave_old_session_authorized(nm, monkeypatch):
    owner, user = owner_and_user(nm)
    original = nm.positions.commit
    def lose(*args, **kwargs):
        receipt = original(*args, **kwargs)
        if args[0].startswith("allowance/"):
            raise Failure("store.busy")
        return receipt
    monkeypatch.setattr(nm.positions, "commit", lose)
    row, op = owner_row(owner), identifiers.new("request")
    result = adjust(owner, row, "suspend", operation=op)
    assert result.status_code == 503
    assert not user.me()["signed_in"]
    monkeypatch.setattr(nm.positions, "commit", original)
    assert adjust(owner, row, "suspend", operation=op).json()["suspended"]
    user.sign_in(register=False)
    assert user.me()["restricted"]
