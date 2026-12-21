"""S26 real Chromium M4/M10 walkthroughs using synthetic amounts and actual worker controls."""
import threading

import pytest
from playwright.sync_api import expect

from nm.shared.failures import Failure
from standins.gateway import hand_in
from tests.front_door.test_in_a_browser import browser, person  # noqa: F401 (fixtures)
from tests.front_door.test_s24_browser import _size
from tests.test_s2_invariants import _screenshot

pytestmark = pytest.mark.browser

M4 = "I act for the supplier. Four units were delivered on 30 April and six on 2 May 2026. Compare the versions, price the deliveries and advise how to respond to the buyer."
M10 = "I act for the applicant. My clerk says we are six days late. Can I swear to that? Prepare a chronology and what I can safely say now."


def send(page, words):
    page.get_by_label("Write to NM").fill(words)
    button = page.get_by_role("button", name="Send")
    expect(button).to_be_enabled(timeout=10000)
    button.press("Enter")
    expect(page.locator(".yours .words")).to_have_text([words])


def position(page, available, held, settled):
    expect(page.locator("#allowance-values")).to_contain_text(f"{available} available · {held} held · {settled} settled", timeout=15000)


def shot(page, name):
    page.wait_for_timeout(100)
    page.locator("#allowance-panel").scroll_into_view_if_needed()
    expect(page.locator("#allowance-values")).to_be_in_viewport()
    _screenshot(page, f"{name}-{_size(page)}")


def test_s26_a_m4_checked_work_holds_30_earns_9_and_releases_21(served, person):
    working, release = threading.Event(), threading.Event()
    def script(_):
        working.set()
        if not release.wait(30):
            raise Failure("gateway.provider_temporary")
        return hand_in("Invented output for M4: compare the signed versions and supporting deliveries.")
    server = served(script)
    page = person(server)
    try:
        position(page, 100, 0, 100)
        send(page, M4)
        assert working.wait(5)
        position(page, 70, 30, 100)
        shot(page, "S26-A-held")
    finally:
        release.set()
    expect(page.locator(".nms .reply")).to_contain_text("Invented output for M4", timeout=20000)
    position(page, 91, 0, 91)
    shot(page, "S26-A-settled")
    page.reload()
    expect(page.locator(".nms .reply")).to_contain_text("Invented output for M4")
    position(page, 91, 0, 91)
    person.check(page)
    shot(page, "S26-A-reopened")


