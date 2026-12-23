"""S43 independent synthetic private issue and actual browser presentation."""
import asyncio
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
from secrets import token_hex

import pytest
from playwright.sync_api import expect

from nm.front_door.registration import CAUTION
from nm.shared.failures import Failure
from nm.shared import identifiers
from standins.gateway import hand_in, in_order
from tests.front_door.test_signed_in import Person, HOME
from tests.registered import browser_private_headers, private_mode, register_if_new
from tests.front_door.test_in_a_browser import browser, person, write, checked_reply_or_reopen  # noqa: F401
from tests.test_s2_invariants import _screenshot
from tests.recent_work import choose_matter

M1 = "I act for the receiving desk. On 16 April 2026, when was our contractual reply due? Show me the basis and what to do first."
M3 = "I advise the designer as of 12 June 2024. We repaid everything. Can I tell the client that the case is over? Give the strongest contrary point."
SECRET_MARK = "AMBER-41 invented private issue"


def disconnect_body(app, client, path, fields, headers):
    """Deliver a valid JSON prefix, but never the terminating input frame."""
    request = client.build_request("POST", path, json=fields, headers=headers)
    messages = [
        {"type": "http.request", "body": request.content, "more_body": True},
        {"type": "http.disconnect"},
    ]
    scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"}, "http_version": "1.1",
             "method": "POST", "scheme": "https", "path": path, "raw_path": path.encode("ascii"),
             "query_string": b"", "root_path": "", "headers": [(name.lower(), value) for name, value in request.headers.raw],
             "client": ("127.0.0.1", 12345), "server": ("testserver", 443)}

    async def receive():
        return messages.pop(0)

    async def send(_):
        # A disconnected ASGI transport is permitted to reject further sends.
        assert not messages, "the command did not reach its body reader"
        raise OSError("invented disconnected transport")

    asyncio.run(app(scope, receive, send))
    assert not messages


@pytest.mark.parametrize("action", ("prepare", "pending", "message"))
def test_st43_interrupted_request_body_has_no_effect_and_retry_works(whole, capfd, action):
    nm = whole(HOME, working=False)
    user = Person(nm)
    user.sign_in()
    sent = user.send(SECRET_MARK)
    assert sent.status_code == 200
    matter = sent.json()["matter"]
    operation = identifiers.new("request")
    if action == "message":
        path = "/api/messages"
        fields = {"version": 3, "view": user.view().json()["view"], "matter": "new",
                  "words": "Invented new submission", "request": operation, "expected_revision": 0}
    else:
        path = "/api/deletion/" + action
        view = user.read_headers(matter)["x-nm-view"]
        fields = {"matter": matter, "view": view, "revision": 1, "operation": operation} if action == "prepare" else {}
    headers = {"origin": HOME, "x-nm-page": user.me()["page_value"]}
    disconnect_body(nm.app, user.web, path, fields, headers)
    with nm.kept._database.reading() as db:
        assert db.execute("SELECT state FROM matter WHERE id=?", (matter,)).fetchone()[0] == "current"
        assert db.execute("SELECT count(*) FROM entry").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM deletion_intent").fetchone()[0] == 0
    with nm.accounts._database.reading() as db:
        assert db.execute("SELECT count(*) FROM deletion_selection").fetchone()[0] == 0
    assert nm.positions.replay(operation) is None
    assert "FAILED" not in capfd.readouterr().err
    retry = user.web.post(path, json=fields, headers=headers)
    assert retry.status_code == 200
    if action == "prepare":
        assert retry.json()["phase"] == "prepared"
    elif action == "pending":
        assert retry.json() == {"receipts": []}
    else:
        assert retry.json()["matter"] != matter and retry.json()["number"] == 1


def test_st43_interrupted_password_body_does_not_create_an_account(whole, capfd):
    from tests.front_door.test_email_access import Browser, EMAIL, PASSWORD

    nm = whole(HOME, working=False, password_only=True)
    browser = Browser(nm.app)
    path = "/api/email-access/register"
    fields = {"email": EMAIL, "password": PASSWORD, "password_again": PASSWORD}
    headers = {"origin": HOME, "x-nm-page": browser.token}
    disconnect_body(nm.app, browser.client, path, fields, headers)
    with nm.accounts._database.reading() as db:
        assert db.execute("SELECT count(*) FROM account").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM access_attempt").fetchone()[0] == 0
    assert "FAILED" not in capfd.readouterr().err
    assert browser.post("register", password=PASSWORD, password_again=PASSWORD).status_code == 201


