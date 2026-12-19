"""Signing in with Google: the page a person is sent to, and who Google then says they are (docs/03_design/part-11-gateway.md, H33).

Nothing is asked of Google but the number of the person's account and their address. Its answer comes straight from Google over a connection that
NM has checked, so the statement inside is taken as Google's own (OpenID Connect Core 1.0, section 3.1.3.7, point 6).
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from nm.gateway.connection import Answer, Service
from nm.gateway.tries import Passing
from nm.shared import clock
from nm.shared.failures import Failure

#: Read from Google's own list of its addresses, accounts.google.com/.well-known/openid-configuration, on 16 December 2026.
PAGE = "https://accounts.google.com/o/oauth2/v2/auth"
SERVICE = Service("oauth2.googleapis.com")
PATH = "/token"
GOOGLE = ("https://accounts.google.com", "accounts.google.com")
HEADERS = {"Content-Type": "application/x-www-form-urlencoded"}


@dataclass(frozen=True)
class Registration:
    """NM as the owner registered it with Google. `back` is the one address that Google sends a person back to."""
    client: str
    secret: str
    back: str


def page(registered: Registration, check: str) -> str:
    return PAGE + "?" + urlencode({
        "client_id": registered.client, "redirect_uri": registered.back, "response_type": "code", "scope": "openid email", "state": check,
        "code_challenge": _text(hashlib.sha256(_proof(registered, check).encode()).digest()), "code_challenge_method": "S256",
        # In chambers that share a computer, the account is always chosen, and never taken to be the last one used.
        "prompt": "select_account", "nonce": nonce(registered, check)})


def nonce(registered: Registration, check: str) -> str:
    """Google puts this back inside the statement it signs, so the statement belongs to this sign-in and no other (OpenID Connect Core,
    section 3.1.2.1). Worked out again from the check value, so it is kept nowhere."""
    return _text(hmac.digest(registered.secret.encode(), b"nonce " + check.encode(), "sha256"))


def request(registered: Registration, code: str, check: str) -> bytes:
    return urlencode({"grant_type": "authorization_code", "code": code, "client_id": registered.client, "client_secret": registered.secret,
                      "redirect_uri": registered.back, "code_verifier": _proof(registered, check)}).encode("ascii")


def _proof(registered: Registration, check: str) -> str:
    """A code that was caught on its way is of no use without this. It is worked out again from the check value, so it is kept nowhere."""
    return _text(hmac.digest(registered.secret.encode(), b"sign-in " + check.encode(), "sha256"))


def _text(given: bytes) -> str:
    return base64.urlsafe_b64encode(given).rstrip(b"=").decode("ascii")


def read(answer: Answer, registered: Registration, check: str) -> dict[str, Any]:
    if answer.status == 429 or answer.status >= 500:
        raise Passing("TheirOwnFault")
    if answer.status == 401:
        raise Failure("gateway.key_missing", kind="KeyRefused")
    if answer.status != 200:
        raise Failure("gateway.provider_refused", kind="CodeRefused")
    try:
        middle = json.loads(answer.body)["id_token"].split(".")[1]
        said = json.loads(base64.urlsafe_b64decode(middle + "=" * (-len(middle) % 4)))
        if (said["iss"] not in GOOGLE or said["aud"] != registered.client or said["exp"] <= clock.now().timestamp()
                or not hmac.compare_digest(str(said.get("nonce", "")), nonce(registered, check))):
            raise Failure("gateway.provider_refused", kind="NotForNM")
        return {"issuer": GOOGLE[0], "number": said["sub"], "email": said["email"], "confirmed": said.get("email_verified") is True}
    except (KeyError, IndexError, TypeError, AttributeError, ValueError, binascii.Error) as error:
        raise Failure("gateway.provider_refused", kind="AnswerNotUnderstood") from error
