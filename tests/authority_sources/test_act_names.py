"""An Act opens by its title, by a short name in common use or by a part of its title, if only one held Act fits; and never another Act in its place
(CR-21, FR-12). The titles are those of real Acts, because a short name such as IPC stands for a real one."""
import re
import time

import pytest

from nm.authority_sources.names import act_and_place, act_named, apart, find_provision, provision_for_a_reader, titles_of
from nm.authority_sources.short_names import SHORT_NAMES

#: Titles in the shape of the library's own: some under both States' names, some held twice under one title, an old name of an Act beside its new
#: one, one that is cut short, one with the year of Hyderabad's calendar, and Acts that only change another.
HELD = {f"ACT_{at:02}": title for at, title in enumerate([
    "The Indian Penal Code, 1860", "The Code Of Criminal Procedure, 1973", "The Code Of Civil Procedure, 1908", "The Constitution Of India",
    "The Negotiable Instruments Act, 1881", "The National Investigation Agency Act, 2008", "The Companies Act, 1956", "The Companies Act, 2013",
    "The Income Tax Act, 1961", "Income-Tax (Appellate Tribunal) Rules, 1963", "The Information Technology Act, 2000",
    "The Prevention Of Corruption Act, 1988", "The Juvenile Justice (Care And Protection Of Children) Act, 2000",
    "The Juvenile Justice (Care And Protection Of Children) Act, 2015", "The Indian Electricity Act, 1910", "The Armed Forces (Special Powers) Act, 1958",
    "The Indian Forest Act, 1927", "The Forest (Conservation) Act, 1980", "Telangana Forest Act, 1967", "Andhra Pradesh Forest Act, 1967",
    "Andhra Pradesh Prisons Development Board Act, 2001", "Telangana Municipalities Act, 2019",
    "Andhra Pradesh Rights In Land And Pattadar Pass Books Act, 1971", "The Telangana Rights In Land And Pattadar Pass Books Act, 2020",
    "The Water (Prevention And Control Of Pollution) Act, 1974", "The Water (Prevention And Control Of Pollution) Act, 1974", "Finance (No. 2) Act, 2014",
    "The Identification Of Prisoners (Application To Hyderabad) Act, 1956", "The Trade Unions (Amendment) Act, 2001", "The Banking Regulation Act, 1949",
    "Banking Companies Act, 1949", "The Public Premises (Eviction Of Unauthorised Occupants) Act, 1971",
    "Telangana Public Premises (Eviction Of Unauthorised Occupants) Act, 1968", "Hyderabad City Police Act, 1348 F", "The Police Act, 1861",
    "The Cigarettes And Other Tobacco Products (Prohibition Of Advertisement And Regulation Of Trade And Commerce, Production, Supply And Distribu",
    "The Foreigners Act, 1946", "The Foreigners Order, 1948", "The Registration Act, 1908", "The Multi State Co-Operative Societies Act, 2002"])}
NONE, NOT_SURE = "The library holds no Act that fits what was given.", "No held Act is sure to fit all that was given, so none was opened."


def library(*titles):
    return {f"ACT_{at:02}": title for at, title in enumerate(titles)}


def opened(asked, held=HELD):
    act = act_named(asked, held).act
    return held[act] if act else None


def near(asked, held=HELD):
    found = act_named(asked, held)
    assert found.act is None, f"{held[found.act]} was opened"
    return titles_of(found.near, held)


# ---------------------------------------------------------------------------------------------------- the checked list of short names ---

#: The library that holds every Act of the list, each under its full title.
LISTED = {f"ACT_{at:03}": titles.split(" | ")[0] for at, (titles, _) in enumerate(SHORT_NAMES)}
SHORT = [(act, name) for act, (_, names) in zip(LISTED, SHORT_NAMES, strict=True) for name in names.split("; ")]


def same_letters(name):
    return re.sub(r"[^a-z]", "", name.casefold()).removesuffix("act")


def called(name):
    """The Acts of the list that go by a name, be it a short one or a title without its year."""
    return {act for act, (titles, names) in zip(LISTED, SHORT_NAMES, strict=True)
            if same_letters(name) in map(same_letters, [*titles.split(" | "), *names.split("; ")])}


def ways_of_writing(name, title):
    """How people write a short name: capitals or none, stops or spaces between the letters, "the", "and" for "&", no "Act", the year."""
    yield from (name, name.lower(), name.upper(), f"the {name}", f"  {name}. ", re.sub(r"\s*&\s*", " and ", name), re.sub(r"\s*&\s*", " & ", name),
                name.replace("-", " "), name.replace("'", "’"))
    for between, last in ((".", "."), (". ", "."), (" ", "")):
        spelt = re.sub(r"\b[A-Z]{2,}\b", lambda found, between=between, last=last: between.join(found[0]) + last, name)
        yield from (spelt, f"the {spelt}")
    if len(same_letters(name)) > 2:
        yield re.sub(r"\s*\bAct$", "", name)
    if year := re.search(r"\d{4}(?: F)?$", title):
        yield from (f"{name}, {year[0]}", f"{name} {year[0]}", f"{name} ({year[0]})")


@pytest.mark.parametrize("act, name", SHORT, ids=[f"{name} of {LISTED[act]}" for act, name in SHORT])
def test_every_short_name_leads_to_its_act_however_it_is_written(act, name):
    """Because it is looked up by its bare letters, before anything is read into them: the "S" of NDPS is no plural."""
    for way in ways_of_writing(name, LISTED[act]):
        found = act_named(way, LISTED)
        assert act in found.fits and act in (found.act, *found.near), way
        assert found.act == act or len(called(name)) > 1, f"{way} is this Act's name alone"
    for way in (f"section 12 {name}", f"s. 12 of the {name}", f"{name}, section 12", f"u/s 12 {name}"):
        found, place = act_and_place(way, LISTED)
        assert act in found.fits and place.endswith("12"), way


