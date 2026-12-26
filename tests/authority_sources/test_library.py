"""Searching the held library and reading it exactly (docs/03_design/part-10-authority-sources.md, section 8), on a small invented one."""
import json
import sqlite3
import hashlib
from contextlib import closing

import faiss
import numpy as np
import pytest

from nm.authority_sources import Library
from nm.authority_sources.names import find_act, find_provision
from nm.authority_sources.nearest import Nearest
from nm.shared.failures import Failure

from tests.authority_sources.small_library import JUDGED, LONG, Meanings, Reader, make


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
    assert all("Supreme Court of India" in name for name in names(reader.search("the", kind="judgments")["judgments"]))
    assert all("2005" in name for name in names(reader.search("hire", kind="judgments", from_year=2005, to_year=2010)["judgments"]))
    refused = refusal(reader.search, looking_for="let by the year", act="Godowns Act")
    assert refused.near and all(one in refused.remedy for one in refused.near) and refusal(reader.search, looking_for="let by the year", act="Unheld Act").near == ()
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
    assert answer["about"][0] == "The judgment has 3 numbered paragraphs." and "not looked at here" in answer["about"][1]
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


def test_a_label_that_comes_with_its_own_sources_name_is_read_and_one_that_comes_with_anothers_is_refused(reader):
    """Real runs of 24 December 2026: four readings were refused that gave a label and the very same passage's name beside it."""
    reader.read(act="Leases Act", provision="12")
    reader.read(judgment="K. Ramayya v. Sitamma and Others", paragraph="2")
    for given in (dict(label="P1", act="The Leases Act, 1901", provision="section 12"), dict(label="P1", act="Leases Act"),
                  dict(label="J1.2", judgment="K. Ramayya v. Sitamma", paragraph="2"), dict(label="J1.2", judgment="Ramayya vs. Sitamm", paragraph="para 2"),
                  dict(label="J1.2", judgment="K. Ramayya v. Sitamma & Ors.")):
        assert [one["label"] for one in reader.read(**given)["passages"]] == [given["label"]]
    assert [one["label"] for one in reader.read(label="J1.2", judgment="K. Ramayya v. Sitamma", around=1)["passages"]] == ["J1.1", "J1.2", "J1.3"]
    for given in (dict(label="P1", act="Leases Act", provision="13"), dict(label="P1", act="Periods Act"), dict(label="P1", judgment="K. Ramayya v. Sitamma"),
                  dict(label="J1.2", judgment="Balayya v. State"), dict(label="J1.2", judgment="K. Ramayya v. State"), dict(label="J1.2", act="Leases Act"),
                  dict(label="J1.2", judgment="K. Ramayya v. Sitamma", paragraph="3"), dict(label="J9.2", judgment="K. Ramayya v. Sitamma"),
                  dict(label="J1.2", act="Leases Act", judgment="K. Ramayya v. Sitamma")):
        assert refusal(reader.read, **given).problem == "it does not say which one source to read"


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
    old_label = before["passages"][0]["label"]
    revised = place / "revised"
    make(revised, revised=True)
    reader.library = Library(reader.store, revised, meaning=Meanings())
    after = reader.read(act="Leases Act", provision="12")
    assert after["library"] != before["library"]
    assert after["passages"][0]["label"] != old_label and "may be spoken, except" in after["passages"][0]["words"]
    old = reader.read(label=old_label, around=1)
    assert old["library"] == before["library"] and old["passages"][0]["words"] == before["passages"][0]["words"]
    assert "Historical evidence" in old["passages"][0]["version"] and "unavailable" in old["about"][0]


def test_changed_passage_bytes_and_withdrawn_index_are_not_current_evidence(place):
    reader = Reader(place)
    before = reader.read(act="Leases Act", provision="12")
    database = place / "legal_database" / "vector_store" / "acts_v5" / "acts_v5.db"
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("update chunks set blob = replace(blob, 'must be in writing', 'may be spoken')")
    assert refusal(reader.read, act="Leases Act", provision="12").code == "library.unavailable"
    assert refusal(Reader(place).read, act="Leases Act", provision="12").code == "library.unavailable"
    assert reader.store.resolve(account=reader.account, matter=reader.matter, label=before["passages"][0]["label"])["words"] == before["passages"][0]["words"]