def test_st43_server_holds_a_second_document_until_exact_retirement_and_replay_cannot_clear_successor(whole):
    nm = whole(HOME, working=False)
    user = Person(nm)
    user.sign_in()
    me = user.web.get("/api/me")
    assert me.status_code == 200 and me.headers.get("x-nm-delivery")
    doc = user.web.headers["x-nm-document"]
    original = user.web._nm_retirement.copy()
    another = token_hex(32)
    response = user.web.post("/api/continuity/register", headers={"origin": HOME}, json={"document": another})
    assert response.status_code == 503
    # Direct HTTP without that live document binding receives no private profile.
    rejected = user.web.get("/api/me", headers={"x-nm-document": another})
    assert rejected.status_code == 423 and "Asha" not in rejected.text and "account" not in rejected.json()
    query = {"document": original["document"], "generation": original["generation"]}
    assert user.web.post("/api/continuity/reconcile", headers={"origin": HOME}, json=query).json() == {"retired": False}
    receipt = user.web.post("/api/continuity/retire", headers={"origin": HOME}, json=original)
    assert receipt.status_code == 200 and receipt.json()["retired"]
    assert user.web.post("/api/continuity/reconcile", headers={"origin": HOME}, json=query).json() == receipt.json()
    assert user.web.post("/api/continuity/reconcile", headers={"origin": HOME}, json=query | {"generation": query["generation"] + 1}).json() == {"retired": False}
    successor = user.web.post("/api/continuity/register", headers={"origin": HOME}, json={"document": another})
    assert successor.status_code == 200
    again = user.web.post("/api/continuity/retire", headers={"origin": HOME}, json=original)
    assert again.json() == receipt.json()
    assert user.web.get("/api/me", headers={"x-nm-document": another}).status_code == 200
    assert user.web.get("/api/me", headers={"x-nm-document": doc}).status_code == 423


def test_ft43_actual_transport_and_reveal_check_current_fault_epoch(whole, monkeypatch):
    nm = whole(HOME, working=False)
    user = Person(nm)
    user.sign_in()
    sent = user.send(SECRET_MARK)
    assert sent.status_code == 200
    matter = sent.json()["matter"]
    assert user.view(matter).status_code == 200
    headers = {"x-nm-view": user.web.get("/api/view").json()["view"]}
    url = "/api/matters/" + matter
    first = user.web.get(url, headers=headers)
    assert first.status_code == 200 and SECRET_MARK in first.text
    delivery = first.headers["x-nm-delivery"]
    document = user.web.headers["x-nm-document"]
    claim = {"document": document, "delivery": delivery}
    reveal = user.web.post("/api/continuity/reveal", headers={"origin": HOME}, json=claim)
    assert reveal.status_code == 200 and reveal.json()["digest"] == sha256(first.content).hexdigest()
    assert user.web.post("/api/continuity/reveal", headers={"origin": HOME}, json=claim).json() == reveal.json()
    assert user.web.post("/api/continuity/confirm", headers={"origin": HOME}, json=claim).json() == {"confirmed": True}
    with nm.kept._database.reading() as db:
        row = db.execute("SELECT id,state,digest FROM private_delivery WHERE id=?", (delivery,)).fetchone()
        assert tuple(row) == (delivery, "confirmed", nm.accounts._key.fingerprint("exact delivery", delivery, sha256(first.content).hexdigest()))
    protected = nm.positions.replay("issue/" + delivery).payload
    assert protected["rendition"]["entries"] == [1]
    assert protected["digest"] == row["digest"] and "body" not in protected and SECRET_MARK not in str(protected)
    outcome = nm.positions.replay("confirm/" + delivery).payload
    assert outcome["state"] == "confirmed" and outcome["guard"] == protected["guard"] and outcome["digest"] == protected["digest"]
    assert outcome["account"] == protected["account"] and outcome["matter"] == matter and outcome["issued_at"]
    assert user.web.post("/api/continuity/confirm", headers={"origin": HOME}, json=claim).json() == {"confirmed": True}
    assert nm.positions.replay("confirm/" + delivery).payload == outcome
    prepared, resume = threading.Event(), threading.Event()
    original = nm.accounts.private.prepare_issue
    attempted = []

    def delay(guard, body, matter_issue, delivery, manifest, content_issue):
        result = original(guard, body, matter_issue, delivery, manifest, content_issue)
        if content_issue:
            attempted.append(delivery)
            prepared.set()
            assert resume.wait(10)
        return result

    monkeypatch.setattr(nm.accounts.private, "prepare_issue", delay)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(user.web.get, url, headers=headers)
        try:
            assert prepared.wait(10)
            nm.accounts.private.faults.set(1, "withdrawn")
        finally:
            resume.set()
        held = future.result(timeout=15)
    assert held.status_code == 423 and SECRET_MARK not in held.text and held.headers.get("x-nm-delivery") is None
    delivery = attempted[0]
    protected = nm.positions.replay("issue/" + delivery).payload
    outcome = nm.positions.replay("unsent/" + delivery).payload
    assert outcome["state"] == "unsent" and outcome["guard"] == protected["guard"] and outcome["digest"] == protected["digest"]
    with nm.kept._database.reading() as db:
        assert db.execute("SELECT state FROM private_delivery WHERE id=?", (delivery,)).fetchone()[0] == "unsent"
    assert user.web.post("/api/continuity/reveal", headers={"origin": HOME}, json=claim).status_code == 503
    nm.accounts.private.faults.set(2, "clear")
    assert user.web.get(url, headers=headers).status_code == 200


