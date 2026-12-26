"""The library's two stores, opened only to be read (docs/03_design/part-10-authority-sources.md, section 2).

Each is a file of passages, an index of their words and an index of their meaning, tied by a passage's place in the file. A record kept beside
the library says which files were made together, and a store is used only if its files are the ones in its record: files of two different makings
would give the wrong words for a place, and nothing would show it.

Taken from the archive (DR-019): `Archived/nm/core_engine/retrieval.py`, opening a store safely, the two searches and the exact read. Left behind:
the second model that put results in order, the blended scores, and the bounds on how much is read.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from nm import records
from nm.authority_sources.case_names import Found, Held, Names
from nm.authority_sources.courts import SUPREME, court_of
from nm.authority_sources.meaning import MODEL
from nm.authority_sources.nearest import Nearest, card
from nm.authority_sources.names import provision_for_a_reader
from nm.authority_sources.parties import Naming, known_by
from nm.shared.database import HeldFile
from nm.shared.failures import Failure

#: How many of the nearest stored passages are looked at. Several can belong to one section or paragraph.
NEAREST = 100

#: One section, or one paragraph: what it is in, by the library's own name, and its place there.
Source = tuple[str, str]


def unavailable(kind: str) -> Failure:
    return Failure("library.unavailable", kind=kind)


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def members(path: Path) -> list[Path]:
    """A publication component is one file or one named tree, without redirected members."""
    if path.is_symlink() or path.is_junction() or not path.exists():
        raise unavailable("MissingPublicationComponent")
    if path.is_file():
        return [path]
    found = []
    for item in sorted(path.rglob("*")):
        if item.is_symlink() or item.is_junction() or not item.resolve().is_relative_to(path.resolve()):
            raise unavailable("RedirectedPublicationComponent")
        if item.is_file():
            found.append(item)
    if not found:
        raise unavailable("MissingPublicationComponent")
    return found


def _identity(path: Path) -> tuple:
    return tuple((item.relative_to(path.parent if path.is_file() else path).as_posix(),
                  found.st_ino, found.st_size, found.st_mtime_ns, found.st_ctime_ns)
                 for item in members(path) for found in [item.stat()])


def artifact_digest(path: Path) -> str:
    if path.is_file():
        return file_digest(path)
    listing = [(item.relative_to(path).as_posix(), file_digest(item)) for item in members(path)]
    return hashlib.sha256(json.dumps(listing, separators=(",", ":")).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Passage:
    """A whole section, or a whole paragraph of a judgment."""
    kind: str
    document: str
    place: str | None
    points_to: str
    words: str
    version: str | None = None
    court: str | None = None
    year: int | None = None


@dataclass(frozen=True)
class Hit:
    """One stored passage: its place in the store, the section or paragraph that it is in, its own words, and what the library says that it cites."""
    at: int
    source: Source
    words: str
    #: The held judgments; and the provisions, each by its Act's title as such references write it, and by its number.
    cases: tuple[str, ...] = ()
    provisions: tuple[tuple[str, str], ...] = ()


class Store:
    holds: str  # the store's own word for what it holds

    def __init__(self, library: Path, folder: str, record: Path, record_digest: str):
        self._once, self._opened = threading.RLock(), {}
        self._verified: dict[Path, tuple] = {}
        try:
            raw = record.read_bytes()
            self._must(hashlib.sha256(raw).hexdigest() == record_digest)
            self._made = json.loads(raw)
            self.passages = self._made["passages"]
            self._rows_at, self._words_at, self._meaning_at = (library / self._made[one]["path"] for one in ("passage_store", "bm25", "vector_index"))
            beside = all(path.resolve().is_relative_to((library / folder).resolve()) for path in (self._rows_at, self._words_at, self._meaning_at))
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise unavailable("NotFound") from error
        self._record, self._record_digest = record, record_digest
        self._must(beside)
        self.check_text()
        self._file = HeldFile(self._rows_at, code="library.unavailable")
        with self._file.reading() as db:
            held = tuple(db.execute("SELECT count(*), max(pos) FROM chunks WHERE doc_type = ?", (self.holds,)).fetchone())
        self._must(beside and self._made["doc_type"] == self.holds and self._made["model"] == MODEL and held == (self.passages, self.passages - 1))

    @staticmethod
    def _must(matches: bool) -> None:
        if not matches:
            raise unavailable("FilesOfTwoMakings")

    def _check(self, path: Path, expected: str | None) -> None:
        """Verify component bytes at mount, and refuse a changed or withdrawn mounted component."""
        try:
            with self._once:
                before = _identity(path)
                self._must(isinstance(expected, str) and bool(re.fullmatch(r"[a-f0-9]{64}", expected)))
                if path in self._verified:
                    self._must(before == self._verified[path])
                    return
                self._must(artifact_digest(path) == expected and _identity(path) == before)
                self._verified[path] = before
        except OSError as error:
            raise unavailable("MissingPublicationComponent") from error

    def check_text(self) -> None:
        try:
            self._must(file_digest(self._record) == self._record_digest)
            self._check(self._rows_at, self._made["passage_store"].get("sha256"))
            if self.holds == "case_law":
                self._check(self._rows_at.parent / "judgments.json", self._made.get("case_index_sha256"))
        except OSError as error:
            raise unavailable("EditionChanged") from error

    def check_model(self, model: Path) -> None:
        self._check(model, self._made.get("model_sha256"))

    def verify_files(self, model: Path | None) -> None:
        """Every file the store reads checked now, and its two indexes opened: as the first search would, ahead of it."""
        self.check_text()
        if model is not None:
            self.check_model(model)
        self._check(self._words_at, self._made["bm25"].get("sha256"))
        self._check(self._meaning_at, self._made["vector_index"].get("sha256"))
        self._open_once("words", self._word_index)
        self._open_once("meaning", self._meaning_index)

    def _open_once(self, name: str, opened: Callable[[], Any]) -> Any:
        with self._once:
            if name not in self._opened:
                try:
                    self._opened[name] = opened()
                except (ImportError, OSError, RuntimeError, ValueError, KeyError) as error:
                    raise unavailable("CannotBeRead") from error
            return self._opened[name]

    # ------------------------------------------------------------------------------------------------------------ the two searches ---

    def by_words(self, question: str, parts: Sequence[Any] = (None,)) -> list[list[int]]:
        """The places of the passages that share the question's words, best first: a list for each part of the store that is asked for."""
        self._check(self._words_at, self._made["bm25"].get("sha256"))
        index = self._open_once("words", self._word_index)
        import numpy as np
        wanted = [word for word in _cut(question) if word in index.vocab_dict]
        if not wanted:
            return [[] for _ in parts]
        scores = index.get_scores(wanted)

        def best(within: Any) -> list[int]:
            able = np.flatnonzero(scores > 0 if within is None else within & (scores > 0))
            if len(able) > NEAREST:  # only what is as good as the last that can be given has to be put in order
                able = able[scores[able] >= np.partition(scores[able], -NEAREST)[-NEAREST]]
            return able[np.argsort(-scores[able], kind="stable")[:NEAREST]].tolist()
        return [best(within) for within in parts]

    def by_meaning(self, meaning: Any, parts: Sequence[Any] = (None,)) -> list[list[int]]:
        """The places of the passages nearest in meaning, best first: a list for each part of the store that is asked for."""
        self._check(self._meaning_at, self._made["vector_index"].get("sha256"))
        index = self._open_once("meaning", self._meaning_index)
        return [index.to(meaning, NEAREST, within) for within in parts]

    def _word_index(self) -> Any:
        import bm25s
        about = (self._words_at / "params.index.json").read_bytes()
        self._must(json.loads(about)["num_docs"] == self.passages and hashlib.sha256(about).hexdigest() == self._made["bm25"]["params_sha256"])
        return bm25s.BM25.load(str(self._words_at), mmap=True)

    def _meaning_index(self) -> Nearest:
        self._must(self._meaning_at.stat().st_size == self._made["vector_index"]["bytes"])
        index = Nearest(self._meaning_at, on=card())
        self._must(index.shape == (self.passages, self._made["dimensions"]))
        return index

    def _rows(self, asked: str, *given: Any) -> list[Any]:
        with self._file.reading() as db:
            return db.execute(f"SELECT pos, act_id, section_number, case_id, blob FROM chunks WHERE doc_type = ? AND {asked}",
                              (self.holds, *given)).fetchall()

    def found_at(self, places: list[int]) -> list[Hit]:
        rows = {row["pos"]: row for row in self._rows(f"pos IN ({','.join('?' * len(places))})", *places)}
        self._must(set(places) == rows.keys())
        return [self._part_of(rows[place]) for place in places]