def test_a_short_name_opens_nothing_where_the_library_does_not_hold_its_act():
    for act, name in SHORT:
        without = {one: title for one, title in LISTED.items() if one != act}
        found = act_named(name, without)
        assert set(found.fits) <= called(name) - {act}, f"{name} opens {[LISTED[one] for one in found.fits]} in place of {LISTED[act]}"
        said = f'"{name}" stands for ' in " ".join(found.about) and LISTED[act] in " ".join(found.about)
        assert said or found.fits or same_letters(name) == same_letters(LISTED[act]), f"it is not said what {name} stands for"


# ------------------------------------------------------------------------------------------------------ what opens, however it is typed ---

@pytest.mark.parametrize("asked, held", [
    ("IPC", "The Indian Penal Code, 1860"), ("i.p.c.", "The Indian Penal Code, 1860"), ("INDIAN PENAL CODE 1860", "The Indian Penal Code, 1860"),
    ("Penal Code (45 of 1860)", "The Indian Penal Code, 1860"), ("Indian Penal Code (IPC), 1860", "The Indian Penal Code, 1860"),
    ("IPC (Indian Penal Code, 1860)", "The Indian Penal Code, 1860"), ("Cr.P.C.", "The Code Of Criminal Procedure, 1973"),
    ("Code of Criminal Procedure, 2 of 1974", "The Code Of Criminal Procedure, 1973"), ("the Constitution", "The Constitution Of India"),
    ("Indian Companies Act, 1956", "The Companies Act, 1956"), ("Registration Acts, 1908", "The Registration Act, 1908"),
    ("Company Act, 1956", "The Companies Act, 1956"), ("Companies Act (18 of 2013)", "The Companies Act, 2013"), ("Companies Act, 1 of 2014", "The Companies Act, 2013"),
    ("Multi-State Cooperative Societies Act", "The Multi State Co-Operative Societies Act, 2002"), ("Foreigners Act", "The Foreigners Act, 1946"),
    ("City Police Act, 1348 Fasli", "Hyderabad City Police Act, 1348 F"), ("Foreigners Order", "The Foreigners Order, 1948"),
    ("COTPA", HELD["ACT_35"]), ("Cigarettes and Other Tobacco Products (Prohibition of Advertisement and Regulation of Trade and Commerce, Production, Supply and "
                                "Distribution) Act, 2003", HELD["ACT_35"])])
def test_an_act_opens_by_its_title_or_a_short_name_however_it_is_typed(asked, held):
    assert opened(asked) == held


def test_a_name_of_two_or_three_letters_keeps_its_act():
    """NIA may be either Act. "NIA Act" is only the one, and the Negotiable Instruments Act is "NI Act"."""
    assert near("NIA") == ["The Negotiable Instruments Act, 1881", "The National Investigation Agency Act, 2008"]
    assert (opened("NIA Act"), opened("NI Act")) == ("The National Investigation Agency Act, 2008", "The Negotiable Instruments Act, 1881")


@pytest.mark.parametrize("asked, held", [
    ("Electricity Act", "The Indian Electricity Act, 1910"), ("Electricity Act, 1910", "The Indian Electricity Act, 1910"),
    ("Armed Forces Act, 1958", "The Armed Forces (Special Powers) Act, 1958")])
def test_a_part_of_a_title_opens_its_act_where_what_was_left_out_tells_little(asked, held):
    """What the title has in brackets, or "Indian"."""
    assert opened(asked) == held and "What was given is only part of this Act's title. No other held Act fits it." in act_named(asked, HELD).about


@pytest.mark.parametrize("asked, offered", [
    ("Prisons Act", "Andhra Pradesh Prisons Development Board Act, 2001"), ("Income Tax Rules", "Income-Tax (Appellate Tribunal) Rules, 1963"),
    ("Finance Act, 2014", "Finance (No. 2) Act, 2014"), ("Cigarettes and Other Tobacco Products Act", HELD["ACT_35"])])
def test_a_part_of_a_title_that_may_be_another_acts_is_only_offered(asked, offered):
    assert near(asked) == [offered]
    assert act_named(asked, HELD).about == (NOT_SURE, f'{offered}: "{asked.removesuffix(", 2014")}" is only part of its title.')


#: Invented titles: what is asked, what is held, and which of them opens; and what is offered instead, if none does.
SALT, CESS, CONTROL, HOUSING = "The Salt Pans Act, 1960", "The Salt Pans (Cess) Act, 1970", "The Salt Pans Control Act, 1970", "Salt Pans Workers Housing Loans Act, 1971"


