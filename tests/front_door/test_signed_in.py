"""Signing in, and what stands before every request (docs/03_design/part-02-front-door.md, sections 2.1, 3.2, 3.3 and 7)."""
import json
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from nm.front_door.addresses import CHECK, SESSION
from nm.front_door.words import TOLD, told
from nm.shared import clock, identifiers
from nm.shared.failures import CODES, Failure
from nm.web_page import WORKSPACE
from standins.gateway import asks, hand_in, in_order
from standins.gateway import ISSUERS
from tests.registered import register_by_page, register_private, retire_private

HOME = "https://testserver"


class Person:
    """Someone's browser."""

    def __init__(self, nm):
        self.web = TestClient(nm.app, base_url=HOME)

    def sign_in(self, code="first-advocate", provider="google", register=True):
        """Signs in, and (S24) registers a new person as the page would, unless `register` is False."""
        retire_private(self.web, HOME)
        there = self.web.get(f"/sign-in/{provider}", follow_redirects=False)
        check = there.headers["location"].partition("check=")[2]
        back = self.web.get("/sign-in/return", params={"check": check, "code": code}, follow_redirects=False)
        if register and back.headers.get("location") == WORKSPACE:
            register_by_page(self.web, HOME)
        elif back.headers.get("location") == WORKSPACE:
            register_private(self.web, HOME)
        return back

    def me(self):
        return self.web.get("/api/me").json()

    def view(self, matter="new"):
        current = self.web.get("/api/view")
        if current.status_code != 200:
            return current
        return self.web.post("/api/view", json={"version": 3, "matter": matter, "operation": identifiers.new("request"), "previous": current.json().get("view")},
                             headers={"origin": HOME, "x-nm-page": self.me().get("page_value", "")})

    def read_headers(self, matter):
        opened = self.view(matter)
        assert opened.status_code == 200
        return {"x-nm-view": opened.json()["view"]}

    def read(self, matter):
        return self.web.get(f"/api/matters/{matter}", headers=self.read_headers(matter))

    def send(self, words="Can my client still sue?", matter="new", request=None, headers=None, **more):
        opened = self.view(matter)
        if opened.status_code != 200:
            return opened
        return self.web.post("/api/messages", json={"version": 3, "view": opened.json()["view"], "matter": matter, "words": words, "expected_revision": 0, "request": request or identifiers.new("request"), **more},
                             headers={"origin": HOME, "x-nm-page": self.me().get("page_value", "")} | (headers or {}))


@pytest.fixture
def nm(whole):
    return whole(HOME, working=False)


@pytest.fixture
def advocate(nm):
    one = Person(nm)
    one.sign_in()
    return one


@pytest.fixture
def another(nm):
    one = Person(nm)
    one.sign_in("second-advocate")
    return one


# -------------------------------------------------------------------------------------------------------------------- H1, sign in ---

def test_a_person_signs_in_and_finds_the_same_account_again(nm):
    one, same, other = Person(nm), Person(nm), Person(nm)
    assert one.me() == {"signed_in": False, "ways_in": ["google", "microsoft"]}
    back = one.sign_in()
    assert back.headers["location"] == WORKSPACE and one.me()["signed_in"]
    same.sign_in()
    other.sign_in("second-advocate")
    assert one.me()["person"] == same.me()["person"] != other.me()["person"]
    by_microsoft = Person(nm)
    by_microsoft.sign_in(provider="microsoft")
    assert by_microsoft.me()["person"] != one.me()["person"], "two accounts are never joined because their addresses match"


def test_the_session_is_out_of_reach_of_scripts_and_of_other_sites(nm):
    cookie = next(one for one in Person(nm).sign_in().headers.get_list("set-cookie") if one.startswith(SESSION + "="))
    assert SESSION.startswith("__Host-")
    for wanted in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"):
        assert wanted in cookie
    assert "Domain" not in cookie


def test_the_store_holds_no_secret_and_no_address_in_the_clear(nm):
    one = Person(nm)
    one.sign_in()
    with nm.accounts._database.reading() as db:
        kept = json.dumps([[str(value) for value in row] for table in ("account", "way_in", "session", "identity", "profile", "acceptance",
                                                                        "opened_by", "sign_in_check") for row in db.execute(f"SELECT * FROM {table}")])
    assert one.web.cookies[SESSION] not in kept and "example.com" not in kept and "first-advocate" not in kept and "Asha Rao" not in kept, "the name given at registration is kept locked"


