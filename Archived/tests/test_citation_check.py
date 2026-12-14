"""The citation engine's rules, each stated without the citation that exposed it.

Fixtures are invented judgments in the real identity schema (see
`tests/synthetic_index.py`); nothing here is Indian law. The engine's answer to
an advocate's citation has four values, and every test below pins what one of
them may never be mistaken for.
"""
from __future__ import annotations

import ast
import sqlite3
from pathlib import Path

import pytest

from nm.core_engine.citations import CONTRACT, CaseIdentityIndex, IndexUnavailable, check_citations
from tests.synthetic_index import IDENTITY_SCHEMA

ROOT = Path(__file__).resolve().parents[1]

JUDGMENTS = {
    # case_id: (court, year, title, decided_on, petitioner, respondent, keys, text)
    "SYN_1973_ALPHA": ("Supreme Court of India", 1973, "Alphonse Quartermain vs State Of Testland",
                       "24 April, 1973", None, None, ("19734SCC225", "AIR1973SUPREMECOURT1461"),
                       "Header\n\n12. The procedure prescribed by law has to be fair,\njust and reasonable, "
                       "not fanciful or arbitrary. 13. Counsel submitted that the rule of\nlaw is "
                       "paramount in every case."),
    "SYN_1980_BETA": ("Supreme Court of India", 1980, "Bertram Okonkwo vs Union Of India",
                      "2 March, 1980", None, None, ("AIR1980SC100",), "Bertram's text."),
    "SYN_1980_GAMMA": ("Supreme Court of India", 1980, "Gideon Farrowby vs State Of Testland",
                       "9 May, 1980", None, None, ("AIR1980SUPREMECOURT100",), "Gideon's text."),
    "SYN_1985_DELTA_A": ("Supreme Court of India", 1985, "Delphine Achterberg vs State Of Testland",
                         "1 July, 1985", None, None, ("19852SCC10",), "Delphine's text."),
    "SYN_1985_DELTA_B": ("Supreme Court of India", 1985, "Delphine Achterberg And Ors vs State Of Testland",
                         "1 July, 1985", None, None, ("AIR1985SC50",), "Delphine's text, held twice."),
    "SYN_2006_ACRONYM": ("Supreme Court of India", 2006, "Bharat Sanchar Nigam Ltd. & Anr vs Union Of India",
                         "2 March, 2006", None, None, ("20063SCC1",), "Its text."),
    "SYN_1999_UNREAD": ("Andhra HC (Pre-Telangana)", 1999, "Ursula Pennyworth vs Registrar",
                        "5 May, 1999", None, None, ("19993ALT10",), None),
}


def _build(root: Path, *, partial: str = "no", cases: str | None = None, held: dict | None = None) -> CaseIdentityIndex:
    held = JUDGMENTS if held is None else held
    database, judgments = root / "identity.db", root / "CaseLaws"
    judgments.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(database)
    con.executescript(IDENTITY_SCHEMA)
    for case_id, (court, year, title, decided, pet, res, keys, text) in held.items():
        source = f"Synthetic\\{case_id}.txt"
        con.execute("insert into cases (case_id, source_file, court, year, title, decided_on, petitioner, "
                    "respondent) values (?,?,?,?,?,?,?,?)", (case_id, source, court, year, title, decided, pet, res))
        con.executemany("insert into citations values (?,?)", [(k, case_id) for k in keys])
        if text is not None:
            (judgments / "Synthetic").mkdir(exist_ok=True)
            (judgments / "Synthetic" / f"{case_id}.txt").write_text(text, encoding="utf-8")
    con.executemany("insert into identity values (?,?)", [
        ("built_at", "2026-08-30T09:18:08"), ("partial", partial),
        ("cases", cases or str(len(held)))])
    con.commit()
    con.close()
    return CaseIdentityIndex(database, judgments)


@pytest.fixture
def index(tmp_path):
    return _build(tmp_path)


def _only(result):
    (row,) = result["citations"]
    return row


