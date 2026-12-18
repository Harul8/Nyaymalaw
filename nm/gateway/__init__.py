"""Part 11, the gateway (docs/03_design/part-11-gateway.md): the only code that reaches anything outside this computer.

It reaches the AI provider, and Google when someone signs in. Signing in with Microsoft comes with S24 (docs/04_build_plan.md).
"""
from __future__ import annotations

import json
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from nm import records
from nm.gateway import google, keys, mail, openai
from nm.gateway.approved import MATTER_TEXT, check_processor, check_version
from nm.gateway.cards import H29, H33, H55, version_fingerprint
from nm.gateway.connection import Connection, Service, allow_norton
from nm.gateway.models import MODELS, Model
from nm.gateway.tries import Tries
from nm.shared import identifiers
from nm.shared.failures import Failure, seen

__all__ = ["Gateway", "RehearsalAccess", "allow_norton", "keys"]

#: Where a sign-in provider sends people back to, at NM's own address.
BACK = "/sign-in/return"


class RehearsalAccess:
    """The password-only rehearsal uses no external identity or mail processor."""

    def __init__(self):
        self.who_is = H33.provides("who_is", self._refuse)

    def sign_in_pages(self) -> dict:
        return {}

    def access_mail_ready(self) -> bool:
        return False

    def send_access_mail(self, **fields: Any) -> dict:
        raise Failure("gateway.not_allowed")

    def _refuse(self, *, provider: str, code: str, check: str, request: str) -> dict:
        raise Failure("gateway.not_allowed")


class Gateway:
    """`folder` is NM's data folder, and `address` the one where people reach NM. The rest is given by tests, whose provider is a pretend one on
    this computer."""

    def __init__(self, folder: Path, address: str | None = None, *, openai_at: Service = openai.SERVICE, google_at: Service = google.SERVICE,
                 public_list: str | None = None, tries: Callable[[], Tries] = Tries):
        self._folder, self._address, self._openai_at, self._google_at = folder, address, openai_at, google_at
        self._tries, self._tries_signing_in = tries(), tries()
        self._connection = Connection(folder, public_list)
        if self._connection.exception:
            # The owner's exception (DR-026). It is recorded each time NM starts, so that nobody has to remember that it is there.
            records.event(event=identifiers.new("event"), edge="end", outcome="done", belongs_to=records.run(), step="exception", part="gateway")
        self.call_model = H29.provides("call_model", self._call_model)
        self.who_is = H33.provides("who_is", self._who_is)
        self.send_access_mail = H55.provides("send_mail", self._send_access_mail)

    def access_mail_ready(self) -> bool:
        return keys.held(self._folder, "gmail")

    def _send_access_mail(self, *, recipient: str, purpose: str, code: str | None = None, ways: list[str] | None = None) -> dict:
        if (purpose in {"join", "device", "reset"}) != bool(code) or (ways and purpose != "existing"):
            raise Failure("gateway.not_allowed")
        sending = {"belongs_to": identifiers.new("request"), "step": f"H55 mail_{purpose}", "processor": "gmail", "material": "an account email"}
        status, size = {"outcome": "done"}, 0
        try:
            settings = json.loads(keys.find(self._folder, "gmail"))
            letter = mail.message(settings["sender"], recipient, purpose, code or "", ways or [])
            size = len(letter.as_bytes())
            mail.send(letter, settings["sender"], settings["password"], self._connection.tls)
        except Exception as error:
            status = {"outcome": "failed", "code": seen(error).code}
            raise
        finally:
            records.outgoing(**sending, size=size, **status)
        return {}

    def _call_model(self, **call: Any) -> dict[str, Any]:
        sending = {"belongs_to": call["turn"], "step": call["step"], "processor": "openai", "material": MATTER_TEXT, "instructions": call["version"]}
        try:
            model, key = self._may_be_sent(call)
        except Failure as refused:
            records.outgoing(**sending, size=0, outcome="refused", code=refused.code)
            raise
        body = openai.request(model, call)
        return self._tries.until_answered(
            lambda seconds: self._send(model, body, key, sending, seconds), bound=H29.bound,
            failed=lambda failure: records.record_failure(failure, part="gateway", step=call["step"], belongs_to=call["turn"],
                                                          account=call["account"], matter=call["matter"], instructions=call["version"]))

    def _may_be_sent(self, call: dict[str, Any]) -> tuple[Model, str]:
        model = MODELS.get(call["model"])
        if model is None:
            raise Failure("gateway.not_allowed")
        check_processor(model.processor, MATTER_TEXT)
        check_version(call["version"], version_fingerprint(**{name: call[name] for name in ("job", "model", "effort", "instructions")}))
        return model, keys.find(self._folder, model.processor)

    def _send(self, model: Model, body: bytes, key: str, sending: dict[str, Any], seconds: float) -> dict[str, Any]:
        """One try, and its line in the log of what left NM, however it ends."""
        ended: dict[str, Any] = {"outcome": "done"}
        try:
            answer = self._connection.ask(self._openai_at, openai.PATH, body, openai.headers(key), seconds=seconds)
            ended["their_number"] = openai.their_number(answer)
            return openai.read(answer, model)
        except Exception as error:
            ended |= {"outcome": "failed", "code": seen(error).code}
            raise
        finally:
            records.outgoing(**sending, size=len(body), **ended)

    # ------------------------------------------------------------------------------------------------------------- signing in ---

    def sign_in_pages(self) -> dict[str, Callable[[str], str]]:
        """For each provider that NM is registered with, the address of its sign-in page, given the check value."""
        return {"google": partial(google.page, self._registered())} if self._address and keys.held(self._folder, "google") else {}

    def _registered(self) -> google.Registration:
        return google.Registration(**json.loads(keys.find(self._folder, "google")), back=f"{self._address}{BACK}")

    def _who_is(self, *, provider: str, code: str, check: str, request: str) -> dict[str, Any]:
        if provider != "google" or not self._address:
            raise Failure("gateway.key_missing")
        registered, sending = self._registered(), {"belongs_to": request, "step": "H33 who_is", "processor": "google", "material": "a sign-in"}
        body = google.request(registered, code, check)

        def send(seconds: float) -> dict[str, Any]:
            ended: dict[str, Any] = {"outcome": "done"}
            try:
                return google.read(self._connection.ask(self._google_at, google.PATH, body, google.HEADERS, seconds=seconds), registered)
            except Exception as error:
                ended = {"outcome": "failed", "code": seen(error).code}
                raise
            finally:
                records.outgoing(**sending, size=len(body), **ended)
        return self._tries_signing_in.until_answered(send, bound=H33.bound, failed=lambda failure: records.record_failure(
            failure, part="gateway", step="H33 who_is", belongs_to=request))
