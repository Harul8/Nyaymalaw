"""S24: registration, separate identities, notices accepted one by one and checked on every request, and the owner's identity
(docs/build_pass/5h items S24; the expected list is in the evidence history, written before this code). Everything here is invented."""
import json
import re
import threading
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from nm.front_door import registration
from nm.front_door.addresses import CHECK, SESSION
from nm.front_door.cards import H51
from nm.front_door.words import TOLD
from nm.front_door.registration import CAUTION, NOTICES
from nm.gateway.evaluation import Evaluation
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.web_page import WORKSPACE
from standins.gateway import ISSUERS, hand_in
from tests.front_door.test_signed_in import HOME, Person
from tests.registered import private_mode, register_private, retire_private
from tests.gateway.test_s5_evaluation import approve, change, exercise  # noqa: F401  (`exercise` is a fixture)

HELD = TOLD["access.terms_changed"]

EMAIL = "learned.advocate@example.test"
PASSWORD = "riverfoot42"
ALL = list(NOTICES)


def _headers(person):
    return {"origin": HOME, "x-nm-page": person.me()["page_value"]}


def settle(person, action, operation=None, headers=None, **fields):
    restricted = action == "edit" and person.me().get("restricted", False)
    if action == "edit":
        private_mode(person.web, HOME, "profile")
    try:
        return person.web.post(f"/api/registration/{action}", headers=headers or _headers(person),
                               json={"operation": operation or identifiers.new("request"), "fields": fields})
    finally:
        if action == "edit" and not restricted:
            private_mode(person.web, HOME, "workspace")


def standing(person):
    return person.me()["account"]


def revisions(person, *names):
    return {notice["name"]: notice["revision"] for notice in standing(person)["notices"] if not names or notice["name"] in names}


def register(person, declaration="advocate", qualification=None, name="Asha Rao", accepted=None):
    fields = {"name": name, "declaration": declaration, "accepted": revisions(person) if accepted is None else accepted,
              "expected": standing(person)["revision"]}
    if qualification is not None:
        fields["qualification"] = qualification
    return settle(person, "register", **fields)


def rows(nm, sql, *given):
    with nm.accounts._database.reading() as db:
        return [tuple(row) for row in db.execute(sql, given)]


def matter_reach(person):
    """Every way a person reaches a matter, and its status."""
    return {"list": person.web.get("/api/matters").status_code, "view": person.web.get("/api/view").status_code,
            "send": person.send().status_code}


class Password:
    """A browser that makes and uses a password account."""

    def __init__(self, nm, email=EMAIL):
        self.web, self.email = TestClient(nm.app, base_url=HOME), email
        self.token = self.web.get("/api/me").json()["email_sign_in"]

    def post(self, action, **fields):
        result = self.web.post(f"/api/email-access/{action}", headers={"origin": HOME, "x-nm-page": self.token},
                               json={"email": self.email, **fields})
        if action == "sign-in" and result.status_code == 200 and result.json().get("signed_in"):
            retire_private(self.web, HOME)
            register_private(self.web, HOME)
        return result

    def join(self):
        assert self.post("register", password=PASSWORD, password_again=PASSWORD).status_code == 201
        assert self.post("sign-in", password=PASSWORD).json()["signed_in"]
        person = Person.__new__(Person)
        person.web = self.web
        return person


@pytest.fixture
def nm(whole):
    return whole(HOME, working=False, mail=lambda _: None)


def new(nm, code="first-advocate", provider="google"):
    person = Person(nm)
    assert person.sign_in(code, provider, register=False).headers["location"] == WORKSPACE
    return person


# ----------------------------------------------------------------------------------------------------- FT-24a, b, c, f, g, ST-24d ---

@pytest.mark.parametrize("way", ["google", "microsoft", "password"])
def test_ft24a_every_way_in_leads_a_new_person_to_registration_before_any_matter(nm, way):
    person = Password(nm).join() if way == "password" else new(nm, provider=way)
    me = person.me()
    assert me["account"]["state"] == "registering" and me["account"]["needs"] == ALL and not me["account"]["complete"]
    reach = matter_reach(person)
    assert reach == {"list": 403, "view": 403, "send": 403}
    assert person.web.get("/api/matters").json()["told"] == HELD
    assert rows(nm, "SELECT count(*) FROM activation") == [(0,)]
    assert register(person).status_code == 200
    assert standing(person)["state"] == "active"
    assert matter_reach(person)["list"] == 200 and person.send().status_code == 200


