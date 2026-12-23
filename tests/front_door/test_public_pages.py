"""The public pages, which anyone can read before signing in (FR-71; docs/03_design/part-01-web-page.md, section 3.1)."""
import re
from dataclasses import replace
from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient

from nm import web_page
from nm.shared import clock
from nm.front_door import passwords
from nm.front_door.addresses import CHECK
from nm.web_page import public
from nm.web_page import PAGES, WORKSPACE

PUBLIC = {address: web_page.FILES[name] for address, name in PAGES.items() if address != WORKSPACE}
TEXT = {address: path.read_text(encoding="utf-8") for address, path in PUBLIC.items()}


class Read(HTMLParser):
    """What a page holds: its words, the places in it that a link can lead to, and where its own links lead."""

    def __init__(self, text: str):
        super().__init__()
        self.words, self.places, self.links = [], set(), []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        given = dict(attrs)
        assert "style" not in given and not any(name.startswith("on") for name in given), "the content policy would refuse it"
        self.places.add(given.get("id"))
        if tag == "a":
            self.links.append(given["href"])

    def handle_data(self, data):
        self.words += data.split()


def part(text: str, start: str, end: str) -> str:
    return text[text.index(start):text.index(end, text.index(start))]


def test_home_is_the_first_page_and_each_page_is_served(whole):
    nm=whole("http://testserver", working=False, claims=lambda: public.CLOSED)
    snapshot=nm.accounts.public_claims()
    assert snapshot["verified"] and not snapshot["joining_open"]
    with TestClient(nm.app) as web:
        for address in PUBLIC:
            answer = web.get(address)
            assert answer.status_code == 200 and not answer.headers.get("set-cookie")
            text = answer.text
            # Every file the page asks for is asked for at this release's own address (files.py, VERSIONED); with those put back,
            # the page is compared exactly as before.
            releases = set(re.findall(r'"/static/v/([0-9a-f]{16})/', text))
            assert len(releases) == 1 and '"/static/' not in text.replace('"/static/v/', "")
            text = text.replace(f"/static/v/{releases.pop()}/", "/static/")
            if address == "/legal":
                index = part(text, '<section id="notice-versions"', "</section>") + "</section>"
                assert "Current revision 1" in index and index.count("Current revision 1") == 3
                label = '<p class="quiet">Original draft. <a href="#notice-versions">Read the published dated versions.</a></p>'
                assert text.count(label) == 3
                text = text.replace(index, "", 1).replace(label, "")
            # Only the named H75 values may differ from the approved template;
            # all other static text and ordering remain an exact check.
            for field,tag,identity in (("web","span","web-discovery-status"),("evidence","span","evidence-status"),
                                       ("trial","p","trial-status"),("allowance","p","allowance-status"),("holdings","p","holdings-status")):
                marker=f'<!-- h75:{field} -->'
                if marker in TEXT[address]:
                    start=f'<{tag} id="{identity}">'
                    actual=part(text,start,f"</{tag}>")
                    assert marker not in actual and actual!=start
                    if field=="trial":
                        assert f'{snapshot["trial"]} units' in actual
                    if field=="allowance":
                        assert f'{snapshot["cap"]} test units' in actual and f'{snapshot["earning"]} units' in actual
                    text=text.replace(actual,start+marker,1)
            assert text == TEXT[address]
        assert "<h1>Research, advice and drafts" in web.get("/").text and "Continue with Google" in web.get(WORKSPACE).text


@pytest.mark.parametrize("address", PUBLIC)
def test_every_link_leads_somewhere_on_this_website(address):
    for link in Read(TEXT[address]).links:
        page, _, place = link.partition("#")
        assert (page or address) in PAGES, link
        assert not place or place in Read(TEXT[page or address]).places, link
    assert "//" not in TEXT[address], "nothing comes from another website"


def test_what_frames_the_pages_is_the_same_on_every_one():
    frames = {part(text, "<aside", "</header>").replace(' aria-current="page"', "") + part(text, "<footer", "</html>") for text in TEXT.values()}
    assert len(frames) == 1
    for address, text in TEXT.items():
        assert re.findall(r'<a href="([^"]+)" aria-current="page"', text) == ([address] if address not in ("/", "/legal") else [])


