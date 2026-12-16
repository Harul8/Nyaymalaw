"""Searching the held library and reading it exactly (docs/03_design/part-10-authority-sources.md, section 8), on a small invented one."""
import json
import sqlite3

import faiss
import numpy as np
import pytest

from nm.authority_sources import Library
from nm.authority_sources.names import find_act, find_provision
from nm.authority_sources.nearest import Nearest
from nm.shared.failures import Failure

from tests.authority_sources.small_library import LONG, Meanings, Reader


def refusal(call, **given):
    with pytest.raises(Failure) as caught:
        call(**given)
    return caught.value


def names(passages):
    return [one["points_to"] for one in passages]


# ------------------------------------------------------------------------------------------------------------------- searching ---

def test_a_search_finds_by_meaning_as_well_as_by_words(reader):
    found = reader.search("notice by email")
    assert "The Leases Act, 1901, section 12" in names(found["acts"])
    assert any("electronic communication to leave" in one["words"] for one in found["judgments"]), "no word of the question is in it"
    assert found["not_searched"] == []


def test_a_section_is_found_once_and_labelled_whole_however_many_of_its_parts_were_found(reader):
    found = reader.search("notice ending a lease in writing", kind="Acts")
    assert names(found["acts"]).count("The Leases Act, 1901, section 12") == 1 and found["judgments"] == []
    one = next(one for one in found["acts"] if one["points_to"].endswith("section 12"))
    assert one["whole"] and one["words"] == "12. Ending a lease.\n(1) A notice ending a lease must be in writing.\n(2) It may be given by hand."
    assert one["version"] == "in force on 19 October 2026; India Code's text of 19 October 2026"
    assert reader.store.resolve(account=reader.account, matter=reader.matter, label=one["label"])["words"] == one["words"]


def test_of_a_long_section_the_part_that_was_found_is_shown_and_the_label_stands_for_the_whole(reader):
    one = next(one for one in reader.search("boundary of the godown", kind="Acts")["acts"] if one["points_to"].endswith("section 13"))
    assert not one["whole"] and one["words"] == "(1) It names the boundary of the godown."
    whole = reader.read(label=one["label"])["passages"]
    assert [(passage["label"], passage["words"]) for passage in whole] == [(one["label"], f"13. What a letting says.\n{LONG.strip()}")]


def test_a_search_is_narrowed_to_an_act_a_court_and_years(reader):
    assert names(reader.search("let by the year", kind="Acts", act="Andhra Pradesh Godowns Act, 1960")["acts"]) == [
        "The Andhra Pradesh Godowns Act, 1960, section 3"]
    assert all("Supreme Court of India" in name for name in names(reader.search("the", kind="judgments", court="Supreme Court")["judgments"]))
    assert all("2005" in name for name in names(reader.search("hire", kind="judgments", from_year=2005, to_year=2010)["judgments"]))
    refused = refusal(reader.search, looking_for="let by the year", act="Godowns Act")
    assert refused.code == "handover.refused" and "Andhra Pradesh Godowns Act, 1960" in refused.remedy


def test_nothing_held_is_a_true_answer(reader):
    found = reader.search("hire", kind="judgments", from_year=1800, to_year=1801)
    assert (found["judgments"], found["not_searched"]) == ([], [])


def test_what_could_not_be_searched_is_named_and_the_rest_is_given(place, tmp_path):
    class Gone:
        def of(self, _):
            raise Failure("library.unavailable", kind="NoModel")
    found = Reader(place, Gone()).search("notice in writing")
    assert found["acts"] and found["not_searched"] == ["Acts, by meaning", "judgments, by meaning"]
    (place / ".nm" / "retrieval" / "judgments.lineage.json").unlink()
    found = Reader(place).search("notice in writing")
    assert found["acts"] and not found["judgments"] and found["not_searched"] == ["judgments, by meaning", "judgments, by words"]
    (place / ".nm" / "retrieval" / "bare_acts.lineage.json").unlink()
    assert refusal(Reader(place).search, looking_for="notice in writing").code == "library.unavailable"


