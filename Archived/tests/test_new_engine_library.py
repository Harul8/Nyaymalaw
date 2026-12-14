"""The search agent's seven tools over a stand-in library (plan R3.3; D461, D462, D477, D486).

The stand-in is invented Acts and judgments in the production store columns, with a real word index (bm25s, built as the library's
is) and an exact vector index (faiss) over them; the meaning model is a stand-in that hashes words, so these tests prove the
mechanics - what is given, under which label, in which order, and what is said when something is not there - never the quality of
a meaning search. Nothing here is Indian law.
"""
from __future__ import annotations

import json
import os
import sqlite3
import zlib

import pytest

np = pytest.importorskip("numpy")
faiss = pytest.importorskip("faiss")
bm25s = pytest.importorskip("bm25s")

from nm.core_engine.citations import CaseIdentityIndex, IndexUnavailable  # noqa: E402
from nm.core_engine.retrieval import (  # noqa: E402
    DIMENSIONS,
    EMBED_MODEL,
    HybridSearcher,
    LocalCollection,
    SearchUnavailable,
    UnreadAliases,
)
from nm.engine import library as held  # noqa: E402
from nm.engine.library import LawUnavailable, Library  # noqa: E402
from nm.shared.citation_contracts import (  # noqa: E402
    act_alias_index,
    bm25_tokens,
    find_reporter_citations,
    instrument_key,
)
from nm.shared.text_contracts import words  # noqa: E402
from tests.synthetic_index import IDENTITY_SCHEMA  # noqa: E402

SIZE = 32
A_ID, A_NAME = "UNION OF INDIA_2001_7_THE SALE OF WIDGETS ACT, 2001", "Union Of India 2001 7 The Sale Of Widgets Act, 2001"
COPY_ID = A_ID + "_COPY"
B_ID, B_NAME = ("TELANGANA_1990_3_THE ANDHRA PRADESH WIDGET MARKETS ACT, 1990",
                "Telangana 1990 3 The Andhra Pradesh Widget Markets Act, 1990")
T1_ID, T1_NAME = "UNION OF INDIA_1980_2_THE WIDGET TAX ACT, 1980", "Union Of India 1980 2 The Widget Tax Act, 1980"
T2_ID, T2_NAME = "UNION OF INDIA_1995_4_THE WIDGET TAX ACT, 1995", "Union Of India 1995 4 The Widget Tax Act, 1995"
NOT_IN_FORCE = "not in force according to India Code (checked 19 Oct 2026)"
CLAUSES = [f"({letter}) widgets of the {name} class, being those described in the register kept for that class;"
           for letter, name in zip("abcdef", ("first", "second", "third", "fourth", "fifth", "sixth"), strict=True)]


def vector(text):
    value = np.zeros(SIZE, dtype="float32")
    for word in words(text):
        value[zlib.crc32(word.encode()) % SIZE] += 1
    norm = np.linalg.norm(value)
    return value / norm if norm else value


class Meaning:
    """The stand-in meaning model: words hashed into a small vector. It has nothing else - no reranker."""

    def encode(self, queries):
        return np.stack([vector(query) for query in queries]), [(at, at + 1) for at in range(len(queries))]


def part(act_id, name, section, title, text, *, piece="", parent="", standing=None):
    designation = (f"s.{section}" if section[0].isdigit() else section.replace("_", " ")) + piece
    row = {"chunk_id": f"{act_id}_{section}{piece}", "doc_type": "bare_act", "act_id": act_id, "act_name": name,
           "section_number": section, "section_title": title, "atom_type": "clause" if piece else "section_head",
           "parent_chunk_id": parent, "full_text": f"{name},  — {designation}: {title}\n{text}"}
    if standing:
        row["standing"] = standing
    return row


def section(act_id, name, number, title, text, pieces=(), standing=None):
    head = part(act_id, name, number, title, f"{number}. {title}\n{text}", standing=standing)
    return [head] + [part(act_id, name, number, title, each, piece=each[:3], parent=head["chunk_id"], standing=standing)
                     for each in pieces]


ACT_ROWS = [
    *section(A_ID, A_NAME, "1", "Short title.", "This Act may be called the Sale of Widgets Act, 2001."),
    *section(A_ID, A_NAME, "2", "Delivery of widgets.",
             "(1) The seller shall deliver the widgets on the day agreed.\n(2) Where no day is agreed, delivery is due within a "
             "reasonable time.",
             ("(1) The seller shall deliver the widgets on the day agreed.",
              "(2) Where no day is agreed, delivery is due within a reasonable time.")),
    *section(A_ID, A_NAME, "3", "Time of the essence.", "Time is of the essence of a widget contract when the parties so agree."),
    *section(A_ID, A_NAME, "4", "Reasonable time.",
             "What is a reasonable time is a question of fact; sections 2 and 3 apply, and so does section 77."),
    *section(A_ID, A_NAME, "5", "Classes of widgets.", "Widgets are of these classes:\n" + "\n".join(CLAUSES), CLAUSES),
    *section(A_ID, A_NAME, "Schedule_1_part_2", "Schedule (part 2)", "FORM OF WIDGET RECEIPT\nReceived the widgets described."),
    *section(COPY_ID, A_NAME, "3", "Time of the essence.", "Time is of the essence of a widget contract when the parties so agree."),
    *section(B_ID, B_NAME, "1", "Markets.", "Every widget market shall be licensed by the Collector.", standing=NOT_IN_FORCE),
    *section(T1_ID, T1_NAME, "1", "Tax.", "A tax on widgets is levied at one rupee."),
    *section(T2_ID, T2_NAME, "1", "Tax.", "A tax on widgets is levied at two rupees."),
]

