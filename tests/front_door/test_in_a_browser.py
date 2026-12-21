"""The page in a real browser, on a computer's screen and a phone's (docs/03_design/part-01-web-page.md, section 11)."""
import json
import re
import threading
from http.cookies import SimpleCookie

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Error, TimeoutError, expect, sync_playwright

from nm.front_door.server import closed
from nm.front_door.words import told
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.web_page import PAGES, WORKSPACE
from standins.gateway import asks, hand_in, in_order
from tests.registered import browser_private_headers, observe_private_document, register_if_new
from tests.recent_work import choose_matter, hide_recent, show_recent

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
        observe_private_document(page)
        said, asked, safe, refused = [], [], [], []
        waiting_retirements = []
        page.on("console", lambda one: said.append(one.text))
        page.on("pageerror", lambda one: said.append(f"error: {one}"))
        context.on("request", lambda one: asked.append(one.url))
        def retired(document):
            if not document:
                return False
            document = served.nm.accounts.private._document(document)
            with served.nm.accounts._database.reading() as db:
                row = db.execute("SELECT context,generation FROM private_retirement WHERE document=?", (document,)).fetchone()
            if row is None:
                return False
            receipt = served.nm.positions.replay(f"retire/{row['context']}/{row['generation']}/{document}")
            return receipt is not None and receipt.payload == {"state": "retired", "document": document, "generation": row["generation"]}

        def finished(request):
            try:
                response = request.response()
                if response.status >= 400:
                    refused.append((response.url.removeprefix(served.address), response.status))
                if response.status == 409:
                    if response.json() == {"told": "The projection changed. Read its current position again.", "retry": "fresh"} and not response.headers.get("x-nm-delivery"):
                        safe.append("Failed to load resource: the server responded with a status of 409 (Conflict)")
                elif response.status in (404, 503) and response.url in (
                        served.address + "/api/continuity/reveal", served.address + "/api/continuity/confirm"):
                    posted = request.post_data_json
                    delivery = posted["delivery"]
                    with served.nm.accounts._database.reading() as db:
                        row = db.execute("SELECT consumed,revealed FROM private_issue WHERE id=?", (delivery,)).fetchone()
                    if row is None:
                        with served.nm.accounts.private.lock:
                            grant = served.nm.accounts.private.metadata.get(delivery)
                            if grant: row = (grant.consumed, grant.revealed)
                    denied = response.json() in ({"told": told("store.busy")}, {"told": told("access.not_yours")})
                    stale = response.url.endswith("/reveal") and row is not None and tuple(row) == (1, 0)
                    if (stale or retired(posted["document"])) and denied and not response.headers.get("x-nm-delivery"):
                        safe.append(f"Failed to load resource: the server responded with a status of {response.status} ({'Not Found' if response.status == 404 else 'Service Unavailable'})")
                elif response.status == 423 and response.url.startswith(served.address + "/api/"):
                    document = request.headers.get("x-nm-document")
                    if (response.json() == {"told": "Private work is waiting for current authority. Return to the earlier view and retry after clearance."}
                            and response.headers.get("x-nm-private-hold") == "authority"
                            and "x-nm-delivery" not in response.headers and re.fullmatch(r"[0-9a-f]{64}", document or "")):
                        # The refusal can arrive before its retiring view's
                        # authenticated receipt is committed. Keep the exact
                        # document for proof at the later console check.
                        waiting_retirements.append(document)
                elif response.status == 503 and response.url == served.address + "/api/view" and request.method == "POST":
                    # The startup view may commit during an intentional
                    # profile/owner switch. Only its exact retained command
                    # and a neutral retry-same result account for the refusal.
                    given = request.post_data_json
                    body = response.json()
                    clear = body.get("clear")
                    told_words = ("NM could not confirm the result. Reopen the page and check your saved work before sending again." if clear
                                  else "NM could not confirm the result. Retry the same operation.")
                    with served.nm.kept._database.reading() as db:
                        row = db.execute("SELECT matter,operation FROM browser_view WHERE browser=?", (request.headers.get("x-nm-page"),)).fetchone()
                    if (row is not None and tuple(row) == (given["matter"], given["operation"]) and given["version"] == 3
                            and body == {"told": told_words, "retry": "same", "clear": clear}
                            and type(clear) is bool and not response.headers.get("x-nm-delivery")):
                        safe.append("Failed to load resource: the server responded with a status of 503 (Service Unavailable)")
            except Error:
                # The resource went away before the receipt could be examined.
                # Leave any resulting console error unaccounted.
                pass
        def drain_discards():
            locked = "Failed to load resource: the server responded with a status of 423 (Locked)"
            for document in waiting_retirements[:]:
                if locked in said and retired(document):
                    said.remove(locked)
                    waiting_retirements.remove(document)
            for message in safe[:]:
                if message in said:
                    said.remove(message)
                    safe.remove(message)

        page.on("requestfinished", finished)
        opened.append((context, page, served.address, said, asked, drain_discards, finished, refused))
        page.goto(served.address + at)
        if code:
            page.get_by_role("link", name="Continue with Google").click()
            page.get_by_role("link", name=code.replace("-", ".") + "@example.com").click()
            register_if_new(page)
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
        return page
    arrive.said = lambda page: next(said for _, one, _, said, _, _, _, _ in opened if one is page)

    def clear_discards(page):
        _, _, _, _, _, drain_discards, _, _ = next(one for one in opened if one[1] is page)
        drain_discards()
    arrive.clear_discards = clear_discards

    def check(page):
        before = len(arrive.said(page))
        fits_and_is_accessible(page)
        page.wait_for_timeout(50)
        # The checker tries styles of its own, and the page's content policy refuses them: that is the checker's, not the page's.
        del arrive.said(page)[before:]
    arrive.check = check
    yield arrive
    for context, page, address, said, asked, drain_discards, finished, refused in opened:
        page.remove_listener("requestfinished", finished)
        assert all(one.startswith(address) for one in asked)
        drain_discards()
        assert said == [], refused
        context.close()


