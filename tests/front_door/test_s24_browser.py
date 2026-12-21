"""S24 in a real browser: the browser pack's S24-A (M8) and S24-B (M3), on a computer's screen and a phone's. Invented people only; the
pretend provider stands in for Google and Microsoft. Screenshots go to NM_BROWSER_EVIDENCE_DIR when it is set."""
import re
from urllib.parse import parse_qs, urlsplit

import pytest
from tests.registered import browser_private_headers
from playwright.sync_api import expect

from nm.front_door.addresses import CHECK
from nm.front_door.registration import CAUTION
from nm.shared.failures import Failure
from standins.gateway import hand_in, in_order
from tests.front_door.test_in_a_browser import browser, person, checked_reply_or_reopen  # noqa: F401  (fixtures)
from tests.test_s2_invariants import _screenshot
from tests.recent_work import choose_matter

pytestmark = pytest.mark.browser

M8 = "I advise the candidate in February 2022. Prepare a narrow challenge to the board’s refusal and tell me what we should ask for first."
M3 = "I advise the designer as of 12 June 2024. We repaid everything. Can I tell the client that the case is over? Give the strongest contrary point."
NOTICE_TITLES = {"terms": "Terms of use", "privacy": "Privacy notice", "sharing": "Sharing with the AI model provider"}


def _size(page):
    return "phone" if page.viewport_size["width"] < 500 else "computer"


def _arrive(page, who="first.advocate@example.com", provider="Google"):
    page.get_by_role("link", name=f"Continue with {provider}").click()
    page.get_by_role("link", name=who).click()
    expect(page.get_by_role("heading", name="Register")).to_be_visible()


def _refused_on_purpose(person, page, before, line="Failed to load resource: the server responded with a status of 403 (Forbidden)"):
    """A request this test refused or broke on purpose logs that. Only that one expected line is taken away."""
    page.wait_for_timeout(100)
    said = person.said(page)
    assert said[before:] == [line]
    del said[before:]


def _box(page, name):
    return page.get_by_label(re.compile(f"I accept the {re.escape(NOTICE_TITLES[name])}"))


def test_s24_a_m8_the_candidate_s_advocate_registers_accepting_each_notice_on_its_own(served, person):
    nm = served(working=False)
    page = person(nm, code=None)
    _arrive(page)
    size = _size(page)
    # Before registering: what this way in means, the three notices each with its own revision, date, link and box, and no enrolment field.
    expect(page.locator("#account-separate")).to_contain_text("This way of signing in has its own account")
    for name, title in NOTICE_TITLES.items():
        expect(page.get_by_role("link", name=title)).to_have_attribute("href", f"/legal/notices/{name}/1")
        expect(_box(page, name)).not_to_be_checked()
    expect(page.locator("#account-notice-list")).to_contain_text("revision 1, published")
    assert page.get_by_label(re.compile("enrol", re.I)).count() == 1, "only the statement mentions enrolment; nothing asks for a number"
    assert page.locator("#account input").count() == 1 + 3 + 1 + 3, "name, three statements, qualification, three notices"
    person.check(page)
    _screenshot(page, f"S24-A-{size}-1-register")
    page.get_by_label("Your name").fill("Ira Deshmukh")
    page.get_by_label("I am enrolled as an advocate").check()
    expect(page.locator("#account-caution")).to_be_hidden()
    expect(page.locator("#account-qualification-field")).to_be_hidden()
    # One notice at a time: each press keeps the person registering until all three are accepted.
    _box(page, "terms").check()
    page.get_by_role("button", name="Register", exact=True).click()
    expect(page.locator("#account-told")).to_have_text(
        "You have not accepted: Privacy notice, Sharing with the AI model provider. NM can be used once each notice is accepted.")
    expect(page.locator("#work")).to_be_hidden()
    expect(page.locator("#account-told")).to_be_in_viewport()
    expect(page.get_by_label(re.compile("Accepted on"))).to_have_count(1)
    _screenshot(page, f"S24-A-{size}-2-one-accepted")
    _box(page, "privacy").check()
    page.get_by_role("button", name="Register", exact=True).click()
    expect(page.locator("#account-told")).to_have_text(
        "You have not accepted: Sharing with the AI model provider. NM can be used once each notice is accepted.")
    _box(page, "sharing").check()
    page.get_by_role("button", name="Register", exact=True).click()
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    expect(page.locator("#notice-changed")).to_be_hidden()
    _screenshot(page, f"S24-A-{size}-3-active")
    page.get_by_label("Write to NM").fill(M8)
    page.get_by_role("button", name="Send").click()
    expect(page.locator(".yours .words")).to_have_text([M8])
    page.get_by_role("button", name="Settings").click()
    page.get_by_role("button", name="Profile").click()
    expect(page.get_by_role("heading", name="Your profile")).to_be_visible()
    expect(page.get_by_label(re.compile("Accepted on"))).to_have_count(3)
    expect(page.get_by_label("Your name")).to_have_value("Ira Deshmukh")
    person.check(page)
    _screenshot(page, f"S24-A-{size}-4-profile")
    page.get_by_role("button", name="Back to your work").click()
    expect(page.locator(".yours .words")).to_have_text([M8])
    with nm.nm.accounts._database.reading() as db:
        assert [tuple(row) for row in db.execute("SELECT notice, revision FROM acceptance ORDER BY at")] == [
            ("terms", 1), ("privacy", 1), ("sharing", 1)]
        assert db.execute("SELECT count(*) FROM activation").fetchone()[0] == 1


