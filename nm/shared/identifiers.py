"""Identifiers (docs/03_design/shared.md, section 2): a lowercase word for what the thing is, then a random code.

An identifier is never reused, and means nothing outside NM. It holds no name and no matter detail, so a record that carries only
identifiers carries no matter content.
"""
from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta

from nm.shared import clock

#: What may have an identifier. A new kind of thing is added here.
WORDS = frozenset({"user", "matter", "entry", "paper", "file", "turn", "step", "job", "event", "call", "request", "session", "hold",
                   "sending", "folder", "feedback"})
#: No 0, 1, l or o, which are misread when an identifier is copied by hand.
_LETTERS = "23456789abcdefghijkmnpqrstuvwxyz"
_LENGTH = 16
_FORM = re.compile(rf"([a-z]+)-([{_LETTERS}]{{{_LENGTH}}})")
_EVENT_TIME_LENGTH = 12
_EVENT_FORM = re.compile(rf"event-([{_LETTERS}]{{{_EVENT_TIME_LENGTH}}})([{_LETTERS}]{{{_LENGTH}}})")
_EPOCH = datetime(1970, 1, 1, tzinfo=clock.INDIA)
_STAGE = re.compile(r"[a-z][a-z-]*")
_ON = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]*")


def new(word: str) -> str:
    """A new identifier, for example `turn-7f3k9q...`. 80 random bits: NM will never make the same one twice."""
    if word not in WORDS:
        raise ValueError(f"NM gives no identifier to a {word!r}")
    random = "".join(secrets.choice(_LETTERS) for _ in range(_LENGTH))
    if word == "event":
        # An occurrence's generation stays in its identity even after its last
        # record has gone. A replay cannot acquire a fresh year by regenerating
        # a receipt, and no per-event tombstones need to outlive the detail.
        elapsed = clock.now() - _EPOCH
        microseconds = (elapsed.days * 86400 + elapsed.seconds) * 1_000_000 + elapsed.microseconds
        if not 0 <= microseconds < 32 ** _EVENT_TIME_LENGTH:
            raise ValueError("event clock is outside the supported generation range")
        generation = "".join(_LETTERS[(microseconds >> (5 * n)) & 31] for n in reversed(range(_EVENT_TIME_LENGTH)))
        return word + "-" + generation + random
    return word + "-" + random


def event_time(event: str) -> datetime | None:
    """The generation of a current H34 occurrence. Legacy references have no generation."""
    form = _EVENT_FORM.fullmatch(event)
    if form is None:
        return None
    microseconds = 0
    for letter in form[1]:
        microseconds = microseconds * 32 + _LETTERS.index(letter)
    return _EPOCH + timedelta(microseconds=microseconds)


def is_identifier(text: object, word: str) -> bool:
    """Whether this is an identifier of that kind of thing."""
    if word == "event" and isinstance(text, str) and _EVENT_FORM.fullmatch(text):
        return True
    form = _FORM.fullmatch(text) if isinstance(text, str) else None
    return form is not None and form[1] == word and word in WORDS


def step_name(belongs_to: str, stage: str, *works_on: str | int) -> str:
    """A step's stable name, built from what the step is and never from when it ran: the turn or job, the stage, and what the step
    works on. A resumed turn knows a finished step again by this name (docs/02_architecture.md, section 7, rule 3)."""
    if not (is_identifier(belongs_to, "turn") or is_identifier(belongs_to, "job")):
        raise ValueError("a step belongs to a turn or a job")
    if not _STAGE.fullmatch(stage):
        raise ValueError("a stage is a lowercase word")
    parts = [str(part) for part in works_on]
    if any(not _ON.fullmatch(part) for part in parts):
        raise ValueError("what a step works on is named by labels and numbers")
    return "/".join([belongs_to, stage, *parts])


def is_step_name(text: object) -> bool:
    if not isinstance(text, str):
        return False
    belongs_to, _, rest = text.partition("/")
    stage, *parts = rest.split("/")
    return bool((is_identifier(belongs_to, "turn") or is_identifier(belongs_to, "job"))
                and _STAGE.fullmatch(stage) and all(_ON.fullmatch(part) for part in parts))
