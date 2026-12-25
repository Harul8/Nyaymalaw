"""A judgment opens by the names of its parties however they are typed, and never another one in its place (CR-21, FR-12). The first thing that
matters is that a wrong judgment is not opened as if it were the one asked for. Every name here is invented."""
import time

import pytest

from tests.authority_sources.named_library import JUDGED, TELANGANA, OnlyNames, crowd
from tests.authority_sources.small_library import HC, SC

ZENORA = "M/S Zenora Cotton Mills Pvt. Ltd. & Ors vs The State Of Andhra Pradesh & Anr"
MURTHY = "K. Lakshmi Narsimha Murthy vs Boravelli Subba Rao (Died) Per L.Rs."
KAVERI, GULMOHAR = "M/S Kaveri Rubber Industries Private ... vs Anil Chand Mitra", "Gulmohar Textiles Ltd. & Ors vs Union Of India (Uoi) & Anr"
OFFICER, CEMENT = "Land Acquisition Officer, Guntur vs P. Appa Ra", "Smt. Nirmala Devi Chaturvedi vs Bhaskar Cemant Works"
SALT, SALT_UNION = "Deccan Salt Pans Corporation Ltd vs Tarakonda Lingaiah", "Deccan Salt Pans Corporation Employees Union vs Deccan Salt Pans Corporation"
MANAGER = "Regional Manager, A.P. State Salt Pans Corporation, Kurnool vs Chetukonda Pullaiah"
SOMAIAH, KISTAIAH, RUKKAMMA = "Tarukonda Somaiah vs State Of Telangana", "Borapalli Kistaiah vs State", "Dhanapalli Rukkamma vs State"
RAMESH, RAKESH = "Naravelli Ramesh vs Lachumanchi Yellaiah", "Naravelli Rakesh vs Moglopalli Buchaiah"
MALLESHAM = [name for name, *_ in JUDGED if "Mallesham" in name]
HELD = OnlyNames(
    *JUDGED, (ZENORA, HC, 1999, []), (MURTHY, HC, 2003, []), (SALT, HC, 2010, []), (SALT_UNION, HC, 2011, []), (MANAGER, HC, 1995, []),
    (SOMAIAH, TELANGANA, 2019, []), (KISTAIAH, HC, 1987, []), (RUKKAMMA, SC, 1994, []), (RAMESH, HC, 2005, []), (RAKESH, HC, 2006, []),
    ("K. V. Tarakaiah vs Smt. V. Kistamma", HC, 1990, []), ("Dharmoji & Pullamma vs Chief Engineer, Irrigation Department", HC, 1991, []),
    ("Union Of India, Ministry Of Railways vs Lachumanchi Bhoomaiah", SC, 2001, []), *crowd(160))
ONLY = "This is the only held judgment that fits what was given."
NONE, NOT_SURE = "The library holds no judgment that fits what was given.", "No held judgment is sure to fit all that was given, so none was opened."


def about(asked, held=HELD):
    return held.find(asked).about


def is_offered(asked, name, amiss, held=HELD):
    """Whether a judgment is offered and not opened, and it is said why."""
    assert held.near(asked)[0] == name
    title = next(one.title for one in held.held if one.name == name)
    assert about(asked, held)[:2] == (NOT_SURE, f"{title}: {amiss}.")
    return True


# ------------------------------------------------------------------------------------------------------------- however they are typed ---