@pytest.mark.parametrize("asked, held, there", [
    # What was left out tells little: small words, the State, brackets. The words given stand in the title's order, but for "Act" and the State.
    ("Salt Pans Act", ["The Salt And Pans (Cess) Act, 1970"], CESS.replace("Salt P", "Salt And P")), ("Salt or Pans Act", [CESS], CESS), ("Act on Salt Pans", [CESS], CESS),
    ("Salt Pans Act of Telangana", ["Telangana Salt Pans (Cess) Act, 1970"], "Telangana Salt Pans (Cess) Act, 1970"),
    ("Salt Pans Act", ["The Salt Pans (Cess) Act"], "The Salt Pans (Cess) Act"), ("Salt Amendment Act, 1990", ["The Salt (Cess) Amendment Act, 1990"], "The Salt (Cess) Amendment Act, 1990"),
    ("Salt Act", ["Telangana (Transfer Of Salt Cases) Act, 2019"], None),
    ("Pans Salt Act", [CESS], None), ("Salt (Pans) Act, 1970", [CESS], None), ("Timbr Pans Act", ["The Timber Pans (Cess) Act, 1970"], None), ("A.P. Act, 1995", ["Andhra Pradesh Prohibition Act, 1995"], None),
    # The very title opens, though it is part of another's. With another's year it opens neither.
    ("Salt Pans Act", [SALT, CESS], SALT), ("Salt Pans Act, 1970", [SALT, CESS], None), ("Salt Pans Act, 1960", ["The Salt Pans (Cess) Act"], None),
    # What is only written as one word is no misspelling of another Act's.
    ("Saltpan Act", ["The Salt Pan Act, 1960", "The Saltpen Act, 1970"], "The Salt Pan Act, 1960"),
    ("Saltpan Act", ["Telangana Salt Pan Act, 1960", "Telangana Saltpen Act, 1970"], "Telangana Salt Pan Act, 1960"),
    # An Act of the State opens without the State's name, however else it is written.
    ("Exise Act, 1968", ["Telangana Excise Act, 1968"], "Telangana Excise Act, 1968"), ("Salt (Cess) Act", ["Telangana Salt (Cess) Act, 1968"], "Telangana Salt (Cess) Act, 1968"),
    # The rules for an Act are not the Act, and an Act for the regulation of something is not the regulations.
    ("Salt Pans Regulation Act", ["Salt Pans Regulation Act, 1970", "Salt Pans Regulations, 1970"], "Salt Pans Regulation Act, 1970"),
    ("Salt Pans Regulations", ["Salt Pans Regulation Act, 1970", "Salt Pans Regulations, 1970"], "Salt Pans Regulations, 1970"),
    # Two that are one title but for a small word, or a "The".
    *((title, ["The Salt Societies (Funds) Act, 1996", "Salt Societies (Funds) Act, 1996"], title) for title in ("The Salt Societies (Funds) Act, 1996", "Salt Societies (Funds) Act, 1996")),
    # The State's name in full tells which of the two is meant, though the rest is written otherwise.
    ("Telangana Excises Act, 1968", ["Telangana Excise Act, 1968", "Andhra Pradesh Excise Act, 1968"], "Telangana Excise Act, 1968"),
    ("Excise Act, 1968", ["The Excise Act, 1968", "Telangana Excise Act, 1968"], None),                           # but these are two Acts
    *((f"Salt Funds Act, {year}", ["Salt Fund Act, 1348 F", "Salt Funds Act, 1348 F"], "Salt Funds Act, 1348 F") for year in ("1348 F", "1348F", "1348 Fasli"))])
def test_which_of_the_acts_that_are_held_opens(asked, held, there):
    assert opened(asked, library(*held)) == there


@pytest.mark.parametrize("title", ["The Indian Salt Act, 1970", "The India Salt Act, 1970", "The Salt And Other Act, 1970", "The Prevention Of Salt Act, 1970", "The Prohibition Of Salt Act, 1970",
                                   "The Protection Of Salt Act, 1970", "The Salt (Cess) Act, 1970", "Telangana Salt Act, 1970"])
def test_what_tells_little_may_be_left_out_of_a_title(title):
    assert opened("Salt Act, 1970", {"a": title}) == title


@pytest.mark.parametrize("what", """Amending Amendment Application Continuance Enforcement Extending Extension Inapplicability Modification Repeal Repealing Supplementary Temporary
    Validating Validation Second Third Fourth Fifth No.-2""".split())
def test_what_makes_another_act_of_it_may_not(what):
    title = f"The Salt ({what.replace('-', ' ')}) Act, 1970"
    assert near("Salt Act, 1970", {"a": title}) == [title] and opened(title, {"a": title}) == title


@pytest.mark.parametrize("written", ["A.P. (Telangana Area) Salt Act, 1950", "Andhra Pradesh (T.A.) Salt Act, 1950", "AP (TA) Salt Act", "T.S. Salt Act, 1950", "TS Salt Act", "T.G. Salt Act",
                                     "Telangana Salt Act", "Andhra  Pradesh Salt Act"])
def test_a_state_is_written_in_several_ways(written):
    assert opened(written, {"a": "Andhra Pradesh (Telangana Area) Salt Act, 1950"}) and act_named(written, {"a": "Andhra Pradesh (Telangana Area) Salt Act, 1950"}).about == ()


@pytest.mark.parametrize("asked, held", [
    ("Salt Organization Act", "The Salt Organisation Act, 1970"), ("Salt Authorized Persons Act", "The Salt Authorised Persons Act, 1970"), ("Salt Colonizing Act", "The Salt Colonising Act, 1970"),
    ("Salt Co-operative Societies Act", "The Salt Cooperative Societies Act, 1970"), ("Salt Waqf Act", "The Salt Wakf Act, 1970"), ("Salt Misc. Dues Act", "The Salt Miscellaneous Dues Act, 1970")])
def test_one_word_in_two_spellings_is_no_mistake(asked, held):
    assert opened(asked, {"a": held}) == held and act_named(asked, {"a": held}).about == ()


