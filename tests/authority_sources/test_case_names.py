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
SALT_BOARD, TRIBUNAL = "Salt Pans Authority Of India vs Tarukonda Pentaiah", "S.F.T. vs Moglopalli Venkata Subba Rao"
IRRIGATION, INITIAL = "Dharmoji & Pullamma vs Chief Engineer, Irrigation Department", "Dharmoji V. Kistamma vs Borapalli"
REGISTRAR = "Dhanamanchi Pullamma vs Registrar, High Court Of A.P."
HELD = OnlyNames(
    *JUDGED, (ZENORA, HC, 1999, []), (MURTHY, HC, 2003, []), (SALT, HC, 2010, []), (SALT_UNION, HC, 2011, []), (MANAGER, HC, 1995, []),
    (SOMAIAH, TELANGANA, 2019, []), (KISTAIAH, HC, 1987, []), (RUKKAMMA, SC, 1994, []), (RAMESH, HC, 2005, []), (RAKESH, HC, 2006, []),
    ("K. V. Tarakaiah vs Smt. V. Kistamma", HC, 1990, []), (IRRIGATION, HC, 1991, []), ("Union Of India, Ministry Of Railways vs Lachumanchi Bhoomaiah", SC, 2001, []),
    (SALT_BOARD, HC, 1992, []), (TRIBUNAL, HC, 1993, []), (REGISTRAR, HC, 1994, []), (INITIAL, HC, 1996, []), ("Dhanapalli Kistaiah vs State Of Telangana", SC, 2020, []), *crowd(160))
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

TYPED = [(held, asked) for held, those in {
    ZENORA: ["ZENORA COTTON MILLS PRIVATE LIMITED V. STATE OF A.P.", "zenora cotton mills vs state of ap", "Zenora Cotton Mills (P) Ltd. versus Government of Andhra Pradesh",
             "Messrs Zenora Cotton Mills and others V/s State of Andhra Pradesh, rep. by its Principal Secretary", "Zenora Cotton Mills Pvt Ltd Vs. State of AP & another",
             "the judgment in Zenora Cotton Mills v. State of A.P.", "Zenora Cotton Mill v. Govt. of A.P.", "Zenora Cotton Mills & othrs v. State of A.P.",
             "Zenora Cotton Mlils Privte Limited v. State of A.P.",
             "Zenora Cotton Mills v. State of A.P. (DB)", "Zenora Cotton Mills v. State of A.P. ()", "Zenora Cotton Mills v. State of A.P. (AP HC, 1999, DB)",
             "Zenora Cotton Mills v. State of A.P. (High Court)", "Zenora Cotton Mills v. State of A.P. (T.S. High Court, )"],
    KAVERI: ["Kaveri Rubber Industries v. Anil Chand Mitra", "Kaveri Rubber Industries Pvt. Ltd. v. Anil Chand Mitra & Ors.", "M/s. Kaveri Rubber Industry vs Mitra Anil Chand",
             "Kaveri Rubber Indsutries v. Anilchand Mitra"],
    GULMOHAR: ["Gulmohar Textiles v. UOI", "Gulmohar Textiles Limited v. Union of India and another", "Gulmohar Textiles v. The Union of India"],
    MURTHY: ["K.Lakshmi Narsimha Murthy v. Boravelli Subbarao", "K Lakshmi Narsimha Murthy v. Boravelli Subba Rao, s/o Pentaiah"],
    SALT: ["Deccan Salt Pans Corpn. v. Tarakonda Lingaiah"], MANAGER: ["Regional Manager, APSSPC, Kurnool v. Chetukonda Pullaiah",
                                                                                         "Regional Manager, Andhra Prdesh State Salt Pans Corpn., Kurnool v. Chetukonda Pullaiah"],
    "K. V. Tarakaiah vs Smt. V. Kistamma": ["K. V. Tarakaiah v. V. Kistamma", "K V TARAKAIAH V V KISTAMMA", "K.V. Tarakaiah vs V Kistamma"],
    "Union Of India, Ministry Of Railways vs Lachumanchi Bhoomaiah": ["Union of India Ministry of Railways v. Lachumanchi Bhoomaiah", "Union of India v. Lachumanchi Bhoomaiah"],
    SALT_BOARD: ["Salt Pans Authority of India v. Tarukonda Pentaiah", "SPAI v. Tarukonda Pentaiah", "S.P.A.I. v. Tarukonda Pentaiah", "spai v. tarukonda pentaiah"],
    TRIBUNAL: ["S.F.T. v. Moglopalli Venkatasubbarao", "SFT vs Moglopalli Venkata Subba Rao", "Salt Fields Tribunal v. Moglopalli Venkata Subbarao"],
    REGISTRAR: ["Dhanamanchi Pullamma v. The Registrar, High Court of A.P."],
    IRRIGATION: ["Dharmoji & Pullamma v. Chief Engineer, Irrigation Dept."], INITIAL: ["DHARMOJI V KISTAMMA VS BORAPALLI & ORS", "Dharmoji V. Kistamma v. Borapalli"],
    "K. V. Tarakaiah vs Smt. V. Kistamma ": ["KV Tarakaiah v. Kistamma V.", "K V TARAKAIAH V SMT V KISTAMMA"],
    "Dhanapalli Kistaiah vs State Of Telangana": ["Dhanapalli Kistaiah v. State of Telangana", "Dhanapalli Kistaiah v. State", "Dhanapalli Kistaiah v. State of Telengana"],
    RUKKAMMA: ["Dhanapalli Rukkamma v. State"]}.items() for asked in those]


@pytest.mark.parametrize("held, asked", TYPED)
def test_a_judgment_opens_however_its_parties_are_typed(held, asked):
    assert HELD.opened(asked) == held.strip()
    assert "s/o" in asked or about(asked) == (), "the whole name was given, so there is nothing to say"


