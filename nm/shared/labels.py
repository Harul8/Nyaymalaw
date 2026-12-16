"""Labels (docs/03_design/shared.md, section 3): the short names by which agents cite a matter's sources.

This file knows only the form of a label. Which source a label stands for is kept in the matter's own register, and only code gives
labels out.
"""
from __future__ import annotations

import re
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
