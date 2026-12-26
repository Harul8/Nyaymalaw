"""CR-22: each judgment by its standing, and a later court in its own words (docs/step-4/report.md). The numbers in the names are the lines of that list.
Every judgment here is invented."""
import json
from types import SimpleNamespace

import pytest

from nm.authority_sources.cards import BY_LINK, BY_NAMES, IN_FRONT, IN_FULL, JUDGMENTS
from nm.authority_sources.page import TODAY
from nm.authority_sources.parties import Naming, party
from nm.engine.inquiry import Inquiry
from nm.engine.tools import Tools
from nm.shared.failures import Failure
from tests.authority_sources.small_library import HC, SC, TG, Reader, _judgment, citing, make
from tests.authority_sources.test_cr26_try_the_search import looked_for

MALLIAH, SOMAIAH, VEERAYYA, PRAKASH = "SC_1990_MALLIAH", "SC_1992_SOMAIAH", "SC_2005_VEERAYYA", "SC_2015_PRAKASH"


def one(case, name, year, *paragraphs, court=SC, opening=()):
    folder = "Supreme Court" if court == SC else "Telangana HC"
    return folder, _judgment(case, name, court, year, [
        *(("opening of the judgment", at, len(opening), words) for at, words in enumerate(opening, 1)),
        *((str(at), 1, 1, f"{at}. {words}", *cites) for at, (words, *cites) in enumerate(paragraphs, 1))])


#: One that is overruled, and followed far more often; one whose question a later bench has referred; one that nobody cites; and one that a later court
#: names with a citation that the library does not know, as another does in the same year.
JUDGED = [
    one("SC_1985_EARLIER", "Kantha vs Rukmini", 1985, ("Malliah v. Sarojini is overruled.", citing(MALLIAH)), ("Prakash Rao v. Phulamma is overruled.",)),
    one(MALLIAH, "Malliah vs Sarojini And Others", 1990, ("The tenant had notice of the sale.",), ("We go by what we said in Malliah v. Sarojini.", citing(MALLIAH)),
        opening=("Before two judges, on 4 May 1990.", "The facts are short.")),
    one(SOMAIAH, "Somaiah vs Parvati", 1992, ("A lease may be oral.",)),
    *(one(f"SC_{1990 + at}_FOLLOWS", f"Follower{at} vs Other{at}", 1990 + at, ("Malliah was followed.", citing(MALLIAH))) for at in range(12)),
    one(VEERAYYA, "Veerayya vs Kamala", 2005, ("The keeper of a godown is no tenant.",)),
    one("SC_2012_LARGER", "Ganga vs Yamuna", 2012, ("Counsel relied on Somaiah.", citing(SOMAIAH)), ("Somaiah is referred to a larger bench.", citing(None, SOMAIAH))),
    one(PRAKASH, "Prakash Rao vs Phulamma & Ors", 2015, ("A daughter has a share.",)),
    one("SC_2015_OVERRULES", "Krishna vs Godavari", 2015, ("Counsel relied on Malliah.", citing(MALLIAH)), ("Malliah is overruled.", citing(MALLIAH))),
    one("SC_2015_SAME_YEAR", "Narmada vs Tapti", 2015, ("In Prakash Rao vs. Phulamma the point was left open.", citing(None))),
    one("SC_2020_NAMES", "Kaveri vs Tunga", 2020, ("The decision in Prakash Rao v. Phulamma, (2015) 9 ABC 9, is overruled.", citing(None)),
        ("In Prakash Rao v. Lakshmi another question is doubted.",), ("Of all this Phulamma knew nothing, said Prakash the clerk.",)),
    one("TG_2021_LATEST", "Balaraju vs Yadamma", 2021, ("Malliah was a case of rent.", citing(MALLIAH)), court=TG),
]


@pytest.fixture
def place(tmp_path):
    make(tmp_path, judged=JUDGED)
    return tmp_path


@pytest.fixture
def held(place):
    return Reader(place)


def later(reader, **what):
    return reader.library.later(account=reader.account, matter=reader.matter, **what)


def tools(reader):
    return Tools(SimpleNamespace(search=reader.library.search, read=reader.library.read, later=reader.library.later))


