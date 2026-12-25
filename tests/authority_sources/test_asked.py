"""What stands around the names of the parties when a judgment is asked for: a case's number, a date, a page, a court, and words such as "the
decision in" (FR-12). It is no part of a name. What the library cannot be asked is kept, so that NM can say that it was not checked. Every name and
number here is invented."""
import pytest

from nm.authority_sources.asked import SUPREME, Asked, court

DAYS = ["12 January 1999", "3 Feb 1999", "3rd March, 1999", "1st Apr. 1999", "May 5, 1999", "June 12 1999", "2nd July 1999", "12 Aug 1999", "12 September 1999", "Oct 12, 1999",
        "12 Nov. 1999", "12th December 1999", "12.1.1999", "12/01/1999", "12-1-1999"]


def parties(asked):
    return [" ".join(one.words) for one in asked.parties]


@pytest.mark.parametrize("said", [
    *(f"{case} {number}" for number in ("No. 12 of 1999", "12/1999") for case in (
        "Civil Appeal", "C.A.", "Criminal Appeal", "Crl. Appeal", "Cri. Appeal", "Crl.A.", "Crl.P.", "Writ Petition", "Writ Petition (Civil)", "Writ Petition (Crl.)", "W.P.", "WP(C)",
        "Writ Appeal", "W.A.", "SLP (C)", "S.L.P. (Crl.)", "Special Leave Petition (Criminal)", "Letters Patent Appeal", "L.P.A.", "Review Petition", "Transfer Petition",
        "Arbitration Application", "Original Suit", "O.S.", "Second Appeal", "S.A.", "Regular First Appeal", "First Appeal", "A.S.", "Civil Misc. Appeal", "Civil Miscellaneous Petition",
        "C.M.A.", "C.R.P.", "Civil Revision Petition", "Criminal Reference", "Contempt Case")),
    "Criminal Appeal Nos. 12-13 of 1999", "Writ Petitions Nos. 12, 13 & 14 of 1999", *DAYS])
def test_the_number_of_a_case_and_its_day_are_no_part_of_a_name_and_are_kept(said):
    for name in (f"Dharmoji v. Kistaiah, {said}", f"Dharmoji v. Kistaiah ({said})", f"{said}, Dharmoji v. Kistaiah"):
        asked = Asked.read(name)
        assert (parties(asked), asked.unknown, asked.citations) == (["dharmoji", "kistaiah"], (said,), ()), name
        assert asked.years == (frozenset((1999,)) if said in DAYS else frozenset()), "a case may be decided long after the year of its number"


@pytest.mark.parametrize("said", ["decided on", "dated", "dt.", "on"])
def test_the_day_of_a_judgment_gives_its_year(said):
    asked = Asked.read(f"Dharmoji v. Kistaiah, {said} 12.1.1999")
    assert (parties(asked), asked.years, asked.unknown) == (["dharmoji", "kistaiah"], {1999}, (f"{said} 12.1.1999",))


@pytest.mark.parametrize("name", [
    "Dharmoji S/o Pentaiah v. Kistaiah", "Dharmoji S/o Pentaiah vs. Kistaiah", "Dharmoji S/o Pentaiah versus Kistaiah", "Dharmoji, S/o Pentaiah, v. Kistaiah",
    "Dharmoji (S/o Pentaiah) v. Kistaiah", "Dharmoji v. Kistaiah S/o Pentaiah"])
def test_whose_child_a_party_is_cannot_be_checked(name):
    asked = Asked.read(name)
    assert (parties(asked), asked.unknown) == (["dharmoji", "kistaiah"], ("S/o Pentaiah",))


@pytest.mark.parametrize("name", ["Dharmoji S/o Pentaiah and Pullamma v. Kistaiah", "Dharmoji W/o Pentaiah & Pullamma v. Kistaiah"])
def test_who_stands_beside_a_child_is_a_party_too(name):
    assert parties(Asked.read(name)) == ["dharmoji pullamma", "kistaiah"]


@pytest.mark.parametrize("name", [
    *(f"Dharmoji v. Kistaiah{at}" for at in (", at page 12", ", page 12", ", pages 12-14", " at pp. 12, 13", " p. 12", ", para 12", ", paras 12 & 13", ", at paragraph 12", " (para 12)", " at 12")),
    # What is said about a judgment around its name.
    *(f"{before} Dharmoji v. Kistaiah" for before in ("in", "the case of", "in the case of", "the matter of", "in the matter of", "the judgment in", "judgement in", "the decision in",
                                                       "the decision of the", "the ruling in", "In re:")),
    "Dharmoji v. Kistaiah case", "Dharmoji v. Kistaiah's case", "Dharmoji v. Kistaiah’s case", "the Dharmoji v. Kistaiah judgment", "Dharmoji v. Kistaiah judgement",
    *(f"Dharmoji {versus} Kistaiah" for versus in ("v", "V.", "vs", "Vs.", "versus", "Versus", "verses", "vrs.", "v/s", "V/s."))])
