"""S34 browser work on invented inputs and a physically local scripted worker."""
import pytest
from playwright.sync_api import expect, sync_playwright

from nm.checks import Checks
from nm.engine import Engine
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins import library
from standins.gateway import Scripted, asks, hand_in, in_order
from tests.test_s2_invariants import _outgoing, _screenshot, _served, disk  # noqa: F401
from tests.registered import register_if_new

PASSAGES = (
    {"kind": "P", "document": "AMBER_41", "points_to": "Invented AMBER-41, exercise edition 1",
     "words": "Reply within ten calendar days after receipt. Receipt was recorded on 5 April 2026."},
    {"kind": "P", "document": "INDIGO_27", "points_to": "Invented INDIGO-27, exercise edition 1",
     "words": "The signed amendment sets 75 credits per unit from 1 May. A later unsigned offer proposes 50."},
)


def search(terms):
    return asks(("search_the_library", {"looking_for": terms, "kind": None, "act": None, "court": None,
                                        "from_year": None, "to_year": None}))


def exercise(address, browser):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    outside, errors = [], []
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(address + "/") else
                  (outside.append(route.request.url), route.abort()))
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(address + "/app")
    page.get_by_role("link", name="Continue with Google").click()
    page.get_by_role("link", name="first.advocate@example.com").click()
    register_if_new(page)
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    return context, page, outside, errors


def write(page, message):
    page.get_by_label("Write to NM").fill(message)
    page.get_by_role("button", name="Send").click()


def run(store, model, source, limit):
    task = Runner(store, Engine(store, model, source, Checks(store), GoOn(store, cost=limit)), wait=0).next_work()
    assert task
    task.do()


@pytest.mark.browser
def test_s34_m1_open_invented_exact_source(disk, monkeypatch):
    folder, _, accounts, kept, store, _ = disk
    monkeypatch.setattr(library, "PASSAGES", PASSAGES)
    script = Scripted(in_order(search("receipt"), hand_in(
        'Scripted exercise, invented material. The clause says "ten calendar days after receipt" [P1]. '
        'The 5 April record gives 15 April. Confirm receipt and respond urgently.')))
    source = library.LibraryStandIn(store)
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, outside, errors = exercise(address, browser)
        write(page, "AMBER-41. Which event starts the ten days?")
        expect(page.locator(".yours .words")).to_have_count(1)
        run(store, script, source, 20)
        reply = page.locator(".nms .reply")
        expect(reply).to_contain_text("Scripted exercise")
        expect(reply).to_contain_text("15 April")
        reply.locator(".source").click()
        pane = page.get_by_role("complementary")
        expect(pane.locator("mark")).to_have_text("ten calendar days after receipt")
        expect(pane).to_contain_text("5 April 2026")
        _screenshot(page, "S34-A-exact-source")
        assert not outside and not errors and _outgoing(folder) == 0
        assert sum(script.calls.values()) == 2 and len(source.asked) == 1
        context.close()


@pytest.mark.browser
def test_s34_m4_wrong_quote_held_at_funding_limit_then_corrected(disk, monkeypatch):
    folder, _, accounts, kept, store, _ = disk
    monkeypatch.setattr(library, "PASSAGES", PASSAGES)
    script = Scripted(in_order(search("amendment"), hand_in('The amendment says "50 credits per unit" [P1].'),
                               hand_in('Scripted exercise. The signed amendment sets "75 credits per unit from 1 May" [P1]. '
                                       'The later unsigned offer is unresolved. Four at 100 and six at 75 gives 850 credits.')), costs=1)
    source = library.LibraryStandIn(store)
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, outside, errors = exercise(address, browser)
        write(page, "INDIGO-27. Compare the signed rate and the later offer.")
        expect(page.locator(".yours .words")).to_have_count(1)
        run(store, script, source, 2)
        expect(page.locator("#doing")).to_contain_text("paused")
        expect(page.locator(".nms .reply")).to_have_count(0)
        _screenshot(page, "S34-B-funding-hold")
        assert sum(script.calls.values()) == 2 and len(source.asked) == 1
        write(page, "Please go on with the signed rate and check the quotation.")
        expect(page.locator(".yours .words")).to_have_count(2)
        run(store, script, source, 2)
        expect(page.locator("#doing")).to_contain_text("paused")
        expect(page.locator(".nms .reply")).to_have_count(0)
        assert sum(script.calls.values()) == 2
        _screenshot(page, "S34-B-unchanged-cap")
        # The higher synthetic bound represents separately granted evaluation funding.
        write(page, "Check the quotation with the newly authorised limit.")
        expect(page.locator(".yours .words")).to_have_count(3)
        run(store, script, source, 20)
        reply = page.locator(".nms .reply")
        expect(reply).to_contain_text("850 credits")
        expect(reply).to_contain_text("Scripted exercise")
        reply.locator(".source").click()
        expect(page.get_by_role("complementary").locator("mark")).to_have_text("75 credits per unit from 1 May")
        _screenshot(page, "S34-B-corrected")
        assert len(source.asked) == 1 and all(count == 1 for count in script.calls.values())
        assert not outside and not errors and _outgoing(folder) == 0
        context.close()