def test_ft43_metadata_is_volatile_and_requires_fresh_live_guard(whole):
    nm = whole(HOME, working=False)
    user = Person(nm)
    user.sign_in()
    document = user.web.headers["x-nm-document"]

    def witness(delivery):
        with nm.accounts._database.reading() as db:
            assert db.execute("SELECT 1 FROM private_issue WHERE id=?", (delivery,)).fetchone() is None
        with nm.kept._database.reading() as db:
            assert db.execute("SELECT 1 FROM private_delivery WHERE id=?", (delivery,)).fetchone() is None
        assert nm.positions.replay("issue/" + delivery) is None
        assert nm.positions.replay("confirm/" + delivery) is None

    for path in ("/api/me", "/api/view", "/api/matters", "/api/me"):
        first = user.web.get(path)
        delivery = first.headers["x-nm-delivery"]
        assert first.status_code == 200
        claim = {"document": document, "delivery": delivery}
        granted = user.web.post("/api/continuity/reveal", headers={"origin": HOME}, json=claim)
        assert granted.json() == {"digest": sha256(first.content).hexdigest()}
        assert user.web.post("/api/continuity/confirm", headers={"origin": HOME}, json=claim).json() == {"confirmed": True}
        witness(delivery)
    stale = user.web.get("/api/me")
    delivery = stale.headers["x-nm-delivery"]
    claim = {"document": document, "delivery": delivery}
    private_mode(user.web, HOME, "profile")
    assert user.web.post("/api/continuity/reveal", headers={"origin": HOME}, json=claim).status_code == 404
    witness(delivery)
    lost = user.web.get("/api/me").headers["x-nm-delivery"]
    with nm.accounts.private.lock:
        nm.accounts.private.metadata.clear()
    assert user.web.post("/api/continuity/reveal", headers={"origin": HOME},
                         json={"document": document, "delivery": lost}).status_code == 404
    witness(lost)
    assert user.web.post("/api/continuity/register", headers={"origin": HOME}, json={"document": token_hex(32)}).status_code == 503
    assert user.web.get("/api/me").status_code == 200


@pytest.mark.parametrize("withdrawn", (False, True))
def test_ft43_post_accepted_before_projection_drift_retries_same_operation(whole, monkeypatch, withdrawn):
    nm = whole(HOME, working=False)
    user = Person(nm)
    user.sign_in()
    account = nm.accounts.who(user.web.cookies["__Host-nm"])
    payload = {"version": 3, "view": user.view().json()["view"], "matter": "new", "words": SECRET_MARK,
               "expected_revision": 0, "request": identifiers.new("request")}
    headers = {"origin": HOME, "x-nm-page": user.me()["page_value"]}
    prepared, resume = threading.Event(), threading.Event()
    original = nm.accounts.private.prepare_issue

    def delay(guard, body, matter_issue, delivery, manifest, content_issue):
        result = original(guard, body, matter_issue, delivery, manifest, content_issue)
        if manifest["channel"] == "/api/messages":
            prepared.set()
            assert resume.wait(10)
        return result

    monkeypatch.setattr(nm.accounts.private, "prepare_issue", delay)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(user.web.post, "/api/messages", headers=headers, json=payload)
        try:
            assert prepared.wait(10)
            if withdrawn:
                nm.accounts.private.faults.set(1, "withdrawn")
            else:
                nm.kept.send(account=account, matter="new", words="A different invented matter",
                             expected_revision=0, request=identifiers.new("request"))
        finally:
            resume.set()
        uncertain = future.result(timeout=15)
    assert uncertain.status_code == 503 and uncertain.json()["retry"] == "same"
    assert uncertain.json()["clear"] is withdrawn
    assert SECRET_MARK not in uncertain.text and "x-nm-delivery" not in uncertain.headers
    if withdrawn:
        assert "check your saved work before sending again" in uncertain.json()["told"]
        nm.accounts.private.faults.set(2, "clear")
        assert len(user.web.get("/api/matters").json()["matters"]) == 1
    else:
        assert "Retry the same operation" in uncertain.json()["told"]
    repeated = user.web.post("/api/messages", headers=headers, json=payload)
    assert repeated.status_code == 200 and repeated.json()["number"] == 1
    with nm.kept._database.reading() as db:
        assert db.execute("SELECT count(*) FROM entry WHERE matter=?", (repeated.json()["matter"],)).fetchone()[0] == 1


