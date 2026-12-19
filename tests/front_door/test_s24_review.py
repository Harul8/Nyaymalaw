"""Independent S24 adverse cases: registration receipts, migration and admission."""
from contextlib import contextmanager

from nm.front_door.accounts import Accounts, NAME, SECOND_SHAPE, upgrade
from nm.front_door.door import Door
from nm.front_door.registration import NOTICES
from nm.shared import clock, identifiers
from nm.shared.database import Database, create
from nm.shared.locking import Key
from nm.shared.stamps import Stamp
from nm.web_page.public import INVENTED_DEMONSTRATION
from standins.gateway import Scripted
from tests.front_door.test_s24_registration import (
    HOME, _callback, _headers, new, nm, rows, settle, standing,  # noqa: F401 (nm fixture)
)
from tests.front_door.test_signed_in import Person


def test_review_registration_receipt_is_protected_and_replays(nm):
    person = new(nm)
    operation = identifiers.new("request")
    fields = {"name": "Invented Independent Name", "declaration": "other",
              "qualification": "Invented Independent Degree", "accepted": dict.fromkeys(NOTICES, 1), "expected": 0}
    first = settle(person, "register", operation, **fields)
    assert first.status_code == 200
    (digest, receipt), = rows(nm, "SELECT digest, result FROM operation WHERE id = ?", operation)
    assert all(value.encode() not in bytes(receipt) for value in (fields["name"], fields["qualification"]))
    assert len(digest) == 64
    assert settle(person, "register", operation, **fields).json() == first.json()
    assert settle(person, "register", operation, **(fields | {"qualification": "Different"})).status_code == 400


def test_review_old_mapping_is_migrated_once_and_never_joins_another_issuer(tmp_path):
    key = Key.new()
    create(tmp_path / NAME, SECOND_SHAPE, key)
    legacy_account = identifiers.new("user")
    at = clock.written(clock.now())
    email = "legacy@example.test"
    db = Database(tmp_path / NAME, SECOND_SHAPE, key=key)

    def seed(conn):
        conn.execute("INSERT INTO account VALUES (?, ?, ?, ?, ?, ?)",
                     (legacy_account, key.lock(email, f"accounts/{legacy_account}/email"),
                      key.fingerprint("email", email), at, at, Stamp(format=1).text()))
        conn.execute("INSERT INTO way_in VALUES (?, ?, ?)",
                     (key.fingerprint("way in", "google", "legacy-subject"), legacy_account, "google"))
    db.write(seed)
    db.close()
    assert upgrade(tmp_path, key)
    accounts = Accounts.in_folder(tmp_path, key, anyone=True, claims=lambda: INVENTED_DEMONSTRATION)
    try:
        first = accounts.enter("google", "legacy-subject", email, confirmed=True, issuer="https://one.example.test")
        second = accounts.enter("google", "legacy-subject", email, confirmed=True, issuer="https://two.example.test")
        again = accounts.enter("google", "legacy-subject", email, confirmed=True, issuer="https://one.example.test")
        assert accounts.who(first) == accounts.who(again) == legacy_account
        assert accounts.who(second) != legacy_account
    finally:
        accounts.close()


def test_review_notice_revision_at_local_admission_refuses_send(nm, monkeypatch):
    person = Person(nm)
    person.sign_in()
    view = person.view().json()["view"]
    headers = _headers(person)
    original = Door.command
    published = False

    @contextmanager
    def publish_at_admission(self, session, account):
        nonlocal published
        if not published:
            published = True
            nm.accounts.registration.publish("terms", "An invented change.", "Revised invented terms.")
        with original(self, session, account):
            yield

    monkeypatch.setattr(Door, "command", publish_at_admission)
    payload = {"version": 3, "view": view, "matter": "new", "words": "Invented request after the notice changed.",
               "expected_revision": 0, "request": identifiers.new("request")}
    assert person.web.post("/api/messages", headers=headers, json=payload).status_code == 403
    assert published and standing(person)["needs"] == ["terms"]
    assert person.web.get("/api/matters").json()["matters"] == []
    assert settle(person, "accept", accepted={"terms": 2}).status_code == 200
    assert person.send("Invented request after acceptance.").status_code == 200


def test_review_replay_and_bad_seal_do_not_reach_provider(whole, monkeypatch):
    captured = []
    original = Scripted._who_is

    def observe(**given):
        captured.append(given["code"])
        return original(**given)

    monkeypatch.setattr(Scripted, "_who_is", staticmethod(observe))
    candidate = whole(HOME, working=False)
    check = candidate.accounts.new_check()
    _, first = _callback(candidate, check)
    assert first.headers["location"] == "/app"
    _, replay = _callback(candidate, check)
    _, forged = _callback(candidate, check[:-1] + ("0" if check[-1] != "0" else "1"))
    assert all("did-not-finish" in reply.headers["location"] for reply in (replay, forged))
    assert captured == ["first-advocate"]


def test_review_registration_body_is_bounded_and_plain(nm):
    person = new(nm)
    headers = _headers(person)
    address = "/api/registration/register"
    assert person.web.post(address, headers=headers, content="{}").status_code == 415
    assert person.web.post(address, headers=headers | {"content-type": "application/json"}, content="x" * 8193).status_code == 413
    raw = '{"operation":"%s","fields":{"name":"\\ud800","declaration":"advocate","expected":0,"accepted":{}}}' % identifiers.new("request")
    assert person.web.post(address, headers=headers | {"content-type": "application/json"}, content=raw).status_code == 400
    assert rows(nm, "SELECT count(*) FROM operation") == [(0,)]
