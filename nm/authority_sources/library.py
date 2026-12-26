"""Searching the held library, and reading it exactly: H19 and H20 (docs/03_design/part-10-authority-sources.md)."""
from __future__ import annotations

import json
import threading
from collections.abc import Callable
from itertools import chain, zip_longest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from nm import records
from nm.authority_sources.cards import ACTS, H19, H20, H21, H22, JUDGMENTS
from nm.authority_sources.meaning import Meaning
from nm.authority_sources.names import act_and_place, act_named, agreed, apart, find_act, find_provision, provision_for_a_reader, titles_of
from nm.authority_sources.page import TODAY
from nm.authority_sources.stores import Acts, Judgments, Passage, Source, Store, place_named, publication, unavailable
from nm.shared.failures import Failure
from nm.shared.web_discovery import refuse
from nm.shared.wording import may_be

# A supplied instrument is already available in the matter's original
# evidence. List its qualified ranges with a short preview for navigation.
SUPPLIED_PREVIEW = 240

PART = "authority sources"


def _refused(field: str, problem: str, remedy: str, near: tuple[str, ...] = ()) -> Failure:
    return Failure("handover.refused", handover="H19 and H20", field=field, problem=problem, remedy=remedy, near=near)


#: The library editions the owner has approved for the live route, by the identity `publication` gives them. Any other edition is refused.
APPROVED_EDITIONS = {
    "library-0785402fd49e5456065e6f1d83b8c1031df81523eef684ce08edb041924b1860":
        "Acts index of 9 November 2026 and judgments index of 8 November 2026, sealed into the public site's data folder: approved by the "
        "owner, 21 December 2026",
}
#: Where, in a data folder, the sealed records of the library's indexes are kept (seal_library). The library's own folder is never written.
SEALED = "library-seal"
#: The two records of how the indexes were made, and the folder each store's files are in.
RECORDS = (("bare_acts.lineage.json", "acts_v5"), ("judgments.lineage.json", "judgments_v4"))
MODEL_FOLDER = Path(".nm") / "models" / "BAAI__bge-large-en-v1.5"


def approved_edition(made: Path) -> str | None:
    """The edition whose records are in `made`, if the owner has approved it; otherwise None, and the library refuses to be used."""
    held = publication(made)[0]
    return held if held in APPROVED_EDITIONS else None


def seal_library(place: Path, into: Path) -> str:
    """Records of the library's indexes, as the older build wrote them, with the fingerprint of each file they name: written into `into`,
    nothing beside the library. A record names the bytes that were read, so a changed file is refused, and so is any other set of records.
    Gives the sealed edition's identity, which takes the owner's approval in APPROVED_EDITIONS before it can be used."""
    from nm.authority_sources.stores import artifact_digest, file_digest
    held, made = place / "legal_database" / "vector_store", place / ".nm" / "retrieval"
    model = artifact_digest(place / MODEL_FOLDER)
    into.mkdir(parents=True, exist_ok=True)
    for name, folder in RECORDS:
        record = json.loads((made / name).read_bytes())
        for part in ("passage_store", "bm25", "vector_index"):
            if not (held / record[part]["path"]).resolve().is_relative_to((held / folder).resolve()):
                raise unavailable("FilesOfTwoMakings")
        record["passage_store"]["sha256"] = file_digest(held / record["passage_store"]["path"])
        words = held / record["bm25"]["path"]
        record["bm25"]["sha256"] = artifact_digest(words)
        record["bm25"]["params_sha256"] = file_digest(words / "params.index.json")
        meaning = held / record["vector_index"]["path"]
        record["vector_index"]["sha256"], record["vector_index"]["bytes"] = file_digest(meaning), meaning.stat().st_size
        if folder == "judgments_v4":
            record["case_index_sha256"] = file_digest(held / folder / "judgments.json")
        record["model_sha256"] = model
        record["sealed"] = {"from": f".nm/retrieval/{name}", "from_sha256": file_digest(made / name)}
        written = into / (name + ".new")
        written.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        written.replace(into / name)
    return publication(into)[0]