def test_files_that_were_not_made_together_are_not_used(place):
    made = place / ".nm" / "retrieval" / "bare_acts.lineage.json"
    record = json.loads(made.read_text(encoding="utf-8"))
    for wrong in ({"passages": record["passages"] + 1}, {"model": "another/model"}, {"doc_type": "case_law"}):
        made.write_text(json.dumps(record | wrong), encoding="utf-8")
        assert refusal(Reader(place).search, looking_for="notice", kind="Acts").code == "library.unavailable"
    made.write_text(json.dumps(record | {"bm25": record["bm25"] | {"params_sha256": "0" * 64}}), encoding="utf-8")
    assert Reader(place).search("notice", kind="Acts")["not_searched"] == ["Acts, by words"]


def test_an_empty_question_is_refused(reader):
    assert refusal(reader.search, looking_for="  ").field == "looking_for"


# --------------------------------------------------------------------------------------------------------------- reading exactly ---

@pytest.mark.parametrize("act, provision, read", [
    ("The Leases Act, 1901", "section 12", "The Leases Act, 1901, section 12"), ("leases act", "S. 12(2)", "The Leases Act, 1901, section 12"),
    ("Leases Act 1901", "12-A", "The Leases Act, 1901, section 12A"), ("Periods Act, 1930", "Article 54", "The Periods Act, 1930, Article 54"),
    ("Courts Code", "Order 39, Rule 1", "The Courts Code, 1908, Order XXXIX, Rule 1"), ("Courts Code, 1908", "O. XXXIX r. 1", "The Courts Code, 1908, Order XXXIX, Rule 1"),
    ("Telangana Godowns Act, 1960", "3", "The Telangana Godowns Act, 1960, section 3")])
def test_a_named_provision_is_read_exactly(reader, act, provision, read):
    assert names(reader.read(act=act, provision=provision)["passages"]) == [read]


@pytest.mark.parametrize("act, provision, near", [
    ("Leases Act, 1950", "12", ["The Leases Act, 1901"]),                             # another year's Act is never read in its place
    ("A.P. Godowns Act", "3", ["The Telangana Godowns Act, 1960", "The Andhra Pradesh Godowns Act, 1960"]),  # held under both States' names
    ("Leases Act, 1901", "1", ["section 12", "section 12A", "section 13"]), ("Periods Act", "54", ["Article 54"]), ("Salt Act", "1", [])])
def test_where_nothing_has_exactly_that_name_the_near_ones_are_offered_and_none_is_read(reader, act, provision, near):
    answer = reader.read(act=act, provision=provision)
    assert (answer["passages"], answer["near"]) == ([], near) and answer["about"]


def test_a_judgment_is_read_by_its_paragraphs(reader):
    answer = reader.read(judgment="K. Ramayya v. Sitamma and Others", paragraph="2", around=1)
    assert [(one["label"], one["words"]) for one in answer["passages"]] == [
        ("J1.1", "1. The tenant was told by electronic communication to leave."),
        ("J1.2", "2. Counsel argued that it was not enough. We do not agree."), ("J1.3", "3. The appeal is allowed.")]
    assert answer["passages"][1]["points_to"] == "K. Ramayya vs Sitamma And Others, (1999) 1 SCC 1 (Supreme Court of India, 1999), paragraph 2"
    assert answer["about"][0] == "The judgment has 3 numbered paragraphs." and "not looked up" in answer["about"][1]
    assert [one["label"] for one in reader.read(label="J1.1", around=2)["passages"]] == ["J1.opening.1", "J1.opening.2", "J1.1", "J1.2", "J1.3"]
    assert names(reader.read(judgment="K. Ramayya vs Sitamma And Others")["passages"])[0].endswith("its opening, part 1")


def test_a_judgment_with_no_numbered_paragraphs_says_so(reader):
    answer = reader.read(judgment="Balayya vs State (High Court of Andhra Pradesh, 2004)", paragraph="passage 2")
    assert [one["label"] for one in answer["passages"]] == ["J1.passage.2"]
    assert names(answer["passages"])[0].endswith("passage 2 (its paragraphs are not numbered)") and "not numbered" in answer["about"][0]


def test_two_judgments_of_one_name_are_both_offered(reader):
    answer = reader.read(judgment="Balayya v. State")
    assert (answer["passages"], answer["near"]) == ([], ["Balayya vs State (High Court of Andhra Pradesh, 2004)",
                                                        "Balayya vs State (High Court of Andhra Pradesh, 2005)"])


