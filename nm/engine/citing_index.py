"""Build and read the local reverse index of held judgment citations (R3.5, D492)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from nm.core_engine.citations import CaseIdentityIndex
from nm.core_engine.retrieval import HybridSearcher, SearchUnavailable

FORMAT = "nm_citing_judgments_v1"
BATCH = 500
SCHEMA = (
    "create table manifest (key text primary key, value text not null);",
    "create table links (",
    "    target text not null, position integer not null, citing text not null, chunk_id text not null,",
    "    year integer not null, decided_on text not null, primary key (target, position)",
    ");",
    "create index citing_order on links (target, year desc, decided_on desc, citing, position);",
    "create table ambiguous (target text not null, position integer not null, primary key (target, position));",
)


class CitingIndexUnavailable(RuntimeError):
    """The auxiliary index cannot answer for the checked judgment store."""


@dataclass(frozen=True)
class CitingLink:
    case_id: str
    position: int
    chunk_id: str
    decided_on: str


@dataclass(frozen=True)
class CitingPage:
    links: tuple[CitingLink, ...]
    more: bool
    ambiguous: int
    fingerprint: str


def citation_targets(row, held_case_ids):
    """The exact and unresolved held targets already recorded for a passage."""
    given = row.get("cited_cases")
    if not isinstance(given, list):
        raise CitingIndexUnavailable("A held passage's citation links cannot be read")
    if not given:
        return set(), set()
    text = " ".join(row["full_text"].split())
    exact, ambiguous = set(), set()
    for link in given:
        candidates = link.get("case_ids") if isinstance(link, dict) else None
        if not isinstance(candidates, list) or any(not isinstance(item, str) or not item.strip() for item in candidates):
            raise CitingIndexUnavailable("A held citation's case identities cannot be read")
        distinct = set(candidates)
        held = (distinct & held_case_ids) - {row["case_id"]}
        if not held:
            continue
        citation = link.get("citation")
        written = " ".join(citation.split()) if isinstance(citation, str) else ""
        if not written or written not in text:
            raise CitingIndexUnavailable("A recorded citation cannot be placed in its held passage")
        (exact if len(distinct) == 1 else ambiguous).update(held)
    return exact, ambiguous


def _date_key(raw_year, raw_date):
    year_text = str(raw_year or "")
    year = int(year_text) if len(year_text) == 4 and year_text.isdecimal() else 0
    if isinstance(raw_date, str):
        for form in ("%d %B, %Y", "%d %B %Y", "%d %b, %Y", "%d %b %Y", "%Y-%m-%d"):
            try:
                decided = datetime.strptime(" ".join(raw_date.split()), form).date()
            except ValueError:
                continue
            if not year or decided.year == year:
                return decided.year, decided.isoformat()
            break
    return year, ""


class CitingIndex:
    def __init__(self, database: Path):
        self.database = Path(database)

    def page(self, target, revision, *, count, skip):
        """Read one page under the revision from which its links were built."""
        try:
            with closing(sqlite3.connect(self.database.resolve().as_uri() + "?mode=ro", uri=True)) as con:
                con.execute("begin")
                manifest = dict(con.execute("select key, value from manifest"))
                if not revision or manifest.get("format") != FORMAT or manifest.get("judgment_revision") != revision:
                    raise CitingIndexUnavailable("The citing index belongs to a different judgment store")
                rows = con.execute(
                    "select citing, position, chunk_id, decided_on from links where target=? "
                    "order by year desc, decided_on desc, citing, position limit ? offset ?",
                    (target, count + 1, skip),
                ).fetchall()
                (ambiguous,) = con.execute("select count(*) from ambiguous where target=?", (target,)).fetchone()
        except (OSError, sqlite3.Error) as exc:
            raise CitingIndexUnavailable("The citing index could not be read") from exc
        fingerprint = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
        return CitingPage(tuple(CitingLink(*row) for row in rows[:count]), len(rows) > count, ambiguous, fingerprint)

    def build(self, judgments, cases):
        """Write a new database from one held snapshot. Publish it only when complete."""
        if self.database.exists():
            raise FileExistsError(self.database)
        with NamedTemporaryFile(dir=self.database.parent, suffix=".sqlite3", delete=False) as scratch:
            candidate = Path(scratch.name)
        try:
            with judgments.snapshot_scope(), closing(sqlite3.connect(candidate)) as con:
                _, _, size = judgments._open()
                revision = judgments.revision()
                held_case_ids = judgments.judgment_case_ids()
                case_fingerprint, dates = cases.decision_dates(held_case_ids)
                date_keys = {}
                con.executescript("\n".join(SCHEMA))
                for start in range(0, size, BATCH):
                    positions = list(range(start, min(start + BATCH, size)))
                    rows = judgments.read(positions)
                    if set(rows) != set(positions):
                        raise SearchUnavailable("Some judgment passages could not be read for the citing index")
                    for position, row in rows.items():
                        exact, ambiguous = citation_targets(row, held_case_ids)
                        if exact:
                            case_id = row["case_id"]
                            if case_id not in date_keys:
                                date_keys[case_id] = _date_key(row.get("year"), dates[case_id])
                            year, day = date_keys[case_id]
                            con.executemany("insert into links values (?,?,?,?,?,?)",
                                            [(target, position, case_id, row["chunk_id"], year, day) for target in exact])
                        if ambiguous:
                            con.executemany("insert into ambiguous values (?,?)",
                                            [(target, position) for target in ambiguous])
                counts = {table: con.execute(f"select count(*) from {table}").fetchone()[0]
                          for table in ("links", "ambiguous")}
                manifest = {"format": FORMAT, "judgment_revision": revision, "case_index": case_fingerprint,
                            "passages": str(size), **{key: str(value) for key, value in counts.items()}}
                con.executemany("insert into manifest values (?,?)", manifest.items())
                con.commit()
            # Publish on the same volume without replacing another build.
            if os.name == "nt":
                candidate.rename(self.database)
            else:
                os.link(candidate, self.database)
        finally:
            candidate.unlink(missing_ok=True)
        return counts


def main():
    parser = argparse.ArgumentParser(description="Build a local reverse index of held judgment citations")
    parser.add_argument("--library-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="a new SQLite file in the build copy")
    args = parser.parse_args()
    search = HybridSearcher.local(root=args.library_root)
    cases = CaseIdentityIndex.local(root=args.library_root)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    counts = CitingIndex(args.out).build(search.collections["judgment"], cases)
    print(f"Indexed {counts['links']} exact citing passages and {counts['ambiguous']} unresolved target references.")


if __name__ == "__main__":
    main()