class Library:
    """`place` is the folder that holds `legal_database`, and beside it `.nm`, with the model and the records of how the indexes were made.
    `store` is the matter store as its cards give it: it gives each passage its label (H23)."""

    def __init__(self, store: SimpleNamespace, place: Path, *, meaning: Any = None,
                 expected_edition: str | None = None, lineage: Path | None = None):
        self._store, self._opening = store, threading.Lock()
        self._held_in, self._made, model = (place / "legal_database" / "vector_store", place / ".nm" / "retrieval",
                                            place / ".nm" / "models" / "BAAI__bge-large-en-v1.5")
        self._model = model
        self._fixture_meanings = meaning is not None
        self._meaning = meaning or Meaning(model)
        self._made = lineage or self._made
        self._version, self._lineage = publication(self._made)
        self._approved_edition = expected_edition == self._version or expected_edition is None and self._fixture_meanings
        self._stores: dict[str, Store] = {}
        #: How a page of results is made up, and judgments that no search may show. Only the test of the search sets them (tools/try_the_search.py).
        self.page = TODAY
        self.hidden: frozenset[str] = frozenset()
        self.search = H19.provides("search", self._search)
        self.read = H20.provides("read", self._read)
        self.web = H21.provides("web", refuse)
        self.admit = H22.provides("admit", self._store.admit_supplied)

    def current_edition(self) -> str | None:
        if not self._approved_edition or publication(self._made)[0] != self._version:
            return None
        return self._version

    def _held(self, kind: str) -> Any:
        """One of the two stores. One that could not be opened is tried again the next time it is asked for."""
        with self._opening:
            if not self._approved_edition:
                raise unavailable("UnqualifiedEdition")
            if kind not in self._stores:
                store, folder, name = ((Acts, "acts_v5", "bare_acts.lineage.json") if kind == ACTS else
                                       (Judgments, "judgments_v4", "judgments.lineage.json"))
                digest = self._lineage.get(name)
                if digest is None:
                    raise unavailable("MissingPublication")
                self._stores[kind] = store(self._held_in, folder, self._made / name, digest)
            self._stores[kind].check_text()
            return self._stores[kind]

    def verify_now(self) -> None:
        """Every check a first search would make, made now: the fingerprint of each file (some gigabytes, minutes of reading), the model
        loaded and the indexes opened. Made when the worker starts, so that no turn waits on it. A failure is recorded, and each search tries
        again as before. Without an approved edition there is nothing to check, and a search says so when one is asked for."""
        if not self._approved_edition:
            return
        try:
            for kind in (ACTS, JUDGMENTS):
                store = self._held(kind)
                store.verify_files(None if self._fixture_meanings else self._model)
            if not self._fixture_meanings:
                self._meaning.of("notice to quit a tenancy")
        except Failure as failure:
            records.record_failure(failure, part=PART)

    def provision_of(self, document: str) -> Source:
        """The Act and the number of a provision that a search gave, as the library keeps them. For the test of the search, as `holds` is."""
        return self._held(ACTS).source_of(document)

    def holds(self, *, judgment: str | None = None, act: str | None = None, provision: str | None = None) -> bool:
        return self._held(JUDGMENTS).has(judgment) if judgment is not None else provision in self._held(ACTS).provisions(act)

    def _by_meaning(self, store: Store, looking_for: str, within: Any) -> list[int]:
        if not self._fixture_meanings:
            store.check_model(self._model)
        return store.by_meaning(self._meaning.of(looking_for), within)

    def _given(self, account: str, matter: str, passages: list[Passage]) -> list[dict[str, Any]]:
        """Each passage with its label, and with the words that label stands for in this matter."""
        if hasattr(self._store,"fault_contributor_guard"):
            self._store.fault_contributor_guard(account=account,matter=matter,contributors=json.dumps(
                {"edition":self._version,"sources":[{"document":one.document,"version":one.version,"place":one.place} for one in passages]}))
        labelled = self._store.give_out(account=account, matter=matter, library=self._version, passages=[
            {"kind": one.kind, "document": one.document, "place": one.place, "points_to": one.points_to, "words": one.words}
            for one in passages])["given"] if passages else []
        return [{"label": given["label"], "points_to": one.points_to, "words": given["words"], "version": one.version}
                for one, given in zip(passages, labelled, strict=True)]

    # --------------------------------------------------------------------------------------------------------------------- H19 ---

    def _search(self, *, account: str, matter: str, looking_for: str, kind: str | None = None, act: str | None = None, court: str | None = None,
                from_year: int | None = None, to_year: int | None = None, forum: str | None = None) -> dict[str, Any]:
        if hasattr(self._store,"fault_contributor_guard"):
            self._store.fault_contributor_guard(account=account,matter=matter,contributors=json.dumps(
                {"scope":"library index","edition":self._version,"method":["by meaning","by words"],"version":self._version}))
        if not looking_for.strip():
            raise _refused("looking_for", "it is empty", "Say what to look for.")
        narrowed: list[str] = []
        only = {ACTS: (lambda store: store.within(self._act(store, act, narrowed))) if act else None,
                JUDGMENTS: (lambda store: store.within(court, from_year, to_year, self.hidden)) if court or from_year or to_year or self.hidden else None}
        not_searched: list[str] = []
        ways: list[str] = []
        coverage: list[dict[str, Any]] = []
        if from_year and to_year and from_year > to_year:
            raise _refused("to_year", "it is before the first year", "Give the later year.")
        found = {one: self._both_ways(one, looking_for, only[one], ways, not_searched, coverage, court if one == JUDGMENTS else None)
                 for one in (ACTS, JUDGMENTS) if kind in (None, one)}
        supplied = self._store.supplied_current(account=account, matter=matter)["passages"]
        if not supplied and all(row["status"] == "failed" for row in coverage):
            raise unavailable("NothingSearched")
        if forum and kind in (None, JUDGMENTS) and court != "Supreme Court":
            try:
                if not self._held(JUDGMENTS).holds_court("High Court"):
                    not_searched.append(f"judgments, local authority for {forum}: collection not held")
            except Failure as failure:
                records.record_failure(failure, part=PART)
                not_searched.append(f"judgments, local authority for {forum}: collection unavailable")
        shown = [(one, words) for kept in found.values() for one, words in kept]
        given = self._given(account, matter, [one for one, _ in shown])
        for one, (_, words) in zip(given, shown, strict=True):
            one["whole"] = len(one["words"]) <= self.page.shows
            if not one["whole"]:
                # The part that was found, which is what makes it worth reading.
                one["words"] = words[:self.page.shows]
        first = len(found.get(ACTS, ()))
        about = [*narrowed, "Holdings are incomplete. A completed search with no hits does not establish the absence of law."]
        if kind in (None, JUDGMENTS):
            about.append("National results alone do not establish coverage of the forum's own High Court. Verify local holdings separately.")
            if forum:
                about.append(f"Local authority for the stated forum ({forum}) is not established by this search. Check its actual court, scope and dates.")
        result = {"acts": given[:first], "judgments": given[first:], "not_searched": not_searched,
                  "library": self._version, "coverage": coverage, "about": about}
        if supplied:
            result["supplied"] = [{**one, "words": one["words"][:SUPPLIED_PREVIEW],
                                   "whole": len(one["words"]) <= SUPPLIED_PREVIEW} for one in supplied]
        return result

    def _both_ways(self, kind: str, looking_for: str, only: Callable[[Any], Any] | None, ways: list[str],
                   not_searched: list[str], coverage: list[dict[str, Any]], court: str | None = None) -> list[tuple[Passage, str]]:
        """By meaning and by words, each in its own order, taken in turn. The two orders are never blended into one score, because nothing
        says what a step in the one is worth in the other."""
        lists = []
        first = len(coverage)
        method_sources: dict[int, set[Source]] = {}
        for way, used, search in (("by meaning", self.page.by_meaning, lambda store, within: self._by_meaning(store, looking_for, within)),
                                  ("by words", self.page.by_words, lambda store, within: store.by_words(looking_for, within))):
            if not used:
                continue
            ways.append(f"{kind}, {way}")
            try:
                store = self._held(kind)
                if court and not store.holds_court(court):
                    not_searched.append(f"{kind}, {way}: {court} collection not held")
                    coverage.append({"collection": kind, "method": way, "status": "missing", "count": 0})
                    continue
                found = _once_each(store.found_at(search(store, only and only(store))))
                lists.append(found)
                method_sources[len(coverage)] = {source for source, _ in found}
                coverage.append({"collection": kind, "method": way, "status": "hits" if found else "empty", "count": len(found)})
            except Failure as failure:
                if failure.code == "handover.refused":
                    raise
                records.record_failure(failure, part=PART)
                not_searched.append(f"{kind}, {way}")
                coverage.append({"collection": kind, "method": way, "status": "failed", "count": 0})
        chosen: dict[Source, str] = {}
        for source, words in chain.from_iterable(filter(None, pair) for pair in zip_longest(*map(_once_each, lists))):
            if len(chosen) < self.page.places:
                chosen.setdefault(source, words)
        passages = []
        for source, words in chosen.items():
            try:
                passages.append((self._held(kind).passage(source), words))
            except (Failure, KeyError, IndexError, TypeError, ValueError) as failure:
                records.record_failure(failure, part=PART)
                for index, sources in method_sources.items():
                    if source in sources:
                        row = coverage[index]
                        row["status"] = "partial"
                        row["count"] -= 1
                        name = f"{kind}, {row['method']}"
                        if name not in not_searched:
                            not_searched.append(name)
        try:
            if chosen:
                self._held(kind).check_text()  # Withhold a component withdrawn before recording its results.
            return passages
        except (Failure, KeyError, IndexError, TypeError, ValueError) as failure:
            records.record_failure(failure, part=PART)
            for row in coverage[first:]:
                name = f"{kind}, {row['method']}"
                if name not in not_searched:
                    not_searched.append(name)
                row.update(status="failed", count=0)
            return []

    @staticmethod
    def _act(store: Acts, name: str, said: list[str]) -> str:
        """The Act that a search is kept to. `said` gets what there is to say of it, where the name was not its title."""
        found, _ = act_and_place(name, store.titles)
        if found.act is None:
            near = tuple(titles_of(found.near, store.titles))
            raise _refused("act", "the library holds no Act of exactly this title",
                           f"Search without it, or with one of these: {'; '.join(near)}." if near else "Search without it.", near)
        if not said and (title := store.titles[found.act]).casefold() not in name.casefold():
            said += [f"Only {title} was searched among the Acts.", *found.about]
        return found.act

    # --------------------------------------------------------------------------------------------------------------------- H20 ---

    def _read(self, *, account: str, matter: str, label: str | None = None, act: str | None = None, provision: str | None = None,
              judgment: str | None = None, paragraph: str | None = None, around: int | None = None) -> dict[str, Any]:
        if hasattr(self._store,"fault_contributor_guard"):
            self._store.fault_contributor_guard(account=account,matter=matter,contributors=json.dumps(
                {"edition":self._version,"method":"original library read","version":self._version,
                 **({"scope":"library index"} if label is None else {})}))
        if label is not None and self._is_its_own(account, matter, label, act, provision, judgment, paragraph):
            act = judgment = None
        if label is act is judgment is None and (both := apart(provision or "")):
            provision, act = both  # "section 420 IPC"
        if sum(one is not None for one in (label, act, judgment)) != 1:
            raise _refused("label", "it does not say which one source to read", "Give a label, or an Act with its provision, or a judgment.")
        near: list[str] = []
        said: list[str] = []
        if label is not None:
            at = self._store.resolve(account=account, matter=matter, label=label)
            if label.startswith("S"):
                passages = [{"label": label, "points_to": at["points_to"], "words": at["words"],
                             "version": "Supplied original " + at["version_digest"]}]
                about = ["Supplied instrument. Independently assess its basis, applicability and later treatment."]
                if around:
                    others = self._store.supplied_context(account=account, matter=matter, label=label)["passages"]
                    places = [one["label"] for one in others]
                    if label in places:
                        position = places.index(label)
                        passages = others[max(0, position - around):position + around + 1]
                    about.append("Context preserves the original selected ranges and each range's qualification status. Intervening evidence remains separate.")
                return {"passages": passages,
                        "near": [], "about": about,
                        "library": at["library"], "historical": at["historical"]}
            if at["library"] != self._version:
                # Preserve the original evidence without mounting the newer
                # edition as a substitute for missing historical neighbors.
                return {"passages": [{"label": label, "points_to": at["points_to"], "words": at["words"],
                                       "version": "Historical evidence from the recorded edition. Verify current law separately."}],
                        "near": [], "about": ["Additional historical context is unavailable."] if around else [],
                        "library": at["library"], "historical": True}
            store = self._held(ACTS if at["place"] is None else JUDGMENTS)
            source = store.source_of(at["document"]) if at["place"] is None else (at["document"], at["place"])
        elif act is not None:
            store = self._held(ACTS)
            source, near, said = self._provision(store, act, provision)
        else:
            store = self._held(JUDGMENTS)
            source, near, said = self._paragraph(store, judgment, paragraph)
        if source is None:
            return {"passages": [], "near": near, "about": said, "library": self._version}
        order = store.provisions(source[0]) if isinstance(store, Acts) else store.paragraphs(source[0])
        at, reach = order.index(source[1]), around or 0
        passages = [store.passage((source[0], one)) for one in order[max(0, at - reach):at + reach + 1]]
        store.check_text()
        return {"passages": self._given(account, matter, passages), "near": [], "about": self._about(store, order) + said, "library": self._version}

    def _is_its_own(self, account: str, matter: str, label: str, act: str | None, provision: str | None, judgment: str | None,
                    paragraph: str | None) -> bool:
        """Whether what was named beside a label is the label's own source. The label then says which one to read, as it does alone."""
        if (act is None) == (judgment is None) or label[:1] not in ("P", "J"):
            return False
        try:
            at = self._store.resolve(account=account, matter=matter, label=label)
        except Failure as failure:
            if failure.code != "handover.refused":
                raise
            return False
        if judgment is not None:
            return at["place"] is not None and may_be(judgment, at["points_to"]) and (not paragraph or _place(paragraph) == at["place"])
        if at["place"] is not None or at["library"] != self._version:
            return False
        store = self._held(ACTS)
        held, place = store.source_of(at["document"])
        return find_act(act, {held: store.titles[held]})[0] is not None and (not provision or find_provision(provision, [place])[0] is not None)

    @staticmethod
    def _provision(store: Acts, name: str, provision: str | None) -> tuple[Source | None, list[str], list[str]]:
        """Either name may give both, the Act and the provision: "section 420 IPC"."""
        titles, asked = store.titles, (provision or "").strip()
        found, inside = act_and_place(name, titles)
        if both := apart(asked):
            asked, found = both[0], agreed(name, found, both[1], act_named(both[1], titles)) if both[1] else found
        if found.act is None:
            return None, titles_of(found.near, titles), list(found.about)
        if not (asked or inside):
            raise _refused("provision", "it is missing", "Give the provision as well, for example 'section 106'.")
        held, title = store.provisions(found.act), titles[found.act]
        place, near = find_provision(asked or inside, held)
        if inside and find_provision(inside, held)[0] != place:
            raise _refused("provision", "it is not the one that is named with the Act", "Ask for each provision with its own request.")
        return ((found.act, place), [], list(found.about)) if place else (None, [provision_for_a_reader(one, title) for one in near], [
            f"The library holds {title}, and no provision of exactly that number in it.", *found.about])

    @staticmethod
    def _paragraph(store: Judgments, name: str, paragraph: str | None) -> tuple[Source | None, list[str], list[str]]:
        name, named = place_named(name)
        found = store.find(name)
        if found.case is None:
            return None, list(found.near), list(found.about)
        order = store.paragraphs(found.case)
        place = _place(paragraph or named or order[0])
        if place not in order:
            raise _refused("paragraph", f"{store.title(found.case)} has no paragraph of that number", f"It runs from {order[0]} to {order[-1]}.")
        return (found.case, place), [], list(found.about)

    @staticmethod
    def _about(store: Store, order: list[str]) -> list[str]:
        if isinstance(store, Acts):
            return ["The library holds this wording only, and none from before or after it."]
        numbered = [one for one in order if one[0].isdigit()]
        return [f"The judgment has {len(numbered)} numbered paragraphs." if numbered else
                f"The judgment's paragraphs are not numbered. The library cut it into {len(order)} passages, in order.",
                "Whether a later court has looked at this judgment again was not looked up."]


def _place(paragraph: str) -> str:
    """A paragraph as a label has it, whatever way it was asked for."""
    return ".".join(paragraph.casefold().removeprefix("paragraph").removeprefix("para").replace(".", " ").split())


def _once_each(found: list[tuple[Source, str]]) -> list[tuple[Source, str]]:
    first: dict[Source, str] = {}
    for source, words in found:
        first.setdefault(source, words)
    return list(first.items())