X_ID, Y_ID, Z_ID = "SYN_2010_WIDGETCO_VS_GADGETCO", "SYN_2015_HOLDEN_VS_STATE", "SYN_2016_ABSENT"


def passage(case_id, name, court, year, citation, locator, text, number, part=1, parts=1):
    return {"chunk_id": f"{case_id}_P{number:04d}", "doc_type": "case_law", "case_id": case_id, "case_name": name,
            "citation": citation, "court": court, "year": str(year), "locator": locator,
            "paragraph_num": locator if locator.isdigit() else "", "part": part, "parts": parts,
            "paragraph_type": "ratio", "full_text": text}


X = (X_ID, "Widgetco Ltd vs Gadgetco Ltd", "Andhra HC (Pre-Telangana)", 2010, "AIR 2010 AP 100")
Y = (Y_ID, "Holden vs State Of Testland", "Supreme Court of India", 2015, "(2015) 3 SCC 10")
JUDGMENT_ROWS = [
    passage(*X, "opening of the judgment", "Widgetco Ltd, appellant, against Gadgetco Ltd, respondent.", 1),
    passage(*X, "1", "1. The appeal concerns a delayed delivery of widgets.", 2),
    passage(*X, "2", "2. The buyer said time is of the essence of the contract.", 3, part=1, parts=2),
    passage(*X, "2", "The seller answered that no day was ever agreed.", 4, part=2, parts=2),
    passage(*X, "3", "3. We hold that delivery within a reasonable time was due.", 5),
    passage(*Y, "1", "1. A licence for a widget market is required.", 1),
    passage(*Y, "2", "2. The Collector may refuse a licence for reasons recorded.", 2),
]


def store(folder, doc_type, rows):
    folder.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(folder / "chunks.db") as db:
        db.execute("create table chunks (doc_type text, pos integer, chunk_id text, act_id text, case_id text, "
                   "parent_chunk_id text, atom_type text, section_number text, blob text, primary key (doc_type, pos))")
        for position, row in enumerate(rows):
            db.execute("insert into chunks values (?,?,?,?,?,?,?,?,?)", (
                doc_type, position, row["chunk_id"], row.get("act_id"), row.get("case_id"), row.get("parent_chunk_id") or None,
                row.get("atom_type"), row.get("section_number"), json.dumps(row)))
    db.close()
    lineage = folder / "lineage.json"
    lineage.write_text(json.dumps({"schema": 1, "doc_type": doc_type, "model": EMBED_MODEL, "dimensions": DIMENSIONS,
                                   "passages": len(rows), "vector_index": {"path": "vectors.index"}, "bm25": {"path": "words"},
                                   "passage_store": {"path": "chunks.db"}}), encoding="utf-8")
    vocab, ids = {}, []
    for row in rows:
        ids.append([vocab.setdefault(token, len(vocab)) for token in bm25_tokens(row["full_text"])])
    words_index = bm25s.BM25(k1=1.5, b=0.75, delta=0.5, method="robertson", idf_method="robertson")
    words_index.index(bm25s.tokenization.Tokenized(ids=ids, vocab=vocab), show_progress=False)
    words_index.save(str(folder / "words"))
    vectors = faiss.IndexFlatIP(SIZE)
    vectors.add(np.stack([vector(row["full_text"]) for row in rows]))
    return lineage, bm25s.BM25.load(str(folder / "words")), vectors


def collection(folder, doc_type, rows, copies=None):
    lineage, words_index, vectors = store(folder, doc_type, rows)
    held_store = LocalCollection(corpus_dir=folder, lineage=lineage, doc_type=doc_type, models=Meaning(), copies=copies)
    held_store._words, held_store._vectors = words_index, vectors

    def no_reranker(*_, **__):
        raise AssertionError("The new engine's tools never rerank (D486)")

    held_store.rerank = no_reranker
    return held_store