def test_ft24b_each_notice_is_accepted_on_its_own_with_its_revision_and_time(nm):
    person = new(nm)
    account = nm.accounts.who(person.web.cookies[SESSION])
    answer = register(person, accepted={})
    assert answer.status_code == 200 and answer.json()["standing"]["state"] == "registering"
    assert answer.json()["standing"]["complete"] and answer.json()["standing"]["needs"] == ALL
    between = {}
    for name in ALL:
        before = clock.written(clock.now())
        done = settle(person, "accept", accepted={name: 1}).json()["standing"]
        between[name] = (before, clock.written(clock.now()))
        assert [n for n in ALL if n not in between] == done["needs"]
    assert done["state"] == "active"
    saved = rows(nm, "SELECT notice, revision, at FROM acceptance WHERE account = ? ORDER BY at", account)
    assert [(name, revision) for name, revision, _ in saved] == [(name, 1) for name in ALL]
    assert all(between[name][0] <= at <= between[name][1] for name, _, at in saved), "three dated choices, each at its own moment"
    shown = {notice["name"]: notice["accepted"] for notice in done["notices"]}
    assert shown == {name: at for name, _, at in saved}


@pytest.mark.parametrize("declined", ALL)
def test_ft24c_declining_any_one_notice_leaves_the_account_registering(nm, declined):
    person = new(nm)
    answer = register(person, accepted={name: 1 for name in ALL if name != declined})
    assert answer.json()["standing"]["state"] == "registering" and answer.json()["standing"]["needs"] == [declined]
    assert matter_reach(person) == {"list": 403, "view": 403, "send": 403}
    assert rows(nm, "SELECT count(*) FROM activation") == [(0,)]


@pytest.mark.parametrize("declaration, qualification", [("advocate", None), ("other", "LL.M., company secretary"), ("none", None)])
def test_ft24f_g_each_statement_registers_as_stated_and_only_the_undeclared_see_the_caution(nm, declaration, qualification):
    person = new(nm)
    me = person.me()
    assert me["caution_text"] == "NM is built for lawyers. Do not act on its replies or drafts without a lawyer." == CAUTION
    done = register(person, declaration, qualification).json()["standing"]
    assert done["state"] == "active" and done["declaration"] == declaration and done["qualification"] == (qualification or "")
    assert done["caution"] == ("" if declaration == "advocate" else CAUTION)
    changed = settle(person, "edit", name="Asha Rao", declaration="none", expected=done["revision"]).json()["standing"]
    assert changed["declaration"] == "none" and changed["qualification"] == "" and changed["caution"] == CAUTION


def test_st24d_only_the_needed_fields_are_asked_and_no_enrolment_is_checked():
    asked = H51.tasks["settle"].takes["fields"].kind.schema["properties"]
    assert set(asked) == {"name", "declaration", "qualification", "accepted", "expected"}
    assert set(asked["accepted"]["properties"]) == set(NOTICES)
    assert set(H51.tasks["settle"].takes["fields"].kind.schema["properties"]["declaration"]["enum"]) - {None} == {"advocate", "other", "none"}


def test_st24d_an_unknown_field_such_as_an_enrolment_number_is_refused_with_nothing_written(nm):
    person = new(nm)
    before = rows(nm, "SELECT * FROM profile")
    answer = settle(person, "register", name="Asha Rao", declaration="advocate", accepted=revisions(person), expected=0,
                    enrolment="MAH/1234/2019")
    assert answer.status_code == 400 and rows(nm, "SELECT * FROM profile") == before


# --------------------------------------------------------------------------------------------------- FT-24d, IT-24, FT-24e1-3 ---

