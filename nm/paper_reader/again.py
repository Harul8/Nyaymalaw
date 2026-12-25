"""CR-05: comparing what NM kept of a page, or of a part of a recording, with a second look at the original.

Code compares words and figures here, and judges no meaning. Whether a detail matters to the advice is for the lead and the independent
reader, who are told of every difference.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from nm.shared.projection import dates_named

#: The page reader's own marks for what it could not read, or was not sure of (page_reader.md).
_MARKS = re.compile(r"\[(?:\?|unreadable)\]")
_DOUBT = re.compile(r"[ \t]*\[\?\]")
#: A hyphen that breaks a word at a line's end, and a comma inside a figure (4,85,000), are no part of either.
_BROKEN = re.compile(r"(?<=[^\W\d_])-[ \t]*\n\s*(?=[^\W\d_])")
_INSIDE = re.compile(r"(?<=\d),(?=\d)")
#: How many words are shown either side of a difference, so that its place can be found.
NEAR = 4


@dataclass(frozen=True)
class Settled:
    """What a second look came to: the reading that takes the first one's place, where the first was wrong, and what can still be read in
    more than one way."""
    text: str | None = None
    doubts: tuple[str, ...] = ()


def spelt(characters: str) -> str:
    """A detail that was spelt out, one character at a time, written as it stands. A model sees each character of a name far better than it
    writes the name, which it tends to give the spelling it expects (measured on 23 December 2026). Only that needs this: it can go once a
    model writes such a name as it stands."""
    parts = (part.split() for part in re.split(r"\s{2,}", characters.strip()))
    return " ".join(("" if all(map(_is_one, part)) else " ").join(part) for part in parts)


def _is_one(piece: str) -> bool:
    """Whether this is a single character, with the vowel signs and joined consonants that Indian scripts write around it."""
    return sum(unicodedata.category(one)[0] not in "MC" for one in piece) < 2 or any(unicodedata.combining(one) == 9 for one in piece)


def read_by_model(page: dict[str, Any]) -> str | None:
    """The kind of original that a model wrote this out from: a page's picture, or a recording. None where code read the words itself, or
    where the words typed into the file bear out all that was read."""
    if "waiting" in page or page.get("typed"):
        return None
    return "recording" if "start_frame" in page else "page" if (page.get("image") or "").startswith("/9j/") else None


def compared_page(kept: str, seen: list[dict[str, str]], fresh: str | None = None, elsewhere: Iterable[str] = ()) -> Settled | None:
    """`seen` is every detail that a second look at the page spelt out, without sight of `kept`. Where the two do not agree, only a `fresh`
    reading of the whole page can settle it, and None asks for one: the reading that agrees better with the look is then the one kept. Where
    it differs from the first in what the look does not bear out, neither is known to be right, and the place stays in doubt. So does a name
    that the first reading had as the rest of the page has it, or `elsewhere`, which is all else that was sent."""
    if fresh is None and _apart(kept, seen):
        return None
    apart = _apart(kept, seen)
    better = fresh if fresh is not None and _apart(fresh, seen) < apart else None
    now = kept if better is None else better
    known = {part for text in (now, *elsewhere) for part in _parts(text)}
    # Where the first reading is kept, the look has still to bear it out against the fresh one. A place that the look left out, and that the
    # two readings have differently, stays in doubt.
    unsettled = [] if fresh is None or better is not None else [one for one in _changed(kept, fresh) if _apart(one.alone, seen) <= apart]
    return Settled(better, (*(f"{one['what']}: {one['words']} or {one['other']}" for one in seen if one["other"].strip()),
                            *(f"{one['what']}: {one['words']}" for one in _missing(now, seen, broadly=True) if not one["other"].strip()),
                            # The look bears a change out where the first reading, with that change alone, comes closer to it.
                            *(either(*one.shown) for one in _changed(kept, now)
                              if _apart(one.alone, seen) >= apart or _written_so(one.gone - one.new, one.new - one.gone, known)),
                            *(either(*one.shown) for one in unsettled)))


def rests_on(words: str, pages: dict[str, str], named: Iterable[str] = (), said: Iterable[str] = ()) -> set[str]:
    """The pages that some words rest on without naming them: for each date or large figure they give, the first page that writes it. One that a
    page they do name writes, or the advocate's own messages, needs no other page: a date at the foot of every page would else ask for a look
    at all of them."""
    def details(text):
        return dates_named(text) | {one for one in _parts(_INSIDE.sub("", text)) if one.isdecimal() and len(one) > 3 and not 1900 <= int(one) <= 2100}
    left, found = details(words).difference(*map(details, (*said, *(pages[one] for one in named if one in pages)))), set()
    for anchor, page in pages.items():
        if shared := left & details(page):
            found.add(anchor)
            left -= shared
    return found


def as_typed(reading: str, typed: str) -> str | None:
    """A model's reading of a page's picture, where `typed`, the words that the file itself holds for that page, bears out all of it; a word
    that the model misread is put as the file writes it. None where the two are further apart than that. Something on the page may then be
    written by hand or stamped, something typed may be covered, or a figure may differ: only another look at the picture can settle those.

    Of 34 real readings of typed pages, 24 were the file's own words throughout, and the other 10 differed in one name, which the file had
    right each time. A second look at such pages raised three doubts, all of them false (measured on 23 December 2026)."""
    ours, theirs = _words_of(reading), _words_of(typed)
    now, from_file = reading, []
    for what, first, last, start, end in SequenceMatcher(None, [one[2] for one in ours], [one[2] for one in theirs], autojunk=False).get_opcodes():
        if what != "replace":
            continue
        here, there = (ours[first][0], ours[last - 1][1]), typed[theirs[start][0]:theirs[end - 1][1]]
        gone, new = _parts(reading[slice(*here)]), _parts(there)
        # A word may be spelt or broken otherwise. The same letters and figures only marked otherwise are no difference.
        if "".join(gone) != "".join(new) and any(one.isdecimal() for one in gone + new):
            return None
        if gone != new:
            from_file.append((*here, there))
    for begins, ends, words in reversed(from_file):
        now = now[:begins] + words + now[ends:]
    # Every word is there by now, and the reader's doubt of one with it. What it could not read at all stays marked, and needs the picture.
    now = _DOUBT.sub("", now)
    line = _Line(list(_runs(now)))
    whole = Counter(_parts(now)) == Counter(_parts(typed)) and all(line.places(one) for one in map(list, map(_runs, typed.splitlines())) if one)
    return now if whole and not _MARKS.search(now) else None


def _words_of(text: str) -> list[tuple[int, int, tuple[str, ...]]]:
    """Each word or figure of a text as it stands there: where it begins and ends, and its letters and figures alone."""
    return [(one.start(), one.end(), parts) for one in re.finditer(r"\S+", text) if (parts := tuple(_parts(one[0])))]


def compared_recording(kept: str, heard: str, fresh: str | None = None) -> Settled | None:
    """`heard` is the same part of the recording written out again. Where the words differ, a third hearing settles it, and None asks for
    one: the hearing that the others bear out best is kept, and what only it has stays in doubt."""
    texts = [kept, heard, *([fresh] if fresh is not None else [])]
    counts = [Counter(_parts(one)) for one in texts]
    if counts[0] == counts[1]:
        return Settled()
    if fresh is None:
        return None
    every = set().union(*counts)
    alone = [{part for part in every if all(counts[at][part] != other[part] for place, other in enumerate(counts) if place != at)} for at in range(3)]
    best = min(range(3), key=lambda at: len(alone[at]))
    if not counts[best]:
        return Settled(None, ("no words at all, when it was heard again",))
    doubts = dict.fromkeys(either(*one.shown) for at, text in enumerate(texts) if at != best
                           for one in _differences(texts[best], text) if (one.gone | one.new) & alone[best])
    return Settled(texts[best] if best else None, tuple(doubts))


def _written_so(first: set[str], now: set[str], known: set[str]) -> bool:
    """Whether what the first reading had, and a later one has not, is written so in other places too. That is a reason to doubt the change of
    a name, which is written the same way everywhere, and none for a figure: the same figure elsewhere may be about something else."""
    return bool(first) and first <= known and not any(one.isdecimal() for one in first | now)


def either(one: str, other: str) -> str:
    """How a place that can be read in two ways is told."""
    return f'"{one}" or "{other}"'


def put_right(before: str, after: str, doubts: Iterable[str] = ()) -> list[tuple[str, str]]:
    """What a corrected reading changed, as each has it, but for the places still in doubt between the two."""
    return [one.shown for one in _changed(before, after) if not {either(*one.shown), either(*reversed(one.shown))} & set(doubts)]


@dataclass(frozen=True)
class _Difference:
    """One place where two readings of the same original differ: the words and figures that each has there; the place as each has it, with a
    few of the words either side that both have, so that it never shows what another place is about; and the first reading with this one
    place as the other has it."""
    gone: set[str]
    new: set[str]
    shown: tuple[str, str]
    alone: str


def _changed(before: str, after: str) -> list[_Difference]:
    """The differences between two readings. A line that only stands in another place is none."""
    old, new = Counter(_parts(before)), Counter(_parts(after))
    return [one for one in _differences(before, after) if (one.gone | one.new) & set((old - new) + (new - old))]


def _differences(before: str, after: str) -> Iterator[_Difference]:
    """Where two readings differ. The same letters and figures spaced or marked in another way are no difference."""
    ours, theirs = before.split(), after.split()
    runs = SequenceMatcher(None, ["".join(_parts(one)) for one in ours], ["".join(_parts(one)) for one in theirs], autojunk=False).get_opcodes()
    for at, (what, first, last, start, end) in enumerate(runs):
        gone, new = _parts(" ".join(ours[first:last])), _parts(" ".join(theirs[start:end]))
        if what != "equal" and "".join(gone) != "".join(new):
            left = min(NEAR, first - runs[at - 1][1]) if at else 0
            right = min(NEAR, runs[at + 1][2] - last) if at + 1 < len(runs) else 0
            yield _Difference(set(gone), set(new), (" ".join(ours[first - left:last + right]), " ".join(theirs[start - left:end + right])),
                              " ".join([*ours[:first], *theirs[start:end], *ours[last:]]))


def _parts(text: str) -> list[str]:
    """A text's words and figures in their order, whatever their case, spacing and punctuation."""
    return [str(int(one)) if one.isdecimal() else one for one in _runs(text)]