def cases(folder):
    database = folder / "identity.db"
    con = sqlite3.connect(database)
    con.executescript(IDENTITY_SCHEMA)
    for case_id, title, court, year, citation, petitioner, respondent in (
            (*X, "WIDGETCO LTD", "GADGETCO LTD"), (*Y, None, None)):
        con.execute("insert into cases (case_id, source_file, court, year, title, petitioner, respondent) values (?,?,?,?,?,?,?)",
                    (case_id, f"Synthetic\\{case_id}.txt", court, year, title, petitioner, respondent))
        con.executemany("insert into citations values (?,?)",
                        [(key, case_id) for found in find_reporter_citations(citation) for key in found.keys])
    con.executemany("insert into identity values (?,?)", [("built_at", "2026-12-08T00:00:00"), ("partial", "no"), ("cases", "2")])
    con.commit()
    con.close()
    return CaseIdentityIndex(database, folder / "CaseLaws")


ALIASES = {"schema": 1, "aliases": [{"as_written": ["Widgets Act"], "checked": True,
                                     "acts": [{"key": "sale of widgets act 2001", "title": "The Sale of Widgets Act, 2001",
                                               "from": 2001, "to": None}]}]}


@pytest.fixture
def parts(tmp_path):
    copies = tmp_path / "instrument_copies.json"
    copies.write_text(json.dumps({"schema": 1, "documents": {
        A_ID: {"role": "kept", "group": instrument_key("The Sale Of Widgets Act, 2001")},
        COPY_ID: {"role": "copy", "group": instrument_key("The Sale Of Widgets Act, 2001"), "kept_sections": []},
        B_ID: {"role": "kept", "group": instrument_key("The Andhra Pradesh Widget Markets Act, 1990")},
        T1_ID: {"role": "kept", "group": instrument_key("The Widget Tax Act, 1980")},
        T2_ID: {"role": "kept", "group": instrument_key("The Widget Tax Act, 1995")}}}), encoding="utf-8")
    acts = collection(tmp_path / "acts", "bare_act", ACT_ROWS, copies)
    judgments = collection(tmp_path / "judgments", "case_law", JUDGMENT_ROWS)
    search = HybridSearcher({"provision": acts, "judgment": judgments}, aliases=act_alias_index(ALIASES))
    return search, cases(tmp_path)


@pytest.fixture
def library(parts):
    return Library(*parts)


def own_words(row):
    return row["full_text"].partition("\n")[2]


def texts(result):
    return [[piece.text for piece in shown.pieces] for shown in result.shown]


def test_held_case_ids_come_from_the_checked_judgment_store_revision(parts):
    search, _ = parts
    judgments = search.collections[held.JUDGMENT]
    assert judgments.judgment_case_ids() == {X_ID, Y_ID}
    with sqlite3.connect(judgments.corpus_dir / "chunks.db") as db:
        db.execute("update chunks set case_id='REPLACED' where case_id=?", (Y_ID,))
    with pytest.raises(SearchUnavailable, match="changed"):
        judgments.judgment_case_ids()
    with pytest.raises(ValueError, match="judgment store"):
        search.collections[held.PROVISION].judgment_case_ids()


# ------------------------------------------------------------------------------------------------ later treatment


LATER_WORDS = ("1. On the narrow point, the earlier\nproposition was",
               "Overruled on the question of timing. The other propositions remain separate.")
LATER_EXCERPT = "the earlier proposition was Overruled on the question of timing."


@pytest.fixture
def treated_library(parts):
    search, cases_index = parts
    store = search.collections[held.JUDGMENT]
    with sqlite3.connect(store.corpus_dir / "chunks.db") as db:
        for row, text in zip(JUDGMENT_ROWS[-2:], LATER_WORDS, strict=True):
            db.execute("update chunks set blob=? where chunk_id=?",
                       (json.dumps({**row, "full_text": text}), row["chunk_id"]))
    with sqlite3.connect(cases_index.database) as db:
        db.execute("insert into treatment values (?,?,?,?,?,?)",
                   (X_ID, Y_ID, 2015, "overruled", "adverse", LATER_EXCERPT))
    return Library(search, cases_index)


def test_all_tools_giving_judgment_passages_keep_the_exact_later_source(treated_library):
    found = treated_library.find_judgment(citation=X[4])
    (target,) = found.shown
    assert not target.pieces and target.treatment_checked is None
    results = (treated_library.words("seller answered", where="judgments"),
               treated_library.meaning("the buyer said time is of the essence of the contract", where="judgments", count=1),
               treated_library.judgment(target.label, paragraph="2"))
    for result in results:
        (judgment,) = result.shown
        assert judgment.label == target.label and judgment.treatment_checked
        (record,) = judgment.adverse_treatments
        assert record.verb == "overruled"
        assert (record.source.citation, record.source.year) == (Y[4], str(Y[3]))
        assert tuple(piece.text for piece in record.source.pieces) == LATER_WORDS
        assert record.source.label == "J2"
        assert record.source.treatment_checked is None
        assert result.treatment_index
    kept = treated_library.passages()["J2"]
    assert kept["case_id"] == Y_ID and kept["corpus_revision"] and len(kept["pieces"]) == 2
    assert tuple(piece["text"] for piece in kept["pieces"]) == LATER_WORDS
    assert all(piece["digest"] and piece["chunk_id"] for piece in kept["pieces"])
    for call, result in zip(treated_library.calls[1:], results, strict=True):
        assert call["treatment_index"] == result.treatment_index
        assert call["treatment"][target.label] == {"checked": True, "records": [
            {"verb": "overruled", "label": "J2", "positions": [piece["position"] for piece in kept["pieces"]]},
        ]}
    (reading,) = treated_library.judgment("J2").shown
    assert reading.label == "J2" and reading.treatment_checked is True and reading.adverse_treatments == ()


