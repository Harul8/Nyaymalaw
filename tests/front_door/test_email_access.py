"""Exercise password access through the normal page routes, with mail held in the test."""
import hashlib
import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from nm.front_door import accounts, passwords
from nm.front_door.addresses import DEVICE, SESSION
from nm.gateway import Gateway, keys, mail
from nm.installation import import_owner, make_store
from nm.shared import clock, database
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.stamps import Stamp
from nm.web_page import public
from standins.gateway import ISSUERS
from tests.registered import register_private, retire_private

HOME = "https://testserver"
EMAIL = "learned.advocate@example.test"
PASSWORD = "riverfoot42"
NEW_PASSWORD = "meadowbrid9e"


class Browser:
    def __init__(self, app):
        self.client = TestClient(app, base_url=HOME)
        self.token = self.me()["email_sign_in"]

    def me(self):
        return self.client.get("/api/me").json()

    def post(self, action, **fields):
        result = self.client.post(f"/api/email-access/{action}", headers={"origin": HOME, "x-nm-page": self.token},
                                  json={"email": EMAIL, **fields})
        if action == "sign-in" and result.status_code == 200 and result.json().get("signed_in"):
            retire_private(self.client, HOME)
            register_private(self.client, HOME)
        return result

    def sign_out(self):
        reply = self.client.post("/api/sign-out", json={}, headers={"origin": HOME, "x-nm-page": self.me()["page_value"]})
        assert reply.status_code == 200
        retire_private(self.client, HOME)
        self.token = self.me()["email_sign_in"]


@pytest.fixture
def nm(whole):
    letters = []
    return whole(HOME, working=False, mail=letters.append), letters


def test_join_known_and_new_devices_and_reset(nm):
    """DR-032 supersedes the former code flow. Mail readiness is immaterial to password access."""
    app, mailbag = nm
    first, second = Browser(app.app), Browser(app.app)
    assert not first.me()["email_codes"] and not second.me()["email_codes"]
    assert first.post("register", password=PASSWORD, password_again=PASSWORD).status_code == 201
    assert first.post("sign-in", password=PASSWORD).json()["signed_in"]
    assert first.me()["contact_unconfirmed"]
    assert second.post("sign-in", password=PASSWORD).json()["signed_in"]
    assert second.me()["person"] == first.me()["person"] and second.me()["contact_unconfirmed"]
    assert DEVICE not in first.client.cookies and DEVICE not in second.client.cookies
    for action in ("join", "reset", "confirm-join", "confirm-reset", "confirm-device"):
        assert second.post(action, code="123456", password=NEW_PASSWORD).status_code == 404
    assert not mailbag
    with app.accounts._database.reading() as db:
        assert db.execute("SELECT count(*) FROM account").fetchone()[0] == 1
        assert all(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
                   for table in ("email_code", "device"))


def test_codes_share_the_page_answer_and_have_limits(nm):
    """Old code routes remain closed even before origin validation and with old issued rows."""
    app, mailbag = nm
    first = Browser(app.app)
    access = app.accounts.email_access(mailbag.append)
    with app.accounts._database.writing() as db:
        db.execute("INSERT INTO email_code VALUES (?, ?, ?, ?, 0)",
                   ("invented-mark", "join", "invented-check", clock.written(clock.now())))
    for email in (EMAIL, "another@example.test"):
        for action in ("join", "reset", "confirm-join", "confirm-reset", "confirm-device"):
            assert first.post(action, email=email, code="123456", password=PASSWORD).status_code == 404
        for purpose in ("join", "reset", "device"):
            with pytest.raises(Failure, match="access.not_yours"):
                access.request_code(purpose, email, "local")
            with pytest.raises(Failure, match="access.not_yours"):
                access.confirm(purpose, email, "123456", PASSWORD)
    with app.accounts._database.reading() as db:
        assert db.execute("SELECT count(*) FROM account").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM email_code").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM device").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM access_attempt").fetchone()[0] == 0
    assert not mailbag


