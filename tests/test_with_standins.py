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
