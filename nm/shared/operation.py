"""Common request checks. The owning part supplies current authority on each side, including on replay."""
from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from nm.shared import clock, identifiers
from nm.shared.cards import Card, first_problem
from nm.shared.failures import CODES, Failure
from nm.shared.locking import Key


def _require(ok: bool) -> None:
    if not ok:
        raise Failure("handover.refused", remedy="Refresh access and check the current request.")


@dataclass(frozen=True)
class Release:
    cards: tuple[tuple[str, int], ...]
    database: int
    job: int
    checkpoint: int
    view: int
    evidence: int

    def check(self, offered: Release, card: Card) -> None:
        _require(isinstance(offered, Release) and self == offered)
        _require(all(type(n) is int and n > 0 for n in (offered.database, offered.job, offered.checkpoint,
                                                       offered.view, offered.evidence)))
        _require(all(type(n) is int and n > 0 for _, n in offered.cards))
        _require(len(dict(self.cards)) == len(self.cards) and dict(self.cards).get(card.number) == card.version)


@dataclass(frozen=True, repr=False)
class Authority:
    principal: str
    proof: str
    scope: str
    epoch: int
    generation: int


@dataclass(frozen=True, repr=False)
class Request:
    card: str
    revision: int
    operation: str
    caller: str
    destination: str
    purpose: str
    authority: Authority
    correlation: str
    deadline: datetime
    digest: str

    def check(self, card: Card, task: str, body: Mapping[str, Any], current: Authority | None, key: Key) -> None:
        _require(self.card == card.number and type(self.revision) is int and self.revision == card.version)
        _require(self.caller == card.used_by and self.destination == card.provided_by and self.purpose == task)
        _require(identifiers.is_identifier(self.operation, "request") and identifiers.is_identifier(self.correlation, "event"))
        _require(isinstance(self.deadline, datetime) and self.deadline.utcoffset() is not None and clock.now() < self.deadline)
        _require(isinstance(self.authority, Authority) and self.authority == current)
        _require(identifiers.is_identifier(self.authority.proof, "session"))
        _require(identifiers.is_identifier(self.authority.principal, "user"))
        _require(identifiers.is_identifier(self.authority.scope, "matter"))
        _require(all(type(n) is int and n >= 0 for n in (self.authority.epoch, self.authority.generation)))
        _require(task in card.tasks and first_problem(card.tasks[task].takes, body) is None)
        _require(self.digest == body_digest(key, self.authority, body))


def body_digest(key: Key, authority: Authority, body: Mapping[str, Any]) -> str:
    """Canonical JSON for a checked request. Never persist this in diagnostic records."""
    try:
        encoded = json.dumps(dict(body), sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        return key.fingerprint(authority.principal, authority.scope, encoded)
    except (ValueError, TypeError, RecursionError):
        raise Failure("handover.refused") from None


@dataclass(frozen=True)
class Receipt:
    operation: str
    revision: int
    outcome: Literal["completed", "pending", "held", "failed"]
    reason: str
    action: str
    reference: str | None = None

    def check(self, operation: str) -> None:
        _require(self.operation == operation and identifiers.is_identifier(operation, "request"))
        _require(type(self.revision) is int and self.revision >= 0)
        if self.outcome == "completed":
            _require(self.reason == "saved" and self.action == "view" and identifiers.is_identifier(self.reference, "turn"))
        elif self.outcome == "pending":
            _require(self.reason == "waiting" and self.action == "check status" and self.reference is None)
        else:
            _require(isinstance(self.reason, str) and self.reason in CODES and self.reference is None)
            _require((self.outcome, self.reason, self.action) in (
                ("held", "store.busy", "reconcile"), ("held", "records.unwritable", "reconcile"),
                ("failed", "handover.refused", "refresh"),
            ))
