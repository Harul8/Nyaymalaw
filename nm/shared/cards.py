"""Cards (docs/03_design/shared.md, sections 6 and 7): what passes between two parts, written once and checked on both sides.

A card belongs to the part that provides it, and is written in that part's `cards.py`. The provider wraps its function with
`card.provides`, and the caller wraps the same function with `card.uses`, so what is sent is checked before it leaves and again when
it arrives.

Strict fields are the ones code acts on, and are checked exactly. A free field holds what a person or a model wrote. It is never
checked for its form, only that it is text.
"""
from __future__ import annotations

import calendar
import functools
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from nm.shared import identifiers, labels
from nm.shared.failures import CODES, Failure

# ------------------------------------------------------------------------------------------------- what a field may hold ---


@dataclass(frozen=True)
class Kind:
    """What a field may hold. `problem` gives what is wrong with a value, or None. It never repeats the value: that could be the
    words of a matter, and a refusal is recorded."""
    says: str
    problem: Callable[[Any], str | None]
    strict: bool = True
    #: The same as a JSON Schema, for a model that fills the field in. Text, unless it is said here to be something else.
    schema: Mapping[str, Any] = field(default_factory=lambda: {"type": "string"})


def _kind(says: str, fits: Callable[[Any], bool], *, strict: bool = True, **schema: Any) -> Kind:
    return Kind(says, lambda value: None if fits(value) else f"it is not {says}", strict, {"type": "string", **schema})


def identifier(*words: str) -> Kind:
    unknown = set(words) - identifiers.WORDS
    if unknown or not words:
        raise ValueError(f"no identifier is given to {sorted(unknown)}")
    return _kind("an identifier of " + " or ".join(f"{'an' if word[0] in 'aeiou' else 'a'} {word}" for word in words),
                 lambda value: any(identifiers.is_identifier(value, word) for word in words))


def step_name() -> Kind:
    return _kind("a step's stable name", identifiers.is_step_name)


def label(*kinds: str) -> Kind:
    if not kinds or not set(kinds) <= set(labels.KINDS):
        raise ValueError("a label's kind is one letter from the list")

    def fits(value: Any) -> bool:
        read = labels.read(value)
        return read is not None and read.kind in kinds
    return _kind("a label of " + " or ".join(labels.KINDS[kind] for kind in kinds), fits)


def named_by_label(*kinds: str) -> Kind:
    """What names one or more sources by such labels, alone or among other words. Who receives it finds there the one it needs."""
    alone = label(*kinds)
    return _kind(alone.says, lambda value: isinstance(value, str) and any(alone.problem(one) is None for one in labels.named_in(value)))


def one_of(*options: str) -> Kind:
    return _kind("one of: " + ", ".join(options), lambda value: isinstance(value, str) and value in options, enum=list(options))


def failure_code() -> Kind:
    return _kind("a code from the one list of failures", lambda value: isinstance(value, str) and value in CODES)


def whole_number(least: int = 0, most: int | None = None) -> Kind:
    says = f"a whole number of at least {least}" + (f" and at most {most}" if most is not None else "")
    return _kind(says, lambda value: type(value) is int and value >= least and (most is None or value <= most), type="integer", minimum=least,
                 **({"maximum": most} if most is not None else {}))


def yes_or_no() -> Kind:
    return _kind("yes or no", lambda value: type(value) is bool, type="boolean")


def moment() -> Kind:
    return _kind("a moment with its offset from UTC", lambda value: isinstance(value, datetime) and value.utcoffset() is not None)


def fingerprint() -> Kind:
    return _kind("a fingerprint (SHA-256, in 64 characters)",
                 lambda value: isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None)


def written_as(says: str, pattern: str) -> Kind:
    """Something code writes in one set way, such as a model's name."""
    form = re.compile(pattern)
    return _kind(says, lambda value: isinstance(value, str) and form.fullmatch(value) is not None)


def day_given(text: Any) -> date | None:
    """The day that is given in the one way every part writes it, or None. No day is ever read out of words."""
    if not isinstance(text, str) or not re.fullmatch(r"[0-8][0-9]{3}-[0-9]{2}-[0-9]{2}", text):
        return None
    year, month, day = map(int, text.split("-"))
    return date(year, month, day) if year and 1 <= month <= 12 and 1 <= day <= calendar.monthrange(year, month)[1] else None