@pytest.mark.parametrize("number", ["(45 of 1860)", "[45 of 1860]", "(Act 45 of 1860)", "(Act No. 45 of 1860)", "(Central Act 45 of 1860)", "(Telangana Act 45 of 1860)", "(Andhra Pradesh Act 45 of 1860)",
                                    "(A.P. Act No. 45 of 1860)", "(T.S. Act 45 of 1860)", "Act No. 45 of 1860", "No. 45 of 1860", ", 45 of 1860", "(XLV of 1860)", "Act No. XLV of 1860"])
def test_the_number_of_an_act_is_no_part_of_its_name_and_is_not_checked(number):
    found = act_named(f"Indian Penal Code {number}", HELD)
    assert HELD[found.act] == "The Indian Penal Code, 1860" and found.about == (
        f"The library has nothing to check this against, so it was not checked: {'XLV' if 'XLV' in number else 45} of 1860.",)


@pytest.mark.parametrize("asked, held, offered", [
    # Those that have all the words: with the first word that the title is known by, half of them, or one and the State.
    ("Salt Act", ["The Salt Pans Workers Act, 1960", "The Salt Works Traders Act, 1970"], ["The Salt Pans Workers Act, 1960", "The Salt Works Traders Act, 1970"]),
    ("Workers Loans Act", [HOUSING.replace("Housing ", "")], [HOUSING.replace("Housing ", "")]), ("Housing Act", [HOUSING], []),
    ("Telangana Housing Act", [f"Telangana {HOUSING}"], [f"Telangana {HOUSING}"]), ("Housing Act", [f"Telangana {HOUSING}"], []), ("Telangana Housing Act", [HOUSING], []),
    ("Pans Act", [SALT], [SALT]),
    ("Salt Pans Act", ["Telangana Salt Pans Act, 1960", CESS, HOUSING], ["Telangana Salt Pans Act, 1960", CESS]),
    ("Salt Pans Act", ["Telangana Salt Pans Act, 1960", "The Salt Pans Workers Loans Act, 1970"], ["Telangana Salt Pans Act, 1960", "The Salt Pans Workers Loans Act, 1970"]),
    ("Salt Pans Act, 1970", [SALT, CESS], [SALT, CESS]),
    ("the", ["Andhra Pradesh Prohibition Act, 1995", SALT], []), ("Drugs Act", ["The Drugs And Cosmetics Act, 1940", "The Drugs (Control) Act, 1950", "Salt Workers Drugs Fund Act, 1960"],
                                                                  ["The Drugs (Control) Act, 1950", "The Drugs And Cosmetics Act, 1940"]),
    # Or all but one, if two that tell are left, or if that one tells nothing. First those of the year that was given.
    ("Salt Pans Rules", [SALT], [SALT]), ("Salt Rules", ["The Salt Rules Publication Act, 1960"], []), ("Central Housing Act", [HOUSING], []), ("Central Salt Act", ["The Salt Act, 1960"], ["The Salt Act, 1960"]),
    ("Special Provisions Salt Act", ["The Special Provisions Timber Act, 1960"], []),
    ("Prevention of Salt Smuggling Act", ["Prevention Of Salt Theft And Waste Act, 1960"], []),
    ("Salt Pans Levy Act, 1970", [SALT, CONTROL, "The Salt Pans Control Act, 1980"], [CONTROL]), ("Salt Pans Levy Act, 1950", [SALT, CONTROL], [SALT, CONTROL]),
    # Not more than ten, which would tell nothing.
    ("Finance Act", [f"Finance (No. 2) Act, {year}" for year in range(1990, 2000)], [f"Finance (No. 2) Act, {year}" for year in range(1990, 2000)]),
    ("Finance Act", [f"Finance (No. 2) Act, {year}" for year in range(1990, 2001)], [])])
def test_which_of_the_acts_that_are_held_are_offered(asked, held, offered):
    assert near(asked, library(*held)) == offered


@pytest.mark.parametrize("asked, held, said", [
    ("Municipalities Act", ["Telangana Municipalities Act, 2019"], ("This is the only held Act that fits what was given.",)),
    ("Transfer Property Act", ["The Transfer Of Property Act, 1882"], ()), ("Salt Pans, 1960", [SALT], ()), ("Company Act, 1956", ["The Companies Act, 1956"], ()),
    *((asked, ["Salt Pans Regulation Act, 1970", "Salt Pans Regulations, 1970"], ()) for asked in ("Salt Pans Regulation Act", "Salt Pans Regulations")),
    ("Excise Act, 1970", ["Telangana Excise Act, 1968"], (NOT_SURE, "Telangana Excise Act, 1968: it is of 1968, not 1970.")),
    ("Telangana Exise Act, 1968", ["Telangana Excise Act, 1968"], ('"Exise" was read as "Excise".',)),
    ("Excyse Act, 1944", ["The Excise Act, 1944"], ('"Excyse" was read as "Excise".',)), ("Hyderabad Abkaree Act, 1316 F", ["The Hyderabad Abkari Act, 1316 F"], ('"Abkaree" was read as "Abkari".',)),
    ("Salt Pans Evidance Act", ["The Indian Evidence Act, 1872", SALT], (NOT_SURE, f'{SALT}: "Evidance" is not in its title.')),
    ("Income Tax Tribunal Act", ["Income-Tax (Appellate Tribunal) Rules, 1963"], (NOT_SURE, 'Income-Tax (Appellate Tribunal) Rules, 1963: "Act" is not in its title.')),
    ("The Law on Salt Pans Act", [SALT], (NOT_SURE, f'{SALT}: "Law" is not in its title.')),
    ("Salt Amendment Act, 1990", ["The Salt (Cess) Amendment Act, 1991"], (NOT_SURE, 'The Salt (Cess) Amendment Act, 1991: "Salt Amendment Act" is only part of its title; it is of 1991, not 1990.')),
    ("Pans Act", [f"The Pans {what} Act, 1960" for what in ("Fees", "Carts", "Roads", "Tolls Salt")][:1], (NOT_SURE, 'The Pans Fees Act, 1960: "Pans Act" is only part of its title.')),
    # Of the first three only it is said what does not fit.
    ("Pans Act, 1970", [f"The Pans {what} Act, 1960" for what in ("Fees", "Carts", "Roads", "Tolls")],
     (NOT_SURE, *(f'The Pans {what} Act, 1960: "Pans Act" is only part of its title; it is of 1960, not 1970.' for what in ("Fees", "Carts", "Roads"))))])
