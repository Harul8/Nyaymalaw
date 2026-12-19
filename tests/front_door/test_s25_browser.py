"""Real Chromium walkthroughs S25-A (M9) and S25-B (M3), using invented identities."""
import pytest
from playwright.sync_api import expect

from tests.front_door.test_in_a_browser import browser, person  # noqa: F401 (fixtures)
from tests.front_door.test_s24_browser import _refused_on_purpose, _size
from tests.test_s2_invariants import _screenshot

pytestmark = pytest.mark.browser

M9 = "I act for the registered applicant on 12 February 2024. Prepare a short note seeking interim custody. What might the lender say?"
M3 = "I advise the designer as of 12 June 2024. We repaid everything. Can I tell the client that the case is over? Give the strongest contrary point."


def profile(page):
    page.get_by_role("button", name="Profile").click()
    expect(page.get_by_role("heading", name="Sign-in and devices")).to_be_visible()
    expect(page.get_by_role("heading", name="Signed-in sessions")).to_be_visible()


def proof(page, name="first.advocate@example.com"):
    expect(page.get_by_role("heading", name="Pretend sign-in")).to_be_visible()
    page.get_by_role("link", name=name).click()


def send(page, words):
    page.get_by_label("Write to NM").fill(words)
    page.get_by_role("button", name="Send").click()
    expect(page.locator(".yours .words")).to_have_text([words])


def test_s25_a_m9_contact_link_and_last_usable_method(served, person):
    nm = served(working=False)
    page = person(nm)
    send(page, M9)
    saved_address = page.url
    profile(page)
    page.get_by_role("button", name="Change contact email").click()
    page.get_by_label("New contact email").fill("oak31@example.test")
    page.get_by_role("button", name="Confirm change").click()
    proof(page)
    expect(page.locator("#account-security")).to_contain_text("oak31@example.test (unconfirmed)")
    _screenshot(page, f"S25-A-{_size(page)}-1-contact")
    page.get_by_role("button", name="Link Microsoft").click()
    page.get_by_role("button", name="Confirm change").click()
    proof(page)
    proof(page)
    expect(page.get_by_role("button", name="Remove Microsoft")).to_be_visible()
    person.check(page)
    page.get_by_role("button", name="Remove Microsoft").scroll_into_view_if_needed()
    _screenshot(page, f"S25-A-{_size(page)}-2-linked")
    page.get_by_role("button", name="Remove Microsoft").click()
    page.get_by_role("button", name="Confirm change").click()
    proof(page)
    expect(page.get_by_role("button", name="Link Microsoft")).to_be_visible()
    page.get_by_role("button", name="Remove Google").click()
    before = len(person.said(page))
    page.get_by_role("button", name="Confirm change").click()
    expect(page.locator("#account-security")).to_contain_text("Keep at least one usable sign-in method.")
    _refused_on_purpose(person, page, before, "Failed to load resource: the server responded with a status of 404 (Not Found)")
    _screenshot(page, f"S25-A-{_size(page)}-3-last-refused")
    page.get_by_role("button", name="Sign out", exact=True).last.click()
    page.get_by_role("link", name="Continue with Google").click()
    proof(page)
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    page.goto(saved_address)
    expect(page.locator(".yours .words")).to_have_text([M9])
    _screenshot(page, f"S25-A-{_size(page)}-4-reopened")


def test_s25_b_m3_targeted_session_revocation_and_fresh_reentry(served, person):
    nm = served(working=False)
    owner = person(nm)
    studio = person(nm)
    outsider = person(nm, code="second-advocate")
    send(studio, M3)
    matter_url = studio.url
    denied = []
    studio.on("response", lambda response: denied.append(response.url) if response.status == 401 else None)
    before = len(person.said(studio))
    send(outsider, "An unrelated invented account.")
    profile(owner)
    other = owner.get_by_role("button", name="Revoke other session", exact=False)
    expect(other).to_have_count(1)
    other.click()
    owner.get_by_role("button", name="Revoke this session", exact=True).click()
    expect(owner.get_by_role("button", name="Revoke other session", exact=False)).to_have_count(0)
    owner.get_by_role("heading", name="Signed-in sessions").scroll_into_view_if_needed()
    _screenshot(owner, f"S25-B-{_size(owner)}-1-target-revoked")
    # The live stream closes, recovery receives a refusal, and private work stays hidden.
    expect(studio.locator("#again")).to_be_visible(timeout=25000)
    expect(studio.locator("#work")).to_be_hidden()
    # Re-enter through browser navigation. The old cookie has no private authority.
    studio.reload()
    expect(studio.get_by_role("heading", name="Sign in")).to_be_visible()
    expect(studio.locator("#again")).to_be_hidden()
    expect(studio.get_by_text(M3, exact=True)).to_have_count(0)
    _screenshot(studio, f"S25-B-{_size(studio)}-2-refused")
    studio.go_back()
    expect(studio.get_by_text(M3, exact=True)).to_have_count(0)
    studio.goto(matter_url)
    expect(studio.get_by_role("heading", name="Sign in")).to_be_visible()
    expect(studio.locator("#again")).to_be_hidden()
    expect(studio.get_by_text(M3, exact=True)).to_have_count(0)
    studio.get_by_role("link", name="Continue with Google").click()
    proof(studio)
    studio.goto(matter_url)
    expect(studio.locator(".yours .words")).to_have_text([M3])
    expect(outsider.locator(".yours .words")).to_have_text(["An unrelated invented account."])
    expect(outsider.get_by_text(M3, exact=True)).to_have_count(0)
    _screenshot(studio, f"S25-B-{_size(studio)}-3-recovered")
    studio.wait_for_timeout(100)
    assert denied and all(url.startswith(nm.address + "/api/") for url in denied)
    messages = person.said(studio)[before:]
    assert messages and all(message == "Failed to load resource: the server responded with a status of 401 (Unauthorized)" for message in messages)
    assert len(messages) == len(denied)
    del person.said(studio)[before:]
