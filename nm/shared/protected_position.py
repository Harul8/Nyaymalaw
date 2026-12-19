"""Disposable independent position witness for offline rehearsal.

The caller explicitly supplies a separate store and key. The interface makes
no actual H73 destination or live protection claim.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nm.shared.database import Database, Shape, create
from nm.shared.failures import Failure
from nm.shared.locking import Key

SHAPE = Shape("protected_positions", 1, """
CREATE TABLE position (
  scope TEXT NOT NULL, sequence INTEGER NOT NULL, operation TEXT NOT NULL UNIQUE,
  digest TEXT NOT NULL, payload BLOB NOT NULL, PRIMARY KEY(scope,sequence)) STRICT;
""")


@dataclass(frozen=True)
class Position:
    scope: str
    sequence: int
    operation: str
    payload: dict[str, Any]


class Positions:
    """A keyed, independently durable sequence per opaque named scope, with operation replay."""

    def __init__(self, file: Path, key: Key):
        self._db = Database(file, SHAPE, key=key)
        self._key = key

    @classmethod
    def make(cls, file: Path, key: Key) -> Positions:
        create(file, SHAPE, key)
        return cls(file, key)

    def close(self) -> None:
        self._db.close()

    def _purpose(self, scope: str, sequence: int, operation: str) -> str:
        return f"positions/{scope}/{sequence}/{operation}"

    def _position(self, row) -> Position | None:
        if row is None:
            return None
        scope, sequence, operation = (row[name] for name in ("scope", "sequence", "operation"))
        plain = self._key.unlock(bytes(row["payload"]), self._purpose(scope, sequence, operation))
        digest = self._key.fingerprint("protected position", scope, str(sequence), operation, plain)
        if row["digest"] != digest:
            raise Failure("store.file_damaged")
        return Position(scope, sequence, operation, json.loads(plain))

    def read(self, scope: str) -> Position | None:
        with self._db.reading() as db:
            return self._position(db.execute("SELECT * FROM position WHERE scope=? ORDER BY sequence DESC LIMIT 1", (scope,)).fetchone())

    def replay(self, operation: str) -> Position | None:
        with self._db.reading() as db:
            return self._position(db.execute("SELECT * FROM position WHERE operation=?", (operation,)).fetchone())

    def history(self, scope: str, after: int = 0) -> tuple[Position, ...]:
        with self._db.reading() as db:
            return tuple(self._position(row) for row in
                         db.execute("SELECT * FROM position WHERE scope=? AND sequence>? ORDER BY sequence", (scope, after)))

    def commit(self, scope: str, expected: int, operation: str, payload: dict[str, Any]) -> Position:
        """Compare against the current sequence; return an identical earlier receipt on an authorised exact replay."""
        if not scope or not operation or type(expected) is not int or expected < 0 or not isinstance(payload, dict):
            raise Failure("handover.refused")
        next_sequence = expected + 1
        plain = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        digest = self._key.fingerprint("protected position", scope, str(next_sequence), operation, plain)

        def save(db):
            prior = db.execute("SELECT * FROM position WHERE operation=?", (operation,)).fetchone()
            if prior:
                recorded = self._position(prior)
                if (recorded.scope, recorded.sequence, prior["digest"]) != (scope, next_sequence, digest):
                    raise Failure("handover.refused", kind="RequestConflict")
                return recorded
            head = self._position(db.execute("SELECT * FROM position WHERE scope=? ORDER BY sequence DESC LIMIT 1", (scope,)).fetchone())
            if (head.sequence if head else 0) != expected:
                raise Failure("handover.refused", kind="PositionChanged")
            locked = self._key.lock(plain, self._purpose(scope, next_sequence, operation))
            db.execute("INSERT INTO position VALUES (?,?,?,?,?)", (scope, next_sequence, operation, digest, locked))
            return Position(scope, next_sequence, operation, payload)
        return self._db.write(save)