@pytest.fixture(scope="module")
def thousands():
    """The same judgments, and for every word in their names seventy others that have it."""
    words = {word for name in HELD.names.written for word in name.split() if len(word) > 1}
    return OnlyNames(*((one.name, one.court, one.year, one.cited) for one in HELD.held[:-160]), *(row for word in sorted(words) for row in crowd(70, word.title())),
                     *(row for state in ("State Of Andhra Pradesh", "State Of Telangana", "Union Of India", "State") for row in crowd(70, "", state)))


@pytest.mark.parametrize("held, asked", TYPED)
def test_it_opens_as_well_where_thousands_of_others_have_some_of_its_words(thousands, held, asked):
    assert thousands.opened(asked) == held.strip()


@pytest.mark.parametrize("name, asked", [
    ("Subba Rao", "Subbarao"), ("Om Zenora", "Omzenora"), ("Venkata Subba Rao", "Venkatasubbarao"), ("Subbarao", "Subba Rao"), ("Venkatasubbarao", "Venkata Subba Rao"),
    ("Salt Pans Authority Of India", "SPAI"), ("Salt Pans Authority Of India", "S.P.A.I."), ("S.P.A.I.", "Salt Pans Authority of India"), ("S.P.A.I.", "SPAI"),
    ("Spai", "S.P.A.I."), ("Zenora", "Zenra"), ("Zenora", "Zennora"), ("Zenora", "Zenroa"), ("Zenora", "Zenura"), ("Zenora", "Zelora"), ("Zenorave", "Zenoravelu"), ("Ra", "Rao"),
    ("Zenora Kistaiah Pentaiah", "Zenora Boraddolla")])
def test_however_it_is_written_it_is_found_among_hundreds_whose_other_party_is_the_same(name, asked):
    """The others are shorter, and come first. The rarer of two words leads to the judgment, not the one that many have."""
    held = OnlyNames(*crowd(200, "", "State Of A.P."), *crowd(200, "Boraddolla", "State Of A.P."), (f"{name} vs State Of A.P. And Ors", HC, 2001, []))
    assert (held.opened(f"{asked} v. State of A.P.") or held.near(f"{asked} v. State of A.P.")[0]) == f"{name} vs State Of A.P. And Ors"


@pytest.mark.parametrize("name, asked", [("Tarakaiah", "K.V.S. Tarakaiah"), ("Zenora & Zenra", "Zenora")])
def test_all_that_fit_are_counted(name, asked):
    assert about(f"{asked} v. State of A.P.", OnlyNames(*[(f"{name} vs State Of A.P.", HC, 2001, [])] * 70)) == (
        "70 held judgments fit what was given, so none was opened. The 10 closest are given.",)


def test_one_that_lacks_a_word_is_compared_beside_the_many_that_have_every_word_but_on_the_other_side():
    held = OnlyNames(*[("Velgonda Pentaiah vs Zenora Kistaiah", HC, 1990, [])] * 70, *crowd(150, "Pentaiah"), *crowd(150, "Kistaiah"), ("Zenora Pentaiah vs Velgonda", HC, 2001, []))
    assert held.near("Zenora Pentaiah v. Velgonda Kistaiah") == ["Zenora Pentaiah vs Velgonda"]


@pytest.mark.parametrize("name", ["X", "A.B.", "K. V. S."])
def test_a_party_that_is_named_by_initials_alone_is_found_among_hundreds(name):
    held = OnlyNames(*crowd(350, "Apparel Board", "State Of A.P."), (f"{name} vs State Of A.P.", HC, 2001, []), (f"{name} Pentakota vs State Of A.P.", HC, 2002, []))
    assert held.opened(f"{name} v. The State of Andhra Pradesh") == f"{name} vs State Of A.P."


def test_a_shorter_word_that_is_in_use_is_another_name_however_many_have_it():
    held = OnlyNames(*crowd(350, "Zenora", "State Of A.P."), ("Zenorali vs State Of A.P.", HC, 2001, []))
    assert held.opened("Zenorali v. State of A.P.") == "Zenorali vs State Of A.P."


@pytest.mark.parametrize("asked, held", [
    ("Zenora Cotton Mills", ZENORA), ("Zenora", ZENORA), ("Zenora Cotton Mills case", ZENORA), ("In re Kaveri Rubber Industries", KAVERI), ("Boravelli Subba Rao", MURTHY),
    ("A.P. State Salt Pans Corporation", MANAGER), ("Deccan Salt Pans Corporation Employees Union", SALT_UNION), ("Chief Engineer, Irrigation Department", IRRIGATION),
    ("Venkanna v. Kotamma", "T. Venkanna vs Kotamma And Ors. Etc. Etc")])
def test_a_judgment_opens_by_a_part_of_its_name_that_only_one_has(asked, held):
    assert HELD.opened(asked) == held and about(asked) == (ONLY,)


@pytest.mark.parametrize("given, held", [
    ("Laxmi", "Lakshmi"), ("Moorthy", "Murthy"), ("Ramayya", "Ramaiah"), ("Sreenivasa", "Srinivasa"), ("Krishnamoorthi", "Krishnamurthy"), ("Venkateshwarlu", "Venkateswarlu"),
    ("Choudary", "Chowdhary"), ("Mohd. Khaja", "Mohammed Khaja"), ("Subbarao", "Subba Rao"), ("Shaikh Khaja", "Shaik Khaja")])