def test_search_scope_reports_empty_partial_and_complete_failure_separately(place):
    reader = Reader(place)
    empty = reader.search("hire", kind="judgments", from_year=1800, to_year=1801)
    assert [row["status"] for row in empty["coverage"]] == ["empty", "empty"]
    vectors = place / "legal_database" / "vector_store" / "acts_v5" / "acts_v5.index"
    vectors.unlink()
    partial = reader.search("notice in writing", kind="Acts")
    assert partial["acts"] and [(row["method"], row["status"]) for row in partial["coverage"]] == [
        ("by meaning", "failed"), ("by words", "hits")]
    assert all("absence of law" not in row or "does not establish" in row for row in partial["about"])


def test_aa1_national_hits_do_not_imply_local_forum_coverage(tmp_path):
    library = tmp_path / "national_only"
    make(library, national_only=True)
    reader = Reader(library)
    national = reader.search("notice by email", kind="judgments", states=["Andhra Pradesh"])
    assert national["judgments"] and all("Supreme Court of India" in row["points_to"] for row in national["judgments"])
    assert [(one["court"].partition(" (")[0], one["state"]) for one in national["courts"]] == [
        ("Supreme Court of India", "searched"), ("High Court of Andhra Pradesh", "not held"), ("High Court of Andhra Pradesh", "not held")]
    make(tmp_path / "local_only", judged=JUDGED[1:])
    local = Reader(tmp_path / "local_only").search("notice by email", kind="judgments")
    assert not local["judgments"] and all(row["status"] == "missing" for row in local["coverage"])


def test_aa2_old_and_changed_texts_are_opened_separately_even_if_guides_disagree(place):
    reader = Reader(place)
    old = reader.read(act="Leases Act", provision="12")
    successor = place / "changed"
    make(successor, revised=True)
    reader.library = Library(reader.store, successor, meaning=Meanings())
    fresh = reader.read(act="Leases Act", provision="12")
    # Two guides cannot make the distinct editions equivalent or supply a missing exception.
    assert old["library"] != fresh["library"]
    assert "must be in writing" in old["passages"][0]["words"]
    assert "except for a disputed receipt" in fresh["passages"][0]["words"]
    old_control = reader.read(label=old["passages"][0]["label"])
    assert old_control["passages"][0]["words"] == old["passages"][0]["words"]


def test_aa3_unknown_acquisition_date_is_explicit(place):
    lineage = place / ".nm" / "retrieval" / "bare_acts.lineage.json"
    content = json.loads(lineage.read_text(encoding="utf-8"))
    del content["built_from"]
    lineage.write_text(json.dumps(content), encoding="utf-8")
    read = Reader(place).read(act="Leases Act", provision="12")["passages"][0]
    assert "dates are unknown" in read["version"] and "Later amendments may be missing" in read["version"]


