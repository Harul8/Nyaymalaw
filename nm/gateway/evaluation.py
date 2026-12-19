"""One explicit offline gateway path. The real paid route stays disabled."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from threading import RLock
from typing import Any, Protocol

from nm.gateway.cards import H12, H29, H77, version_fingerprint
from nm.records import EvaluationLedger
from nm.shared import identifiers, rehearsal
from nm.shared.cards import first_problem
from nm.shared.failures import Failure


def canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class Identity:
    adapter: str
    processor: str
    model: str
    revision: str
    route: str = "offline-fixture"
    retention: str = "invented isolated evaluation"


@dataclass(frozen=True)
class Invoice:
    attempt: str
    revision: int
    receipt: str
    price: str
    currency: str
    units: int
    amount: int
    final: bool


@dataclass(frozen=True)
class Observation:
    attempt: str
    revision: str
    result: dict[str, Any]
    invoice: Invoice | None


class OfflineAdapter(Protocol):
    def identity(self) -> Identity: ...
    def invoke(self, attempt: str, call: dict[str, Any], output_limit: int) -> Any: ...
    def decode(self, raw: Any) -> Observation: ...
    def billing(self, attempt: str) -> Invoice | None: ...


@dataclass(frozen=True)
class Setting:
    """The approved scope is invented work only, and names no live destination."""
    identity: Identity
    role: str
    alias: str
    effort: str
    instructions: str
    tools: str
    output_schema: str
    code: str
    account: str
    matter: str
    turn: str
    price: str
    unit_rate: int
    evidence: str
    maximum: int
    total: int
    input_limit: int
    output_limit: int
    finality_seconds: int

    def manifest(self) -> str:
        row = asdict(self)
        row["processor"] = self.identity.processor
        return canonical(row)

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.manifest().encode("utf-8")).hexdigest()

    @classmethod
    def for_call(cls, identity: Identity, call: dict[str, Any], *, price: str, evidence: str,
                 maximum: int, total: int, unit_rate: int = 1, input_limit: int = 65536, output_limit: int = 65536,
                 finality_seconds: int = 60) -> Setting:
        return cls(identity, call["job"], call["model"], call["effort"], call["instructions"],
                   canonical(call.get("tools")), canonical(call.get("shape")), rehearsal.build_id(),
                   call["account"], call["matter"], call["turn"], price, unit_rate, evidence, maximum, total,
                   input_limit, output_limit, finality_seconds)


class Evaluation:
    """The designated synthetic owner controls one durable trial, not ordinary user access."""
    def __init__(self, *, trial: str, owner_proof: str, maximum: int, ledger: EvaluationLedger,
                 adapters: dict[str, OfflineAdapter], settings: tuple[Setting, ...],
                 owner_authority: Callable[[str], str] | None = None):
        if (not identifiers.is_identifier(trial, "job") or not re.fullmatch(r"[A-Za-z0-9_-]{32,120}", owner_proof)
                or type(maximum) is not int or not 0 < maximum <= 8_000_000):
            raise Failure("gateway.not_allowed")
        self._trial, self._owner, self._maximum, self._ledger = trial, owner_proof, maximum, ledger
        self._owner_authority = owner_authority
        self._adapters, self._settings = dict(adapters), {setting.digest: setting for setting in settings}
        self._lock = RLock()
        self.manage = H12.provides("manage", self._manage)
        self.retry = H12.provides("retry", self._retry)
        self.resolve = H77.provides("resolve", self._resolve)

    def _check_owner(self, proof: str) -> str:
        try:
            identity = self._owner_authority(proof) if self._owner_authority else proof
        except Failure:
            raise Failure("gateway.not_allowed") from None
        if not secrets.compare_digest(identity, self._owner):
            raise Failure("gateway.not_allowed")
        return hashlib.sha256(identity.encode()).hexdigest()

    def _manage(self, *, action: str, role: str, proof: str, expected: int, digest: str) -> dict[str, Any]:
        with self._lock:
            owner_mark = self._check_owner(proof)
            setting = self._settings.get(digest)
            if setting is None or setting.role != role:
                raise Failure("gateway.not_allowed")
            if action == "inspect":
                # The exact candidate can be inspected before approval. Report
                # authority only when the durable decision names that candidate.
                row = self._ledger.setting(self._trial, role)
                if row and not secrets.compare_digest(row["proof"], owner_mark):
                    raise Failure("gateway.not_allowed")
                return {"revision": row["revision"] if row else 0,
                        "state": row["state"] if row and row["digest"] == digest else "unavailable",
                        "digest": digest, "manifest": setting.manifest()}
            if action != "withdraw":
                self._validate_setting(setting)
            row = self._ledger.decide(trial=self._trial, role=role, expected=expected, digest=digest,
                                       manifest=setting.manifest(), action=action,
                                       owner_proof=owner_mark)
            return {field: row[field] for field in ("revision", "state", "digest", "manifest")}

    def _retry(self, *, attempt: str, proof: str, expected: int, digest: str) -> dict[str, str]:
        with self._lock:
            owner_mark = self._check_owner(proof)
            setting = self._settings.get(digest)
            if setting is None:
                raise Failure("gateway.not_allowed")
            self._validate_setting(setting)
            self._ledger.allow_retry(trial=self._trial, attempt=attempt, revision=expected, digest=digest,
                                     owner_proof=owner_mark)
            return {"state": "allowed"}

    def _validate_setting(self, setting: Setting) -> OfflineAdapter:
        adapter = self._adapters.get(setting.identity.adapter)
        if (adapter is None or adapter.identity() != setting.identity or setting.code != rehearsal.build_id()
                or setting.identity.route != "offline-fixture" or setting.identity.retention != "invented isolated evaluation"
                or any(type(value) is not int for value in (setting.maximum, setting.total, setting.unit_rate, setting.input_limit,
                                                           setting.output_limit, setting.finality_seconds))
                or not 0 < setting.maximum <= setting.total <= self._maximum
                or not 0 < setting.unit_rate <= setting.maximum
                or not 0 < setting.input_limit <= 1_048_576 or not 0 < setting.output_limit <= 1_048_576
                or not 0 < setting.finality_seconds <= 86400
                or not setting.price or not re.fullmatch(r"[0-9a-f]{64}", setting.evidence)):
            raise Failure("gateway.not_allowed")
        return adapter

    def _approved(self, call: dict[str, Any]) -> tuple[Setting, int, OfflineAdapter]:
        row = self._ledger.setting(self._trial, call["job"])
        if (not row or row["state"] != "approved"
                or not secrets.compare_digest(row["proof"], hashlib.sha256(self._owner.encode()).hexdigest())):
            raise Failure("gateway.not_allowed")
        setting = self._settings.get(row["digest"])
        if (setting is None or row["manifest"] != setting.manifest()
                or (setting.account, setting.matter, setting.turn) != (call["account"], call["matter"], call["turn"])
                or not call["step"].startswith(setting.turn + "/")
                or (setting.alias, setting.effort, setting.instructions, setting.tools, setting.output_schema)
                   != (call["model"], call["effort"], call["instructions"], canonical(call.get("tools")), canonical(call.get("shape")))
                or call["version"] != version_fingerprint(**{name: call[name] for name in ("job", "model", "effort", "instructions")})):
            raise Failure("gateway.not_allowed")
        return setting, row["revision"], self._validate_setting(setting)

    def validate_step(self, *, account: str, matter: str, turn: str, step: str, job: str) -> bool:
        """Check exact completed model authority at the point of receipt use."""
        stage = {"lead": "lead", "reviewer": "review"}.get(job)
        if not stage or not identifiers.is_step_name(step) or not step.startswith(f"{turn}/{stage}/"):
            raise Failure("gateway.not_allowed")
        with self._lock:
            row = self._ledger.completed_position(trial=self._trial, account=account, matter=matter, turn=turn, step=step, role=job)
            setting = self._settings.get(row["digest"])
            if (not setting or setting.role != job or row["manifest"] != setting.manifest()
                    or not secrets.compare_digest(row["proof"], hashlib.sha256(self._owner.encode()).hexdigest())):
                raise Failure("gateway.not_allowed")
            self._validate_setting(setting)
            return True

    def call(self, *, fault_guard=None, fault_exclusion=None, **call: Any) -> dict[str, Any]:
        with self._lock:
            setting, revision, adapter = self._approved(call)
            contributor={"model":setting.identity.model,"reader":setting.identity.model if setting.role=="reviewer" else None,
                         "version":setting.identity.revision,"setting":[setting.digest,call["version"]],"instructions":call["version"]}
            if fault_guard:
                fault_guard(contributor)
            encoded = canonical(call).encode()
            size = len(encoded)
            if size > setting.input_limit:
                raise Failure("gateway.not_allowed")
            attempt = identifiers.new("sending")
            self._ledger.reserve(trial=self._trial, role=setting.role, revision=revision, digest=setting.digest,
                                 attempt=attempt, account=call["account"], matter=call["matter"], turn=call["turn"],
                                 step=call["step"], fingerprint=call["version"],
                                 input_fingerprint=hmac.new(self._owner.encode(), encoded, hashlib.sha256).hexdigest(),
                                 processor=setting.identity.processor)
        # Recheck the exact approved position and actual adapter just before
        # dispatch. P12 serializes the start against withdrawal even when
        # another evaluation instance uses the same durable approval. After
        # that linearization a withdrawal may quarantine an in-flight result.
        try:
            with (fault_exclusion(call["account"]) if fault_exclusion else nullcontext()),self._lock:
                if self._approved(call) != (setting, revision, adapter):
                    raise Failure("gateway.not_allowed")
                if fault_guard:
                    fault_guard(contributor)
                self._ledger.start(self._trial, attempt)
        except Failure:
            self._ledger.prevent(self._trial, attempt)
            raise
        try:
            raw = adapter.invoke(attempt, call, setting.output_limit)
        except (OSError, TimeoutError):
            self._ledger.outcome(number=attempt, size=size, outcome="paused", code="gateway.provider_temporary")
            raise Failure("gateway.provider_temporary", kind="CostNotKnown") from None
        try:
            observed = adapter.decode(raw)
            if observed.attempt != attempt:
                raise Failure("gateway.not_allowed")
            if observed.invoice is not None:
                reconciled = self._reconcile(attempt, observed.invoice)
                if reconciled["state"] == "disputed":
                    raise Failure("gateway.not_allowed")
            result = observed.result
            if fault_guard:
                fault_guard(contributor)
            if (observed.revision != setting.identity.revision or first_problem(H29.tasks["call_model"].gives, result)
                    or result.get("model") != setting.identity.model
                    or result.get("cost", -1) > setting.maximum or len(canonical(result).encode()) > setting.output_limit
                    or (observed.invoice and observed.invoice.amount != result["cost"])
                    or self._approved(call) != (setting, revision, adapter)):
                raise Failure("gateway.not_allowed")
        except (Failure, TypeError, ValueError, KeyError):
            self._ledger.outcome(number=attempt, size=size, outcome="failed", code="gateway.not_allowed")
            raise Failure("gateway.not_allowed") from None
        if not self._ledger.complete(trial=self._trial, attempt=attempt, size=size):
            raise Failure("gateway.not_allowed")
        return result

    def _reconcile(self, attempt: str, invoice: Invoice) -> dict[str, Any]:
        if (not isinstance(invoice, Invoice) or invoice.attempt != attempt
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", invoice.receipt)):
            raise Failure("gateway.not_allowed")
        return self._ledger.reconcile(trial=self._trial, attempt=attempt, revision=invoice.revision, receipt=invoice.receipt,
                                      price=invoice.price, currency=invoice.currency, units=invoice.units,
                                      amount=invoice.amount, final=invoice.final)

    def _resolve(self, *, attempt: str) -> dict[str, Any]:
        row = self._ledger.attempt(self._trial, attempt)
        if row["dispatch_state"] == "prevented":
            return {"state": "unchanged", "used": self._ledger.used(self._trial)}
        setting = self._settings.get(row["digest"])
        if setting is None:
            raise Failure("gateway.not_allowed")
        adapter = self._adapters[setting.identity.adapter]
        if adapter.identity() != setting.identity:
            raise Failure("gateway.not_allowed")
        invoice = adapter.billing(attempt)
        if invoice is None:
            return self._ledger.pending(self._trial, attempt)
        return self._reconcile(attempt, invoice)