def test_ft24d_it24_a_notice_changed_while_the_form_was_open_must_be_accepted_as_it_now_is(nm):
    person = new(nm)
    seen = revisions(person)
    old = person.web.get("/legal/notices/privacy/1")
    assert old.status_code == 200 and old.headers["content-type"].startswith("text/plain")
    assert "What NM keeps about you" in old.text and "Revision 1" in old.text
    revised = "Invented practice notice. The papers are kept in the new disposable store.\n<example> is literal text."
    nm.accounts.registration.publish("privacy", "Where invented papers are kept has changed.", revised)
    answer = register(person, accepted=seen)
    assert answer.status_code == 403 and answer.json()["told"] == HELD
    assert rows(nm, "SELECT count(*) FROM acceptance") == [(0,)] and standing(person)["state"] == "registering"
    current = {notice["name"]: notice for notice in standing(person)["notices"]}["privacy"]
    assert current["revision"] == 2 and current["summary"] == "Where invented papers are kept has changed."
    assert len(current["previous"]) == 1 and current["previous"][0]["revision"] == 1
    assert current["previous"][0]["published"] in old.text
    assert person.web.get("/legal/notices/privacy/1").text == old.text
    current_text = person.web.get("/legal/notices/privacy/2")
    assert current_text.status_code == 200 and current_text.headers["content-type"].startswith("text/plain")
    assert "Revision 2" in current_text.text and current["published"] in current_text.text and revised in current_text.text
    assert person.web.get("/legal/notices/privacy/3").status_code == 404
    assert person.web.get("/legal/notices/nonexistent/1").status_code == 404
    with pytest.raises(Failure, match="handover.refused"):
        nm.accounts.registration.publish("privacy", "Summary alone.", "")
    with pytest.raises(Failure, match="handover.refused"):
        nm.accounts.registration.publish("privacy", "Another summary of the same text.", revised)
    assert revisions(person)["privacy"] == 2
    assert register(person).json()["standing"]["state"] == "active"
    assert ("privacy", 2) in rows(nm, "SELECT notice, revision FROM acceptance")
    assert ("privacy", 1) not in rows(nm, "SELECT notice, revision FROM acceptance")


@pytest.mark.parametrize("changed", ALL)
def test_ft24e_a_changed_notice_holds_new_material_and_continuing_but_never_reading(nm, changed):
    person = Person(nm)
    person.sign_in()
    sent = person.send("Invented question about a delivery note.")
    assert sent.status_code == 200
    matter = sent.json()["matter"]
    profile = standing(person)
    nm.accounts.registration.publish(changed, "An invented change for this test.",
                                     "Revised practice text for the selected notice, with an altered test arrangement.")
    now = standing(person)
    assert now["state"] == "active" and now["needs"] == [changed]
    assert person.send("A second invented question.", matter=matter, expected_revision=1).status_code == 403
    assert person.send("A new matter.").status_code == 403
    # Papers and dictation: the same request is refused for its own fault before and after, and held only while the notice is current.
    assert {action: paper(person, action) for action in ("start", "dictate", "cancel")} == {"start": 403, "dictate": 403, "cancel": 400}
    assert person.read(matter).status_code == 200, "reading stays open"
    assert person.web.get("/api/matters").status_code == 200
    edited = settle(person, "edit", name="Asha R.", declaration="advocate", expected=profile["revision"])
    assert edited.status_code == 200 and edited.json()["standing"]["needs"] == [changed], "an edit never accepts a notice"
    others = {notice["name"]: notice["accepted"] for notice in now["notices"] if notice["name"] != changed}
    assert all(others.values())
    accepted = settle(person, "accept", accepted=revisions(person, changed)).json()["standing"]
    assert accepted["needs"] == [] and {n["name"]: n["accepted"] for n in accepted["notices"] if n["name"] != changed} == others
    assert {action: paper(person, action) for action in ("start", "dictate", "cancel")} == {"start": 400, "dictate": 400, "cancel": 400}
    assert person.send("A second invented question.", matter=matter, expected_revision=1).status_code == 200


def paper(person, action):
    return person.web.post(f"/api/papers/{action}", headers=_headers(person), json={"version": 3}).status_code


def test_ft24e_accepting_one_changed_notice_does_not_accept_another(nm):
    person = Person(nm)
    person.sign_in()
    nm.accounts.registration.publish("terms", "Invented change one.", "New invented terms for this exercise.")
    nm.accounts.registration.publish("sharing", "Invented change two.", "New invented sharing arrangements for this exercise.")
    assert standing(person)["needs"] == ["terms", "sharing"]
    assert settle(person, "accept", accepted=revisions(person, "terms")).json()["standing"]["needs"] == ["sharing"]
    assert person.send().status_code == 403