@pytest.mark.parametrize("held, asked", [(held, asked) for held, those in {
    ZENORA: ["ZENORA COTTON MILLS PRIVATE LIMITED V. STATE OF A.P.", "zenora cotton mills vs state of ap", "Zenora Cotton Mills (P) Ltd. versus Government of Andhra Pradesh",
             "Messrs Zenora Cotton Mills and others V/s State of Andhra Pradesh, rep. by its Principal Secretary", "Zenora Cotton Mills Pvt Ltd Vs. State of AP & another",
             "the judgment in Zenora Cotton Mills v. State of A.P.", "Zenora Cotton Mill v. Govt. of A.P."],
    KAVERI: ["Kaveri Rubber Industries v. Anil Chand Mitra", "Kaveri Rubber Industries Pvt. Ltd. v. Anil Chand Mitra & Ors.", "M/s. Kaveri Rubber Industry vs Mitra Anil Chand"],
    GULMOHAR: ["Gulmohar Textiles v. UOI", "Gulmohar Textiles Limited v. Union of India and another", "Gulmohar Textiles v. The Union of India"],
    MURTHY: ["K.Lakshmi Narsimha Murthy v. Boravelli Subbarao", "K Lakshmi Narsimha Murthy v. Boravelli Subba Rao, s/o Pentaiah"],
    SALT: ["Deccan Salt Pans Corpn. v. Tarakonda Lingaiah"], MANAGER: ["Regional Manager, APSSPC, Kurnool v. Chetukonda Pullaiah"],
    "K. V. Tarakaiah vs Smt. V. Kistamma": ["K. V. Tarakaiah v. V. Kistamma", "K V TARAKAIAH V V KISTAMMA", "K.V. Tarakaiah vs V Kistamma"],
    "Union Of India, Ministry Of Railways vs Lachumanchi Bhoomaiah": ["Union of India Ministry of Railways v. Lachumanchi Bhoomaiah", "Union of India v. Lachumanchi Bhoomaiah"],
}.items() for asked in those])
def test_a_judgment_opens_however_its_parties_are_typed(held, asked):
    assert HELD.opened(asked) == held
    assert "s/o" in asked or about(asked) == (), "the whole name was given, so there is nothing to say"


@pytest.mark.parametrize("asked, held", [
    ("Zenora Cotton Mills", ZENORA), ("Zenora", ZENORA), ("Zenora Cotton Mills case", ZENORA), ("In re Kaveri Rubber Industries", KAVERI), ("Boravelli Subba Rao", MURTHY),
    ("A.P. State Salt Pans Corporation", MANAGER), ("Deccan Salt Pans Corporation Employees Union", SALT_UNION), ("Dharmoji", "Dharmoji & Pullamma vs Chief Engineer, Irrigation Department"),
    ("Pullamma", "Dharmoji & Pullamma vs Chief Engineer, Irrigation Department"), ("Venkanna v. Kotamma", "T. Venkanna vs Kotamma And Ors. Etc. Etc")])
def test_a_judgment_opens_by_a_part_of_its_name_that_only_one_has(asked, held):
    assert HELD.opened(asked) == held and about(asked) == (ONLY,)


@pytest.mark.parametrize("given, held", [
    ("Laxmi", "Lakshmi"), ("Moorthy", "Murthy"), ("Ramayya", "Ramaiah"), ("Sreenivasa", "Srinivasa"), ("Krishnamoorthi", "Krishnamurthy"), ("Venkateshwarlu", "Venkateswarlu"),
    ("Choudary", "Chowdhary"), ("Mohd. Khaja", "Mohammed Khaja"), ("Subbarao", "Subba Rao"), ("Shaikh Khaja", "Shaik Khaja")])
def test_one_name_in_two_spellings_is_one_name(given, held):
    one = OnlyNames((f"{held} Pentakota vs Dharmoji Velgonda", HC, 2001, []), *crowd(60))
    assert one.opened(f"{given} Pentakota v. Dharmoji Velgonda") == one.held[0].name


# ------------------------------------------------------------------------------------------------------ a small misspelling, on either side ---

@pytest.mark.parametrize("asked, held, there, given", [
    ("Zenora Coton Mills v. State of A.P.", ZENORA, "Cotton", "Coton"), ("Zenroa Cotton Mills v. State of A.P.", ZENORA, "Zenora", "Zenroa"),
    ("Zenura Cotton Mills v. State of A.P.", ZENORA, "Zenora", "Zenura"), ("Gulmohar Textiles v. Union of India (1984)", GULMOHAR, None, None),
    ("Nirmala Devi Chaturvedi v. Bhaskar Cement Works", CEMENT, "Cemant", "Cement"), ("Land Acquisition Officer, Guntur v. P. Appa Rao", OFFICER, "Ra", "Rao"),
    ("P. Appa Rao", OFFICER, "Ra", "Rao"), ("Kaveri Rubber Industries v. Anil Chnad Mitra", KAVERI, "Chand", "Chnad")])