def test_one_name_in_two_spellings_is_one_name(given, held):
    one = OnlyNames((f"{held} Pentakota vs Dharmoji Velgonda", HC, 2001, []), *crowd(60))
    asked = f"{given} Pentakota v. Dharmoji Velgonda"
    assert one.opened(asked) == one.held[0].name
    assert about(asked, one) == (() if given in ("Mohd. Khaja", "Shaikh Khaja", "Subbarao") else (f'The library writes "{held.split()[0]}" where "{given.split()[0]}" was given.',))


# ------------------------------------------------------------------------------------------------------ a small misspelling, on either side ---

@pytest.mark.parametrize("asked, held, there, given", [
    ("Zenora Coton Mills v. State of A.P.", ZENORA, "Cotton", "Coton"), ("Zenroa Cotton Mills v. State of A.P.", ZENORA, "Zenora", "Zenroa"),
    ("Zenura Cotton Mills v. State of A.P.", ZENORA, "Zenora", "Zenura"), ("Gulmohar Textiles v. Union of India (1984)", GULMOHAR, None, None),
    ("Nirmala Devi Chaturvedi v. Bhaskar Cement Works", CEMENT, "Cemant", "Cement"), ("Land Acquisition Officer, Guntur v. P. Appa Rao", OFFICER, "Ra", "Rao"),
    ("P. Appa Rao", OFFICER, "Ra", "Rao"), ("Kaveri Rubber Industries v. Anil Chnad Mitra", KAVERI, "Chand", "Chnad")])
def test_a_small_misspelling_opens_the_judgment_and_is_said(asked, held, there, given):
    assert HELD.opened(asked) == held
    assert there is None or about(asked)[0] == f'The library writes "{there}" where "{given}" was given.'


def test_a_common_word_that_was_misspelt_is_read_as_it_was_meant_unless_it_is_a_name():
    named = OnlyNames(("Medial Velgonda vs Kistavva", HC, 2001, []), ("Minney Velgonda vs Dharmoji", HC, 2002, []), *crowd(20))
    assert named.opened("Medial Velgonda & Ors v. Kistavva") == "Medial Velgonda vs Kistavva" and about("Medial Velgonda & Ors v. Kistavva", named) == ()
    assert is_offered("Minne Velgonda v. Dharmoji", "Minney Velgonda vs Dharmoji", 'it has "Minney" where "Minne" was given', named)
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
    ("Naravlli Rmesh v. Lachumanchi Yellaiah", 'it has "Naravelli" where "Naravlli" was given; it has "Ramesh" where "Rmesh" was given')])   # nor are two slips one
def test_what_may_be_another_name_is_only_offered(asked, amiss):
    assert is_offered(asked, RAMESH, amiss)


def test_another_vowel_is_a_slip_only_beside_another_word_of_the_name():
    """Nor is a word of what kind a body is, an initial or a State such a word. A dropped letter needs none, and nor does a judgment that is cited."""
    held = OnlyNames(("Zenora Mills vs State Of A.P.", HC, 2001, [("2001 (2) ALD 7", True)]), ("K. Tarova vs State Of A.P.", HC, 2002, []), *crowd(60))
    assert is_offered("Zenura Mills v. State of A.P.", "Zenora Mills vs State Of A.P.", 'it has "Zenora" where "Zenura" was given', held)
    assert is_offered("K. Tariva v. State of A.P.", "K. Tarova vs State Of A.P.", 'it has "Tarova" where "Tariva" was given', held)
    assert held.opened("Zenra Mills v. State of A.P.") == held.opened("Zenura Mills v. State of A.P., 2001 (2) ALD 7") == "Zenora Mills vs State Of A.P."


def test_a_spelling_that_is_a_hundred_times_rarer_is_a_slip_and_one_in_use_is_another_name():
    asked, name = "Venkta Zillapalli v. Dharmoji Velgonda", "Venkata Zillapalli vs Dharmoji Velgonda"
    rows = [(name, HC, 2001, []), *crowd(1, "Venkta")]
    assert OnlyNames(*rows, *crowd(100, "Venkata")).opened(asked) == name
    assert OnlyNames(*rows, *crowd(99, "Venkata")).opened(asked) is None


def test_the_librarys_own_odd_spelling_opens_only_if_the_rest_leads_there():
    """A slip of the library's is no name that anyone gave, so it tells nothing. "Ra" is one, unless the library has it as a whole name too."""
    held = OnlyNames(("Venkta vs State Of A.P.", HC, 2001, []), ("Zenra Mills vs State Of A.P.", HC, 2002, []), ("Venkata Ra vs Tariva Mills", HC, 2003, []),
                     *crowd(110, "Venkata"), *crowd(60, "", "State Of A.P."), *crowd(20, "Zenora"), *crowd(60, "", "Tariva Mills"))
    assert is_offered("Venkata v. State of A.P.", "Venkta vs State Of A.P.", 'it has "Venkta" where "Venkata" was given', held)
    assert is_offered("Zenora Mills v. State of A.P.", "Zenra Mills vs State Of A.P.", 'it has "Zenra" where "Zenora" was given', held)
    assert is_offered("Venkata Rao v. Tariva Mills", "Venkata Ra vs Tariva Mills", 'it has "Ra" where "Rao" was given', held)
    rows = [(OFFICER, HC, 2007, []), *crowd(40)]
    assert OnlyNames(*rows).opened("P. Appa Rao") == OFFICER and OnlyNames(*rows, ("Dharmoji Ra & Ors vs Kistavva", HC, 1990, [])).opened("P. Appa Rao") is None