@pytest.mark.parametrize("what", ["cancelled", "another check value", "no check value", "a provider NM does not use"])
def test_a_sign_in_that_does_not_finish_opens_nothing_and_says_so(nm, what):
    one = Person(nm)
    if what == "cancelled":
        answer = one.sign_in("cancelled")
    elif what == "another check value":
        one.web.get("/sign-in/google", follow_redirects=False)
        answer = one.web.get("/sign-in/return", params={"check": "x" * 43, "code": "first-advocate"}, follow_redirects=False)
    elif what == "no check value":
        answer = one.web.get("/sign-in/return", params={"check": "x" * 43, "code": "first-advocate"}, follow_redirects=False)
    else:
        answer = one.web.get("/sign-in/elsewhere", follow_redirects=False)
    assert answer.headers["location"] == WORKSPACE + "?sign-in=did-not-finish" and not one.me()["signed_in"]


def test_until_joining_is_built_only_someone_named_on_the_computer_gets_an_account(nm):
    nm.accounts._anyone = False
    one = Person(nm)
    assert one.sign_in().headers["location"] == WORKSPACE + "?sign-in=not-open" and not one.me()["signed_in"]
    with nm.accounts._database.reading() as db:
        assert db.execute("SELECT count(*) FROM account").fetchone()[0] == 0
    nm.accounts.let_in(" First.Advocate@Example.com ")
    assert one.sign_in().headers["location"] == WORKSPACE and one.me()["signed_in"]
    assert Person(nm).sign_in("second-advocate").headers["location"] == WORKSPACE + "?sign-in=not-open"
    with pytest.raises(Failure) as caught:
        nm.accounts.enter("google", "another-number", "first.advocate@example.com", confirmed=False, issuer=ISSUERS["google"])
    assert caught.value.code == "access.joining_full", "an address that the provider has not confirmed lets nobody in"
    nm.accounts.enter("google", "google-first-advocate", "a.new.address@example.com", confirmed=True, issuer=ISSUERS["google"])
    with nm.accounts._database.reading() as db:
        assert db.execute("SELECT count(*) FROM account").fetchone()[0] == 1, "someone with an account is found by their number, whatever their address is now"


def test_a_check_value_works_once(nm):
    one = Person(nm)
    there = one.web.get("/sign-in/google", follow_redirects=False)
    check = there.headers["location"].partition("check=")[2]
    back = {"check": check, "code": "first-advocate"}
    assert one.web.get("/sign-in/return", params=back, follow_redirects=False).headers["location"] == WORKSPACE
    assert CHECK not in one.web.cookies
    assert "did-not-finish" in one.web.get("/sign-in/return", params=back, follow_redirects=False).headers["location"]


def test_a_session_ends_when_signed_out_unused_or_too_old(nm):
    now = clock.now()
    with clock.set_to(now):
        left, unused, used = Person(nm), Person(nm), Person(nm)
        for one in (left, unused, used):
            one.sign_in()
        secret = left.web.cookies[SESSION]
        assert left.web.post("/api/sign-out", headers={"origin": HOME, "x-nm-page": left.me()["page_value"]}).status_code == 200
        assert not left.me()["signed_in"] and nm.accounts.who(secret) is None, "its secret opens nothing any more"
    for hours in range(1, 12):
        with clock.set_to(now + timedelta(hours=hours, minutes=-1)):
            assert used.me()["signed_in"]
    with clock.set_to(now + timedelta(hours=2, seconds=1)):
        assert not unused.me()["signed_in"]
    with clock.set_to(now + timedelta(hours=12, seconds=1)):
        assert not used.me()["signed_in"]


# -------------------------------------------------------------------------------------------------------- what stands before all ---

def test_with_no_session_nothing_is_given_and_nothing_is_taken(nm):
    one, matter = Person(nm), identifiers.new("matter")
    for answer in (one.web.get("/api/matters"), one.web.get(f"/api/matters/{matter}"), one.web.get(f"/api/matters/{matter}/progress"), one.send(),
                   one.web.post("/api/sign-out")):
        assert (answer.status_code, answer.json()) == (401, {"told": "Please sign in."})