def test_a_small_misspelling_opens_the_judgment_and_is_said(asked, held, there, given):
    assert HELD.opened(asked) == held
    assert there is None or about(asked)[0] == f'The library writes "{there}" where "{given}" was given.'


def test_a_common_word_that_was_misspelt_is_read_as_it_was_meant():
    assert HELD.opened("Zenora Cotton Mills Private Limted v. Sttate of A.P.") == ZENORA and about("Zenora Cotton Mills Limted v. Sttate of A.P.") == ()
    assert HELD.opened("Gulmohar Textiles v. Union of Indiia") == GULMOHAR


@pytest.mark.parametrize("given, held", [
    ("Ramesh", "Rakesh"), ("Rajesh", "Ramesh"), ("Suresh", "Naresh"), ("Kiran", "Karan"), ("Ramana", "Ramanna"), ("Shah", "Sah"), ("Kotha", "Kota"), ("Anil", "Sunil"),
    ("Mahender", "Mohinder"), ("Narender", "Surender"), ("Yellaiah", "Mallaiah"), ("Sharma", "Verma")])
def test_two_names_that_the_library_knows_as_two_are_never_taken_for_one(given, held):
    both = OnlyNames((f"{held} Pentakota vs Dharmoji Velgonda", HC, 2001, []), (f"{held} Moglopalli vs Kistavva", HC, 2001, []),
                     (f"{given} Zillapalli vs Kistavva", HC, 2002, []), *crowd(60))
    asked = f"{given} Pentakota v. Dharmoji Velgonda"
    assert both.opened(asked) is None and both.near(asked)[0] == both.held[0].name
    assert both.opened(f"{held} Pentakota v. Dharmoji Velgonda") == both.held[0].name


@pytest.mark.parametrize("asked, amiss", [
    ("Naravelli Rajesh v. Lachumanchi Yellaiah", 'it has "Ramesh" where "Rajesh" was given'),              # another consonant is another name
    ("Naravelli Gamesh v. Lachumanchi Yellaiah", 'it has "Ramesh" where "Gamesh" was given'),              # and so is another first letter
    ("Laravelli Romesh v. Lachumanchi Yellaiah", 'it has "Naravelli" where "Laravelli" was given; it has "Ramesh" where "Romesh" was given')])
def test_what_may_be_another_name_is_only_offered(asked, amiss):
    assert is_offered(asked, RAMESH, amiss)


def test_another_vowel_is_a_slip_only_beside_another_word_of_the_name():
    held = OnlyNames(("Zenora Mills vs State Of A.P.", HC, 2001, []), *crowd(60))
    assert is_offered("Zenura Mills v. State of A.P.", "Zenora Mills vs State Of A.P.", 'it has "Zenora" where "Zenura" was given', held)


def test_a_spelling_that_is_a_hundred_times_rarer_is_a_slip_and_one_in_use_is_another_name():
    asked, name = "Venkta Zillapalli v. Dharmoji Velgonda", "Venkata Zillapalli vs Dharmoji Velgonda"
    rows = [(name, HC, 2001, []), *crowd(210, "Venkata")]
    assert OnlyNames(*rows, *crowd(1, "Venkta")).opened(asked) == name
    assert OnlyNames(*rows, *crowd(30, "Venkta")).opened(asked) is None


# ---------------------------------------------------------------------------------------------- a wrong judgment is never opened for one ---