#: The word index was made with its passages cut so, and a question must be cut the same way: at every space, and with these kept whole
#: besides. They belong to the index, and change only when it is made again. From the archive's `citation_contracts.py`.
_KEPT_WHOLE = tuple(re.compile(form, re.I) for form in (
    r"\bsection\s+\d+[a-z]{0,3}\b",
    r"\bart(?:icle)?\.?\s+\d+[a-z]{0,3}\b",
    r"\border\s+[ivx]+\s+rule\s+\d+\b",
    r"\bair\s+\d{4}\s+(?:sc|hc|all|bom|cal|del|mad|kar|ker|gau|p&h)\s+\d+\b",
    r"\(?\d{4}\)?\s+\(?\d+\)?\s+scc\s+\d+\b",
    r"\b(?:ipc|crpc|cpc|ibc|sarfaesi|fema|cgst|sgst|igst|gst|ni\s+act|hma|hindu\s+marriage|special\s+marriage|companies\s+act"
    r"|negotiable\s+instruments|consumer\s+protection|arbitration(?:\s+and\s+conciliation)?)\b"))


def _cut(question: str) -> list[str]:
    return question.lower().split() + [one[0].lower().replace(" ", "_").replace(".", "") for form in _KEPT_WHOLE for one in form.finditer(question)]