def test_what_is_said_of_an_act_that_opens_or_is_offered(asked, held, said):
    assert act_named(asked, library(*held)).about == said


def test_a_short_name_opens_an_act_whose_long_title_the_library_cut_short():
    full = next(titles for titles, names in SHORT_NAMES if "COTPA" in names)
    assert len(full) > 150
    for title, opens in ((full, True), (full[:150], True), (full[:135], True), (full[:115], False), (full.replace("2003", "2010"), False), (full.replace("Trade", "Tax"), False),
                         (full.replace(") Act", " And Sale) Act"), True), (full.replace(") Act, 2003", " And Sale) Act, 2010"), False)):
        assert (act_named("COTPA", {"it": title}).act == "it") == opens, title


def test_an_act_that_changes_another_or_applies_it_elsewhere_does_not_open_for_the_other():
    assert near("Trade Unions Act, 1926") == ["The Trade Unions (Amendment) Act, 2001"]
    assert act_named("Trade Unions Act", HELD).about[1:] == ('The Trade Unions (Amendment) Act, 2001: its title has "Amendment", which was not given.',)
    assert near("Identification of Prisoners Act") == ["The Identification Of Prisoners (Application To Hyderabad) Act, 1956"]
    assert opened("Trade Unions (Amendment) Act, 2001") == "The Trade Unions (Amendment) Act, 2001"
    assert opened("Foreigners Act") == "The Foreigners Act, 1946" and opened("Income Tax Act") == "The Income Tax Act, 1961", "nor do the rules for the Act"


def test_the_year_that_was_given_is_the_acts_own():
    assert opened("Companies Act, 1956") == "The Companies Act, 1956" and opened("JJ Act, 2015").endswith("2015")
    for asked, there in (("Companies Act, 2012", ["The Companies Act, 1956", "The Companies Act, 2013"]), ("IPC, 1872", ["The Indian Penal Code, 1860"]),
                         ("Prevention of Corruption Act, 1947", ["The Prevention Of Corruption Act, 1988"])):
        assert near(asked) == there and act_named(asked, HELD).about[0] == NOT_SURE
    assert act_named("IPC, 1872", HELD).about[1:] == ("The Indian Penal Code, 1860: it is of 1860, not 1872.",)
    assert act_named("CrPC, 1898", HELD).about[1:] == ('"CrPC, 1898" stands for Code of Criminal Procedure, 1898.', "The Code Of Criminal Procedure, 1973: it is of 1973, not 1898.")
    assert near("Electricity Act, 2003") == ["The Indian Electricity Act, 1910"]


def test_an_act_of_both_states_opens_under_the_state_that_was_given_and_the_other_is_named():
    assert opened("Telangana Forest Act") == "Telangana Forest Act, 1967"
    assert act_named("Telangana Forest Act", HELD).about == ("Other held Acts may fit too: Andhra Pradesh Forest Act, 1967.",)
    assert near("A.P. Forest Act") == ["Telangana Forest Act, 1967", "Andhra Pradesh Forest Act, 1967"], "Telangana's often still say Andhra Pradesh"
    assert opened("Telangana ROR Act, 1971") == "Andhra Pradesh Rights In Land And Pattadar Pass Books Act, 1971", "of a year before the two States parted"


def test_an_act_made_after_the_two_states_parted_is_only_the_ones():
    assert opened("Telangana Municipalities Act") == opened("Municipalities Act") == "Telangana Municipalities Act, 2019"
    assert near("A.P. Municipalities Act, 2019") == ["Telangana Municipalities Act, 2019"]
    assert act_named("A.P. Municipalities Act, 2019", HELD).about[1] == 'Telangana Municipalities Act, 2019: "A.P." is not in its title.'
    assert "The Telangana Rights In Land And Pattadar Pass Books Act, 2020" not in [opened("A.P. ROR Act"), *near("A.P. ROR Act, 2020")]


# ------------------------------------------------------------------------------------------------------------- what fits several Acts ---

@pytest.mark.parametrize("asked, several", [
    ("Companies Act", ["The Companies Act, 1956", "The Companies Act, 2013"]), ("IT Act", ["The Income Tax Act, 1961", "The Information Technology Act, 2000"]),
    # The closest first: by the words of its title that were not given, and then the shortest.
    ("Forest Act", ["Telangana Forest Act, 1967", "The Indian Forest Act, 1927", "Andhra Pradesh Forest Act, 1967", "The Forest (Conservation) Act, 1980"]),
    # A short name of the one, and the title in brief of the other.
    ("Public Premises Act", ["The Public Premises (Eviction Of Unauthorised Occupants) Act, 1971", "Telangana Public Premises (Eviction Of Unauthorised Occupants) Act, 1968"])])