@pytest.mark.parametrize("declined", list(NOTICE_TITLES))
def test_s24_b_m3_the_studio_user_who_declines_a_notice_reaches_no_work(served, person, declined):
    nm = served(working=False)
    page = person(nm, code=None)
    _arrive(page, "second.advocate@example.com", "Microsoft")
    size = _size(page)
    page.get_by_label("Your name").fill("Tara Joshi")
    page.get_by_label("I am not an advocate and hold no legal qualification").check()
    expect(page.locator("#account-caution")).to_have_text(CAUTION)
    for name in NOTICE_TITLES:
        if name != declined:
            _box(page, name).check()
    page.get_by_role("button", name="Register", exact=True).click()
    expect(page.locator("#account-told")).to_contain_text(f"You have not accepted: {NOTICE_TITLES[declined]}.")
    expect(page.locator("#account-told")).to_be_in_viewport()
    expect(page.locator("#work")).to_be_hidden()
    expect(page.locator("#places")).to_be_hidden()
    _screenshot(page, f"S24-B-{size}-decline-{declined}")
    # Refreshing reloads what was saved: the name, the statement and the two accepted notices.
    page.reload()
    expect(page.get_by_role("heading", name="Register")).to_be_visible()
    expect(page.get_by_label("Your name")).to_have_value("Tara Joshi")
    expect(page.get_by_label("I am not an advocate and hold no legal qualification")).to_be_checked()
    expect(page.get_by_label(re.compile("Accepted on"))).to_have_count(2)
    expect(_box(page, declined)).not_to_be_checked()
    before = len(person.said(page))
    assert page.evaluate("headers => fetch('/api/matters', {headers}).then(r => r.status)", browser_private_headers(page)) == 403
    _refused_on_purpose(person, page, before)
    person.check(page)
    # The registration form's own Sign out: the workspace header, with its Settings menu, is hidden until registration is complete.
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    with nm.nm.accounts._database.reading() as db:
        assert db.execute("SELECT count(*) FROM activation").fetchone()[0] == 0


