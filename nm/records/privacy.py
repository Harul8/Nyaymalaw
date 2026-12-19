"""Content-free terminal diagnostic restrictions for the closed account's opaque scope."""
from __future__ import annotations

import hashlib
import json


def scope_mark(kind: str, identifier: str) -> str:
    """Only a non-readable digest of a random internal ID, with no event or user association."""
    return hashlib.sha256(f"NM closed diagnostic scope/{kind}/{identifier}".encode()).hexdigest()


def receipt_mark(account: str, operation: str, frozen_at: str, matters: list[str]) -> str:
    return hashlib.sha256(json.dumps([account, operation, frozen_at, sorted(set(matters))],
                                     separators=(",", ":")).encode()).hexdigest()


def redact_event(db, row):
    """Strip closed links before an event is compared, saved or restored."""
    marks = {kind: scope_mark(kind, row[kind]) for kind in ("account", "matter") if row.get(kind)}
    if not marks:
        return row
    placeholders = ",".join("?" for _ in marks)
    closed = {one[0] for one in db.execute(
        f"SELECT fingerprint FROM diagnostic_denial WHERE fingerprint IN ({placeholders})", tuple(marks.values()))}
    if marks.get("account") in closed:
        return {name: value for name, value in row.items() if name not in ("account", "matter")}
    if marks.get("matter") in closed:
        return {name: value for name, value in row.items() if name != "matter"}
    return row


def scope_closed(db, account: str, matter: str) -> bool:
    marks = scope_mark("account", account), scope_mark("matter", matter)
    return db.execute("SELECT 1 FROM diagnostic_denial WHERE fingerprint IN (?,?)", marks).fetchone() is not None