def test_ft43_exact_preconsume_drift_proves_unsent_but_unknown_stays_possible(whole, monkeypatch):
    nm = whole(HOME, working=False)
    user = Person(nm)
    user.sign_in()
    account = nm.accounts.who(user.web.cookies["__Host-nm"])
    matter = user.send(SECRET_MARK).json()["matter"]
    headers = user.read_headers(matter)
    url = "/api/matters/" + matter
    prepared, resume = threading.Event(), threading.Event()
    original = nm.accounts.private.prepare_issue
    attempted = []

    def delay(guard, body, matter_issue, delivery, manifest, content_issue):
        result = original(guard, body, matter_issue, delivery, manifest, content_issue)
        if content_issue:
            attempted.append(delivery)
            prepared.set()
            assert resume.wait(10)
        return result

    monkeypatch.setattr(nm.accounts.private, "prepare_issue", delay)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(user.web.get, url, headers=headers)
        try:
            assert prepared.wait(10)
            nm.kept.send(account=account, matter="new", words="A different invented matter",
                         expected_revision=0, request=identifiers.new("request"))
        finally:
            resume.set()
        refused = future.result(timeout=15)
    assert refused.status_code == 409 and SECRET_MARK not in refused.text and "x-nm-delivery" not in refused.headers
    delivery = attempted[0]
    with nm.kept._database.reading() as db:
        assert db.execute("SELECT state FROM private_delivery WHERE id=?", (delivery,)).fetchone()[0] == "unsent"
    protected = nm.positions.replay("issue/" + delivery).payload
    outcome = nm.positions.replay("unsent/" + delivery).payload
    assert outcome["state"] == "unsent" and outcome["guard"] == protected["guard"] and outcome["digest"] == protected["digest"]
    assert user.web.post("/api/continuity/reveal", headers={"origin": HOME}, json={
        "document": user.web.headers["x-nm-document"], "delivery": delivery}).status_code == 404
    assert user.web.get(url, headers=headers).status_code == 200

    original_consume = nm.accounts.private.consume
    def interrupted(delivery, guard):
        original_consume(delivery, guard)
        raise Failure("store.busy")

    monkeypatch.setattr(nm.accounts.private, "consume", interrupted)
    unknown = user.web.get(url, headers=headers)
    delivery = attempted[-1]
    assert unknown.status_code == 423 and SECRET_MARK not in unknown.text and "x-nm-delivery" not in unknown.headers
    assert nm.positions.replay("issue/" + delivery) is not None
    assert nm.positions.read("private-issue-outcome/" + delivery) is None
    with nm.kept._database.reading() as db:
        assert db.execute("SELECT state FROM private_delivery WHERE id=?", (delivery,)).fetchone()[0] == "consumed"
    monkeypatch.setattr(nm.accounts.private, "consume", original_consume)
    assert user.web.get(url, headers=headers).status_code == 200


def test_st43_invalid_or_stale_declaration_edit_cannot_stage_protected_change(whole):
    nm = whole(HOME, working=False)
    user = Person(nm)
    user.sign_in()
    private_mode(user.web, HOME, "profile")
    account = nm.accounts.who(user.web.cookies["__Host-nm"])
    me = user.me()
    fields = {"name": "Asha Rao", "declaration": "none", "expected": me["account"]["revision"]}
    headers = {"origin": HOME, "x-nm-page": me["page_value"]}
    path = "/api/registration/edit"
    for bad in ({"operation": "invalid", "fields": fields},
                {"operation": identifiers.new("request"), "fields": fields | {"enrolment": "invented"}},
                {"operation": identifiers.new("request"), "fields": fields | {"expected": fields["expected"] + 1}}):
        assert user.web.post(path, headers=headers, json=bad).status_code == 400
        assert nm.positions.read("effective-declaration/" + account) is None
        with nm.accounts._database.reading() as db:
            assert db.execute("SELECT 1 FROM declaration_pending WHERE account=?", (account,)).fetchone() is None
    operation = identifiers.new("request")
    edit = {"operation": operation, "fields": fields}
    accepted = user.web.post(path, headers=headers, json=edit)
    assert accepted.status_code == 200 and accepted.json()["standing"]["declaration"] == "none"
    assert user.web.post(path, headers=headers, json=edit).json() == accepted.json()
    assert nm.positions.read("effective-declaration/" + account).sequence == 1


