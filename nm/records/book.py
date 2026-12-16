"""How events and outgoing-data entries are written (docs/03_design/part-12-records.md; data.md, section 3, rule 6)."""
from __future__ import annotations

import json
import os
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from nm import CODE_VERSION
from nm.records.cards import H34, H35
from nm.records.shape import NAME, SHAPE
from nm.shared import clock, failures, identifiers
from nm.shared.database import Database
from nm.shared.failures import Failure

#: Refused, not failed: NM did what it should.
_REFUSALS = ("access.", "handover.refused")


def say(program: str, words: str) -> None:
    """One line in a program's own log. The words are the code's own, and never a matter's."""
    print(f"{clock.now():%Y-%m-%d %H:%M:%S} IST  {program}: {words}", file=sys.stderr, flush=True)


def _ending(error: BaseException) -> dict[str, Any]:
    seen = failures.seen(error)
    return {"outcome": "refused" if seen.code.startswith(_REFUSALS) else "failed", "code": seen.code, "error": seen.kind, "place": seen.place}


def _say_failed(program: str, ending: dict[str, Any]) -> None:
    say(program, f"FAILED {ending['code']} ({ending['error']} at {ending['place']})")


class Step:
    """A step under way. What it learns on the way goes into its end: the outcome, the tokens, the cost."""

    def __init__(self, event: str, program: str, learned: dict[str, Any]):
        self.event, self.learned, self._program = event, learned, program

    def ends(self, **learned: Any) -> None:
        self.learned |= learned

    def fails(self, error: BaseException) -> failures.Seen:
        """The step ends with this failure, and the program goes on: it has something to tell whoever asked. A refusal is recorded, but is
        no fault of NM's, so the program's log says nothing of it."""
        self.learned |= _ending(error)
        if self.learned["outcome"] == "failed":
            _say_failed(self._program, self.learned)
        return failures.seen(error)


class Book:
    """One program's way into the records file. When the file cannot be written, each line goes to the program's own emergency file,
    which no other program writes, and moves across, in order, once it can."""

    def __init__(self, program: str, database: Database | None, emergency: Path | None):
        self._program, self._database, self._emergency = program, database, emergency
        self._lock, self._apart = threading.RLock(), False
        #: The program's own run is a job, so that what belongs to no turn or request still belongs to something.
        self.run = identifiers.new("job")
        self.event = H34.provides("write", self._event)
        self.outgoing = H35.provides("write", self._outgoing)

    @classmethod
    def in_folder(cls, program: str, folder: Path) -> Book:
        return cls(program, Database(folder / NAME, SHAPE), folder / f"records-emergency-{program.replace(' ', '-')}.jsonl")

    def close(self) -> None:
        if self._database is not None:
            self._database.close()

    # ------------------------------------------------------------------------------------------------------- what is recorded ---

    def _event(self, **fields: Any) -> dict[str, Any]:
        self._write("event", fields | {"labels": " ".join(fields.get("labels") or ()) or None})
        return {}

    def _outgoing(self, **fields: Any) -> dict[str, Any]:
        number = identifiers.new("sending")
        self._write("outgoing", fields | {"number": number, "sources": " ".join(fields.get("sources") or ()) or None})
        return {"number": number}

    @contextmanager
    def step(self, name: str, *, part: str, bound: int, belongs_to: str | None = None, **about: Any) -> Iterator[Step]:
        """Records a step's start, and its end however it ends. An error passes on, with its code in the end of the step."""
        about = {"belongs_to": belongs_to or self.run, "step": name, "part": part} | about
        one = Step(identifiers.new("event"), self._program, {"outcome": "done"})
        self.event(event=one.event, edge="start", bound=bound, **about)
        with self._to_its_end(one, about):
            yield one

    @contextmanager
    def look(self, name: str, *, part: str, belongs_to: str | None = None, **about: Any) -> Iterator[Step]:
        """A look for news (DR-025). It is recorded as one event, its end, when whoever looks says `ends(outcome="done")`, because there is
        news, or when it fails. Otherwise it leaves nothing: NM looks all day, and the records would hold little else."""
        one = Step(identifiers.new("event"), self._program, {})
        with self._to_its_end(one, {"belongs_to": belongs_to or self.run, "step": name, "part": part} | about):
            yield one

    @contextmanager
    def _to_its_end(self, one: Step, about: dict[str, Any]) -> Iterator[None]:
        begun = clock.running_seconds()
        try:
            yield
        except BaseException as error:
            one.learned |= _ending(error)
            raise
        finally:
            if one.learned:
                took = round((clock.running_seconds() - begun) * 1000)
                self.event(event=one.event, edge="end", took=took, **about, **one.learned)

    def record_failure(self, error: BaseException, *, part: str, step: str = "run", belongs_to: str | None = None,
                       **about: Any) -> failures.Seen:
        ending = _ending(error)
        _say_failed(self._program, ending)
        self.event(event=identifiers.new("event"), edge="end", belongs_to=belongs_to or self.run, step=step, part=part, **about, **ending)
        return failures.seen(error)

    # ------------------------------------------------------------------------------------------------------------ how it is kept ---

    def _write(self, table: str, fields: dict[str, Any]) -> None:
        if self._database is None:
            return
        line = {"at": clock.written(clock.now()), "code_version": CODE_VERSION}
        line |= {name: one for name, one in fields.items() if one is not None}
        with self._lock:
            try:
                with self._database.writing() as db:
                    waiting = self._set_apart()
                    for which, row in [*waiting, (table, line)]:
                        # A line that is already there was moved across just before a crash, and is the same line.
                        db.execute(f"INSERT OR IGNORE INTO {which} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                                   tuple(row.values()))
            except Failure as failure:
                self._set_one_apart(table, line, failure)
                return
            if waiting:
                self._emergency.unlink()
                self._apart = False
                say(self._program, f"the records file can be written again; {len(waiting)} lines have moved across")

    def _set_apart(self) -> list[tuple[str, dict[str, Any]]]:
        if not self._emergency.exists():
            return []
        # Every whole line ends with a line break. What comes after the last one was cut off as it was written.
        lines = self._emergency.read_bytes().split(b"\n")[:-1]
        return [(one["table"], one["row"]) for one in map(json.loads, lines)]

    def _set_one_apart(self, table: str, line: dict[str, Any], failure: Failure) -> None:
        lines = [(table, line)]
        if not self._apart:
            say(self._program, f"FAILED records.unwritable ({failure.code}): lines go to this program's emergency file")
            seen = failures.seen(failure.__cause__ or failure)
            lines.insert(0, ("event", {
                "at": line["at"], "code_version": CODE_VERSION, "event": identifiers.new("event"), "edge": "end", "belongs_to": self.run,
                "step": "H34 write", "part": "records", "outcome": "failed", "code": "records.unwritable", "error": seen.kind,
                "place": seen.place}))
            self._cut_off_what_is_not_whole()
        with open(self._emergency, "ab") as file:
            file.write("".join(json.dumps({"table": which, "row": row}) + "\n" for which, row in lines).encode("utf-8"))
            file.flush()
            os.fsync(file.fileno())
        self._apart = True

    def _cut_off_what_is_not_whole(self) -> None:
        """A crash can leave part of a line at the end. It was never reported as written, and the next line must not join it."""
        if self._emergency.exists():
            kept = self._emergency.read_bytes()
            whole = kept.rfind(b"\n") + 1
            if whole < len(kept):
                os.truncate(self._emergency, whole)
