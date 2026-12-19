"""S24 for the tests of other slices: a new person registers before reaching any matter. These helpers do it as that person would, in the
page or through the front door, with invented details, so a test about something else starts from an active account."""
from __future__ import annotations

from playwright.sync_api import expect

from nm.shared import identifiers

STATEMENTS = {"advocate": "I am enrolled as an advocate",
              "other": "I am not an advocate, and hold another legal qualification",
              "none": "I am not an advocate and hold no legal qualification"}


def register_if_new(page, name: str = "Asha Rao", declaration: str = "advocate", timeout: float = 15000) -> bool:
    """After a sign-in: a returning person reaches their work; a new one registers first, accepting each notice on its own."""
    page.wait_for_selector("#account:not([hidden]), #work:not([hidden])", timeout=timeout)
    if not page.locator("#account").is_visible():
        return False
    expect(page.get_by_role("heading", name="Register")).to_be_visible()
    page.get_by_label("Your name").fill(name)
    page.get_by_label(STATEMENTS[declaration]).check()
    for box in page.locator("#account-notice-list input[type=checkbox]").all():
        box.check()
    page.get_by_role("button", name="Register", exact=True).click()
    page.wait_for_selector("#work:not([hidden])", timeout=timeout)
    return True


def register_by_page(web, home: str, name: str = "Asha Rao", declaration: str = "advocate"):
    """The same, as the page asks it over HTTP: `web` is a signed-in test client. Gives the last answer."""
    me = web.get("/api/me").json()
    standing = me["account"]
    headers = {"origin": home, "x-nm-page": me["page_value"]}
    accepted = {notice["name"]: notice["revision"] for notice in standing["notices"] if not notice["accepted"]}
    if standing["state"] == "registering":
        return web.post("/api/registration/register", headers=headers, json={"operation": identifiers.new("request"), "fields": {
            "name": name, "declaration": declaration, "accepted": accepted, "expected": standing["revision"]}})
    answer = None
    if not standing["complete"]:
        answer = web.post("/api/registration/edit", headers=headers, json={"operation": identifiers.new("request"), "fields": {
            "name": name, "declaration": declaration, "expected": standing["revision"]}})
    if accepted:
        answer = web.post("/api/registration/accept", headers=headers, json={"operation": identifiers.new("request"),
                                                                            "fields": {"accepted": accepted}})
    return answer


def register(accounts, secret: str, name: str = "Asha Rao", declaration: str = "advocate") -> dict:
    """The same, through the front door's own H51, for a test that works below the page."""
    account = accounts.who(secret)
    standing = accounts.registration.standing(account)
    if standing["state"] == "active" and not standing["needs"] and standing["complete"]:
        return standing
    accepted = {notice["name"]: notice["revision"] for notice in standing["notices"] if not notice["accepted"]}
    if standing["state"] == "active":
        if not standing["complete"]:
            accounts.registration.settle(account, operation=identifiers.new("request"), action="edit",
                                         fields={"name": name, "declaration": declaration, "expected": standing["revision"]})
        if accepted:
            accounts.registration.settle(account, operation=identifiers.new("request"), action="accept", fields={"accepted": accepted})
        return accounts.registration.standing(account)
    done = accounts.registration.settle(account, operation=identifiers.new("request"), action="register",
                                        fields={"name": name, "declaration": declaration, "accepted": accepted,
                                                "expected": standing["revision"]})
    return done["standing"]
