"""How far one party's name is borne out by another's, word by word: what is the same in two ways of writing, what is not there, and what the library's
name is too short to show (FR-12). Whether a judgment then opens is tested in `test_case_names.py`. Every name here is invented."""
import pytest

from nm.authority_sources.parties import compare, one_letter, party


def told(given, held, letters=()):
    """What there is to say of a party that was given, beside a held one, in the words that were given. Nothing, if both are the same."""
    one, other = party(given), party(held)
    found = compare(one, other, frozenset(letters))
    said = {"lacks": one.as_said(found.lacks), "unseen": one.as_said(found.unseen), "described": one.as_said(found.described), "further": found.further,
            "initials": found.initials, "another": found.another, "otherwise": {one.as_said([place]): word for place, word in found.otherwise.items()}}
    return {what: words for what, words in said.items() if words}


SAME = [
    # A person: titles, initials, spacing and order.
    ("Smt. V. Kistamma", "V Kistamma"), ("Kistamma V.", "V. Kistamma"), ("Dr. (Mrs.) Kistamma, W/o Pentaiah", "Kistamma"), ("K. V.", "K. V."),
    ("Subbarao Boravelli", "Boravelli Subba Rao"), ("Boravelli Subba Rao", "Boravelli Subbarao"), ("KV Tarakaiah", "K. V. Tarakaiah"),
    ("Venkatasubbarao Boravelli", "Boravelli Venkata Subba Rao"), ("Venkata Subba Rao", "Venkatasubbarao"), ("Kistaiah's", "Kistaiah’s"),
    ("KVSR Tarakaiah", "K.V.S.R. Tarakaiah"), ("K.V.S.R. Tarakaiah", "KVSR Tarakaiah"), ("Sivavenkatasubbarao", "Siva Venkata Subba Rao"), ("Siva Venkata Subba Rao", "Sivavenkatasubbarao"),
    ("Dharmoji", "Dharmoji (Died) Per L.Rs."), ("L.Rs. of Dharmoji", "Dharmoji (Dead) By Lrs. & Ors"), ("Dharmoji alias Dhanna", "Dharmoji @ Dhanna"),
    ("Pullamma", "Dharmoji & Pullamma"), ("Pullamma and Dharmoji", "Dharmoji & Pullamma"), ("Dharmoji & others", "Dharmoji And 3 Ors."), ("Another", "Another"),
    ("Velgonda Pentaiah", "Velgonda Pentaiah ..."), ("Dharmoji Velgonda Etc. Etc", "Dharmoji Velgonda"),
    # One name in two English spellings.
    ("Laxmi", "Lakshmi"), ("Moorthy", "Murthy"), ("Ramayya", "Ramaiah"), ("Ramaia", "Ramaiah"), ("Sreenivasa", "Srinivasa"), ("Choudary", "Chowdhary"), ("Chaudary", "Chowdhary"), ("Josephe", "Joseph"),
    # The one that is nearest of several persons.
    ("Pullamma Velgonda", "Pullamma Borapalli & Pullamma Velgonda"), ("P. Velgonda", "Velgonda & P. Velgonda"), ("Ramesh Velgonda", "Rakesh Velgonda & Ramesh Velgonda"),
    # A company, with what it is by law or without.
    ("Zenora Mills Pvt. Ltd.", "Zenora Mill"), ("M/s Zenora Mills", "Messrs. Zenora Mills (P) Limited"), ("Zenora Ltd. Mills", "Zenora Mills"), ("Zenora Mills", "Zenora Ltd. Mills"),
    ("Zenora Industry", "Zenora Industries"), ("Zenora Coop. Society", "Zenora Co-operative Society"), ("Zenora Co-op Society", "Zenora Cooperative Society"),
    ("Zenora (I) Ltd", "Zenora India Limited"), ("Zenora Assn.", "Zenora Association"), ("Saltpans Corporation", "Salt Pans Corporation"), ("Salt Pans Corpn.", "Saltpans Corporation"),
    # An office, a State or the Union.
    ("State of A.P.", "The State Of Andhra Pradesh, Rep. By Its Secretary"), ("Govt. of Andra Pradesh", "State Of Andhra Pradesh"), ("Karnataka", "State Of Karnataka"),
    ("State of Karnatka", "The State Of Karnataka"), ("Government of Himachal", "State Of Himachal Pradesh"), ("State of T.N.", "State Of Tamilnadu"),
    ("State of Telangana", "State"), ("State", "State Of Telangana"), ("State of Delhi", "State (Nct Of Delhi)"), ("State (Delhi), Home Department", "State Of Delhi, Home Department"), ("State of A.P.", "State Of A.P., Home Department"),
    ("Government of India", "Union Of India (Uoi)"), ("Central Government", "UOI"), ("Union of India (UOI), Ministry of Railways", "Union Of India, Ministry Of Railways"),
    ("Union of India Ministry of Railways", "Union Of India, Ministry Of Railways"), ("A.P. State Salt Pans Corporation", "Andhra Pradesh State Salt Pans Corporation"),
    ("Salt Pans Corporation of A.P.", "Salt Pans Corporation, Andhra Pradesh"), ("M.V. Salt Works", "M V Salt Works"), ("Zenora Mills, India", "Zenora Mills India"),
    # "Of India" after two words more tells nothing, and a name that was cut short there is whole.
    ("Salt Pans Corporation", "Salt Pans Corporation Of India"), ("Salt Pans Corporation of India", "Salt Pans Corporation ..."),
    # The first letters of a body's name, on either side.
    ("S.P.A.I.", "Salt Pans Authority Of India"), ("Salt Pans Authority of India", "S.P.A.I. Ltd"), ("S.P.A.I. Staff Union", "Salt Pans Authority Of India Staff Union"),
    ("Salt Pans Authority of India", "Spai"), ("Salt Authority of India", "Sai"), ("Salt Pans Industry", "S.P.I."), ("Salt Pans Industry Staff Union", "SPI Staff Union"),
    ("Salt Pans Industry Kistna", "Spik"), ("S.P.A.I.", "Salt Pans Authority ..."),
    ("SPAI", "S.P.A.I."), ("S.P.A.I.", "SPAI"), ("SPAI Staff Union", "S.P.A.I. Staff Union"), ("S.P.A.I. Staff Union", "SPAI Staff Union"), ("AP SPC", "A.P.S.P.C."), ("A.P.S.P.C.", "AP SPC")]