def told(reader, tool, has=None, **given):
    """What the AI is given, as it asks for it."""
    return tools(reader).use(tool, json.dumps(given), account=reader.account, matter=reader.matter, **({"has": has} if has else {}))


def words(found):
    return [one["words"].partition(". ")[2] for one in found["passages"]]


def stored(place):
    return {path: path.read_bytes() for path in place.rglob("*") if path.is_file()}


# ------------------------------------------------------------------------------------------------------------------ who cites whom ---

def test_22_1_and_22_2_beside_each_judgment_stands_how_many_held_ones_cite_it_and_the_year_of_the_latest(held):
    found = {one["points_to"].partition(" vs ")[0]: one for one in held.search("tenant sale lease overruled followed", states=["Telangana"])["judgments"]}
    assert (found["Malliah"]["cited_by"], found["Malliah"]["cited_last"]) == (14, 2021), "twelve that follow it, the one that overrules it, and the latest"
    assert (found["Somaiah"]["cited_by"], found["Somaiah"]["cited_last"]) == (1, 2012) and found["Veerayya"]["cited_by"] == 0
    said = told(held, "search_the_library", looking_for="tenant sale lease overruled followed", states=["Telangana"]).words
    for line in ("Malliah vs Sarojini And Others (Supreme Court of India, 1990), paragraph 1, cited by 14 held judgments, the latest of 2021",
                 "Somaiah vs Parvati (Supreme Court of India, 1992), paragraph 1, cited by 1 held judgment, the latest of 2012",
                 "Veerayya vs Kamala (Supreme Court of India, 2005), paragraph 1, cited by no held judgment"):
        assert line in said, said


def test_22_2_it_is_made_once_when_the_library_opens_and_nothing_is_written(place, held, monkeypatch):
    before = stored(place)
    made = []
    store = held.library._held(JUDGMENTS)
    who_cites = store._who_cites
    monkeypatch.setattr(store, "_who_cites", lambda: made.append(1) or who_cites())
    held.library.verify_now()
    assert made == [1], "as the library opens, before anybody asks"
    held.search("tenant")
    later(held, judgment="Malliah vs Sarojini")
    held.read(judgment="Somaiah vs Parvati")
    assert made == [1] and stored(place) == before


def test_22_7_nothing_on_the_page_moves_for_it(held):
    question = "a daughter has a share"
    found = held.search(question, states=["Telangana"])["judgments"]
    assert [one["cited_by"] for one in found].index(14) > 2 and found[0]["cited_by"] == 0, "the one that is cited most does not come first"
    shown = [one["label"] for one in found]
    held.library.page = held.library.page.__class__(cited_by=False)
    without = held.search(question, states=["Telangana"])["judgments"]
    assert [one["label"] for one in without] == shown and all("cited_by" not in one for one in without)
    held.library.page = TODAY
    assert all("cited_by" not in one for one in held.search(question)["judgments"])


def test_22_1_the_page_does_without_it_where_the_library_cannot_say(held, monkeypatch):
    def broken(_):
        raise Failure("library.unavailable", kind="CannotBeRead")
    monkeypatch.setattr(held.library._held(JUDGMENTS), "cited_by", broken)
    found = held.search("tenant")
    assert found["judgments"] and all("cited_by" not in one for one in found["judgments"]) and not found["not_searched"]


# --------------------------------------------------------------------------------------------------------- what a later court said ---

def test_22_3_the_one_that_overrules_it_comes_first_though_far_more_follow_it_and_the_latest_stands_beside_the_ten(held):
    found = later(held, judgment="Malliah vs Sarojini")
    assert words(found)[0] == "Malliah is overruled." and found["passages"][0]["points_to"].startswith("Krishna vs Godavari (Supreme Court of India, 2015), ")
    assert len(found["passages"]) == 11 and len({one["label"] for one in found["passages"]}) == 11
    assert words(found)[-1] == "Malliah was a case of rent." and [one["latest"] for one in found["passages"]] == [False] * 10 + [True]
    assert found["found"] == {"passages": 15, "judgments": 14} and (found["cited_by"], found["cited_last"], found["since"]) == (14, 2021, 1990)
    # The same by the label of any of its passages.
    label = held.read(judgment="Malliah vs Sarojini", paragraph="1")["passages"][0]["label"]
    assert later(held, label=label) == found
    said = told(held, "read_later_courts", label=label)
    assert said.complete and said.status == "complete" and set(said.whole) == set(said.labels) == {one["label"] for one in found["passages"]}
    assert said.words.index("Malliah is overruled.") < said.words.index("Malliah was followed.") < said.words.index("paragraph 1, the latest")
    assert "cited by 14 held judgments, the latest of 2021" in said.words and "passages that cite it or name its parties: 15, in 14 of them" in said.words
    assert "Those nearest to overruling it, doubting it, referring its question or limiting it come first." in said.words


