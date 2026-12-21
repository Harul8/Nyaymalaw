"""S19-A M6 and S19-B M3 in Chromium, invented fixtures and a local alert substitute."""
import json
from datetime import timedelta
from hashlib import sha256

import pytest
from tests.registered import browser_private_headers
from playwright.sync_api import expect

from nm import records
from nm.records.book import Book
from nm.shared import clock
from standins.gateway import asks, hand_in, in_order
from standins.library import LibraryStandIn
from tests.front_door import conftest as setup
from tests.front_door.test_in_a_browser import browser, person, write  # noqa: F401
from tests.test_s2_invariants import _screenshot

pytestmark = pytest.mark.browser
M6 = "As of 6 June 2026 I advise the clerk. What do we need to establish urgently before tomorrow? What changes if the clerk is detained?"
M3 = "I advise the designer as of 12 June 2024. We repaid everything. Can I tell the client that the case is over? Give the strongest contrary point."
PRIVATE = "Invented private marker S19"


@pytest.fixture
def records_book(pg_stores, tmp_path, monkeypatch):
    store = pg_stores.new("records", None)
    book = Book("worker", store, tmp_path / "emergency.jsonl")
    monkeypatch.setattr(records, "_book", book)
    yield book
    book.close()


def _device(page):
    return "phone" if page.viewport_size["width"] < 500 else "desktop"


def test_s19_a_m6_failed_read_visible_and_opaque_turn_diagnostics(records_book, served, person, monkeypatch):
    monkeypatch.setattr(setup, "LibraryStandIn", lambda store: LibraryStandIn(store, unavailable=True))
    model = in_order(asks(("read_exactly", {"act": "Invented attendance rule", "provision": "17"})),
                     hand_in("The library could not be read. Please provide the original notice and confirm whether the clerk is detained."))
    nm = served(model)
    page = person(nm)
    original = M6 + "\n" + PRIVATE
    attempts = []

    def submitted(request):
        if request.url == nm.address + "/api/messages" and request.method == "POST":
            attempts.append(request.post_data_json)

    page.on("request", submitted)
    write(page, original)
    accepted = page.locator(".yours .words")
    retry = page.locator("#send-told").filter(has_text="NM cannot confirm receipt. Your message is still in the box. Retry it unchanged.")
    # Allow the normal bounded receipt reconciliation to finish. If it
    # explicitly offers a retry, submit the unchanged draft once.
    expect(accepted.or_(retry).first).to_be_visible(timeout=20_000)
    if not accepted.is_visible():
        expect(page.locator("#words")).to_have_value(original)
        page.get_by_role("button", name="Send").click()
    expect(accepted).to_have_text([original], timeout=20_000)
    reply = page.locator(".nms .reply")
    expect(reply).to_contain_text("The library could not be read", timeout=20_000)
    expect(reply).to_contain_text("Please provide the original notice")
    expect(reply).to_have_count(1)
    page.remove_listener("request", submitted)
    assert attempts and len({one["request"] for one in attempts}) == 1
    assert all(one["words"] == original and one["matter"] == "new" and one["expected_revision"] == 0 for one in attempts)
    matter = page.url.rsplit("#", 1)[1]
    with nm.nm.kept._database.reading() as db:
        receipts = db.execute("SELECT number,answer FROM request WHERE card='H3 send'").fetchall()
        entries = db.execute("SELECT number,whose,turn FROM entry WHERE matter=? ORDER BY number", (matter,)).fetchall()
    assert len(receipts) == 1 and receipts[0]["number"] == attempts[0]["request"]
    saved = json.loads(receipts[0]["answer"])["result"]
    assert saved["entry"] == "M1" and saved["matter"] == matter
    assert [tuple(one) for one in entries] == [(1, "message", saved["turn"]), (2, "reply", saved["turn"])]
    person.check(page)
    with records_book._database.reading() as db:
        failed = db.execute("SELECT belongs_to FROM event WHERE code='library.unavailable' AND part='engine'").fetchall()
    assert len(failed) == 1 and failed[0]["belongs_to"].startswith("turn-")
    assert failed[0]["belongs_to"] == saved["turn"]
    evidence = records_book.operations.inspect_turn(failed[0]["belongs_to"])
    failures = [event for event in evidence["events"] if event["code"] == "library.unavailable"]
    assert len(failures) == 1 and failures[0]["outcome"] == "failed"
    assert PRIVATE not in repr(evidence) and M6 not in repr(evidence)
    _screenshot(page, f"S19-A-M6-{_device(page)}-failed-read")