@pytest.mark.parametrize("given, held", SAME)
def test_one_party_in_two_ways_of_writing_is_the_same(given, held):
    assert told(given, held) == {}


@pytest.mark.parametrize("given, held, said", [
    # Another person.
    ("Kistamma", "Pullamma", {"lacks": "Kistamma"}), ("V. Kistamma", "V. Pullamma", {"lacks": "V Kistamma"}), ("K. Venkanna", "T. Venkanna", {"lacks": "K"}),
    ("Another", "Velgonda", {"lacks": "Another"}), ("Through Kistaiah", "Velgonda", {"lacks": "Through Kistaiah"}), ("Velgonda K.", "Kommuri Velgonda", {"lacks": "K"}),
    ("Shah Velgonda", "Sah Velgonda", {"lacks": "Shah"}), ("Kotha Velgonda", "Kota Velgonda", {"otherwise": {"Kotha": "kota"}}), ("Velgonda", "Velgondi", {"otherwise": {"Velgonda": "velgondi"}}),
    ("Ram Velgonda", "Raj Velgonda", {"lacks": "Ram"}), ("Zenora Pentaiah", "Zelira Pentaiah", {"lacks": "Zenora"}), ("Sona Velgonda", "Soni Velgonda", {"otherwise": {"Sona": "soni"}}),
    ("Dharmoji & Zillapalli", "Dharmoji", {"lacks": "Zillapalli"}), ("Zillapalli & Dharmoji", "Dharmoji & Ors", {"lacks": "Zillapalli"}),
    ("Dharmoji & Ramesh Zillapalli", "Dharmoji & Ramesh Velgonda", {"lacks": "Zillapalli"}), ("Pentaiah", "", {"lacks": "Pentaiah"}), ("Pentaiah", "K. ...", {"lacks": "Pentaiah"}),
    ("Velgonda Pentaiah", "Velgonda Zillapalli ...", {"lacks": "Pentaiah"}), ("Pentaiah Velgonda", "Velgonda ...", {"lacks": "Pentaiah"}),
    # An initial where another stands, or on the other side of the name, or for one of several words.
    ("Velgonda Rao", "R. Velgonda", {"lacks": "Rao"}), ("Subba Rao Kommuri", "K. Subbarao", {"lacks": "Kommuri"}), ("Subbarao Kommuri", "K. Subba Rao", {"lacks": "Kommuri"}),
    ("Kommuri Pentaiah Velgonda", "Pentaiah K. Velgonda", {"lacks": "Kommuri"}), ("Kommuri Pentaiah Rakesh", "Pentaiah K. Ramesh", {"lacks": "Kommuri", "otherwise": {"Rakesh": "ramesh"}}),
    ("Kommuri Velgonda", "K. Velgonda Pentaiah", {"lacks": "Kommuri"}),
    # Another body, although it has some of the words, or all of them in another order.
    ("Kaveri Rubber Traders Ltd", "Kaveri Rubber Industries", {"lacks": "Traders"}), ("Zenora Cotton Traders Kurnool", "Zenora Cotton Mills, Kurnool", {"lacks": "Traders"}),
    ("Rubber Kaveri Industries", "Kaveri Rubber Industries", {"another": True}), ("Zenora Cotton Kurnool", "Zenora Cotton Mills, Kurnool", {"another": True}),
    ("Kaveri Rubber Traders", "Kaveri Rubber Industries ...", {"lacks": "Traders"}), ("Velgonda State Traders", "Velgonda State Works", {"lacks": "Traders"}), ("Jute Mills", "Zenora Cotton and Jute Mills", {"another": True}),
    ("Kaveri Rubber Traders", "Kaveri Rubber And Ors. ...", {"lacks": "Traders"}), ("Zenora Mills Union", "Zenora Mills & Ors", {"lacks": "Union"}),
    ("Zenora Mills, Velgonda Mills", "Zenora Mills", {"lacks": "Velgonda"}), ("Andhra Pradesh Salt Bank", "Andhra Salt Bank", {"lacks": "Pradesh"}),
    ("ABC Mills", "Appaiah Buchaiah Chennaiah Mills", {"lacks": "ABC"}), ("S.B. Velgonda Bank", "Salt Board Velgonda Bank", {"lacks": "S B"}), ("Salt Pans Industry", "Spi", {"lacks": "Salt Pans Industry"}),
    ("SPAI", "Salt Pans Authority Of India", {"lacks": "SPAI"}), ("S.B.A.I.", "Salt Bank ...", {"lacks": "S B A I"}), ("S.P.A.I.", "Salt Pans Authority", {"lacks": "S P A I"}),
    # Its workers' union is another body, whichever of the two was given.
    ("Kaveri Rubber Industries", "Kaveri Rubber Industries Workers Union", {"another": True}),
    ("Kaveri Rubber Industries Staff Union", "Kaveri Rubber Industries ...", {"another": True, "unseen": "Staff Union"}),
    # Another State, or one that stands only as an office's place; and a person who holds an office is not the office at that place.
    ("State of A.P.", "State Of Karnataka", {"lacks": "State of A.P."}), ("State of Karnataka", "Velgonda, Karnataka", {"lacks": "State of Karnataka"}), ("State of Karnataka", "State (Nct Of Delhi)", {"lacks": "State of Karnataka"}),
    ("State of A.P.", "Regional Manager, State Of A.P.", {"lacks": "State of A.P."}), ("State", "Velgonda", {"lacks": "State"}), ("Velgonda", "State", {"lacks": "Velgonda"}),
    ("Himachal", "State Of Himachal Pradesh", {"lacks": "Himachal"}), ("State of A.P., Home Department", "State Of A.P., Irrigation Department", {"lacks": "Home"}),
    ("State of Delhi, Home Department", "State (Delhi), Irrigation Department", {"lacks": "Home"}),
    ("Regional Manager, Velgonda", "Velgonda, Regional Manager", {"another": True}), ("Velgonda, Regional Manager", "Regional Manager, Velgonda", {"another": True})])