def test_how_nm_works_says_what_the_picture_in_the_design_says():
    """4G P1 H80 supersedes the retired illustration. Protect both readable versions and their order."""
    stages = ("Your papers come in", "NM understands the matter", "NM finds the law",
              "NM writes the answer", "Checked before you see it", "Your work is kept")
    versions = []
    for address in ("/", "/how-it-works"):
        section = part(TEXT[address], '<section id="how"', "</section>")
        assert re.findall(r'<h3><span class="number">(\d+)</span> ([^<]+)</h3>', section) == [
            (str(number), name) for number, name in enumerate(stages, 1)]
        words = [word.lower() for word in Read(section).words]
        versions.append(words[words.index("six"):])
    assert versions[0] == versions[1]


def test_the_figures_are_the_ones_the_requirements_record():
    # Requirements v2.2 Appendix A, 14 Dec 2026. Match positions as well as values.
    # The "others" row combines 14 Union instruments of unrecorded standing with 2 Union and 2 Telangana others.
    shown = re.findall(r"<td>([\d,]+)</td>", TEXT["/what-it-holds"])
    assert shown == [
        "29,748", "1950", "2026", "4,289", "1954", "2018",
        "849", "325", "1,174", "203", "2", "205", "103", "3", "106",
        "88", "30", "118", "16", "2", "18", "1,259", "362", "1,621",
    ]
    for figure in ("29,748", "4,289", "1,621"):
        assert figure in shown and figure in TEXT["/"]


def test_no_detail_is_left_as_a_blank_to_fill():
    for text in TEXT.values():
        assert not re.search(r"\[[^\]]*\]", " ".join(Read(text).words))


def _effects(nm):
    with nm.accounts._database.reading() as db:
        return {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("account", "session", "way_in", "password", "email_join", "email_code",
                              "identity", "profile", "acceptance", "activation", "operation", "sign_in_check", "opened_by", "owner",
                              "account_security", "identity_address", "retired_identity", "security_challenge", "security_receipt", "security_pending",
                              "registration_pending", "trial_mark", "allowance", "allowance_work", "allowance_adjustment", "actual_expense", "actual_expense_total")}


def test_ft24_notice_index_is_current_public_and_has_immutable_earlier_text(whole):
    nm = whole("https://testserver", working=False, password_only=True, claims=lambda: public.CLOSED)
    before = _effects(nm)
    with TestClient(nm.app, base_url="https://testserver") as anonymous:
        initial = anonymous.get("/legal")
        old = anonymous.get("/legal/notices/privacy/1")
        assert initial.status_code == old.status_code == 200
        assert not initial.headers.get("set-cookie") and not old.headers.get("set-cookie")
        assert "/legal/notices/privacy/1" in Read(initial.text).links and "What NM keeps about you" in old.text
        nm.accounts.registration.publish("privacy", "A revised practice arrangement.", "New invented privacy arrangements.")
        revised = anonymous.get("/legal")
        index = part(revised.text, '<section id="notice-versions"', "</section>")
        assert revised.status_code == 200 and revised.headers["cache-control"] == "no-store"
        assert "Privacy notice · Current revision 2" in index
        assert "Privacy notice · Previous revision 1" in index
        assert "/legal/notices/privacy/2" in Read(revised.text).links
        assert "New invented privacy arrangements." in anonymous.get("/legal/notices/privacy/2").text
        assert anonymous.get("/legal/notices/privacy/1").text == old.text
        assert anonymous.get("/static/legal.html").text == revised.text
        assert not revised.headers.get("set-cookie") and _effects(nm) == before
        nm.accounts._database.write(lambda db: db.execute("DELETE FROM notice WHERE name = ?", ("privacy",)))
        unavailable = anonymous.get("/legal")
        assert "Public information unavailable" in unavailable.text
        assert "Published draft notice versions" not in unavailable.text