def test_st43_owner_metadata_rechecks_designation_before_actual_write_and_reveal(whole, monkeypatch):
    nm = whole(HOME, working=False)
    owner, other = Person(nm), Person(nm)
    owner.sign_in()
    other.sign_in("second-advocate")
    nm.accounts.designate_owner("first.advocate@example.com", "google")
    private_mode(owner.web,HOME,"profile")
    first = owner.web.get("/api/owner/accounts")
    assert first.status_code == 200
    assert "second.advocate@example.com" in first.text
    claim = {"document": owner.web.headers["x-nm-document"], "delivery": first.headers["x-nm-delivery"]}
    assert nm.positions.replay("issue/" + claim["delivery"]) is None
    prepared, release = threading.Event(), threading.Event()
    original = nm.accounts.private.prepare_issue

    def delay(guard, body, matter_issue, delivery, manifest, content_issue):
        result = original(guard, body, matter_issue, delivery, manifest, content_issue)
        if guard.owner_kind:
            prepared.set()
            assert release.wait(10)
        return result

    monkeypatch.setattr(nm.accounts.private, "prepare_issue", delay)
    with ThreadPoolExecutor(max_workers=1) as pool:
        later = pool.submit(owner.web.get, "/api/owner/accounts")
        try:
            assert prepared.wait(10)
            nm.accounts.designate_owner("second.advocate@example.com", "google")
        finally:
            release.set()
        refused = later.result(timeout=15)
    assert refused.status_code in (404, 423) and "second.advocate@example.com" not in refused.text
    assert "x-nm-delivery" not in refused.headers
    stale = owner.web.post("/api/continuity/reveal", headers={"origin": HOME}, json=claim)
    assert stale.status_code == 404 and "digest" not in stale.json()


@pytest.mark.browser
@pytest.mark.parametrize("channel",("/api/allowance","/api/deletion/pending"),ids=("allowance","deletion-pending"))
def test_st43_delayed_allowance_across_mode_change_discards_old_bytes_without_retiring(served, person, monkeypatch, channel):
    nm = served(working=False)
    page = person(nm, code=None)

    def current_read(response):
        return response.url == nm.address + channel and response.status == 200

    # Complete the initial ordinary read before delaying the explicit probe.
    with page.expect_response(current_read):
        page.get_by_role("link",name="Continue with Google").click()
        page.get_by_role("link",name="first.advocate@example.com").click()
        register_if_new(page)
    expect(page.locator("#allowance-values")).to_contain_text("Allowance:")
    binding = browser_private_headers(page)
    cookies = {item["name"]: item["value"] for item in page.context.cookies()}
    private = nm.nm.accounts.private
    options = {"headers":binding.copy()}
    if channel == "/api/deletion/pending":
        options.update(method="POST",body="{}")
        options["headers"].update({"content-type":"application/json",
                                   "x-nm-page":nm.nm.accounts.page_value(cookies["__Host-nm"])})
    prepared, release = threading.Event(), threading.Event()
    original = private.prepare_issue
    observed = []

    def delay(guard, body, matter_issue, delivery, manifest, content_issue):
        result = original(guard, body, matter_issue, delivery, manifest, content_issue)
        if manifest["channel"] == channel and not prepared.is_set():
            observed.append((guard,delivery))
            prepared.set()
            assert release.wait(15)
        return result

    monkeypatch.setattr(private, "prepare_issue", delay)
    page.evaluate("""([channel,options]) => {
        window.nmReadProbe = fetch(channel, options).then(async response => ({
            status: response.status, delivery: response.headers.get("x-nm-delivery"),
            hold: response.headers.get("x-nm-private-hold"), body: await response.json()
        }));
    }""", [channel,options])
    try:
        assert prepared.wait(10)
        before,delivery = observed[0]
        assert before.member.mode == "workspace"
        page.get_by_role("button", name="Settings").click()
        page.get_by_role("button", name="Profile").click()
        expect(page.get_by_role("heading", name="Your profile")).to_be_visible()
        current = private.guard(cookies["__Host-nm-private"], binding["x-nm-document"], cookies["__Host-nm"])
        assert current == replace(before, member=replace(before.member, mode="profile"))
        assert before.digest != current.digest
        with nm.nm.accounts._database.reading() as db:
            assert db.execute("SELECT 1 FROM private_retirement WHERE document=?", (before.member.document,)).fetchone() is None
        active = nm.nm.positions.replay(f"register/{before.member.context}/{before.member.generation}/{before.member.document}")
        assert active is not None and active.payload["state"] == "active"
    finally:
        release.set()
    outcome = page.evaluate("() => window.nmReadProbe")
    assert outcome == {"status": 409, "delivery": None, "hold": None,
                       "body": {"told": "The projection changed. Read its current position again.", "retry": "fresh"}}
    with private.lock:
        stale = private.metadata.get(delivery)
        assert stale is not None and not stale.consumed and not stale.revealed
    expect(page.get_by_role("heading", name="Your profile")).to_be_visible()
    with page.expect_response(current_read) as fresh:
        page.get_by_role("button", name="Back to your work").click()
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    assert fresh.value.headers.get("x-nm-delivery")
    expect(page.locator("#allowance-values")).to_contain_text("Allowance:")
    final=private.member(cookies["__Host-nm-private"],binding["x-nm-document"],cookies["__Host-nm"])
    assert final == before.member
    assert nm.nm.positions.read(active.scope)==active