@pytest.mark.parametrize("headers", [{"origin": "https://elsewhere.example"}, {"origin": "null"}, {"x-nm-page": ""}, {"x-nm-page": "0" * 64}])
def test_a_change_from_another_site_or_without_the_pages_value_is_refused(nm, advocate, headers):
    """F27 (docs/03_design/journeys.md), on the way in."""
    answer = advocate.send(headers=headers)
    assert (answer.status_code, answer.json()["told"]) == (403, told("access.other_site"))
    without = advocate.web.post("/api/messages", json={}, headers={"x-nm-page": advocate.me()["page_value"]})
    assert without.status_code == 403, "a change that does not say where it comes from"
    assert advocate.web.get("/api/matters").json()["matters"] == []


def test_another_accounts_matter_is_not_found_whatever_is_asked_of_it(nm, advocate, another):
    """F27, for a matter. A matter that does not exist gets the same answer."""
    theirs = advocate.send("My client bought a plot at Kondapur.").json()["matter"]
    for matter in (theirs, identifiers.new("matter")):
        for answer in (another.web.get(f"/api/matters/{matter}"), another.web.get(f"/api/matters/{matter}/progress"), another.send("Show me.", matter)):
            assert (answer.status_code, answer.json()) == (404, {"told": "This could not be found."})
    assert another.web.get("/api/matters").json()["matters"] == []
    assert len(advocate.read(theirs).json()["entries"]) == 1


def test_a_request_that_names_an_account_is_still_the_sessions(nm, advocate, another):
    sent = another.send("Mine.", account=identifiers.new("user")).json()
    assert another.read(sent["matter"]).status_code == 200
    assert advocate.web.get(f"/api/matters/{sent['matter']}").status_code == 404


# ------------------------------------------------------------------------------------------------------------------ H2, sending ---

def test_the_same_message_sent_twice_is_saved_once(advocate):
    request = identifiers.new("request")
    first, again = advocate.send(request=request), advocate.send(request=request)
    assert first.json() == again.json()
    assert len(advocate.read(first.json()["matter"]).json()["entries"]) == 1


@pytest.mark.parametrize("message", [{"words": " "}, {"words": None}, {"matter": "mine"}, {"request": "1"}, {"extra": "1"},
                                     {"expected_revision": None}, {"expected_revision": True}, {"expected_revision": "0"}])
def test_a_message_that_does_not_fit_is_refused_and_nothing_is_saved(advocate, message):
    """F28."""
    sent = {"version": 3, "view": advocate.view().json()["view"], "matter": "new", "words": "A message.", "expected_revision": 0, "request": identifiers.new("request")} | message
    answer = advocate.web.post("/api/messages", json=sent, headers={"origin": HOME, "x-nm-page": advocate.me()["page_value"]})
    assert answer.status_code == 400 and set(answer.json()) == {"told"}
    assert advocate.web.get("/api/matters").json()["matters"] == []


@pytest.mark.parametrize("body", [b"", b"not JSON", b"[]", b'"words"'])
def test_what_is_not_a_message_is_refused_without_being_repeated(advocate, body):
    answer = advocate.web.post("/api/messages", content=body, headers={"origin": HOME, "x-nm-page": advocate.me()["page_value"],
                                                                      "content-type": "application/json"})
    assert answer.status_code == 400 and set(answer.json()) == {"told"}


def test_when_the_store_is_busy_the_page_is_told_and_the_message_can_go_again(nm, advocate):
    value, request = advocate.me()["page_value"], identifiers.new("request")
    view = advocate.view().json()["view"]
    nm.kept._database.next_failures.append("store.busy")
    sent = {"version": 3, "view": view, "matter": "new", "words": "A message.", "expected_revision": 0, "request": request}
    answer = advocate.web.post("/api/messages", json=sent, headers={"origin": HOME, "x-nm-page": value})
    assert (answer.status_code, answer.json()["told"]) == (503, told("store.busy"))
    assert advocate.web.post("/api/messages", json=sent, headers={"origin": HOME, "x-nm-page": value}).status_code == 200


# --------------------------------------------------------------------------------------------------------- H5 and H7, what is shown ---

def test_what_the_page_is_sent_holds_no_label_no_code_and_no_internal_name(nm, advocate):
    sent = advocate.send().json()
    turn, = nm.store.waiting()["turns"]
    held = nm.store.claim(account=turn["account"], turn=turn["turn"], worker=identifiers.new("job"), seconds=60)
    nm.store.set(account=turn["account"], turn=turn["turn"], hold=held["hold"], state="paused", code="gateway.provider_temporary")
    said = advocate.read(sent["matter"])
    assert said.json()["told"] == "The AI service is busy. Everything you wrote is saved."
    for hidden in ("M1", "gateway.", turn["turn"], turn["account"], "provider"):
        assert hidden not in said.text