@pytest.mark.parametrize("asked, name, amiss", [
    # Another party on one side, or a party of another body.
    ("Zenora Cotton Mills v. Union of India", ZENORA, '"Union of India" is not one of its parties'),
    ("Zenora Cotton Mills v. State of Telangana", ZENORA, '"State of Telangana" is not one of its parties'),
    ("K. Venkanna v. Kotamma", "T. Venkanna vs Kotamma And Ors. Etc. Etc", '"K. Venkanna" is not one of its parties'),
    ("Kaveri Rubber Industries Workers Union v. Anil Chand Mitra", KAVERI, '"Kaveri Rubber Industries Workers Union" is not one of its parties'),
    ("Kaveri Rubber Traders v. Anil Chand Mitra", KAVERI, '"Kaveri Rubber Traders" is not one of its parties'),
    ("Varuna Bank v. Harisena Velgonda", "Varuna Seaboard Bank vs Harisena Velgonda", '"Varuna Bank" is not one of its parties'),
    # The parties the other way round.
    ("State of A.P. v. Zenora Cotton Mills", ZENORA, "its parties stand the other way round"),
    # Another year, court or citation.
    ("Gulmohar Textiles v. Union of India, 1986", GULMOHAR, "it is of 1984, not 1986"),
    ("Gulmohar Textiles v. Union of India (AP High Court)", GULMOHAR, "it is from the Supreme Court of India, not the AP High Court"),
    ("Zenora Cotton Mills v. State of A.P. (Supreme Court, 1999)", ZENORA, "it is from the High Court of Andhra Pradesh, not the Supreme Court"),
    ("Gulmohar Textiles v. Union of India, AIR 1984 SC 122", GULMOHAR, "its citation there is 1984 AIR 121, not AIR 1984 SC 122"),
    ("Gulmohar Textiles v. Union of India, (1999) 2 SCC 77", GULMOHAR, "it is of the Supreme Court of India, 1984, and cannot be (1999) 2 SCC 77"),
    ("Zenora Cotton Mills v. State of A.P., (1999) 9 SCC 77", ZENORA, "it is of the High Court of Andhra Pradesh, 1999, and cannot be (1999) 9 SCC 77")])
def test_a_judgment_that_does_not_fit_is_offered_and_it_is_said_why(asked, name, amiss):
    assert is_offered(asked, name, amiss)


def test_a_citation_of_another_judgment_opens_neither_and_both_are_offered():
    asked = "Gulmohar Textiles v. Union of India, (2023) 5 SCC 100"
    assert HELD.opened(asked) is None and set(HELD.near(asked)) == {GULMOHAR, KAVERI}
    assert any("(2023) 5 SCC 100 is the citation of M/S Kaveri Rubber Industries" in one for one in about(asked))


def test_of_two_judgments_between_the_same_parties_the_year_and_the_court_choose():
    both = OnlyNames(("Zenora Mills vs Velgonda", HC, 1999, []), ("Zenora Mills vs Velgonda", SC, 2004, []), *crowd(40))
    assert both.near("Zenora Mills v. Velgonda") == ["Zenora Mills vs Velgonda"] * 2
    for asked, at in (("Zenora Mills v. Velgonda (1999)", 0), ("Zenora Mills v. Velgonda, 2004", 1), ("Zenora Mills v. Velgonda (SC)", 1),
                      ("Zenora Mills v. Velgonda (Telangana High Court)", 0), ("Zenora Mills v. Velgonda (AP HC, 1999)", 0)):
        assert both.find(asked).case == both.held[at].case, asked
    assert both.opened("Zenora Mills v. Velgonda, 2001") is None


def test_a_judgment_is_of_the_year_it_is_reported_in_as_well():
    one = OnlyNames(("Zenora Mills vs Velgonda", HC, 2007, [("2008 (1) ALD 5", True)]), *crowd(40))
    assert one.opened("Zenora Mills v. Velgonda (2008)") == one.opened("Zenora Mills v. Velgonda (2007)") == "Zenora Mills vs Velgonda"
    assert one.opened("Zenora Mills v. Velgonda (2009)") is None


def test_a_state_that_is_named_alone():
    """In a High Court it is that court's own State. In the Supreme Court the library does not say which, and NM says that."""
    assert HELD.opened("Borapalli Kistaiah v. State of Andhra Pradesh") == KISTAIAH and about("Borapalli Kistaiah v. State of Andhra Pradesh") == ()
    assert is_offered("Borapalli Kistaiah v. State of Karnataka", KISTAIAH, '"State of Karnataka" is not one of its parties')
    assert HELD.opened("Dhanapalli Rukkamma v. State of Karnataka") == RUKKAMMA
    assert about("Dhanapalli Rukkamma v. State of Karnataka")[0] == 'The library names this party "State", so "State of Karnataka" was not checked.'
    assert HELD.opened("Tarukonda Somaiah v. State") == SOMAIAH