def test_adverse_treatment_is_selected_by_the_exact_held_case_id(index):
    target, neighbor = "SYN_1985_DELTA_A", "SYN_1985_DELTA_B"
    held = frozenset(JUDGMENTS)
    with sqlite3.connect(index.database) as con:
        con.executemany("insert into treatment values (?,?,?,?,?,?)", (
            (target, "SYN_2006_ACRONYM", 2006, "overruled", "adverse", "the original case was overruled"),
            (neighbor, "SYN_2006_ACRONYM", 2006, "followed", "positive", "the other case was followed"),
        ))
    fingerprint, records = index.adverse_treatments((target, neighbor), held)
    assert records == {target: [("SYN_2006_ACRONYM", "overruled", "the original case was overruled")], neighbor: []}
    treatment_fingerprint, recorded = index.recorded_treatments((target, neighbor), held)
    assert treatment_fingerprint == fingerprint
    assert recorded[neighbor] == [("SYN_2006_ACRONYM", "followed", "the other case was followed")]
    date_fingerprint, dates = index.decision_dates(held)
    assert date_fingerprint == fingerprint and dates[target] == "1 July, 1985"
    assert len(fingerprint) == 64
    with sqlite3.connect(index.database) as con:
        con.execute("update identity set value='next build' where key='built_at'")
    replacement, same_records = index.adverse_treatments((target, neighbor), held)
    assert replacement != fingerprint and same_records == records


def test_adverse_treatment_does_not_report_an_empty_lookup_from_an_unchecked_index(index):
    target = "SYN_1985_DELTA_A"
    held = frozenset(JUDGMENTS)
    assert index.adverse_treatments((target,), held)[1] == {target: []}
    with pytest.raises(IndexUnavailable, match="does not match"):
        index.adverse_treatments((target,), (held - {"SYN_1985_DELTA_B"}) | {"UNRELATED"})
    with sqlite3.connect(index.database) as con:
        con.execute("drop table treatment")
    with pytest.raises(IndexUnavailable, match="could not be read"):
        index.adverse_treatments((target,), held)


def test_a_citation_not_held_is_reported_as_not_held_and_never_as_wrong(index):
    row = _only(check_citations("Relied on (1990) 2 SCC 999.", index))
    assert row["status"] == "not_held"
    said = " ".join(row["reasons"]).lower()
    assert "does not make it wrong" in said
    for verdict in ("fake", "fabricated", "does not exist", "non-existent", "invalid", "incorrect"):
        assert verdict not in said


def test_a_near_miss_number_is_not_held_and_never_resolved_to_the_nearby_case(index):
    row = _only(check_citations("Alphonse Quartermain v. State of Testland, (1973) 4 SCC 226", index))
    assert row["status"] == "not_held" and row["judgments"] == []


@pytest.mark.parametrize("damage", ["absent", "partial", "miscounted"])
def test_an_unreadable_index_checks_nothing_and_reports_nothing_as_not_held(tmp_path, damage):
    if damage == "absent":
        index = CaseIdentityIndex(tmp_path / "missing.db", tmp_path)
    else:
        index = _build(tmp_path, partial="yes" if damage == "partial" else "no",
                       cases="999" if damage == "miscounted" else None)
    result = check_citations("(1973) 4 SCC 225 and (1990) 2 SCC 999", index)
    assert result["index"]["state"] == "unavailable"
    assert [r["status"] for r in result["citations"]] == ["could_not_check", "could_not_check"]
    assert result["summary"]["not_held"] == result["summary"]["found"] == 0


def test_a_different_written_name_never_gains_name_agreement(index):
    row = _only(check_citations("Rumpelstiltskin v. State of Testland, (1973) 4 SCC 225", index))
    assert row["lookup"] == "found" and row["name_check"] == "not_assessed"
    assert "Rumpelstiltskin" in " ".join(row["reasons"])
    assert row["legal_validity"] == "not_assessed"


def test_found_and_complete_recorded_name_agreement_remain_distinct(index):
    matched = _only(check_citations("Alphonse Quartermain v. State of Testland, (1973) 4 SCC 225", index))
    assert matched["status"] == "found" and matched["name_check"] == "matches_recorded_name"
    unnamed = _only(check_citations("Relied on (1973) 4 SCC 225.", index))
    assert unnamed["status"] == "found" and unnamed["name_check"] == "not_given"
    assert any("confirm this is the case meant" in r for r in unnamed["reasons"])
    named_but_absent = _only(check_citations("Alphonse Quartermain v. State, (1973) 4 SCC 999", index))
    assert named_but_absent["status"] == "not_held"