def test_22_3_a_question_that_was_referred_to_a_larger_bench_comes_in_that_courts_words(held):
    found = later(held, judgment="Somaiah vs Parvati")
    assert words(found) == ["Somaiah is referred to a larger bench.", "Counsel relied on Somaiah."]
    assert [one["latest"] for one in found["passages"]] == [True, False], "the latest is among them, so there is no other"


def test_22_3_ten_at_most_and_a_paragraph_that_is_kept_in_two_parts_once(tmp_path):
    make(tmp_path, judged=[JUDGED[1], *(one(f"SC_{2000 + at}_FOLLOWS", f"Follower{at} vs Other{at}", 2000 + at, ("Malliah was followed.", citing(MALLIAH))) for at in range(9)),
                           ("Supreme Court", _judgment("SC_2020_TWICE", "Ganga vs Yamuna", SC, 2020, [
                               ("1", 1, 2, "1. Malliah is doubted.", citing(MALLIAH)), ("1", 2, 2, "It is overruled.", citing(MALLIAH))]))])
    found = later(Reader(tmp_path), judgment="Malliah vs Sarojini")
    assert len(found["passages"]) == 10 and found["passages"][0]["words"] == "1. Malliah is doubted. It is overruled." and found["passages"][0]["latest"]


def test_22_4_a_later_court_that_the_library_does_not_link_is_found_by_the_names_of_the_parties(held):
    found = later(held, judgment="Prakash Rao vs Phulamma")
    assert words(found) == ["The decision in Prakash Rao v. Phulamma, (2015) 9 ABC 9, is overruled.", "In Prakash Rao vs. Phulamma the point was left open."], (
        "nor another judgment's with one of the names, nor a paragraph that only has the words")
    assert found["cited_by"] == 0 and {one["by"] for one in found["passages"]} == {BY_NAMES}
    said = told(held, "read_later_courts", judgment="Prakash Rao vs Phulamma").words
    assert said.count("found by the names of its parties alone, so see whether this judgment is meant") == 2 and "cited by no held judgment" in said
    assert {one["by"] for one in later(held, judgment="Malliah vs Sarojini")["passages"]} == {BY_LINK}


@pytest.mark.parametrize("name, passage, there", [
    ("Prakash Rao & Ors vs Phulamma & Anr", "In Prakash Rao (dead) by L.Rs. v. Smt. Phulamma it was held so.", True),
    ("Prakash Rao vs Phulamma", "Rao Prakash and Phulamma", False),
    ("M/S. N.N. Kaveri Trading Company Pvt. Ltd. vs Tunga Mills Ltd.", "N.N. Kaveri Trading Co. (P) Ltd. v. Tunga Mills Limited", True),
    ("State Of U.P. vs Ram Kumar", "State of Uttar Pradesh v. Ram Kumar", True), ("State Of Uttar Pradesh vs Ram Kumar", "State of U.P. v. Ram Kumar", True),
    ("State Of U.P. vs Ram Kumar", "State of Kerala v. Ram Kumar", False), ("State Of U.P. vs Ram Kumar", "State of U.P. v. Ram Singh; Kumar v. State of U.P.", False),
    ("Union Of India vs Ramaiah Setty", "Union of India v. Ramayya Setty", True), ("Balayya vs State", "Balayya v. The State", True),
    ("U.P. Electricity Board vs Balayya", "Uttar Pradesh Electricity Board v. Balayya", True)])
def test_22_4_a_passage_names_a_party_by_the_first_words_that_tell_of_it(name, passage, there):
    assert all(Naming(passage).names(party(one)) for one in name.split(" vs ")) is there


