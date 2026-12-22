"""Part 11, the gateway (docs/03_design/part-11-gateway.md): the only code that reaches anything outside this computer.

It reaches the AI provider, and Google when someone signs in. Signing in with Microsoft comes with S24 (docs/04_build_plan.md).
"""
from __future__ import annotations

import json
from collections.abc import Callable
from contextlib import AbstractContextManager, contextmanager, nullcontext
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from nm import records
from nm.gateway import google, keys, mail, openai, spending
from nm.gateway.approved import MATTER_TEXT, PAGE_IMAGES, RECORDING, check_processor, check_version
from nm.gateway.cards import H29, H30, H33, H55, version_fingerprint
from nm.gateway.connection import Connection, Service, allow_norton
from nm.gateway.evaluation import Evaluation
from nm.gateway.models import MODELS, Model
from nm.gateway.tries import Passing, Tries
from nm.shared import identifiers
from nm.shared.failures import Failure, seen
from nm.shared.web_discovery import refuse

__all__ = ["Gateway", "RehearsalAccess", "allow_norton", "keys", "papers_allowed"]


def papers_allowed(folder: Path) -> bool:
    """Whether the owner's local live route (nm/gateway/spending.py) takes papers here: the papers' words go to the model."""
    given = spending.limits(folder)
    return given is not None and given.papers

#: Where a sign-in provider sends people back to, at NM's own address.
BACK = "/sign-in/return"