def test_code_and_password_changes_need_our_page(nm):
    app, mailbag = nm
    browser = Browser(app.app)
    for origin, token in (("https://other.example", browser.token), (HOME, "different")):
        reply = browser.client.post("/api/email-access/sign-in", headers={"origin": origin, "x-nm-page": token}, json={"email": EMAIL, "password": PASSWORD})
        assert reply.status_code == 403
    assert not mailbag
    for _ in range(5):
        assert browser.post("sign-in", password=PASSWORD).status_code == 403
    assert browser.post("sign-in", password=PASSWORD).status_code == 429


def test_the_pilot_registers_then_signs_in_without_mail(whole):
    nm = whole(HOME, working=False, password_only=True)
    first, other = Browser(nm.app), Browser(nm.app)
    assert first.me()["email_codes"] is False
    assert first.post("register", password=PASSWORD, password_again=NEW_PASSWORD).status_code == 400
    assert first.post("register", password=PASSWORD, password_again=PASSWORD).status_code == 201
    assert not first.me()["signed_in"]
    assert first.post("sign-in", password=PASSWORD).json()["signed_in"]
    assert SESSION in first.client.cookies and DEVICE not in first.client.cookies
    assert other.post("register", email=EMAIL.upper(), password=NEW_PASSWORD, password_again=NEW_PASSWORD).status_code == 403
    assert other.post("sign-in", password=NEW_PASSWORD).status_code == 403
    assert other.post("sign-in", password=PASSWORD).json()["signed_in"]
    assert other.me()["person"] == first.me()["person"]
    for blocked in ("join", "reset", "confirm-join", "confirm-reset", "confirm-device"):
        assert other.post(blocked).status_code == 404
    sent = []
    eventual_mail = nm.accounts.email_access(sent.append)
    with pytest.raises(Failure, match="access.not_yours"):
        eventual_mail.request_code("reset", EMAIL, "new-network")
    assert not sent


def test_the_owner_s_switch_opens_and_closes_registration_on_an_installed_store(whole):
    """--open-joining (the owner's decision, 21 December 2026): real accounts on an installed store, closed again at once by the switch."""
    switch = {"open": False}
    nm = whole(HOME, working=False, password_only=True, anyone=False,
               claims=lambda: public.OWNER_OPENED if switch["open"] else public.CLOSED)
    page = Browser(nm.app)
    assert page.me()["joining_open"] is False
    assert page.post("register", password=PASSWORD, password_again=PASSWORD).status_code != 201
    switch["open"] = True
    state = nm.accounts.public_claims()
    assert state["joining_open"] and state["owner_opened"] and state["state"] == "current" and not state["scripted_model"]
    assert page.me()["joining_open"] is True
    assert page.post("register", password=PASSWORD, password_again=PASSWORD).status_code == 201
    assert page.post("sign-in", password=PASSWORD).json()["signed_in"]
    assert "New accounts are open." in page.client.get("/").text and "invented test accounts" not in page.client.get("/").text
    switch["open"] = False
    late = Browser(nm.app)
    assert late.post("register", email="later@example.test", password=PASSWORD, password_again=PASSWORD).status_code != 201
    assert late.post("sign-in", password=PASSWORD).json()["signed_in"], "closing joining keeps existing accounts"


def test_owner_opened_joining_cannot_be_claimed_with_anything_else():
    from dataclasses import replace
    assert public.verified(public.OWNER_OPENED, public.read_pages())
    for wrong in (replace(public.OWNER_OPENED, scripted_model=True), replace(public.OWNER_OPENED, sign_in_mode="scripted"),
                  replace(public.OWNER_OPENED, joining_open=False)):
        assert not public.verified(wrong, public.read_pages()), wrong