def test_22_4_a_name_of_one_word_leads_nowhere_by_itself(tmp_path):
    make(tmp_path, judged=[one("SC_2000_RE", "Kaveri", 2000, ("A question was put to us.",)), one("SC_2010_RIVER", "Ganga vs Yamuna", 2010, ("The Kaveri is a river.",))])
    found = later(Reader(tmp_path), judgment="Kaveri")
    assert found["judgment"].startswith("Kaveri") and not found["passages"]


def test_22_6_and_22_9_where_nothing_later_is_found_nm_says_so_and_where_it_looked_and_never_that_it_is_good_law(held):
    found = later(held, judgment="Veerayya vs Kamala")
    assert not found["passages"] and found["found"] == {"passages": 0, "judgments": 0}
    assert found["looked_through"] == [{"court": "Supreme Court of India", "first": 2012, "last": 2020},
                                       {"court": "High Court for the State of Telangana", "first": 2021, "last": 2021}]
    said = told(held, "read_later_courts", judgment="Veerayya vs Kamala")
    assert said.status == "complete" and "None of the held judgments of 2005 or later was found to cite it or to name its parties." in said.words
    assert "NM looked through the held judgments of 2005 or later of these courts: Supreme Court of India, 2012 to 2020; High Court for the State of Telangana, 2021 to 2021." in said.words
    assert said.words.count("good law") == 1 and "That does not show that it is still good law." in said.words


def test_22_6_where_the_library_has_nothing_later_at_all_that_is_said(tmp_path):
    make(tmp_path, judged=[JUDGED[0], JUDGED[1]])
    said = told(Reader(tmp_path), "read_later_courts", judgment="Malliah vs Sarojini").words
    assert "The library has no other judgments of 1990 or later." in said and "None of the held judgments of 1990 or later was found" in said


def test_22_10_neither_the_judgment_itself_nor_one_of_an_earlier_year_is_its_later_treatment(held):
    for name in ("Malliah vs Sarojini", "Prakash Rao vs Phulamma"):
        found = later(held, judgment=name)["passages"]
        assert found and not [one for one in found if one["points_to"].startswith(("Kantha", name.partition(" vs ")[0]))]


def test_22_8_code_neither_looks_for_what_a_later_court_made_of_it_nor_says_so(tmp_path):
    make(tmp_path, judged=[JUDGED[1], one("SC_2010_OTHER", "Ganga vs Yamuna", 2010, ("Another decision is overruled.",)),
                           one("SC_2012_FIELD", "Krishna vs Godavari", 2012, ("Malliah no longer holds the field.", citing(MALLIAH)))])
    held = Reader(tmp_path)
    assert words(later(held, judgment="Malliah vs Sarojini")) == ["Malliah no longer holds the field."], "in whatever words, and nothing of another's"
    said = told(held, "read_later_courts", judgment="Malliah vs Sarojini").words
    assert "Read what each says: most only follow it." in said


# ------------------------------------------------------------------------------------------------------------- when something is amiss ---

def fails(*_, **__):
    raise Failure("library.unavailable", kind="CannotBeRead")


def test_a_way_that_fails_is_said_and_the_other_still_brings_what_it_has(held, monkeypatch):
    store = held.library._held(JUDGMENTS)
    monkeypatch.setattr(store, "by_words", fails)
    found = later(held, judgment="Malliah vs Sarojini")
    assert words(found)[0] == "Malliah is overruled." and found["not_searched"] == ["judgments, by its parties' names"]
    monkeypatch.undo()
    monkeypatch.setattr(store, "by_meaning", fails)
    found = later(held, judgment="Malliah vs Sarojini")
    assert found["passages"][0]["latest"] and len(found["passages"]) == 10 and found["not_searched"] == ["judgments, by meaning"], "the latest first"
    said = told(held, "read_later_courts", judgment="Malliah vs Sarojini")
    assert said.status == "partial" and "This could not be searched just now, so there may be more: judgments, by meaning." in said.words
    assert "The latest come first." in said.words and "Those nearest to" not in said.words
    research = Inquiry()
    research.remember("read_later_courts", '{"judgment": "Malliah vs Sarojini"}', 1, said)
    assert research.limits() == ["What later courts said (judgment: Malliah vs Sarojini). judgments, by meaning. Its dependent conclusions need reconsideration."]


