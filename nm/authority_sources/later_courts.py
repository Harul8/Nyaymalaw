"""What later courts said of a judgment, in their own words: H95 (docs/03_design/part-10-authority-sources.md; FR-13).

Many later paragraphs can cite a judgment, and most of them only follow it. Code gathers them in two ways: those that the library links to it, and those
of later judgments that have the names of its parties, because the library does not know every citation. The search by meaning then puts first what
comes nearest to a later court overruling it, doubting it, referring its question or limiting it. What a paragraph makes of the judgment is for the one
who asked to read. Code never says it, and never says that a judgment is still good law.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from functools import cached_property
from types import SimpleNamespace
from typing import Any

from nm import records
from nm.authority_sources.cards import BY_LINK, BY_NAMES, JUDGMENTS
from nm.authority_sources.page import Page
from nm.authority_sources.search import PART, refused
from nm.authority_sources.stores import NEAREST, Hit, Judgments, Source, place_named
from nm.shared.failures import Failure

#: What the paragraphs are put in order by. It is a question to the search by meaning, and no paragraph has to have any of its words.
TREATMENT = ("This earlier decision is overruled, or its correctness is doubted, or the question is referred to a larger bench, "
             "or it is limited to its own facts")
#: How many paragraphs are given, beside the latest.
GIVEN = 10
BY_MEANING = f"{JUDGMENTS}, by meaning"


class LaterCourts:
    """The library's side of it. The library itself has the stores, the model of meanings and the labels (library.py)."""
    page: Page
    _store: SimpleNamespace
    _version: str
    _meaning: Any
    _held: Callable[[str], Any]
    _by_meaning: Callable[..., list[list[int]]]
    _given: Callable[..., list[dict[str, Any]]]

    @cached_property
    def _treatment(self) -> Any:
        return self._meaning.of(TREATMENT)

    def _later(self, *, account: str, matter: str, label: str | None = None, judgment: str | None = None) -> dict[str, Any]:
        if hasattr(self._store, "fault_contributor_guard"):
            self._store.fault_contributor_guard(account=account, matter=matter, contributors=json.dumps(
                {"scope": "library index", "edition": self._version, "method": ["by meaning", "by words"], "version": self._version}))
        if (label is None) == (judgment is None):
            raise refused("label", "it does not say which one judgment is meant", "Give the label of one of its passages, or its parties' names.")
        store = self._held(JUDGMENTS)
        case, near, about = self._meant(store, account, matter, label, judgment)
        if case is None:
            return {"passages": [], "near": near, "about": about, "not_searched": [], "library": self._version}
        not_searched: list[str] = []
        linked, named = set(store.citing(case)), []
        try:
            named = store.naming(case)
        except Failure as failure:
            records.record_failure(failure, part=PART)
            not_searched.append(f"{JUDGMENTS}, by its parties' names")
        among = sorted(linked.union(named))
        nearest, latest = self._in_order(store, among, not_searched) if among else ([], [])
        chosen: dict[Source, Hit] = {}
        for hit in store.found_at(nearest):
            if len(chosen) < GIVEN:
                chosen.setdefault(hit.source, hit)
        last = store.found_at(latest[:1])
        chosen |= {hit.source: hit for hit in last if hit.source not in chosen}
        passages = [store.passage(source) for source in chosen]
        store.check_text()  # Withhold a component withdrawn before recording its results.
        given = [one | self._shown(one["words"], hit.words) | {"by": BY_LINK if hit.at in linked else BY_NAMES, "latest": hit.source == last[0].source}
                 for one, hit in zip(self._given(account, matter, passages), chosen.values(), strict=True)]
        count, cited_last = store.cited_by(case)
        return {"judgment": store.title(case), "cited_by": count, "cited_last": cited_last, "since": store.year(case),
                "found": {"passages": len(among), "judgments": len({number for number, _ in store.whose(among)})},
                "passages": given, "latest_first": BY_MEANING in not_searched,
                "looked_through": [{"court": court, "first": first, "last": end} for court, first, end in store.courts_of(store.since(case))],
                "near": [], "about": about, "not_searched": not_searched, "library": self._version}

    def _meant(self, store: Judgments, account: str, matter: str, label: str | None, judgment: str | None) -> tuple[str | None, list[str], list[str]]:
        """The judgment that is asked about, or the names of those that come near; and what there is to say of it."""
        if label is None:
            found = store.find(place_named(judgment or "")[0])
            return found.case, list(found.near), list(found.about)
        at = self._store.resolve(account=account, matter=matter, label=label)
        if store.has(at["document"]):
            return at["document"], [], []
        return None, [], ["The library that NM has now does not hold this judgment, so nothing later was looked for."]

    def _in_order(self, store: Judgments, among: list[int], not_searched: list[str]) -> tuple[list[int], list[int]]:
        """These stored passages, those that come nearest to a later court's treatment first; and so those of the latest year alone."""
        years = dict(zip(among, (year for _, year in store.whose(among)), strict=True))
        latest_year = max(years.values())
        last = [at for at in among if years[at] == latest_year]
        try:
            nearest, latest = self._by_meaning(store, lambda: self._treatment, [store.only(among), store.only(last)])
        except Failure as failure:
            records.record_failure(failure, part=PART)
            not_searched.append(BY_MEANING)
            return sorted(among, key=lambda at: -years[at])[:NEAREST], last
        return nearest, latest

    def _shown(self, words: str, found: str) -> dict[str, Any]:
        """All the words of a paragraph or, of a long one, the part that was found."""
        whole = len(words) <= self.page.shows
        return {"words": words if whole else found[:self.page.shows], "whole": whole}
