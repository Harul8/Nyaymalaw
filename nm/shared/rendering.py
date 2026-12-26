"""How the light marks in a draft are read (docs/03_design/shared.md, section 9), for the file that is made and for its read-back.

The page reads the same marks in `nm/web_page/files/reply.js`. A mark that is not understood stays in the words as it was written.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, replace

from nm.shared.hidden import without_hidden

_HEADING = re.compile(r"(#{1,6})\s+(.*\S)\s*")
_ITEM = re.compile(r"(\s*)(?:[-*+]|([0-9]+)([.)]))\s+(.*\S)\s*")
_ROW = re.compile(r"\s*\|(.*)\|\s*")
_RULE = re.compile(r"(?=.*-)[\s|:-]+")
_APART = re.compile(r"\s*>\s?")
_EMPHASIS = re.compile(r"\*\*(?=\S)(?P<bold>.+?)(?<=\S)\*\*(?!\*)|(?<![A-Za-z0-9_*])\*(?=[^\s*])(?P<italic>.+?)(?<=[^\s*])\*(?![A-Za-z0-9_*])")
_BRACKETS = re.compile(r"\[(?:[^\[\]\n]|\[[^\[\]\n]*\])*\]")
#: Brackets that a quotation or a citation has of its own: a year, a letter that was altered, and "sic". There is nothing to fill in.
_NOT_A_BLANK = re.compile(r"\[(?:[12][0-9]{3}|sic|[A-Za-z](?=\]\w))\]", re.I)
#: What stands before an item of a list without numbers, in Word and on paper.
BULLET = "\u2022"
#: Word counts further, but a longer number at the start of a line is a year or a reference, and no place in a list.
_LAST_NUMBER = 999
_DEEPEST = 8


@dataclass(frozen=True)
class Run:
    text: str
    bold: bool = False
    italic: bool = False
    blank: bool = False


@dataclass(frozen=True)
class Block:
    """One paragraph or one table. `series` says which list an item belongs to: Word counts each on its own."""
    kind: str  # heading, paragraph, bullet, number, quotation, table, space
    runs: tuple[Run, ...] = ()
    level: int = 0
    number: int = 0
    closing: str = ""
    series: int = 0
    rows: tuple[tuple[tuple[Run, ...], ...], ...] = ()
    headed: bool = False
    #: Whether the next line follows it with no empty line between, as the lines of an address do.
    joined: bool = False

    @property
    def words(self) -> str:
        return "".join(run.text for run in self.runs)

    @property
    def shown(self) -> str:
        """What a reader sees, with the number or bullet that Word itself puts there."""
        if self.kind == "table":
            return "\n".join("\t".join("".join(run.text for run in cell) for cell in row) for row in self.rows)
        before = f"{self.number}{self.closing} " if self.kind == "number" else BULLET + " " if self.kind == "bullet" else ""
        return before + self.words


def _emphasised(text: str, bold: bool = False, italic: bool = False) -> Iterator[Run]:
    at = 0
    for found in _EMPHASIS.finditer(text):
        if found.start() > at:
            yield Run(text[at:found.start()], bold, italic)
        strong = found["bold"] is not None
        yield from _emphasised(found["bold"] if strong else found["italic"], bold or strong, italic or not strong)
        at = found.end()
    if at < len(text):
        yield Run(text[at:], bold, italic)


def inline(text: str) -> tuple[Run, ...]:
    """The words of one line without the marks for bold and italics, and with each blank set apart."""
    runs = list(_emphasised(text))
    whole = "".join(run.text for run in runs)
    blanks = [found.span() for found in _BRACKETS.finditer(whole) if not _NOT_A_BLANK.match(whole, found.start())]
    cuts = sorted({place for span in blanks for place in span})
    parts, at = [], 0
    for run in runs:
        ends = at + len(run.text)
        for start, stop in zip([at, *(cut for cut in cuts if at < cut < ends)], [*(cut for cut in cuts if at < cut < ends), ends], strict=True):
            parts.append(replace(run, text=whole[start:stop], blank=any(first <= start < last for first, last in blanks)))
        at = ends
    return tuple(parts)


def _table(rows: list[str]) -> Block:
    headed = len(rows) > 1 and bool(_RULE.fullmatch(rows[1]))
    cells = [[inline(cell.strip()) for cell in _ROW.fullmatch(row)[1].split("|")] for row in rows[:1] + rows[2 if headed else 1:]]
    widest = max(map(len, cells))
    return Block("table", rows=tuple(tuple(row + [()] * (widest - len(row))) for row in cells), headed=headed)


class _Lists:
    """Which list each item belongs to, and how deep it stands. An item goes on with the last list at its depth that its number follows."""

    def __init__(self) -> None:
        self._margins: list[int] = []
        self._counts: list[dict[str, object]] = []
        self._made = 0

    def leave(self) -> None:
        """A line that is no item: the next item starts from the margin again. The counts go on, as a plaint's paragraphs do under each heading."""
        self._margins = []

    def item(self, found: re.Match[str], line: str) -> Block:
        margin = len(found[1].expandtabs(4))
        while self._margins and self._margins[-1] > margin:
            self._margins.pop()
        if not self._margins or self._margins[-1] < margin:
            self._margins.append(margin)
        depth = min(len(self._margins) - 1, _DEEPEST)
        if not found[2]:
            return Block("bullet", inline(found[4]), level=depth)
        number = int(found[2])
        if str(number) != found[2] or not 1 <= number <= _LAST_NUMBER:
            return Block("paragraph", inline(line.strip()))
        self._counts = [one for one in self._counts if one["depth"] <= depth]
        follows = next((one for one in reversed(self._counts) if number > 1 and (one["depth"], one["closing"], one["last"]) == (depth, found[3], number - 1)), None)
        if follows is None:
            self._made += 1
            follows = {"depth": depth, "closing": found[3], "series": self._made}
        else:
            self._counts.remove(follows)
        follows["last"] = number
        self._counts.append(follows)
        return Block("number", inline(found[4]), level=depth, number=number, closing=found[3], series=follows["series"])