def test_the_owner_designated_by_email_and_password_opens_the_console_and_is_asked_again_before_changes(whole):
    """DR-044: the owner's own password account, designated on the computer, is the owner on any browser; a change needs the session to have
    begun within ten minutes or the password entered again within ten minutes."""
    nm = whole(HOME, working=False, password_only=True)
    salt = bytes(range(16))
    digest = hashlib.scrypt(PASSWORD.encode(), salt=salt, n=16384, r=8, p=1, dklen=32).hex()
    assert nm.accounts.email_access().import_legacy(EMAIL, f"scrypt:{salt.hex()}:{digest}")
    before = Browser(nm.app)
    assert before.post("sign-in", password=PASSWORD).json()["signed_in"] and not before.me().get("owner")
    nm.accounts.designate_password_owner(EMAIL.upper())
    assert not before.me().get("owner"), "a session opened before the designation is not the owner's"
    page = Browser(nm.app)
    assert page.post("sign-in", password=PASSWORD).json()["signed_in"] and page.me().get("owner") is True
    secret = page.client.cookies[SESSION]
    proof = nm.accounts.owner_proof(secret)
    nm.accounts.owner_authority(proof, fresh=True)  # just signed in: a change is allowed
    an_hour_ago = clock.written(clock.now() - timedelta(hours=1))
    nm.accounts._database.write(lambda db: db.execute("UPDATE session SET began = ? WHERE secret_fingerprint = ?", (an_hour_ago, proof)))
    nm.accounts.owner_authority(proof)  # reading needs no check
    with pytest.raises(Failure, match="access.signin_failed") as stale:
        nm.accounts.owner_authority(proof, fresh=True)
    assert stale.value.kind == "FreshOwnerProof"
    with pytest.raises(Failure, match="access.signin_failed"):
        nm.accounts.recheck_owner_password(secret, NEW_PASSWORD, "network")
    with pytest.raises(Failure):
        nm.accounts.owner_authority(proof, fresh=True)
    nm.accounts.recheck_owner_password(secret, PASSWORD, "network")
    nm.accounts.owner_authority(proof, fresh=True)  # within ten minutes of the password
    nm.accounts._owner_rechecked[proof] = clock.now() - timedelta(seconds=1)
    with pytest.raises(Failure):
        nm.accounts.owner_authority(proof, fresh=True)  # and not after
    # Another password account can neither check a password as the owner nor be the owner.
    other_email = "another.advocate@example.test"
    other = Browser(nm.app)
    assert other.post("register", email=other_email, password=NEW_PASSWORD, password_again=NEW_PASSWORD).status_code == 201
    assert other.post("sign-in", email=other_email, password=NEW_PASSWORD).json()["signed_in"]
    assert not other.me().get("owner")
    with pytest.raises(Failure, match="access.not_yours"):
        nm.accounts.recheck_owner_password(other.client.cookies[SESSION], NEW_PASSWORD, "network")
    with pytest.raises(Failure, match="access.not_yours"):
        nm.accounts.designate_password_owner("nobody@example.test")


def test_public_registration_cannot_replace_an_imported_or_reserved_account(whole):
    nm = whole(HOME, working=False, password_only=True)
    salt = bytes(range(16))
    digest = hashlib.scrypt(PASSWORD.encode(), salt=salt, n=16384, r=8, p=1, dklen=32).hex()
    legacy = f"scrypt:{salt.hex()}:{digest}"
    assert nm.accounts.email_access().import_legacy(EMAIL, legacy)
    invited = "reserved@example.test"
    nm.accounts.let_in(invited)
    page = Browser(nm.app)
    for email in (EMAIL, invited):
        assert page.post("register", email=email, password=NEW_PASSWORD, password_again=NEW_PASSWORD).status_code == 403
    assert page.post("sign-in", password=PASSWORD).json()["signed_in"]
    assert DEVICE not in page.client.cookies
    assert not nm.accounts.email_access().import_legacy(EMAIL, legacy)