# -------------------------------------------------------------------------------------------- what only seems to fit may be an accident ---

def test_a_name_that_was_cut_short_opens_only_if_the_rest_leads_to_it():
    """What the library cut away cannot be checked. "Venkata" and a State are borne out by a hundred judgments; "Zenora" by one."""
    rows = [("Venkata ... vs State Of A.P.", HC, 2001, []), ("Zenora ... vs State Of A.P.", HC, 2002, []),
            *((name.partition(" vs ")[0] + " vs State Of A.P.", *rest) for name, *rest in crowd(120, "Venkata"))]
    held = OnlyNames(*rows)
    assert held.opened("Venkata Zillapalli v. State of A.P.") is None
    assert is_offered("Venkata Zillapalli v. State of A.P.", rows[0][0], 'the library has too little of its party\'s name to check "Zillapalli"', held)
    assert held.opened("Zenora Zillapalli v. State of A.P.") == rows[1][0]
    assert about("Zenora Zillapalli v. State of A.P.", held)[0] == 'The library names this party "Zenora ...", so "Zillapalli" was not checked.'


def test_a_part_of_a_party_that_many_have_is_only_offered():
    held = OnlyNames(("Venkata Zillapalli vs Velgonda Traders", HC, 2001, []), *crowd(120, "Venkata"),
                     *((name.partition(" vs ")[0] + " vs Velgonda Traders", *rest) for name, *rest in crowd(60)))
    asked = "Venkata v. Velgonda Traders"
    assert is_offered(asked, "Venkata Zillapalli vs Velgonda Traders", '"Venkata" is only part of its party\'s name', held)
    assert held.opened("Zillapalli v. Velgonda Traders") == "Venkata Zillapalli vs Velgonda Traders", "a rare part is enough"


def test_a_citation_of_its_own_settles_it():
    rows = [("Venkata ... vs State Of A.P.", HC, 2001, [("2001 (2) ALD 7", True)]), *crowd(120, "Venkata")]
    assert OnlyNames(*rows).opened("Venkata Zillapalli v. State of A.P., 2001 (2) ALD 7") == rows[0][0]


# ------------------------------------------------------------------------------------------------------------------- what fits several ---

def test_what_fits_several_is_listed_the_closest_first_and_each_opens_by_its_title():
    asked = "Mallesham v. State of A.P."
    assert HELD.near(asked) == [MALLESHAM[0], MALLESHAM[2], MALLESHAM[1]], "the very name first, and the one with an initial last"
    assert about(asked) == ("3 held judgments fit what was given, so none was opened.",)
    for title in HELD.find(asked).near:
        assert HELD.find(title).case == next(one.case for one in HELD.held if one.title == title) and about(title) == ()
    assert HELD.near("Naravelli") == [RAMESH, RAKESH] and HELD.near("Deccan Salt Pans Corporation") == [SALT, SALT_UNION]


def test_the_very_name_opens_beside_lesser_ones_and_those_are_named():
    assert HELD.opened("G. Mallesham v. State of A.P.") == MALLESHAM[1]
    assert about("G. Mallesham v. State of A.P.")[0].startswith("Other held judgments may fit too: Mallesham vs State Of A.P. (")
    held = OnlyNames(("Boravelli Pentaiah vs Kistavva", HC, 2001, []), ("Boravelli Pentaiah Goud vs Kistavva", HC, 2002, []), *crowd(40))
    assert held.opened("Boravelli Pentaiah v. Kistavva") == "Boravelli Pentaiah vs Kistavva"
    assert held.near("Boravelli Pentaiah") == ["Boravelli Pentaiah vs Kistavva", "Boravelli Pentaiah Goud vs Kistavva"], "one party alone opens none beside others"


def test_judgments_of_the_very_same_title_are_told_apart_by_a_number():
    held = OnlyNames(*[("Zenora Mills vs Velgonda", HC, 1999, [])] * 3)
    titles = [f"Zenora Mills vs Velgonda ({HC}, 1999), number {at} of 3 with this title" for at in (1, 2, 3)]
    assert list(held.find("Zenora Mills v. Velgonda").near) == list(held.find(f"Zenora Mills vs Velgonda ({HC}, 1999)").near) == titles
    assert [held.find(title).case for title in titles] == [one.case for one in held.held]