def test_a_reply_goes_out_with_its_sources_named_and_each_is_read_only_by_its_owner(whole):
    looking = ("search_the_library", {"looking_for": "a notice ending a lease, sent by email"})
    nm = whole(HOME, in_order(asks(looking), hand_in('It "must be in writing" [P1], and an email will do [J1.17, P1]. You asked this [M1].')))
    advocate, another = Person(nm), Person(nm)
    advocate.sign_in()
    another.sign_in("second-advocate")
    sent = advocate.send("My earlier note says [P1] and [M9].").json()
    about = f"/api/matters/{sent['matter']}"
    headers = advocate.read_headers(sent["matter"])
    deadline = clock.now() + timedelta(seconds=20)
    while len((entries := advocate.web.get(about, headers=headers).json()["entries"])) < 2 and clock.now() < deadline:
        time.sleep(0.05)
    asked, reply = entries
    assert asked["words"] == "My earlier note says [P1] and [M9]." and asked["sources"] == [], "what the advocate types is theirs"
    assert reply["words"] == ('It "must be in writing" \ue0001\ue001, and an email will do \ue0002\ue001\ue0001\ue001. You asked this \ue0003\ue001.')
    assert [one[:14] for one in reply["sources"]] == ["The Leases Act", "K. Ramayya vs ", "your message"]
    passage = advocate.web.get(f"{about}/entries/{reply['number']}/sources/1", headers=headers)
    assert passage.json()["called"] == "The Leases Act, 1901, section 12" and "must be in writing" in passage.json()["words"]
    assert "P1" not in passage.text
    assert another.web.get(f"{about}/entries/{reply['number']}/sources/1").status_code == 404
    assert all(advocate.web.get(f"{about}/entries/{place}", headers=headers).status_code in (400, 404, 422) for place in ("2/sources/4", "2/sources/0", "9/sources/1", "1/sources/1"))


def test_the_words_told_are_whole_sentences_for_codes_on_the_list():
    assert set(TOLD) <= set(CODES)
    for words in TOLD.values():
        assert words[0].isupper() and words.endswith(".")
    assert told("paper.locked") == TOLD["unclassified"], "a code of a slice not yet built"


def test_a_mistake_in_nms_own_code_is_told_plainly_and_repeats_nothing(nm, advocate, monkeypatch, capfd):
    def broken(**_):
        raise RuntimeError("Can my client still sue?")
    sent = advocate.send().json()
    monkeypatch.setattr(nm.store, "open_in_view", broken)
    answer = advocate.read(sent["matter"])
    assert (answer.status_code, answer.json()) == (500, {"told": told("unclassified")})
    assert "still sue" not in capfd.readouterr().err


def test_a_session_that_ends_while_its_page_follows_the_work_ends_the_stream(nm, advocate):
    sent = advocate.send().json()
    secret = advocate.web.cookies[SESSION]
    looked = []

    def follow_then_sign_out(**given):
        looked.append(given["after"])
        if len(looked) == 2:
            nm.accounts.leave(secret)
        return real(**given | {"wait": 0})
    real, nm.store.status_in_view = nm.store.status_in_view, follow_then_sign_out
    advocate.read_headers(sent["matter"])
    stream = advocate.web.get(f"/api/matters/{sent['matter']}/progress").text
    assert "event: closed" in stream and "id:" not in stream and len(looked) == 2
    assert advocate.web.get(f"/api/matters/{sent['matter']}/progress").status_code == 401


@pytest.mark.parametrize("code,outcome", [("access.not_yours", "refused"), ("store.busy", "failed")])
def test_a_followed_view_withdrawal_is_recorded_as_refused_and_real_failure_as_failed(nm, advocate, tmp_path, monkeypatch, capfd, code, outcome):
    from nm import installation, records

    matter = advocate.send().json()["matter"]
    headers = advocate.read_headers(matter)
    real = nm.store.status_in_view
    looked = []

    def follow(**given):
        looked.append(given["after"])
        if len(looked) == 2:
            if code == "access.not_yours":
                nm.store.view_open(account=given["account"], browser=given["browser"], matter="new",
                                   previous=given["view"], operation=identifiers.new("request"))
            else:
                raise Failure(code)
        return real(**given | {"wait": 0})

    monkeypatch.setattr(nm.store, "status_in_view", follow)
    folder = tmp_path / "invented"
    installation.make_store(folder)
    records.open_book("web server", folder)
    try:
        stream = advocate.web.get(f"/api/matters/{matter}/progress")
        assert stream.status_code == 200 and "event: closed" in stream.text and "id:" not in stream.text
        assert len(looked) == 2
        with records._book._database.reading() as db:
            events = db.execute("SELECT edge,outcome,code FROM event WHERE step='H5 follow' AND part='front door' ORDER BY rowid").fetchall()
        assert [tuple(one) for one in events] == [("start", None, None), ("end", "done", None), ("end", outcome, code)]
        assert ("FAILED " + code in capfd.readouterr().err) == (outcome == "failed")
        if code == "access.not_yours":
            assert advocate.web.get(f"/api/matters/{matter}", headers=headers).status_code == 404
            assert advocate.web.get(f"/api/matters/{matter}/progress").status_code == 404
        assert advocate.read(matter).status_code == 200
    finally:
        records.close()


