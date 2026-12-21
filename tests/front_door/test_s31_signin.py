"""S31 · T-34 / FR-34 in one browser journey: Google, Microsoft and email+password, each with two visible tabs; one
device revoked while its live stream is open (the other device keeps working); stale callbacks and a stale password form
refused on all three methods; local state lost while the earlier screen is still visible, then ordinary re-entry; the
idle and longest session limits; and verifier-only password storage.

Provider stand-ins and invented identities only. Physical devices and real providers stay pending (P-DEVICE, P-IDENTITY).
"""
from __future__ import annotations

from datetime import timedelta

import pytest
from playwright.sync_api import expect

from nm.front_door import accounts as account_rules
from nm.shared import clock, locking
from tests.front_door.test_in_a_browser import browser  # noqa: F401 (fixture)
from tests.registered import observe_private_document, register_if_new
from tests.test_s2_invariants import _screenshot

OLD, NEW = "riverfoot42", "saffron88"
EMAIL = "invented.t34@example.test"


class Device:
    """One browser profile (a device) with its own cookies; tabs share them."""

    def __init__(self, browser, address, width, height):
        self.address, self.asked, self.errors = address, [], []
        self.context = browser.new_context(viewport={"width": width, "height": height})
        self.context.on("request", lambda one: self.asked.append(one.url))
        self.context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(address + "/") else route.abort())

    def tab(self, where="/app"):
        page = self.context.new_page()
        observe_private_document(page)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.goto(self.address + where)
        return page

    def session(self):
        return next((one["value"] for one in self.context.cookies() if one["name"] == "__Host-nm"), None)


def _provider(page, method, who):
    page.get_by_role("link", name=f"Continue with {method}").click()
    page.get_by_role("link", name=who).click()
    register_if_new(page)
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()


def _create_password_account(page):
    page.get_by_role("link", name="Sign in", exact=True).click()
    page.get_by_role("button", name="Create an account").click()
    page.get_by_label("Email address").fill(EMAIL)
    page.get_by_label("New password").fill(OLD)
    page.get_by_label("Confirm password").fill(OLD)
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_role("status")).to_contain_text("Your account is ready")


def _password_sign_in(page, password, *, works=True):
    page.get_by_label("Email address").fill(EMAIL)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in", exact=True).click()
    if works:
        register_if_new(page)
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()


def _send(page, words):
    page.get_by_label("Write to NM").fill(words)
    page.get_by_role("button", name="Send").click()
    expect(page.locator(".yours .words").last).to_have_text(words, timeout=15000)
    return page.url.partition("#")[2]


def _entries(nm, matter):
    with nm.nm.kept._database.reading() as db:
        return db.execute("SELECT count(*) FROM entry WHERE matter=?", (matter,)).fetchone()[0]


def _signed_out(page, private):
    again = page.locator("#again:visible")
    sign_in = page.get_by_role("heading", name="Sign in", exact=True)
    expect(again.or_(sign_in)).to_be_visible(timeout=25000)
    if again.is_visible():
        expect(page.locator("#work")).to_be_hidden()
        expect(page.locator(".yours .words")).to_have_count(0)
        expect(page.get_by_label("Write to NM")).to_have_value("")
        expect(page.locator("body")).not_to_contain_text(private)
        page.reload()
    expect(sign_in).to_be_visible(timeout=20000)
    expect(page.locator("body")).not_to_contain_text(private)


def _handover(device, first, matter, private, sign_in):
    second = device.tab(f"/app#{matter}")
    expect(second.locator("#starting-status")).to_contain_text("already open in another tab")
    expect(second.locator(".yours .words")).to_have_count(0)
    expect(second.locator("body")).not_to_contain_text(private)
    expect(first.locator(".yours .words")).to_have_text([private])
    # The accepted design permits one private tab at a time. The ordinary
    # sign-out retires its authority, after which a second tab can sign in.
    first.get_by_role("button", name="Settings").click()
    first.get_by_role("button", name="Sign out").click()
    _signed_out(first, private)
    second.wait_for_function('async () => !(await navigator.locks.query()).held.some(one => one.name === "nm-private-document")')
    second.get_by_role("link", name="Retry connection").click()
    expect(second.get_by_role("heading", name="Sign in")).to_be_visible()
    sign_in(second)
    second.goto(device.address + f"/app#{matter}")
    expect(second.locator(".yours .words")).to_have_text([private], timeout=15000)
    expect(first.locator("body")).not_to_contain_text(private)
    return second, first