def test_two_spellings_that_are_both_in_use_open_only_if_the_rest_leads_there():
    rows = [("Lakshmi vs State Of A.P.", HC, 2001, []), *crowd(60, "", "State Of A.P.")]
    assert OnlyNames(*rows).opened("Laxmi v. State of A.P.") == "Lakshmi vs State Of A.P."
    both = OnlyNames(*rows, *crowd(30, "Laxmi"))
    assert is_offered("Laxmi v. State of A.P.", "Lakshmi vs State Of A.P.", 'it has "Lakshmi" where "Laxmi" was given', both)
    assert both.opened("Lakshmi v. State of A.P.") == "Lakshmi vs State Of A.P."
    # So does another vowel, or a slip beside such a spelling, where others have the same words.
    more = OnlyNames(("Lakshmi Venkata vs State Of A.P.", HC, 2001, []), *crowd(5, "Laxmi Venkata"), *crowd(60, "", "State Of A.P."), *crowd(140))
    assert is_offered("Lakshmi Venkita v. State of A.P.", "Lakshmi Venkata vs State Of A.P.", 'it has "Venkata" where "Venkita" was given', more)
    assert is_offered("Laxmi Venkta v. State of A.P.", "Lakshmi Venkata vs State Of A.P.", 'it has "Lakshmi" where "Laxmi" was given; it has "Venkata" where "Venkta" was given', more)
    assert more.opened("Lakshmi Venkta v. State of A.P.") == "Lakshmi Venkata vs State Of A.P."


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
    ("Gulmohar Textiles v. Union of India (High Court)", GULMOHAR, "it is from the Supreme Court of India, not the High Court"),
    ("Zenora Cotton Mills v. State of A.P. (High Court of Judicature at Madras)", ZENORA, "it is from the High Court of Andhra Pradesh, not the High Court of Judicature at Madras"),
    ("Gulmohar Textiles v. Union of India, AIR 1984 SC 122", GULMOHAR, "its citation there is 1984 AIR 121, not AIR 1984 SC 122"),
    ("Gulmohar Textiles v. Union of India, 1984 AIR 122", GULMOHAR, "its citation there is 1984 AIR 121, not 1984 AIR 122"),
    ("Zenora Cotton Mills v. State of A.P., AIR 1999 SC 77", ZENORA, "it is of the High Court of Andhra Pradesh, 1999, and cannot be AIR 1999 SC 77"),
    ("Zenora Cotton Mills v. State of A.P., AIR 1999 Bom 77", ZENORA, "it is of the High Court of Andhra Pradesh, 1999, and cannot be AIR 1999 Bom 77"),
    ("Zenora Cotton Mills v. State of A.P., (2001) 1 ALT 45", ZENORA, "it is of the High Court of Andhra Pradesh, 1999, and cannot be (2001) 1 ALT 45"),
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


def test_a_court_that_the_library_does_not_name_cannot_be_checked():
    rows = [("Zenora Mills vs Velgonda", "High Court", 1999, []), ("Kistavva vs Dharmoji", "Tribunal", 1999, []), *crowd(10)]
    assert OnlyNames(*rows).opened("Zenora Mills v. Velgonda (AP High Court)") == "Zenora Mills vs Velgonda", "a High Court that is not named may be this one"
    for said in ("Supreme Court", "HC"):
        assert OnlyNames(*rows).opened(f"Kistavva v. Dharmoji ({said})") == "Kistavva vs Dharmoji"
        assert about(f"Kistavva v. Dharmoji ({said})", OnlyNames(*rows)) == (f"The library has nothing to check this against, so it was not checked: {said}.",)
        assert about("Kistavva v. Dharmoji", OnlyNames(*rows)) == ()
    assert OnlyNames(*rows).opened("Kistavva v. Dharmoji, AIR 1999 SC 5") == "Kistavva vs Dharmoji"


@pytest.mark.parametrize("cited, may_be_its", [
    *((cited, False) for cited in (
        "AIR 1999 SC 5", "AIRONLINE 1999 SC 5", "JT 1999 (1) SC 5", "1999 SCC OnLine SC 5", "1999 SCC OL SC 5", "1999 INSC 5", "MANU/SC/0005/1999", "(1999) 1 SCC 5", "1999 SCC (Cri) 5",
        "[1999] 1 SCR 5", "1999 (1) SCALE 5", "1999 AIR SCW 5",
        "AIR 1999 Bom 5", "AIRONLINE 1999 Mad 5", "ILR 1999 Kar 5", "1999 SCC OnLine Del 5", "MANU/MH/0005/1999", "1999 DHC 5")),
    *((cited, True) for cited in (
        "AIR 1999 AP 5", "AIR 1999 Andhra Pradesh 5", "AIRONLINE 1999 HYD 5", "ILR 1999 AP 5", "1999 SCC OnLine TS 5", "1999 SCC OnLine Tel 5", "MANU/AP/0005/1999", "MANU/TL/0005/1999",
        "1999 APHC 5", "1999 TSHC 5", "1999 AIRONLINE 5", "1999 (1) ALT 5", "1999 (1) ALD 5", "1999 Cri LJ 5"))])
def test_a_report_of_another_courts_judgments_is_not_this_ones(cited, may_be_its):
    here, there = (OnlyNames(("Zenora Mills vs Velgonda", court, 1999, []), *crowd(20)) for court in (TELANGANA, SC))
    asked = f"Zenora Mills v. Velgonda, {cited}"
    if may_be_its:
        assert here.opened(asked) and about(asked, here) == (f"The library has nothing to check this against, so it was not checked: {cited}.",)
    else:
        assert is_offered(asked, "Zenora Mills vs Velgonda", f"it is of the {TELANGANA}, 1999, and cannot be {cited}", here)
    # The Supreme Court's own are told by the letters SC, or by a series that is only its.
    assert bool(there.opened(asked)) == (not may_be_its and not any(word in cited for word in ("Bom", "Mad", "Kar", "Del", "MH", "DHC")) or cited in (
        "1999 AIRONLINE 5", "1999 (1) ALT 5", "1999 (1) ALD 5", "1999 Cri LJ 5"))


