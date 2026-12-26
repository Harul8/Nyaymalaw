"""One search of the held library, and a page of what it found: H19 (docs/03_design/part-10-authority-sources.md).

What is found of one court never keeps what is found of another out of view. Each court has lists of its own, and the page has a part for the Supreme
Court, one for the High Courts that serve the forum, and one for each other State whose High Court is asked for. How a page is made up is set in
page.py, and which court serves a State stands in courts.py. Nothing here rests on how many courts the library holds.
"""
from __future__ import annotations

import hashlib
import json
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field, replace
from functools import cache, partial
from time import perf_counter
from types import SimpleNamespace
from typing import Any

from nm import records
from nm.authority_sources import courts
from nm.authority_sources.cards import (A_FEW_LINES, ACTS, FAILED, H19, HOLDINGS, IN_FRONT, IN_FULL, JUDGMENTS, NONE_OF_THESE_YEARS, NOT_HELD, NOT_REACHED,
                                        ONE_LINE, REFUSED, SEARCHED, each_thing)
from nm.authority_sources.names import act_and_place, find_provision, titles_of
from nm.authority_sources.page import Page, around_the_match, in_turn, most_cited, shared_out, two_lists_first
from nm.authority_sources.stores import Acts, Hit, Judgments, Passage, Source, Store, unavailable
from nm.shared.failures import Failure

# A supplied instrument is already available in the matter's original
# evidence. List its qualified ranges with a short preview for navigation.
SUPPLIED_PREVIEW = 240
#: Of how many searches the order is kept, so that the next page of one comes without searching again.
ORDERS_KEPT = 64

PART = "authority sources"
ANY_YEAR = 0, 9999
#: What can be wrong with one passage. The others stand.
_AMISS = (Failure, KeyError, IndexError, TypeError, ValueError)

#: One place in an order: a provision or a paragraph, or a judgment, where each of them has one place; and where the stored passage stands that
#: brought it, or None, where only what other judgments cite did.
Place = tuple[Source | str, int | None]
#: What a place shows: the passage as its label stands for it, the words that were found in it, and whether the reader has it in front of it already.
Shown = tuple[dict[str, Any], str, bool]


def refused(field: str, problem: str, remedy: str, near: tuple[str, ...] = ()) -> Failure:
    return Failure("handover.refused", handover="H19 and H20", field=field, problem=problem, remedy=remedy, near=near)


@dataclass(frozen=True)
class Asked:
    """What makes two searches one and the same. The page that is asked for is no part of it, and nor is what the reader has already."""
    looking_for: str
    kind: str | None
    act: str | None
    #: The States of the forum, and those whose courts only persuade there.
    states: tuple[str, ...]
    others: tuple[str, ...]
    years: tuple[int, int]


@dataclass
class Part:
    """A part of the page: some courts' judgments, in their order."""
    title: str
    persuades: bool = False
    order: list[Place] = field(default_factory=list)


@dataclass
class Order:
    """What one search found, in its order. It has no words, only where things stand."""
    acts: list[Place] = field(default_factory=list)
    #: The provisions that the judgments found cite.
    cited: list[Place] = field(default_factory=list)
    #: The Supreme Court's part first, then the forum's, then the others.
    parts: list[Part] = field(default_factory=list)
    #: What became of each court that was asked for.
    courts: list[dict[str, Any]] = field(default_factory=list)
    about: list[str] = field(default_factory=list)
    not_searched: list[str] = field(default_factory=list)
    coverage: list[dict[str, Any]] = field(default_factory=list)
    #: The sections and paragraphs that each row of `coverage` counts.
    sources: list[set[Source]] = field(default_factory=list)


class InFront:
    """What the reader has in full in front of it: what it had before, by the labels, and what one request has given it so far, with the words that it was
    given of each passage. Of one that is too long for a page, only a part is shown, and another part of it is something new (CR-20)."""

    def __init__(self, before: Iterable[str], most: int) -> None:
        self._before, self._most = frozenset(before), most
        self._given: set[tuple[str, str]] = set()

    def has(self, one: dict[str, Any], found: str) -> bool:
        return one["label"] in self._before or (one["label"], _shown_of(one["words"], found, self._most)) in self._given

    def give(self, places: Iterable[dict[str, Any]]) -> None:
        self._given |= {(one["label"], one["words"]) for one in places if one["shown"] == IN_FULL}


