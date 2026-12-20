"""F-REH1 (S32), owner decision D1: a send refused as busy goes again from the page with the same request, and is saved once.

The busy is caused at the store write of the message itself (H3 send), on the real server: the store's own contention result,
as exhausted retries give it. It is a test-only way of causing contention on demand (FX-B1 in the Phase 6 evidence).
"""
import inspect
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from nm.front_door.words import told
from nm.shared.failures import Failure
from standins.gateway import hand_in
from tests.front_door.test_in_a_browser import browser, person, write  # noqa: F401  (pytest fixtures)

pytestmark = pytest.mark.browser

BUSY_CONSOLE = "Failed to load resource: the server responded with a status of 503 (Service Unavailable)"


def _busy_sends(served, times, after_commit=False):
    """The next `times` saves of a message meet the store's contention result; everything else works as it does.

    With `after_commit`, the save is committed first and only its answer is lost: the case where a resend with a new request
    would save the message twice (review finding R3)."""
    kept = served.nm.kept
    real, left, seen = kept._database.write, {"n": times}, {"sends": 0, "refused": 0}

    def write(work, **named):
        held = inspect.getclosurevars(work).nonlocals
        if callable(held.get("save")):
            # On the server a message is saved through the recovery layer, which hands the store's own save in a lambda.
            held = {**inspect.getclosurevars(held["save"]).nonlocals, **held}
        # The page sends within its current view: the store's task is then "send_in_view", saved under the receipt "H3 send".
        if held.get("task") in ("send", "send_in_view") and getattr(held.get("card"), "number", None) == "H3":
            seen["sends"] += 1
            if left["n"]:
                left["n"] -= 1
                seen["refused"] += 1
                if after_commit:
                    real(work, **named)
                raise Failure("store.busy", kind="Contention")
        return real(work, **named)
    kept._database.write = write
    return seen


def _shot(page, name):
    """A screenshot for the builder to inspect, kept with the run (invented words only)."""
    width = page.viewport_size["width"]
    page.screenshot(path=str(Path(os.environ.get("NM_P6_SHOTS", ".")) / f"D1-{name}-{width}.png"), full_page=False)


def _saved(served):
    with served.nm.kept._database.reading() as db:
        messages = db.execute("SELECT count(*) FROM entry WHERE whose = 'message'").fetchone()[0]
        receipts = db.execute("SELECT count(*) FROM request WHERE card = 'H3 send'").fetchone()[0]
    return messages, receipts


def _account_for(person, page, count):
    said = person.said(page)
    assert said.count(BUSY_CONSOLE) == count, said
    for _ in range(count):
        said.remove(BUSY_CONSOLE)


@pytest.mark.parametrize("variant", ["fixed", "wrong: the page gives up at the first busy"])
def test_d1_one_busy_send_goes_again_by_itself_and_is_saved_once(served, person, variant):
    nm = served(lambda _: hand_in("Yes, until 4 May 2027."))
    page = person(nm)
    if variant != "fixed":
        # The wrong variant is the shipped page with the resend taken out, served in place of it for this browser only.
        page.route("**/static/nm.js", lambda route: route.fulfill(
            body=route.fetch().text().replace("refused.status !== 503 || tries + 1 === SEND_TRIES", "true"),
            content_type="text/javascript"))
        page.reload()
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    seen = _busy_sends(nm, 1)
    write(page, "Can my client still sue?")
    if variant == "fixed":
        expect(page.locator(".yours .words")).to_have_text(["Can my client still sue?"], timeout=15_000)
        expect(page.get_by_label("Write to NM")).to_have_value("")
        expect(page.locator(".nms .reply p")).to_have_text(["Yes, until 4 May 2027."], timeout=20_000)
        assert page.get_by_text(told("store.busy")).count() == 0, "a busy that was resent is not shown as a failure"
        _shot(page, "resent-and-answered")
        assert (seen, _saved(nm)) == ({"sends": 2, "refused": 1}, (1, 1)), "resent once with the same request, saved once"
        person.check(page)
        page.reload()
        expect(page.locator("#conversation > li")).to_have_count(2)
    else:
        expect(page.locator("#send-told")).to_have_text(told("store.busy") + " Your message is still in the box.", timeout=15_000)
        assert (seen, _saved(nm)) == ({"sends": 1, "refused": 1}, (0, 0)), "the check catches a page that does not resend"
    _account_for(person, page, 1)


def test_d1_busy_on_every_try_is_told_and_the_same_words_go_again_once(served, person):
    nm = served(lambda _: hand_in("Yes."))
    page = person(nm)
    seen = _busy_sends(nm, 3)
    write(page, "Can my client still sue?")
    expect(page.locator("#send-told")).to_have_text(told("store.busy") + " Your message is still in the box.", timeout=20_000)
    expect(page.get_by_label("Write to NM")).to_have_value("Can my client still sue?")
    assert (seen, _saved(nm)) == ({"sends": 3, "refused": 3}, (0, 0)), "three tries on the page's schedule, nothing saved"
    _shot(page, "busy-on-every-try")
    person.check(page)
    page.get_by_role("button", name="Send").click()
    expect(page.locator(".yours .words")).to_have_text(["Can my client still sue?"], timeout=15_000)
    expect(page.locator(".nms .reply p")).to_have_text(["Yes."], timeout=20_000)
    assert (seen["sends"], _saved(nm)) == (4, (1, 1)), "the advocate's own retry saves it exactly once"
    _shot(page, "sent-again-by-the-advocate")
    page.reload()
    expect(page.locator("#conversation > li")).to_have_count(2)
    _account_for(person, page, 3)


@pytest.mark.parametrize("variant", ["fixed", "wrong: each try is a new request"])
def test_d1_a_resend_after_a_committed_save_whose_answer_was_lost_saves_it_once(served, person, variant):
    """D1's pinned wrong control (review finding R3): a page that resent with a new request would save the message twice."""
    nm = served(lambda _: hand_in("Yes."))
    page = person(nm)
    if variant != "fixed":
        page.route("**/static/nm.js", lambda route: route.fulfill(
            body=route.fetch().text().replace('ask("/api/messages", { ...message, version: COMMAND_VERSION, view }',
                                              'ask("/api/messages", { ...message, request: newRequest(), version: COMMAND_VERSION, view }'),
            content_type="text/javascript"))
        page.reload()
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    seen = _busy_sends(nm, 1, after_commit=True)
    posted = []
    page.on("request", lambda one: posted.append(1) if one.method == "POST" and one.url.endswith("/api/messages") else None)
    write(page, "Can my client still sue?")
    if variant == "fixed":
        expect(page.locator(".yours .words")).to_have_text(["Can my client still sue?"], timeout=15_000)
        expect(page.locator(".nms .reply p")).to_have_text(["Yes."], timeout=20_000)
        # The page sent twice; the second, same request is answered from the first receipt without saving anything again.
        assert (len(posted), seen, _saved(nm)) == (2, {"sends": 1, "refused": 1}, (1, 1)), "saved once, answered from its receipt"
        page.reload()
        expect(page.locator("#conversation > li")).to_have_count(2)
        _account_for(person, page, 1)
        return
    page.wait_for_timeout(8_000)
    messages, receipts = _saved(nm)
    assert messages >= 2 and receipts >= 2, "the check catches a resend with a new request: the message was saved twice"
    person.said(page)[:] = []  # the deliberately broken page's own refusals are not the shipped page's