def test_a_state_that_is_named_alone():
    """In a High Court it is that court's own State. In the Supreme Court the library does not say which, and NM says that."""
    assert HELD.opened("Borapalli Kistaiah v. State of Andhra Pradesh") == KISTAIAH and about("Borapalli Kistaiah v. State of Andhra Pradesh") == ()
    assert is_offered("Borapalli Kistaiah v. State of Karnataka", KISTAIAH, '"State of Karnataka" is not one of its parties')
    assert HELD.opened("Dhanapalli Rukkamma v. State of Karnataka") == RUKKAMMA
    assert about("Dhanapalli Rukkamma v. State of Karnataka")[0] == 'The library names this party "State", so "State of Karnataka" was not checked.'
    assert HELD.opened("Tarukonda Somaiah v. State") == SOMAIAH and about("Tarukonda Somaiah v. State") == ()


def test_a_v_that_is_an_initial_does_not_part_the_names():
    held = OnlyNames(("Smt. V. Kistamma vs Dharmoji", HC, 2001, []), ("Zenora vs State Of A.P.", HC, 2002, []), ("S.P.A.I. vs Velgonda", HC, 2003, []), *crowd(20))
    assert held.opened("SMT V KISTAMMA V DHARMOJI & ORS") == "Smt. V. Kistamma vs Dharmoji"
    assert held.near("STATE OF A P V ZENORA") == ["Zenora vs State Of A.P."] and held.opened("S P A I V VELGONDA") == "S.P.A.I. vs Velgonda"


def test_capitals_are_the_first_letters_of_a_body_only_where_they_stand_out():
    """"RAMA" may be the first letters of an authority's name; "Rama", and a name among others in capitals, is a person's."""
    held = OnlyNames(("Regional Agency for Marketing Apparel vs Velgonda", HC, 2001, []), ("Rama Kistaiah vs Dharmoji", HC, 2002, []), *crowd(20))
    assert held.opened("RAMA v. Velgonda") == "Regional Agency for Marketing Apparel vs Velgonda"
    assert held.opened("Rama v. Velgonda") is held.opened("RAMA V. VELGONDA") is None


# -------------------------------------------------------------------------------------------- what only seems to fit may be an accident ---

def test_a_name_that_was_cut_short_opens_only_if_the_rest_leads_to_it():
    """What the library cut away cannot be checked. "Venkata" and a State are borne out by a hundred judgments; "Zenora" by one."""
    rows = [("Venkata ... vs State Of A.P.", HC, 2001, []), ("Zenora ... vs State Of A.P.", HC, 2002, []),
            *crowd(120, "Venkata", "State Of A.P.")]
    held = OnlyNames(*rows)
    assert held.opened("Venkata Zillapalli v. State of A.P.") is None
    assert is_offered("Venkata Zillapalli v. State of A.P.", rows[0][0], 'the library has too little of its party\'s name to check "Zillapalli"', held)
    assert held.opened("Zenora Zillapalli v. State of A.P.") == rows[1][0]
    assert about("Zenora Zillapalli v. State of A.P.", held)[0] == 'The library names this party "Zenora ...", so "Zillapalli" was not checked.'


VENKATA = "Venkata Zillapalli vs Velgonda Traders"
#: Thirty others have the one part, and thirty the other, of two hundred: four or five would have both by accident.
MANY = [*crowd(30, "Venkata", year=1990), *crowd(30, "", "Velgonda Traders", year=1990), *crowd(140, year=1990)]


@pytest.mark.parametrize("asked, amiss", [
    ("Venkata v. Velgonda Traders", '"Venkata" is only part of its party\'s name'),
    ("Venkata Ltd. v. Velgonda Traders", '"Venkata Ltd." is only part of its party\'s name'),                    # what a company is by law tells nothing
    ("Venkta v. Velgonda Traders", 'it has "Venkata" where "Venkta" was given; "Venkta" is only part of its party\'s name')])
def test_a_part_of_a_party_that_many_have_is_only_offered(asked, amiss):
    assert is_offered(asked, VENKATA, amiss, OnlyNames((VENKATA, HC, 2001, []), *MANY))


def test_what_makes_an_accident_unlikely():
    """A rarer word, its own year or one of its reports, a citation of its year or the next, or its own citation."""
    held = OnlyNames((VENKATA, HC, 2001, [("2001 (2) ALD 7", True)]), *MANY)
    for asked in ("Zillapalli v. Velgonda Traders", "Venkata v. Velgonda Traders (2001)", "Venkata v. Velgonda Traders, (2001) 5 ALT 7", "Venkata v. Velgonda Traders, (2002) 5 ALT 7",
                  "Venkata v. Velgonda Traders, 2001 (2) ALD 7"):
        assert held.opened(asked) == VENKATA, asked
    assert about("Zillapalli v. Velgonda Traders", held) == (ONLY,)
    same_year = OnlyNames((VENKATA, HC, 1990, [("1990 (2) ALD 7", True)]), *MANY)
    assert same_year.opened("Venkata v. Velgonda Traders, 1990 (2) ALD 7") == VENKATA
    for asked in ("Venkata v. Velgonda Traders (1990)", "Venkata v. Velgonda Traders, (1990) 5 ALT 7", "Venkata v. Velgonda Traders, (1991) 5 ALT 7"):
        assert same_year.opened(asked) is None, asked


def test_a_word_is_counted_however_the_others_write_it():
    held = OnlyNames(("Subbarao Zillapalli vs Velgonda Traders", HC, 2001, []), *crowd(30, "Subba Rao"), *crowd(30, "", "Velgonda Traders"), *crowd(140))
    assert is_offered("Subbarao v. Velgonda Traders", "Subbarao Zillapalli vs Velgonda Traders", '"Subbarao" is only part of its party\'s name', held)