def fits_and_is_accessible(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "nothing is wider than the screen"
    found = Axe().run(page, options={"runOnly": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"], "resultTypes": ["violations"]})
    assert found.violations_count == 0, found.generate_report()


def write(page, words):
    page.get_by_label("Write to NM").fill(words)
    page.get_by_role("button", name="Send").click()


def checked_reply_or_reopen(page, nm, reply, expected, messages):
    """Accept one normal reread only after proving the original work already finished."""
    try:
        expect(reply).to_have_text(expected, timeout=20_000)
        return
    except AssertionError:
        assert not page.locator(".nms .reply").first.is_visible(), "A visible incorrect reply is not a recovery case"
        with nm.nm.kept._database.reading() as db:
            matters = db.execute("SELECT id FROM matter WHERE state<>'deleted'").fetchall()
            assert len(matters) == 1
            matter = matters[0]["id"]
            entries = db.execute("SELECT number,whose FROM entry WHERE matter=? ORDER BY number", (matter,)).fetchall()
        assert [tuple(one) for one in entries] == [
            (number, "message") for number in range(1, len(messages) + 1)
        ] + [(len(messages) + 1, "reply")]
        page.get_by_role("link", name="+ New matter").click()
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible(timeout=20_000)
        choose_matter(page, page.locator("#matters a[href='#" + matter + "']"))
        expect(page.locator(".yours .words")).to_have_text(messages, timeout=20_000)
        expect(reply).to_have_text(expected, timeout=20_000)
        with nm.nm.kept._database.reading() as db:
            assert db.execute("SELECT count(*) FROM entry WHERE matter=?", (matter,)).fetchone()[0] == len(messages) + 1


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
    document = browser_private_headers(page)["x-nm-document"]
    cookies = {item["name"]: item["value"] for item in page.context.cookies()}
    member = nm.nm.accounts.private.member(cookies["__Host-nm-private"], document, cookies["__Host-nm"])
    page_value = nm.nm.accounts.page_value(cookies["__Host-nm"])
    denied = []

    def after_revoke(request):
        response = request.response()
        if response.status in (401, 503):
            headers = request.all_headers()
            sent = SimpleCookie(headers.get("cookie", "")).get("__Host-nm")
            denied.append({"status": response.status, "method": request.method, "url": response.url,
                           "document": headers.get("x-nm-document"), "page": headers.get("x-nm-page"),
                           "old_session": sent is not None and sent.value == cookies["__Host-nm"],
                           "command": request.post_data_json, "body": response.json(),
                           "delivery": "x-nm-delivery" in response.headers})

    page.on("requestfinished", after_revoke)
    page.get_by_role("button", name="Settings").click()
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    assert nm.nm.accounts.who(cookies["__Host-nm"]) is None
    with nm.nm.accounts._database.reading() as db:
        row = db.execute("SELECT context,generation FROM private_retirement WHERE document=?", (member.document,)).fetchone()
    assert row is not None and tuple(row) == (member.context, member.generation)
    receipt = nm.nm.positions.replay(f"retire/{member.context}/{member.generation}/{member.document}")
    assert receipt is not None and receipt.payload == {"state": "retired", "document": member.document, "generation": member.generation}
    page.wait_for_timeout(100)
    page.remove_listener("requestfinished", after_revoke)
    for refusal in denied:
        assert refusal["document"] == document and refusal["old_session"] and not refusal["delivery"]
        if refusal["method"] == "POST":
            assert refusal["url"] == nm.address + "/api/view" and refusal["page"] == page_value
            given = refusal["command"]
            assert set(given) == {"version", "matter", "previous", "operation"}
            assert given["version"] == 3 and given["matter"] == "new" and identifiers.is_identifier(given["operation"], "request")
            assert given["previous"] is None or re.fullmatch(r"[0-9a-f]{64}", given["previous"])
        else:
            assert refusal["method"] == "GET" and refusal["url"] == nm.address + "/api/view?position=1"
        if refusal["status"] == 401:
            assert refusal["body"] == {"told": told("access.not_signed_in")}
        else:
            assert refusal["status"] == 503 and refusal["method"] == "POST"
            assert refusal["body"] == {"told": "NM could not confirm the result. Reopen the page and check your saved work before sending again.",
                                       "retry": "same", "clear": True}
    for status, message in ((401, "Unauthorized"), (503, "Service Unavailable")):
        console = f"Failed to load resource: the server responded with a status of {status} ({message})"
        found = sum(one["status"] == status for one in denied)
        assert person.said(page).count(console) == found
        for _ in range(found):
            person.said(page).remove(console)


def test_a_message_its_progress_and_its_reply(served, person):
    """What the owner sees of S3."""
    answer_now = threading.Event()

    def script(_):
        assert answer_now.wait(20)
        return hand_in("Yes, until 4 May 2027.\n\nThree years run from the refusal.", name="Kondapur tenancy")
    page = person(served(script))
    write(page, "Can my client still sue?\n\nThe notice was refused on 4 May 2024.")
    expect(page.get_by_role("heading", level=1)).to_have_text(re.compile(r"^Matter .*"))
    expect(page.locator(".yours .words")).to_have_text(["Can my client still sue?", "The notice was refused on 4 May 2024."])
    expect(page.locator("#doing")).to_have_text("Reading what you wrote")
    show_recent(page)
    expect(page.locator("#matters .mark-of-work")).to_have_text("NM at work")
    assert page.evaluate("""() => { const of = (one) => document.querySelector(one).getBoundingClientRect();
        return of("#matters .mark-of-work").right <= of("#matters a").right }"""), "the neutral name leaves room for the mark"
    hide_recent(page)
    expect(page.get_by_label("Write to NM")).to_have_value("")
    person.check(page)
    answer_now.set()
    expect(page.locator(".nms .reply p")).to_have_text(["Yes, until 4 May 2027.", "Three years run from the refusal."])
    expect(page.get_by_role("heading", level=1)).to_have_text(re.compile(r"^Matter .*"))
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


def test_when_the_sign_in_ends_private_draft_clears_and_saved_work_returns_once(served, person):
    nm = served(working=False)
    page = person(nm)
    outsider = person(nm, "second-advocate")
    saved = "An invented matter saved before the sign-in expired."
    draft = "A long unsent account of the matter"
    fresh = "A fresh message after signing in again."
    unrelated = "An unrelated account's invented matter."
    write(page, saved)
    expect(page.locator(".yours .words")).to_have_text([saved])
    saved_address = page.url
    write(outsider, unrelated)
    expect(outsider.locator(".yours .words")).to_have_text([unrelated])
    page.get_by_label("Write to NM").fill(draft)
    expect(page.locator("#words")).to_have_value(draft)

    secret = next(cookie["value"] for cookie in page.context.cookies() if cookie["name"] == "__Host-nm")
    account = nm.nm.accounts.who(secret)
    assert account
    denied = []

    def expired(request):
        response = request.response()
        if response.status == 401:
            assert response.url.startswith(nm.address + "/api/")
            assert response.json() == {"told": told("access.not_signed_in")}
            assert "x-nm-delivery" not in response.headers
            denied.append(response.url)

    page.on("requestfinished", expired)
    person.clear_discards(page)
    assert person.said(page) == []
    with nm.nm.accounts._database.writing() as db:
        assert db.execute("DELETE FROM session WHERE secret_fingerprint=?", (nm.nm.accounts._mark(secret),)).rowcount == 1
    assert nm.nm.accounts.who(secret) is None
    dialog = page.locator("#again")
    if not dialog.is_visible():
        try:
            page.get_by_role("button", name="Send").click(timeout=1500)
        except TimeoutError:
            # Another current-view read may detect the expiry first.
            expect(dialog).to_be_visible()
    expect(dialog).to_be_visible()
    expect(page.locator("#again-note")).to_contain_text("This view has been cleared.")
    expect(page.locator("#work")).to_be_hidden()
    expect(page.locator("#words")).to_have_value("")
    expect(page.locator(".yours")).to_have_count(0)
    expect(page.locator("#matters li")).to_have_count(0)
    assert saved not in page.locator("body").inner_text() and draft not in page.locator("body").inner_text()
    assert page.title() == "Nyaymalaw"
    person.check(page)
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page.get_by_role("heading", name="Pretend sign-in")).to_be_visible()
    page.get_by_role("link", name="first.advocate@example.com").click()
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    page.goto(saved_address)
    expect(page.locator(".yours .words")).to_have_text([saved])
    expect(page.locator("#words")).to_have_value("")
    expect(page.locator("#again")).to_be_hidden()
    write(page, fresh)
    expect(page.locator(".yours .words")).to_have_text([saved, fresh])
    matter = saved_address.rsplit("#", 1)[1]
    with nm.nm.kept._database.reading() as db:
        assert db.execute("SELECT count(*) FROM entry WHERE matter=?", (matter,)).fetchone()[0] == 2
    expect(outsider.locator(".yours .words")).to_have_text([unrelated])
    expect(outsider.get_by_text(saved, exact=True)).to_have_count(0)
    expect(outsider.get_by_text(draft, exact=True)).to_have_count(0)
    page.wait_for_timeout(100)
    page.remove_listener("requestfinished", expired)
    person.clear_discards(page)
    assert denied and person.said(page) == ["Failed to load resource: the server responded with a status of 401 (Unauthorized)"] * len(denied)
    person.said(page).clear()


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
    expect(page.get_by_role("heading", level=1)).to_have_text(re.compile(r"^Matter .*"))
    expect(page.locator(".yours .words")).to_have_text([words])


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
    nm = served(in_order(asks(SEARCH), hand_in(LAID_OUT, name="Kondapur tenancy")))
    page = person(nm)
    write(page, "Can the notice go by email?")
    reply = page.locator(".nms .reply")
    checked_reply_or_reopen(page, nm, reply.get_by_role("heading", level=2), "Can the notice go by email?",
                            ["Can the notice go by email?"])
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