def test_a_name_of_generic_words_is_not_compared_and_not_counted_as_a_match(index):
    row = _only(check_citations("State of Kerala v. Union of India, (1973) 4 SCC 225", index))
    assert row["name_check"] == "not_assessed"


def test_an_advocate_writing_sc_reads_the_citation_held_as_supreme_court(index):
    row = _only(check_citations("Alphonse Quartermain v. State, AIR 1973 SC 1461", index))
    assert row["status"] == "found"
    assert row["judgments"][0]["case_id"] == "SYN_1973_ALPHA"


def test_a_citation_leading_to_two_judgments_is_never_resolved_to_one(index):
    row = _only(check_citations("AIR 1980 SC 100", index))
    assert row["status"] == "check"
    assert {j["case_id"] for j in row["judgments"]} == {"SYN_1980_BETA", "SYN_1980_GAMMA"}


def test_two_separate_citations_keep_their_separate_indexed_case_ids(index):
    result = check_citations("Delphine Achterberg v. State, (1985) 2 SCC 10 : AIR 1985 SC 50", index)
    assert [r["status"] for r in result["citations"]] == ["found", "found"]


def test_parallel_citations_share_the_name_written_before_them(index):
    result = check_citations("Rumpelstiltskin v. State, (1973) 4 SCC 225 : AIR 1973 SC 1461", index)
    assert [r["name_check"] for r in result["citations"]] == ["not_assessed", "not_assessed"]


def test_quoted_words_found_are_words_in_the_judgment_not_its_holding(index):
    row = _only(check_citations(
        'In Alphonse Quartermain v. State, (1973) 4 SCC 225, it was said that "the rule of law is '
        'paramount in every case".', index))
    (quote,) = row["quotes"]
    assert quote["result"] == "found" and row["status"] == "found"
    assert "submission" in quote["detail"]
    assert quote["excerpt"]["words"] == "the rule of law is paramount in every case"


def test_a_quotation_across_line_breaks_and_with_an_omission_is_still_found(index):
    row = _only(check_citations(
        'Alphonse Quartermain v. State, (1973) 4 SCC 225:\n\n"The procedure prescribed by law has to be '
        'fair, just and reasonable ... not fanciful or arbitrary"', index))
    assert row["quotes"][0]["result"] == "found"


def test_a_quotation_not_in_the_judgment_makes_the_citation_check_this(index):
    row = _only(check_citations(
        'Alphonse Quartermain v. State, (1973) 4 SCC 225 held that "the procedure must always favour '
        'the accused person".', index))
    assert row["quotes"][0]["result"] == "not_found" and row["status"] == "check"


def test_a_paraphrase_presented_as_a_quotation_is_not_found(index):
    row = _only(check_citations(
        'Alphonse Quartermain v. State, (1973) 4 SCC 225 held "the procedure prescribed by law must be '
        'fair, just and reasonable".', index))
    assert row["quotes"][0]["result"] == "not_found"


def test_an_unreadable_judgment_leaves_its_quotation_not_assessed_and_does_not_downgrade(index):
    row = _only(check_citations(
        'Ursula Pennyworth v. Registrar, 1999 (3) ALT 10 held "the registrar may not refuse the '
        'application without notice".', index))
    assert row["quotes"][0]["result"] == "not_assessed" and row["status"] == "found"


def test_no_citation_says_so_and_lists_the_formats_it_reads(index):
    result = check_citations("Please check the citations in my draft.", index)
    assert result["citations"] == [] and "No case citation was recognised" in result["statement"]
    assert "(2018) 5 SCC 379" in result["formats"]


def test_the_scope_is_measured_from_the_index_and_names_what_is_not_held(index, tmp_path):
    result = check_citations("(1973) 4 SCC 225", index)
    assert result["contract"] == CONTRACT
    assert f"{len(JUDGMENTS)} judgments" in result["index"]["statement"]
    # Plan AN.45 (D102): the Andhra Pradesh High Court's judgments are the Telangana forum's - said so, not "none held".
    courts = {c["court"]: c for c in result["index"]["scope"]["courts"]}
    assert set(courts) == {"Supreme Court of India", "High Court of Telangana"}
    assert (courts["High Court of Telangana"]["judgments"], courts["High Court of Telangana"]["from"]) == (1, 1999)
    assert "No Telangana High Court judgments are held" not in result["index"]["statement"]
    # A library with no such court still says what it does not hold.
    only_supreme = {k: v for k, v in JUDGMENTS.items() if v[0] == "Supreme Court of India"}
    (tmp_path / "only_supreme").mkdir()
    bare = _build(tmp_path / "only_supreme", held=only_supreme)
    assert "No Telangana High Court judgments are held" in check_citations("(1973) 4 SCC 225", bare)["index"]["statement"]