@pytest.mark.parametrize("shape", ["missing_table", "mismatched_cases"])
def test_treatment_index_failure_keeps_the_primary_passage_and_marks_the_gap(treated_library, shape):
    with sqlite3.connect(treated_library.cases.database) as db:
        if shape == "missing_table":
            db.execute("drop table treatment")
        else:
            db.execute("update cases set case_id=? where case_id=?", ("UNRELATED", Y_ID))
    result = treated_library.words("seller answered", where="judgments")
    (judgment,) = result.shown
    assert judgment.pieces and judgment.adverse_treatments == () and judgment.treatment_checked is False
    assert result.notes == (held.Note("treatment_unchecked", {"label": judgment.label}),)
    assert result.treatment_index is None


def test_ambiguous_treatment_does_not_erase_independently_located_treatment(treated_library):
    store = treated_library.search.collections[held.JUDGMENT]
    source = "Counsel\'s argument was doubted. Counsel\'s argument was doubted."
    with sqlite3.connect(store.corpus_dir / "chunks.db") as db:
        db.execute("update chunks set blob=? where chunk_id=?",
                   (json.dumps({**JUDGMENT_ROWS[-1], "full_text": LATER_WORDS[-1] + " " + source}), JUDGMENT_ROWS[-1]["chunk_id"]))
    with sqlite3.connect(treated_library.cases.database) as db:
        db.execute("insert into treatment values (?,?,?,?,?,?)",
                   (X_ID, Y_ID, 2015, "doubted", "adverse", "Counsel\'s argument was doubted."))
    result = treated_library.words("seller answered", where="judgments")
    (judgment,) = result.shown
    assert judgment.treatment_checked is False and result.treatment_index
    assert [record.verb for record in judgment.adverse_treatments] == ["overruled"]
    assert result.notes == (held.Note("treatment_unchecked", {"label": judgment.label}),)


@pytest.mark.parametrize("index_fails", [False, True])
def test_a_judgment_store_outage_during_treatment_still_fails_the_search(treated_library, monkeypatch, index_fails):
    collection = treated_library.search.collections[held.JUDGMENT]
    lookup = treated_library.cases.adverse_treatments

    def unavailable(*args):
        records = lookup(*args)
        collection.lineage.unlink()
        if index_fails:
            raise IndexUnavailable("The treatment index is also out of reach")
        return records

    monkeypatch.setattr(treated_library.cases, "adverse_treatments", unavailable)
    with pytest.raises(LawUnavailable) as stopped:
        treated_library.words("seller answered", where="judgments")
    assert stopped.value.stores == ("judgments",)
    assert treated_library.calls[-1]["failed"] == ["judgments"]
    assert "J2" not in treated_library.passages()


# ------------------------------------------------------------------------------------------------ searches


def test_a_meaning_search_gives_each_store_in_its_own_index_order_never_reranked(library, parts):
    result = library.meaning("delivery of widgets within a reasonable time", count=3)
    provisions = [shown for shown in result.shown if shown.kind == "provision"]
    judgments = [shown for shown in result.shown if shown.kind == "judgment"]
    assert [shown.label for shown in provisions] == ["P1", "P2", "P3"] and [shown.label for shown in judgments] == ["J1", "J2"]
    # The judgments come in the order the vector index itself gives their first passages: nothing reorders them.
    index = parts[0].collections["judgment"]._vectors
    _, order = index.search(vector("delivery of widgets within a reasonable time")[None, :], len(JUDGMENT_ROWS))
    first = list(dict.fromkeys(JUDGMENT_ROWS[at]["case_id"] for at in order[0]))
    assert [library.passages()[shown.label]["case_id"] for shown in judgments] == first
    assert set(result.more) <= {"provision"}


def test_a_provision_is_given_once_as_its_opening_part_without_the_stores_line(library):
    result = library.words("seller deliver", where="acts", acts=["Sale of Widgets Act, 2001"])
    (shown,) = result.shown
    # The search found the clause; the provision is given whole, once: its opening part holds the clause's words.
    assert shown.locator == "s.2" and shown.title == "The Sale Of Widgets Act, 2001" and shown.whole
    assert texts(result) == [[own_words(ACT_ROWS[1])]]
    assert not shown.pieces[0].text.startswith(A_NAME)