class RehearsalAccess:
    """The password-only rehearsal uses no external identity or mail processor."""

    def __init__(self):
        self.fetch_web = H30.provides("fetch", refuse)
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
                 public_list: str | None = None, tries: Callable[[], Tries] = Tries, evaluation: Evaluation | None = None,
                 before_model: Callable[[str, str, int | None], None] | None = None,
                 model_exclusion: Callable[[str], AbstractContextManager] | None = None,fault_guard=None):
        self._folder, self._address, self._openai_at, self._google_at = folder, address, openai_at, google_at
        self._tries, self._tries_signing_in = tries(), tries()
        self._evaluation = evaluation
        self._before_model = before_model
        self._model_exclusion = model_exclusion
        self._fault_guard=fault_guard
        self._registration_refused = False
        self.synthetic = False
        # Only an explicitly supplied local TLS fixture may dispatch during Phase 1.
        # Real model dispatch remains held until current funding, setting, intent,
        # independent recovery, and trial authority have been proven together.
        self._offline_model_fixture = (openai_at if public_list is not None and openai_at.host == "localhost"
                                       and 1024 <= openai_at.port <= 65535 else None)
        # The owner's local live route (nm/gateway/spending.py): the real provider, and only with its switch and each matter's hold.
        live = spending.limits(folder) if public_list is None and openai_at == openai.SERVICE else None
        self._spending = spending.Spending(folder, live) if live else None
        self._connection = Connection(folder, public_list)
        if self._connection.exception:
            # The owner's exception (DR-026). It is recorded each time NM starts, so that nobody has to remember that it is there.
            records.event(event=identifiers.new("event"), edge="end", outcome="done", belongs_to=records.run(), step="exception", part="gateway")
        self.call_model = H29.provides("call_model", self._call_model)
        self.fetch_web = H30.provides("fetch", refuse)
        self.who_is = H33.provides("who_is", self._who_is)
        self.send_access_mail = H55.provides("send_mail", self._send_access_mail)

    def access_mail_ready(self) -> bool:
        return keys.held(self._folder, "gmail")

    def validate_review(self, *, account: str, matter: str, turn: str, step: str) -> bool:
        return self.validate_step(account=account, matter=matter, turn=turn, step=step, job="reviewer")

    def validate_step(self, *, account: str, matter: str, turn: str, step: str, job: str) -> bool:
        if self._evaluation is None:
            stage = {"lead": "lead", "reviewer": "review"}.get(job)
            # The live route vouches only for a step whose own call it answered, for this account and matter.
            if (self._spending is None or not stage or not step.startswith(f"{turn}/{stage}/")
                    or not self._spending.answered(account=account, matter=matter, step=step)):
                raise Failure("gateway.not_allowed")
            return True
        return self._evaluation.validate_step(account=account, matter=matter, turn=turn, step=step, job=job)

    def _send_access_mail(self, *, recipient: str, purpose: str, code: str | None = None, ways: list[str] | None = None) -> dict:
        # Every current H55 account-mail purpose belongs to the deferred email-code flow.
        # Refuse before reading any credentials or starting a transport.
        raise Failure("gateway.not_allowed")

    def _call_model(self, **call: Any) -> dict[str, Any]:
        if self._fault_guard:
            actual=MODELS.get(call.get("model"))
            model=actual.name if actual else call.get("model")
            self._fault_guard({"model":model,"reader":model if call.get("job")=="reviewer" else None,
                              "setting":call.get("version"),"instructions":call.get("version")})
        if self._evaluation is not None:
            if self._before_model:
                self._before_model(call["account"], call["turn"], call.get("hold"))
            return self._evaluation.call(fault_guard=self._fault_guard,fault_exclusion=self._model_exclusion,
                                         **{name: value for name, value in call.items() if name != "hold"})
        material = PAGE_IMAGES if call.get("image") else RECORDING if call.get("recording") else MATTER_TEXT
        sending = {"belongs_to": call["turn"], "step": call["step"], "processor": "openai", "material": material, "instructions": call["version"]}
        try:
            model, _ = self._may_be_sent(call)
            way = self._way(model, call)
        except Failure as refused:
            records.outgoing(**sending, size=0, outcome="refused", code=refused.code)
            raise
        return self._tries.until_answered(
            lambda seconds: self._send(call, model, way, sending, seconds), bound=H29.bound, retry_unknown=False,
            failed=lambda failure: records.record_failure(failure, part="gateway", step=call["step"], belongs_to=call["turn"],
                                                          account=call["account"], matter=call["matter"], instructions=call["version"]))

    def _way(self, model: Model, call: dict[str, Any]) -> SimpleNamespace:
        """Where the call goes, what is sent, the most it can cost, and how its answer is read."""
        if call.get("recording"):
            seconds = openai.recording_seconds(call["recording"])
            body, boundary = openai.transcription(model, call)
            return SimpleNamespace(path=openai.TRANSCRIBE, body=body, headers=lambda key: openai.form_headers(key, boundary),
                                   most=model.heard(seconds), read=lambda answer: openai.heard(answer, model, seconds))
        output_tokens = self._spending.limits.output_tokens if self._spending else None
        body = openai.request(model, call, output_tokens=output_tokens)
        return SimpleNamespace(path=openai.PATH, body=body, headers=openai.headers, read=lambda answer: openai.read(answer, model),
                               most=spending.most_possible(model, body, output_tokens) if self._spending else 0)

    def _may_be_sent(self, call: dict[str, Any]) -> tuple[Model, str]:
        if self._offline_model_fixture != self._openai_at and self._spending is None:
            raise Failure("gateway.not_allowed")
        model = MODELS.get(call["model"])
        if model is None:
            raise Failure("gateway.not_allowed")
        # DR-046: a picture goes only to the page reader, and a recording only to the transcriber, which is given nothing else.
        hearing = call["job"] == "transcriber"
        if (bool(call.get("image")) != (call["job"] == "page_reader") or bool(call.get("recording")) != hearing
                or hearing != (model.per_minute is not None) or (hearing and (call.get("tools") or call.get("rounds")))):
            raise Failure("gateway.not_allowed")
        check_processor(model.processor, PAGE_IMAGES if call.get("image") else RECORDING if hearing else MATTER_TEXT)
        check_version(call["version"], version_fingerprint(**{name: call[name] for name in ("job", "model", "effort", "instructions")}))
        return model, keys.find(self._folder, model.processor)

    def _send(self, call: dict[str, Any], model: Model, way: SimpleNamespace, sending: dict[str, Any], seconds: float) -> dict[str, Any]:
        """One try, and its line in the log of what left NM, however it ends."""
        try:
            current, key = self._may_be_sent(call)
            if current != model:
                raise Failure("gateway.not_allowed")
            if self._before_model:
                self._before_model(call["account"], call["turn"], call.get("hold"))
            held = (self._spending.hold(matter=call["matter"], account=call["account"], step=call["step"], model=model.name,
                                        most=way.most) if self._spending else None)
        except Failure as refused:
            records.outgoing(**sending, size=0, outcome="refused", code=refused.code)
            raise
        intent = records.begin_outgoing(**sending)
        ended: dict[str, Any] = {"outcome": "done"}
        body = way.body
        size = len(body)
        ready_to_write, refused_at_write = False, False
        answered: Any = None

        @contextmanager
        def current_right():
            nonlocal ready_to_write, refused_at_write
            try:
                with self._model_exclusion(call["account"]) if self._model_exclusion else nullcontext():
                    if self._before_model:
                        self._before_model(call["account"], call["turn"], call.get("hold"))
                    if self._fault_guard:
                        self._fault_guard({"model":model.name,"reader":model.name if call["job"]=="reviewer" else None,
                                           "setting":call["version"],"instructions":call["version"]})
                    ready_to_write = True
                    yield
            except Failure:
                # The refusal was obtained before the transport could write
                # any request bytes. A failure after that boundary is uncertain.
                refused_at_write = not ready_to_write
                raise
        try:
            right = {"request_right": current_right} if self._before_model or self._model_exclusion else {}
            answer = self._connection.ask(self._openai_at, way.path, body, way.headers(key), seconds=seconds, **right)
            ended["their_number"] = openai.their_number(answer)
            answered = answer
            result = way.read(answer)
            if held:
                self._spending.settle(held, result["cost"], answered=result["model"] == model.name)
                held = None
            if result["model"] != model.name:
                raise Failure("gateway.not_allowed")
            return result
        except Exception as error:
            if held:
                # Lost: the request went and no answer came, or an answer that says it was accepted could not be priced. The
                # provider charges nothing for an answer that refuses the work.
                lost = (answered.status == 200 if answered is not None
                        else isinstance(error, Passing) and error.kind == "CostNotKnown")
                self._spending.lost(held) if lost else self._spending.settle(held, 0, answered=False)
            ended |= {"outcome": "failed", "code": seen(error).code}
            if refused_at_write:
                ended["outcome"] = "refused"
                size = 0
            elif isinstance(error, Failure) and (error.code == "gateway.connection_opened" or error.kind == "NotReached"):
                size = 0
            raise
        finally:
            records.finish_outgoing(number=intent["number"], size=size, **ended)

    # ------------------------------------------------------------------------------------------------------------- signing in ---

    def sign_in_pages(self) -> dict[str, Callable[[str], str]]:
        """For each provider that NM is registered with, the address of its sign-in page, given the check value. A registration this
        Windows account cannot read withholds that route, as a missing one does, and leaves every other way in working (S17)."""
        if not (self._address and keys.held(self._folder, "google")):
            return {}
        try:
            registered = self._registered()
        except Failure as unreadable:
            if not self._registration_refused:
                records.record_failure(unreadable, part="gateway", step="H1 session")
                self._registration_refused = True
            return {}
        return {"google": partial(google.page, registered)}

    def _registered(self) -> google.Registration:
        try:
            return google.Registration(**json.loads(keys.find(self._folder, "google")), back=f"{self._address}{BACK}")
        except (ValueError, TypeError) as damaged:
            raise Failure("gateway.key_missing") from damaged

    def _who_is(self, *, provider: str, code: str, check: str, request: str) -> dict[str, Any]:
        if provider != "google" or not self._address:
            raise Failure("gateway.key_missing")
        registered, sending = self._registered(), {"belongs_to": request, "step": "H33 who_is", "processor": "google", "material": "a sign-in"}
        body = google.request(registered, code, check)

        def send(seconds: float) -> dict[str, Any]:
            intent = records.begin_outgoing(**sending)
            ended: dict[str, Any] = {"outcome": "done"}
            try:
                return google.read(self._connection.ask(self._google_at, google.PATH, body, google.HEADERS, seconds=seconds), registered, check)
            except Exception as error:
                ended = {"outcome": "failed", "code": seen(error).code}
                raise
            finally:
                records.finish_outgoing(number=intent["number"], size=len(body), **ended)
        return self._tries_signing_in.until_answered(send, bound=H33.bound, failed=lambda failure: records.record_failure(
            failure, part="gateway", step="H33 who_is", belongs_to=request))