def test_upgrade_preserves_saved_sessions_and_refuses_a_wrong_key(tmp_path):
    key = Key.new()
    path = tmp_path / accounts.NAME
    database.create(path, accounts.FIRST_SHAPE, key)
    old = database.Database(path, accounts.FIRST_SHAPE, key=key)
    who = "user-23456789abcdefghjkmnpq"

    def version_one(db):
        # The rows as version 1 wrote them: an account found by provider and number, and a live session.
        now = clock.written(clock.now())
        db.execute("INSERT INTO account VALUES (?, ?, ?, ?, ?, ?)", (who, key.lock(EMAIL, f"accounts/{who}/email"),
                   key.fingerprint("email", EMAIL), now, now, Stamp(format=1).text()))
        db.execute("INSERT INTO way_in VALUES (?, ?, ?)", (key.fingerprint("way in", "google", "invented-id"), who, "google"))
        # Use the actual v1 session row. Current session opening consults allowance
        # and restricted-session tables that did not exist in this old store.
        session = accounts.new_secret()
        db.execute("INSERT INTO session VALUES (?, ?, ?, ?, ?)",
                   (key.fingerprint("session", session), who, now, now,
                    clock.written(clock.read(now) + timedelta(hours=12))))
        return session
    session = old.write(version_one)
    old.close()
    with pytest.raises(Failure, match="store.key_missing"):
        accounts.upgrade(tmp_path, Key.new())
    assert accounts.upgrade(tmp_path, key)
    assert not accounts.upgrade(tmp_path, key)
    upgraded = accounts.Accounts.in_folder(tmp_path, key)
    assert upgraded.who(session) == who
    # S24: an existing account stays usable for reading, active with nothing accepted or declared, and signs in to the same account,
    # found once by its old provider and number and from then on by issuer.
    standing = upgraded.registration.standing(who)
    assert (standing["state"], standing["needs"], standing["complete"]) == ("active", ["terms", "privacy", "sharing"], False)
    upgraded.registration.allows(who, "reading")
    with pytest.raises(Failure, match="access.terms_changed"):
        upgraded.registration.allows(who, "new")
    for _ in range(2):
        assert upgraded.who(upgraded.enter("google", "invented-id", EMAIL, confirmed=True, issuer=ISSUERS["google"])) == who
    upgraded.close()


def test_only_the_legacy_owner_is_imported_and_can_use_the_old_password(tmp_path):
    destination, source = tmp_path / "new", tmp_path / "legacy"
    key = make_store(destination)
    source.mkdir()
    salt = bytes(range(16))
    digest = hashlib.scrypt(PASSWORD.encode(), salt=salt, n=16384, r=8, p=1, dklen=32).hex()
    row = {"identity": {"id": EMAIL, "email": EMAIL, "name": "Invented Advocate"}, "user_type": "admin",
           "credential": {"algorithm": "scrypt", "salt": salt.hex(), "hash": digest, "n": 16384, "r": 8, "p": 1}}
    (source / "owner.nm").write_text(json.dumps(row), encoding="utf-8")
    (source / "another.nm").write_text(json.dumps(row | {"user_type": "user"}), encoding="utf-8")
    assert import_owner(destination, source) == "One email account was imported"
    assert "preserved" in import_owner(destination, source)
    assert "preserved" in import_owner(destination, tmp_path / "archive-no-longer-present")
    db = database.Database(destination / accounts.NAME, accounts.SHAPE, key=key)
    with db.reading() as opened:
        assert opened.execute("SELECT count(*) FROM account").fetchone()[0] == 1
        assert opened.execute("SELECT provider FROM way_in").fetchone()[0] == "imported_password"
    service = accounts.Accounts(db, key).email_access(lambda _: None)
    assert service.sign_in(EMAIL, PASSWORD, "", "local", "browser").session
    with db.reading() as opened:
        row = opened.execute("SELECT account, credential FROM password").fetchone()
        assert key.unlock(row["credential"], f"accounts/{row['account']}/password").startswith("$argon2id$")
    db.close()


def test_gateway_sends_fixed_mail_and_records_only_its_category(tmp_path, monkeypatch):
    """DR-032: all currently enumerated account-mail purposes are deferred."""
    calls = []
    def forbidden(*args, **kwargs):
        calls.append(True)
        pytest.fail("V1 code mail reached a credential or transport boundary")
    monkeypatch.setattr(keys, "find", forbidden)
    monkeypatch.setattr(mail, "send", forbidden)
    gateway = Gateway(tmp_path)
    for purpose in ("join", "reset", "device", "changed", "existing"):
        code = "123456" if purpose in {"join", "reset", "device"} else None
        with pytest.raises(Failure, match="gateway.not_allowed"):
            gateway.send_access_mail(recipient=EMAIL, purpose=purpose, code=code)
    assert not calls