@pytest.mark.browser
def test_s43_a_m1_both_declaration_directions_apply_current_caution_to_repeat(served, person):
    """The page itself says what NM is once, under the message box, whoever reads (the owner's word, 23 December 2026, in place of FR-58's
    note in each reply). Each delivery still keeps the caution that its reader's declaration calls for."""
    nm = served(in_order(hand_in("Invented checked reply. Please verify the original private notice.")))
    page = person(nm)
    refusals, stop_refusals = capture_refusals(page, nm)
    attempts = []

    def submitted(request):
        if request.url == nm.address + "/api/messages" and request.method == "POST":
            attempts.append(request.post_data_json)

    page.on("request", submitted)
    write(page, M1)
    accepted = page.locator(".yours .words")
    retry = page.locator("#send-told").filter(has_text="NM cannot confirm receipt. Your message is still in the box. Retry it unchanged.")
    expect(accepted.or_(retry).first).to_be_visible(timeout=20_000)
    if not accepted.is_visible():
        expect(page.locator("#words")).to_have_value(M1)
        page.get_by_role("button", name="Send").click()
    expect(accepted).to_have_text([M1], timeout=20_000)
    expect(page.locator(".nms .reply")).to_contain_text("Invented checked reply", timeout=20_000)
    expect(page.locator(".nms .reply")).to_have_count(1)
    page.remove_listener("request", submitted)
    assert attempts and len({one["request"] for one in attempts}) == 1
    assert all(one["words"] == M1 and one["matter"] == "new" and one["expected_revision"] == 0 for one in attempts)
    matter = page.url.rsplit("#", 1)[1]
    with nm.nm.kept._database.reading() as db:
        receipts = db.execute("SELECT number,answer FROM request WHERE card='H3 send'").fetchall()
        entries = db.execute("SELECT number,whose,turn FROM entry WHERE matter=? ORDER BY number", (matter,)).fetchall()
    assert len(receipts) == 1 and receipts[0]["number"] == attempts[0]["request"]
    saved = json.loads(receipts[0]["answer"])["result"]
    assert saved["entry"] == "M1" and saved["matter"] == matter
    assert [tuple(one) for one in entries] == [(1, "message", saved["turn"]), (2, "reply", saved["turn"])]
    expect(page.locator("#conversation")).not_to_contain_text(CAUTION)
    expect(page.locator("#write-notice")).to_be_visible()
    device = "phone" if page.viewport_size["width"] < 500 else "desktop"
    _screenshot(page, f"S43-A-M1-{device}-advocate")
    page.get_by_role("button", name="Settings").click()
    page.get_by_role("button", name="Profile").click()
    expect(page.get_by_role("heading", name="Your profile")).to_be_visible()
    page.get_by_label("I am not an advocate and hold no legal qualification").check()
    page.get_by_role("button", name="Save details").click()
    expect(page.locator("#account-status")).to_contain_text("Saved")
    page.get_by_role("button", name="Back to your work").click()
    expect(page.locator(".nms .reply")).to_contain_text("Invented checked reply", timeout=20_000)
    expect(page.locator("#conversation")).not_to_contain_text(CAUTION)
    expect(page.locator("#write-notice")).to_be_visible()
    _screenshot(page, f"S43-A-M1-{device}-undeclared-repeat")
    page.get_by_role("button", name="Settings").click()
    page.get_by_role("button", name="Profile").click()
    page.get_by_label("I am enrolled as an advocate").check()
    page.get_by_role("button", name="Save details").click()
    expect(page.locator("#account-status")).to_contain_text("Saved")
    page.get_by_role("button", name="Back to your work").click()
    expect(page.locator(".nms .reply")).to_contain_text("Invented checked reply", timeout=20_000)
    expect(page.locator("#conversation")).not_to_contain_text(CAUTION)
    expect(page.locator("#write-notice")).to_be_visible()
    _screenshot(page, f"S43-A-M1-{device}-advocate-repeat")
    with nm.nm.kept._database.reading() as db:
        assert CAUTION in {row[0] for row in db.execute("SELECT caution FROM private_delivery")}
    stop_refusals()
    checked_refusals(nm, page, person, refusals)