def test_another_party_is_not_the_same(given, held, said):
    assert {what: words for what, words in told(given, held).items() if what not in ("further", "initials")} == said


@pytest.mark.parametrize("those", "Association Creditors Employees Federation Pensioners Samithi Samiti Sangh Sangham Shareholders Society Staff Union Workers Workmen".split())
def test_those_who_belong_to_a_body_are_another_party(those):
    assert told("Zenora Mills", f"Zenora Mills {those}") == {"further": 1, "another": True}


@pytest.mark.parametrize("given, held, said", [
    ("Velgonda", "K. V. Velgonda", {"initials": 2}), ("K. Velgonda", "Kommuri Velgonda", {"initials": 1}), ("Velgonda", "K. Pentaiah Velgonda", {"further": 1, "initials": 1}),
    ("Pentaiah", "Pentaiah Velgonda Goud", {"further": 2}), ("Bank", "Bank Of India", {"further": 1}), ("Zenora Mills", "Zenora Mills Kurnool", {"further": 1}),
    ("Regional Manager, Kurnool", "Regional Manager, Zenora Salt Pans Corporation, Kurnool", {"further": 4}),
    ("Regional Manager, Kurnool", "Regional Manager, Zenora, Salt Pans Corporation, Kurnool", {"further": 4}),
    ("Regional Manager Salt Pans Corporation Kurnool", "Regional Manager, Zenora, Salt Pans Corporation, Kurnool", {"further": 1}),
    ("Salt Pans Corporation, Kurnool", "Salt Pans Corporation Zenora Works, Kurnool", {"further": 2}),
    ("Regional Manager, Karnataka", "Regional Manager, Karnataka Salt Pans Corporation", {"further": 3})])