def test_a_held_judgment_of_the_andhra_pradesh_court_is_shown_as_the_telangana_forums(index):
    row = _only(check_citations("Ursula Pennyworth v. Registrar, 1999 (3) ALT 10", index))
    assert row["judgments"][0]["court"] == "High Court of Telangana"
    assert "High Court of Telangana, 5 May, 1999" in " ".join(row["reasons"]), row["reasons"]


def test_the_engine_has_no_door_to_a_model_or_a_store():
    """Nothing the advocate pastes for checking is stored or sent to a model."""
    source = (ROOT / "nm/core_engine/citations.py").read_text(encoding="utf8")
    imported = {node.module for node in ast.walk(ast.parse(source))
                if isinstance(node, ast.ImportFrom) and node.module}
    assert not {m for m in imported if "model" in m or "store" in m}, imported
    assert ".commit(" not in source and "insert into" not in source.lower()


def test_the_same_case_spelt_another_way_is_not_flagged_as_a_different_case(index):
    row = _only(check_citations("Alfonse Quartermane v. State, (1973) 4 SCC 225", index))
    assert row["name_check"] == "not_assessed" and row["status"] == "found"


def test_a_case_known_by_its_initials_is_not_flagged(index):
    row = _only(check_citations("BSNL v. Union of India, (2006) 3 SCC 1", index))
    assert row["name_check"] == "not_assessed"


def test_a_disagreeing_name_is_put_to_the_advocate_never_declared_another_case(index):
    row = _only(check_citations("Rumpelstiltskin v. State of Testland, (1973) 4 SCC 225", index))
    said = " ".join(row["reasons"])
    assert "belong together" in said and "is not the case" not in said


def test_a_name_and_year_suggestion_never_verifies_a_citation_the_index_does_not_record(index):
    row = _only(check_citations("Bertram Okonkwo v. Union of India, (1980) 2 SCC 777", index))
    assert row["status"] == "not_held" and row["judgments"] == []
    assert [j["case_id"] for j in row["suggestions"]] == ["SYN_1980_BETA"]
    assert any("cannot confirm" in r for r in row["reasons"])


def test_no_suggestion_from_a_name_of_generic_words(index):
    row = _only(check_citations("State of Kerala v. Union of India, (1980) 2 SCC 777", index))
    assert row["suggestions"] == []


def test_same_first_party_cannot_hide_a_different_opponent(index):
    row = _only(check_citations("Alphonse Quartermain v. Fixture Authority, (1973) 4 SCC 225", index))
    assert row["name_check"] == "not_assessed"
    assert any("Fixture Authority" in reason and "State Of Testland" in reason for reason in row["reasons"])


def test_shared_party_date_and_court_never_merge_distinct_owned_cases(index):
    from nm.core_engine.citations import _distinct
    held = index.judgments_for(("19852SCC10", "AIR1985SC50"))
    distinct = _distinct(held)
    assert {r["case_id"] for r in distinct} == {"SYN_1985_DELTA_A", "SYN_1985_DELTA_B"}
    same = _distinct(index.judgments_for(("19734SCC225", "AIR1973SUPREMECOURT1461")))
    assert len(same) == 1


def test_complete_name_formatting_does_not_create_false_uncertainty(index):
    row = _only(check_citations("Alphonse  Quartermain versus State of Testland, (1973) 4 SCC 225", index))
    assert row["name_check"] == "matches_recorded_name"
    assert row["lookup"] == row["status"] == "found"
    assert row["legal_validity"] == "not_assessed"


def test_parser_truncation_cannot_certify_a_matching_suffix_as_the_full_name():
    from nm.core_engine.citations import _name_beside, _name_check
    written = "Unrelated First Second Third Fourth Fifth Sixth Seventh v. Respondent, "
    given = _name_beside(written, len(written), 0)
    shorter = {"title": "Second Third Fourth Fifth Sixth Seventh vs Respondent"}
    assert "Unrelated" in given
    assert _name_check(given, shorter) == "not_assessed"