def test_a_name_that_fits_several_acts_lists_them_and_opens_none(asked, several):
    assert near(asked) == several and act_named(asked, HELD).about == (f"{len(several)} held Acts fit what was given, so none was opened.",)
    assert [opened(title) for title in several] == several, "each opens by the title it is listed under"


def test_one_act_held_under_its_old_name_and_its_new_one():
    assert near("B.R. Act") == ["Banking Companies Act, 1949", "The Banking Regulation Act, 1949"]
    assert opened("Banking Regulation Act") == "The Banking Regulation Act, 1949"
    assert act_named("Banking Regulation Act", HELD).about == ("Other held Acts may fit too: Banking Companies Act, 1949.",)


def test_two_acts_held_under_the_very_same_title_are_told_apart_by_a_number():
    title = "The Water (Prevention And Control Of Pollution) Act, 1974"
    assert near("Water Act") == near(title) == [f"{title}, number 1 of 2 with this title", f"{title}, number 2 of 2 with this title"]
    assert [act_named(one, HELD).act for one in near(title)] == ["ACT_24", "ACT_25"]
    assert act_named(f"{title}, number 3 of 2 with this title", HELD).act is None


def test_no_more_than_ten_are_offered_and_it_is_said_how_many_fit():
    many = {str(year): f"The Finance Act, {year}" for year in range(1990, 2002)}
    found = act_named("Finance Act", many)
    assert len(found.near) == 10 and found.about == ("12 held Acts fit what was given, so none was opened. The 10 closest are given.",)


# --------------------------------------------------------------------------------------------------------------------- misspellings ---

@pytest.mark.parametrize("asked, held, said", [
    ("Indian Penel Code", "The Indian Penal Code, 1860", '"Penel" was read as "Penal".'),                         # another vowel
    ("Copmanies Act, 2013", "The Companies Act, 2013", '"Copmanies" was read as "Companies".'),                   # two letters changed places
    ("Negotiable Instrments Act", "The Negotiable Instruments Act, 1881", '"Instrments" was read as "Instruments".'),
    ("Prevention of Corupption Act, 1988", None, None),                                                           # two letters wrong
    ("Registrasion Act", "The Registration Act, 1908", '"Registrasion" was read as "Registration".')])             # a consonant in a long word
def test_a_small_misspelling_is_put_right_and_said(asked, held, said):
    assert opened(asked) == held and (said is None or act_named(asked, HELD).about == (said,))


def test_a_letter_that_may_make_another_word_is_not_put_right():
    assert near("Cout Fees Act", {"a": "The Court Fees Act, 1870"}) == ["The Court Fees Act, 1870"], "four letters are too few"
    assert near("Policy Act") == ["The Police Act, 1861"]
    assert act_named("Policy Act", HELD).about == (NOT_SURE, 'The Police Act, 1861: it has "Police" where "Policy" was given.')
    assert near("Forest Tax Act") == [] and near("Gorest Act, 1927") == [], "its first letter is taken as it is"


def test_a_short_name_that_is_misspelt_is_put_right():
    held = {"a": "The Securitisation And Reconstruction Of Financial Assets And Enforcement Of Security Interest Act, 2002"}
    assert act_named("SARFASI Act", held).act == "a" and act_named("SARFASI Act", held).about == ('"SARFASI" was read as "SARFAESI".',)


# ------------------------------------------------------------------------------------------------------------------ what NM says of it ---

@pytest.mark.parametrize("asked, said", [
    ("Motor Vehicles Act", (NONE,)),
    ("POTA", (NONE, '"POTA" stands for Prevention of Terrorism Act, 2002.')),
    ("XYZ Act", (NONE, 'If "XYZ Act" is a short name, NM does not know it, and the Act may be held under its full title.')),
    ("Zenora Mines Act (12 of 1999)", (NONE, "The library has nothing to check this against, so it was not checked: 12 of 1999.")),
    ("Corruption of Mines Act", (NONE,)), ("x" * 2_000, (NONE,))])
def test_where_no_held_act_comes_near_nothing_is_offered(asked, said):
    found = act_named(asked, HELD)
    assert (found.act, found.near, found.about) == (None, (), said)


@pytest.mark.parametrize("word", """act adhiniyam and by central code for general in India Indian law new of on or order ordinance provisions regulations rules sanhita scheme special
    state to union with Telangana""".split())
def test_one_word_beside_those_that_every_title_may_have_can_be_a_short_name(word):
    assert act_named(f"XYZ {word}", {}).about == (NONE, f'If "XYZ {word}" is a short name, NM does not know it, and the Act may be held under its full title.')
    assert act_named(f"XYZ Salt {word}", {}).about == (NONE,)


def test_what_cannot_be_checked_is_said():
    assert act_named("Indian Penal Code (45 of 1860)", HELD).about == ("The library has nothing to check this against, so it was not checked: 45 of 1860.",)
    assert act_named("Constitution of India, 1950", HELD).about == ("The library has nothing to check this against, so it was not checked: 1950.",)
    assert act_named("IPC (as amended)", HELD).about == ("The library has nothing to check this against, so it was not checked: as amended.",)


def test_the_acts_that_have_all_the_words_but_one_are_offered():
    assert near("Negotiable Instruments Amendment Act") == ["The Negotiable Instruments Act, 1881"]
    assert act_named("Negotiable Instruments Bill Act", HELD).about == (NOT_SURE, 'The Negotiable Instruments Act, 1881: "Bill" is not in its title.')
    assert near("Forest Produce Act") == [], "one word of an Act, and another that is not in it, tell too little"