@pytest.mark.parametrize("name, asked, others", [
    ("Salt Pans Authority Kurnool", "SPA", "Sunanda Pentaiah Ajay"),                  # the first letters of a person's name
    ("Salt Pans Authority Kurnool", "SPA", "Sugar Works Union"),                      # nor those of another body
    ("Spa Goud", "Spa", "Salt Pans Authority"),                                       # nor a name that is not in capitals
    ("Sunanda Pentaiah Ajay Goud", "Sunanda Pentaiah Ajay", "S. P. A."),
    ("Salt Mills Kurnool", "Salt Mills", "S. M.")])                                   # nor two letters
def test_first_letters_stand_for_nothing_but_a_bodys_whole_name(name, asked, others):
    rows = [(f"{name} vs Velgonda Traders", HC, 2001, []), *crowd(30, "", "Velgonda Traders"), *crowd(140)]
    assert OnlyNames(*rows, *crowd(30, others)).opened(f"{asked} v. Velgonda Traders") == rows[0][0]
    assert OnlyNames(*rows, *crowd(30, asked)).opened(f"{asked} v. Velgonda Traders") is None, "thirty that do have it count"


def test_an_initial_tells_nothing():
    rows = [("K. Venkata Zillapalli vs Velgonda Traders", HC, 2001, []), *MANY]
    assert is_offered("K. Venkata v. Velgonda Traders", rows[0][0], '"K. Venkata" is only part of its party\'s name', OnlyNames(*rows))


def test_the_very_name_opens_however_common_its_words_are():
    held = OnlyNames(("Venkata vs State Of A.P.", HC, 2001, []), *crowd(30, "Venkata"), *crowd(30, "", "State Of A.P."), *crowd(140))
    assert held.opened("Venkata v. State of A.P.") == "Venkata vs State Of A.P." and about("Venkata v. State of A.P.", held) == ()


def test_how_often_a_state_would_fit_by_accident():
    """Where the library names no State, or none was given, any may have been meant. What describes a State tells nothing."""
    name = "Venkata Zillapalli vs State Of A.P."
    for others, asked in (("State Of Telangana", "Venkata v. State"), ("State", "Venkata v. State of A.P."), ("State Of A.P.", "Venkata v. State of A.P., Home Department")):
        assert is_offered(asked, name, '"Venkata" is only part of its party\'s name', OnlyNames((name, HC, 2001, []), *crowd(30, "Venkata"), *crowd(30, "", others), *crowd(140)))
    assert OnlyNames((name, HC, 2001, []), *crowd(5, "Venkata"), *crowd(2, "", "State Of Telangana"), *crowd(190)).opened("Venkata v. State") == name


def test_one_party_that_another_body_has_in_its_name_is_only_offered():
    held = OnlyNames(("Venkata Zillapalli vs Kistavva", HC, 2001, []), ("Zillapalli Workers Union vs Dharmoji", HC, 2002, []), *crowd(100))
    assert is_offered("Zillapalli", "Venkata Zillapalli vs Kistavva", '"Zillapalli" is only part of its party\'s name', held)
    assert held.opened("Zillapalli v. Kistavva") == "Venkata Zillapalli vs Kistavva"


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


@pytest.mark.parametrize("nearest, other, asked", [
    ("Boravelli Pentaiah Goud vs Kistavva", "Boravelli Pentaiah Goud Zillapalli vs Kistavva", "Boravelli Pentaiah v. Kistavva"),
    ("G. Mallesham vs State Of A.P.", "Mallesham Goud vs State Of A.P.", "Mallesham v. State of A.P."),
    ("Kaveri Rubber ... vs Velgonda", "Kaveri Rubber Works Kurnool vs Velgonda", "Kaveri Rubber Works v. Velgonda")])
def test_the_nearest_of_several_does_not_open_where_none_has_the_very_name(nearest, other, asked):
    held = OnlyNames((other, HC, 2002, []), (nearest, HC, 2001, []), *crowd(40))
    assert held.opened(asked) is None and held.near(asked) == [nearest, other]


def test_the_very_name_opens_beside_many_lesser_ones_and_the_closest_three_are_named():
    held = OnlyNames(*(("Boravelli Pentaiah" + more + " vs Kistavva", HC, 2001 + at, []) for at, more in enumerate((" Goud Rao Setty Naidu", " Goud Rao Setty", " Goud Rao", " Goud", ""))))
    assert held.opened("Boravelli Pentaiah v. Kistavva") == "Boravelli Pentaiah vs Kistavva"
    assert about("Boravelli Pentaiah v. Kistavva", held) == (f"Other held judgments may fit too: Boravelli Pentaiah Goud vs Kistavva ({HC}, 2004); "
                                                             f"Boravelli Pentaiah Goud Rao vs Kistavva ({HC}, 2003); Boravelli Pentaiah Goud Rao Setty vs Kistavva ({HC}, 2002).",)


def test_the_one_party_that_was_given_may_be_either():
    held = OnlyNames(("Velgonda Goud vs Kistavva", HC, 2001, []), ("Velgonda Pentaiah vs Velgonda", HC, 2002, []), *crowd(10))
    assert held.near("Velgonda") == ["Velgonda Pentaiah vs Velgonda", "Velgonda Goud vs Kistavva"], "the very name first"


