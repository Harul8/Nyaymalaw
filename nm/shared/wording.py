"""Whether a source writes some words: one comparison for a reply's quotations, the matter board, last days and the calculator (CR-06).

Only letters, figures and their order count. Capitals, spacing, a line's end, punctuation, emphasis and the style of a quotation mark do not,
so that code never takes a true quotation for a changed one because of how a page is set.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Container, Iterable, Iterator
from functools import cached_property
from itertools import accumulate
from typing import Any

#: Words left out where an ellipsis says so, or put in by the writer in square brackets.
_GAP = re.compile(r"\.\s?\.\s?\.|\u2026|\[[^\[\]]*\]")
#: One that stands where a text is parted in two.
_GAP_BESIDE = re.compile(rf"(?:{_GAP.pattern})[ ]?\n|\n[ ]?(?:{_GAP.pattern})")
#: What stands between the parties of a judgment. A 'V.' in capitals is mostly the beginning of somebody's name.
_AGAINST = re.compile(r"\s(?:v|[Vv]s|VS|[Vv]ersus)\.?\s")
#: The number of a paragraph at the head of it.
_ITS_NUMBER = re.compile(r"[\d\u00b7]+[a-z]?")
_FRACTIONS = "\u00bc\u00bd\u00be"
_FIGURES = re.compile(rf"([\d\u00b7{_FRACTIONS}]+)")


class _Kept(dict):
    """What each character counts as: itself, plainly written; nothing; or a gap between two words. Worked out once for each character."""

    def __missing__(self, code: int) -> str:
        one = chr(code)
        kind = unicodedata.category(one)
        self[code] = kept = (one if one in ",.\n" or one in _FRACTIONS
                             else "" if kind == "Cf"
                             # The signs of an Indian script are part of its letters. A raised figure is a note's number, and no part of a word.
                             else unicodedata.normalize("NFKD", one).casefold() if kind[0] in "LM" or kind == "Nd" else " ")
        return kept


_KEPT = _Kept()


def may_be(asked: str, held: str) -> bool:
    """Whether a judgment that the library holds under this name can be the one asked for: for each party that was named, the first word of the one
    name begins that of the other. The library's names can be cut short, misspelt or without their last letter, so code cannot say more. It is asked
    only of a judgment that NM was given, and chooses none (FR-12)."""
    ours, theirs = _parties(asked), _parties(held)
    return bool(ours) and len(ours) <= len(theirs) and all(one.startswith(other) or other.startswith(one) for one, other in zip(ours, theirs))


def _parties(name: str) -> list[str]:
    """The first word of each party in a judgment's name, left without what stands before many names."""
    sides = [[word for word in re.findall(r"[^\W\d_]{3,}", side.casefold()) if word != "the"] for side in _AGAINST.split(name)]
    return [side[0] for side in sides if side]


class Wording:
    """A source's words, made ready once for all that is looked for in them. `printed` is for a text that was put together from printed pages, as the
    library's judgments are: the number of a page or of a note stands in it wherever it fell, in the middle of a sentence too."""

    def __init__(self, words: str, *, printed: bool = False):
        self._run, self._begins, self._lines = _run(words)
        self._anywhere = range(len(self._run) + 1)
        self._words, self._printed = words, printed

    def writes(self, text: str, *, from_a_line: bool = False, to_a_line: bool = False, nothing: bool = False) -> bool:
        """Whether these words stand here, whole and in their order: 'able to pay' is not in 'unable to pay', nor 5 days in 15 days. They can be
        asked for only where they begin a line, or end one. A text without a letter or a figure stands nowhere, unless `nothing` lets it."""
        return self._writes(text, from_a_line=from_a_line, to_a_line=to_a_line, nothing=nothing) or (
            self._printed and not (from_a_line or to_a_line) and self._writes_past_numbers(text))

    def leaves_out(self, text: str) -> str | None:
        """The words after which this text leaves something out without saying so, where the rest of it stands here in its order; or nothing."""
        words = text.split()
        begins = _most(len(words), lambda number: self.writes(" ".join(words[:number]), nothing=True))
        goes_on = _most(len(words), lambda number: self.writes(" ".join(words[-number:]), nothing=True))
        for cut in range(max(1, len(words) - goes_on), min(begins, len(words) - 1) + 1):
            if self.writes(f"{' '.join(words[:cut])} \u2026 {' '.join(words[cut:])}"):
                return " ".join(words[max(0, cut - 5):cut])
        return None

    def _writes_past_numbers(self, text: str) -> bool:
        """The same where only this source has a figure between the words. Each that the text has must stand here too, at its own place."""
        letters, edges, figures = self._apart
        at, parts = 0, list(_pieces(text))
        for part, whole_before, whole_after in parts:
            looked_for, _, its_own = _apart(part)
            while looked_for and (at := letters.find(looked_for, at)) >= 0 and not (
                    (at in edges or not whole_before) and (at + len(looked_for) in edges or not whole_after)
                    and all(_in_order(ones, figures.get(at + place, ())) for place, ones in its_own.items())):
                at += 1
            if not looked_for or at < 0:
                return False
            at += len(looked_for)
        return bool(parts)

    @cached_property
    def _apart(self) -> tuple[str, set[int], dict[int, list[str]]]:
        return _apart(self._words)

    def _writes(self, text: str, *, from_a_line: bool, to_a_line: bool, nothing: bool) -> bool:
        at, parts = 0, list(_parts(text))
        if not parts:
            return nothing
        for number, (part, whole_before, whole_after) in enumerate(parts, 1):
            begins = self._lines if from_a_line and number == 1 else self._begins if whole_before else self._anywhere
            ends = self._lines if to_a_line and number == len(parts) else self._begins if whole_after else self._anywhere
            while (at := self._run.find(part, at)) >= 0 and not (at in begins and self._is_edge(at + len(part), ends)):
                at += 1
            if at < 0:
                return False
            at += len(part)
        return True

    def _is_edge(self, end: int, edges: Container[int]) -> bool:
        # A mark that keeps two numbers apart belongs to neither.
        return end in edges or (self._run[end:end + 1] == "\u00b7" and end + 1 in edges)


