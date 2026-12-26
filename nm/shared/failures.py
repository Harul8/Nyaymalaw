"""Failures (tools/failure_catalogue.md): one list of codes, and one kind of error that carries a code.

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
    `numbers` are the counts that the words for the advocate need, such as a paper's pages. They are not recorded.
    `handover`, `field`, `problem` and `remedy` are for a hand-over that did not fit its card. They are written by code, and never
    repeat the value that did not fit, because that may be the words of a matter. `near` is what the library offered in its place."""

    def __init__(self, code: str, *, handover: str | None = None, field: str | None = None, problem: str | None = None,
                 remedy: str | None = None, kind: str | None = None, near: tuple[str, ...] = (), numbers: dict[str, int] | None = None):
        if code not in CODES:
            raise ValueError("unknown failure code")
        self.code, self.kind, self.numbers = code, kind, numbers or {}
        self.handover, self.field, self.problem, self.remedy, self.near = handover, field, problem, remedy, near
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
        return Seen(error.code, error.kind if isinstance(error.kind, str) and error.kind in _KINDS else "Failure", place)
    kind = type(error).__name__ if type(error).__module__ == "builtins" else "OtherError"
    return Seen(UNCLASSIFIED, kind, place)


_KINDS = frozenset("""
    InboxChanged RequestConflict ReceiptUnverified
    Contention ContentionLimit AnswerNotSaved NotReturned
    AccountMail AnotherAccounts AnswerNotUnderstood CannotBeRead CheckValue CodeRefused Common CostNotKnown
    Email EmailAccessForm EmailOrPassword ImportConflict KeyRefused Length MailSignIn Mismatch NoModel NoPageValue
    NotForNM NotLetIn NotReached NotSetUp NothingLeftToSpend OtherOrigin ProviderRefused RegistrationUnavailable
    TheirOwnFault Converter
    PaperDamaged PaperEmpty PaperEncoding PaperKind PaperLocked PaperLong PaperMany PaperPages PaperTogether PaperTrouble PaperTwice
    PaperUnheard PaperWords
""".split())
