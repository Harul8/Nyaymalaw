"""S24 for the tests of other slices: a new person registers before reaching any matter. These helpers do it as that person would, in the
page or through the front door, with invented details, so a test about something else starts from an active account."""
from __future__ import annotations

import inspect
import secrets
from collections import Counter
from contextlib import closing

from playwright.sync_api import expect

from nm import installation
from nm.front_door.private_access import PrivateAccess
from nm.shared import identifiers, locking


def observe_private_document(page):
    """Capture the actual volatile binding only for explicit adverse HTTP probes."""
    page._nm_document_headers = {}

    def observed(request):
        document = request.headers.get("x-nm-document")
        if document:
            page._nm_document_headers["x-nm-document"] = document

    page.on("request", observed)


def browser_private_headers(page):
    assert page._nm_document_headers
    return page._nm_document_headers.copy()


def register_private(web, home: str):
    """Synthetic HTTP unit boundary for clients that do not execute browser JS."""
    if not web.get("/api/continuity").json()["required"]:
        return
    document = web.headers.get("x-nm-document") or secrets.token_hex(32)
    result = web.post("/api/continuity/register", headers={"origin": home}, json={"document": document})
    assert result.status_code == 200, result.text
    if result.json()["signed_in"]:
        web.headers["x-nm-document"] = document
        web._nm_retirement = {"document": document, "generation": result.json()["generation"], "clearance": result.json()["clearance"]}


def retire_private(web, home: str):
    retirement = getattr(web, "_nm_retirement", None)
    if retirement:
        result = web.post("/api/continuity/retire", headers={"origin": home}, json=retirement)
        assert result.status_code == 200 and result.json()["retired"]
        web._nm_retirement = None
        web.headers.pop("x-nm-document", None)


def private_mode(web, home: str, mode: str):
    if "x-nm-document" in web.headers:
        result = web.post("/api/continuity/mode", headers={"origin": home},
                          json={"document": web.headers["x-nm-document"], "mode": mode})
        assert result.status_code == 200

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
    register_private(web, home)
    private_mode(web, home, "profile")
    me = web.get("/api/me").json()
    standing = me["account"]
    headers = {"origin": home, "x-nm-page": me["page_value"]}
    accepted = {notice["name"]: notice["revision"] for notice in standing["notices"] if not notice["accepted"]}
    if standing["state"] == "registering":
        answer = web.post("/api/registration/register", headers=headers, json={"operation": identifiers.new("request"), "fields": {
            "name": name, "declaration": declaration, "accepted": accepted, "expected": standing["revision"]}})
        private_mode(web, home, "workspace")
        return answer
    answer = None
    if not standing["complete"]:
        answer = web.post("/api/registration/edit", headers=headers, json={"operation": identifiers.new("request"), "fields": {
            "name": name, "declaration": declaration, "expected": standing["revision"]}})
    if accepted:
        answer = web.post("/api/registration/accept", headers=headers, json={"operation": identifiers.new("request"),
                                                                            "fields": {"accepted": accepted}})
    private_mode(web, home, "workspace")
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


class PrivateRegistrationEvidence:
    """Allow only a witnessed prior-view hold during the real browser transition."""

    def __init__(self, home, *pages, prior_controls=()):
        self.register = home + "/api/continuity/register"
        self.home = home
        self.registered = {}
        self.private_requests = set()
        self.seen = set()
        self.pending_transition = False
        self.prior_controls = frozenset(prior_controls)
        self.controls = []
        self.pending_controls = Counter()
        for index, page in enumerate(pages):
            page.on("request", lambda request, index=index: self.observe_request(index, request))
            page.on("response", lambda response, index=index: self.observe_response(index, response))

    def observe_request(self, index, request):
        document = request.headers.get("x-nm-document")
        if document and request.url.startswith(self.home + "/api/"):
            self.private_requests.add((index, document))
        if request.method == "POST" and request.url.startswith(self.home + "/api/continuity/"):
            action = request.url.removeprefix(self.home + "/api/continuity/")
            if action in self.prior_controls:
                # Continuity controls carry the document in the body, unlike
                # ordinary private reads. Keep actual browser observations.
                fields = request.post_data_json
                if isinstance(fields, dict) and isinstance(fields.get("document"), str):
                    self.controls.append((index, action, fields))

    def observe_response(self, index, response):
        if response.url == self.register and response.request.method == "POST" and response.status == 200:
            document = response.request.post_data_json["document"]
            self.registered.setdefault(index, set()).add(document)

    def recovered_transition(self, root):
        # The old document may abort its request while navigating, before
        # Playwright can observe a 423 or an empty SSE terminal body. Check
        # the actual browser-issued requests and the independent retirement
        # and successor positions, not a timing-dependent HTTP status.
        key = locking.find(root / installation.KEY)
        recovered = set()
        with closing(installation.open_rehearsal_positions(root)) as positions:
            for head in positions.heads("private-membership/"):
                history = positions.history(head.scope)
                for retired, successor in zip(history, history[1:]):
                    old, new = retired.payload, successor.payload
                    if (old["state"], new["state"], new["generation"]) != ("retired", "active", old["generation"] + 1):
                        continue
                    for index, documents in self.registered.items():
                        hashes = {key.fingerprint("private document", document): document for document in documents}
                        previous = hashes.get(old["document"])
                        if previous and new["document"] in hashes and (index, previous) in self.private_requests:
                            recovered.add((index, previous))
        controls = Counter("H62 " + action for index, action, fields in self.controls
                           if (index, fields["document"]) in recovered)
        return bool(recovered) and not (self.pending_controls - controls)

    def checked_log(self, log, db, table, root, *, defer_transition=False):
        source, first = inspect.getsourcelines(PrivateAccess.member)
        line = next(first + index for index, words in enumerate(source) if 'kind="PriorPrivateView"' in words)
        place = f"nm/front_door/private_access.py:{line} in member"
        control_steps = {"H62 " + action for action in self.prior_controls}
        allowed_steps = {"H62 register", "H65 issue"} | control_steps
        prior = [(event, step) for event, step, where in db.execute(f"""SELECT event,step,place FROM {table}
                WHERE edge='end' AND outcome='failed'
                AND code='store.busy' AND part='front door' AND error='Failure'""")
                if where == place and event not in self.seen]
        if self.prior_controls:
            assert all(step in allowed_steps for _, step in prior), prior
        rows = [(event, step) for event, step in prior if step in allowed_steps]
        expected = f"web server: FAILED store.busy (Failure at {place})"
        matched, rest = [], []
        for line in log.splitlines():
            portion = line.partition("  ")[2]
            if portion == expected:
                matched.append(portion)
            else:
                rest.append(line)
        assert len(matched) == len(rows), (log, prior)
        if self.prior_controls and rows:
            print("Reconciled prior-document failures:", dict(Counter(step for _, step in rows)))
        self.pending_controls.update(step for _, step in rows if step in control_steps)
        self.pending_transition = self.pending_transition or bool(matched)
        # During controlled source shutdown the old document is retired, but
        # the successor cannot register until the restored target starts.
        # Every matched failure still requires its exact durable event now.
        if self.pending_transition and not defer_transition:
            assert self.recovered_transition(root), "The prior private document's retirement and successor were not witnessed."
            self.pending_transition = False
            self.pending_controls.clear()
        self.seen.update(event for event, _ in rows)
        return "\n".join(rest)
