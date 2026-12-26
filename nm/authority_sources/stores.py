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
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Any

from nm import records
from nm.authority_sources.case_names import Found, Held, Names
from nm.authority_sources.meaning import MODEL
from nm.authority_sources.nearest import Nearest, card
from nm.authority_sources.names import provision_for_a_reader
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

    def by_words(self, question: str, within: Any = None) -> list[int]:
        """The places of the passages that share the question's words, best first."""
        self._check(self._words_at, self._made["bm25"].get("sha256"))
        index = self._open_once("words", self._word_index)
        import numpy as np
        wanted = [word for word in _cut(question) if word in index.vocab_dict]
        if not wanted:
            return []
        scores = index.get_scores(wanted)
        if within is not None:
            scores = np.where(within, scores, 0)
        best = np.argsort(-scores, kind="stable")[:NEAREST]
        return [int(one) for one in best if scores[one] > 0]

    def by_meaning(self, meaning: Any, within: Any = None) -> list[int]:
        """The places of the passages nearest in meaning, best first."""
        self._check(self._meaning_at, self._made["vector_index"].get("sha256"))
        return self._open_once("meaning", self._meaning_index).to(meaning, NEAREST, within)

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

    def found_at(self, places: list[int]) -> list[tuple[Source, str]]:
        """The section or paragraph that each stored passage belongs to, with the passage's own words."""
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

    @staticmethod
    def _part_of(row: Any) -> tuple[Source, str]:
        return (row["act_id"], row["section_number"]), _lines(json.loads(row["blob"])["full_text"])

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

    def within(self, court: str | None, first: int | None, last: int | None, hidden: frozenset[str] = frozenset()) -> Any:
        import numpy as np
        only = np.zeros(self.passages, dtype=bool)
        for case, (places, where, year) in self._cases.items():
            if (court is None or (where == "Supreme Court") == (court == "Supreme Court")) and (first or 0) <= year <= (last or 9999) and case not in hidden:
                only[places.start:places.stop] = True
        return only

    def has(self, case: str) -> bool:
        return case in self._cases

    def holds_court(self, court: str) -> bool:
        """Whether the sealed index contains this broad court collection at all."""
        return any((where == "Supreme Court") == (court == "Supreme Court") for _, where, _ in self._cases.values())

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

    @staticmethod
    def _part_of(row: Any) -> tuple[Source, str]:
        held = json.loads(row["blob"])
        return (row["case_id"], _place(held["locator"], held["part"])), _running(held["full_text"])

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
        self._open_once("names", self._names)

    def find(self, name: str) -> Found:
        """The judgment that was asked for by its parties or by a citation, or the full titles of those that come near."""
        return self._open_once("names", self._names).find(name)

    def title(self, case: str) -> str:
        return next(one.title for one in self._open_once("names", self._names).held if one.case == case)

    def _names(self) -> Names:
        """Every judgment by its parties, its court, its year and its citations, as its first stored passage gives them."""
        first = json.dumps([places.start for places, _, _ in self._cases.values()])
        with self._file.reading() as db:
            rows = db.execute("SELECT case_id, json_extract(blob, '$.case_name', '$.court_as_filed', '$.year', '$.own_citations') AS named FROM chunks "
                              "WHERE doc_type = ? AND pos IN (SELECT value FROM json_each(?)) ORDER BY pos", (self.holds, first)).fetchall()
        self._must([row["case_id"] for row in rows] == list(self._cases))
        named = {row["case_id"]: [one or "" for one in json.loads(row["named"])] for row in rows}  # what a judgment lacks keeps no other from opening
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