def test_ft24e_work_already_queued_still_goes_ahead_under_a_changed_notice(nm):
    person = Person(nm)
    person.sign_in()
    matter = person.send("Invented question queued before the change.").json()["matter"]
    nm.accounts.registration.publish("sharing", "Invented change to sharing.", "Revised practice sharing arrangements.")
    nm.worker.start()
    for _ in range(200):
        entries = person.read(matter).json()["entries"]
        if any(entry.get("kind") != "advocate" and entry.get("reply") for entry in entries) or len(entries) > 1:
            break
        threading.Event().wait(0.1)
    assert len(person.read(matter).json()["entries"]) > 1, "the reply to what was already requested arrived"
    assert person.send("Something new.", matter=matter, expected_revision=1).status_code == 403


def _control(person, matter, action):
    opened = person.view(matter).json()
    read = person.web.get(f"/api/matters/{matter}", headers={"x-nm-view": opened["view"]}).json()
    return person.web.post("/api/control", headers=_headers(person), json={
        "version": 3, "view": opened["view"], "matter": matter, "control": read["control"], "expected_change": read["turn_change"],
        "expected_revision": read["revision"], "action": action, "request": identifiers.new("request")})


def test_ft24e_stop_is_allowed_and_continue_waits_for_the_current_notice(nm):
    person = Person(nm)
    person.sign_in()
    matter = person.send("Invented question that will be stopped.").json()["matter"]
    nm.accounts.registration.publish("terms", "Invented change.", "Revised practice terms.")
    stopped = _control(person, matter, "stop")
    assert stopped.status_code == 200 and stopped.json()["state"] == "stopped", "Stop always goes ahead"
    held = _control(person, matter, "continue")
    assert held.status_code == 403 and held.json()["told"] == HELD
    settle(person, "accept", accepted=revisions(person, "terms"))
    resumed = _control(person, matter, "continue")
    assert resumed.status_code == 200 and resumed.json()["state"] == "waiting"


# --------------------------------------------------------------------------------------------- FT-24h, ST-24b, FT-24i, FT-24k ---

def test_ft24h_st24b_the_same_address_from_another_way_in_is_a_separate_account(nm):
    first = Person(nm)
    first.sign_in()
    matter = first.send("Invented question in the first account.").json()["matter"]
    by_microsoft = new(nm, provider="microsoft")
    by_password = Password(nm, "first.advocate@example.com").join()
    accounts = {first.me()["person"], by_microsoft.me()["person"], by_password.me()["person"]}
    assert len(accounts) == 3, "an address never joins accounts"
    for other in (by_microsoft, by_password):
        assert standing(other)["state"] == "registering"
        register(other)
        assert other.web.get("/api/matters").json()["matters"] == []
        assert other.web.get(f"/api/matters/{matter}").status_code in (403, 404)
    assert len(rows(nm, "SELECT DISTINCT account FROM identity")) == 2


def test_ft24h_one_daily_allowance_counts_every_way_in_and_recovers_the_next_india_day(nm, monkeypatch):
    monkeypatch.setattr(registration, "JOINS_A_DAY", 2)
    day = datetime(2026, 12, 21, 23, 0, tzinfo=clock.INDIA)
    with clock.set_to(day):
        existing = Person(nm)
        existing.sign_in()
        by_password = Password(nm).join()
        assert register(by_password).json()["standing"]["state"] == "active"
        late = new(nm, "second-advocate")
        refused = register(late)
        assert refused.status_code == 429 and refused.json()["told"] == "NM is not taking new accounts at present."
        assert standing(late)["state"] == "registering"
        assert existing.send("An existing advocate continues.").status_code == 200
    with clock.set_to(day + timedelta(hours=1)):
        assert register(late).json()["standing"]["state"] == "active"
    assert rows(nm, "SELECT count(*) FROM activation") == [(3,)]


def test_ft24i_an_address_the_provider_has_not_confirmed_is_never_treated_as_confirmed(nm):
    secret = nm.accounts.enter("google", "unconfirmed-number", "unconfirmed@example.test", confirmed=False, issuer=ISSUERS["google"])
    person = Person(nm)
    person.web.cookies.set(SESSION, secret)
    register_private(person.web, HOME)
    assert person.me()["contact_unconfirmed"] is True
    with pytest.raises(Failure, match="access.not_yours"):
        nm.accounts.designate_owner("unconfirmed@example.test", "google")
    assert Password(nm).join().me()["contact_unconfirmed"] is True