def test_s24_b_m3_a_notice_changed_while_paused_holds_continuing_until_accepted_and_an_old_callback_cannot_bypass_it(served, person, browser):
    nm = served(in_order(Failure("gateway.provider_temporary"), hand_in("Invented reply after continuing.")))
    page = person(nm, code=None)
    page.get_by_role("link", name="Continue with Microsoft").click()
    old_callback = page.get_by_role("link", name="second.advocate@example.com").get_attribute("href")
    old_cookie = [one for one in page.context.cookies() if one["name"] == CHECK]
    assert len(old_cookie) == 1
    page.get_by_role("link", name="second.advocate@example.com").click()
    size = _size(page)
    page.get_by_label("Your name").fill("Tara Joshi")
    page.get_by_label("I am not an advocate and hold no legal qualification").check()
    for name in NOTICE_TITLES:
        _box(page, name).check()
    page.get_by_role("button", name="Register", exact=True).click()
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    page.get_by_label("Write to NM").fill(M3)
    page.get_by_role("button", name="Send").click()
    paused = "NM has paused. The AI service is busy. Everything you wrote is saved."
    try:
        expect(page.locator("#doing")).to_have_text(paused, timeout=20_000)
    except AssertionError:
        assert not page.locator(".nms .reply").first.is_visible()
        expect(page.locator("#allowance-values")).to_contain_text("Allowance could not be confirmed")
        with nm.nm.kept._database.reading() as db:
            turns = db.execute("SELECT matter,state,code FROM turn").fetchall()
            assert len(turns) == 1 and tuple(turns[0])[1:] == ("paused", "gateway.provider_temporary")
            matter = turns[0]["matter"]
            entries = db.execute("SELECT number,whose FROM entry WHERE matter=?", (matter,)).fetchall()
        assert [tuple(one) for one in entries] == [(1, "message")]
        page.get_by_role("link", name="+ New matter").click()
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible(timeout=20_000)
        choose_matter(page, page.locator("#matters a[href='#" + matter + "']"))
        expect(page.locator(".yours .words")).to_have_text([M3], timeout=20_000)
        expect(page.locator("#doing")).to_have_text(paused, timeout=20_000)
    nm.nm.accounts.registration.publish("privacy", "Invented change: how long papers are kept.",
                                       "Revised practice privacy notice. Invented papers are now kept in a disposable test store.")
    page.reload()
    expect(page.locator("#notice-changed")).to_contain_text("Privacy notice has changed or not yet been accepted")
    expect(page.locator(".yours .words")).to_have_text([M3]), "reading stays open"
    expect(page.get_by_role("button", name="Send")).to_be_disabled()
    _screenshot(page, f"S24-B-{size}-changed-while-paused")
    # The page's own buttons are held; asking directly is refused too, with nothing taken in.
    before = len(person.said(page))
    told = page.evaluate("""async headers => {
        const me = await (await fetch('/api/me', {headers})).json();
        const r = await fetch('/api/messages', {method: 'POST', headers: {...headers, 'content-type': 'application/json', 'x-nm-page': me.page_value},
                                                body: JSON.stringify({version: 3})});
        return [r.status, (await r.json()).told];
    }""", browser_private_headers(page))
    assert told[0] == 403 and told[1].startswith("Finish registering, or accept the changed notice")
    _refused_on_purpose(person, page, before)
    # An old callback from before the change opens nothing, even with the browser's own check cookie for it put back.
    other = browser.new_context(viewport=page.viewport_size)
    assert old_cookie[0]["value"] == "microsoft." + parse_qs(urlsplit(old_callback).query)["check"][0]
    other.add_cookies(old_cookie)
    stale = other.new_page()
    stale.goto(nm.address + old_callback)
    expect(stale.get_by_role("alert")).to_have_text("Signing in did not finish. Please try again.")
    other.close()
    # A fresh sign-in is the same account: the notice still waits for this person's acceptance.
    page.get_by_role("button", name="Review and accept").click()
    expect(page.get_by_role("heading", name="Your profile")).to_be_visible()
    expect(page.locator("#account-notice-list")).to_contain_text("What changed: Invented change: how long papers are kept.")
    with page.expect_popup() as opened:
        page.get_by_role("link", name="Privacy notice").click()
    current_notice = opened.value
    expect(current_notice.locator("body")).to_contain_text("Revised practice privacy notice")
    expect(current_notice.locator("body")).to_contain_text("Revision 2")
    current_notice.close()
    page.locator("#account-notice-list summary").click()
    with page.expect_popup() as opened:
        page.get_by_role("link", name=re.compile("Revision 1, published")).click()
    previous_notice = opened.value
    expect(previous_notice.locator("body")).to_contain_text("What NM keeps about you")
    expect(previous_notice.locator("body")).to_contain_text("Revision 1")
    previous_notice.close()
    expect(page.get_by_label(re.compile("Accepted on"))).to_have_count(2)
    person.check(page)
    _screenshot(page, f"S24-B-{size}-accept-current")
    _box(page, "privacy").check()
    page.get_by_role("button", name="Accept the notices ticked").click()
    expect(page.get_by_label(re.compile("Accepted on"))).to_have_count(3)
    page.get_by_role("button", name="Back to your work").click()
    expect(page.locator("#notice-changed")).to_be_hidden()
    page.get_by_label("Write to NM").fill("Please go on.")
    page.get_by_role("button", name="Send").click()
    checked_reply_or_reopen(page, nm, page.locator(".nms .reply p"), ["Invented reply after continuing."],
                            [M3, "Please go on."])
    _screenshot(page, f"S24-B-{size}-continued")


def test_s24_u_the_form_works_from_the_keyboard_alone(served, person):
    nm = served(working=False)
    page = person(nm, code=None)
    _arrive(page)
    page.get_by_label("Your name").focus()
    page.keyboard.type("Ira Deshmukh")
    page.keyboard.press("Tab")
    page.keyboard.press("Space")
    expect(page.get_by_label("I am enrolled as an advocate")).to_be_checked()
    for name in NOTICE_TITLES:
        _box(page, name).focus()
        page.keyboard.press("Space")
    page.get_by_role("button", name="Register", exact=True).focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()


def test_s24_u_a_lost_reply_is_retried_under_the_same_operation(served, person):
    nm = served(working=False)
    page = person(nm, code=None)
    _arrive(page)
    sent = []

    def lose_the_first_reply(route):
        sent.append(route.request.post_data_json["operation"])
        if len(sent) == 1:
            route.fetch()
            route.abort()
        else:
            route.continue_()
    page.route("**/api/registration/register", lose_the_first_reply)
    before = len(person.said(page))
    page.get_by_label("Your name").fill("Ira Deshmukh")
    page.get_by_label("I am enrolled as an advocate").check()
    for name in NOTICE_TITLES:
        _box(page, name).check()
    page.get_by_role("button", name="Register", exact=True).click()
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    assert len(sent) == 2 and sent[0] == sent[1], "the retry reused the operation"
    _refused_on_purpose(person, page, before, "Failed to load resource: net::ERR_FAILED")
    with nm.nm.accounts._database.reading() as db:
        assert db.execute("SELECT count(*) FROM activation").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM acceptance").fetchone()[0] == 3