def test_s26_b_m10_original_continue_at_zero_extra_work_waits_owner_grant_suspend_lift(served, person):
    attempts = []
    def script(call):
        attempts.append(call["turn"])
        if len(attempts) == 1:
            raise Failure("gateway.provider_temporary")
        return hand_in("Invented output for M10: the proposed filing date and governing period still need confirmation.")
    server = served(script)
    user = person(server)
    owner = person(server, code="second-advocate")
    server.nm.accounts.designate_owner("second.advocate@example.com", "google")
    with server.nm.accounts._database.writing() as db:
        row = db.execute("SELECT account FROM identity WHERE fingerprint=?",
                         (server.nm.accounts._key.fingerprint("identity", "https://pretend-google.example.test", "google-first-advocate"),)).fetchone()
        assert row
        db.execute("UPDATE allowance SET settled=30,funded=30 WHERE account=?", (row["account"],))
    user.reload()
    position(user, 30, 0, 30)
    send(user, M10)
    first = user.url
    expect(user.locator("#progress")).to_have_attribute("data-state", "paused", timeout=15000)
    position(user, 0, 30, 30)
    shot(user, "S26-B-original-hold")
    user.get_by_role("link", name="+ New matter").click()
    expect(user.get_by_role("heading", name="Start a matter")).to_be_visible()
    send(user, "Invented unrelated fresh drafting request.")
    expect(user.locator("#doing")).to_contain_text("not enough allowance", timeout=15000)
    position(user, 0, 30, 30)
    assert len(attempts) == 1
    shot(user, "S26-B-new-held")
    user.goto(first)
    user.get_by_role("button", name="Continue").click()
    expect(user.locator(".nms .reply")).to_contain_text("Invented output for M10", timeout=20000)
    position(user, 21, 0, 21)
    assert attempts == [attempts[0], attempts[0]]
    shot(user, "S26-B-original-continues")
    owner.reload()
    owner.get_by_role("button", name="Owner console").click()
    # The accounts are a table (DR-044); an account's controls open under its row.
    owner.get_by_role("row").filter(has_text="first.advocate@example.com").get_by_role("button", name="Manage first.advocate@example.com").click()
    row = owner.locator(".owner-account").filter(has=owner.get_by_role("heading", name="first.advocate@example.com"))
    expect(row).to_be_visible()
    person.check(owner)
    settings = owner.locator(".owner-account").filter(has=owner.get_by_role("heading", name="Registration settings"))
    settings.get_by_role("button", name="Set daily joining limit").click()
    settings.get_by_label("Daily limit").fill("0")
    settings.get_by_label("Reason for setting change").fill("Invented temporary joining pause.")
    settings.get_by_role("button", name="Confirm setting").click()
    expect(settings).to_contain_text("Daily joining limit: 0")
    settings.get_by_role("button", name="Set trial allowance").click()
    settings.get_by_label("Trial units").fill("60")
    settings.get_by_label("Reason for setting change").fill("Invented revised starting allowance.")
    settings.get_by_role("button", name="Confirm setting").click()
    expect(settings).to_contain_text("Trial allowance: 60 units")
    settings.scroll_into_view_if_needed()
    _screenshot(owner, f"S26-B-settings-{_size(owner)}")
    row.get_by_role("button", name="Give allowance").click()
    row.get_by_label("Grant amount").fill("10")
    row.get_by_label("Reason for change").fill("Invented additional allowance.")
    row.get_by_role("button", name="Confirm grant").click()
    expect(row).to_contain_text("Available 31 units")
    row.get_by_role("button", name="Suspend account").click()
    row.get_by_label("Reason for change").fill("Invented suspension test.")
    denied, before = [], len(person.said(user))
    user.on("response", lambda response: denied.append(response.url) if response.status == 401 else None)
    row.get_by_role("button", name="Confirm suspend").click()
    expect(row).to_contain_text("Suspended")
    row.get_by_role("button", name="Lift suspension").scroll_into_view_if_needed()
    _screenshot(owner, f"S26-B-suspended-{_size(owner)}")
    user.reload()
    expect(user.get_by_role("heading", name="Sign in")).to_be_visible()
    user.get_by_role("link", name="Continue with Google").click()
    user.get_by_role("link", name="first.advocate@example.com").click()
    expect(user.get_by_role("heading", name="Your restricted profile")).to_be_visible()
    expect(user.locator("#account-suspended")).to_be_visible()
    expect(user.locator("#work")).to_be_hidden()
    expect(user.locator("#account-notices")).to_be_hidden()
    person.check(user)
    _screenshot(user, f"S26-B-restricted-{_size(user)}")
    row.get_by_role("button", name="Lift suspension").click()
    row.get_by_label("Reason for change").fill("Invented restored permission.")
    row.get_by_role("button", name="Confirm lift").click()
    expect(row).to_contain_text("Active")
    user.reload()
    expect(user.get_by_role("heading", name="Sign in")).to_be_visible()
    user.get_by_role("link", name="Continue with Google").click()
    user.get_by_role("link", name="first.advocate@example.com").click()
    user.goto(first)
    expect(user.locator(".nms .reply")).to_contain_text("Invented output for M10")
    position(user, 31, 0, 31)
    shot(user, "S26-B-lifted-reopened")
    user.wait_for_timeout(100)
    logs = person.said(user)[before:]
    assert all(message == "Failed to load resource: the server responded with a status of 401 (Unauthorized)" for message in logs)
    assert len(logs) == len(denied) and all(url.startswith(server.address + "/api/") for url in denied)
    del person.said(user)[before:]