def a_day() -> Kind:
    """One day of the calendar. A model that fills it in is held to the one way of writing it."""
    return _kind("a date written YYYY-MM-DD", lambda value: day_given(value) is not None, pattern="^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def a_figure() -> Kind:
    """One number in plain digits. It stays as it is written, so that no part of an amount is lost."""
    form = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
    return _kind("a number in plain digits, such as 1250000 or 36.5", lambda value: isinstance(value, str) and form.fullmatch(value) is not None,
                 pattern=r"^-?[0-9]+(\.[0-9]+)?$")


def either(*kinds: Kind) -> Kind:
    says = " or ".join(kind.says for kind in kinds)
    return Kind(says, lambda value: None if any(kind.problem(value) is None for kind in kinds) else f"it is not {says}",
                all(kind.strict for kind in kinds))


def some_bytes() -> Kind:
    return _kind("bytes", lambda value: isinstance(value, bytes))


def words() -> Kind:
    """A free field: what a person or a model wrote."""
    return _kind("text", lambda value: isinstance(value, str), strict=False)


def many(kind: Kind) -> Kind:
    def problem(value: Any) -> str | None:
        if not isinstance(value, (list, tuple)):
            return "it is not a list"
        for place, item in enumerate(value, 1):
            wrong = kind.problem(item)
            if wrong:
                return f"in item {place}, {wrong}"
        return None
    return Kind(f"a list, each item {kind.says}", problem, kind.strict, {"type": "array", "items": kind.schema})


def group(**fields: Field) -> Kind:
    def problem(value: Any) -> str | None:
        wrong = first_problem(fields, value)
        return f"in {wrong[0]}, {wrong[1]}" if wrong and wrong[0] else wrong[1] if wrong else None
    return Kind("a record with " + ", ".join(fields), problem, any(f.kind.strict for f in fields.values()), schema_of(fields))


# ------------------------------------------------------------------------------------------------------------------ fields ---


@dataclass(frozen=True)
class Field:
    kind: Kind
    #: What the field is, in plain words. When the card is given to a model as a tool, the model reads this.
    means: str
    required: bool = True
    example: Any = None


def required(kind: Kind, means: str, example: Any = None) -> Field:
    return Field(kind, means, True, example)


def optional(kind: Kind, means: str, example: Any = None) -> Field:
    return Field(kind, means, False, example)


def schema_of(fields: Mapping[str, Field]) -> dict[str, Any]:
    """The fields as a JSON Schema, for a model to fill in. A provider that holds its model to a schema wants every field given, so one that
    may be left out may be null instead."""
    def one_field(one: Field) -> dict[str, Any]:
        schema = {**one.kind.schema, "description": one.means + (f" For example: {one.example}" if one.example is not None else "")}
        if not one.required:
            schema["type"] = [schema["type"], "null"]
            if "enum" in schema:
                schema["enum"] = [*schema["enum"], None]
        return schema
    return {"type": "object", "additionalProperties": False, "required": list(fields),
            "properties": {name: one_field(one) for name, one in fields.items()}}


def first_problem(fields: Mapping[str, Field], values: Any) -> tuple[str, str] | None:
    """The first field that does not fit, and why; or None when all fit."""
    if not isinstance(values, Mapping):
        return "", "it is not a record of fields"
    for name in values:
        if name not in fields:
            # An unknown key can itself contain private text.
            return "an unrecognised field", "the card has no such field"
    for name, one in fields.items():
        if values.get(name) is None:
            if one.required:
                return name, "it is missing"
            continue
        wrong = one.kind.problem(values[name])
        if wrong:
            return name, wrong
    return None


# ------------------------------------------------------------------------------------------------------------------- cards ---


@dataclass(frozen=True)
class Task:
    """One thing a card can be asked to do: what goes in, and what comes out."""
    does: str
    takes: Mapping[str, Field]
    gives: Mapping[str, Field]


@dataclass(frozen=True)
class Card:
    number: str
    name: str
    provided_by: str
    used_by: str
    purpose: str
    tasks: Mapping[str, Task]
    failures: tuple[str, ...]
    side_effects: str
    #: The most seconds one call may take.
    bound: float
    version: int = 1
    _known: frozenset[str] = field(init=False, default=frozenset(), repr=False)

    def __post_init__(self):
        unlisted = [code for code in self.failures if code not in CODES]
        if unlisted:
            raise ValueError(f"{self.number} names codes that are not in the one list: {unlisted}")
        if not re.fullmatch(r"H[1-9][0-9]*", self.number):
            raise ValueError("a card's number is H and a number, as in docs/03_design/handovers.md")
        object.__setattr__(self, "_known", frozenset(self.failures) | {"handover.refused"})

    def _check(self, task: str, side: str, fields: Mapping[str, Field], values: Any) -> None:
        wrong = first_problem(fields, values)
        if wrong:
            name, problem = wrong
            fits = fields.get(name)
            remedy = f"Give {fits.kind.says}" + (f", for example {fits.example!r}" if fits.example is not None else "") + "." \
                if fits else f"The fields are: {', '.join(fields) or 'none'}."
            raise Failure("handover.refused", handover=f"{self.number} {task}, {side}", field=name or None, problem=problem,
                          remedy=remedy)

    def _wrapped(self, task: str, function: Callable[..., Mapping[str, Any]]) -> Callable[..., dict[str, Any]]:
        one = self.tasks[task]

        @functools.wraps(function)
        def checked(**values: Any) -> dict[str, Any]:
            self._check(task, "what goes in", one.takes, values)
            answer = function(**values)
            self._check(task, "what comes out", one.gives, answer)
            return dict(answer)
        checked.card = (self.number, self.version, task)
        return checked

    def provides(self, task: str, function: Callable[..., Mapping[str, Any]]) -> Callable[..., dict[str, Any]]:
        """The provider's side: its function, checked against the card. A failure the card does not name is the provider's
        mistake, and is passed on as it is, so that it is recorded with its place."""
        return self._wrapped(task, function)

    def uses(self, task: str, function: Callable[..., Mapping[str, Any]]) -> Callable[..., dict[str, Any]]:
        """The caller's side: the same function, checked again. The two sides must hold the same version of the card."""
        theirs = getattr(function, "card", None)
        if theirs != (self.number, self.version, task):
            raise Failure("handover.refused", handover=f"{self.number} {task}", problem="the two sides do not hold the same card",
                          remedy=f"Both sides must use version {self.version} of {self.number}.")
        return self._wrapped(task, function)

    def names(self, failure: Failure) -> bool:
        """Whether the card says that this failure can happen."""
        return failure.code in self._known