def says(text: str) -> bool:
    """Whether these words have a letter or a figure to look for. Dots, and what a writer puts in brackets, have none."""
    return any(_parts(text))


def writes(source: dict[str, Any], text: str, *, printed: bool = False) -> bool:
    """Whether what a label stands for (H23) writes these words, in any wording of it."""
    return any(Wording(one, printed=printed).writes(text) for one in wordings(source))


def from_pages(label: str) -> bool:
    """Whether what this label stands for was put together from printed pages, and has their numbers in it. In a message, a paper or an Act a figure
    is what somebody wrote, and is never passed over."""
    return label.startswith("J")


def runs_over(first: Wording, following: Wording, text: str) -> bool:
    """Whether these words can begin in one page or paragraph and go on in the next: up to the end of a line there, and on from the beginning of
    one here, unless they say that something is left out between. A page's foot and the next one's head can stand between the two parts, so that
    this is for a person to see and nothing that code can be sure of."""
    words = text.split()

    def breaks(before: list[str], after: list[str]) -> bool:
        broken = not _GAP_BESIDE.search(f"{' '.join(before)}\n{' '.join(after)}")
        return first.writes(" ".join(before), to_a_line=broken, nothing=True) and following.writes(" ".join(after), from_a_line=broken, nothing=True)

    begins = _most(len(words), lambda number: first.writes(" ".join(words[:number]), nothing=True))
    goes_on = _most(len(words), lambda number: following.writes(" ".join(words[-number:]), nothing=True))
    if begins + goes_on == len(words) - 1:
        # The break can part a word, as one line's end does with a hyphen.
        parted = words[begins]
        return any(breaks([*words[:begins], parted[:place]], [parted[place:], *words[begins + 1:]]) for place in range(1, len(parted)))
    return any(breaks(words[:cut], words[cut:]) for cut in range(max(1, len(words) - goes_on), min(begins, len(words) - 1) + 1))


def _most(many: int, written: Callable[[int], bool]) -> int:
    """How many words, up to all of them, are written where fewer always are too."""
    low = 0
    while low < many:
        middle = (low + many + 1) // 2
        low, many = (middle, many) if written(middle) else (low, middle - 1)
    return low


def wordings(source: dict[str, Any]) -> list[str]:
    """Every wording of a source: its own, how a doubtful place in it may also read (CR-05), and its rendering in English."""
    return [source["words"], *source.get("readings", ()), *([source["translation"]["english"]] if source.get("translation") else ())]


def _run(text: str) -> tuple[str, set[int], set[int]]:
    """The letters and figures of a text in one run, where its words begin, and where its lines do, with or without their own number."""
    lines = _lines(text)
    begins = [0, *accumulate(len(word) for line in lines for word in line)]
    first = [0, *accumulate(map(len, lines))]
    return ("".join(word for line in lines for word in line), set(begins),
            {begins[place] for place in first} | {begins[place + 1] for place, line in zip(first, lines, strict=False) if line and _ITS_NUMBER.fullmatch(line[0])})


def _apart(text: str) -> tuple[str, set[int], dict[int, list[str]]]:
    """The letters of a text in one run, where a word or a figure begins or ends in it, and the figures that stand at each place in it, each whole."""
    letters, edges, figures, at = [], {0}, defaultdict(list), 0
    for word in (word for line in _lines(text) for word in line):
        for place, piece in enumerate(_FIGURES.split(word)):
            if place % 2:
                figures[at].append(piece.strip("\u00b7"))
            else:
                letters.append(piece)
                at += len(piece)
            edges.add(at)
    return "".join(letters), edges, figures


def _in_order(ones: Iterable[str], among: Iterable[str]) -> bool:
    among = iter(among)
    return all(one in among for one in ones)


def _lines(text: str) -> list[list[str]]:
    """The words of each line of a text, plainly written. Two numbers side by side are kept apart, as the two parts of 1.5 are, or 15 would be read in
    either; the commas inside 4,85,000 part nothing."""
    text = re.sub(r"(?<=\d),(?=\d)", "", text.translate(_KEPT))
    text = re.sub(r"(?<=\d)\.(?=\d)", "\u00b7", text)
    text = re.sub(r"(?<=\d)[ .\n]+(?=\d)", lambda gap: "\u00b7\n" if "\n" in gap[0] else "\u00b7 ", text)
    return [line.split() for line in text.replace(",", " ").replace(".", " ").split("\n")]


def _parts(text: str) -> Iterator[tuple[str, bool, bool]]:
    """What must be found of a quotation, a gap apart, and whether each side of it is the edge of a word."""
    return ((run, before, after) for piece, before, after in _pieces(text) if (run := _run(piece)[0]))


def _pieces(text: str) -> Iterator[tuple[str, bool, bool]]:
    """A quotation cut at its gaps. A side of a piece is no edge of a word where the writer has changed a letter in brackets, as in '[T]he'."""
    ends = [0, *(place for gap in _GAP.finditer(text) for place in gap.span()), len(text)]
    for start, end in zip(ends[::2], ends[1::2], strict=True):
        if _run(text[start:end])[0]:
            yield (text[start:end], not (start and text[start - 1] == "]" and text[start].isalnum()),
                   not (end < len(text) and text[end] == "[" and text[end - 1].isalnum()))
