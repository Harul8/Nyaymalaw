"""The page in a real browser, on a computer's screen and a phone's (docs/03_design/part-01-web-page.md, section 11)."""
import json
import re
import threading

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import TimeoutError, expect, sync_playwright

from nm.front_door.server import closed
from nm.shared.failures import Failure
from nm.web_page import PAGES, WORKSPACE
from standins.gateway import asks, hand_in, in_order
from tests.registered import register_if_new

pytestmark = pytest.mark.browser


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as play:
        one = play.chromium.launch()
        yield one
        one.close()


@pytest.fixture(params=[(1280, 800), (390, 844)], ids=["computer", "phone"])
def person(request, browser):
    """Opens a browser of someone's own. At the end: nothing was refused, nothing came from outside, and nothing went wrong unseen."""
    width, height = request.param
    opened = []

    def arrive(served, code="first-advocate", at=WORKSPACE):
        context = browser.new_context(viewport={"width": width, "height": height})
        page = context.new_page()
        said, asked = [], []
        page.on("console", lambda one: said.append(one.text))
        page.on("pageerror", lambda one: said.append(f"error: {one}"))
        context.on("request", lambda one: asked.append(one.url))
        opened.append((context, page, served.address, said, asked))
        page.goto(served.address + at)
        if code:
            page.get_by_role("link", name="Continue with Google").click()
            page.get_by_role("link", name=code.replace("-", ".") + "@example.com").click()
            register_if_new(page)
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
        return page
    arrive.said = lambda page: next(said for _, one, _, said, _ in opened if one is page)

    def check(page):
        before = len(arrive.said(page))
        fits_and_is_accessible(page)
        page.wait_for_timeout(50)
        # The checker tries styles of its own, and the page's content policy refuses them: that is the checker's, not the page's.
        del arrive.said(page)[before:]
    arrive.check = check
    yield arrive
    for context, page, address, said, asked in opened:
        assert all(one.startswith(address) for one in asked)
        assert said == []
        context.close()


