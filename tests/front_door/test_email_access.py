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
from nm.web_page import public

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
        return self.client.post(f"/api/email-access/{action}", headers={"origin": HOME, "x-nm-page": self.token},
                                json={"email": EMAIL, **fields})

    def sign_out(self):
        reply = self.client.post("/api/sign-out", json={}, headers={"origin": HOME, "x-nm-page": self.me()["page_value"]})
        assert reply.status_code == 200
        self.token = self.me()["email_sign_in"]


@pytest.fixture
def nm(whole):
    letters = []
    return whole(HOME, working=False, mail=letters.append), letters


def test_join_known_and_new_devices_and_reset(nm):
    app, mailbag = nm
    first, second = Browser(app.app), Browser(app.app)
    began = clock.now()
    with clock.set_to(began):
        assert first.post("join").status_code == 200
        join = mailbag[-1].code
        assert first.post("confirm-join", password="password1234", code=join).status_code == 400
        assert first.post("confirm-join", password=PASSWORD, code=join).json()["signed_in"]
        assert second.post("confirm-join", password=PASSWORD, code=join).status_code == 400
        identity = first.me()["person"]
        first.sign_out()
        assert first.post("sign-in", password=PASSWORD).json()["signed_in"]
        assert len(mailbag) == 1
    with clock.set_to(began + timedelta(minutes=2)):
        assert second.post("sign-in", password=PASSWORD).json()["next"] == "device"
        assert not second.me()["signed_in"]
        stranger = Browser(app.app)
        assert stranger.post("confirm-device", code=mailbag[-1].code).status_code == 400
        assert second.post("confirm-device", code=mailbag[-1].code).json()["signed_in"]
        assert second.me()["person"] == identity
        previous_device = first.client.cookies[DEVICE]
        previous_session = first.client.cookies[SESSION]
    with clock.set_to(began + timedelta(minutes=4)):
        reset = Browser(app.app)
        assert reset.post("reset").status_code == 200
        assert reset.post("confirm-reset", password=NEW_PASSWORD, code=mailbag[-1].code).status_code == 200
        assert mailbag[-1].purpose == "changed"
        assert not reset.me()["signed_in"] and not first.me()["signed_in"] and not second.me()["signed_in"]
        assert app.accounts.who(previous_session) is None
        assert first.client.cookies[DEVICE] == previous_device
    with clock.set_to(began + timedelta(minutes=6)):
        first.token = first.me()["email_sign_in"]
        assert first.post("sign-in", password=PASSWORD).status_code == 403
        assert first.post("sign-in", password=NEW_PASSWORD).json()["next"] == "device"
        assert first.post("confirm-device", code=mailbag[-1].code).json()["password_changed"]


def test_codes_share_the_page_answer_and_have_limits(nm):
    app, mailbag = nm
    first = Browser(app.app)
    start = clock.now()
    with clock.set_to(start):
        stranger = first.post("reset", email="stranger@example.test")
        assert stranger.status_code == 200 and not mailbag
        assert first.post("join").json() == stranger.json()
        code = mailbag[-1].code
        assert first.post("join").status_code == 429
        wrong = "000000" if code != "000000" else "000001"
        for _ in range(5):
            assert first.post("confirm-join", password=PASSWORD, code=wrong).status_code == 400
        assert first.post("confirm-join", password=PASSWORD, code=code).status_code == 400
    with clock.set_to(start + timedelta(minutes=2)):
        assert first.post("join").status_code == 200
        code = mailbag[-1].code
    with clock.set_to(start + timedelta(minutes=17)):
        assert first.post("confirm-join", password=PASSWORD, code=code).status_code == 400


def test_code_and_password_changes_need_our_page(nm):
    app, mailbag = nm
    browser = Browser(app.app)
    for origin, token in (("https://other.example", browser.token), (HOME, "different")):
        reply = browser.client.post("/api/email-access/join", headers={"origin": origin, "x-nm-page": token}, json={"email": EMAIL})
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
    assert eventual_mail.request_code("reset", EMAIL, "new-network") is None
    assert not sent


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
    old = accounts.Accounts(database.Database(path, accounts.FIRST_SHAPE, key=key), key, anyone=True, claims=lambda: public.INVENTED_DEMONSTRATION)
    session = old.enter("google", "invented-id", EMAIL, confirmed=True)
    who = old.who(session)
    old.close()
    with pytest.raises(Failure, match="store.key_missing"):
        accounts.upgrade(tmp_path, Key.new())
    assert accounts.upgrade(tmp_path, key)
    assert not accounts.upgrade(tmp_path, key)
    upgraded = accounts.Accounts.in_folder(tmp_path, key)
    assert upgraded.who(session) == who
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
    assert service.sign_in(EMAIL, PASSWORD, "", "local", "browser").purpose == "device"
    with db.reading() as opened:
        row = opened.execute("SELECT account, credential FROM password").fetchone()
        assert key.unlock(row["credential"], f"accounts/{row['account']}/password").startswith("$argon2id$")
    db.close()


def test_gateway_sends_fixed_mail_and_records_only_its_category(tmp_path, monkeypatch):
    sent, logged = [], []
    monkeypatch.setattr(keys, "find", lambda *_: json.dumps({"sender": "sender@example.test", "password": "invented"}))
    monkeypatch.setattr(mail, "send", lambda letter, *_: sent.append(letter))
    monkeypatch.setattr("nm.records.outgoing", lambda **fields: logged.append(fields))
    Gateway(tmp_path).send_access_mail(recipient=EMAIL, purpose="reset", code="123456")
    assert "123456" in sent[0].get_content()
    assert "reset your password" in sent[0].get_content() and "https://" not in sent[0].get_content()
    assert logged[0]["material"] == "an account email" and logged[0]["step"] == "H55 mail_reset"
    assert EMAIL not in repr(logged) and "123456" not in repr(logged)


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
