"""Tool 8 uses checked source positions and exact held links in a tiny real passage store."""
import json
import sqlite3
from contextlib import closing

import pytest

from nm.core_engine.retrieval import DIMENSIONS, EMBED_MODEL, HybridSearcher, LocalCollection
from nm.engine.citing_index import CitingIndex, CitingIndexUnavailable
from nm.engine.library import JUDGMENT, LawUnavailable, Library, Note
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


@pytest.fixture
def citing_tool(citing_store, tmp_path):
    store, cases = citing_store
    with closing(sqlite3.connect(cases.database)) as db:
        db.executemany("insert into treatment values (?,?,?,?,?,?)", [
            (TARGET, LATER, 1980, "distinguished", "scope", f"{REFERENCE} was distinguished on its facts."),
            (TARGET, EARLIER, 1980, "followed", "positive", f"{REFERENCE} was followed."),
        ])
        db.commit()
    index = CitingIndex(tmp_path / "citing.sqlite3")
    index.build(store, cases)
    library = Library(HybridSearcher({JUDGMENT: store}), cases, citing_index=index)
    (target,) = library.find_judgment(citation=REFERENCE).shown
    return library, target.label


def test_tool_eight_gives_exact_passages_and_target_relative_treatment(citing_tool):
    library, target = citing_tool
    result = library.citing_judgments(target, count=1)
    (shown,) = result.shown
    (quoted,) = shown.pieces
    assert quoted.text == f"The proposition in {REFERENCE} was distinguished on its facts."
    assert shown.citing.decided_on == "1980-05-09" and shown.citing.treatment_checked
    (treatment,) = shown.citing.treatments
    assert treatment.verb == "distinguished" and treatment.source.label == shown.label
    assert treatment.source.pieces == shown.pieces and shown.adverse_treatments == ()
    receipt = library.calls[-1]
    assert receipt["asked"] == {"label": target, "count": 1, "skip": 0}
    assert receipt["citing_index"] == result.citing_index and receipt["citing_treatment_index"] == result.citing_treatment_index
    assert receipt["citing"] == [{"label": shown.label, "position": 2, "decided_on": "1980-05-09",
                                  "treatment": {"checked": True, "records": [
                                      {"verb": "distinguished", "label": shown.label, "positions": [2]}]}}]
    assert result.more == (JUDGMENT,) and result.notes == (Note("citing_ambiguous", {"label": target, "count": 1}),)
    assert library.run(receipt["tool"], receipt["asked"]).shown == result.shown
    following = library.citing_judgments(target, count=1, skip=1)
    (older,) = following.shown
    assert older.citing.treatments[0].verb == "followed" and not following.more
    owned = library.passages()
    assert (owned[shown.label]["case_id"], owned[older.label]["case_id"]) == (LATER, EARLIER)
    assert owned[shown.label]["pieces"][0]["digest"] == quoted.digest


def test_tool_eight_separates_unavailable_empty_and_ambiguous_results(citing_tool):
    library, target = citing_tool
    assert library.citing_judgments("J99").notes == (Note("not_given", {"label": "J99"}),)
    later = library.citing_judgments(target, count=1).shown[0].label
    ambiguous = library.citing_judgments(later)
    assert ambiguous.shown == () and ambiguous.notes == (Note("citing_ambiguous", {"label": later, "count": 1}),)
    (other,) = library.find_judgment(name=JUDGMENTS[EARLIER][2]).shown
    assert library.passages()[other.label]["case_id"] == EARLIER
    empty = library.citing_judgments(other.label)
    assert empty.shown == () and empty.citing_index and [note.code for note in empty.notes] == ["nothing_found"]
    with closing(sqlite3.connect(library.citing_index.database)) as db:
        db.execute("update manifest set value='wrong revision' where key='judgment_revision'")
        db.commit()
    stale = library.citing_judgments(target)
    assert stale.shown == () and stale.citing_index is None
    assert stale.notes == (Note("citing_unchecked", {"label": target}),)


def test_tool_eight_withholds_a_forged_link_and_keeps_a_verified_neighbour(citing_tool):
    library, target = citing_tool
    with closing(sqlite3.connect(library.citing_index.database)) as db:
        db.execute("update links set position=3, citing=?, chunk_id=? where position=2", (OTHER, f"{OTHER}-1"))
        db.commit()
    result = library.citing_judgments(target)
    (shown,) = result.shown
    assert library.passages()[shown.label]["case_id"] == EARLIER
    assert Note("citing_passages_unread", {"label": target, "count": 1}) in result.notes
    assert all(record["case_id"] != OTHER for record in library.passages().values())


def test_tool_eight_keeps_citing_passages_when_treatment_is_unavailable(citing_tool):
    library, target = citing_tool
    with closing(sqlite3.connect(library.cases.database)) as db:
        db.execute("drop table treatment")
        db.commit()
    result = library.citing_judgments(target)
    assert len(result.shown) == 2 and result.citing_treatment_index is None
    assert all(item.pieces and not item.citing.treatment_checked and not item.citing.treatments for item in result.shown)
    assert sum(note.code == "citing_treatment_unchecked" for note in result.notes) == 2


def test_tool_eight_uses_the_judgment_store_outage_contract(citing_tool):
    library, target = citing_tool
    library.search.collections[JUDGMENT].lineage.unlink()
    with pytest.raises(LawUnavailable) as stopped:
        library.citing_judgments(target, count=2, skip=1)
    assert stopped.value.stores == ("judgments",)
    assert stopped.value.tool == "citing_judgments"
    assert stopped.value.asked == {"label": target, "count": 2, "skip": 1}
