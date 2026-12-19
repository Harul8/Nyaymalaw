"""S31 · the seven v1 exclusions, each checked for absence while the permitted neighbouring path still works.

FR-49 outward translation, FR-52 sharing, FR-66 end-to-end secrecy promise, FR-74 online purchase, FR-75 permanent payment
ledger, FR-76 email codes, FR-77 SMS (5H register and tests T-49, T-52, T-66, T-74 to T-77; controls.md "Exercise all seven
exclusions"). Invented data only.
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from nm import web_page
from nm.shared import identifiers
from nm.shared.failures import Failure
from tests.front_door.test_signed_in import HOME, Person, advocate, another, nm  # noqa: F401 (fixtures)
from tests.test_s2_invariants import disk  # noqa: F401 (fixture)

EXCLUDED_ROUTE = re.compile(r"(checkout|purchase|buy|payment|pay\b|card|subscri|invoice|tax|gst|upi|plan\b|plans\b|price|"
                            r"sms|phone|mobile|otp|one-time|code\b|reset|forgot|verify|share|sharing|delegat|translat)", re.I)
# "card" alone is NM's name for an internal message contract (e.g. request.card), never a payment card.
EXCLUDED_COLUMN = re.compile(r"(payment|tax|gst|invoice_number|card_number|cardholder|card_last|upi|bank|phone|mobile|sms|otp|"
                             r"shared_with|delegate)", re.I)
OFFERS = re.compile(r"<(button|a|input|select|form|label)\b[^>]*>[^<]{0,120}", re.I)
PAGES = Path(web_page.__file__).resolve().parent / "files"


def _paths(app):
    return sorted({getattr(route, "path", "") for route in app.routes})


def test_s31_no_route_offers_an_excluded_surface(nm):
    """T-74, T-76, T-77, T-52, T-49: no checkout, priced plan, code, reset, phone, share or outward-translation route."""
    offending = [path for path in _paths(nm.app) if EXCLUDED_ROUTE.search(path)]
    assert offending == [], offending
    person = Person(nm)
    for action in ("reset", "forgot", "code", "confirm", "verify", "request-code"):
        answer = person.web.post(f"/api/email-access/{action}", json={"email": "invented.reader@example.test"},
                                 headers={"origin": HOME})
        assert answer.status_code == 404, (action, answer.status_code)


def test_s31_no_store_keeps_payment_tax_phone_or_sharing_fields(disk):
    """T-75, T-77, T-52 at rest: no permanent payment or tax ledger, no phone or SMS proof, no sharing grant in any table of a
    freshly made installation (accounts, matters, records)."""
    folder = disk[0]
    found, files = [], sorted(Path(folder).glob("*.db"))
    assert {file.name for file in files} >= {"accounts.db", "matters.db", "records.db"}
    for file in files:
        with closing(sqlite3.connect(f"file:{file.as_posix()}?mode=ro", uri=True)) as db:
            for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                for column in db.execute(f"PRAGMA table_info('{table}')"):
                    if EXCLUDED_COLUMN.search(table) or EXCLUDED_COLUMN.search(column[1]):
                        found.append((file.name, table, column[1]))
    assert found == [], found


def test_s31_t76_mail_enabled_cannot_issue_or_consume_a_code(whole):
    """T-76: with mail enabled, no confirmation or reset flow appears and nothing is sent, through the page or below it."""
    sent = []
    nm = whole(HOME, working=False, mail=sent.append)
    access = nm.accounts.email_access(send=sent.append)
    person = Person(nm)
    for action in ("reset", "forgot", "code", "confirm", "verify", "request-code"):
        assert person.web.post(f"/api/email-access/{action}", json={"email": "invented.reader@example.test"},
                               headers={"origin": HOME}).status_code == 404
    for purpose in ("join", "device", "reset"):
        with pytest.raises(Failure) as refused:
            access.request_code(purpose, "invented.reader@example.test", "127.0.0.1")
        assert refused.value.code == "access.not_yours"
        with pytest.raises(Failure) as refused:
            access.confirm(purpose, "invented.reader@example.test", "123456", "riverfoot42")
        assert refused.value.code == "access.not_yours"
    assert sent == []
    page = "\n".join(path.read_text(encoding="utf-8") for path in PAGES.rglob("*") if path.suffix in (".html", ".js"))
    # A caution not to type a code into a matter is a permitted statement; an input or control that takes one is not.
    assert not re.search(r"autocomplete=[\"']one-time-code|name=[\"'](code|otp)[\"']|id=[\"'](code|otp|reset)[\"']", page, re.I)
    controls = " ".join(match.group(0) for match in OFFERS.finditer(page)).lower()
    for words in ("forgot", "reset password", "reset your password", "send code", "resend", "enter the code"):
        assert words not in controls, words


def test_s31_t77_registration_and_continuation_need_no_phone(nm, advocate):
    """T-77: registration, the page's account fields and continuation carry no phone, SMS or mobile eligibility."""
    standing = advocate.me()["account"]
    assert standing["state"] == "active"
    assert not any(re.search(r"phone|mobile|sms", key, re.I) for key in standing)
    sent = advocate.send("ELM-30: invented continuation without any phone number.")
    assert sent.status_code == 200
    page = "\n".join(path.read_text(encoding="utf-8") for path in PAGES.rglob("*") if path.suffix in (".html", ".js"))
    assert not re.search(r"type=\"tel\"|mobile number|phone number|SMS", page, re.I)