def test_how_much_more_the_held_name_has(given, held, said):
    assert told(given, held) == said


@pytest.mark.parametrize("given, held, said", [
    # An initial that the held name lacks, or a word that it has only as an initial.
    ("K. Velgonda", "Velgonda", {"unseen": "K"}), ("Kommuri Velgonda", "K. Velgonda", {"unseen": "Kommuri"}), ("Velgonda Raj", "Velgonda R", {"unseen": "Raj"}),
    ("Appaiah Pentaiah Velgonda", "A. P. Velgonda", {"unseen": "Appaiah Pentaiah"}), ("Kommuri Subba Rao", "K. Subbarao", {"unseen": "Kommuri"}),
    ("Dharmoji & Ramaiah Velgonda", "Dharmoji & R. Velgonda", {"unseen": "Ramaiah"}),
    # Beyond where the library cut it, or among its "& Ors".
    ("Velgonda Pentaiah", "Velgonda ...", {"unseen": "Pentaiah"}), ("Kommuri Velgonda Pentaiah", "K. Velgonda ...", {"unseen": "Kommuri Pentaiah"}),
    ("Dharmoji & Zillapalli", "Dharmoji & Ors", {"unseen": "Zillapalli"}), ("Kaveri Rubber Industries Works Ltd", "Kaveri Rubber Industries ...", {"unseen": "Works"}),
    ("Zenora Mills, Velgonda Mills", "Zenora Mills & Ors", {"unseen": "Velgonda Mills"}), ("Salt Corporation of India", "Salt Corporation ...", {"unseen": "India"}),
    # What describes a State.
    ("State of A.P., Home Department", "State Of A.P.", {"described": "Home Department"})])
def test_what_the_held_name_is_too_short_to_show(given, held, said):
    assert told(given, held) == said


@pytest.mark.parametrize("given, held, apart", [
    ("Ramsh Velgonda", "Ramesh Velgonda", {"Ramsh": "ramesh"}), ("Zenroa", "Zenora", {"Zenroa": "zenora"}), ("Zenora Coton Mills", "Zenora Cotton Mills", {"Coton": "cotton"}),
    ("P. Appa Rao", "P. Appa Ra", {"Rao": "ra"}), ("Zenora Salt Corporation", "Zenora Salt Corporati", {"Corporation": "corporati"}), ("Appa Raoji", "Appa Rao", {"Raoji": "rao"}),
    ("Dharmoji & Rakesh Velgonda", "Dharmoji & Ramesh Velgonda", {"Rakesh": "ramesh"})])