def test_a_provision_keeps_its_first_label_however_it_is_reached_again(library):
    found = library.words("seller deliver", where="acts", acts=["Sale of Widgets Act, 2001"]).shown[0]
    again = library.provision("Sale of Widgets Act, 2001", "section 2").shown[0]
    by_short_name = library.provision("Widgets Act", "s.2").shown[0]
    assert found.label == again.label == by_short_name.label == "P1"
    assert list(library.passages()) == ["P1"]


def test_a_state_law_is_shown_under_the_forums_name_with_the_librarys_mark(library):
    (shown,) = library.provision("Telangana Widget Markets Act, 1990", "1").shown
    assert shown.title == "The Telangana Widget Markets Act, 1990" and shown.mark == NOT_IN_FORCE
    assert library.provision("Sale of Widgets Act, 2001", "1").shown[0].mark == ""


def test_a_long_provision_found_by_search_gives_the_parts_found_and_by_its_number_whole(library, monkeypatch):
    monkeypatch.setattr(held, "WHOLE", 200)
    result = library.words("fourth class", where="acts", acts=["Sale of Widgets Act, 2001"])
    (shown,) = result.shown
    assert not shown.whole and texts(result) == [[CLAUSES[3]]]
    (note,) = result.notes
    assert note.code == "provision_in_part" and note.facts["characters"] == len(own_words(ACT_ROWS[6]))
    whole = library.provision("Sale of Widgets Act, 2001", "5").shown[0]
    assert whole.label == shown.label and whole.whole and [piece.text for piece in whole.pieces] == [own_words(ACT_ROWS[6])]


def test_a_copy_the_register_does_not_keep_is_never_shown(library):
    result = library.words("essence", phrase=True, where="library")
    provisions = [shown for shown in result.shown if shown.kind == "provision"]
    assert [library.passages()[shown.label]["act_id"] for shown in provisions] == [A_ID]


def test_exact_words_must_be_the_parts_own_words_not_the_stores_line(library):
    # "sale" is in every part's stored line (the Act's name); only section 1's own words hold it.
    result = library.words("sale", where="acts", acts=["Sale of Widgets Act, 2001"])
    assert [shown.locator for shown in result.shown] == ["s.1"]


def test_a_phrase_keeps_its_order_and_repeated_words_with_case_and_punctuation_evened_out(library):
    found = library.words("TIME is of the essence,", phrase=True, where="judgments")
    assert [shown.title for shown in found.shown] == ["Widgetco Ltd vs Gadgetco Ltd"]
    assert library.words("essence of time", phrase=True, where="judgments").notes[0].code == "nothing_found"
    assert library.words("time is of the essence of the essence", phrase=True, where="judgments").notes[0].code == "nothing_found"


def test_named_acts_that_are_not_held_are_said_and_nothing_else_is_searched(library):
    unheld = library.words("widgets", where="acts", acts=["Imaginary Act, 2031"])
    assert unheld.shown == () and [note.code for note in unheld.notes] == ["act_not_held"]
    other_year = library.meaning("tax on widgets", where="acts", acts=["Widget Tax Act, 1999"])
    assert other_year.shown == () and [note.code for note in other_year.notes] == ["another_year"]
    both = library.words("tax", where="acts", acts=["Widget Tax Act"])
    assert {library.passages()[shown.label]["act_id"] for shown in both.shown} == {T1_ID, T2_ID}
    assert [note.code for note in both.notes] == ["several_acts"]


def test_a_name_with_the_short_names_unread_is_could_not_be_checked(parts):
    search, index = parts
    library = Library(HybridSearcher(search.collections, aliases=UnreadAliases("OSError")), index)
    result = library.provision("Widgets Act", "2")
    assert result.shown == () and [note.code for note in result.notes] == ["act_unchecked"]


def test_pages_are_sized_and_turned_by_the_agent(library):
    first = library.meaning("widgets", where="judgments", count=1)
    second = library.meaning("widgets", where="judgments", count=1, skip=1)
    assert first.more == ("judgment",) and second.more == ()
    assert {first.shown[0].label, second.shown[0].label} == {"J1", "J2"}
    assert library.meaning("widgets", where="judgments", count=1, skip=2).shown == ()


def test_nothing_found_and_no_words_are_said(library):
    assert [note.code for note in library.words("zeppelin").notes] == ["nothing_found", "nothing_found"]
    assert [note.code for note in library.words("...", where="judgments").notes] == ["no_words"]


@pytest.mark.parametrize("asked", [
    {"where": "everywhere"}, {"acts": ["Sale of Widgets Act, 2001"]}, {"where": "acts"}, {"count": 0}, {"count": held.MOST + 1},
    {"skip": -1}, {"where": "acts", "acts": ["Same", "Same"]}])
def test_a_malformed_search_is_refused(library, asked):
    with pytest.raises(ValueError):
        library.meaning("widgets", **asked)


# ------------------------------------------------------------------------------------------------ provisions and contents


