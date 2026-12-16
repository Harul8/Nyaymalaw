"""Searching the held library, and reading it exactly: H19 and H20 (docs/03_design/part-10-authority-sources.md)."""
from __future__ import annotations

import threading
from collections.abc import Callable
from itertools import chain, zip_longest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from nm import records
from nm.authority_sources.cards import ACTS, H19, H20, JUDGMENTS
from nm.authority_sources.meaning import Meaning
from nm.authority_sources.names import NEAR, find_act, find_provision, provision_for_a_reader
from nm.authority_sources.stores import Acts, Judgments, Passage, Source, Store, unavailable, version
from nm.shared.failures import Failure

#: Passages a search returns, of each kind (part-10, section 6).
RETURNS = 10
#: A search shows this much of a section or paragraph that is longer. Reading it exactly gives the whole.
SHOWS = 2_000

PART = "authority sources"


def _refused(field: str, problem: str, remedy: str) -> Failure:
    return Failure("handover.refused", handover="H19 and H20", field=field, problem=problem, remedy=remedy)


class Library:
    """`place` is the folder that holds `legal_database`, and beside it `.nm`, with the model and the records of how the indexes were made.
    `store` is the matter store as its cards give it: it gives each passage its label (H23)."""

    def __init__(self, store: SimpleNamespace, place: Path, *, meaning: Any = None):
        self._store, self._opening = store, threading.Lock()
        self._held_in, self._made, model = (place / "legal_database" / "vector_store", place / ".nm" / "retrieval",
                                            place / ".nm" / "models" / "BAAI__bge-large-en-v1.5")
        self._meaning = meaning or Meaning(model)
        self._version = version(self._held_in, (self._made, model))
        self._stores: dict[str, Store] = {}
        self.search = H19.provides("search", self._search)
        self.read = H20.provides("read", self._read)

    def _held(self, kind: str) -> Any:
        """One of the two stores. One that could not be opened is tried again the next time it is asked for."""
        with self._opening:
            if kind not in self._stores:
                self._stores[kind] = (Acts(self._held_in, "acts_v5", self._made / "bare_acts.lineage.json") if kind == ACTS else
                                      Judgments(self._held_in, "judgments_v4", self._made / "judgments.lineage.json"))
            return self._stores[kind]

    def _given(self, account: str, matter: str, passages: list[Passage]) -> list[dict[str, Any]]:
        """Each passage with its label, and with the words that label stands for in this matter."""
        labelled = self._store.give_out(account=account, matter=matter, library=self._version, passages=[
            {"kind": one.kind, "document": one.document, "place": one.place, "points_to": one.points_to, "words": one.words}
            for one in passages])["given"] if passages else []
        return [{"label": given["label"], "points_to": one.points_to, "words": given["words"], "version": one.version}
                for one, given in zip(passages, labelled, strict=True)]

    # --------------------------------------------------------------------------------------------------------------------- H19 ---

    def _search(self, *, account: str, matter: str, looking_for: str, kind: str | None = None, act: str | None = None, court: str | None = None,
                from_year: int | None = None, to_year: int | None = None) -> dict[str, Any]:
        if not looking_for.strip():
            raise _refused("looking_for", "it is empty", "Say what to look for.")
        only = {ACTS: (lambda store: store.within(self._act(store, act))) if act else None,
                JUDGMENTS: (lambda store: store.within(court, from_year, to_year)) if court or from_year or to_year else None}
        not_searched: list[str] = []
        ways: list[str] = []
        found = {one: self._both_ways(one, looking_for, only[one], ways, not_searched) for one in (ACTS, JUDGMENTS) if kind in (None, one)}
        if len(not_searched) == len(ways):
            raise unavailable("NothingSearched")
        shown = [(one, words) for kept in found.values() for one, words in kept]
        given = self._given(account, matter, [one for one, _ in shown])
        for one, (_, words) in zip(given, shown, strict=True):
            one["whole"] = len(one["words"]) <= SHOWS
            if not one["whole"]:
                # The part that was found, which is what makes it worth reading.
                one["words"] = words[:SHOWS]
        first = len(found.get(ACTS, ()))
        return {"acts": given[:first], "judgments": given[first:], "not_searched": not_searched, "library": self._version}

    def _both_ways(self, kind: str, looking_for: str, only: Callable[[Any], Any] | None, ways: list[str],
                   not_searched: list[str]) -> list[tuple[Passage, str]]:
        """By meaning and by words, each in its own order, taken in turn. The two orders are never blended into one score, because nothing
        says what a step in the one is worth in the other."""
        lists = []
        for way, search in (("by meaning", lambda store, within: store.by_meaning(self._meaning.of(looking_for), within)),
                            ("by words", lambda store, within: store.by_words(looking_for, within))):
            ways.append(f"{kind}, {way}")
            try:
                store = self._held(kind)
                lists.append(store.found_at(search(store, only and only(store))))
            except Failure as failure:
                if failure.code == "handover.refused":
                    raise
                records.record_failure(failure, part=PART)
                not_searched.append(f"{kind}, {way}")
        chosen: dict[Source, str] = {}
        for source, words in chain.from_iterable(filter(None, pair) for pair in zip_longest(*map(_once_each, lists))):
            if len(chosen) < RETURNS:
                chosen.setdefault(source, words)
        return [(self._held(kind).passage(source), words) for source, words in chosen.items()]

    @staticmethod
    def _act(store: Acts, name: str) -> str:
        act, near = find_act(name, store.titles)
        if act is None:
            raise _refused("act", "the library holds no Act of exactly this title", "Search without it, or with one of these: "
                           + "; ".join(store.titles[one] for one in near) + "." if near else "Search without it.")
        return act

    # --------------------------------------------------------------------------------------------------------------------- H20 ---

    def _read(self, *, account: str, matter: str, label: str | None = None, act: str | None = None, provision: str | None = None,
              judgment: str | None = None, paragraph: str | None = None, around: int | None = None) -> dict[str, Any]:
        if sum(one is not None for one in (label, act, judgment)) != 1:
            raise _refused("label", "it does not say which one source to read", "Give a label, or an Act with its provision, or a judgment.")
        near, why = [], ""
        if label is not None:
            at = self._store.resolve(account=account, matter=matter, label=label)
            store = self._held(ACTS if at["place"] is None else JUDGMENTS)
            source = store.source_of(at["document"]) if at["place"] is None else (at["document"], at["place"])
        elif act is not None:
            store = self._held(ACTS)
            source, near, why = self._provision(store, act, provision)
        else:
            store = self._held(JUDGMENTS)
            source, near, why = self._paragraph(store, judgment, paragraph)
        if source is None:
            return {"passages": [], "near": near, "about": [why], "library": self._version}
        order = store.provisions(source[0]) if isinstance(store, Acts) else store.paragraphs(source[0])
        at, reach = order.index(source[1]), around or 0
        passages = [store.passage((source[0], one)) for one in order[max(0, at - reach):at + reach + 1]]
        return {"passages": self._given(account, matter, passages), "near": [], "about": self._about(store, order), "library": self._version}

    @staticmethod
    def _provision(store: Acts, name: str, provision: str | None) -> tuple[Source | None, list[str], str]:
        act, near = find_act(name, store.titles)
        if act is None:
            return None, [store.titles[one] for one in near], "The library holds no Act of exactly that title."
        if not (provision or "").strip():
            raise _refused("provision", "it is missing", "Give the provision as well, for example 'section 106'.")
        held = store.provisions(act)
        found, near = find_provision(provision, held)
        title = store.titles[act]
        return (act, found) if found else None, [provision_for_a_reader(one, title) for one in near], \
            f"The library holds {title}, and no provision of exactly that number in it."

    @staticmethod
    def _paragraph(store: Judgments, name: str, paragraph: str | None) -> tuple[Source | None, list[str], str]:
        case, near = store.find(name, NEAR)
        if case is None:
            return None, list(near.values()), "The library holds no judgment, or more than one, between parties named exactly so."
        order = store.paragraphs(case)
        place = ".".join((paragraph or order[0]).casefold().removeprefix("paragraph").removeprefix("para").replace(".", " ").split())
        if place not in order:
            raise _refused("paragraph", "this judgment has no paragraph of that number", f"It runs from {order[0]} to {order[-1]}.")
        return (case, place), [], ""

    @staticmethod
    def _about(store: Store, order: list[str]) -> list[str]:
        if isinstance(store, Acts):
            return ["The library holds this wording only, and none from before or after it."]
        numbered = [one for one in order if one[0].isdigit()]
        return [f"The judgment has {len(numbered)} numbered paragraphs." if numbered else
                f"The judgment's paragraphs are not numbered. The library cut it into {len(order)} passages, in order.",
                "Whether a later court has looked at this judgment again was not looked up."]


def _once_each(found: list[tuple[Source, str]]) -> list[tuple[Source, str]]:
    first: dict[Source, str] = {}
    for source, words in found:
        first.setdefault(source, words)
    return list(first.items())
