"""The page in a real browser, on a computer's screen and a phone's."""
import threading
import time

import pytest
import uvicorn
from playwright.sync_api import sync_playwright

from nm.front_door.server import build


@pytest.fixture(scope="module")
def address():
    server = uvicorn.Server(uvicorn.Config(build(), host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(10)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as play:
        one = play.chromium.launch()
        yield one
        one.close()


@pytest.mark.browser
@pytest.mark.parametrize("width, height", [(1280, 800), (390, 844)], ids=["computer", "phone"])
def test_the_page_opens_with_nothing_refused_and_nothing_from_outside(browser, address, width, height):
    page = browser.new_page(viewport={"width": width, "height": height})
    said, asked = [], []
    page.on("console", lambda one: said.append(one.text))
    page.on("pageerror", lambda one: said.append(str(one)))
    page.on("request", lambda one: asked.append(one.url))
    page.goto(address, wait_until="networkidle")
    assert page.get_by_role("heading", name="NM is working").is_visible()
    assert page.evaluate("document.fonts.check('600 32px \"Source Serif 4\"')")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert all(one.startswith(address) for one in asked)
    assert [one for one in said if "favicon" not in one] == []
    page.close()