def capture_refusals(page, nm):
    refused = []
    def finished(request):
        response = request.response()
        if response.status >= 400:
            item = {"url": response.url, "status": response.status, "body": response.json(),
                    "headers": response.headers, "request": request.post_data_json, "method": request.method,
                    "document": request.headers.get("x-nm-document")}
            if response.url == nm.address + "/api/continuity/reveal":
                delivery = item["request"]["delivery"]
                with nm.nm.accounts._database.reading() as db:
                    row = db.execute("SELECT consumed,revealed FROM private_issue WHERE id=?", (delivery,)).fetchone()
                if row is None:
                    with nm.nm.accounts.private.lock:
                        grant = nm.nm.accounts.private.metadata.get(delivery)
                        if grant:
                            row = (grant.consumed, grant.revealed)
                item["state"] = tuple(row) if row is not None else None
            refused.append(item)
    page.on("requestfinished", finished)
    return refused, lambda: page.remove_listener("requestfinished", finished)


def checked_refusals(nm, page, person, refusals, fault=()):
    """Only exact neutral denials count as expected adverse evidence."""
    for refusal in refusals:
        status, address = refusal["status"], refusal["url"]
        assert "x-nm-delivery" not in refusal["headers"]
        if status == 409:
            assert refusal["body"] == {"told": "The projection changed. Read its current position again.", "retry": "fresh"}
            assert "x-nm-private-hold" not in refusal["headers"]
            if address in (nm.address + "/api/allowance", nm.address + "/api/account-security"):
                assert refusal["method"] == "GET" and re.fullmatch(r"[0-9a-f]{64}", refusal["document"] or "")
            elif address == nm.address + "/api/deletion/pending":
                # This page-proof POST is a read-only status request. A
                # retired mode's bytes are refused and the new view may read afresh.
                assert refusal["method"] == "POST" and refusal["request"] == {}
                assert re.fullmatch(r"[0-9a-f]{64}", refusal["document"] or "")
            else:
                assert address.startswith((nm.address + "/api/view", nm.address + "/api/matters", nm.address + "/api/messages"))
        else:
            assert set(refusal["body"]) == {"told"}
        if status == 409:
            pass
        elif (status == 423 and address in (nm.address + "/api/me", nm.address + "/api/allowance", nm.address + "/api/deletion/pending")
                and refusal["body"] == {"told": "Private work is waiting for current authority. Return to the earlier view and retry after clearance."}):
            # A previously admitted status read can arrive after the exact
            # document is retired. Authenticate its original retirement.
            assert refusal["document"]
            document = nm.nm.accounts.private._document(refusal["document"])
            with nm.nm.accounts._database.reading() as db:
                row = db.execute("SELECT context,generation FROM private_retirement WHERE document=?", (document,)).fetchone()
            assert row is not None
            receipt = nm.nm.positions.replay(f"retire/{row['context']}/{row['generation']}/{document}")
            assert receipt is not None and receipt.payload == {"state": "retired", "document": document, "generation": row["generation"]}
        elif (status == 401 and (re.fullmatch(re.escape(nm.address + "/api/view?position=") + r"\d+", address)
                                or (refusal in fault and address == nm.address + "/api/matters"))
                and refusal["body"] == {"told": "Please sign in."}):
            # The old document can finish an already-issued status read after
            # sign-out. Prove the exact retirement and a body with no delivery.
            assert refusal["method"] == "GET" and re.fullmatch(r"[0-9a-f]{64}", refusal["document"] or "")
            assert "x-nm-private-hold" not in refusal["headers"]
            document = nm.nm.accounts.private._document(refusal["document"])
            with nm.nm.accounts._database.reading() as db:
                row = db.execute("SELECT context,generation FROM private_retirement WHERE document=?", (document,)).fetchone()
            assert row is not None
            receipt = nm.nm.positions.replay(f"retire/{row['context']}/{row['generation']}/{document}")
            assert receipt is not None and receipt.payload == {"state": "retired", "document": document, "generation": row["generation"]}
        elif refusal in fault and status == 423:
            assert address.startswith((nm.address + "/api/view", nm.address + "/api/matters"))
        else:
            assert address == nm.address + "/api/continuity/reveal" and status in (404, 503)
            delivery = refusal["request"]["delivery"]
            if refusal["state"] is None:
                # A volatile metadata grant disappears on exact document
                # retirement. Verify that receipt rather than accepting an
                # unexplained missing issue or an uninspected response.
                document = nm.nm.accounts.private._document(refusal["request"]["document"])
                with nm.nm.accounts._database.reading() as db:
                    retired = db.execute("SELECT 1 FROM private_retirement WHERE document=?", (document,)).fetchone()
                assert retired is not None
            else:
                assert refusal["state"] == (1, 0)
            print("S43 checked discarded H62 stale response", status, delivery)
        match = next(one for one in person.said(page) if one.startswith("Failed to load resource:") and str(status) in one)
        person.said(page).remove(match)


