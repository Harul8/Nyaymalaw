"""A judgment opens by any citation the library holds for it, in any usual way of writing it (CR-21, FR-12). Every citation here is invented."""
import pytest

from nm.authority_sources.citations import find
from tests.authority_sources.named_library import OnlyNames
from tests.authority_sources.small_library import HC, SC


def keys(said):
    return [one.key for one in find(said)[0]]


# --------------------------------------------------------------------------------------------- one report, however it is written ---

@pytest.mark.parametrize("written", [
    ["(1999) 1 SCC 1", "1999 (1) S.C.C. 1", "1999 SCC (1) 1", "[1999] 1 SCC 1", "1999(1)SCC1", "(1999)1SCC1", "(1999) 1SCC 1", "(1999) 1 Supreme Court Cases 1"],
    ["AIR 2004 SC 1950", "AIR2004SC1950", "A.I.R. 2004 S.C. 1950", "AIR 2004 SUPREME COURT 1950", "2004 AIR SC 1950", "air (2004) sc 1950"],
    ["AIRONLINE 2006 SC 309", "AIR ONLINE 2006 SC 309", "AIROnline 2006 Supreme Court 309"],
    ["AIR 1988 AP 14", "AIR 1988 A.P. 14", "AIR 1988 ANDHRA PRADESH 14", "1988 AIR (AP) 14"],
    ["AIR 2005 SCW 77", "2005 AIR SCW 77"],
    ["2007(4)ALD137", "2007 (4) ALD 137", "2007 (4) A.L.D. 137"],
    ["[1964] 1 SCR 561", "[1964]1SCR561", "1964 SCR (1) 561", "1964 (1) S.C.R. 561"], ["[1964] Supp 1 SCR 561", "[1964]SUPP1SCR561", "1964 Supp (1) SCR 561"],
    ["1993 Supp (3) SCC 575", "1993 SCC Supp (3) 575", "1993 Supp. (3) S.C.C. 575", "1993 (Supp) (3) SCC 575", "1993 Supplementary (3) SCC 575"],
    ["AIR 1993 Supp SC 100", "AIR 1993 SC (Supp) 100", "1993 AIR (Supp) SC 100"],
    ["1999 Cri LJ 45", "1999 Crl.L.J. 45", "1999 Cr.L.J. 45", "1999 Criminal Law Journal 45"],
    ["2002 (1) ALT (Cri) 77", "2002 (1) ALT (Crl.) 77"],
    ["JT 1999 (1) SC 100", "1999 (1) JT 100", "(1999) 1 JT (SC) 100"],
    ["ILR 1888 Mad 12", "(1888) ILR (Mad) 12"], ["2023 INSC 123", "2023:INSC:123"], ["MANU/SC/0123/1999", "manu / sc / 123 / 1999"]])
def test_one_report_is_one_citation_however_it_is_written(written):
    assert len({tuple(keys(one)) for one in written}) == 1 and all(len(keys(one)) == 1 for one in written)


@pytest.mark.parametrize("one, other", [
    ("2002 (1) ALT 77", "2002 (1) Andh LT 77"), ("2007 (4) ALD 137", "2007 (4) Andh LD 137"), ("2007 (4) ALD (Cri) 137", "2007 (4) ALD (Crl) 137"),
    ("2007 (4) ALD 137", "2007 (4) ALD (Cri) 137"), ("1993 Supp (3) SCC 575", "1993 (3) SCC 575"), ("AIR 1993 Supp SC 100", "AIR 1993 SC 100"), ("(1999) 1 SCC 1", "(1999) 2 SCC 1"),
    ("(1999) 1 SCC 1", "(1999) 1 SCC 11"), ("(1999) 1 SCC 1", "(1998) 1 SCC 1"), ("AIR 1988 AP 14", "AIR 1988 SC 14"), ("(1999) 1 SCC 5", "(1999) 1 SCC (Cri) 5")])
def test_two_reports_are_never_taken_for_one(one, other):
    assert len({*keys(one), *keys(other)}) == 2


