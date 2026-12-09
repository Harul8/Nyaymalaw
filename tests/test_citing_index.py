"""Tool 8 uses checked source positions and exact held links in a tiny real passage store."""
import json
import sqlite3
from contextlib import closing

import pytest

from nm.core_engine.retrieval import DIMENSIONS, EMBED_MODEL, LocalCollection
from nm.engine.citing_index import CitingIndex, CitingIndexUnavailable
from tests.test_citation_check import JUDGMENTS, _build

TARGET = "SYN_1973_ALPHA"
EARLIER = "SYN_1980_BETA"
LATER = "SYN_1980_GAMMA"
OTHER = "SYN_1985_DELTA_A"
REFERENCE = "(1973) 4 SCC 225"


@pytest.fixture
def citing_store(tmp_path):
    held = {case_id: JUDGMENTS[case_id] for case_id in (TARGET, EARLIER, LATER, OTHER)}
    rows = [
        (TARGET, "The court set out the issue.", []),
        (EARLIER, f"On this point {REFERENCE} was followed.", [[TARGET], [TARGET]]),
        (LATER, f"The proposition in {REFERENCE} was distinguished on its facts.", [[TARGET]]),
        (OTHER, f"The parties relied on {REFERENCE}.", [[TARGET, LATER]]),
    ]
    folder = tmp_path / "judgments"
    folder.mkdir()
    with closing(sqlite3.connect(folder / "chunks.db")) as db:
        db.execute("create table chunks (doc_type text, pos integer, chunk_id text, act_id text, case_id text, "
                   "section_number text, parent_chunk_id text, blob text, primary key (doc_type, pos))")
        for pos, (case_id, text, links) in enumerate(rows):
            row = {"doc_type": "case_law", "case_id": case_id, "chunk_id": f"{case_id}-1", "locator": "1",
                   "full_text": text, "year": str(held[case_id][1]), "court": held[case_id][0],
                   "case_name": held[case_id][2], "citation": REFERENCE if case_id == TARGET else "",
                   "cited_cases": [{"citation": REFERENCE, "case_ids": options} for options in links]}
            db.execute("insert into chunks values (?,?,?,?,?,?,?,?)",
                       ("case_law", pos, row["chunk_id"], None, case_id, None, None, json.dumps(row)))
        db.commit()
    lineage = folder / "lineage.json"
    lineage.write_text(json.dumps({"schema": 1, "doc_type": "case_law", "model": EMBED_MODEL, "dimensions": DIMENSIONS,
                                   "passages": len(rows), "vector_index": {"path": "vectors.index"},
                                   "bm25": {"path": "words"}, "passage_store": {"path": "chunks.db"}}), encoding="utf-8")
    store = LocalCollection(corpus_dir=folder, lineage=lineage, doc_type="case_law", models=None)
    cases = _build(tmp_path, held=held)
    return store, cases


def test_citing_index_pages_exact_passages_by_decision_date(citing_store, tmp_path):
    store, cases = citing_store
    index = CitingIndex(tmp_path / "citing.sqlite3")
    assert index.build(store, cases) == {"links": 2, "ambiguous": 2}
    revision = store.revision()
    first = index.page(TARGET, revision, count=1, skip=0)
    second = index.page(TARGET, revision, count=1, skip=1)
    assert [link.case_id for page in (first, second) for link in page.links] == [LATER, EARLIER]
    assert first.links[0].decided_on == "1980-05-09" and first.more and not second.more
    assert first.fingerprint == second.fingerprint and first.ambiguous == second.ambiguous == 1
    assert index.page(OTHER, revision, count=1, skip=0).links == ()
    unresolved = index.page(LATER, revision, count=1, skip=0)
    assert unresolved.links == () and unresolved.ambiguous == 1
    assert store.read([first.links[0].position])[2]["chunk_id"] == first.links[0].chunk_id


def test_citing_index_refuses_missing_stale_and_existing_destinations(citing_store, tmp_path):
    store, cases = citing_store
    index = CitingIndex(tmp_path / "citing.sqlite3")
    with pytest.raises(CitingIndexUnavailable, match="could not be read"):
        index.page(TARGET, store.revision(), count=1, skip=0)
    index.build(store, cases)
    previous = index.database.read_bytes()
    with pytest.raises(CitingIndexUnavailable, match="different judgment store"):
        index.page(TARGET, "a different revision", count=1, skip=0)
    with pytest.raises(FileExistsError):
        index.build(store, cases)
    assert index.database.read_bytes() == previous


def test_citing_index_keeps_year_only_results_without_inventing_a_decision_date(citing_store, tmp_path):
    store, cases = citing_store
    with closing(sqlite3.connect(cases.database)) as db:
        db.execute("update cases set decided_on=null where case_id=?", (LATER,))
        db.commit()
    index = CitingIndex(tmp_path / "citing.sqlite3")
    index.build(store, cases)
    page = index.page(TARGET, store.revision(), count=2, skip=0)
    assert [(link.case_id, link.decided_on) for link in page.links] == [(EARLIER, "1980-03-02"), (LATER, "")]


def test_citing_index_cannot_publish_a_link_missing_from_its_passage(citing_store, tmp_path):
    store, cases = citing_store
    with closing(sqlite3.connect(store.corpus_dir / "chunks.db")) as db:
        (blob,) = db.execute("select blob from chunks where pos=1").fetchone()
        row = json.loads(blob)
        row["full_text"] = "A different passage with no such citation."
        db.execute("update chunks set blob=? where pos=1", (json.dumps(row),))
        db.commit()
    index = CitingIndex(tmp_path / "citing.sqlite3")
    with pytest.raises(CitingIndexUnavailable, match="cannot be placed"):
        index.build(store, cases)
    assert not index.database.exists()