def test_ft24k_an_imported_account_is_active_with_nothing_accepted_and_reads_but_sends_nothing_new(nm):
    access = nm.accounts.email_access()
    import hashlib
    salt = bytes(range(16))
    digest = hashlib.scrypt(PASSWORD.encode(), salt=salt, n=16384, r=8, p=1, dklen=32).hex()
    assert access.import_legacy(EMAIL, f"scrypt:{salt.hex()}:{digest}")
    browser = Password(nm)
    assert browser.post("sign-in", password=PASSWORD).json()["signed_in"]
    person = Person.__new__(Person)
    person.web = browser.web
    now = standing(person)
    assert (now["state"], now["needs"], now["complete"], now["declaration"]) == ("active", ALL, False, "")
    assert person.web.get("/api/matters").status_code == 200 and person.send().status_code == 403
    settle(person, "accept", accepted=revisions(person))
    assert person.send().status_code == 403, "details are still missing"
    settle(person, "edit", name="Asha Rao", declaration="advocate", expected=standing(person)["revision"])
    assert person.send().status_code == 200


# ----------------------------------------------------------------------------------------------------------------- ST-24a+ ---

def _callback(nm, check, code="first-advocate"):
    person = Person(nm)
    person.web.cookies.set(CHECK, f"google.{check}")
    return person, person.web.get("/sign-in/return", params={"check": check, "code": code}, follow_redirects=False)


def _effects(nm):
    return rows(nm, "SELECT (SELECT count(*) FROM account), (SELECT count(*) FROM session), (SELECT count(*) FROM identity)")


@pytest.mark.parametrize("what", ["wrong state", "replayed", "older than ten minutes", "forged seal", "from the future"])
def test_st24a_a_callback_that_is_not_this_sign_in_s_own_and_fresh_opens_nothing(nm, what):
    check = nm.accounts.new_check()
    if what == "replayed":
        _, first = _callback(nm, check)
        assert first.headers["location"] == WORKSPACE
    before = _effects(nm)
    if what == "wrong state":
        person = Person(nm)
        person.web.cookies.set(CHECK, f"google.{nm.accounts.new_check()}")
        answer = person.web.get("/sign-in/return", params={"check": check, "code": "first-advocate"}, follow_redirects=False)
    elif what == "older than ten minutes":
        with clock.set_to(clock.now() + timedelta(seconds=registration.CALLBACK_SECONDS + 1)):
            person, answer = _callback(nm, check)
    elif what == "from the future":
        with clock.set_to(clock.now() - timedelta(seconds=30)):
            person, answer = _callback(nm, check)
    elif what == "forged seal":
        person, answer = _callback(nm, check[:-4] + ("0000" if not check.endswith("0000") else "1111"))
    else:
        person, answer = _callback(nm, check)
    assert answer.headers["location"] == WORKSPACE + "?sign-in=did-not-finish" and not person.me()["signed_in"]
    assert _effects(nm) == before


# ------------------------------------------------------------------------------------------------------------- ST-24c, ST-24c+ ---

def test_st24c_only_a_live_session_of_the_designated_identity_gives_owner_proof(nm):
    owner = Person(nm)
    owner.sign_in()
    by_microsoft = new(nm, provider="microsoft")
    by_password = Password(nm, "first.advocate@example.com").join()
    designated = nm.accounts.designate_owner("first.advocate@example.com", "google")
    proof = nm.accounts.owner_proof(owner.web.cookies[SESSION])
    assert nm.accounts.owner_authority(proof) == designated == nm.accounts.designated_proof()
    for other in (by_microsoft, by_password):
        with pytest.raises(Failure, match="access.not_yours"):
            nm.accounts.owner_proof(other.web.cookies[SESSION])
    with pytest.raises(Failure, match="access.not_yours"):
        nm.accounts.designate_owner("nobody@example.test", "google")
    secret = owner.web.cookies[SESSION]
    owner.web.post("/api/sign-out", json={}, headers=_headers(owner))
    with pytest.raises(Failure, match="access.not_signed_in"):
        nm.accounts.owner_proof(secret)
    with pytest.raises(Failure, match="access.not_yours"):
        nm.accounts.owner_authority(proof)
    again = Person(nm)
    again.sign_in()
    with clock.set_to(clock.now() + timedelta(hours=13)):
        with pytest.raises(Failure, match="access.not_signed_in"):
            nm.accounts.owner_proof(again.web.cookies[SESSION])