@pytest.mark.parametrize("said", [
    "Civil Appeal No. 1234 of 1999", "12 January 1999", "decided on 5 March 1999 at 10", "in 1999 3rd party 12", "3 of 1999", "section 420 of 1860", "12.1.1999",
    *(f"1999 {word} 12" for word in """January February March April May June July August September October November December Jan. Feb. Mar. Apr. Jun. Jul. Aug. Sep. Sept. Oct. Nov.
        Dec. at and by case dated decided in judgment judgement No. Nos. of on order page pages para paras paragraph paragraphs section sections the v. vs. versus with""".split())])
def test_what_only_has_numbers_in_it_is_no_citation(said):
    assert find(said) == ([], said)


def test_every_citation_in_a_name_is_found_and_the_name_is_left():
    cited, left = find("Zenora Cotton Mills v. Velgonda Traders, (1999) 1 SCC 1 : AIR 1999 SC 45, para 12")
    assert {one.said for one in cited} == {"(1999) 1 SCC 1", "AIR 1999 SC 45"}
    assert "Zenora Cotton Mills v. Velgonda Traders" in left and "para 12" in left and "SCC" not in left and "AIR" not in left


# ----------------------------------------------------------------------------------------------- the judgment that a citation opens ---

HELD = OnlyNames(
    ("Zenora Cotton Mills vs Velgonda Traders", SC, 1999, [("(1999) 1 SCC 1", True), ("1999 AIR 45", True), ("AIRONLINE 1999 SC 309", False)]),
    ("Boravelli Gopanna vs Kistavva", HC, 1999, [("1999 AIR 45", True), ("1999 (1) ALT 77", True)]),
    ("Tarakonda Lingaiah vs Kistavva", HC, 2001, [("2001 (2) ALT 9", True)]),
    ("Pallavanka Narsimlu vs Kistavva", HC, 2001, [("2001 (2) ALT 9", True)]))
ZENORA, BORAVELLI = "Zenora Cotton Mills vs Velgonda Traders", "Boravelli Gopanna vs Kistavva"


@pytest.mark.parametrize("asked, held", [
    ("(1999) 1 SCC 1", ZENORA), ("1999 SCC (1) 1", ZENORA), ("AIR 1999 SC 45", ZENORA), ("AIR 1999 AP 45", BORAVELLI), ("1999 (1) A.L.T. 77", BORAVELLI),
    ("reported in 1999 (1) ALT 77 (AP)", BORAVELLI), ("Zenora Cotton Mills, (1999) 1 SCC 1", ZENORA), ("Kistavva, 1999 (1) ALT 77", BORAVELLI)])
def test_a_judgment_opens_by_its_citation_with_or_without_its_name(asked, held):
    assert HELD.opened(asked) == held


def test_air_with_no_court_may_be_either_courts_so_both_are_offered():
    assert HELD.near("1999 AIR 45") == [ZENORA, BORAVELLI]


def test_a_citation_that_two_judgments_have_opens_neither_until_a_party_tells_them_apart():
    assert HELD.near("2001 (2) ALT 9") == ["Tarakonda Lingaiah vs Kistavva", "Pallavanka Narsimlu vs Kistavva"]
    assert HELD.opened("Pallavanka Narsimlu, 2001 (2) ALT 9") == "Pallavanka Narsimlu vs Kistavva"


def test_a_citation_that_the_library_has_not_confirmed_opens_its_judgment_and_says_so():
    assert HELD.opened("AIR Online 1999 SC 309") == ZENORA
    assert HELD.find("AIR Online 1999 SC 309").about == ("The library has not confirmed that AIRONLINE 1999 SC 309 is this judgment's citation.",)
    assert not any("confirmed" in one for one in HELD.find("(1999) 1 SCC 1").about)


def test_a_citation_that_no_judgment_has_opens_none():
    found = HELD.find("(1999) 7 SCC 412")
    assert (found.case, found.near, found.about) == (None, (), ("The library holds no judgment with that citation.",))
