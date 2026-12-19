"""S25 fresh proof, explicit linking and device revocation through the actual HTTP boundary."""
from urllib.parse import parse_qs, urlsplit
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor

import pytest

from nm.front_door.addresses import CHECK, SESSION
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from tests.front_door.test_s24_registration import HOME, PASSWORD, Password, _headers, nm, register, rows  # noqa: F401
from tests.front_door.test_signed_in import Person


def overview(person):
    response = person.web.get("/api/account-security")
    assert response.status_code == 200
    return response.json()


def command(person, action, fields, *, operation=None, expected=None, headers=None, **proof):
    return person.web.post("/api/account-security", headers=headers or _headers(person),
                           json={"operation": operation or identifiers.new("request"), "expected": overview(person)["revision"] if expected is None else expected,
                                 "action": action, "fields": fields, **proof})


def check_of(page):
    return parse_qs(urlsplit(page).query)["check"][0]


def callback(person, check, code="first-advocate"):
    return person.web.get("/sign-in/return", params={"check": check, "code": code}, follow_redirects=False)


def password_user(nm, email="invented@example.test"):
    person = Password(nm, email).join()
    assert register(person).status_code == 200
    return person


def link(person, provider="google", code="first-advocate"):
    result = command(person, "link", {"provider": provider}, password=PASSWORD)
    assert result.status_code == 200
    done = callback(person, check_of(result.json()["page"]), code)
    assert done.headers["location"] == "/app?security=saved"


def method(person, provider):
    return next(row["method"] for row in overview(person)["methods"] if row["provider"] == provider)


def test_ft25_change_contact_is_unconfirmed_old_password_address_refused_and_original_mark_preserved(nm):
    person = password_user(nm)
    account = nm.accounts.who(person.web.cookies[SESSION])
    original, = rows(nm, "SELECT original_address FROM account_security WHERE account=?", account)
    operation = identifiers.new("request")
    action = {"email": "edited@example.test"}
    assert command(person, "contact", action, password="wrong").status_code == 403
    first = command(person, "contact", action, operation=operation, expected=0, password=PASSWORD)
    assert first.status_code == 200 and first.json() == {"saved": True}
    assert command(person, "contact", action, operation=operation, expected=0, password=PASSWORD).json() == first.json()
    assert command(person, "contact", {"email": "different@example.test"}, operation=operation, expected=0, password=PASSWORD).status_code == 400
    assert overview(person)["email"] == action["email"] and overview(person)["confirmed"] is False
    assert rows(nm, "SELECT original_address FROM account_security WHERE account=?", account) == [original]
    old = Password(nm, "invented@example.test")
    assert old.post("sign-in", password=PASSWORD).status_code == 403
    new = Password(nm, action["email"])
    assert new.post("sign-in", password=PASSWORD).status_code == 200
    assert new.web.get("/api/me").json()["person"] == person.me()["person"]
    another = password_user(nm, "other@example.test")
    assert command(person, "contact", {"email": "other@example.test"}, password=PASSWORD).status_code == 403
    assert overview(another)["email"] == "other@example.test"


def test_it25_lost_independent_acknowledgment_recovers_exact_operation_once(nm, monkeypatch):
    person = password_user(nm)
    account = nm.accounts.who(person.web.cookies[SESSION])
    operation = identifiers.new("request")
    original = nm.positions.commit
    commits = []
    def lose_reply(*args):
        receipt = original(*args)
        commits.append(receipt)
        raise Failure("store.busy")
    monkeypatch.setattr(nm.positions, "commit", lose_reply)
    fields = {"email": "after-loss@example.test"}
    first = command(person, "contact", fields, operation=operation, expected=0, password=PASSWORD)
    assert first.status_code == 200
    assert command(person, "contact", fields, operation=operation, expected=0, password=PASSWORD).json() == first.json()
    assert len(commits) == 1
    assert nm.positions.history(nm.accounts.security.scope(account)) == tuple(commits)
    assert rows(nm, "SELECT count(*) FROM security_pending") == [(0,)]