@pytest.mark.parametrize("scripted", [False, True])
@pytest.mark.parametrize("joining", [False, True])
def test_ft38_public_claims_are_independent_and_static_aliases_agree(whole, scripted, joining):
    state = [public.Claims(scripted_model=scripted, joining_open=joining)]
    nm = whole("https://testserver", working=False, password_only=True, claims=lambda: state[0])
    with TestClient(nm.app, base_url="https://testserver") as web:
        for address in PUBLIC:
            answer = web.get(address)
            alias = web.get("/static/" + PAGES[address])
            assert answer.text == alias.text and answer.headers["cache-control"] == alias.headers["cache-control"] == "no-store"
            # The owner, 23 December 2026: the pages no longer say that legal and model work is unavailable. A demonstration says what it is.
            assert "Legal and model work is unavailable" not in answer.text
            assert ("Scripted model demonstration only" in answer.text) is scripted
            assert answer.text.count('id="model-status"') == scripted
            assert "Joining is open for invented test accounts only" in answer.text if joining and scripted else "New accounts are closed" in answer.text
            assert f"Capability status, {clock.now():%d %B %Y}." in answer.text
            assert "site.js" not in answer.text and not answer.headers.get("set-cookie")
        old = web.get("/", headers={"accept-encoding": "gzip"})
        assert old.headers["content-encoding"] == "gzip"
        state[0] = replace(state[0], scripted_model=not scripted, joining_open=not joining)
        # A proxy or old browser may still send a validator from the former HTML.
        changed = web.get("/static/home.html", headers={"if-none-match": old.headers["etag"], "accept-encoding": "gzip"})
        assert changed.status_code == 200 and changed.text != old.text
        assert "Joining is open for invented test accounts only" in changed.text if not joining and not scripted else "New accounts are closed" in changed.text


@pytest.mark.parametrize("state", [None, public.Claims(version="stale"), public.Claims(bundle="wrong"),
                                    public.Claims(observed="2026-12-17")])
def test_ft38_missing_or_mismatched_claims_fail_to_safe_text_and_close(whole, state):
    nm = whole("https://testserver", working=False, password_only=True, claims=lambda: state)
    with TestClient(nm.app, base_url="https://testserver") as web:
        for address in ("/", "/static/home.html", "/static/legal.html"):
            assert "Public information unavailable" in web.get(address).text
        assert web.get("/api/me").json()["joining_open"] is False
        assert not any(_effects(nm).values())


def test_ft38_an_unapproved_page_invalidates_the_bundle(whole, monkeypatch):
    pages = public.read_pages()
    pages["home.html"] += b"Unapproved public statement"
    monkeypatch.setattr(public, "read_pages", lambda: pages)
    # Simulate the same changed physical template at both receiving boundaries.
    from nm import web_page
    monkeypatch.setattr(web_page, "read_pages", lambda: pages)
    nm = whole("https://testserver", working=False, password_only=True)
    with TestClient(nm.app, base_url="https://testserver") as web:
        assert "Unapproved public statement" not in web.get("/").text
        assert "Public information unavailable" in web.get("/static/legal.html").text
        assert web.get("/api/me").json()["joining_open"] is False


@pytest.mark.parametrize("provider", ["google", "microsoft"])
@pytest.mark.parametrize("anyone", [False, True], ids=["invited", "fixture"])
def test_st38_stale_provider_callback_cannot_create_an_account(whole, provider, anyone):
    state = [public.INVENTED_DEMONSTRATION]
    nm = whole("https://testserver", working=False, claims=lambda: state[0], anyone=anyone)
    nm.accounts.let_in("first.advocate@example.com")
    nm.accounts.let_in("second.advocate@example.com")
    with TestClient(nm.app, base_url="https://testserver") as web:
        def start():
            return web.get("/sign-in/" + provider, follow_redirects=False).headers["location"].partition("check=")[2]

        def finish(check, code):
            return web.get("/sign-in/return", params={"check": check, "code": code}, follow_redirects=False)

        assert finish(start(), "first-advocate").headers["location"] == WORKSPACE
        before = _effects(nm)
        stale = start()
        state[0] = public.CLOSED
        reply = finish(stale, "second-advocate")
        assert reply.headers["location"] == WORKSPACE + "?sign-in=not-open"
        assert all(not cookie.startswith("__Host-nm=") for cookie in reply.headers.get_list("set-cookie"))
        # S24 claims the genuine one-use check before exchanging the provider
        # proof. Joining can then be refused without creating any account,
        # identity, acceptance, session or other admission effect.
        after_refusal = before | {"sign_in_check": before["sign_in_check"] + 1}
        assert _effects(nm) == after_refusal
        web.cookies.set(CHECK, f"{provider}.{stale}", domain="testserver.local", path="/")
        assert finish(stale, "second-advocate").headers["location"] == WORKSPACE + "?sign-in=did-not-finish"
        assert _effects(nm) == after_refusal
        assert finish(start(), "first-advocate").headers["location"] == WORKSPACE
        assert _effects(nm)["account"] == before["account"]
        assert _effects(nm)["session"] == before["session"] + 1
        authenticated = web.get("/").text
        with TestClient(nm.app, base_url="https://testserver") as anonymous:
            assert authenticated == anonymous.get("/").text
            assert not web.get("/").headers.get("set-cookie")