def fits_and_is_accessible(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "nothing is wider than the screen"
    found = Axe().run(page, options={"runOnly": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"], "resultTypes": ["violations"]})
    assert found.violations_count == 0, found.generate_report()


def write(page, words):
    page.get_by_label("Write to NM").fill(words)
    page.get_by_role("button", name="Send").click()


@pytest.mark.parametrize("address", [one for one in PAGES if one != WORKSPACE])
def test_a_public_page_fits_and_can_be_read_by_anyone(served, person, address):
    page = person(served(working=False), code=None, at=address)
    expect(page.get_by_role("heading", level=1)).to_be_visible()
    person.check(page)


def test_from_home_to_the_workspace_and_back(served, person):
    nm = served(working=False)
    page = person(nm, code=None, at="/")
    page.get_by_role("link", name="Sign in", exact=True).click()
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    page.get_by_role("link", name="Nyaymalaw").click()
    expect(page.get_by_role("heading", level=1)).to_have_text(re.compile("^Research, advice and drafts"))
    page.get_by_role("link", name="Try the invented demonstration").first.click()
    page.get_by_role("link", name="Continue with Google").click()
    page.get_by_role("link", name="first.advocate@example.com").click()
    register_if_new(page)
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    page.get_by_role("link", name="Nyaymalaw").click()
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    page.goto(nm.address + "/trust")
    page.get_by_role("link", name="Sign in", exact=True).click()
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()


def test_email_joining_from_home(served, person):
    mail = []
    nm = served(working=False, mail=mail.append)
    page = person(nm, code=None, at="/")
    page.get_by_role("link", name="Sign in", exact=True).click()
    page.get_by_role("button", name="Create an account").click()
    person.check(page)
    page.get_by_label("Email address").fill("invented.browser@example.test")
    page.get_by_label("New password").fill("riverfoot42")
    page.get_by_label("Confirm password").fill("riverfoot42")
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_role("status")).to_contain_text("Your account is ready")
    expect(page.get_by_label("Six-digit code")).to_have_count(0)
    expect(page.get_by_role("button", name="Forgot your password?")).to_have_count(0)
    page.get_by_label("Password", exact=True).fill("riverfoot42")
    page.get_by_role("button", name="Sign in", exact=True).click()
    register_if_new(page)
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    expect(page.locator("#contact-status")).to_contain_text("has not been verified")
    assert not mail
    person.check(page)



def test_signing_in(served, person):
    nm = served(working=False)
    page = person(nm, code=None)
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    assert page.evaluate("document.fonts.ready.then(() => document.fonts.check('600 32px \"Source Serif 4\"'))")
    person.check(page)
    page.get_by_role("link", name="Continue with Microsoft").click()
    page.get_by_role("link", name="Cancel").click()
    expect(page.get_by_role("alert")).to_have_text("Signing in did not finish. Please try again.")
    person.check(page)
    page.get_by_role("link", name="Continue with Google").click()
    page.get_by_role("link", name="first.advocate@example.com").click()
    register_if_new(page)
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    person.check(page)
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()


def test_a_message_its_progress_and_its_reply(served, person):
    """What the owner sees of S3."""
    answer_now = threading.Event()

    def script(_):
        assert answer_now.wait(20)
        return hand_in("Yes, until 4 May 2027.\n\nThree years run from the refusal.", name="Kondapur tenancy")
    page = person(served(script))
    write(page, "Can my client still sue?\n\nThe notice was refused on 4 May 2024.")
    expect(page.get_by_role("heading", level=1)).to_have_text("Can my client still sue? The notice was refused on 4 May 2024.")
    expect(page.locator("#doing")).to_have_text("Reading what you wrote")
    expect(page.locator("#matters .mark-of-work")).to_have_text("NM at work")
    assert page.evaluate("""() => { const of = (one) => document.querySelector(one).getBoundingClientRect();
        return of("#matters .mark-of-work").right <= of("#matters a").right }"""), "a long name leaves room for the mark"
    expect(page.get_by_label("Write to NM")).to_have_value("")
    person.check(page)
    answer_now.set()
    expect(page.locator(".nms .reply p")).to_have_text(["Yes, until 4 May 2027.", "Three years run from the refusal."])
    expect(page.get_by_role("heading", level=1)).to_have_text("Kondapur tenancy")
    expect(page.locator("#progress")).to_be_hidden()
    person.check(page)
    page.reload()
    expect(page.locator("#conversation > li")).to_have_count(2)
    assert re.search(r"#matter-[2-9a-z]{16}$", page.url)


def test_a_second_message_while_nm_works_is_taken_in(served, person):
    first, second = threading.Event(), threading.Event()

    def script(call):
        assert (first if call["step"].endswith("/1") else second).wait(20)
        return hand_in("No: it was on 4 May.") if "4 May" in json.dumps([call["material"], call["rounds"]]) else hand_in("Yes.")
    page = person(served(script))
    write(page, "Can my client still sue?")
    expect(page.locator("#doing")).to_have_text("Reading what you wrote")
    write(page, "The notice was on 4 May.")
    expect(page.locator(".yours")).to_have_count(2)
    first.set()
    expect(page.locator("#doing")).to_have_text("Reading what you have added")
    second.set()
    expect(page.locator(".nms .reply p")).to_have_text(["No: it was on 4 May."])


def test_a_pause_is_told_in_plain_words_and_writing_again_goes_on(served, person):
    page = person(served(in_order(Failure("gateway.provider_temporary"), hand_in("Yes."))))
    write(page, "Can my client still sue?")
    expect(page.locator("#doing")).to_have_text("NM has paused. The AI service is busy. Everything you wrote is saved.")
    expect(page.locator("#doing-more")).to_have_text("Write to NM to carry on.")
    person.check(page)
    write(page, "Please go on.")
    expect(page.locator(".nms .reply p")).to_have_text(["Yes."])


def test_an_answer_that_never_comes_is_looked_into_and_the_message_is_saved_once(served, person):
    page = person(served(working=False))
    lost = []

    def lose_the_answer(route):
        if len(lost) < 1:
            route.fetch()  # it arrives, and is saved
            lost.append(1)
            return route.abort()
        return route.continue_()
    page.route("**/api/messages", lose_the_answer)
    write(page, "Can my client still sue?")
    expect(page.locator("#send-told")).to_have_text("Checking whether your message was saved…")
    expect(page.locator(".yours")).to_have_count(1, timeout=10_000)
    page.reload()
    expect(page.locator(".yours")).to_have_count(1)
    expect(page.locator("#matters li")).to_have_count(1)
    person.said(page)[:] = [one for one in person.said(page) if "net::ERR_FAILED" not in one]


def test_when_the_sign_in_ends_what_was_typed_stays(served, person):
    nm = served(working=False)
    page = person(nm)
    page.get_by_label("Write to NM").fill("A long account of the matter")
    with nm.nm.accounts._database.writing() as db:
        db.execute("DELETE FROM session")
    dialog = page.get_by_role("dialog")
    if not dialog.is_visible():
        try:
            page.get_by_role("button", name="Send").click(timeout=1500)
        except TimeoutError:
            # Another current-view read may detect the expiry first.
            expect(dialog).to_be_visible()
    expect(dialog).to_be_visible()
    expect(page.locator("#work")).to_be_hidden()
    person.check(page)
    with page.expect_popup() as window:
        page.get_by_role("button", name="Sign in", exact=True).click()
    with window.value.expect_event("close"):
        window.value.get_by_role("link", name="first.advocate@example.com").click()
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(page.get_by_role("dialog")).to_be_hidden()
    expect(page.get_by_label("Write to NM")).to_have_value("A long account of the matter")
    page.get_by_role("button", name="Send").click()
    expect(page.locator(".yours")).to_have_count(1)
    person.said(page)[:] = [one for one in person.said(page) if "401" not in one]


def test_one_persons_matter_never_shows_in_anothers_list(served, person):
    nm = served(working=False)
    first = person(nm)
    write(first, "My client bought a plot at Kondapur.")
    expect(first.locator(".yours")).to_have_count(1)
    second = person(nm, "second-advocate")
    expect(second.locator("#recent")).to_be_hidden()
    second.goto(first.url)
    second.reload()
    expect(second.get_by_role("heading", level=1)).to_have_text("This could not be found.")
    expect(second.locator("#write")).to_be_hidden()
    person.said(second)[:] = [one for one in person.said(second) if "404" not in one]


def test_what_nm_is_sent_is_shown_as_words_and_never_run(served, person):
    words = '<img src=x onerror=alert(1)><script>alert(2)</script> & a lone * and ` [P1'
    page = person(served(in_order(hand_in(words, name=words))))
    write(page, words)
    expect(page.locator(".nms .reply p")).to_have_text([words])
    assert page.locator("#work img, #work script").count() == 0
    expect(page.get_by_role("heading", level=1)).to_have_text(words)


SEARCH = ("search_the_library", {"looking_for": "a notice ending a lease, sent by email"})
LAID_OUT = """## Can the notice go by email?

**Yes.** The Act asks only that it "must be in writing" [P1], and an email is *writing* [J1.17; P1].

1. Send it to the address he writes from.
   - Ask for a receipt.
2. Keep a copy.

| Step | By when |
|---|---|
| Notice | today |

> a notice sent by email
> is a notice in writing [J1.17]

### What you told me

You asked this on your own [M1]. [withheld: a date NM could not check]"""


def test_a_reply_is_laid_out_and_each_citation_opens_its_passage(served, person):
    page = person(served(in_order(asks(SEARCH), hand_in(LAID_OUT, name="Kondapur tenancy"))))
    write(page, "Can the notice go by email?")
    reply = page.locator(".nms .reply")
    expect(reply.get_by_role("heading", level=2)).to_have_text("Can the notice go by email?")
    expect(reply.get_by_role("heading", level=3)).to_have_text("What you told me")
    expect(reply.locator("strong")).to_have_text("Yes.")
    expect(reply.locator("em")).to_have_text("writing")
    expect(reply.locator("ol > li")).to_have_count(2)
    expect(reply.locator("ol > li > ul > li")).to_have_text("Ask for a receipt.")
    expect(reply.locator("th")).to_have_text(["Step", "By when"])
    expect(reply.locator(".withheld")).to_have_text("withheld: a date NM could not check")
    case = "K. Ramayya vs Sitamma And Others, (1999) 1 SCC 1 (Supreme Court of India, 1999), paragraph 17"
    act = "The Leases Act, 1901, section 12"
    sources = reply.locator(".source")
    expect(sources).to_have_text([act, case, act, case, "your message"])
    assert not re.search(r"\[[MPJ]\d|[\ue000\ue001]", page.locator("body").inner_text()), "no label is ever shown"
    person.check(page)

    sources.first.click()
    pane = page.get_by_role("complementary")
    expect(pane.get_by_role("heading")).to_have_text(act)
    expect(pane.get_by_role("heading")).to_be_focused()
    expect(pane.locator("mark")).to_have_text("must be in writing")
    expect(pane).to_contain_text("It may be given by hand, by post or by email.")
    person.check(page)
    page.keyboard.press("Escape")
    expect(pane).to_be_hidden()
    expect(sources.first).to_be_focused()

    sources.nth(3).focus()
    page.keyboard.press("Enter")
    expect(pane.locator("mark")).to_have_text("a notice sent by email is a notice in writing")
    pane.get_by_role("button", name="Close").click()
    sources.last.click()
    expect(pane.locator("#reading-words")).to_have_text("Can the notice go by email?")
    page.evaluate("location.hash = ''")
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    expect(pane).to_be_hidden()


def test_the_plain_page_when_nm_is_unavailable(browser):
    from fastapi.testclient import TestClient
    page = browser.new_page()
    page.set_content(TestClient(closed()).get("/").text)
    fits_and_is_accessible(page)
    page.close()