def test_st24c_s5_approvals_take_only_the_designated_live_proof_and_none_is_carried_over(nm, exercise):
    _, earlier, ledger, trial, token, _, a, b, (lead, _), _ = exercise
    approve(earlier, token, lead)
    owner = Person(nm)
    owner.sign_in()
    by_password = Password(nm, "first.advocate@example.com").join()
    nm.accounts.designate_owner("first.advocate@example.com", "google")
    replaced = Evaluation(trial=trial, owner_proof=nm.accounts.designated_proof(), maximum=40, ledger=ledger,
                          adapters={adapter.spec.adapter: adapter for adapter in (a, b)}, settings=(lead,),
                          owner_authority=nm.accounts.owner_authority)
    proof = nm.accounts.owner_proof(owner.web.cookies[SESSION])
    with pytest.raises(Failure, match="gateway.not_allowed"):
        change(replaced, proof, lead, "withdraw", 2)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        change(replaced, token, lead, "propose", 2)
    fresh = Evaluation(trial=identifiers.new("job"), owner_proof=nm.accounts.designated_proof(), maximum=40, ledger=ledger,
                       adapters={adapter.spec.adapter: adapter for adapter in (a, b)}, settings=(lead,),
                       owner_authority=nm.accounts.owner_authority)
    approve(fresh, nm.accounts.owner_proof(owner.web.cookies[SESSION]), lead)
    with pytest.raises(Failure, match="access.not_yours"):
        nm.accounts.owner_proof(by_password.web.cookies[SESSION])
    assert owner.web.post("/api/sign-out", json={}, headers=_headers(owner)).status_code == 200
    with pytest.raises(Failure, match="gateway.not_allowed"):
        change(fresh, proof, lead, "withdraw", 2)


# ------------------------------------------------------------------------------------------------------------------- H51 card ---

def test_h51_the_same_operation_gives_the_same_result_once_and_a_changed_one_is_refused(nm):
    person = new(nm)
    operation = identifiers.new("request")
    fields = {"name": "Asha Rao", "declaration": "advocate", "accepted": revisions(person), "expected": 0}
    first = settle(person, "register", operation, **fields)
    again = settle(person, "register", operation, **fields)
    assert first.status_code == again.status_code == 200 and first.json() == again.json()
    assert rows(nm, "SELECT count(*) FROM acceptance") == [(3,)] and rows(nm, "SELECT count(*) FROM activation") == [(1,)]
    conflict = settle(person, "register", operation, **(fields | {"name": "Someone Else"}))
    assert conflict.status_code == 400 and standing(person)["name"] == "Asha Rao"


def test_h51_a_stale_profile_revision_is_refused_and_the_current_values_stay(nm):
    person = Person(nm)
    person.sign_in()
    revision = standing(person)["revision"]
    assert settle(person, "edit", name="First Edit", declaration="advocate", expected=revision).status_code == 200
    stale = settle(person, "edit", name="Second Edit", declaration="none", expected=revision)
    assert stale.status_code == 400 and standing(person)["name"] == "First Edit"


@pytest.mark.parametrize("fields", [
    {"name": "", "declaration": "advocate"}, {"name": "x" * 121, "declaration": "advocate"},
    {"name": "Asha Rao", "declaration": "enrolled"}, {"name": "Asha Rao", "declaration": "other", "qualification": "q" * 201},
    {"name": "Asha Rao", "declaration": "advocate", "accepted": {"terms": 9}},
    {"name": "Asha Rao", "declaration": "advocate", "accepted": {"terms": 0}},
    {"name": "Asha Rao", "declaration": "advocate", "accepted": {"cookies": 1}}])
def test_h51_wrong_values_are_refused_with_nothing_written(nm, fields):
    person = new(nm)
    before = rows(nm, "SELECT * FROM profile"), rows(nm, "SELECT * FROM acceptance"), rows(nm, "SELECT * FROM operation")
    answer = settle(person, "register", **(fields | {"expected": 0}))
    assert answer.status_code in (400, 403)
    assert (rows(nm, "SELECT * FROM profile"), rows(nm, "SELECT * FROM acceptance"), rows(nm, "SELECT * FROM operation")) == before