def test_s31_t52_identifier_export_source_and_feedback_confer_no_access(nm, advocate, another):
    """T-52: knowing another account's matter, entry or export address grants nothing; the owner's own access still works."""
    theirs = advocate.send("BIRCH-58: invented private matter of the first advocate.").json()["matter"]
    page = {"origin": HOME, "x-nm-page": another.me()["page_value"]}
    attempts = [
        another.web.get(f"/api/matters/{theirs}"),
        another.web.get(f"/api/matters/{theirs}/progress"),
        another.web.get(f"/api/papers/{theirs}"),
        another.web.get(f"/api/matters/{theirs}/entries/1/sources/D1.1"),
        another.web.post(f"/api/matters/{theirs}/export", json={"entry": "M1", "format": "word", "operation": identifiers.new("request")},
                         headers=page),
        another.web.get(f"/api/matters/{theirs}/feedback/source"),
        another.web.post(f"/api/matters/{theirs}/feedback/preview", json={"operation": identifiers.new("request")}, headers=page),
        another.send("Share this with me.", theirs),
    ]
    for answer in attempts:
        assert answer.status_code in (403, 404), (answer.request.url, answer.status_code)
        assert "BIRCH" not in answer.text
    assert another.web.get("/api/matters").json()["matters"] == []
    assert advocate.read(theirs).status_code == 200


def test_s31_t66_public_pages_disclose_limits_and_promise_no_end_to_end_secrecy():
    """T-66: no promise of secrecy from all intermediaries; the accepted host exception and intermediaries are disclosed."""
    site = PAGES / "site"
    text = "\n".join(path.read_text(encoding="utf-8") for path in site.rglob("*.html"))
    lowered = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).lower()
    for promise in ("end-to-end encrypt", "end to end encrypt", "no one else can read", "nobody else can read",
                    "completely secret", "fully private from"):
        assert promise not in lowered, promise
    assert "intermediaries" in lowered and "norton exception" in lowered


def test_s31_t74_t75_no_priced_plan_or_checkout_words_on_any_page():
    """T-74, T-75: no selectable priced plan, checkout, card capture or receipts/tax invoices offered in v1 pages."""
    text = "\n".join(path.read_text(encoding="utf-8") for path in PAGES.rglob("*") if path.suffix in (".html", ".js"))
    assert not re.search(r"<input[^>]+(cc-number|cc-exp|cc-csc|card-number)", text, re.I)
    controls = " ".join(match.group(0) for match in OFFERS.finditer(text)).lower()
    for words in ("add to cart", "checkout", "buy now", "pay now", "card number", "subscribe", "choose a plan", "upgrade"):
        assert words not in controls, words
    lowered = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).lower()
    assert "no online checkout" in lowered or "no checkout in version 1" in lowered


@pytest.mark.parametrize("wrong", [
    ("route", "/api/checkout/start"), ("route", "/api/email-access/reset"), ("route", "/api/matters/{matter}/share"),
    ("column", "payment_reference"), ("column", "phone_number"), ("column", "shared_with"),
    ("control", '<button type="button">Forgot password?</button>'), ("control", '<a href="/plans">Choose a plan</a>'),
    ("control", '<input autocomplete="one-time-code" name="code">'),
])
def test_s31_exclusion_detectors_catch_a_deliberately_wrong_surface(wrong):
    """C7 control: each detector above flags a planted excluded surface, so a pass is not an empty search."""
    kind, value = wrong
    if kind == "route":
        assert EXCLUDED_ROUTE.search(value)
    elif kind == "column":
        assert EXCLUDED_COLUMN.search(value)
    else:
        controls = " ".join(match.group(0) for match in OFFERS.finditer(value)).lower()
        planted = re.search(r"autocomplete=[\"']one-time-code", value, re.I)
        assert planted or any(words in controls for words in ("forgot", "choose a plan"))
