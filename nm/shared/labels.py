"""Labels (docs/03_design/shared.md, section 3): the short names by which agents cite a matter's sources.

This file knows only the form of a label. Which source a label stands for is kept in the matter's own register, and only code gives
labels out.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterator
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


def following(one: Label) -> Label | None:
    """The label of the page, paragraph or passage that comes after this one by its number, whether or not there is any."""
    before, dot, number = (one.place or "").rpartition(".")
    return Label(one.kind, one.number, f"{before}{dot}{int(number) + 1}") if number.isdecimal() else None


# ------------------------------------------------------------------------------------------------------- labels in what is written ---

_WRITTEN = re.compile(rf"(?<![\w.]){_FORM.pattern}(?!\w)")


def named_in(text: str) -> tuple[str, ...]:
    """Each label that some words name, in brackets or not, once and in their order: 'clause 3 of D2.1, with P1' names D2.1 and P1."""
    return tuple(dict.fromkeys(found[0] for found in _WRITTEN.finditer(text) if read(found[0])))


#: Square brackets that begin as a label does. One pair can hold several, [J4.17, J4.18], and words beside them, [D1.1, paragraph 4].
_CITING = re.compile(r"\[\s*([DMPJSXWC][0-9][^\[\]\n]*)\]")
_DASHES = "\u2010-\u2015-"
#: One label, or a run from one to another: J11.36\u2013J11.39, P32-33, J44.62 to 63.
_RUN = re.compile(rf"(?<![\w.])([DMPJSXWC]{_NUMBER}(?:\.{_PLACE})?)(?:\s*(?:[{_DASHES}]|\bto\b)\s*([DMPJSXWC]{_NUMBER}(?:\.{_PLACE})?|[0-9]+))?(?!\w)")
#: What is written as a label is, and is not one.
_NO_LABEL = re.compile(r"(?<![\w.])[DMPJSXWC][0-9](?:[\w.]*\w)?")
_ONLY_JOINS = re.compile(rf"(?:[\s,;&/(){_DASHES}]|\band\b)*")
#: A run longer than this is known by its two ends alone.
_LONGEST_RUN = 200


@dataclass(frozen=True)
class Citing:
    """One pair of brackets in a text, and what is cited in it. `cites` holds each label written there, and `misread` whatever is written as
    a label is and is not one. `parts` is all of it in its order: the words beside the labels, and the labels at each place, with those that a
    run takes in between its two ends. The writer did not name these, so one of them may not be held."""
    start: int
    end: int
    cites: tuple[str, ...]
    misread: tuple[str, ...]
    parts: tuple[str | tuple[str, ...], ...] = ()

    @property
    def labels(self) -> tuple[str, ...]:
        return tuple(label for part in self.parts if not isinstance(part, str) for label in part)

    def written(self, mark: Callable[[str], str], between: str = "") -> str:
        """The citation without its brackets, each label as `mark` gives it, and the words that stand beside them kept."""
        shown = [part if isinstance(part, str) else between.join(filter(None, map(mark, part))) for part in self.parts]
        if all(_ONLY_JOINS.fullmatch(part) for part in self.parts if isinstance(part, str)):
            return between.join(one for part, one in zip(self.parts, shown, strict=True) if one and not isinstance(part, str))
        return "".join(shown).strip(" ,;")


def cited_in(text: str) -> Iterator[Citing]:
    """Where a text cites its sources (docs/03_design/shared.md, section 3). Code's checks, the page and export all read it with this."""
    for found in _CITING.finditer(text):
        cites, misread, parts, at = [], [], [], 0
        for run in _RUN.finditer(found[1]):
            first, last = run[1], _end_of(run[1], run[2])
            parts += [found[1][at:run.start()], tuple(one for one in (first, *_inside(first, last), last) if read(one))]
            at = run.end()
            for one in filter(None, (first, last)):
                (cites if read(one) else misread).append(one)
        parts.append(found[1][at:])
        for place, part in enumerate(parts):
            if isinstance(part, str):
                misread += _NO_LABEL.findall(part)
                parts[place] = _NO_LABEL.sub("", part)
            elif parts[place - 1].endswith("(") and parts[place + 1].startswith(")"):
                parts[place - 1], parts[place + 1] = parts[place - 1][:-1], parts[place + 1][1:]
        yield Citing(found.start(), found.end(), tuple(dict.fromkeys(cites)), tuple(misread), tuple(part for part in parts if part))


def rewritten(text: str, mark: Callable[[str], str], between: str = "") -> str:
    """A text with each of its citations as `mark` gives its labels. One that comes to nothing goes with the space before it."""
    for one in reversed(list(cited_in(text))):
        now = one.written(mark, between)
        text = (text[:one.start] if now else text[:one.start].rstrip(" ")) + now + text[one.end:]
    return text


def left_out(text: str) -> str:
    """A text without its citations, for words that come with no sources of their own to open."""
    for one in reversed(list(cited_in(text))):
        text = text[:one.start].rstrip(" ") + text[one.end:]
    return text


def _end_of(first: str, last: str | None) -> str | None:
    """The whole label at the end of a run, where only its last number is written: J44.62 to 63."""
    if last is None or not last.isdigit():
        return last
    return re.sub(r"[0-9A-Za-z]+$" if "." in first else r"[0-9]+$", last, first)


def _inside(first: str, last: str | None) -> tuple[str, ...]:
    """The labels between the two ends of a run, where they are plain numbers. Supplied law is relied on only as it is named."""
    one, other = read(first), read(last)
    if one is None or other is None or one.kind != other.kind or one.kind == "S":
        return ()
    if one.kind in WITH_A_PLACE:
        if one.number != other.number or not (one.place.isdecimal() and other.place.isdecimal()):
            return ()
        begins, ends, label = int(one.place), int(other.place), lambda number: Label(one.kind, one.number, str(number))
    else:
        begins, ends, label = one.number, other.number, lambda number: Label(one.kind, number)
    return tuple(str(label(number)) for number in range(begins + 1, ends)) if ends - begins <= _LONGEST_RUN else ()