@pytest.mark.parametrize("headers", [{"origin": "https://elsewhere.example"}, {"origin": HOME}])
def test_h51_a_request_not_from_nm_s_own_page_is_refused(nm, headers):
    person = new(nm)
    answer = settle(person, "register", headers=headers | ({"x-nm-page": person.me()["page_value"]} if "elsewhere" in headers["origin"] else {}),
                    name="Asha Rao", declaration="advocate", accepted=revisions(person), expected=0)
    assert answer.status_code == 403 and rows(nm, "SELECT count(*) FROM acceptance") == [(0,)]


def test_h51_an_unknown_action_is_not_a_route(nm):
    person = new(nm)
    assert settle(person, "activate").status_code == 404


def test_h51_a_body_with_a_repeated_field_is_refused(nm):
    person = new(nm)
    raw = '{"operation": "%s", "fields": {"name": "A", "name": "B", "declaration": "advocate"}}' % identifiers.new("request")
    answer = person.web.post("/api/registration/register", headers=_headers(person) | {"content-type": "application/json"}, content=raw)
    assert answer.status_code == 400 and rows(nm, "SELECT count(*) FROM operation") == [(0,)]


# ------------------------------------------------------------------------------------------------------------- ST-24d race ---

@pytest.mark.parametrize("at_midnight", [False, True])
def test_st24d_two_people_race_for_the_last_slot_and_a_lost_reply_is_retried(nm, monkeypatch, at_midnight):
    monkeypatch.setattr(registration, "JOINS_A_DAY", 1)
    moment = datetime(2026, 12, 22, 23, 59, 59, 900000, tzinfo=clock.INDIA) if at_midnight else datetime(2026, 12, 22, 12, 0, tzinfo=clock.INDIA)
    with clock.set_to(moment):
        by_google = new(nm)
        by_password = Password(nm).join()
        operations = {id(by_google): identifiers.new("request"), id(by_password): identifiers.new("request")}
        fields = {id(p): {"name": "Asha Rao", "declaration": "advocate", "accepted": revisions(p), "expected": 0} for p in (by_google, by_password)}
        headers = {id(p): _headers(p) for p in (by_google, by_password)}
        answers = {}
        start = threading.Barrier(2)

        def race(person):
            start.wait()
            answers[id(person)] = settle(person, "register", operations[id(person)], headers[id(person)], **fields[id(person)])
        threads = [threading.Thread(target=race, args=(p,)) for p in (by_google, by_password)]
        for one in threads:
            one.start()
        for one in threads:
            one.join(30)
        statuses = sorted(answer.status_code for answer in answers.values())
        assert statuses == [200, 429]
        winner = next(p for p in (by_google, by_password) if answers[id(p)].status_code == 200)
        loser = next(p for p in (by_google, by_password) if p is not winner)
        retried = settle(winner, "register", operations[id(winner)], headers[id(winner)], **fields[id(winner)])
        assert retried.json() == answers[id(winner)].json()
        assert rows(nm, "SELECT count(*) FROM activation") == [(1,)]
    if at_midnight:
        with clock.set_to(moment + timedelta(seconds=1)):
            assert register(loser).json()["standing"]["state"] == "active", "the next India day has its own allowance"
        assert rows(nm, "SELECT count(*) FROM activation") == [(2,)]


# ------------------------------------------------------------------------------------------------------------------ IT-24-S26 ---

def test_it24_s26_a_held_eligibility_result_leaves_the_account_registering_with_nothing_kept(whole):
    decided = {"allow": False}

    def grant(db, account, now):
        db.execute("SELECT count(*) FROM activation").fetchone()
        return decided["allow"]
    nm = whole(HOME, working=False)
    nm.accounts.registration._grant = grant
    person = new(nm)
    held = register(person)
    assert held.status_code == 429 and standing(person)["state"] == "registering"
    assert rows(nm, "SELECT count(*) FROM activation") == [(0,)] and rows(nm, "SELECT count(*) FROM acceptance") == [(0,)]
    decided["allow"] = True
    assert register(person).json()["standing"]["state"] == "active"


# --------------------------------------------------------------------------------------------------------------- the page ---

def test_the_page_value_and_the_sign_out_work_while_registering(nm):
    person = new(nm)
    assert person.me()["page_value"]
    assert person.web.post("/api/sign-out", json={}, headers=_headers(person)).status_code == 200
    assert not person.me()["signed_in"]


def test_the_standing_the_page_receives_holds_no_internal_name(nm):
    person = new(nm)
    said = json.dumps(person.me())
    for internal in ("fingerprint", "issuer", "subject", "pretend-google", "user-"):
        assert internal not in said