def _runs(text: str) -> Iterator[str]:
    run, before = "", None
    for letter in _INSIDE.sub("", _BROKEN.sub("", unicodedata.normalize("NFKC", _MARKS.sub(" ", text)).casefold())):
        kind = unicodedata.category(letter)
        if kind == "Cf":
            # A joiner inside a word, as Indian scripts use, neither ends the word nor belongs to it.
            continue
        now = "figure" if kind == "Nd" else "word" if kind[0] in "LMN" else None
        if now != before and run:
            yield run
            run = ""
        if now:
            run += str(unicodedata.decimal(letter)) if now == "figure" else letter
        before = now
    if run:
        yield run


class _Line:
    """A reading's words and figures run together, so that a detail is found in it however either is spaced: only where it begins with one of
    them and ends with one, so that no name is found inside another, and no sum inside a larger one."""

    def __init__(self, parts: list[str]):
        self.parts, self._words = parts, "\n".join(parts)
        self._starts, self._ends, at = {}, {}, 0
        for place, part in enumerate(parts):
            self._starts[at], self._ends[at + len(part)] = place, place
            at += len(part) + 1

    def places(self, wanted: list[str]) -> list[range]:
        """Where a detail stands, as the parts it covers. A nought before a figure, as in 09.12.2026, makes no other figure."""
        if not wanted:
            return []
        letters = (["0*" + (one.lstrip("0") or "0")[0], *(one.lstrip("0") or "0")[1:]] if one.isdecimal() else map(re.escape, one) for one in wanted)
        whole = re.compile(r"(?<![^\n])" + r"\n?".join(letter for part in letters for letter in part) + r"(?![^\n])")
        return [range(self._starts[found.start()], self._ends[found.end()] + 1) for found in whole.finditer(self._words)]