def test_a_name_that_leads_to_no_one_judgment_brings_what_comes_near(held):
    found = later(held, judgment="Malliah vs State")
    said = told(held, "read_later_courts", judgment="Malliah vs State")
    assert not found["passages"] and said.status == "missing" and "No judgment was opened, so nothing later was looked for." in said.words
    assert found["near"] and found["near"][0] in said.words and said.near == tuple(found["near"])


def test_it_takes_one_judgment_by_its_label_or_by_its_name(held):
    label = held.read(judgment="Malliah vs Sarojini")["passages"][0]["label"]
    for given in ({}, {"label": label, "judgment": "Malliah vs Sarojini"}, {"label": "P1"}, {"label": "J99.1"}):
        assert told(held, "read_later_courts", **given).status == "refused", given


def test_a_judgment_that_the_library_no_longer_holds_is_not_looked_for(tmp_path, held):
    label = held.read(judgment="Somaiah vs Parvati")["passages"][0]["label"]
    make(tmp_path / "newer", judged=[JUDGED[1]])
    newer = Reader(tmp_path / "newer")
    newer.store, newer.library._store, newer.account, newer.matter = held.store, held.store, held.account, held.matter
    said = told(newer, "read_later_courts", label=label)
    assert said.status == "missing" and "The library that NM has now does not hold this judgment, so nothing later was looked for." in said.words


# ------------------------------------------------------------------------------------------------------- the opening of a judgment ---

def test_22_5_the_first_passage_of_its_opening_comes_with_a_judgment(held):
    found = held.read(judgment="Malliah vs Sarojini", paragraph="1")
    assert [one["points_to"].rpartition(", ")[2] for one in found["passages"]] == ["paragraph 1"]
    assert found["opening"]["words"] == "Before two judges, on 4 May 1990." and found["opening"]["shown"] == IN_FULL
    said = told(held, "read_exactly", label=found["passages"][0]["label"])
    assert "how many judges sat, and when:\n\n[J1.opening.1] " in said.words and "Before two judges, on 4 May 1990." in said.words
    assert said.labels == said.whole == ("J1.1", "J1.opening.1")
    # Once it is in front of the reader, it comes as its label alone.
    again = told(held, "read_exactly", has=["J1.opening.1"], judgment="Malliah vs Sarojini", paragraph="2")
    assert "[J1.opening.1] Malliah vs Sarojini And Others (Supreme Court of India, 1990), its opening, part 1: in front of you already." in again.words
    assert "Before two judges" not in again.words and again.whole == ("J1.2",)
    assert held.read(label="J1.1", has=["J1.opening.1"])["opening"]["shown"] == IN_FRONT


def test_22_5_what_was_read_from_its_beginning_and_what_is_no_judgment_have_none(held):
    assert "opening" not in held.read(judgment="Malliah vs Sarojini") and "opening" not in held.read(judgment="Malliah vs Sarojini", paragraph="1", around=2)
    assert "opening" not in held.read(act="Leases Act, 1901", provision="section 12")
    # Where the library has no opening of a judgment, its first passage stands for it.
    assert held.read(judgment="Somaiah vs Parvati")["passages"][0]["words"] == "1. A lease may be oral."


def test_22_5_a_long_opening_is_given_in_part(tmp_path):
    make(tmp_path, judged=[one("SC_2000_LONG", "Ganga vs Yamuna", 2000, ("The appeal is allowed.",), opening=("Before two judges. " * 200, "The facts."))])
    found = Reader(tmp_path).read(judgment="Ganga vs Yamuna", paragraph="1")["opening"]
    assert len(found["words"]) == 2_000 and found["whole"] is False


def test_a_reading_says_how_often_a_judgment_is_cited_and_that_later_courts_were_not_looked_at(held):
    assert "14 held judgments cite it, the latest of 2021. What later courts said of it was not looked at here." in held.read(judgment="Malliah vs Sarojini")["about"]
    assert "1 held judgment cites it, the latest of 2012. What later courts said of it was not looked at here." in held.read(judgment="Somaiah vs Parvati")["about"]
    assert "No held judgment is known to cite it. What later courts said of it was not looked at here." in held.read(judgment="Veerayya vs Kamala")["about"]