def test_s3_revoked_and_foreign_sessions_cannot_replay_an_owned_receipt(advocate, another):
    request = identifiers.new("request")
    original = advocate.send(request=request)
    assert original.status_code == 200
    matter = original.json()["matter"]
    forbidden = another.send("Can my client still sue?", matter, request=request, expected_revision=0)
    assert forbidden.status_code == 404 and matter not in forbidden.text
    old_page = advocate.me()["page_value"]
    advocate.web.post("/api/sign-out", headers={"origin": HOME, "x-nm-page": old_page})
    replay = advocate.web.post("/api/messages", headers={"origin": HOME, "x-nm-page": old_page},
                                 json={"matter": "new", "words": "Can my client still sue?", "request": request, "expected_revision": 0})
    assert replay.status_code == 401 and matter not in replay.text


def test_s3_duplicate_message_fields_are_refused_before_any_effect(advocate):
    request = identifiers.new("request")
    view = advocate.view().json()["view"]
    raw = '{"version":3,"view":"' + view + '","matter":"new","words":"original","words":"changed","request":"' + request + '","expected_revision":0}'
    response = advocate.web.post("/api/messages", content=raw, headers={"origin": HOME, "x-nm-page": advocate.me()["page_value"],
                                                                        "content-type": "application/json"})
    assert response.status_code == 400 and advocate.web.get("/api/matters").json()["matters"] == []
    assert advocate.send("A valid control", request=request).status_code == 200


def test_s3_receipt_is_withheld_if_session_revoked_during_save(nm, advocate, monkeypatch):
    session, request = advocate.web.cookies[SESSION], identifiers.new("request")
    original = nm.store.send_in_view
    committed = []

    def revoke_after_save(**given):
        saved = original(**given)
        committed.append(saved)
        nm.accounts.leave(session)
        return saved

    with monkeypatch.context() as patch:
        patch.setattr(nm.store, "send_in_view", revoke_after_save)
        reply = advocate.send(request=request)
    assert reply.status_code == 401 and len(committed) == 1 and committed[0]["matter"] not in reply.text
    advocate.sign_in()
    replay = advocate.send(request=request)
    assert replay.status_code == 200 and replay.json()["matter"] == committed[0]["matter"]
    assert len(advocate.read(committed[0]["matter"]).json()["entries"]) == 1


def test_s3_wrong_version_and_revocation_before_admission_have_zero_effect(nm, advocate, monkeypatch):
    opened = advocate.view()
    assert opened.status_code == 200
    session = advocate.web.cookies[SESSION]
    headers = {"origin": HOME, "x-nm-page": advocate.me()["page_value"]}
    body = {"version": 3, "view": opened.json()["view"], "matter": "new",
            "request": identifiers.new("request"), "words": "Invented correction", "expected_revision": 0}
    for fields in (body | {"version": 2}, {key: value for key, value in body.items() if key != "view"}):
        assert advocate.web.post("/api/messages", headers=headers, json=fields).status_code == 400
    who = nm.accounts.who
    checked = []
    def revoke_before_command(secret):
        account = who(secret)
        if account and not checked:
            checked.append(account)
            nm.accounts.leave(session)
        return account
    with monkeypatch.context() as patch:
        patch.setattr(nm.accounts, "who", revoke_before_command)
        denied = advocate.web.post("/api/messages", headers=headers, json=body)
    assert denied.status_code == 401
    with nm.kept._database.reading() as db:
        assert db.execute("SELECT count(*) FROM entry").fetchone()[0] == 0
    advocate.sign_in()
    assert advocate.send("Invented permitted control").status_code == 200