def test_judgments_of_the_very_same_title_are_told_apart_by_a_number():
    held = OnlyNames(*[("Zenora Mills vs Velgonda", HC, 1999, [])] * 3)
    titles = [f"Zenora Mills vs Velgonda ({HC}, 1999), number {at} of 3 with this title" for at in (1, 2, 3)]
    assert list(held.find("Zenora Mills v. Velgonda").near) == list(held.find(f"Zenora Mills vs Velgonda ({HC}, 1999)").near) == titles
    assert [held.find(title).case for title in titles] == [one.case for one in held.held]
    assert held.find("ZENORA MILLS V. VELGONDA HIGH COURT OF ANDHRA PRADESH 1999 number 2 of 3 with this title").case == held.held[1].case
    assert list(held.find(titles[0].replace("number 1", "number 9")).near) == list(held.find(titles[0].replace("number 1", "number 0")).near) == titles
    nameless = OnlyNames(*[("... vs ...", HC, 1999, [])] * 2)
    assert nameless.find(f"... vs ... ({HC}, 1999)").near == tuple(f"... vs ... ({HC}, 1999), number {at} of 2 with this title" for at in (1, 2))


def test_a_title_opens_with_other_marks_and_spaces():
    held = OnlyNames(("Dharmoji's Co-operative – Works vs Kistavva", HC, 2001, []), ("Dharmoji's Co-operative – Works & Ors vs Kistavva", HC, 2001, []), *crowd(10))
    for one in held.held[:2]:
        for title in (one.title, one.title.replace("'", "’").replace("-", "–").replace(" ", "  "), one.title.replace("–", "—").upper(), one.title.replace(" vs ", " v. ")):
            assert held.find(title) == held.find(one.title) and held.find(title).case == one.case and about(title, held) == ()


def test_where_more_have_the_words_than_can_be_compared_none_opens_and_a_year_narrows_it():
    turned = [("Velgonda vs Zenora Mills", HC, 1950 + at % 50, []) for at in range(301)]
    first, last = (OnlyNames(*rows) for rows in ([("Zenora Mills vs Velgonda & Ors", HC, 2001, []), *turned], [*turned, ("Zenora Mills vs Velgonda & Ors", HC, 2001, [])]))
    assert first.near("Zenora Mills v. Velgonda") == ["Zenora Mills vs Velgonda & Ors"]
    assert about("Zenora Mills v. Velgonda", first) == ("At least 1 held judgment fits what was given, so none was opened.",)
    assert last.near("Zenora Mills v. Velgonda") == []
    assert about("Zenora Mills v. Velgonda", last) == ("More than 300 held judgments have every word that was given. Not all were compared, and none was opened.",)
    assert first.opened("Zenora Mills v. Velgonda (2001)") == last.opened("Zenora Mills v. Velgonda (2001)") == "Zenora Mills vs Velgonda & Ors"
    assert OnlyNames(*turned[:299], ("Zenora Mills vs Velgonda & Ors", HC, 2001, [])).opened("Zenora Mills v. Velgonda") == "Zenora Mills vs Velgonda & Ors", "300 are compared"


def test_more_than_ten_and_more_than_were_compared():
    held = OnlyNames(*crowd(330, "Venkata", "State Of Telangana"))
    found = held.find("State of Telangana")
    assert len(found.near) == 10 and found.about == ("At least 300 held judgments fit what was given, so none was opened. The 10 closest are given.",)
    one = OnlyNames(*crowd(12, "Venkata", "State Of Telangana"))
    assert one.find("State of Telangana").about == ("12 held judgments fit what was given, so none was opened. The 10 closest are given.",)
    common = OnlyNames(*crowd(1_100, "Venkata", "State Of A.P."))
    assert len(common.near("Venkata v. State of A.P.")) == 10, "though every word is in more names than are looked through for one"


# ------------------------------------------------------------------------------------------------------------------- what NM says of it ---

@pytest.mark.parametrize("asked, said", [
    ("Zenora Cotton Mills v. State of A.P. (W.P. No. 1234 of 1998)", "W.P. No. 1234 of 1998"), ("Zenora Cotton Mills v. State of A.P., decided on 4 May 1999", "decided on 4 May 1999"),
    ("Zenora Cotton Mills v. State of A.P., (1999) 1 ALT 45", "(1999) 1 ALT 45"), ("Zenora Cotton Mills v. State of A.P., MANU/AP/0123/1999", "MANU/AP/0123/1999"),
    ("Zenora Cotton Mills v. State of A.P., AIR 2000 AP 45", "AIR 2000 AP 45"), ("Zenora Cotton Mills v. State of A.P., 1999 APHC 45", "1999 APHC 45")])
def test_what_the_library_has_nothing_to_check_by_is_said(asked, said):
    assert HELD.opened(asked) == ZENORA and about(asked) == (f"The library has nothing to check this against, so it was not checked: {said.strip('()') if 'W.P.' in said else said}.",)


def test_what_cannot_be_checked_of_a_party_is_said():
    asked = "Kommuri Lakshmi Narsimha Murthy v. Boravelli Subba Rao"
    assert HELD.opened(asked) == MURTHY and about(asked) == ('The library names this party "K. Lakshmi Narsimha Murthy", so "Kommuri" was not checked.', ONLY)
    asked = "Zenora Cotton Mills v. State of A.P., Home Department"
    assert HELD.opened(asked) == ZENORA and about(asked) == ('The library names this party "The State Of Andhra Pradesh & Anr", so "Home Department" was not checked.',)
    for cited in ("1999 AIR 5", "AIR 1999 SC 5", "JT 1999 (3) SC 5"):
        asked = f"Rakesh Kumar Tandon v. Sunanda Tandon, {cited}"
        assert HELD.opened(asked) and about(asked) == (f"The library has nothing to check this against, so it was not checked: {cited}.",)


@pytest.mark.parametrize("asked, said", [
    ("Pentakota v. Zillapalli", NONE), ("Kistavva", NONE), ("", "Neither a party nor a citation was given, so no judgment was looked for."),
    ("v.", "Neither a party nor a citation was given, so no judgment was looked for."), ("Zenora " * 200, "What was given is too long to be the name of a judgment.")])
