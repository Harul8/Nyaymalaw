"""Bounded H34 journal. Only the originating program writes and acknowledges its file."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from nm.shared import clock, identifiers, locking

LIMIT = 4 * 1024 * 1024


def deadline(at: str) -> str:
    start = clock.read(at)
    try:
        end = start.replace(year=start.year + 1)
    except ValueError:
        if (start.month, start.day) != (2, 29):
            raise
        end = start.replace(year=start.year + 1, day=28)
    return clock.written(end)


class Gap(Exception):
    """The next receipt cannot be justified."""


def _encode(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, allow_nan=False)


class Journal:
    def __init__(self, path: Path):
        self.path = path
        self._key_path = path.with_name("recovery-" + path.stem + ".key")
        self.rows: list[dict[str, Any]] = []
        self._previous = ""
        self._size = 0
        self.partial = False

    def _key(self, *, create: bool = False) -> locking.Key:
        if create and not self._key_path.exists():
            locking.keep(locking.Key.new(), self._key_path)
        return locking.find(self._key_path)

    def read(self, now: datetime) -> None:
        if not self.path.exists():
            return
        with self.path.open("rb") as source:
            raw = source.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise Gap
        self._size = raw.rfind(b"\n") + 1
        self.partial = len(raw) != self._size
        if self._size == 0:
            return
        key = self._key()
        for index, line in enumerate(raw[:self._size].splitlines(), 1):
            item = json.loads(line)
            if not isinstance(item, dict):
                raise Gap
            checksum = item.pop("checksum")
            if checksum != key.fingerprint(self.path.name, self._previous, _encode(item)):
                raise Gap
            row = item["row"]
            if item["sequence"] != index or item["table"] != "event" or item["deadline"] != deadline(row["at"]):
                raise Gap
            occurrence = identifiers.event_time(row["event"])
            if occurrence is not None and clock.written(occurrence) != row["at"]:
                raise Gap
            if clock.read(row["at"]) > now:
                raise Gap
            self._previous = checksum
            self.rows.append(row)

    def append(self, rows: list[dict[str, Any]]) -> None:
        key = self._key(create=not self.rows)
        data = bytearray()
        for seq, row in enumerate(rows, len(self.rows) + 1):
            item = {"sequence": seq, "table": "event", "row": row, "deadline": deadline(row["at"])}
            self._previous = key.fingerprint(self.path.name, self._previous, _encode(item))
            data.extend((_encode(item | {"checksum": self._previous}) + "\n").encode("utf-8"))
        if self._size + len(data) > LIMIT:
            raise Gap
        with self.path.open("r+b" if self.path.exists() else "xb") as stream:
            if stream.seek(0, os.SEEK_END) < self._size:
                raise Gap
            if self.partial:
                stream.truncate(self._size)
                stream.seek(self._size)
            elif stream.tell() != self._size:
                raise Gap
            if stream.write(data) != len(data):
                raise Gap
            stream.flush()
            os.fsync(stream.fileno())
