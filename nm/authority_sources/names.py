"""The names the library's sources are known by, matched exactly (docs/03_design/part-10-authority-sources.md, H20). Where a name fits none, or
more than one, the near ones are offered and none is chosen (FR-12).

Taken from the archive (DR-019): `Archived/nm/shared/citation_contracts.py`, matching an Act's name and a provision. Its short names, such as
IPC, come with S8.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

#: How many near names are offered.
NEAR = 10

_YEAR = re.compile(r"(?:1[6-9]|20)\d\d")
_AREA = re.compile(r"\(\s*telangana\s+area\s*\)")
#: Many of Telangana's Acts are held under a title that still says Andhra Pradesh (reuse.md, section 6).
_STATE = re.compile(r"\bandhra\s+pradesh\b|\ba\.\s?p\.|\bap\b|\btelangana\b")


@dataclass(frozen=True)
class Title:
    """An Act's title, with what is only spelling taken away."""
    words: tuple[str, ...]
    year: str | None

    @classmethod
    def read(cls, title: str) -> Title:
        text = _STATE.sub(" state ", _AREA.sub(" ", title.casefold().replace("&", " and ")))
        words = [word for word in re.findall(r"[a-z0-9]+", text) if word != "the"]
        year = words.pop() if len(words) > 1 and _YEAR.fullmatch(words[-1]) else None
        return cls(tuple(words), year)


def _as_written(title: str) -> str:
    return " ".join(title.casefold().split()).removeprefix("the ")


def find_act(name: str, held: dict[str, str]) -> tuple[str | None, list[str]]:
    """The held Act of this name, by the library's own name for it; or none, and the near ones. `held` gives each Act's title. A name with a
    year that is not held reads nothing, rather than another year's Act."""
    asked, titles = Title.read(name), {act: Title.read(title) for act, title in held.items()}
    same = [act for act, title in titles.items() if title.words == asked.words and asked.year in (None, title.year)]
    if len(same) > 1:
        # Held under both States' names, for one: the one whose title was given as it stands.
        same = [act for act in same if _as_written(held[act]) == _as_written(name)] or same
    if len(same) == 1:
        return same[0], []
    near = same or [act for act, title in titles.items() if set(asked.words) <= set(title.words)]
    return None, sorted(near, key=lambda act: len(held[act]))[:NEAR]


_ORDER = re.compile(r"(?:order|o)\.? *([ivxlc]+|\d+)[ -]?([a-b]?)[ ,]+(?:rules?|r)\.? *(\d+)[ -]?([a-z]*)")
_UNIT = re.compile(r"(?:([a-z]+)[./]? *(?:s\.? *)?)?(\d+)[ -]?([a-z]{0,4})")
_KINDS = {"s": "section", "ss": "section", "sec": "section", "sections": "section", "u": "section", "art": "article", "articles": "article",
          "r": "rule", "rules": "rule", "reg": "regulation", "sch": "schedule"}
_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


def _number(written: str) -> str:
    if written.isdecimal():
        return written
    values = [_ROMAN[letter] for letter in written]
    return str(sum(-one if one < after else one for one, after in zip(values, [*values[1:], 0], strict=True)))


def _provision(named: str) -> tuple[str, ...]:
    """What kind of provision it is, and its number. A sub-section or clause is read with the whole of its section."""
    text = " ".join(re.sub(r"\([^)]*\)", " ", named.casefold().replace("_", " ")).split())
    if order := _ORDER.fullmatch(text):
        return "order", _number(order[1]) + order[2], order[3] + order[4]
    if unit := _UNIT.fullmatch(text):
        kind = unit[1] or "section"
        return _KINDS.get(kind, kind), unit[2] + unit[3]
    return "", text


def find_provision(named: str, held: Iterable[str]) -> tuple[str | None, list[str]]:
    """The provision of this number, by the library's own name for it; or none, and the near ones."""
    asked, keys = _provision(named), {key: _provision(key) for key in held}
    same = [key for key, read in keys.items() if read == asked]
    if not same and asked[0] not in {read[0] for read in keys.values()}:
        # The Constitution's Articles and a set of rules are held by their numbers alone.
        same = [key for key, read in keys.items() if read == ("section", *asked[1:])]
    if len(same) == 1:
        return same[0], []
    return None, (same or [key for key, read in keys.items() if read[1].startswith(asked[1]) or read[-1] == asked[-1]])[:NEAR]


#: What a title's own words call its numbered parts. The rest are sections.
_CALLED = {"constitution": "Article", "rules": "rule", "regulations": "regulation", "scheme": "paragraph", "order": "paragraph"}


def provision_for_a_reader(key: str, title: str) -> str:
    if key[0].isdigit():
        return f"{next((called for word, called in _CALLED.items() if word in title.casefold().split()), 'section')} {key}"
    if key.startswith("Text"):
        return "its text" + key.removeprefix("Text").replace("_part_", ", part ")
    return key.replace("_Rule_", ", Rule ").replace("_part_", ", part ").replace("_", " ")


def letters(name: str) -> str:
    """A judgment's name as letters alone, so that spacing, stops and capitals do not matter."""
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\b(?:v|vs|versus)\b\.?", "vs", name.casefold()))


def parties(name: str) -> list[str]:
    """The words of a judgment's name by which it can be found."""
    return [word for word in re.findall(r"[a-z0-9]+", name.casefold().replace(".", "")) if word not in ("v", "vs", "versus", "and", "the", "of")]