class Orders:
    """The orders of the latest searches. What was asked, and in which matter, is kept only as a digest."""

    def __init__(self) -> None:
        self._turn = threading.Lock()
        self._kept: OrderedDict[str, Order] = OrderedDict()

    def get(self, digest: str) -> Order | None:
        with self._turn:
            return self._kept.get(digest)

    def keep(self, digest: str, order: Order) -> None:
        with self._turn:
            self._kept[digest] = order
            self._kept.move_to_end(digest)
            while len(self._kept) > ORDERS_KEPT:
                self._kept.popitem(last=False)


class Searching:
    """The library's side of a search. The library itself has the stores, the model of meanings and the labels (library.py)."""
    page: Page
    #: Judgments that no search may show. Only the test of the search names any.
    hidden: frozenset[str]
    _store: SimpleNamespace
    _version: str
    _meaning: Any
    _orders: Orders
    _held: Callable[[str], Any]
    _by_meaning: Callable[..., list[list[int]]]
    _given: Callable[..., list[dict[str, Any]]]

    def _search(self, *, account: str, matter: str, has: Sequence[str] | None = None, **asked: Any) -> dict[str, Any]:
        """A page for what is looked for, and one more for each further thing that the request carries (CR-20). A request for one thing fails as a whole.
        Of several, what is wrong with one is said of that one, and the others stand."""
        if hasattr(self._store,"fault_contributor_guard"):
            self._store.fault_contributor_guard(account=account,matter=matter,contributors=json.dumps(
                {"scope":"library index","edition":self._version,"method":["by meaning","by words"],"version":self._version}))
        things, pages, lost = each_thing(asked), [], []
        in_front = InFront(has or () if self.page.had else (), self.page.shows)
        supplied = (self._store.supplied_current(account=account, matter=matter)["passages"] if any(one.get("page", 1) == 1 for one in things) else [])
        began, longest = perf_counter(), 0.0
        for thing in things:
            starts = perf_counter()
            if starts - began + longest > H19.bound:
                pages.append(_no_page(why=NOT_REACHED))
                continue
            try:
                page = self._a_page(account, matter, in_front, bool(supplied), **thing)
                in_front.give([*page["acts"], *page["cited"], *page["judgments"]])
            except Failure as failure:
                if len(things) == 1 or failure.code not in ("handover.refused", "library.unavailable"):
                    raise
                records.record_failure(failure, part=PART)
                lost += [failure] if failure.code == "library.unavailable" else []
                page = _no_page(why=FAILED) if failure.code == "library.unavailable" else _no_page(
                    why=REFUSED, field=failure.field, problem=failure.problem, remedy=failure.remedy, near=list(failure.near))
            pages.append(page)
            longest = max(longest, perf_counter() - starts)
        if lost and all(one.get("not_done", {}).get("why") in (FAILED, NOT_REACHED) for one in pages):
            raise lost[0]
        first, *more = pages
        result = first | {"library": self._version, "about": [*first["about"], HOLDINGS]} | ({"also": more} if more else {})
        if supplied:
            result["supplied"] = [{**one, "words": one["words"][:SUPPLIED_PREVIEW],
                                   "whole": len(one["words"]) <= SUPPLIED_PREVIEW} for one in supplied]
        return result

    def _a_page(self, account: str, matter: str, in_front: InFront, supplied: bool, *, looking_for: str, kind: str | None = None, act: str | None = None,
                states: Sequence[str] = (), other_states: Sequence[dict[str, str]] = (), from_year: int | None = None, to_year: int | None = None,
                page: int | None = None) -> dict[str, Any]:
        if not looking_for.strip():
            raise refused("looking_for", "it is empty", "Say what to look for.")
        if from_year and to_year and from_year > to_year:
            raise refused("to_year", "it is before the first year", "Give the later year.")
        forum = tuple(dict.fromkeys(states))
        others = tuple(dict.fromkeys(one["state"] for one in other_states if one["state"] not in forum))
        asked = Asked(looking_for, kind, act, forum, others, (from_year or ANY_YEAR[0], to_year or ANY_YEAR[1]))
        meaning = cache(partial(self._meaning.of, looking_for))
        number = page or 1
        digest = hashlib.sha256(json.dumps([matter, self._version, asdict(asked), asdict(self.page), sorted(self.hidden)]).encode("utf-8")).hexdigest()
        order = self._orders.get(digest) if number > 1 else None
        if order is None:
            order = self._look(asked, meaning)
            self._orders.keep(digest, order)
        if not (supplied and number == 1) and all(row["status"] == "failed" for row in order.coverage):
            raise unavailable("NothingSearched")
        # What goes wrong while this page is opened is said of this page alone.
        order = replace(order, coverage=[dict(row) for row in order.coverage], courts=[dict(one) for one in order.courts],
                        not_searched=list(order.not_searched))
        rows = [(ACTS, order.acts, self.page.acts), (ACTS, order.cited, self.page.cited_provisions),
                *((JUDGMENTS, part.order, self.page.places_forum if at else self.page.places) for at, part in enumerate(order.parts))]
        acts, cited, *judged = self._filled(account, matter, asked, meaning, order, rows, number, in_front)
        acts = self._laid_out(asked, acts, len(acts), 0)
        cited = [one for one in self._laid_out(asked, cited, len(cited), 0) if one["label"] not in {there["label"] for there in acts}]
        return {"acts": acts, "cited": cited, "judgments": [
                    one | {"part": part.title, "persuades": part.persuades}
                    for part, shown, share in zip(order.parts, judged, self._shares(order.parts, judged), strict=True)
                    for one in self._laid_out(asked, shown, *share)],
                "courts": order.courts, "not_searched": order.not_searched, "coverage": order.coverage, "about": order.about,
                "page": number, "more": any(places and len(whole) > places * number for _, whole, places in rows)}

    # ------------------------------------------------------------------------------------------------------------ what is found, in order ---

    def _look(self, asked: Asked, meaning: Callable[[], Any]) -> Order:
        found = Order()
        if asked.kind in (None, ACTS):
            _, ways = self._both_ways(ACTS, asked, meaning, found, lambda store: [
                store.within(self._act(store, asked.act, found.about)) if asked.act else None])
            found.acts = _in_order([hits for hits, in ways], lambda hit: hit.source)
        if asked.kind in (None, JUDGMENTS):
            self._judged(asked, meaning, found)
        return found

    def _both_ways(self, kind: str, asked: Asked, meaning: Callable[[], Any], found: Order,
                   parts_of: Callable[[Any], list[Any]]) -> tuple[Any, list[list[list[Hit]]]]:
        """The store, and what each way of searching finds in each of its parts, best first. A way that failed is said, and is left out."""
        used = [(way, search) for way, on, search in (
            ("by meaning", self.page.by_meaning, lambda store, parts: self._by_meaning(store, meaning, parts)),
            ("by words", self.page.by_words, lambda store, parts: store.by_words(asked.looking_for, parts))) if on]
        ways: list[list[list[Hit]]] = []
        store: Store | None = None
        parts: list[Any] | None = None
        for way, search in used:
            row, sources = {"collection": kind, "method": way, "status": "failed", "count": 0}, set()
            found.coverage.append(row)
            found.sources.append(sources)
            try:
                if parts is None:
                    store = self._held(kind)
                    parts = parts_of(store)
                ways.append([store.found_at(places) for places in search(store, parts)])
            except Failure as failure:
                if failure.code == "handover.refused":
                    raise
                records.record_failure(failure, part=PART)
                found.not_searched.append(f"{kind}, {way}")
                continue
            sources.update(hit.source for hits in ways[-1] for hit in hits)
            row.update(status="hits" if sources else "empty", count=len(sources))
        return store, ways

    def _judged(self, asked: Asked, meaning: Callable[[], Any], found: Order) -> None:
        """The judgments: always those of the Supreme Court, and those of each High Court that is asked for, every court by itself."""
        sought = [Part(courts.SUPREME), *([Part(f"High Courts for {_and(asked.states)}")] if asked.states else []),
                  *(Part(f"High Courts for {state}", persuades=True) for state in asked.others)]
        serving = [{courts.SUPREME: ANY_YEAR}, *([courts.serving(asked.states)] if asked.states else []), *(courts.serving([state]) for state in asked.others)]
        if not self.page.own_part:
            sought, serving = [Part("every court")], [{None: ANY_YEAR}]
        found.parts = sought
        for part, its in zip(sought, serving, strict=True):
            found.courts += [{"court": court, "state": FAILED, "persuades": part.persuades} for court in its
                             if court and all(one["court"] != court for one in found.courts)]
        #: For each court that is searched: the part it belongs to, and which judgments are looked through.
        searched: list[tuple[Part, Any]] = []

        def parts_of(store: Judgments) -> list[Any]:
            found.courts.clear()
            able = store.of(None, asked.years, self.hidden)
            seen = able & False
            for part, its in zip(sought, serving, strict=True):
                for court, years in its.items():
                    held = store.of(court, years)
                    new = held & ~seen  # what stands in an earlier part stands there alone
                    seen = seen | held
                    if (chosen := new & able).any():
                        searched.append((part, chosen))
                    if court and (told := self._told(store, court, asked, part, held, new, chosen, found)):
                        found.courts.append(told)
            if self.page.own_part and store.of_no_court:
                found.about.append(f"The library also has judgments that it files under {'; '.join(store.of_no_court)}. Which State such a court serves "
                                   "is not in NM's table of courts, so they were not searched.")
            return [None if chosen.all() else store.within(chosen) for _, chosen in searched]
        store, ways = self._both_ways(JUDGMENTS, asked, meaning, found, parts_of)
        if not ways:
            _failed(found)
            return
        if found.courts and all(one["state"] == NOT_HELD for one in found.courts):
            for row in found.coverage[-len(ways):]:
                row["status"] = "missing"
        by_court = [list(lists) for lists in zip(*ways, strict=True)]
        cites = most_cited([(hit.source[0], hit.cases) for hit in hits] for lists in by_court for hits in lists) if self.page.by_citation else []
        orders = [_in_order(lists, (lambda hit: hit.source[0]) if self.page.once else (lambda hit: hit.source),
                            [case for case in cites if chosen[store.number(case)]], self.page.both_first)
                  for lists, (_, chosen) in zip(by_court, searched, strict=True)]
        for part in sought:
            part.order = in_turn(order for order, (its, _) in zip(orders, searched, strict=True) if its is part)
        if self.page.cited_provisions and asked.kind is None:
            found.cited = self._provisions_cited(in_turn(part.order for part in sought), [hit for lists in by_court for hit in in_turn(lists)], asked, found)

    @staticmethod
    def _told(store: Judgments, court: str, asked: Asked, part: Part, held: Any, new: Any, chosen: Any, found: Order) -> dict[str, Any] | None:
        """What there is to say of a court that was asked for. Nothing, where an earlier part has all that is held of it."""
        said = {"court": court, "persuades": part.persuades}
        if span := store.years_of(chosen):
            return said | {"state": SEARCHED, "first": span[0], "last": span[1], "held_to": store.years_of(held)[1]}
        if span := store.years_of(new):
            return said | {"state": NONE_OF_THESE_YEARS, "first": span[0], "last": span[1]}
        if held.any() or any(one["court"] == court for one in found.courts):
            return None
        when = courts.when(court, [*asked.states, *asked.others])
        return said | {"state": NOT_HELD} | ({"when": when} if when else {})

    def _provisions_cited(self, judged: list[Place], hits: list[Hit], asked: Asked, found: Order) -> list[Place]:
        """The held provisions that the judgments found cite, in the order of those judgments, but for those that stand among the first of the Acts."""
        cites: dict[str, list[tuple[str, str]]] = {}
        for hit in hits:
            cites.setdefault(hit.source[0], []).extend(hit.provisions)
        first = {source for source, _ in found.acts[:self.page.acts]}
        cited: dict[Source, None] = {}
        try:
            store = self._held(ACTS)
            only, held = self._act(store, asked.act, []) if asked.act else None, cache(store.provisions)
            place_of = cache(lambda act, reference: find_provision(reference, held(act))[0])  # The same few are cited again and again.
            for name, _ in judged:
                for title, reference in cites.pop(name if self.page.once else name[0], ()):
                    act = store.by_title.get(title)
                    if act and only in (None, act) and (place := place_of(act, reference)) and (act, place) not in first:
                        cited[act, place] = None
        except Failure as failure:
            records.record_failure(failure, part=PART)
        return [(source, None) for source in cited]

    @staticmethod
    def _act(store: Acts, name: str, said: list[str]) -> str:
        """The Act that a search is kept to. `said` gets what there is to say of it, where the name was not its title."""
        found, _ = act_and_place(name, store.titles)
        if found.act is None:
            near = tuple(titles_of(found.near, store.titles))
            raise refused("act", "the library holds no Act of exactly this title",
                          f"Search without it, or with one of these: {'; '.join(near)}." if near else "Search without it.", near)
        if (title := store.titles[found.act]).casefold() not in name.casefold():
            said += [f"Only {title} was searched among the Acts.", *found.about]
        return found.act

    # ------------------------------------------------------------------------------------------------------------------ a page of it ---

    def _filled(self, account: str, matter: str, asked: Asked, meaning: Callable[[], Any], found: Order, rows: list[tuple[str, list[Place], int]],
                number: int, in_front: InFront) -> list[list[Shown]]:
        """The places of this page in each of its rows. One that the reader has in front of it already brings another from after the page, which comes
        in its own place on the next one too, so that turning the pages leaves nothing out."""
        shown: list[list[Shown]] = [[] for _ in rows]
        after = [places * number for _, _, places in rows]
        wanted = [order[places * (number - 1):places * number] for _, order, places in rows]
        while any(wanted):
            opened = [one for kind in (ACTS, JUDGMENTS) for one in self._opened(
                kind, [(at, place) for at, (its, _, _) in enumerate(rows) if its == kind for place in wanted[at]], asked, meaning, found)]
            given = self._given(account, matter, [passage for _, passage, _ in opened])
            cited = self._cited([passage.document for _, passage, _ in opened if passage.kind == "J"]) if self.page.cited_by else {}
            wanted = [[] for _ in rows]
            for (at, passage, words), one in zip(opened, given, strict=True):
                had = in_front.has(one, words)
                shown[at].append((one | cited.get(passage.document, {}), words, had))
                if had:
                    wanted[at] += rows[at][1][after[at]:after[at] + 1]
                    after[at] += 1
        return shown

    def _cited(self, cases: Iterable[str]) -> dict[str, dict[str, Any]]:
        """How many held judgments cite each of these, and the year of the latest. The page does without it, where the library cannot say."""
        try:
            return {case: {"cited_by": count, "cited_last": last} for case in cases for count, last in [self._held(JUDGMENTS).cited_by(case)]}
        except _AMISS as failure:
            records.record_failure(failure, part=PART)
            return {}

    def _opened(self, kind: str, places: list[tuple[int, Place]], asked: Asked, meaning: Callable[[], Any], found: Order) -> list[tuple[int, Passage, str]]:
        """Some places as the library has them, each with its row and with the words that were found. What cannot be opened is said, and left out."""
        opened: list[tuple[int, Passage, str]] = []
        if not places:
            return opened
        try:
            store = self._held(kind)
            stand = [at for _, (_, at) in places]
            if kind == JUDGMENTS and None in stand:
                meant = meaning() if self.page.by_meaning and f"{kind}, by meaning" not in found.not_searched else None
                nearest = iter(store.nearest_in([name for _, (name, at) in places if at is None], asked.looking_for, meant))
                stand = [next(nearest) if at is None else at for at in stand]
            hits = {hit.at: hit for hit in store.found_at([at for at in stand if at is not None])}
            for (row, (name, _)), at in zip(places, stand, strict=True):
                source, words = (hits[at].source, hits[at].words) if at is not None else (name, "")
                try:
                    opened.append((row, store.passage(source), words))
                except _AMISS as failure:
                    records.record_failure(failure, part=PART)
                    _left_out(kind, source, found)
            store.check_text()  # Withhold a component withdrawn before recording its results.
        except _AMISS as failure:
            records.record_failure(failure, part=PART)
            for row in found.coverage:
                if row["collection"] == kind:
                    row.update(status="failed", count=0)
                    _add(found.not_searched, f"{kind}, {row['method']}")
            if kind == JUDGMENTS:
                _failed(found)
            return []
        return opened

    def _shares(self, parts: list[Part], shown: list[list[Shown]]) -> list[tuple[int, int]]:
        """How many places of each part are given in full, and how many in a few lines. What the courts that bind leave unused goes to the other of them;
        a court that only persuades takes nothing from them."""
        page = self.page
        if not page.own_part or not parts:
            return [(page.in_full, page.in_lines)] * len(parts)
        new = [sum(not had for _, _, had in places) for places in shown]
        forum = new[1] if len(parts) > 1 and not parts[1].persuades else 0
        full = shared_out([(page.in_full, new[0]), (page.in_full_forum, forum)])
        lines = shared_out([(page.in_lines, new[0] - full[0]), (page.in_lines_forum, forum - full[1])])
        binds = list(zip(full, lines, strict=True))[:sum(not part.persuades for part in parts)]
        return binds + [(page.in_full_forum, page.in_lines_forum)] * (len(parts) - len(binds))

    def _laid_out(self, asked: Asked, places: list[Shown], full: int, lines: int) -> list[dict[str, Any]]:
        """The places of one part as the reader is given them: so many in full, so many after them in a few lines, and the rest in one line each."""
        page, laid, new = self.page, [], 0
        for one, found, had in places:
            new += not had
            how, most = ((IN_FRONT, 0) if had else (IN_FULL, page.shows) if new <= full else (A_FEW_LINES, page.lines) if new <= full + lines else
                         (ONE_LINE, page.line))
            whole = len(one["words"]) <= most
            shown = (_shown_of(one["words"], found, most) if whole or how in (IN_FULL, IN_FRONT) else
                     around_the_match(found or one["words"], asked.looking_for, most))
            laid.append(one | {"words": shown, "whole": whole, "shown": how})
        return laid