def _every_row_text(accounts):
    found = []
    with accounts._database.reading() as db:
        tables = [row[0] for row in db.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'accounts' AND table_type = 'BASE TABLE'")]
        assert "password" in tables
        for table in tables:
            assert table.isidentifier()
            found.extend(str(row[0]) for row in db.execute(f'SELECT row_to_json(t)::text FROM accounts."{table}" t'))
        rows = db.execute("SELECT account, credential FROM accounts.password").fetchall()
        assert len(rows) == 1
        row = rows[0]
        verifier = accounts._key.unlock(row["credential"], f"accounts/{row['account']}/password")
        assert verifier.startswith("$argon2id$")
        locking.verify_password(NEW.encode(), verifier)
    return "\n".join(found)


def _verify_account_store(accounts, capfd):
    stored = _every_row_text(accounts)
    out, err = capfd.readouterr()
    for secret in (OLD, NEW):
        assert secret not in stored and secret not in out + err
        assert secret.encode().hex() not in stored
    assert "T34-GOOGLE" not in out + err and "T34-PASSWORD" not in out + err


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)], ids=["computer", "phone"])
def test_s31_t34_three_methods_two_tabs_revoke_stale_state_loss_limits_and_verifier(served, browser, width, height, capfd):
    nm = served(working=False, password_only=True)
    devices = []

    def device():
        one = Device(browser, nm.address, width, height)
        devices.append(one)
        return one

    # Three methods, each with two visible tabs on one device.
    google = device()
    g1 = google.tab()
    _provider(g1, "Google", "first.advocate@example.com")
    google_note = "T34-GOOGLE private note about a boundary wall."
    g_matter = _send(g1, google_note)
    g1, g2 = _handover(google, g1, g_matter, google_note,
                       lambda page: _provider(page, "Google", "first.advocate@example.com"))

    microsoft = device()
    m1 = microsoft.tab()
    _provider(m1, "Microsoft", "second.advocate@example.com")
    microsoft_note = "T34-MICROSOFT private note about a lease."
    m_matter = _send(m1, microsoft_note)
    m1, m2 = _handover(microsoft, m1, m_matter, microsoft_note,
                       lambda page: _provider(page, "Microsoft", "second.advocate@example.com"))
    expect(m1.locator("body")).not_to_contain_text("T34-GOOGLE")

    password = device()
    p1 = password.tab("/")
    _create_password_account(p1)
    _password_sign_in(p1, OLD)
    password_note = "T34-PASSWORD private note about a cheque."
    p_matter = _send(p1, password_note)
    p1, p2 = _handover(password, p1, p_matter, password_note,
                       lambda page: _password_sign_in(page, OLD))
    _screenshot(p1, f"S31-T34-two-tabs-{width}")

    # Revoke one device while its stream is open; the other device stays usable.
    other = device()
    o1 = other.tab()
    _provider(o1, "Google", "first.advocate@example.com")
    o1.goto(nm.address + f"/app#{g_matter}")
    expect(o1.locator(".yours .words")).to_have_count(1, timeout=15000)
    revoked_session, permitted_session = other.session(), google.session()
    assert nm.nm.accounts.who(revoked_session) and nm.nm.accounts.who(permitted_session)
    g1.get_by_role("button", name="Settings").click()
    g1.get_by_role("button", name="Profile").click()
    expect(g1.get_by_role("heading", name="Signed-in sessions")).to_be_visible()
    revoke = g1.get_by_role("button", name="Revoke other session")
    expect(revoke).to_have_count(1)
    revoke.click()
    g1.get_by_role("button", name="Revoke this session").click()
    expect(g1.locator("#account-security [role=status]")).to_contain_text("Change saved.")
    _signed_out(o1, "T34-GOOGLE")
    assert nm.nm.accounts.who(revoked_session) is None
    assert nm.nm.accounts.who(permitted_session)
    g1.get_by_role("button", name="Back to your work").click()
    before = _entries(nm, g_matter)
    g1.goto(nm.address + f"/app#{g_matter}")
    _send(g1, "T34-GOOGLE still works on the permitted device.")
    assert _entries(nm, g_matter) == before + 1

    # Stale provider callbacks (Google and Microsoft) cannot finish or switch identity.
    for method, stale_who, live_method, live_who in (("Google", "first.advocate@example.com", "Microsoft", "second.advocate@example.com"),
                                                     ("Microsoft", "second.advocate@example.com", "Google", "first.advocate@example.com")):
        mixed = device()
        stale = mixed.tab()
        stale.get_by_role("link", name=f"Continue with {method}").click()
        expect(stale.get_by_role("link", name=stale_who)).to_be_visible()
        live = mixed.tab()
        _provider(live, live_method, live_who)
        signed = mixed.session()
        assert nm.nm.accounts.who(signed)
        with stale.expect_response(lambda response: "/sign-in/return?" in response.url) as refusal:
            stale.get_by_role("link", name=stale_who).click()
        assert refusal.value.status == 303
        assert refusal.value.headers["location"] == "/app?sign-in=did-not-finish"
        # The live view still owns this browser's private tab. The stale
        # callback's failure cannot open a second view merely to show its alert.
        expect(stale.locator("#starting-status")).to_contain_text("already open in another tab")
        expect(stale.locator(".yours .words")).to_have_count(0)
        assert mixed.session() == signed
        live.reload()
        expect(live.get_by_role("heading", name="Start a matter")).to_be_visible()

    # A stale password form (old password, filled before a change made in another tab) is refused; the new one works.
    stale_form = device().tab("/")
    stale_form.get_by_role("link", name="Sign in", exact=True).click()
    stale_form.get_by_label("Email address").fill(EMAIL)
    stale_form.get_by_label("Password", exact=True).fill(OLD)
    p1.get_by_role("button", name="Settings").click()
    p1.get_by_role("button", name="Profile").click()
    p1.get_by_role("button", name="Change password").click()
    p1.get_by_label("New password", exact=True).fill(NEW)
    p1.get_by_label("Repeat new password").fill(NEW)
    p1.get_by_label("Current password").fill(OLD)
    p1.get_by_role("button", name="Confirm change").click()
    expect(p1.locator("#account-security [role=status]")).to_contain_text("Change saved.")
    stale_form.get_by_role("button", name="Sign in", exact=True).click()
    expect(stale_form.get_by_role("alert")).to_contain_text("The email address or password is incorrect.")
    expect(stale_form.get_by_role("heading", name="Start a matter")).to_have_count(0)
    expect(stale_form.locator("body")).not_to_contain_text("T34-PASSWORD")
    _password_sign_in(stale_form, NEW)

    # Authentication state lost while the earlier screen stays visible:
    # retain independent private-document context for positive retirement.
    # Losing that continuity cookie as well must hold, not falsely clear.
    expect(m1.locator(".yours .words")).to_have_text(["T34-MICROSOFT private note about a lease."])
    continuity = next(one["value"] for one in microsoft.context.cookies() if one["name"] == "__Host-nm-private")
    microsoft.context.clear_cookies(name="__Host-nm")
    assert microsoft.session() is None
    assert any(one["name"] == "__Host-nm-private" and one["value"] == continuity for one in microsoft.context.cookies())
    before = _entries(nm, m_matter)
    m1.get_by_label("Write to NM").fill("T34-MICROSOFT after state loss.")
    m1.get_by_role("button", name="Send").click()
    _signed_out(m1, "T34-MICROSOFT private note")
    assert _entries(nm, m_matter) == before
    m2.reload()
    _signed_out(m2, "T34-MICROSOFT")
    _provider(m2, "Microsoft", "second.advocate@example.com")
    m2.goto(nm.address + f"/app#{m_matter}")
    expect(m2.locator(".yours .words")).to_have_text(["T34-MICROSOFT private note about a lease."], timeout=15000)
    _screenshot(m2, f"S31-T34-reentry-{width}")

    # Idle beyond the longest gap ends a session. Absolute lifetime is checked
    # with a fresh credential below, isolated from live browser requests.
    # A password change ends the original session. Use the fresh permitted
    # password session rather than mistaking a revoked one for an idle timeout.
    idle = next((one["value"] for one in stale_form.context.cookies() if one["name"] == "__Host-nm"), None)
    assert nm.nm.accounts.who(idle)
    with clock.set_to(clock.now() + account_rules.LONGEST_WITHOUT_USE + timedelta(seconds=5)):
        assert nm.nm.accounts.who(idle) is None
        stale_form.reload()
        _signed_out(stale_form, "T34-PASSWORD")
    for one in devices:
        assert not one.errors, one.errors
        assert all(url.startswith(nm.address + "/") for url in one.asked)
        one.context.close()

    # Check the actual enrolled and changed password in PostgreSQL and the run's output.
    _verify_account_store(nm.nm.accounts, capfd)


def test_s31_t34_absolute_session_limit_and_verifier(whole, capfd):
    # The clock is shared across the process. Use a fresh real session without any
    # active browser streams that could expire it during another time simulation.
    nm = whole("http://127.0.0.1:9999", working=False, password_only=True)
    access = nm.accounts.email_access()
    access.register(EMAIL, NEW, NEW, "t34-isolated")
    used = access.sign_in(EMAIL, NEW, "", "t34-isolated", "browser").session
    assert nm.accounts.who(used)
    start = clock.now()
    step = account_rules.LONGEST_WITHOUT_USE - timedelta(minutes=5)
    moment = start
    while moment + step < start + account_rules.LONGEST_SESSION:
        moment += step
        with clock.set_to(moment):
            assert nm.accounts.who(used), moment - start
    with clock.set_to(start + account_rules.LONGEST_SESSION + timedelta(minutes=1)):
        assert nm.accounts.who(used) is None
    _verify_account_store(nm.accounts, capfd)
