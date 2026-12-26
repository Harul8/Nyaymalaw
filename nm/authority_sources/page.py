"""How a page of results is made up, and the one place where that can be set.

Each setting is one change to the page, and can be switched by itself. `Page()` is the page that NM gives. `TODAY` is the page as it was before any of
the changes, and `STEPS` leads from there to here, one change at a time. Only the test of the search sets anything (tools/try_the_search.py): no card
has these settings, so no advocate and no AI sees one or can turn it.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from itertools import zip_longest
from typing import Any


@dataclass(frozen=True)
class Page:
    #: Each court that is searched has its own part of the page. Otherwise all judgments share one, whatever court is asked for.
    own_part: bool = True
    #: A judgment has one place, with the paragraph that was found first. Otherwise each paragraph that was found has a place.
    once: bool = True
    #: What the passages found cite leads to a judgment too, beside meaning and words.
    by_citation: bool = True
    #: Of the first ten places, those that two of the lists have among their own first ten come first.
    both_first: bool = True
    #: The places of the Supreme Court's part, or of the one part; and those of the forum's High Courts together.
    places: int = 20
    places_forum: int = 10
    #: How many of these are given in full, and how many after them in a few lines. Each of the rest has one line. What one part leaves unused goes to
    #: the other.
    in_full: int = 3
    in_full_forum: int = 2
    in_lines: int = 3
    in_lines_forum: int = 2
    #: The places of the Acts, and how many provisions that the judgments found cite stand beside them.
    acts: int = 10
    cited_provisions: int = 5
    #: What the reader has in full in front of it comes as its label alone, and gives its place to something new.
    had: bool = True
    #: Beside each judgment stands how many held judgments cite it, and the year of the latest. It moves none of them.
    cited_by: bool = True
    #: The most characters of a section or paragraph that is given in full, of a few lines, and of one line. Reading it exactly gives the whole.
    shows: int = 2_000
    lines: int = 420
    line: int = 130
    #: The two ways of searching.
    by_meaning: bool = True
    by_words: bool = True


TODAY = Page(own_part=False, once=False, by_citation=False, both_first=False, places=10, in_full=10, in_lines=0, cited_provisions=0, had=False, cited_by=False)


def _steps() -> tuple[tuple[str, Page], ...]:
    """The changes in the order in which they are tried, each beside the one before it."""
    found = [("the page as it was", TODAY)]
    for said, change in (("a part for each court", {"own_part": True, "in_full_forum": 10, "in_lines_forum": 0}), ("each judgment once", {"once": True}),
                         ("what the passages found cite", {"by_citation": True}), ("what two lists have comes first", {"both_first": True}),
                         ("more places, most of them in one line", {"places": 20, "in_full": 3, "in_full_forum": 2, "in_lines": 3, "in_lines_forum": 2}),
                         # What is in front of a reader already plays no part in the test, where each question stands alone. Nor does how often a
                         # judgment is cited, which moves none of them.
                         ("the provisions that the judgments cite", {"cited_provisions": 5, "had": True, "cited_by": True})):
        found.append((said, replace(found[-1][1], **change)))
    return tuple(found)


STEPS = _steps()

#: How many of the first places are looked at for those that two lists have.
FIRST = 10
#: What a passage at rank r gives to each judgment that it cites is 1 / (60 + r).
_SMOOTH = 60


def in_turn(lists: Iterable[Iterable[Any]]) -> list[Any]:
    """The first of each list, then the second of each, and so on, each thing once. The lists are never blended into one score, because nothing says
    what a step in the one is worth in the other."""
    return list(dict.fromkeys(one for together in zip_longest(*lists) for one in together if one is not None))


def two_lists_first(order: list[Any], lists: Iterable[list[Any]]) -> list[Any]:
    """The same order, but that among its first places those come first that two of the lists have among their own first."""
    had = Counter(one for each in lists for one in each[:FIRST])
    return sorted(order[:FIRST], key=lambda one: had[one] < 2) + order[FIRST:]


def shared_out(parts: list[tuple[int, int]]) -> list[int]:
    """How many each part gets, where each has a share and so many places that can use it. What one leaves goes to the first that can use more."""
    given = [min(share, able) for share, able in parts]
    left = sum(share for share, _ in parts) - sum(given)
    for at, (_, able) in enumerate(parts):
        more = min(left, able - given[at])
        given[at] += more
        left -= more
    return given


def most_cited(found: Iterable[Iterable[tuple[str, tuple[str, ...]]]]) -> list[str]:
    """The judgments that the passages found cite. Each list has the passages in their order, each by its judgment and the judgments that it cites."""
    worth: dict[str, float] = {}
    for passages in found:
        for rank, (its_own, cites) in enumerate(passages, 1):
            for case in dict.fromkeys(cites):
                if case != its_own:
                    worth[case] = worth.get(case, 0.0) + 1 / (_SMOOTH + rank)
    return sorted(worth, key=lambda case: -worth[case])


def around_the_match(words: str, looking_for: str, most: int) -> str:
    """The stretch of these words, of at most so many characters, that has the most of the words looked for. The more often a word stands in the
    passage, the less it tells where the match is, and the less it counts. Where nothing matches, the stretch is the beginning."""
    if len(words) <= most:
        return words
    pieces = [(one.start(), one.end(), _letters(one[0])) for one in re.finditer(r"\S+", words)]
    often = Counter(letters for _, _, letters in pieces)
    wanted = {letters: 1 / often[letters] for letters in map(_letters, looking_for.split()) if letters and letters in often}
    inside: Counter[str] = Counter()
    best, stretches, after = 0.0, [], 0
    for first, (start, _, letters) in enumerate(pieces):
        after = max(after, first)
        while after < len(pieces) and pieces[after][1] - start <= most:
            inside[pieces[after][2]] += 1
            after += 1
        if after == first:
            continue  # a word that is longer than that by itself
        worth = round(sum(value for one, value in wanted.items() if inside[one]), 9)
        if worth > best:
            best, stretches = worth, []
        if worth == best:
            stretches.append((start, pieces[after - 1][1]))
        if after == len(pieces):
            break
        inside[letters] -= 1
    # Of those that are equally good, the one in the middle has the match in its own middle.
    start, end = stretches[len(stretches) // 2 if best else 0] if stretches else (0, most)
    return f"{'… ' if start else ''}{words[start:end]}{' …' if end < len(words) else ''}"


def _letters(word: str) -> str:
    return re.sub(r"\W+", "", word.casefold())