def test_s19_b_m3_public_probe_recovery_after_the_omitted_checkpoint(records_book, served, person, browser, monkeypatch):
    initial = clock.now().replace(microsecond=0)
    timeline = [initial]
    monkeypatch.setattr(clock, "now", lambda: timeline[0])
    op = records_book.operations
    due = initial + timedelta(minutes=1)
    due_at = clock.written(due)
    op.configure_checkpoint(due)
    op.observe()
    nm = served(working=False)
    advocate = person(nm)
    write(advocate, M3)
    expect(advocate.locator(".yours .words")).to_have_text([M3])
    _screenshot(advocate, f"S19-B-M3-{_device(advocate)}-matter")
    advocate.goto(nm.address + "/")
    context = browser.new_context(viewport=advocate.viewport_size)
    try:
        public = context.new_page()
        response = public.goto(nm.address + "/are-you-there")
        assert response.status == 200 and response.json() == {"working": True}
        timeline[0] = due + timedelta(hours=4) - timedelta(seconds=1)
        op.observe()
        records_book._database.write(lambda db: db.execute("DELETE FROM scheduled_work"))
        timeline[0] += timedelta(seconds=1)
        response = public.reload()
        assert response.status == 503 and response.json() == {"working": False}
        assert "checkpoint" not in public.locator("body").inner_text()
        _screenshot(public, f"S19-B-M3-{_device(advocate)}-unavailable")
        missed = op.observe()
        assert not missed.working and missed.incidents[0].due == due_at
        assert missed.incidents[0].deadline == clock.written(due + timedelta(hours=4))
        assert missed.incidents[0].alert == "failed"

        # Actual owner view, with fresh designated provider proof and no matter or content access.
        owner = person(nm, code="second-advocate")
        nm.nm.accounts.designate_owner("second.advocate@example.com", "google")
        owner.reload()
        owner.get_by_role("button", name="Owner console").click()
        owner.get_by_role("button", name="Refresh operations").click()
        view = owner.get_by_role("region", name="Operational status")
        expect(view).to_contain_text("Operational attention needed")
        expect(view).to_contain_text(f"Due: {due_at}")
        expect(view).to_contain_text(f"Deadline: {clock.written(due + timedelta(hours=4))}")
        expect(view).to_contain_text("Reason: store.backup_failed")
        expect(view).to_contain_text("Never started")
        expect(view).to_contain_text("Alert: failed")
        expect(view).not_to_contain_text(M3)
        view.scroll_into_view_if_needed()
        person.check(owner)
        _screenshot(owner, f"S19-B-M3-{_device(owner)}-owner-missed")
        # A newly signed-in ordinary advocate and a signed-out visitor cannot get the same projection.
        ordinary = person(nm)
        inspect = """async headers => {
          const response = await fetch("/api/owner/operations",{headers});
          return {status: response.status, text: await response.text()};
        }"""
        assert owner.evaluate(inspect, browser_private_headers(owner))["status"] == 200
        person.clear_discards(ordinary)
        assert person.said(ordinary) == []
        denied = ordinary.evaluate(inspect, browser_private_headers(ordinary))
        assert denied["status"] == 404
        assert due_at not in denied["text"] and "checkpoint" not in denied["text"]
        ordinary.wait_for_timeout(100)
        person.clear_discards(ordinary)
        assert person.said(ordinary) == ["Failed to load resource: the server responded with a status of 404 (Not Found)"]
        person.said(ordinary).clear()
        denied = public.evaluate(inspect, {})
        assert denied["status"] == 401 and due_at not in denied["text"] and "checkpoint" not in denied["text"]
        op.start("checkpoint", due_at)
        receipt = sha256(b"verified synthetic checkpoint after missed deadline").hexdigest()
        op.complete("checkpoint", due_at, receipt)
        op.complete("checkpoint", due_at, receipt)
        response = public.reload()
        assert response.status == 200 and response.json() == {"working": True}
        assert len(op.status().incidents) == 1 and op.status().incidents[0].finished
        _screenshot(public, f"S19-B-M3-{_device(advocate)}-recovered")
        owner.get_by_role("button", name="Refresh operations").click()
        expect(view).to_contain_text("Verified completion:")
        expect(view).to_contain_text(f"Due: {due_at}")
        expect(view).to_contain_text(f"Deadline: {clock.written(due + timedelta(hours=4))}")
        expect(view).not_to_contain_text("Unresolved")
        view.scroll_into_view_if_needed()
        _screenshot(owner, f"S19-B-M3-{_device(owner)}-owner-recovered")
        # A long-lived signed-in owner session is not fresh enough to inspect operating incidents.
        timeline[0] += timedelta(minutes=11)
        person.clear_discards(owner)
        assert person.said(owner) == []
        stale = owner.evaluate(inspect, browser_private_headers(owner))
        assert stale["status"] == 403 and due_at not in stale["text"]
        assert "Sign in again through the designated provider" in stale["text"]
        owner.wait_for_timeout(100)
        person.clear_discards(owner)
        assert person.said(owner) == ["Failed to load resource: the server responded with a status of 403 (Forbidden)"]
        person.said(owner).clear()
        # The actual retention tests produce this durable P12 hold at expiry. Here,
        # exercise the receiving browser against that same content-free state.
        records_book._database.write(lambda db: db.execute("INSERT INTO actual_reconciliation_hold VALUES (1)"))
        owner.reload()
        owner.get_by_role("button", name="Owner console").click()
        # The accounts are a table (DR-044); an account's figures open under its row.
        owner.get_by_role("button", name="Manage second.advocate@example.com").click()
        account = owner.locator(".owner-account").filter(has=owner.get_by_role("heading", name="second.advocate@example.com"))
        expect(account).to_contain_text("Last recorded confirmed expense (reconciliation incomplete)")
        expect(account).to_contain_text("Settled 100 \u00b7 Held 0 \u00b7 Available 100 units")
        account.scroll_into_view_if_needed()
        person.check(owner)
        _screenshot(owner, f"S19-B-M3-{_device(owner)}-cost-unreconciled")
    finally:
        context.close()