@pytest.mark.browser
def test_s43_b_m3_private_fault_hold_and_safe_reentry(served, person, monkeypatch):
    nm = served(in_order(hand_in("Invented checked settlement response.")))
    page = person(nm)
    refused, stop_refusals = capture_refusals(page, nm)
    write(page, M3)
    expect(page.locator(".nms .reply")).to_contain_text("Invented checked settlement")
    device = "phone" if page.viewport_size["width"] < 500 else "desktop"
    before = len(refused)
    original_read = nm.nm.positions.read
    lookup_held = [True]
    def read(scope):
        if lookup_held[0] and scope.startswith("effective-declaration/"):
            raise Failure("store.busy", kind="DeclarationUnavailable")
        return original_read(scope)
    monkeypatch.setattr(nm.nm.positions, "read", read)
    page.get_by_role("button", name="Settings").click()
    page.get_by_role("button", name="Profile").click()
    expect(page.get_by_role("heading", name="Your profile")).to_be_visible()
    page.get_by_role("button", name="Back to your work").click()
    expect(page.locator("#starting")).to_be_visible()
    expect(page.locator("#starting-status")).to_contain_text("current lawyer declaration")
    expect(page.locator(".nms")).to_have_count(0)
    page.wait_for_timeout(100)
    fault = refused[before:]
    assert fault and any(one["status"] == 423 for one in fault)

    _screenshot(page, f"S43-B-M3-{device}-hold")
    lookup_held[0] = False
    page.get_by_role("link", name="Retry connection").click()
    expect(page.locator("#work")).to_be_visible()
    choose_matter(page, page.locator("#matters a").first)
    expect(page.locator(".nms .reply")).to_contain_text("Invented checked settlement")
    _screenshot(page, f"S43-B-M3-{device}-reentered")
    signout = len(refused)
    page.get_by_role("button", name="Settings").click()
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    page.get_by_role("link", name="Continue with Google").click()
    page.get_by_role("link", name="second.advocate@example.com").click()
    from tests.registered import register_if_new
    register_if_new(page, "Invented Studio User", "none")
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    assert M3 not in page.locator("body").inner_text()
    _screenshot(page, f"S43-B-M3-{device}-second-account")
    stop_refusals()
    checked_refusals(nm, page, person, refused, fault + refused[signout:])


@pytest.mark.browser
def test_st43_browser_second_document_waits_for_positive_retirement(served, person, monkeypatch):
    nm = served(in_order(hand_in("Invented checked private view.")))
    page = person(nm)
    refused, stop_refusals = capture_refusals(page, nm)
    write(page, M1)
    checked_reply_or_reopen(page, nm, page.locator(".nms .reply p"), ["Invented checked private view."], [M1])
    # Delay the receipt at its actual server decision. No browser event or
    # apparent absence can release the controls while the receipt is pending.
    retiring, resume, settled = threading.Event(), threading.Event(), threading.Event()
    original = nm.nm.accounts.private.retire
    claims = []

    def delay(context, document, generation, clearance):
        claims.append((document, generation, clearance))
        retiring.set()
        assert resume.wait(20)
        result = original(context, document, generation, clearance)
        settled.set()
        return result

    monkeypatch.setattr(nm.nm.accounts.private, "retire", delay)
    try:
        page.get_by_role("button", name="Settings").click()
        page.get_by_role("button", name="Sign out").click()
        assert retiring.wait(5)
        expect(page.locator("#starting")).to_be_visible()
        expect(page.locator(".nms")).to_have_count(0)
        assert claims[0][0] and claims[0][1] >= 1 and claims[0][2]
        other = page.context.new_page()
        other.goto(nm.address + "/app")
        expect(other.locator("#starting-status")).to_contain_text("already open in another tab")
        assert M1 not in other.locator("body").inner_text()
        assert other.locator(".nms").count() == 0
        device = "phone" if page.viewport_size["width"] < 500 else "desktop"
        _screenshot(other, f"S43-ST-{device}-second-tab-held")
    finally:
        resume.set()
    assert settled.wait(10)
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    expect(page.locator("#work")).not_to_be_visible()
    other.wait_for_function('async () => !(await navigator.locks.query()).held.some(one => one.name === "nm-private-document")')
    other.get_by_role("link", name="Retry connection").click()
    expect(other.get_by_role("heading", name="Sign in")).to_be_visible()
    other.get_by_role("link", name="Continue with Google").click()
    other.get_by_role("link", name="second.advocate@example.com").click()
    from tests.registered import register_if_new
    register_if_new(other, "Invented second user", "none")
    expect(other.get_by_role("heading", name="Start a matter")).to_be_visible()
    assert M1 not in other.locator("body").inner_text()

    _screenshot(other, f"S43-ST-{device}-second-tab-after-clearance")
    stop_refusals()
    checked_refusals(nm, page, person, refused, refused)
    # Closing the other tab may positively retire it; leave it to the same
    # browser context teardown after the first document has been checked.
