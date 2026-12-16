"""Part 11, the gateway (docs/03_design/part-11-gateway.md): the only code that reaches anything outside this computer.

It reaches the AI provider. Signing in with Google comes with S17 (docs/04_build_plan.md), and until then that card says what is true: NM has
no key to that service.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from nm import records
from nm.gateway import keys, openai
from nm.gateway.approved import MATTER_TEXT, check_processor, check_version
from nm.gateway.cards import H29, H33, version_fingerprint
from nm.gateway.connection import Connection, Service, allow_norton
from nm.gateway.models import MODELS, Model
from nm.gateway.tries import Tries
from nm.shared import identifiers
from nm.shared.failures import Failure, seen

__all__ = ["Gateway", "allow_norton", "keys"]


class Gateway:
    """`folder` is NM's data folder. The rest is given by tests, whose provider is a pretend one on this computer."""

    def __init__(self, folder: Path, *, openai_at: Service = openai.SERVICE, public_list: str | None = None, tries: Tries | None = None):
        self._folder, self._openai_at, self._tries = folder, openai_at, tries or Tries()
        self._connection = Connection(folder, public_list)
        if self._connection.exception:
            # The owner's exception (DR-026). It is recorded each time NM starts, so that nobody has to remember that it is there.
            records.event(event=identifiers.new("event"), edge="end", outcome="done", belongs_to=records.run(), step="exception", part="gateway")
        self.call_model = H29.provides("call_model", self._call_model)
        self.who_is = H33.provides("who_is", self._who_is)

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

    @staticmethod
    def _who_is(**_: Any) -> dict[str, Any]:
        raise Failure("gateway.key_missing")