def test_what_cannot_be_read_is_refused_by_name(reader):
    assert refusal(reader.read).field == "label"
    assert refusal(reader.read, label="P1", act="Leases Act", provision="12").field == "label"
    assert refusal(reader.read, act="Leases Act").field == "provision"
    assert refusal(reader.read, judgment="K. Ramayya vs Sitamma And Others", paragraph="40").remedy == "It runs from opening.1 to 3."
    assert refusal(reader.read, label="P9").code == "handover.refused"


# ------------------------------------------------------------------------------------------------------------ the graphics card ---

def test_the_card_and_the_processor_find_the_same_passages(tmp_path):
    rows = np.random.default_rng(1963).normal(size=(3_000, 32)).astype("float32")
    rows /= np.linalg.norm(rows, axis=1, keepdims=True)
    index = faiss.IndexFlatIP(32)
    index.add(rows)
    faiss.write_index(index, str(tmp_path / "some.index"))
    # The card's way of working, run here on the processor, so that a computer without a card tests it too.
    plain, card = Nearest(tmp_path / "some.index", on=None), Nearest(tmp_path / "some.index", on="cpu")
    few, none = np.zeros(3_000, dtype=bool), np.zeros(3_000, dtype=bool)
    few[[5, 700, 2_999]] = True
    for question in rows[:20, None]:
        assert card.to(question, 100) == plain.to(question, 100) and card.to(question, 100, few) == plain.to(question, 100, few)
        assert card.to(question, 100, none) == plain.to(question, 100, none) == []


def test_when_the_card_fails_the_processor_finishes_the_search_and_the_failure_is_recorded(place, monkeypatch):
    noted = []
    monkeypatch.setattr("nm.authority_sources.nearest.records.record_failure", lambda error, **about: noted.append((str(error), about)))
    monkeypatch.setattr("nm.authority_sources.stores.card", lambda: "cpu")
    monkeypatch.setattr(Nearest, "_on_the_card", lambda *_: (_ for _ in ()).throw(RuntimeError("out of memory")))
    found = Reader(place).search("notice by email")
    assert "The Leases Act, 1901, section 12" in names(found["acts"]) and found["not_searched"] == []
    assert len(noted) == 2, "once for each store, and not again"


# ------------------------------------------------------------------------------------------------------------------ the library ---

def test_the_same_passage_keeps_its_label_and_its_words_even_if_the_library_changes(place):
    reader = Reader(place)
    before = reader.read(act="Leases Act", provision="12")
    db = sqlite3.connect(place / "legal_database" / "vector_store" / "acts_v5" / "acts_v5.db")
    db.execute("update chunks set blob = replace(blob, 'must be in writing', 'may be spoken')")
    db.commit()
    db.close()
    reader.library = Library(reader.store, place, meaning=Meanings())
    after = reader.read(act="Leases Act", provision="12")
    assert after["passages"] == before["passages"] and after["library"] != before["library"]


def test_the_library_is_never_written_to(place):
    files = {path: (path.stat().st_size, path.stat().st_mtime_ns) for path in place.rglob("*") if path.is_file()}
    reader = Reader(place)
    reader.search("notice by email")
    reader.read(act="Leases Act", provision="12")
    assert {path: (path.stat().st_size, path.stat().st_mtime_ns) for path in place.rglob("*") if path.is_file()} == files
    with pytest.raises(Failure) as caught, reader.library._held("Acts")._file.reading() as db:
        db.execute("delete from chunks")
    assert caught.value.code == "library.unavailable"


def test_names_are_matched_whole():
    held = {"a": "The Sale of Goods Act, 1930", "b": "The Sale of Goods (Amendment) Act, 1963"}
    assert find_act("sale of goods act", held) == ("a", []) and find_act("Goods Act", held) == (None, ["a", "b"])
    assert find_provision("Schedule 1", ["Schedule_1", "Schedule_1_part_2", "1"]) == ("Schedule_1", [])
    assert find_provision("Article 226", ["226", "226A"]) == ("226", []) and find_provision("Article 3", ["3", "Article_3"]) == ("Article_3", [])
    assert find_provision("rule 7", ["7", "7A"]) == ("7", [])