@pytest.mark.parametrize("number", ["2", "s.2", "section 2", "Section 2"])
def test_a_provision_is_read_by_its_number_as_an_advocate_writes_it(library, number):
    (shown,) = library.provision("The Sale of Widgets Act, 2001", number).shown
    assert shown.locator == "s.2" and [piece.text for piece in shown.pieces] == [own_words(ACT_ROWS[1])]


def test_a_number_the_act_does_not_hold_is_said(library):
    result = library.provision("Sale of Widgets Act, 2001", "99")
    assert result.shown == () and [note.code for note in result.notes] == ["provision_not_held"]


def test_every_entry_of_an_acts_contents_reads_by_its_number_as_shown(library):
    (contents,) = library.contents("Sale of Widgets Act, 2001").contents
    assert contents.title == "The Sale Of Widgets Act, 2001"
    assert contents.entries == (("s.1", "Short title."), ("s.2", "Delivery of widgets."), ("s.3", "Time of the essence."),
                                ("s.4", "Reasonable time."), ("s.5", "Classes of widgets."),
                                ("Schedule 1 part 2", "Schedule (part 2)"))
    for number, _ in contents.entries:
        (shown,) = library.provision("Sale of Widgets Act, 2001", number).shown
        assert shown.locator == number


def test_the_provisions_a_provision_names_are_each_given_whole(library):
    label = library.provision("Sale of Widgets Act, 2001", "4").shown[0].label
    result = library.referred(label)
    assert [shown.locator for shown in result.shown] == ["s.2", "s.3"]
    assert texts(result) == [[own_words(ACT_ROWS[1])], [own_words(ACT_ROWS[4])]]
    assert [(note.code, note.facts["count"]) for note in result.notes] == [("references_unmatched", 1)]
    none = library.referred(library.provision("Sale of Widgets Act, 2001", "1").shown[0].label)
    assert none.shown == () and [note.code for note in none.notes] == ["refers_to_none"]


def test_a_label_not_given_is_said(library):
    assert [note.code for note in library.referred("P7").notes] == ["not_given"]
    assert [note.code for note in library.judgment("P1").notes] == ["not_given"]


# ------------------------------------------------------------------------------------------------ judgments


def test_a_judgment_passage_carries_its_court_year_and_citation_and_a_paragraph_is_given_whole(library):
    (shown,) = library.words("seller answered", where="judgments").shown
    assert (shown.title, shown.court, shown.year, shown.citation) == (
        "Widgetco Ltd vs Gadgetco Ltd", "High Court of Telangana", "2010", "AIR 2010 AP 100")
    # Paragraph 2 is held in two parts; the search found the second, and the paragraph is given whole.
    assert [(piece.place, piece.part, piece.text) for piece in shown.pieces] == [
        ("2", 1, JUDGMENT_ROWS[2]["full_text"]), ("2", 2, JUDGMENT_ROWS[3]["full_text"])]


def test_a_search_page_gives_each_judgment_by_its_first_paragraph_found_and_counts_the_rest(library):
    # D488: "delivery" is in two of the judgment's paragraphs; the page gives the first found, whole, and says one more was found.
    (shown,) = library.words("delivery", where="judgments").shown
    assert len({piece.place for piece in shown.pieces}) == 1 and shown.found_more == 1
    assert {piece.place for piece in shown.pieces} <= {"1", "3"}
    whole = library.judgment(shown.label).shown[0]
    assert whole.label == shown.label and whole.found_more == 0 and {"1", "3"} <= {piece.place for piece in whole.pieces}
    # A judgment the search found in one paragraph only has nothing more to count.
    assert library.words("seller answered", where="judgments").shown[0].found_more == 0


def test_a_paragraph_longer_than_a_provision_is_given_whole_comes_as_the_parts_found_with_its_length(library, monkeypatch):
    # D489: the line a provision is given whole under is the judgment's paragraph's too; here lowered below paragraph 2's length.
    import nm.engine.library as module

    size = len(JUDGMENT_ROWS[2]["full_text"]) + len(JUDGMENT_ROWS[3]["full_text"])
    monkeypatch.setattr(module, "WHOLE", size - 1)
    result = library.words("seller answered", where="judgments")
    (shown,) = result.shown
    assert not shown.whole and shown.characters == size
    assert [(piece.place, piece.part, piece.text) for piece in shown.pieces] == [("2", 2, JUDGMENT_ROWS[3]["full_text"])]
    assert [(note.code, note.facts) for note in result.notes] == [
        ("paragraph_in_part", {"label": shown.label, "paragraph": "2", "characters": size})]
    # Read around it, the paragraph comes whole, under the same label.
    around = library.judgment(shown.label, paragraph="2").shown[0]
    assert around.label == shown.label and around.whole
    assert [piece.text for piece in around.pieces if piece.place == "2"] == [JUDGMENT_ROWS[2]["full_text"], JUDGMENT_ROWS[3]["full_text"]]
    # A paragraph held as one stored passage is given whole however long: it has no smaller parts to give.
    monkeypatch.setattr(module, "WHOLE", 10)
    (alone,) = library.words("reasonable time", where="judgments").shown
    assert alone.whole and [piece.text for piece in alone.pieces] == [JUDGMENT_ROWS[4]["full_text"]]


