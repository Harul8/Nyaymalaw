"""An Act opens by its title, by a short name in common use or by a part of its title, if only one held Act fits; and never another Act in its place
(CR-21, FR-12). The titles are those of real Acts, because a short name such as IPC stands for a real one."""
import re
import time

import pytest

from nm.authority_sources.names import act_and_place, act_named, apart, titles_of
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
    yield from (re.sub(r"\b[A-Z]{2,}\b", lambda found: between.join(found[0]) + last, name) for between, last in ((".", "."), (". ", "."), (" ", "")))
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
    assert opened("IT Act (Information Technology Act)") == "The Information Technology Act, 2000"
    assert near("Companies Act (Companies Act)") == ["The Companies Act, 1956", "The Companies Act, 2013"]


# ------------------------------------------------------------------------------------------------------ a provision and its Act in one ---

@pytest.mark.parametrize("said, both", [
    ("section 420 IPC", ("section 420", "IPC")), ("420 IPC", ("420", "IPC")), ("420IPC", ("420", "IPC")), ("S.420 I.P.C.", ("S.420", "I.P.C.")),
    ("u/s 498-A of the IPC", ("u/s 498-A", "the IPC")), ("Indian Penal Code, 1860, section 420", ("section 420", "Indian Penal Code, 1860")),
    ("IPC 420", ("420", "IPC")), ("Section 34 Arbitration and Conciliation Act, 1996", ("Section 34", "Arbitration and Conciliation Act, 1996")),
    ("Article 226 of the Constitution", ("Article 226", "the Constitution")), ("Order 39 Rule 1 CPC", ("Order 39 Rule 1", "CPC")),
    ("section 5 of the said Act", ("section 5", "")), ("34 A & C Act", ("34", "A & C Act")),
    ("Companies Act, 1956", None), ("section 420", None), ("Order 39, Rule 1", None), ("12A", None), ("section 12 of the lease deed", None),
    ("20 rupees", None), ("Tilak Road 12", None), ("", None), ("9" * 2_000, None)])
def test_a_provision_and_its_act_are_read_where_they_are_named_together(said, both):
    assert apart(said) == both


def test_the_act_and_the_provision_are_found_from_one_name():
    found, place = act_and_place("section 420 IPC", HELD)
    assert (HELD[found.act], place) == ("The Indian Penal Code, 1860", "section 420")
    assert act_and_place("Companies Act, 1956", HELD)[1] == "", "a title's year is no section"


def test_no_name_takes_long_to_look_up():
    held = {str(at): f"The {one} {two} (Regulation) Act, {year}" for at, (one, two, year) in enumerate(
        (one, two, year) for one in ("Salt", "Glass", "Paper", "Timber", "Copper", "Cotton", "Marble", "Silver", "Rubber", "Leather")
        for two in ("Works", "Markets", "Exports", "Carriers", "Workers", "Traders", "Mills", "Stores") for year in range(1950, 1971))}
    act_named("Salt", held)
    for asked in ("Glass Works Act, 1960", "Papar Markets Act", "IPC", "section " * 120, "Act (" * 200, "1950 " * 200, "a.b." * 250):
        began = time.perf_counter()
        act_and_place(asked, held)
        assert time.perf_counter() - began < 1, f"{len(held)} Acts, {asked[:20]}"
