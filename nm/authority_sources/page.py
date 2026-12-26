"""How a page of results is made up, and the one place where that can be set.

Each setting is one change to the page, and can be switched by itself. `TODAY` gives the page as it was before any of them. Only the test of the
search sets anything (tools/try_the_search.py): no card has these settings, so no advocate and no AI sees one or can turn it.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Page:
    #: How many places it has, of each kind.
    places: int = 10
    #: The most characters shown of a section or paragraph that is longer. Reading it exactly gives the whole.
    shows: int = 2_000
    #: The two ways of searching.
    by_meaning: bool = True
    by_words: bool = True


TODAY = Page()
