"""NM as the owner starts it while it is being built: the two real programs on a real store, with the stand-ins only where Google and the AI
provider will be (docs/04_build_plan.md, S3)."""
import sqlite3
from contextlib import closing

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.front_door.accounts import Accounts
from nm.installation import KEY, make_rehearsal
from nm.shared.locking import find
from nm.web_page import public

from tests.test_programs import a_free_port, answers, folder, started  # noqa: F401 - `folder` is a fixture
from tests.registered import register_if_new
from standins.gateway import ISSUERS

WORDS = "My client paid for a plot at Kondapur and the seller will not register it."


@pytest.mark.browser
def test_sign_in_write_watch_and_read_the_reply(tmp_path):
    port = a_free_port()
    folder = tmp_path / "data"
    manifest = make_rehearsal(folder, "scripted", port, joining=True)
    accounts = Accounts.in_folder(folder, find(folder / KEY), anyone=True, claims=lambda: public.INVENTED_DEMONSTRATION)
    accounts.enter("google", "google-first-advocate", "first.advocate@example.com", confirmed=True, issuer=ISSUERS["google"])
    accounts.close()
    nm = started("standins.start", folder, "--rehearsal", str(manifest), "--stop-when-input-closes", "--port", str(port))
    try:
        assert answers(port)
        with sync_playwright() as play, play.chromium.launch() as browser:
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{port}/")
            page.get_by_role("link", name="Sign in").click()
            page.get_by_role("link", name="Continue with Google").click()
            page.get_by_role("link", name="first.advocate@example.com").click()
            register_if_new(page)
            page.get_by_label("Write to NM").fill(WORDS)
            page.get_by_role("button", name="Send").click()
            expect(page.locator(".yours .words")).to_have_text([WORDS])
            expect(page.locator("#doing")).to_have_text("Reading what you wrote", timeout=10_000)
            expect(page.locator(".nms .reply").first).to_be_visible(timeout=45_000)
            expect(page.locator("#progress")).to_be_hidden()
    finally:
        # Stop the isolated fixture even when the browser assertion fails.
        _, said = nm.communicate(timeout=30)
        print("\n".join(line for line in said.splitlines() if "FAILED" in line))
    assert nm.returncode == 0 and "FAILED" not in said
    with closing(sqlite3.connect(folder / "records.db")) as db:
        assert db.execute("SELECT count(*) FROM event WHERE outcome NOT IN ('done')").fetchall() == [(0,)]
    for file in folder.rglob("*"):
        assert not file.is_file() or b"Kondapur" not in file.read_bytes()


@pytest.mark.browser
def test_the_closed_pilot_signs_in_on_a_fresh_browser(tmp_path):
    # S38 closes real joining; preserve the sign-in controls using explicitly invented, pre-established accounts.
    port = a_free_port()
    folder = tmp_path / "data"
    manifest = make_rehearsal(folder, "password-only", port)
    accounts = Accounts.in_folder(folder, find(folder / KEY), claims=lambda: public.INVENTED_DEMONSTRATION)
    for width in (390, 1280):
        accounts.email_access().register(f"new.advocate{width}@example.test", "autumnfield3", "autumnfield3", "fixture")
    accounts.close()
    child = started("standins.start", folder, "--rehearsal", str(manifest), "--real-sign-in", "--stop-when-input-closes", "--port", str(port))
    try:
        assert answers(port)
        with sync_playwright() as play, play.chromium.launch() as browser:
            for width in (390, 1280):
                page = browser.new_page(viewport={"width": width, "height": 800})
                address = f"new.advocate{width}@example.test"
                password = "autumnfield3"
                page.goto(f"http://127.0.0.1:{port}/")
                page.get_by_role("link", name="Sign in").click()
                expect(page.get_by_role("button", name="Create an account")).to_be_hidden()
                page.get_by_label("Email address").fill(address)
                expect(page.get_by_role("button", name="Forgot your password?")).to_be_hidden()
                expect(page.get_by_label("Six-digit code")).to_be_hidden()
                page.get_by_label("Password", exact=True).fill(password)
                page.get_by_role("button", name="Sign in", exact=True).click()
                register_if_new(page)
                expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
                page.close()
    finally:
        _, said = child.communicate(timeout=30)
    assert child.returncode == 0 and "FAILED" not in said
