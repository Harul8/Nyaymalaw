"""The held library: opening it, and reading it exactly, H20 (docs/03_design/part-10-authority-sources.md). It is searched in search.py, H19, and what
later courts said of a judgment is gathered in later_courts.py, H95."""
from __future__ import annotations

import json
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from nm import records
from nm.authority_sources.cards import ACTS, H19, H20, H21, H22, H95, IN_FRONT, IN_FULL, JUDGMENTS
from nm.authority_sources.later_courts import LaterCourts
from nm.authority_sources.meaning import Meaning
from nm.authority_sources.names import act_and_place, act_named, agreed, apart, find_act, find_provision, provision_for_a_reader, titles_of
from nm.authority_sources.page import Page
from nm.authority_sources.search import PART, Orders, Searching, refused
from nm.authority_sources.stores import Acts, Judgments, Passage, Source, Store, place_named, publication, unavailable
from nm.shared.failures import Failure
from nm.shared.web_discovery import refuse
from nm.shared.wording import may_be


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
#: About how many characters of a judgment are read in one request. What is longer comes in parts (CR-23).
AT_ONCE = 40_000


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


class Library(Searching, LaterCourts):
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
        self.page = Page()
        self.hidden: frozenset[str] = frozenset()
        self._orders = Orders()
        self.search = H19.provides("search", self._search)
        self.read = H20.provides("read", self._read)
        self.later = H95.provides("later", self._later)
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

    def _by_meaning(self, store: Store, meaning: Callable[[], Any], parts: Sequence[Any]) -> list[list[int]]:
        if not self._fixture_meanings:
            store.check_model(self._model)
        return store.by_meaning(meaning(), parts)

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

    # --------------------------------------------------------------------------------------------------------------------- H20 ---

    def _read(self, *, account: str, matter: str, label: str | None = None, act: str | None = None, provision: str | None = None,
              judgment: str | None = None, paragraph: str | None = None, around: int | None = None, until: str | None = None, whole: bool | None = None,
              part: int | None = None, has: Sequence[str] | None = None) -> dict[str, Any]:
        if hasattr(self._store,"fault_contributor_guard"):
            self._store.fault_contributor_guard(account=account,matter=matter,contributors=json.dumps(
                {"edition":self._version,"method":"original library read","version":self._version,
                 **({"scope":"library index"} if label is None else {})}))
        if label is not None and self._is_its_own(account, matter, label, act, provision, judgment, paragraph):
            act = judgment = None
        if label is act is judgment is None and (both := apart(provision or "")):
            provision, act = both  # "section 420 IPC"
        if sum(one is not None for one in (label, act, judgment)) != 1:
            raise refused("label", "it does not say which one source to read", "Give a label, or an Act with its provision, or a judgment.")
        if until is not None and (act is not None or label is not None and not label.startswith("J")):
            raise refused("until", "it is for a judgment that the library holds", "Ask for each provision with its own request.")
        near: list[str] = []
        said: list[str] = []
        if label is not None:
            at = self._store.resolve(account=account, matter=matter, label=label)
            if label.startswith("S"):
                passages = [{"label": label, "points_to": at["points_to"], "words": at["words"],
                             "version": "Supplied original " + at["version_digest"]}]
                about = ["Supplied instrument. Independently assess its basis, applicability and later treatment."]
                if around or whole:
                    others = self._store.supplied_context(account=account, matter=matter, label=label)["passages"]
                    places = [one["label"] for one in others]
                    if label in places:
                        position, reach = places.index(label), len(others) if whole else around or 0
                        passages = others[max(0, position - reach):position + reach + 1]
                    about.append("Context preserves the original selected ranges and each range's qualification status. Intervening evidence remains separate.")
                return {"passages": passages,
                        "near": [], "about": about,
                        "library": at["library"], "historical": at["historical"]}
            if at["library"] != self._version:
                # Preserve the original evidence without mounting the newer
                # edition as a substitute for missing historical neighbors.
                return {"passages": [{"label": label, "points_to": at["points_to"], "words": at["words"],
                                       "version": "Historical evidence from the recorded edition. Verify current law separately."}],
                        "near": [], "about": ["Additional historical context is unavailable."] if around or whole or until else [],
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
        parts = self._parts_of(store, source, order, around or 0, until, whole)
        if (part or 1) > len(parts):
            raise refused("part", f"what was asked for comes in {len(parts)} part{'s' if len(parts) > 1 else ''}", "Ask for one that is there.")
        places = parts[(part or 1) - 1]
        # How many judges sat, and when, only a judgment's own opening says, and mostly in its first passage.
        opening = [] if isinstance(store, Acts) or order[0] in places else order[:1]
        given = [store.passage((source[0], one)) for one in (*places, *opening)]
        about = self._about(store, order, self._cited([source[0]]).get(source[0])) + said
        store.check_text()
        given = self._given(account, matter, given)
        return {"passages": given[:len(places)], "near": [], "about": about, "library": self._version,
                **({"opening": self._in_short(given[-1], has or ())} if opening else {}),
                **({"title": store.title(source[0]), "part": part or 1, "parts": len(parts)} if isinstance(store, Judgments) and (whole or until) else {})}

    @staticmethod
    def _parts_of(store: Store, source: Source, order: list[str], around: int, until: str | None, whole: bool | None) -> list[list[str]]:
        """What is read: a place with those around it or, of a judgment, a stretch of its paragraphs or all of them, in parts where that is long."""
        first = last = order.index(source[1])
        if until is not None:
            end = _place(until)
            if end not in order:
                raise refused("until", "the judgment has no paragraph of that number", f"It runs from {order[0]} to {order[-1]}.")
            first, last = sorted((first, order.index(end)))
        whole = whole and isinstance(store, Judgments)  # A provision always comes whole.
        places = order if whole else order[max(0, first - around):last + around + 1]
        return store.in_parts(source[0], places, AT_ONCE) if whole or until is not None else [places]

    def _in_short(self, one: dict[str, Any], has: Sequence[str]) -> dict[str, Any]:
        """A passage that comes along with what was asked for: in full once, and then by its label alone."""
        if one["label"] in has:
            return one | {"words": "", "whole": False, "shown": IN_FRONT}
        return one | {"words": one["words"][:self.page.shows], "whole": len(one["words"]) <= self.page.shows, "shown": IN_FULL}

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
            raise refused("provision", "it is missing", "Give the provision as well, for example 'section 106'.")
        held, title = store.provisions(found.act), titles[found.act]
        place, near = find_provision(asked or inside, held)
        if inside and find_provision(inside, held)[0] != place:
            raise refused("provision", "it is not the one that is named with the Act", "Ask for each provision with its own request.")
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
            raise refused("paragraph", f"{store.title(found.case)} has no paragraph of that number", f"It runs from {order[0]} to {order[-1]}.")
        return (found.case, place), [], list(found.about)

    @staticmethod
    def _about(store: Store, order: list[str], cited: dict[str, Any] | None) -> list[str]:
        if isinstance(store, Acts):
            return ["The library holds this wording only, and none from before or after it."]
        numbered = [one for one in order if one[0].isdigit()]
        count = cited and cited["cited_by"]
        known = "" if cited is None else (
            f"{count} held judgment{'s cite' if count > 1 else ' cites'} it, the latest of {cited['cited_last']}. " if count else "No held judgment is known to cite it. ")
        return [f"The judgment has {len(numbered)} numbered paragraphs." if numbered else
                f"The judgment's paragraphs are not numbered. The library cut it into {len(order)} passages, in order.",
                known + "What later courts said of it was not looked at here."]


def _place(paragraph: str) -> str:
    """A paragraph as a label has it, whatever way it was asked for."""
    return ".".join(paragraph.casefold().removeprefix("paragraph").removeprefix("para").replace(".", " ").split())