def test_aa4_conflicting_case_index_year_blocks_reliance_and_retains_other_collection(place):
    path = place / "legal_database" / "vector_store" / "judgments_v4" / "judgments.json"
    content = json.loads(path.read_text(encoding="utf-8"))
    content[0]["source_file"] = content[0]["source_file"].replace("1999", "1998", 1)
    path.write_text(json.dumps(content), encoding="utf-8")
    lineage = place / ".nm" / "retrieval" / "judgments.lineage.json"
    record = json.loads(lineage.read_text(encoding="utf-8"))
    record["case_index_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    lineage.write_text(json.dumps(record), encoding="utf-8")
    reader = Reader(place)
    assert refusal(reader.read, judgment="K. Ramayya v. Sitamma and Others").code == "library.unavailable"
    search = reader.search("notice by email")
    assert search["acts"] and any(row["collection"] == "judgments" and row["status"] == "partial" for row in search["coverage"])


def test_aa5_aa6_printed_court_and_unnumbered_passage(place):
    reader = Reader(place)
    result = reader.read(judgment="Balayya vs State (High Court of Andhra Pradesh, 2004)", paragraph="passage 2")
    passage = result["passages"][0]
    assert "High Court of Andhra Pradesh" in passage["points_to"] and "Telangana" not in passage["points_to"]
    assert "not numbered" in passage["points_to"] and "Cite by quotation" in passage["version"]
    assert "Section 12 of the Leases Act does not arise." == passage["words"]


def test_only_an_edition_the_owner_approved_is_named_for_the_live_route(tmp_path, monkeypatch):
    from nm.authority_sources import library

    made = tmp_path / ".nm" / "retrieval"
    made.mkdir(parents=True)
    (made / "bare_acts.lineage.json").write_text("{}", encoding="utf-8")
    assert library.approved_edition(made) is None
    held = library.publication(made)[0]
    monkeypatch.setitem(library.APPROVED_EDITIONS, held, "an invented approval")
    assert library.approved_edition(made) == held
    (made / "bare_acts.lineage.json").write_text('{"changed": true}', encoding="utf-8")
    assert library.approved_edition(made) is None  # a changed index is another edition, and needs its own approval


def test_records_without_fingerprints_are_sealed_beside_and_the_sealed_library_searches_and_checks_ahead(place, tmp_path_factory, monkeypatch):
    """The older build's records carry no fingerprints; seal_library writes them into another folder, which the library is then given.
    The library's own folder is not written, and a file changed after sealing is refused."""
    from nm.authority_sources import library

    made = place / ".nm" / "retrieval"
    for name, _ in library.RECORDS:
        record = json.loads((made / name).read_text(encoding="utf-8"))
        for part in ("passage_store", "bm25", "vector_index"):
            record[part].pop("sha256", None)
        record.pop("case_index_sha256", None)
        (made / name).write_text(json.dumps(record), encoding="utf-8")
    model = place / library.MODEL_FOLDER
    model.mkdir(parents=True)
    (model / "config.json").write_text("{}", encoding="utf-8")
    before = {path: path.read_bytes() for path in place.rglob("*") if path.is_file()}
    sealed = tmp_path_factory.mktemp("data") / library.SEALED
    edition = library.seal_library(place, sealed)
    assert {path: path.read_bytes() for path in place.rglob("*") if path.is_file()} == before
    assert library.approved_edition(sealed) is None
    monkeypatch.setitem(library.APPROVED_EDITIONS, edition, "an invented approval")
    reader = Reader(place)
    reader.library = Library(reader.store, place, meaning=Meanings(), lineage=sealed, expected_edition=library.approved_edition(sealed))
    reader.library.verify_now()
    assert reader.search("notice ending a lease in writing", kind="Acts")["acts"]
    with pytest.raises(Failure, match="library.unavailable"):
        Reader(place).search("notice ending a lease in writing", kind="Acts")  # the unsealed records are refused, as on the live site before
    rows = next(place.rglob("acts_v5.db"))
    with closing(sqlite3.connect(rows)) as db, db:
        db.execute("UPDATE chunks SET blob = blob WHERE pos = 0")
        db.execute("PRAGMA user_version = 7")
    changed = Reader(place)
    changed.library = Library(changed.store, place, meaning=Meanings(), lineage=sealed, expected_edition=library.approved_edition(sealed))
    with pytest.raises(Failure, match="library.unavailable"):
        changed.search("notice ending a lease in writing", kind="Acts")  # a file changed after sealing is refused


def test_aa7_unheld_named_instrument_and_unapproved_edition_cannot_be_used(place):
    reader = Reader(place)
    missing = reader.read(act="Unheld invented instrument, 1931", provision="12")
    assert missing["passages"] == [] and "no Act" in missing["about"][0]
    reader.library = Library(reader.store, place, meaning=Meanings(), expected_edition="wrong edition")
    assert refusal(reader.read, act="Leases Act", provision="12").code == "library.unavailable"


def test_grouped_and_direct_searches_report_same_observed_scopes(reader):
    both = reader.search("notice by email")
    acts = reader.search("notice by email", kind="Acts")
    judgments = reader.search("notice by email", kind="judgments")
    assert both["library"] == acts["library"] == judgments["library"]
    assert both["acts"] == acts["acts"] and both["judgments"] == judgments["judgments"]
    assert both["coverage"] == acts["coverage"] + judgments["coverage"]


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