def _missing(text: str, seen: list[dict[str, str]], *, broadly: bool = False) -> list[dict[str, str]]:
    """The details that a reading does not hold as they are written, and as often. `broadly` overlooks how they are written: a detail's
    figures stand together in the reading, and each of its longer words somewhere in it."""
    parts = list(_runs(text))
    line, figures = _Line(parts), _Line([one for one in parts if one.isdecimal()])
    listed = Counter(tuple(_parts(one["words"])) for one in seen)
    found = []
    for one in seen:
        wanted = list(_runs(one["words"]))
        if broadly:
            numbers = [part for part in wanted if part.isdecimal()]
            held = (not numbers or figures.places(numbers)) and all(line.places([part]) for part in wanted if not part.isdecimal() and len(part) > 2)
        else:
            held = len(line.places(wanted)) >= listed[tuple(_parts(one["words"]))]
        if wanted and not held:
            found.append(one)
    return found


def _apart(text: str, seen: list[dict[str, str]]) -> int:
    """How far a reading is from a second look: the details it lacks, and the figures it has that the look did not find."""
    line = _Line(list(_runs(text)))
    known = {place for one in seen for places in line.places(list(_runs(one["words"]))) for place in places}
    return len(_missing(text, seen)) + len({part for place, part in enumerate(line.parts) if part.isdecimal() and place not in known})