def blocks(text: str) -> list[Block]:
    """The paragraphs and tables that a draft's words make, in their order. What nobody can see in them goes into no file."""
    lines = without_hidden(text).split("\n")
    levels = sorted({len(found[1]) for line in lines if (found := _HEADING.fullmatch(line))})
    lists, made, at, empty = _Lists(), [], 0, 0
    while at < len(lines):
        line = lines[at]
        at += 1
        if not line.strip():
            empty += 1
            continue
        if made and not empty:
            made[-1] = replace(made[-1], joined=True)
        # One empty line parts two paragraphs, which Word does by its spacing. More of them are room that was left on purpose.
        made += [Block("space")] * (empty - 1 if made else 0)
        empty = 0
        item = _ITEM.fullmatch(line)
        if item is None:
            lists.leave()
        if heading := _HEADING.fullmatch(line):
            made.append(Block("heading", inline(heading[2]), level=levels.index(len(heading[1])) + 1))
        elif item:
            made.append(lists.item(item, line))
        elif _ROW.fullmatch(line):
            rows = [line]
            while at < len(lines) and _ROW.fullmatch(lines[at]):
                rows.append(lines[at])
                at += 1
            made += [_table(rows), Block("space")]  # Word needs a paragraph after a table
        elif apart := _APART.match(line):
            if line[apart.end():].strip():
                made.append(Block("quotation", inline(line[apart.end():].strip())))
            else:
                empty = 1
        else:
            made.append(Block("paragraph", inline(line.rstrip())))
    return made


def visible_text(text: str) -> str:
    """What a reader sees of these words in the file, one line for each paragraph and each row of a table."""
    return "\n".join(block.shown for block in blocks(text))


_MARKS_AND_SPACE = re.compile(rf"[\s*#|>+:{BULLET}-]")


def nothing_lost(text: str) -> bool:
    """Whether the marks alone were taken from these words. It does not rely on how the marks were read."""
    return _MARKS_AND_SPACE.sub("", text) == _MARKS_AND_SPACE.sub("", visible_text(text))