def test_where_nothing_comes_near_nothing_is_offered(asked, said):
    found = HELD.find(asked)
    assert (found.case, found.near, found.about) == (None, (), (said,))


def test_judgments_that_share_too_little_are_not_offered():
    """Half of what was given has to be there, and the rarer a word the more it counts. A State counts for little, a word a letter apart for less than
    the word, and what the library is too short to show for nothing."""
    held = OnlyNames(*crowd(120, "Venkata"), ("Zenora Mills vs Velgonda", HC, 1999, []), ("Ramesh vs State Of A.P.", HC, 2000, []),
                     ("Tariva ... vs Gundappa", HC, 2001, []), ("Boravelli vs Kistavva", HC, 2002, []))
    assert held.near("Venkata Zillapalli v. Pentakota") == [], "a hundred judgments have as much of it"
    assert held.near("Zenora Mills v. Pentakota") == ["Zenora Mills vs Velgonda"]
    assert held.near("Pentakota v. State of A.P.") == held.near("Pentakota v. State of A.P., Home, Revenue and Finance Department") == []
    assert held.near("Rajesh v. Boravelli") == [] and held.near("Ramesh v. Boravelli")[0] == "Ramesh vs State Of A.P."
    assert held.near("Tariva Zillapalli v. Pentakota") == []
    few = OnlyNames(("Kistaiah vs State Of A.P.", HC, 2000, []), ("Zenora vs Velgonda Pentaiah", HC, 2001, []), *crowd(20))
    assert few.near("Pentakota v. State of A.P., Home, Revenue, Finance, Roads, Buildings, Forest and Irrigation Departments") == []
    assert few.near("Q. X. Zenora v. Velgonda Kistavva") == ["Zenora vs Velgonda Pentaiah"], "an initial counts for little too"
    states = OnlyNames(("State Of A.P. vs Union Of India", SC, 2000, []), ("State Of Kerala vs Union Of India", SC, 2001, []), *crowd(20))
    assert states.near("State of A.P. v. State of Karnataka") == ["State Of A.P. vs Union Of India"], "one of two States is half"


def test_where_more_come_equally_near_than_can_be_offered_only_the_nearer_are():
    held = OnlyNames(*crowd(70, "Venkata", year=1990), *crowd(70, "Tariva", year=1990), ("Tariva vs Venkata", HC, 1991, []), ("Zenora vs Kistavva", HC, 1992, [("1992 (2) ALD 7", True)]))
    assert held.near("Venkata v. Tariva") == ["Tariva vs Venkata"]
    assert held.near("Venkata v. Tariva, 1992 (2) ALD 7") == ["Zenora vs Kistavva", "Tariva vs Venkata"], "and whichever is cited"
    assert OnlyNames(*crowd(70, "Venkata"), *crowd(70, "Tariva")).find("Venkata v. Tariva").about == (NONE,)


def test_of_the_first_three_that_are_offered_it_is_said_what_does_not_fit():
    held = OnlyNames(*((f"Zenora Mills vs {other}", HC, 2001, []) for other in ("Velgonda", "Kistavva", "Dharmoji", "Gundappa")), *crowd(40))
    assert len(held.near("Zenora Mills v. Pentakota")) == 4 and [line.rpartition(": ")[2] for line in about("Zenora Mills v. Pentakota", held)[1:]] == [
        '"Pentakota" is not one of its parties.'] * 3


def test_a_name_in_the_librarys_own_letters_fits_however_it_is_read():
    """NM can read no name in "Late Shri". Alone, the judgment opens; beside another that fits what could be read, both are offered."""
    rows = [("Kistavva Pentaiah vs State Of A.P.", HC, 2002, []), ("Late Shri vs The State Of A.P.", HC, 2001, [])]
    alone, both = OnlyNames(rows[1], *crowd(330, "", "Velgonda")), OnlyNames(*rows, *crowd(40))
    letter = OnlyNames(("Zenora Mills P. Works vs Velgonda", HC, 2001, []), ("Zenora Mills (P) vs Velgonda", HC, 2002, []), *crowd(40))
    assert letter.near("Zenora Mills P. v. Velgonda") == ["Zenora Mills (P) vs Velgonda", "Zenora Mills P. Works vs Velgonda"]
    assert alone.opened("Late Shri v. The State of A.P.") == rows[1][0]
    assert both.opened("Late Shri v. The State of A.P.") is None and both.near("Late Shri v. The State of A.P.") == [rows[1][0], rows[0][0]]
    turned = OnlyNames(*[("Velgonda vs Zenora Mills", HC, 1990, [])] * 301, ("Zenora Mills vs Velgonda", HC, 2001, []))
    assert turned.opened("Zenora Mills v. Velgonda") == "Zenora Mills vs Velgonda" and about("Zenora Mills v. Velgonda", turned) == ()


# ------------------------------------------------------------------------------------------------------------------------- how long it takes ---

def test_a_look_up_among_forty_thousand_names_takes_well_under_a_second():
    held = OnlyNames(("Zenora Cotton Mills vs State Of Telangana", HC, 1999, [("(1999) 1 SCC 1", True)]), *crowd(40_000))
    for asked in ("Zenora Cotton Mills v. State of Telangana", "(1999) 1 SCC 1", "Zenura Coton Mills", "Boraddolla", "Boraddolla v. Borakonda", "Borradolla v. Borakanda",
                  "Boraddolla v. Zillapalli", "State", "B. K. v. T.", "Pentakota v. Zillapalli", "a b c d e f g h " * 60, "Bora" * 200, "v. " * 300):
        began = time.perf_counter()
        held.find(asked)
        assert time.perf_counter() - began < 1, asked[:30]