def test_a_judgment_is_read_whole_or_around_a_paragraph_under_its_first_label(library):
    label = library.words("seller answered", where="judgments").shown[0].label
    whole = library.judgment(label).shown[0]
    assert whole.label == label and whole.paragraphs == 4
    assert [piece.text for piece in whole.pieces] == [row["full_text"] for row in JUDGMENT_ROWS[:5]]
    for written in ("3", "para 3", "paragraph 3"):
        around = library.judgment(label, paragraph=written, around=1).shown[0]
        assert [piece.place for piece in around.pieces] == ["2", "2", "3"]
    assert [note.code for note in library.judgment(label, paragraph="44").notes] == ["paragraph_not_held"]


def test_a_judgment_is_found_by_its_citation_or_exact_name_and_read_after(library):
    found = library.find_judgment(citation="AIR 2010 AP 100")
    (shown,) = found.shown
    assert shown.pieces == () and shown.paragraphs == 4 and library.passages()[shown.label]["pieces"] == []
    assert library.find_judgment(name="Widgetco Ltd versus Gadgetco Ltd").shown[0].label == shown.label
    assert library.find_judgment(name="WIDGETCO LTD v. GADGETCO LTD").shown[0].label == shown.label
    assert library.judgment(shown.label).shown[0].pieces


@pytest.mark.parametrize("asked,code", [
    ({"name": "Widgetco vs Gadgetco"}, "case_not_held"),
    ({"citation": "AIR 2011 AP 100"}, "case_not_held"),
    ({"citation": "the Widgetco case"}, "citation_not_read"),
    ({"citation": "(2016) 4 SCC 20"}, "case_unreadable"),
])
def test_what_finds_no_held_judgment_is_said_and_no_near_match_is_given(library, asked, code):
    if code == "case_unreadable":
        with sqlite3.connect(library.cases.database) as db:
            db.execute("insert into cases (case_id, title) values (?, 'Absent vs Nobody')", (Z_ID,))
            db.executemany("insert into citations values (?,?)",
                           [(key, Z_ID) for found in find_reporter_citations(asked["citation"]) for key in found.keys])
            db.execute("update identity set value='3' where key='cases'")
    result = library.find_judgment(**asked)
    assert result.shown == () and [note.code for note in result.notes] == [code]


def test_an_unreadable_case_index_is_could_not_be_checked(parts, tmp_path):
    search, _ = parts
    library = Library(search, CaseIdentityIndex(tmp_path / "missing.db", tmp_path))
    assert [note.code for note in library.find_judgment(citation="AIR 2010 AP 100").notes] == ["cases_unchecked"]
    assert [note.code for note in Library(search).find_judgment(name="Holden vs State Of Testland").notes] == ["cases_unchecked"]


# ------------------------------------------------------------------------------------------------ the library unreachable