def test_an_act_that_is_named_twice_has_both_names():
    found = act_named("CrPC (Indian Penal Code)", HELD)
    assert found.act is None and set(titles_of(found.near, HELD)) == {"The Code Of Criminal Procedure, 1973", "The Indian Penal Code, 1860"}
    assert found.about == ('"CrPC" and "Indian Penal Code" are not the same Act, so none was opened.',)
    for name in ("IT Act (Information Technology Act)", "Information Technology Act (IT Act)"):
        assert opened(name) == "The Information Technology Act, 2000" and act_named(name, HELD).about == ()
    companies = ["The Companies Act, 1956", "The Companies Act, 2013"]
    assert near("Companies Act (Companies Act)") == companies and act_named("Companies Act (Companies Act)", HELD).about == ("2 held Acts fit what was given, so none was opened.",)
    assert near("Companies Act (IPC)") == ["The Indian Penal Code, 1860", *companies]


def test_an_act_opens_by_two_names_that_only_it_has_both_of():
    held = library(CESS, "The Salt Pans (Fees) Act, 1970", "The Salt Works Cess Act, 1970")
    assert len(near("Salt Pans Act", held)) == len(near("Salt Cess Act", held)) == 2
    assert opened("Salt Pans Act (Salt Cess Act)", held) == CESS and act_named("Salt Pans Act (Salt Cess Act)", held).about == ("This is the only held Act that fits what was given.",)


def test_what_stands_in_brackets_after_a_name():
    """It may be the name's other half, or another name that NM does not know, or say that another Act is meant."""
    assert opened("Companies Act (Salt), 1956") == "The Companies Act, 1956"
    assert act_named("Companies Act (Salt), 1956", HELD).about == ("The library has nothing to check this against, so it was not checked: Salt.",)
    assert near("Companies Act (as amended)") == ["The Companies Act, 1956", "The Companies Act, 2013"]
    assert act_named("Companies Act (as amended)", HELD).about == ("2 held Acts fit what was given, so none was opened.",
                                                                   "The library has nothing to check this against, so it was not checked: as amended.")
    assert near("Zenora Book (IPC)") == ["The Indian Penal Code, 1860"] and act_named("Zenora Book (IPC)", HELD).about == (NOT_SURE,)
    assert near("Zenora Book (Companies Act)") == ["The Companies Act, 1956", "The Companies Act, 2013"]
    assert near("Zenora Book (Prisons Act)") == ["Andhra Pradesh Prisons Development Board Act, 2001"]
    assert near("Housing (Loans)", {"a": HOUSING}) == [HOUSING], "half of a title's words are more than either alone"
    held = {"a": SALT, "b": "The Salt Pans Act (Hyderabad), 1960"}
    assert act_named(held["b"], held).act == "b" and act_named(held["b"], held).about == ()
    assert opened("Salt Pans Act (Amendment), 1960", {"a": SALT}) is None


# ------------------------------------------------------------------------------------------------------ a provision and its Act in one ---

@pytest.mark.parametrize("said, both", [
    ("section 420 IPC", ("section 420", "IPC")), ("420 IPC", ("420", "IPC")), ("420IPC", ("420", "IPC")), ("S.420 I.P.C.", ("S.420", "I.P.C.")),
    ("u/s 498-A of the IPC", ("u/s 498-A", "the IPC")), ("Indian Penal Code, 1860, section 420", ("section 420", "Indian Penal Code, 1860")),
    ("IPC 420", ("420", "IPC")), ("Section 34 Arbitration and Conciliation Act, 1996", ("Section 34", "Arbitration and Conciliation Act, 1996")),
    ("Article 226 of the Constitution", ("Article 226", "the Constitution")), ("Order 39 Rule 1 CPC", ("Order 39 Rule 1", "CPC")),
    ("section 5 of the said Act", ("section 5", "")), ("34 A & C Act", ("34", "A & C Act")), ("section 115BBE of the Income Tax Act", ("section 115BBE", "the Income Tax Act")),
    *((f"section 5 of the Salt Pans {what}", ("section 5", f"the Salt Pans {what}")) for what in ("Act", "Code", "Adhiniyam", "Sanhita", "Ordinance", "Rules", "Regulations", "Order", "Scheme")),
    ("section 100 of 1908 CPC", ("section 100", "of 1908 CPC")), ("Salt Pans Act 12", None), ("the said Act 12", None),
    ("Companies Act, 1956", None), ("section 420", None), ("Order 39, Rule 1", None), ("12A", None), ("section 12 of the lease deed", None),
    ("20 rupees", None), ("Tilak Road 12", None), ("", None), ("9" * 2_000, None)])
def test_a_provision_and_its_act_are_read_where_they_are_named_together(said, both):
    assert apart(said) == both


PLACES = ["section 5", "sections 5", "sec. 5", "secs. 5, 6", "s. 5", "ss. 5 & 6", "u/s 5", "u / ss. 5", "article 5", "articles 5", "art. 5", "arts. 5", "rule 5", "rules 5", "r. 5",
          "regulation 5", "regulations 5", "reg. 5", "regs. 5", "schedule 5", "schedules 5", "sch. 5", "paragraph 5", "paragraphs 5", "para 5", "paras 5", "5", "5A", "5-A", "5 A", "5(1)(b)",
          "section 5 Part II", "section 5, Part 2", "sections 5/6", "sections 5 and 6", "section 5 or 6", "sections 5 to 9", "section 5 r/w 6", "section 5 read with 6",
          "Order XXI Rule 5", "Order 21, Rules 5", "O. 21 R. 5", "O. XXI-A r. 5", "Order 21 A Rule 5"]