def test_a_word_that_is_a_letter_apart_or_lost_its_end(given, held, apart):
    assert told(given, held) == {"otherwise": apart}


@pytest.mark.parametrize("given, held, how", [
    ("coton", "cotton", "slip"), ("rameesh", "ramesh", "slip"), ("zenroa", "zenora", "slip"), ("zenura", "zenora", "vowel"),
    # Another consonant is another name, and so is another beginning or end, or any other letter in a word of four.
    ("rajesh", "ramesh", "names"), ("gamesh", "ramesh", "names"), ("asaiah", "esaiah", "names"), ("amesh", "ramesh", "names"), ("armesh", "ramesh", "names"), ("rames", "ramesh", "names"),
    ("ramana", "ramani", "names"), ("davi", "devi", "names"), ("rvai", "ravi", "names"),
    ("rau", "rao", None), ("ramkash", "ramdosh", None), ("zenroas", "zenorai", None), ("ramesh", "rameshwar", None)])
def test_what_kind_of_letter_two_words_are_apart_by(given, held, how):
    assert one_letter(given, held) == one_letter(held, given) == how


@pytest.mark.parametrize("given, held", [("P. Appa Rao", "P. Appa Ra & Ors"), ("Appa Rao Velgonda", "Appa Ra Velgonda"), ("Appa Raojib", "Appa Rao")])
def test_only_the_last_word_of_a_name_can_have_lost_its_end_and_two_letters_at_most(given, held):
    assert "lacks" in told(given, held)


def test_capitals_may_be_the_first_letters_of_a_bodys_name():
    assert told("SPAI", "Salt Pans Authority Of India", ["spai"]) == {} and told("SPAI Staff Union", "Salt Pans Authority Of India Staff Union", ["spai"]) == {}
    assert "lacks" in told("SPAT", "Salt Pans Authority Of India", ["spat"])


# ---------------------------------------------------------------------------------------------------- the words that a name is read by ---

@pytest.mark.parametrize("those", [
    "additional addl", "ahmed ahmad", "assistant asst", "association assn assocn", "brothers bros", "commissioner commr commnr", "company co", "corporation corpn corp",
    "department dept deptt", "deputy dy", "district dist distt", "government govt", "hussain husain hussein husein", "inspector insp", "limited ltd", "private pvt",
    "mohammad mohd md mohammed mohamed muhammad muhammed", "rahman rehman", "secretary secy", "shaik shaikh sheikh sheik", "special spl", "superintendent supdt",
    "university univ", "workman workmen"])
def test_a_short_form_is_read_as_the_word_that_it_stands_for(those):
    assert len({party(f"Zenora {one}. Velgonda").words for one in those.split()}) == 1


@pytest.mark.parametrize("word", """
    academy acquisition agency airline airport army assembly assistant assurance authority bank bar board brothers builder bureau cement central chairman
    chemical chief church club college collector commandant commercial commission commissioner committee company construction contractor controller
    cooperative corporation council court customs dairy department depot deputy developer development devasthanam director directorate district division drug
    electrical electricity electronic engineer engineering enterprise estate excise executive export factory fertilizer finance firm food forest foundation
    fund gas general government highway hospital hotel housing income india industry inspector institute institution insurance investment laboratory land
    limited magistrate management manager manufacturing market medical mill mine ministry motor municipal municipality office officer oil panchayat paper
    petroleum pharmaceutical plantation plastic police port power press private product project prosecutor provident public railway refinery regional
    registrar research revenue road roadway rubber sales school secretary service son spinning state station steel store sugar superintendent supply syndicate
    system tahsildar tax technology telecom temple textile tobacco trader trading transport travel treasury tribunal trust university wakf water weaving work
""".split())
def test_a_word_that_only_a_body_has_makes_no_person_of_the_name(word):
    """And its plural is the same word. A person has first letters for a name, and an "and" stands between two of them."""
    several = word[:-1] + "ies" if word[-1] == "y" and word[-2] not in "aeiou" else word if word[-1] == "s" else f"{word}s"
    assert party(f"Zenora {word}").body and party(f"Zenora {several}").words == party(f"Zenora {word}").words == ("zenora", word)