#: A plus sign keeps SQLite to its list of each Act's provisions. Left to choose, it goes through the whole store's, which takes a second.
WHOLE = "+parent_chunk_id IS NULL"


class Acts(Store):
    """Sections, articles, rules and schedules. Each is stored whole, and its sub-sections and clauses once more by themselves, to be found by."""
    holds = "bare_act"

    @cached_property
    def titles(self) -> dict[str, str]:
        return {act: one["title"].rstrip(". ") for act, one in self._about.items()}

    @cached_property
    def _about(self) -> dict[str, dict[str, Any]]:
        with self._file.reading() as db:
            return {row["act_id"]: json.loads(row["record"]) for row in db.execute("SELECT act_id, record FROM acts")}

    @cached_property
    def as_of(self) -> date:
        """When India Code was read for this store."""
        return date.fromisoformat(re.split(r"[\\/]", self._made["built_from"]["india_code"])[-1])

    def provisions(self, act: str) -> list[str]:
        """The Act's provisions, in its own order."""
        with self._file.reading() as db:
            return [row[0] for row in db.execute(f"SELECT section_number FROM chunks WHERE doc_type = ? AND act_id = ? AND {WHOLE} "
                                                 "ORDER BY +pos", (self.holds, act))]

    def within(self, act: str) -> Any:
        import numpy as np
        only = np.zeros(self.passages, dtype=bool)
        with self._file.reading() as db:
            only[[row[0] for row in db.execute("SELECT pos FROM chunks WHERE doc_type = ? AND act_id = ?", (self.holds, act))]] = True
        return only

    @cached_property
    def by_title(self) -> dict[str, str]:
        """Each Act by its title as the references of the judgments write it: in small letters, without "The" and without commas. A title that several
        Acts have leads to none of them."""
        written = [(title.casefold().removeprefix("the ").replace(",", ""), act) for act, title in self.titles.items()]
        often = Counter(title for title, _ in written)
        return {title: act for title, act in written if often[title] == 1}

    @staticmethod
    def _part_of(row: Any) -> Hit:
        return Hit(row["pos"], (row["act_id"], row["section_number"]), _lines(json.loads(row["blob"])["full_text"]))

    def passage(self, source: Source) -> Passage:
        act, provision = source
        row = self._rows(f"act_id = ? AND section_number = ? AND {WHOLE}", act, provision)[0]
        held, title = json.loads(row["blob"]), self.titles[act]
        return Passage("P", held["chunk_id"], None, f"{title}, {provision_for_a_reader(provision, title)}", _lines(held["full_text"]), self._version(act))

    def source_of(self, document: str) -> Source:
        row = self._rows("chunk_id = ?", document)
        self._must(bool(row))
        return row[0]["act_id"], row[0]["section_number"]

    def _version(self, act: str) -> str:
        about = self._about[act]
        try:
            on = f"{self.as_of.day} {self.as_of:%B %Y}"
        except (ValueError, KeyError, TypeError) as error:
            records.record_failure(error, part="authority sources")
            on = "an unknown acquisition date"
        text = f"India Code's text of {on}" if about["source"].startswith("india_code") and not on.startswith("an unknown") else (
            "The acquisition date is unknown. Later amendments may be missing.")
        if on.startswith("an unknown"):
            return "The acquisition and effective dates are unknown. Later amendments may be missing."
        return {"in force": f"in force on {on}", None: "whether it is in force, the library does not say"}.get(
            about["standing"], f"not in force on {on}") + f"; {text}"