# ------------------------------------------------------------------------------------------------------------------ FT-24j ---

def test_ft24j_the_same_task_gets_the_same_reply_whatever_the_person_declared(whole):
    """What a person declared never reaches the model: an advocate and someone who is not one asking the same thing are answered alike."""
    asked = []

    def script(call):
        asked.append(json.dumps([call["material"], call.get("rounds"), call.get("instructions")], sort_keys=True))
        return hand_in("Invented reply: the same for everyone.")
    nm = whole(HOME, script)
    replies = []
    for code, declaration in (("first-advocate", "advocate"), ("second-advocate", "none")):
        person = Person(nm)
        person.sign_in(code, register=False)
        register(person, declaration)
        assert standing(person)["caution"] == ("" if declaration == "advocate" else CAUTION)
        matter = person.send("Invented: can a delivery note be relied on without a signature?").json()["matter"]
        for _ in range(300):
            entries = person.read(matter).json()["entries"]
            if any(entry["whose"] == "reply" for entry in entries):
                break
            threading.Event().wait(0.1)
        replies.append([(entry["words"], entry["sources"]) for entry in entries if entry["whose"] == "reply"])
    assert len(asked) == 2 and replies[0] == replies[1] == [("Invented reply: the same for everyone.", [])]
    scrub = lambda text: re.sub(r"(matter|turn|user|request|entry)-[a-z0-9]+", "", text)  # noqa: E731
    assert scrub(asked[0]) == scrub(asked[1]), "the model was given the same thing for both"
    for text in asked:
        assert "Asha Rao" not in text and "not an advocate" not in text


# ----------------------------------------------------------------------------------------------------- the owner's commands ---

def test_the_owner_designates_their_identity_and_publishes_a_notice_from_the_computer(tmp_path):
    from nm import installation, web_page
    from nm.front_door.accounts import Accounts
    folder = tmp_path / "store"
    key = installation.make_store(folder)
    store = Accounts.in_folder(folder, key, anyone=True, claims=lambda: web_page.public.INVENTED_DEMONSTRATION)
    store.enter("google", "owner-number", "owner@example.test", confirmed=True, issuer=ISSUERS["google"])
    store.close()
    with pytest.raises(installation.WrongPlace, match="google, microsoft or password"):
        installation.work(["installation", "--data", str(folder), "--designate-owner", "owner@example.test", "--provider", "yahoo"])
    with pytest.raises(installation.WrongPlace, match="--provider needs"):
        installation.work(["installation", "--data", str(folder), "--designate-owner", "owner@example.test", "--provider"])
    with pytest.raises(installation.WrongPlace, match="no account signs in that way with that email address") as refused:
        installation.work(["installation", "--data", str(folder), "--designate-owner", "owner@example.test", "--provider", "microsoft"])
    assert "access.not_yours" in str(refused.value.__cause__)
    said = installation.work(["installation", "--data", str(folder), "--designate-owner", "owner@example.test", "--provider", "google"])
    assert said.startswith("That identity is now the owner's")
    with pytest.raises(installation.WrongPlace, match="--summary"):
        installation.work(["installation", "--data", str(folder), "--publish-notice", "privacy"])
    with pytest.raises(installation.WrongPlace, match="--text"):
        installation.work(["installation", "--data", str(folder), "--publish-notice", "privacy", "--summary", "Invented."])
    with pytest.raises(installation.WrongPlace, match="one of"):
        installation.work(["installation", "--data", str(folder), "--publish-notice", "cookies", "--summary", "Invented.",
                           "--text", "New invented notice."])
    said = installation.work(["installation", "--data", str(folder), "--publish-notice", "privacy", "--summary", "Invented change.",
                              "--text", "New invented privacy arrangements."])
    assert said.startswith("Privacy notice revision 2 is published")
    store = Accounts.in_folder(folder, key)
    try:
        with store._database.reading() as db:
            assert db.execute("SELECT count(*) FROM owner").fetchone()[0] == 1
            assert [tuple(r) for r in db.execute("SELECT name, revision, summary FROM notice WHERE name = 'privacy' ORDER BY revision")] == [
                ("privacy", 1, "First published."), ("privacy", 2, "Invented change.")]
            assert "What NM keeps about you" in store.registration.notice("privacy", 1)
            assert "New invented privacy arrangements." in store.registration.notice("privacy", 2)
    finally:
        store.close()