def test_it38_stale_valid_password_form_closes_then_invented_control_works(whole, monkeypatch):
    state = [public.INVENTED_DEMONSTRATION]
    nm = whole("https://testserver", working=False, password_only=True, claims=lambda: state[0])
    with TestClient(nm.app, base_url="https://testserver") as web:
        token = web.get("/api/me").json()["email_sign_in"]
        fields = {"email": "invented@example.test", "password": "riverfoot42", "password_again": "riverfoot42"}
        headers = {"origin": "https://testserver", "x-nm-page": token}

        def register():
            return web.post("/api/email-access/register", headers=headers, json=fields)

        # Page already held a valid anti-CSRF value when the closing decision arrived.
        state[0] = public.CLOSED
        assert register().status_code == 429 and not any(_effects(nm).values())
        state[0] = public.INVENTED_DEMONSTRATION
        original = passwords.make

        def close_during_hash(password):
            state[0] = public.CLOSED
            return original(password)

        with monkeypatch.context() as during:
            during.setattr(passwords, "make", close_during_hash)
            assert register().status_code == 429
        assert not any(_effects(nm).values())
        state[0] = public.INVENTED_DEMONSTRATION
        assert register().status_code == 201
        state[0] = public.CLOSED
        assert web.post("/api/email-access/sign-in", headers=headers, json=fields).json()["signed_in"]
        assert _effects(nm)["account"] == _effects(nm)["session"] == 1


def test_st38_legacy_join_code_cannot_be_issued_or_consumed_after_closing(whole):
    # The previous S38 fixture exercised version 2 admission; DR-032 now closes it under both states.
    state, letters = [public.INVENTED_DEMONSTRATION], []
    nm = whole("https://testserver", working=False, mail=letters.append, claims=lambda: state[0])
    with TestClient(nm.app, base_url="https://testserver") as web:
        token = web.get("/api/me").json()["email_sign_in"]
        headers = {"origin": "https://testserver", "x-nm-page": token}
        before = _effects(nm)
        for claims in (public.INVENTED_DEMONSTRATION, public.CLOSED, public.INVENTED_DEMONSTRATION):
            state[0] = claims
            for action in ("join", "confirm-join", "reset", "confirm-device"):
                reply = web.post("/api/email-access/" + action, headers=headers,
                                 json={"email": "other@example.test", "code": "123456"})
                assert reply.status_code == 404
            assert _effects(nm) == before and not letters

def test_default_closed_even_with_the_invented_provider(whole):
    nm = whole("https://testserver", working=False, password_only=True, claims=None, anyone=True)
    with TestClient(nm.app, base_url="https://testserver") as web:
        assert "New accounts are closed" in web.get("/").text
        assert web.get("/api/me").json()["joining_open"] is False
        check = web.get("/sign-in/google", follow_redirects=False).headers["location"].partition("check=")[2]
        reply = web.get("/sign-in/return", params={"check": check, "code": "first-advocate"}, follow_redirects=False)
        assert reply.headers["location"] == WORKSPACE + "?sign-in=not-open"
        assert _effects(nm)["sign_in_check"] == 1
        assert not any(value for name, value in _effects(nm).items() if name != "sign_in_check")