def test_words_around_a_name_are_no_part_of_it(name):
    asked = Asked.read(name)
    assert (parties(asked), asked.unknown, asked.years, asked.court) == (["dharmoji", "kistaiah"], (), frozenset(), "")


@pytest.mark.parametrize("words", ["reported in", "reported at", "reported as", "cited in", "cited at", "cited as", "as reported in", "and reported in", "as cited in"])
def test_where_a_judgment_is_reported_is_no_part_of_its_name(words):
    asked = Asked.read(f"Dharmoji v. Kistaiah {words} (1999) 1 SCC 5")
    assert parties(asked) == ["dharmoji", "kistaiah"] and [one.said for one in asked.citations] == ["(1999) 1 SCC 5"]


@pytest.mark.parametrize("title", "Smt. Sri Shri Shree Kum. Dr. Mr. Mrs. Ms. M/s Messrs. Prof. Justice Late".split())
def test_a_v_after_a_title_is_an_initial(title):
    assert parties(Asked.read(f"{title} V. Kistamma V. Dharmoji".upper())) == ["v kistamma", "dharmoji"]


@pytest.mark.parametrize("name", ["S.B.A.I. V. KISTAIAH", "STATE OF A.P. V. KISTAIAH", "DHARMOJI V. KISTAIAH"])
def test_a_v_after_a_body_by_its_letters_or_a_whole_word_parts_the_names(name):
    assert len(parties(Asked.read(name))) == 2 and parties(Asked.read(name))[1] == "kistaiah"


@pytest.mark.parametrize("who", ["Registrar", "Judge", "Judges", "Chief Justice", "Officer", "Officers", "Employee", "Employees", "Staff"])
def test_who_works_in_a_court_is_a_party_and_not_the_court_that_decided(who):
    for name in (f"Dharmoji v. {who}, High Court of A.P.", f"Dharmoji v. {who} (High Court of A.P.)"):
        assert Asked.read(name).court == "" and len(parties(Asked.read(name))) == 2, name
    assert Asked.read(f"Dharmoji v. {who} (Supreme Court, 1999)").court in (SUPREME, "")


COURTS = [
    ["SC", "S.C.", "S. C.", "Supreme Court", "Supreme Court of India", "the Hon'ble Supreme Court of India", "Apex Court"],
    ["AP High Court", "A.P. HC", "A.P. H.C.", "A. P. High Court", "APHC", "TSHC", "TS HC", "AP", "TS", "High Court of Andhra Pradesh", "High Court of A.P.", "High Court, A.P.",
     "High Court of Andhra Pradesh at Amaravati", "High Court of A.P. at Amaravati", "Andhra Pradesh High Court - Amravati", "Telangana High Court", "High Court of Telangana at Hyderabad", "High Court for A.P.",
     "Hon'ble High Court for the State of Telangana", "Andhra HC (Pre-Telangana)", "The State of A.P. High Court", "High Court of Judicature at Hyderabad",
     "High Court of Judicature at Hyderabad for the State of Telangana and the State of Andhra Pradesh"],
    ["Rajasthan High Court", "High Court of Rajasthan at Jodhpur", "High Court of Judicature for Rajasthan at Jodhpur"], ["Goa High Court", "High Court of Goa at Panaji", "High Court of Goa, Panaji"], ["Tamil Nadu High Court", "High Court of T.N."],
    ["Himachal Pradesh High Court", "H.P. High Court", "High Court of H.P. at Shimla"], ["Madras High Court", "High Court of Judicature at Madras", "HC of Madras"],
    ["Patna High Court", "High Court of Patna", "High Court of Judicature at Patna"], ["HC", "High Court", "the Hon'ble High Court"],
    ["", "Velgonda", "State", "Judge", "Appellant", "Krishhcandra"]]


@pytest.mark.parametrize("those", COURTS)
def test_one_court_has_several_names(those):
    assert len({court(name) for name in those}) == 1


def test_no_court_is_taken_for_another():
    assert len({court(those[0]) for those in COURTS}) == len(COURTS)