def test_more_than_ten_and_more_than_were_compared():
    held = OnlyNames(*((name.partition(" vs ")[0] + " vs State Of Telangana", *rest) for name, *rest in crowd(330, "Venkata")))
    found = held.find("State of Telangana")
    assert len(found.near) == 10 and found.about == ("At least 300 held judgments fit what was given, so none was opened. The 10 closest are given.",)
    one = OnlyNames(*((name.partition(" vs ")[0] + " vs State Of Telangana", *rest) for name, *rest in crowd(12, "Venkata")))
    assert one.find("State of Telangana").about == ("12 held judgments fit what was given, so none was opened. The 10 closest are given.",)


# ------------------------------------------------------------------------------------------------------------------- what NM says of it ---

@pytest.mark.parametrize("asked, said", [
    ("Zenora Cotton Mills v. State of A.P. (W.P. No. 1234 of 1998)", "W.P. No. 1234 of 1998"), ("Zenora Cotton Mills v. State of A.P., decided on 4 May 1999", "decided on 4 May 1999"),
    ("Zenora Cotton Mills v. State of A.P., (1999) 1 ALT 45", "(1999) 1 ALT 45"), ("Zenora Cotton Mills v. State of A.P., MANU/AP/0123/1999", "MANU/AP/0123/1999")])
def test_what_the_library_has_nothing_to_check_by_is_said(asked, said):
    assert HELD.opened(asked) == ZENORA and about(asked) == (f"The library has nothing to check this against, so it was not checked: {said.strip('()') if 'W.P.' in said else said}.",)


def test_what_cannot_be_checked_of_a_party_is_said():
    asked = "Kommuri Lakshmi Narsimha Murthy v. Boravelli Subba Rao"
    assert HELD.opened(asked) == MURTHY and about(asked)[0] == 'The library names this party "K. Lakshmi Narsimha Murthy", so "Kommuri" was not checked.'


@pytest.mark.parametrize("asked, said", [
    ("Pentakota v. Zillapalli", NONE), ("Kistavva", NONE), ("", "Neither a party nor a citation was given, so no judgment was looked for."),
    ("v.", "Neither a party nor a citation was given, so no judgment was looked for."), ("Zenora " * 200, "What was given is too long to be the name of a judgment.")])
def test_where_nothing_comes_near_nothing_is_offered(asked, said):
    found = HELD.find(asked)
    assert (found.case, found.near, found.about) == (None, (), (said,))


def test_judgments_that_share_too_little_are_not_offered():
    held = OnlyNames(*crowd(120, "Venkata"), ("Zenora Mills vs Velgonda", HC, 1999, []))
    assert held.near("Venkata Zillapalli v. Pentakota") == [], "a hundred judgments have as much of it"
    assert held.near("Zenora Mills v. Pentakota") == ["Zenora Mills vs Velgonda"]


def test_a_name_in_the_librarys_own_letters_opens_however_it_is_read():
    held = OnlyNames(("Late Shri vs The State Of A.P.", HC, 2001, []), *crowd(40))
    assert held.opened("Late Shri v. The State of A.P.") == "Late Shri vs The State Of A.P."


# ------------------------------------------------------------------------------------------------------------------------- how long it takes ---

def test_a_look_up_among_forty_thousand_names_takes_well_under_a_second():
    held = OnlyNames(("Zenora Cotton Mills vs State Of Telangana", HC, 1999, [("(1999) 1 SCC 1", True)]), *crowd(40_000))
    for asked in ("Zenora Cotton Mills v. State of Telangana", "(1999) 1 SCC 1", "Zenura Coton Mills", "Boraddolla", "Boraddolla v. Borakonda", "Borradolla v. Borakanda",
                  "Boraddolla v. Zillapalli", "State", "B. K. v. T.", "Pentakota v. Zillapalli", "a b c d e f g h " * 60, "Bora" * 200, "v. " * 300):
        began = time.perf_counter()
        held.find(asked)
        assert time.perf_counter() - began < 1, asked[:30]