def _lines(held: str) -> str:
    """A provision's words. The store's own first line, which names the Act, is not the Act's; nor is spacing that came from a printed page."""
    return "\n".join(line for line in (" ".join(one.split()) for one in held.split("\n")[1:]) if line)


class Judgments(Store):
    """Paragraphs, as the judgment numbers them; or, where it numbers none, the passages the store cut it into."""
    holds = "case_law"

    @cached_property
    def _cases(self) -> dict[str, tuple[range, str, int]]:
        """Each judgment's places in the store, with the court and the year it is filed under."""
        found, at = {}, 0
        try:
            for one in json.loads((self._rows_at.parent / "judgments.json").read_text(encoding="utf-8")):
                _, court, year, _ = re.split(r"[\\/]", one["source_file"])
                found[one["case_id"]] = range(at, at + one["passages"]), court, int(year)
                at += one["passages"]
        except (OSError, ValueError, KeyError) as error:
            raise unavailable("CannotBeRead") from error
        self._must(at == self.passages)
        return found

    def _shelves(self) -> SimpleNamespace:
        """How many passages each judgment has, its year, and whose it is, all in the store's own order; and the names that no court is known by."""
        import numpy as np
        named = [(filed or "", self._cases[case][2]) for case, (filed,) in self._openings("court_as_filed").items()]
        gave = {one: court_of(*one) for one in set(named)}
        whose = np.array([gave[one] or "" for one in named])
        return SimpleNamespace(
            numbers={case: at for at, case in enumerate(self._cases)}, sizes=np.array([len(places) for places, _, _ in self._cases.values()]),
            years=np.array([year for _, year in named]), courts={court: whose == court for court in set(gave.values()) if court},
            unknown=sorted({filed for (filed, _), court in gave.items() if court is None}), called=np.array([gave[one] or one[0] for one in named]))

    def of(self, court: str | None, years: tuple[int, int], hidden: Iterable[str] = ()) -> Any:
        """Which judgments are of this court, or of any, and of these years: yes or no for each, in the store's own order."""
        import numpy as np
        shelves = self._open_once("shelves", self._shelves)
        those = (years[0] <= shelves.years) & (shelves.years <= years[1])
        if court is not None:
            those &= shelves.courts.get(court, np.zeros(len(those), dtype=bool))
        those[[shelves.numbers[case] for case in hidden if case in shelves.numbers]] = False
        return those

    def years_of(self, those: Any) -> tuple[int, int] | None:
        """The first and the last year of some judgments."""
        years = self._open_once("shelves", self._shelves).years[those]
        return (int(years.min()), int(years.max())) if len(years) else None

    def within(self, those: Any) -> Any:
        """The stored passages of some judgments."""
        import numpy as np
        return np.repeat(those, self._open_once("shelves", self._shelves).sizes)

    def number(self, case: str) -> int:
        """Where a judgment stands in the store's own order."""
        return self._open_once("shelves", self._shelves).numbers[case]

    @property
    def of_no_court(self) -> list[str]:
        """The names that the library files judgments under and that no court is known by."""
        return self._open_once("shelves", self._shelves).unknown

    def courts_of(self, those: Any) -> list[tuple[str, int, int]]:
        """Each court that gave some of these judgments, the Supreme Court first, with the first and the last year of them. One that no court is known by
        has the name that the library files it under."""
        shelves = self._open_once("shelves", self._shelves)
        found = [(str(court), *map(int, (years.min(), years.max()))) for court in sorted(set(shelves.called[those]))
                 for years in [shelves.years[those & (shelves.called == court)]]]
        return sorted(found, key=lambda one: one[0] != SUPREME)

    def has(self, case: str) -> bool:
        return case in self._cases

    # ----------------------------------------------------------------------------------------------------- who cites whom, and by what ---

    def _who_cites(self) -> dict[str, dict[str, list[int]]]:
        """For each judgment those that cite it, each with the stored passages where it does, by the library's own field. A judgment is not its own
        later treatment, and nor is one of an earlier year, which only a wrong link can bring."""
        found: dict[str, dict[str, list[int]]] = {}
        with self._file.reading() as db:
            for row in db.execute("SELECT pos, case_id, json_extract(blob, '$.cited_cases') AS cites FROM chunks WHERE doc_type = ? "
                                  "AND json_array_length(blob, '$.cited_cases') > 0 ORDER BY pos", (self.holds,)):
                for case in self._cited(json.loads(row["cites"])):
                    if case != row["case_id"] and self._cases[case][2] <= self._cases[row["case_id"]][2]:
                        found.setdefault(case, {}).setdefault(row["case_id"], []).append(row["pos"])
        return found

    def _cited(self, cites: Iterable[dict[str, Any]] | None) -> tuple[str, ...]:
        """The held judgments that a passage cites, each once, as its own field names them."""
        return tuple(dict.fromkeys(case for one in cites or () for case in one.get("case_ids") or () if case in self._cases))

    def cited_by(self, case: str) -> tuple[int, int | None]:
        """How many held judgments cite this one, and the year of the latest of them."""
        citing = self._open_once("cited", self._who_cites).get(case, {})
        return len(citing), max((self._cases[one][2] for one in citing), default=None)

    def citing(self, case: str) -> list[int]:
        """The stored passages of other judgments that cite this one."""
        return [at for places in self._open_once("cited", self._who_cites).get(case, {}).values() for at in places]

    def year(self, case: str) -> int:
        return self._cases[case][2]

    def since(self, case: str) -> Any:
        """The other judgments of the year of this one or of a later year, as `of` gives them."""
        return self.of(None, (self.year(case), 9999), hidden=[case])

    def naming(self, case: str) -> list[int]:
        """The stored passages of such judgments that have the names of its parties, whatever they cite: of those that a search for its name finds."""
        names = self._open_once("names", self._names)
        parties, held = names.parties[self.number(case)], names.held[self.number(case)]
        if sum(len(known_by(one)) for one in parties) < 2:
            return []  # One word leads to too much else.
        places, = self.by_words(held.name, [self.within(self.since(case))])
        return [hit.at for hit in self.found_at(places) for text in [Naming(hit.words)] if all(text.names(one) for one in parties if one.words)]

    def only(self, places: Iterable[int]) -> Any:
        """These stored passages alone, as a part of the store that can be searched."""
        import numpy as np
        those = np.zeros(self.passages, dtype=bool)
        those[list(places)] = True
        return those

    def whose(self, places: Sequence[int]) -> list[tuple[int, int]]:
        """Of which judgment each of these stored passages is, by its number, and of which year."""
        import numpy as np
        shelves = self._open_once("shelves", self._shelves)
        numbers = np.searchsorted(np.cumsum(shelves.sizes), np.asarray(places, dtype=int), side="right")
        return list(zip(numbers.tolist(), shelves.years[numbers].tolist(), strict=True))

    def nearest_in(self, cases: Sequence[str], question: str, meaning: Any = None) -> list[int]:
        """Where the passage of each judgment stands that is nearest to a question: in meaning or, where that is not known, by the words they share."""
        among = [self._cases[case][0] for case in cases]
        if meaning is not None:
            self._check(self._meaning_at, self._made["vector_index"].get("sha256"))
            index = self._open_once("meaning", self._meaning_index)
            return [index.nearest(meaning, places) for places in among]
        import numpy as np
        alone = [np.zeros(self.passages, dtype=bool) for _ in among]
        for one, places in zip(alone, among, strict=True):
            one[places.start:places.stop] = True
        return [next(iter(best), places.start) for best, places in zip(self.by_words(question, alone), among, strict=True)]

    def _parts(self, case: str) -> dict[str, list[int]]:
        """Where each paragraph's parts are, in the judgment's own order."""
        self._must(case in self._cases)
        places = self._cases[case][0]
        found: dict[str, list[int]] = {}
        with self._file.reading() as db:
            for row in db.execute("SELECT pos, case_id, json_extract(blob, '$.locator') AS at, json_extract(blob, '$.part') AS part FROM chunks "
                                  "WHERE doc_type = ? AND pos BETWEEN ? AND ? ORDER BY pos", (self.holds, places.start, places.stop - 1)):
                self._must(row["case_id"] == case)
                found.setdefault(_place(row["at"], row["part"]), []).append(row["pos"])
        return found

    def paragraphs(self, case: str) -> list[str]:
        return list(self._parts(case))

    def in_parts(self, case: str, places: Sequence[str], about: int) -> list[list[str]]:
        """These paragraphs of a judgment in parts of about so many characters each. None is cut: one that is longer is a part by itself."""
        within = self._cases[case][0]
        with self._file.reading() as db:
            sizes = {row["pos"]: row["size"] for row in db.execute(
                "SELECT pos, length(json_extract(blob, '$.full_text')) AS size FROM chunks WHERE doc_type = ? AND pos BETWEEN ? AND ?",
                (self.holds, within.start, within.stop - 1))}
        stored = self._parts(case)
        long = [sum(sizes[at] for at in stored[place]) for place in places]
        count, before, parts = -(-sum(long) // about), 0, {}
        for place, size in zip(places, long, strict=True):
            parts.setdefault(before * count // max(1, sum(long)), []).append(place)
            before += size
        return list(parts.values())

    def _part_of(self, row: Any) -> Hit:
        held = json.loads(row["blob"])
        return Hit(row["pos"], (row["case_id"], _place(held["locator"], held["part"])), _running(held["full_text"]),
                   self._cited(held.get("cited_cases")),
                   tuple((title, one.get("reference") or "") for one in held.get("sections_cited") or () if one.get("state") == "held"
                         for title in one.get("keys") or ()))

    def passage(self, source: Source) -> Passage:
        case, place = source
        places = self._parts(case).get(place)
        self._must(bool(places))
        held = [json.loads(row["blob"]) for row in self._rows("pos BETWEEN ? AND ? ORDER BY pos", places[0], places[-1])]
        first = held[0]
        self._must(all(row["case_id"] == case and row["case_name"] == first["case_name"] and
                       row["court_as_filed"] == first["court_as_filed"] and row["year"] == first["year"] for row in held))
        self._must(int(first["year"]) == self._cases[case][2])
        called = _full_title(first["case_name"], first["court_as_filed"], first["year"], first["own_citations"])
        return Passage("J", case, place, f"{called}, {_for_a_reader(place)}", _running(" ".join(one["full_text"] for one in held)), court=first["court_as_filed"],
                       year=int(first["year"]), version="The acquisition date is unknown. Later treatment or amendments may be missing."
                       + (" Cite by quotation because the judgment has no printed paragraph numbers." if place.startswith("passage") else ""))

    def verify_files(self, model: Path | None) -> None:
        super().verify_files(model)
        self._open_once("shelves", self._shelves)
        self._open_once("names", self._names)
        self._open_once("cited", self._who_cites)

    def find(self, name: str) -> Found:
        """The judgment that was asked for by its parties or by a citation, or the full titles of those that come near."""
        return self._open_once("names", self._names).find(name)

    def title(self, case: str) -> str:
        return next(one.title for one in self._open_once("names", self._names).held if one.case == case)

    def _openings(self, *fields: str) -> dict[str, list[Any]]:
        """What the first stored passage of each judgment has in these fields."""
        first = json.dumps([places.start for places, _, _ in self._cases.values()])
        wanted = ", ".join(f"'$.{one}'" for one in ("case_id", *fields))  # with two or more, the answer is always a list
        with self._file.reading() as db:
            rows = db.execute(f"SELECT case_id, json_extract(blob, {wanted}) AS said FROM chunks WHERE doc_type = ? AND pos IN (SELECT value FROM json_each(?)) "
                              "ORDER BY pos", (self.holds, first)).fetchall()
        self._must([row["case_id"] for row in rows] == list(self._cases))
        return {row["case_id"]: json.loads(row["said"])[1:] for row in rows}

    def _names(self) -> Names:
        """Every judgment by its parties, its court, its year and its citations, as its first stored passage gives them."""
        named = {case: [one or "" for one in said]  # what a judgment lacks keeps no other from opening
                 for case, said in self._openings("case_name", "court_as_filed", "year", "own_citations").items()}
        return Names(Held(case, _full_title(name, court, year, cited), name, court, self._cases[case][2],
                          tuple((one["text"], bool(one["confirmed"])) for one in cited)) for case, (name, court, year, cited) in named.items())


def _full_title(name: str, court: str, year: str, citations: Iterable[dict[str, Any]]) -> str:
    """A judgment as NM names it to a reader: its parties, its first confirmed citation, its court and its year."""
    cited = next((f", {one['text']}" for one in citations if one["confirmed"]), "")
    return f"{name}{cited} ({court}, {year})"


_OPENING = "opening of the judgment"


def _place(held: str, part: int) -> str:
    """A label's second half (docs/03_design/shared.md, section 3). What comes before the first numbered paragraph can be very long, so each
    part of it has a place of its own."""
    return f"opening.{part}" if held == _OPENING else held.replace(" ", ".")


def _for_a_reader(place: str) -> str:
    if place.startswith("opening"):
        return f"its opening, part {place.partition('.')[2]}"
    return f"paragraph {place}" if place[0].isdigit() else f"{place.replace('.', ' ')} (its paragraphs are not numbered)"


_NAMED_PLACE = re.compile(r"(.+), (?:its (opening), part (\d+)|paragraph (\d\S*)|(passage \d+) \(its paragraphs are not numbered\))\W*", re.I | re.S)


def place_named(name: str) -> tuple[str, str | None]:
    """A judgment's full title and the place after it, as NM names a place to a reader; or the name as it is."""
    if (found := _NAMED_PLACE.fullmatch(name)) is None:
        return name, None
    return found[1], f"opening.{found[3]}" if found[2] else found[4] or found[5]


def _running(held: str) -> str:
    """A paragraph's words, without the line breaks and spacing of the page it came from."""
    return " ".join(held.split())


def publication(made: Path) -> tuple[str, dict[str, str | None]]:
    """Edition identity comes from the sealed lineage contents, which name each component's exact bytes."""
    known = {}
    for name in ("bare_acts.lineage.json", "judgments.lineage.json"):
        try:
            path = made / name
            known[name] = file_digest(path) if path.is_file() else None
        except OSError as error:
            records.record_failure(error, part="authority sources")
            known[name] = None
    return "library-" + hashlib.sha256(json.dumps(known, sort_keys=True).encode("utf-8")).hexdigest(), known