def out_of_reach(collection):
    """The store's manifest made unreadable after it was loaded; returns what puts it back as it was, to the file's own time (a
    store whose files changed is another store, and is reloaded before it is searched)."""
    manifest, revision, stamp = collection.lineage.read_bytes(), collection._revision, collection.lineage.stat()
    collection.lineage.write_text("{", encoding="utf-8")

    def back():
        collection.lineage.write_bytes(manifest)
        os.utime(collection.lineage, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        collection._revision = revision

    return back


def test_one_store_out_of_reach_stops_every_request_that_reads_it_and_names_it(library, parts):
    # D490 (1): never the Acts without the judgments; the request stops, naming the store, with nothing given from the other.
    search, _ = parts
    library.meaning("widgets")
    out_of_reach(search.collections["judgment"])
    for request in (lambda: library.meaning("widgets", where="judgments"), lambda: library.words("widgets"),
                    lambda: library.find_judgment(citation="AIR 2010 AP 100"), lambda: library.judgment("J1")):
        with pytest.raises(LawUnavailable) as caught:
            request()
        assert caught.value.stores == ("judgments",)
    # A request that reads only the Acts is answered.
    assert library.provision("Sale of Widgets Act, 2001", "1").shown


def test_before_the_first_model_call_both_stores_are_checked(library, parts):
    # D490 (2): no model call; a store out of reach is named, and kept as a failed request.
    search, _ = parts
    assert library.check().tool == "check" and library.calls == []
    out_of_reach(search.collections["provision"])
    with pytest.raises(LawUnavailable) as caught:
        library.check()
    assert caught.value.stores == ("acts",) and caught.value.tool == "check"
    assert [(call["tool"], call["failed"]) for call in library.calls] == [("check", ["acts"])]


def test_the_request_that_failed_is_kept_as_asked_and_continue_runs_it_again(library, parts):
    # D490 (3): kept with the store out of reach and when; run again as asked, it gives what it would have given, labels kept.
    search, _ = parts
    first = library.meaning("delivery of widgets", where="judgments", count=2)
    back = out_of_reach(search.collections["judgment"])
    with pytest.raises(LawUnavailable) as caught:
        library.meaning("delivery of widgets", where="judgments", count=2)
    failed = library.calls[-1]
    assert (failed["tool"], failed["failed"], failed["asked"]) == (
        "meaning", ["judgments"], {"text": "delivery of widgets", "where": "judgments", "acts": [], "count": 2, "skip": 0})
    assert failed["at"] and (caught.value.tool, caught.value.asked) == (failed["tool"], failed["asked"])
    back()
    again = library.run(caught.value.tool, caught.value.asked)
    assert [shown.label for shown in again.shown] == [shown.label for shown in first.shown]
    assert library.calls[-1]["tool"] == "meaning" and "failed" not in library.calls[-1]
    with pytest.raises(ValueError):
        library.run("rerank", {})


def test_one_record_that_cannot_be_read_while_its_store_answers_is_said_of_it(library, parts, monkeypatch):
    # D490 (1): which it is, code asks the store; the record is said to be unreadable and the turn goes on.
    search, _ = parts
    judgments, acts = search.collections["judgment"], search.collections["provision"]
    label = library.words("seller answered", where="judgments").shown[0].label

    def unreadable(*_args, **_kwargs):
        raise held.SearchUnavailable("this record cannot be read")

    monkeypatch.setattr(judgments, "judgment_paragraphs", unreadable)
    result = library.judgment(label)
    assert result.shown == () and [(note.code, note.facts) for note in result.notes] == [
        ("record_unreadable", {"tool": "judgment", "label": label, "paragraph": None, "around": 0})]
    assert [note.code for note in library.find_judgment(citation="AIR 2010 AP 100").notes] == ["case_unreadable"]
    monkeypatch.setattr(acts, "read_provision", lambda act_id, number: {"state": "unavailable", "act_id": act_id,
                                                                        "reference": number, "sources": []})
    assert ("record_unreadable", {"tool": "provision", "act": "Sale of Widgets Act, 2001", "number": "1"}) in [
        (note.code, note.facts) for note in library.provision("Sale of Widgets Act, 2001", "1").notes]
    monkeypatch.setattr(acts, "rank_context", unreadable)
    (alone,) = library.words("Short title", where="acts", acts=["Sale of Widgets Act, 2001"], count=1).shown
    assert len(alone.pieces) == 1
    # The same failures with the store out of reach stop the request.
    out_of_reach(judgments)
    out_of_reach(acts)
    for request, store in ((lambda: library.judgment(label), "judgments"),
                           (lambda: library.find_judgment(citation="AIR 2010 AP 100"), "judgments"),
                           (lambda: library.provision("Sale of Widgets Act, 2001", "1"), "acts")):
        with pytest.raises(LawUnavailable) as caught:
            request()
        assert caught.value.stores == (store,)


# ------------------------------------------------------------------------------------------------ what is kept


def test_every_piece_given_is_kept_with_its_source_and_each_call_is_recorded(library):
    library.words("seller answered", where="judgments")
    library.provision("Sale of Widgets Act, 2001", "3")
    kept = library.passages()
    assert kept["J1"]["case_id"] == X_ID and [piece["position"] for piece in kept["J1"]["pieces"]] == [2, 3]
    assert kept["P1"]["act_id"] == A_ID and kept["P1"]["pieces"][0]["text"] == own_words(ACT_ROWS[4])
    assert all(piece["digest"] and piece["chunk_id"] for record in kept.values() for piece in record["pieces"])
    assert [call["tool"] for call in library.calls] == ["words", "provision"]
    assert all(call["seconds"] >= 0 for call in library.calls)


def test_the_stores_read_are_recorded_with_their_manifests_fingerprints(library, parts):
    library.meaning("widgets")
    record = library.stores()
    search, _ = parts
    import hashlib
    assert record["acts"]["manifest"] == hashlib.sha256(search.collections["provision"].lineage.read_bytes()).hexdigest()
    assert record["judgments"]["revision"] == search.collections["judgment"].revision()
    assert record["acts"]["copies"] and record["acts"]["short_names"] and record["case_index"]["manifest"]
    assert record["meaning_model"] == EMBED_MODEL and record["searched"] == ["acts", "case_index", "judgments"]


def test_the_held_words_line_is_taken_off_only_when_it_is_the_stores_own():
    row = {"act_name": A_NAME, "full_text": f"{A_NAME},  — s.1: Short title.\n1. Short title.\nWords."}
    assert held._held_words(row) == "1. Short title.\nWords."
    for text in ("1. Short title.\nWords.", f"{A_NAME},  — s.1: Short title.", "Some other line — here\nWords."):
        assert held._held_words({"act_name": A_NAME, "full_text": text}) == text
