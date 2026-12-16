"""Failures (docs/03_design/shared.md, section 5): one list of codes, and one kind of error that carries a code.

A failure never carries words of a matter. What is recorded of an error that has no code is its kind and the place in the code, and
never its message, because a message can quote what caused it.
"""
from __future__ import annotations

import json
import traceback
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Code:
    code: str
    part: str
    meaning: str
    advocate_told: str
    owner_emailed: str
    next: str
    #: `at_once`, `if_it_repeats`, `no`, or `depends` (decided where the failure is raised).
    owner: str


CODES = {code: Code(code, **row)
         for code, row in json.loads(Path(__file__).with_name("failure_codes.json").read_text(encoding="utf-8")).items()}

UNCLASSIFIED = "unclassified"


class Failure(Exception):
    """Something went wrong in a way NM has a code for.

    `kind`, one word, tells apart two cases of one code where the owner is told of them differently.
    `handover`, `field`, `problem` and `remedy` are for a hand-over that did not fit its card. They are written by code, and never
    repeat the value that did not fit, because that may be the words of a matter."""

    def __init__(self, code: str, *, handover: str | None = None, field: str | None = None, problem: str | None = None,
                 remedy: str | None = None, kind: str | None = None):
        if code not in CODES:
            raise ValueError(f"{code!r} is not in the one list of failure codes")
        self.code, self.kind = code, kind
        self.handover, self.field, self.problem, self.remedy = handover, field, problem, remedy
        super().__init__(" ".join(part for part in (code, handover, field and f"field {field}:", problem, remedy) if part))

    @property
    def meaning(self) -> Code:
        return CODES[self.code]


@dataclass(frozen=True)
class Seen:
    """What may be recorded of an error: its code, its kind and its place in NM's code."""
    code: str
    kind: str
    place: str


def _ours(file: Path) -> bool:
    """NM's own file, and not one of the packages kept in the same folder."""
    return file.is_relative_to(ROOT) and not file.relative_to(ROOT).parts[0].startswith(".")


def seen(error: BaseException) -> Seen:
    """What to record of an error. One with no code of its own is `unclassified`."""
    ours = [frame for frame in traceback.extract_tb(error.__traceback__) if _ours(Path(frame.filename).resolve())]
    place = "outside NM's code"
    if ours:
        last = ours[-1]
        place = f"{Path(last.filename).resolve().relative_to(ROOT).as_posix()}:{last.lineno} in {last.name}"
    if isinstance(error, Failure):
        return Seen(error.code, error.kind or type(error).__name__, place)
    return Seen(UNCLASSIFIED, type(error).__name__, place)
