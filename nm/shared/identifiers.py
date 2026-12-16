"""Identifiers (docs/03_design/shared.md, section 2): a lowercase word for what the thing is, then a random code.

An identifier is never reused, and means nothing outside NM. It holds no name and no matter detail, so a record that carries only
identifiers carries no matter content.
"""
from __future__ import annotations

import re
import secrets

#: What may have an identifier. A new kind of thing is added here.
WORDS = frozenset({"user", "matter", "entry", "paper", "file", "turn", "step", "job", "event", "call", "request", "session", "hold",
                   "sending"})
#: No 0, 1, l or o, which are misread when an identifier is copied by hand.
_LETTERS = "23456789abcdefghijkmnpqrstuvwxyz"
_LENGTH = 16
_FORM = re.compile(rf"([a-z]+)-([{_LETTERS}]{{{_LENGTH}}})")
_STAGE = re.compile(r"[a-z][a-z-]*")
_ON = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]*")


def new(word: str) -> str:
    """A new identifier, for example `turn-7f3k9q...`. 80 random bits: NM will never make the same one twice."""
    if word not in WORDS:
        raise ValueError(f"NM gives no identifier to a {word!r}")
    return word + "-" + "".join(secrets.choice(_LETTERS) for _ in range(_LENGTH))


def is_identifier(text: object, word: str) -> bool:
    """Whether this is an identifier of that kind of thing."""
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
