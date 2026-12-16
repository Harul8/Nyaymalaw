"""Labels (docs/03_design/shared.md, section 3): the short names by which agents cite a matter's sources.

This file knows only the form of a label. Which source a label stands for is kept in the matter's own register, and only code gives
labels out.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

#: Each kind of label, and what it stands for.
KINDS = {
    "D": "a page of the advocate's papers",
    "M": "a message in the conversation",
    "P": "a provision in the held library",
    "J": "a passage of a judgment in the held library",
    "S": "a passage of a document the advocate supplied as law",
    "X": "a dispute",
    "W": "a web page or search result the advocate asked for",
    "C": "a date or amount worked out by code",
}
#: Papers, judgments and admitted documents have pages or paragraphs, so their labels have a second number.
WITH_A_PLACE = frozenset("DJS")

_NUMBER = r"[1-9][0-9]*"
#: A page is a number. A paragraph is whatever the judgment numbers it: 17, 17A, 17.2.
_PLACE = r"[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*"
_FORM = re.compile(rf"([DMPJSXWC])({_NUMBER})(?:\.({_PLACE}))?")


@dataclass(frozen=True)
class Label:
    kind: str
    number: int
    place: str | None = None

    def __str__(self) -> str:
        return f"{self.kind}{self.number}" + (f".{self.place}" if self.place else "")


def read(text: object) -> Label | None:
    """The label this text is, or None if it is not one, exactly and whole."""
    form = _FORM.fullmatch(text) if isinstance(text, str) else None
    if form is None:
        return None
    kind, number, place = form.groups()
    if (place is not None) != (kind in WITH_A_PLACE) or (kind == "D" and not re.fullmatch(_NUMBER, place)):
        return None
    return Label(kind, int(number), place)


# ------------------------------------------------------------------------------------------------------- labels in what is written ---

#: Square brackets that begin as a label does. One pair can hold several: [J4.17, J4.18].
_CITING = re.compile(r"\[\s*([DMPJSXWC][0-9][^\[\]\n]*)\]")
_BETWEEN = re.compile(r"\s*(?:[,;&]|\band\b)\s*")


@dataclass(frozen=True)
class Citing:
    """One pair of brackets in a text, and what is cited in it. `misread` holds whatever there is not a label."""
    start: int
    end: int
    cites: tuple[str, ...]
    misread: tuple[str, ...]


def cited_in(text: str) -> Iterator[Citing]:
    """Where a text cites its sources (docs/03_design/shared.md, section 3). Code's checks, the page and export all read it with this."""
    for found in _CITING.finditer(text):
        inside = [one for one in _BETWEEN.split(found[1].strip()) if one]
        yield Citing(found.start(), found.end(), tuple(one for one in inside if read(one)), tuple(one for one in inside if not read(one)))