def test_it25_committed_protection_and_interrupted_local_completion_hold_then_reconcile(nm, monkeypatch):
    person = password_user(nm)
    account = nm.accounts.who(person.web.cookies[SESSION])
    operation = identifiers.new("request")
    original_apply = nm.accounts.security._finish_protected
    def interrupted(*args):
        raise Failure("store.busy")
    monkeypatch.setattr(nm.accounts.security, "_finish_protected", interrupted)
    fields = {"email": "after-restart@example.test"}
    assert command(person, "contact", fields, operation=operation, expected=0, password=PASSWORD).status_code == 503
    assert person.me()["signed_in"] is False
    assert nm.positions.read(nm.accounts.security.scope(account)).sequence == 1
    assert rows(nm, "SELECT count(*) FROM security_pending") == [(1,)]
    monkeypatch.setattr(nm.accounts.security, "_finish_protected", original_apply)
    nm.accounts.security.reconcile_pending(("password", "google", "microsoft"))
    assert overview(person)["email"] == fields["email"]
    assert command(person, "contact", fields, operation=operation, expected=0, password=PASSWORD).json() == {"saved": True}
    assert len(nm.positions.history(nm.accounts.security.scope(account))) == 1
    assert rows(nm, "SELECT count(*) FROM security_pending") == [(0,)]


def test_ft25_fresh_link_second_identity_no_merge_and_last_method_refused(nm):
    person = password_user(nm)
    before = person.me()["person"]
    matter = person.send("Invented evidence question").json()["matter"]
    link(person)
    new = Person(nm)
    new.sign_in()
    assert new.me()["person"] == before and new.read(matter).status_code == 200
    assert len(overview(person)["methods"]) == 2
    other = Person(nm)
    other.sign_in(provider="microsoft")
    attempt = command(person, "link", {"provider": "microsoft"}, password=PASSWORD)
    assert callback(person, check_of(attempt.json()["page"])).headers["location"] == "/app?security=refused"
    assert other.me()["person"] != before
    removed = command(person, "remove", {"method": method(person, "google")}, password=PASSWORD)
    assert removed.status_code == 200 and not new.me()["signed_in"]
    assert command(person, "remove", {"method": method(person, "password")}, password=PASSWORD).status_code == 404
    assert person.read(matter).status_code == 200


def test_st25_revoke_only_selected_session_and_preserve_own_matter_right(nm):
    a, b, c = Person(nm), Person(nm), Person(nm)
    a.sign_in()
    b.sign_in()
    c.sign_in("second-advocate")
    matter = b.send("Invented studio work").json()["matter"]
    mark = next(row["device"] for row in overview(a)["devices"] if not row["current"])
    assert all(row["device"] != nm.accounts._mark(b.web.cookies[SESSION]) for row in overview(a)["devices"])
    command_result = command(a, "revoke", {"device": mark})
    assert command_result.status_code == 200
    assert b.web.get("/api/me").json()["signed_in"] is False
    assert b.web.get(f"/api/matters/{matter}").status_code == 401
    assert a.read(matter).status_code == 200 and c.me()["signed_in"]
    assert c.web.get(f"/api/matters/{matter}").status_code == 404
    b.sign_in()
    assert b.read(matter).status_code == 200


def test_st25_unconsumed_prechange_callback_and_old_password_cannot_sign_in(nm):
    person = password_user(nm)
    link(person)
    other = Person(nm)
    started = other.web.get("/sign-in/google", follow_redirects=False)
    old_check = check_of(started.headers["location"])
    changed = command(person, "password", {"new_password": "saffron88", "password_again": "saffron88"}, password=PASSWORD)
    assert changed.status_code == 200
    refused = callback(other, old_check)
    assert refused.headers["location"] == "/app?sign-in=did-not-finish" and not other.me()["signed_in"]
    old = Password(nm, "invented@example.test")
    assert old.post("sign-in", password=PASSWORD).status_code == 403
    assert old.post("sign-in", password="saffron88").status_code == 200
    other.sign_in()
    assert other.me()["person"] == person.me()["person"]


def test_ft25_racing_removals_leave_one_usable_method(nm):
    first = password_user(nm)
    account = nm.accounts.who(first.web.cookies[SESSION])
    link(first)
    second = Person(nm)
    second.sign_in()
    observed = overview(first)["revision"]
    google, password = method(first, "google"), method(first, "password")
    headers_a, headers_b = _headers(first), _headers(second)
    with ThreadPoolExecutor(max_workers=2) as threads:
        a = threads.submit(command, first, "remove", {"method": google}, expected=observed, password=PASSWORD, headers=headers_a)
        b = threads.submit(command, second, "remove", {"method": password}, expected=observed, password=PASSWORD, headers=headers_b)
        statuses = [a.result().status_code, b.result().status_code]
    assert statuses.count(200) == 1
    (kept_password,), = rows(nm, "SELECT count(*) FROM password WHERE account=?", account)
    (kept_provider,), = rows(nm, "SELECT count(*) FROM identity WHERE account=?", account)
    assert kept_password + kept_provider == 1
    if kept_password:
        user = Password(nm, "invented@example.test")
        assert user.post("sign-in", password=PASSWORD).status_code == 200
        assert nm.accounts.who(user.web.cookies[SESSION]) == account
    else:
        user = Person(nm)
        user.sign_in()
        assert nm.accounts.who(user.web.cookies[SESSION]) == account