@pytest.mark.parametrize("place", PLACES)
def test_each_way_of_naming_a_provision_is_read_before_an_act_and_after_it(place):
    for said in (f"{place} IPC", f"{place}, IPC", f"{place} of IPC", f"{place} in IPC", f"{place} under IPC", f"under {place} IPC"):
        assert apart(said) == (place, "IPC"), said
    if place != "5 A":
        assert apart(f"IPC, {place}") == apart(f"IPC ({place})") == (place, "IPC")
    assert apart(place) is apart(f"under {place}") is None, "a provision alone names no Act"


@pytest.mark.parametrize("place", [one for one in PLACES if not re.search("[69]", one)])
def test_each_way_of_naming_one_provision_finds_it(place):
    there = ("Schedule_5" if "sch" in place else f"Order_21{'A' if 'A' in place else ''}_Rule_5" if place[0] == "O" else "5A" if place[-1] == "A" else "5")
    assert find_provision(place, ["5", "5A", "6", "Order_21_Rule_5", "Order_21A_Rule_5", "Schedule_5"]) == (there, [])


@pytest.mark.parametrize("what", ["the said Act", "the above Act", "the aforesaid Act", "the same Act", "such Act", "that Act", "this Act", "the Act", "the Code"])
def test_an_act_that_is_only_pointed_at_is_not_named(what):
    assert apart(f"section 5 of {what}") == ("section 5", "")


@pytest.mark.parametrize("said", ["1st Salt Act", "2nd Salt Act", "3rd Salt Act", "4th Salt Act"])
def test_a_number_that_counts_is_no_provision(said):
    assert apart(said) is None


@pytest.mark.parametrize("asked", ["section 304, Part II", "section 304 part 2", "304 Part I"])
def test_a_part_of_a_section_is_read_with_the_whole_of_it(asked):
    assert find_provision(asked, ["304", "304A", "305"]) == ("304", [])


@pytest.mark.parametrize("asked, held, there, offered", [
    *((f"Order {roman} Rule 1", ["Order_9_Rule_1", "Order_47_Rule_1", "Order_51_Rule_1", "Order_110_Rule_1"], f"Order_{number}_Rule_1", []) for roman, number in (
        ("IX", 9), ("XLVII", 47), ("LI", 51), ("CX", 110))),
    ("Order 21 Rule 97A", ["Order_21_Rule_97", "Order_21_Rule_97A"], "Order_21_Rule_97A", []),
    ("Schedule 2", ["2", "Schedule_1"], None, ["2"]),                                      # the Act has Schedules, so its section 2 is not meant
    ("section 12", ["11", "12A", "Order_3_Rule_12"], None, ["12A", "Order_3_Rule_12"]), ("5A", ["5A", "5-A", "5AB"], None, ["5A", "5-A"]),
    ("section 1", [f"1{letter}" for letter in "ABCDEFGHIJKL"], None, [f"1{letter}" for letter in "ABCDEFGHIJ"])])
def test_a_provision_opens_by_its_number_or_those_near_it_are_offered(asked, held, there, offered):
    assert find_provision(asked, held) == (there, offered)


@pytest.mark.parametrize("key, title, said", [
    ("226", "The Constitution Of India", "Article 226"), ("7", "The Salt Pans Rules 1960", "rule 7"), ("7", "The Salt Pans Regulations 1960", "regulation 7"),
    ("7", "The Salt Pans Order 1960", "paragraph 7"), ("7", "The Salt Pans Scheme 1960", "paragraph 7"), ("12A", SALT, "section 12A"), ("Order_39_Rule_1", SALT, "Order 39, Rule 1"),
    ("Schedule_1_part_2", SALT, "Schedule 1, part 2"), ("Text", SALT, "its text"), ("Text_part_2", SALT, "its text, part 2")])
def test_a_provision_is_called_as_its_act_calls_it(key, title, said):
    assert provision_for_a_reader(key, title) == said


def test_the_act_and_the_provision_are_found_from_one_name():
    found, place = act_and_place("section 420 IPC", HELD)
    assert (HELD[found.act], place) == ("The Indian Penal Code, 1860", "section 420")
    assert act_and_place("Companies Act, 1956", HELD)[1] == "", "a title's year is no section"
    cut = {"a": "The Cigarettes And Other Tobacco Products (Prohibition Of Advertisement And Regulation Of Trade And Commerce, Production, Supply And Distribution) Act, 200"}
    assert (act_and_place(cut["a"], cut)[0].act, act_and_place(cut["a"], cut)[1]) == ("a", ""), "nor is what is left of a year"


def test_no_name_takes_long_to_look_up():
    held = {str(at): f"The {one} {two} (Regulation) Act, {year}" for at, (one, two, year) in enumerate(
        (one, two, year) for one in ("Salt", "Glass", "Paper", "Timber", "Copper", "Cotton", "Marble", "Silver", "Rubber", "Leather")
        for two in ("Works", "Markets", "Exports", "Carriers", "Workers", "Traders", "Mills", "Stores") for year in range(1950, 1971))}
    act_named("Salt", held)
    for asked in ("Glass Works Act, 1960", "Papar Markets Act", "IPC", "section " * 120, "Act (" * 200, "1950 " * 200, "a.b." * 250):
        began = time.perf_counter()
        act_and_place(asked, held)
        assert time.perf_counter() - began < 1, f"{len(held)} Acts, {asked[:20]}"
