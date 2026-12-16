"""NM as the owner starts it while it is being built: the two real programs on a real store, with the stand-ins only where Google and the AI
provider will be (docs/04_build_plan.md, S3)."""
import sqlite3
from contextlib import closing

import pytest
from playwright.sync_api import expect, sync_playwright

from tests.test_programs import a_free_port, answers, folder, started  # noqa: F401 - `folder` is a fixture

WORDS = "My client paid for a plot at Kondapur and the seller will not register it."


@pytest.mark.browser
def test_sign_in_write_watch_and_read_the_reply(folder):  # noqa: F811
    port = a_free_port()
    nm = started("standins.start", folder, "--stop-when-input-closes", "--port", str(port))
    assert answers(port)
    with sync_playwright() as play, play.chromium.launch() as browser:
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{port}/")
        page.get_by_role("link", name="Sign in").click()
        page.get_by_role("link", name="Continue with Google").click()
        page.get_by_role("link", name="first.advocate@example.com").click()
        page.get_by_label("Write to NM").fill(WORDS)
        page.get_by_role("button", name="Send").click()
        expect(page.locator(".yours .words")).to_have_text([WORDS])
        expect(page.locator("#doing")).to_have_text("Reading what you wrote", timeout=10_000)
        expect(page.locator(".nms .reply").first).to_be_visible(timeout=15_000)
        expect(page.locator("#progress")).to_be_hidden()
    _, said = nm.communicate(timeout=30)
    assert nm.returncode == 0 and "FAILED" not in said
    with closing(sqlite3.connect(folder / "records.db")) as db:
        assert db.execute("SELECT count(*) FROM event WHERE outcome NOT IN ('done')").fetchall() == [(0,)]
    for file in folder.rglob("*"):
        assert not file.is_file() or b"Kondapur" not in file.read_bytes()


@pytest.mark.browser
def test_the_public_pilot_registers_and_signs_in_on_a_fresh_browser(folder):  # noqa: F811
    port = a_free_port()
    child = started("standins.start", folder, "--real-sign-in", "--stop-when-input-closes", "--port", str(port))
    try:
        assert answers(port)
        with sync_playwright() as play, play.chromium.launch() as browser:
            for width in (390, 1280):
                page = browser.new_page(viewport={"width": width, "height": 800})
                address = f"new.advocate{width}@example.test"
                password = "three autumn fields and a river"
                page.goto(f"http://127.0.0.1:{port}/")
                page.get_by_role("link", name="Sign in").click()
                page.get_by_role("button", name="Create an account").click()
                expect(page.get_by_role("heading", name="Create an account")).to_be_visible()
                page.get_by_label("Email address").fill(address)
                page.get_by_label("New password").fill(password)
                page.get_by_label("Confirm password").fill(password)
                page.get_by_role("button", name="Create account").click()
                expect(page.get_by_role("status")).to_have_text("Your account is ready. Sign in with your email address and password.")
                expect(page.get_by_role("button", name="Forgot your password?")).to_be_hidden()
                expect(page.get_by_label("Six-digit code")).to_be_hidden()
                page.get_by_label("Password", exact=True).fill(password)
                page.get_by_role("button", name="Sign in", exact=True).click()
                expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
                page.close()
    finally:
        _, said = child.communicate(timeout=30)
    assert child.returncode == 0 and "FAILED" not in said