def test_ft25_configured_but_unavailable_provider_does_not_count_as_last_usable_method(nm):
    person = password_user(nm)
    link(person)
    secret = person.web.cookies[SESSION]
    account = nm.accounts.who(secret)
    current = overview(person)
    with pytest.raises(Failure, match="access.not_yours"):
        nm.accounts.security.request(account, secret, operation=identifiers.new("request"), expected=current["revision"],
                                      action="remove", fields={"method": method(person, "password")}, password=PASSWORD, available=("password",))
    assert len(overview(person)["methods"]) == 2


def test_st25_pending_protected_change_denies_owner_proof_until_reconciled(nm, monkeypatch):
    owner = Person(nm)
    owner.sign_in()
    nm.accounts.designate_owner("first.advocate@example.com", "google")
    secret = owner.web.cookies[SESSION]
    proof = nm.accounts.owner_proof(secret)
    original = nm.accounts.security._finish_protected
    def interrupt(*args):
        raise Failure("store.busy")
    monkeypatch.setattr(nm.accounts.security, "_finish_protected", interrupt)
    change = command(owner, "contact", {"email": "owner-contact@example.test"}, proof_provider="google")
    assert callback(owner, check_of(change.json()["page"])).headers["location"] == "/app?security=refused"
    with pytest.raises(Failure, match="access.not_signed_in"):
        nm.accounts.owner_authority(proof)
    monkeypatch.setattr(nm.accounts.security, "_finish_protected", original)
    nm.accounts.security.reconcile_pending(("google", "microsoft"))
    assert nm.accounts.owner_authority(proof) == nm.accounts.designated_proof()


def test_st25_link_proof_from_old_account_cannot_survive_browser_switch(nm):
    person = Person(nm)
    person.sign_in()
    started = command(person, "link", {"provider": "microsoft"}, proof_provider="google")
    assert started.status_code == 200
    stale = check_of(started.json()["page"])
    old_cookie = person.web.cookies[CHECK]
    assert person.web.post("/api/sign-out", headers=_headers(person)).status_code == 200
    person.sign_in("second-advocate")
    second = person.me()["person"]
    person.web.cookies.set(CHECK, old_cookie, domain="testserver.local", path="/")
    assert callback(person, stale).headers["location"] == "/app?security=refused"
    assert person.me()["person"] == second
    assert rows(nm, "SELECT count(*) FROM identity") == [(2,)]
    # Relabelling a proof cookie as ordinary sign-in also cannot use the challenge.
    person.web.cookies.set(CHECK, "google." + stale, domain="testserver.local", path="/")
    assert callback(person, stale).headers["location"] == "/app?sign-in=did-not-finish"


def test_it25_fresh_closure_proof_is_scoped_expiring_and_single_use_without_closing_yet(nm):
    person = password_user(nm)
    account = nm.accounts.who(person.web.cookies[SESSION])
    assert command(person, "close_proof", {}, password="wrong").status_code == 403
    made = command(person, "close_proof", {}, password=PASSWORD)
    assert made.status_code == 200 and made.json()["closed"] is False
    proof = made.json()["proof"]
    def use(db):
        nm.accounts.security.consume_close_proof(db, account, person.web.cookies[SESSION], proof, made.json()["expected"])
    nm.accounts._database.write(use)
    with pytest.raises(Failure, match="access.signin_failed"):
        nm.accounts._database.write(use)
    assert person.me()["signed_in"]
    second = command(person, "close_proof", {}, password=PASSWORD).json()
    with clock.set_to(clock.now() + timedelta(minutes=11)):
        with pytest.raises(Failure):
            nm.accounts._database.write(lambda db: nm.accounts.security.consume_close_proof(db, account, person.web.cookies[SESSION],
                second["proof"], second["expected"]))
