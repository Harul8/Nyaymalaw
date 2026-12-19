"""Signing in with Google (docs/03_design/part-11-gateway.md, H33), with a pretend Google on this computer."""
import base64
import hashlib
import hmac
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from nm.gateway import keys
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from tests.gateway.conftest import ADDRESS

CLIENT, SECRET, CHECK = "1234.apps.example.com", "made-up-secret-0123456789", "c" * 43
#: What this sign-in asked Google to put back inside its statement (S24): worked out here from the secret and the check value.
NONCE = base64.urlsafe_b64encode(hmac.digest(SECRET.encode(), b"nonce " + CHECK.encode(), "sha256")).rstrip(b"=").decode()


@pytest.fixture
def registered(outside):
    keys.keep(outside.folder, "google", json.dumps({"client": CLIENT, "secret": SECRET}))
    return outside


def said(**over):
    """What Google answers: a statement in three parts, of which the middle one says who the person is."""
    claims = {"iss": "https://accounts.google.com", "aud": CLIENT, "sub": "110169484474386276334", "email": "first.advocate@example.com", "email_verified": True,
              "exp": int(clock.now().timestamp()) + 3600, "nonce": NONCE} | over
    middle = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return 200, {}, {"access_token": "not used", "id_token": f"e30.{middle}.c2lnbmVk"}


def who(outside, *answers, **over):
    outside.provider.answers += answers
    return outside.gateway.who_is(**{"provider": "google", "code": "4/the-code", "check": CHECK, "request": identifiers.new("request")} | over)


def fields(words):
    return {name: value for name, (value,) in parse_qs(words).items()}


def test_a_person_is_sent_to_google_and_google_says_who_they_are(registered):
    page = urlsplit(registered.gateway.sign_in_pages()["google"](CHECK))
    asked = fields(page.query)
    assert (page.scheme, page.netloc) == ("https", "accounts.google.com")
    assert (asked["client_id"], asked["redirect_uri"], asked["scope"], asked["state"]) == (CLIENT, f"{ADDRESS}/sign-in/return", "openid email", CHECK)
    assert asked["nonce"] == NONCE
    assert SECRET not in page.query
    assert who(registered, said()) == {"issuer": "https://accounts.google.com", "number": "110169484474386276334",
                                       "email": "first.advocate@example.com", "confirmed": True}
    [(path, body)] = registered.provider.asked
    sent = fields(body.decode())
    assert path == "/token" and (sent["code"], sent["client_id"], sent["client_secret"], sent["redirect_uri"]) == (
        "4/the-code", CLIENT, SECRET, f"{ADDRESS}/sign-in/return")
    proof = base64.urlsafe_b64encode(hashlib.sha256(sent["code_verifier"].encode()).digest()).rstrip(b"=").decode()
    assert proof == asked["code_challenge"] and sent["code_verifier"] not in page.query, "a code caught on its way is of no use to anyone else"
    assert who(registered, said(iss="accounts.google.com"))["issuer"] == "https://accounts.google.com", "Google's two names are one issuer"


@pytest.mark.parametrize("answer, code", [
    ((400, {}, {"error": "invalid_grant"}), "gateway.provider_refused"),
    ((401, {}, {"error": "invalid_client"}), "gateway.key_missing"),
    ((200, {}, {"access_token": "only"}), "gateway.provider_refused"),
    ((200, {}, {"id_token": "not a statement"}), "gateway.provider_refused"),
    ((200, {}, b"<html>"), "gateway.provider_refused"),
    (said(aud="another-site.example.com"), "gateway.provider_refused"),
    (said(iss="https://example.com"), "gateway.provider_refused"),
    (said(exp=1), "gateway.provider_refused"),
    (said(nonce="a-statement-made-for-another-sign-in"), "gateway.provider_refused"),
    (said(nonce=None), "gateway.provider_refused"),
    (said(sub=None), "handover.refused")])
def test_anything_but_google_s_own_word_about_this_person_to_nm_is_refused(registered, answer, code):
    with pytest.raises(Failure) as caught:
        who(registered, answer)
    assert caught.value.code == code and len(registered.provider.asked) == 1


def test_an_address_google_has_not_confirmed_is_said_to_be_so(registered):
    assert who(registered, said(email_verified=False))["confirmed"] is False
    assert who(registered, said(email_verified="true"))["confirmed"] is False


def test_google_that_fails_for_a_moment_is_asked_again(registered):
    assert who(registered, (503, {}, {}), said())["confirmed"] and registered.waited == [2.0]


def test_nothing_of_the_person_or_of_nm_s_secret_is_recorded(registered, capfd):
    who(registered, said())
    with pytest.raises(Failure):
        who(registered, (400, {}, {"error": "invalid_grant"}))
    kept = json.dumps(registered.rows("SELECT * FROM event") + registered.rows("SELECT * FROM outgoing"))
    assert [(row["processor"], row["material"], row["outcome"]) for row in registered.rows("SELECT * FROM outgoing ORDER BY at")] == [
        ("google", "a sign-in", "done"), ("google", "a sign-in", "failed")]
    for hidden in ("first.advocate", "110169484474386276334", "4/the-code", SECRET, CHECK):
        assert hidden not in kept + "".join(capfd.readouterr())


def test_without_its_registration_or_its_own_address_nm_offers_no_way_in(outside):
    assert outside.gateway.sign_in_pages() == {}
    for provider in ("google", "microsoft"):
        with pytest.raises(Failure) as caught:
            who(outside, provider=provider)
        assert caught.value.code == "gateway.key_missing"
    assert outside.provider.asked == []