def test_each_state_is_one_party_by_each_of_its_names_and_no_other_state():
    states = [one.split("|") for one in (
        "Andhra Pradesh|A.P.|AP|Andhra", "Arunachal Pradesh", "Assam", "Bihar", "Bombay", "Chhattisgarh|Chattisgarh", "Delhi|NCT of Delhi|N.C.T. Delhi", "Goa", "Gujarat", "Haryana",
        "Himachal Pradesh|H.P.", "Hyderabad", "Jammu & Kashmir|Jammu and Kashmir|J & K|J&K", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh|M.P.", "Madras", "Maharashtra",
        "Manipur", "Meghalaya", "Mizoram", "Mysore", "Nagaland", "Odisha|Orissa", "Puducherry|Pondicherry", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu|Tamilnadu|T.N.",
        "Telangana|T.S.|T.G.", "Tripura", "Uttar Pradesh|U.P.", "Uttarakhand|Uttaranchal", "West Bengal|W.B.")]
    read = [{party(f"{state} {name}").words for state in ("State of", "The Government of", "Govt. of") for name in names} for names in states]
    assert [len(one) for one in read] == [1] * len(states) and len(set().union(*read)) == len(states)
    assert all(told(f"State of {one[0]}", f"State Of {other[0]}").get("lacks") for one in states for other in states if one is not other)


@pytest.mark.parametrize("said", [
    *(f"{title} Dharmoji" for title in "Mr. Mrs. Ms. Smt. Sri Shri Sree Shree Kum. Km. Dr. Prof. Capt. Col. Late Hon'ble Hon. Justice M/s M/S. Messrs.".split()),
    "Dharmoji (Retd.)", "Legal Heirs of Dharmoji", "The Legal Representatives of Dharmoji", "L.Rs. of Dharmoji", "LR of Dharmoji",
    # Who speaks for a party, or came after it, or whose child it is.
    *(f"Dharmoji {after}" for after in (
        "(Dead)", "(Died)", ", since deceased", "per L.R. Kistaiah", "per LRs", "rep. by Kistaiah", "represented by Kistaiah", "reptd. by Kistaiah", "rep. through Kistaiah",
        "through Kistaiah", "thr. Kistaiah", "by its Manager", "by his wife Kistavva", "by her son", "by their father", "by their counsel", "by L.Rs.", "by legal heirs", "by power of attorney holder",
        "by the Collector", "by Inspector of Police", "by Sub-Inspector of Police", "by Public Prosecutor", "by Police, Kurnool", "by Superintendent of Police",
        "by Secretary, Home Department", "S/o Kistaiah", "D/o. Kistaiah", "w / o Kistaiah"))])
def test_a_title_and_what_stands_after_a_party_are_no_part_of_its_name(said):
    assert party(said).words == ("dharmoji",)


@pytest.mark.parametrize("those", [
    "& Ors", "And Ors.", "& Others", "And Other", "& Anr.", "And Another", "& Anrs", "Etc. Etc", ", etc.", "& 12 Ors", "And (3) Others", "And Ors. And", "& Ors. &",
    *(f"and {number} others" for number in "two three four five six seven eight nine ten".split())])
def test_others_are_no_part_of_a_name(those):
    assert party(f"Zenora Mills {those}").words == ("zenora", "mill") and party(f"Zenora Mills {those}").others
    assert party(f"Zenora Mills {those} ...").words == ("zenora", "mill") and not party(f"Zenora Mills {those} ...").cut, "what was cut away is no part of it either"


def test_small_words_tell_nothing_and_a_name_may_be_cut_short_by_either_mark():
    assert {party(f"Mills {small} Velgonda").words for small in "the of and for to in at &".split()} == {("mill", "velgonda")}
    assert party("Zenora ...").cut and party("Zenora …").cut and party("Zenora..").cut and not party("Zenora.").cut