def test_a_new_password_has_6_to_12_characters_and_is_not_a_common_one():
    for good in ("lamp7k", "riverfoot42", "meadowbrid9e"):
        passwords.check(good, EMAIL)
    short_address = "rk.sharma@example.test"
    for kind, refused in (("Length", "lamp7"), ("Length", "meadowbridge9"), ("Common", "123456"), ("Common", "Password1"),
                          ("Common", "abcabcabc"), ("Common", "RK.Sharma"), ("Common", "Rk Sharma")):
        with pytest.raises(Failure, match="access.password_weak") as caught:
            passwords.check(refused, short_address, "Rk Sharma")
        assert caught.value.kind == kind


def test_a_password_longer_than_12_made_before_still_opens_its_account():
    longer = "a password from the earlier rules"
    assert passwords.matches(longer, passwords.make(longer))

@pytest.mark.parametrize("password", ["palm7x", "woodbasket12"])
def test_ft39_password_boundary_and_unconfirmed_contact(whole, password):
    app = whole(HOME, working=False, password_only=True)
    browser = Browser(app.app)
    assert browser.post("register", password=password, password_again=password).status_code == 201
    assert browser.post("sign-in", password=password).json()["signed_in"]
    assert browser.me()["contact_unconfirmed"] is True


@pytest.mark.parametrize("password", ["palm7", "woodbasket123", "123456", "abcabcabc"])
def test_st39_invalid_new_password_is_refused_without_account(whole, password):
    app = whole(HOME, working=False, password_only=True)
    browser = Browser(app.app)
    assert browser.post("register", password=password, password_again=password).status_code == 400
    with app.accounts._database.reading() as db:
        assert db.execute("SELECT count(*) FROM account").fetchone()[0] == 0


def test_ft39_throttling_survives_new_browser_and_clears_at_deadline(whole):
    app = whole(HOME, working=False, password_only=True)
    first = Browser(app.app)
    assert first.post("register", password=PASSWORD, password_again=PASSWORD).status_code == 201
    now = clock.now()
    with clock.set_to(now):
        for _ in range(5):
            assert Browser(app.app).post("sign-in", password="not-the-password").status_code == 403
        assert Browser(app.app).post("sign-in", password=PASSWORD).status_code == 429
    with clock.set_to(now + timedelta(minutes=15, microseconds=-1)):
        assert Browser(app.app).post("sign-in", password=PASSWORD).status_code == 429
    with clock.set_to(now + timedelta(minutes=15)):
        assert Browser(app.app).post("sign-in", password=PASSWORD).json()["signed_in"]


def test_st39_twenty_network_attempts_block_new_addresses_but_not_other_networks(whole):
    app = whole(HOME, working=False, password_only=True)
    access = app.accounts.email_access()
    access.register(EMAIL, PASSWORD, PASSWORD, "network-a")
    now = clock.now()
    with clock.set_to(now):
        for number in range(20):
            with pytest.raises(Failure, match="access.signin_failed"):
                access.sign_in(f"unknown-{number}@example.test", "wrong-password", "", "network-a", "")
        with pytest.raises(Failure, match="access.too_many_tries"):
            access.sign_in(EMAIL, PASSWORD, "", "network-a", "")
        assert access.sign_in(EMAIL, PASSWORD, "", "network-b", "").session
    with clock.set_to(now + timedelta(minutes=15)):
        assert access.sign_in(EMAIL, PASSWORD, "", "network-a", "").session

@pytest.mark.parametrize("body", [
    '{"email":"reserved@example.test","email":"new@example.test","password":"riverfoot42","password_again":"riverfoot42"}',
    '{"email":"new@example.test","password":"wrong","password":"riverfoot42","password_again":"riverfoot42"}',
])
def test_st39_ambiguous_credentials_are_refused_before_account_effect(whole, body):
    app = whole(HOME, working=False, password_only=True)
    app.accounts.let_in("reserved@example.test")
    first = Browser(app.app)
    response = first.client.post("/api/email-access/register",
                                 headers={"origin": HOME, "x-nm-page": first.token, "content-type": "application/json"},
                                 content=body)
    assert response.status_code == 400
    with app.accounts._database.reading() as db:
        assert db.execute("SELECT count(*) FROM account").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM access_attempt").fetchone()[0] == 0
    assert first.post("register", password=PASSWORD, password_again=PASSWORD).status_code == 201