def _shown_of(words: str, found: str, most: int) -> str:
    """All of a passage's words where there is room for them, and otherwise the part that was found, which is what makes it worth reading."""
    return words if len(words) <= most else (found or words)[:most]


def _no_page(**why: Any) -> dict[str, Any]:
    """One of several things that were asked for together, for which nothing was looked up. That is no word on what the library holds."""
    return {"acts": [], "cited": [], "judgments": [], "courts": [], "not_searched": [], "about": [],
            "not_done": {name: value for name, value in why.items() if value}}


def _in_order(lists: Sequence[list[Hit]], name: Callable[[Hit], Source | str], cited: Sequence[str] = (), both_first: bool = False) -> list[Place]:
    """The places of one court, or of the Acts: from each list in turn, with each place once, by the passage that brought it first."""
    firsts: list[dict[Any, int]] = [{} for _ in lists]
    for first, hits in zip(firsts, lists, strict=True):
        for hit in hits:
            first.setdefault(name(hit), hit.at)
    brought: dict[Any, int] = {}
    for one, at in in_turn(first.items() for first in firsts):
        brought.setdefault(one, at)
    ways = [*map(list, firsts), list(cited)]
    order = in_turn(ways)
    return [(one, brought.get(one)) for one in (two_lists_first(order, ways) if both_first else order)]


def _left_out(kind: str, source: Source, found: Order) -> None:
    """Says that a passage which was found could not be opened."""
    ways = [row for row, sources in zip(found.coverage, found.sources, strict=True) if row["collection"] == kind and source in sources]
    for row in ways:
        row["status"] = "partial"
        row["count"] -= 1
    for way in [row["method"] for row in ways] or ["by citation"]:
        _add(found.not_searched, f"{kind}, {way}")


def _failed(found: Order) -> None:
    """Says of no court that it was searched, where nothing of what was found can be given."""
    for one in found.courts:
        if one["state"] == SEARCHED:
            one["state"] = FAILED


def _add(said: list[str], one: str) -> None:
    if one not in said:
        said.append(one)


def _and(them: Iterable[str]) -> str:
    *most, last = them
    return f"{', '.join(most)} and {last}" if most else last
