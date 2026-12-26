"""CR-27: the Supreme Court always, and beside it the forum's own High Court, with the new page of results (docs/step-4/report.md). The numbers in the
names are the lines of that list."""
import json
from collections import Counter
from datetime import date, timedelta
from itertools import zip_longest
from types import SimpleNamespace

import pytest

from nm.authority_sources import courts
from nm.authority_sources.cards import A_FEW_LINES, ACTS, H19, IN_FRONT, IN_FULL, JUDGMENTS, NONE_OF_THESE_YEARS, NOT_HELD, ONE_LINE, SEARCHED
from nm.authority_sources.courts import COMMON, STATES, SUPREME, TABLE, Line
from nm.authority_sources.page import STEPS, TODAY, Page, around_the_match, most_cited, shared_out
from nm.authority_sources.stores import Acts
from nm.engine.tools import Tools
from nm.shared.failures import Failure
from tests.authority_sources.named_library import OnlyNames, crowd
from tests.authority_sources.small_library import HC, JUDGED, KA, OF_MORE_COURTS, SC, TG, Meanings, Reader, _judgment, citing, invented, make
from tests.authority_sources.test_cr26_try_the_search import looked_for

OF_ANDHRA, OF_TELANGANA = "High Court of Andhra Pradesh", "High Court for the State of Telangana"
EMAIL = "Does a notice by email end a lease?"


def opened(folder, judged, meaning=None):
    make(folder, judged=judged)
    return Reader(folder, meaning)


@pytest.fixture
def more(tmp_path):
    """A library that also has judgments of the two High Courts since 2019, and of a third one."""
    return opened(tmp_path, OF_MORE_COURTS)


def named(found, part=None):
    """The judgments of a page, or of one part of it, by their parties and their year."""
    return [one["points_to"].partition(",")[0].partition(" (")[0] + " " + one["points_to"].rpartition(", ")[0][-5:-1]
            for one in found["judgments"] if part in (None, one["part"])]


def told(reader, **given):
    """What the AI is given of a search, as it asks for one."""
    tools = Tools(SimpleNamespace(search=reader.library.search, read=reader.library.read))
    has = given.pop("has", None)
    return tools.use("search_the_library", json.dumps(given), account=reader.account, matter=reader.matter, **({"has": has} if has else {}))


def cited(one):
    """What stands beside a judgment on the page since CR-22."""
    count = one["cited_by"]
    return f", cited by {count} held judgment{'s' if count > 1 else ''}, the latest of {one['cited_last']}" if count else ", cited by no held judgment"


# --------------------------------------------------------------------------------------------------------------- the table of courts ---

def test_27_3_one_table_says_which_high_court_serves_a_state_on_any_day():
    assert len(STATES) == 36 and list(STATES) == sorted(STATES), "28 States and 8 Union Territories"
    for state in STATES:
        lines = [line for line in TABLE if line.state == state]
        assert not lines[0].since and not lines[-1].until, state
        for before, after in zip(lines, lines[1:], strict=False):
            ended, began = before.until, after.since
            assert (date.fromisoformat(ended) + timedelta(days=1) == date.fromisoformat(began)) if len(ended) == 10 else ended == began, state
    for state, own in (("Telangana", OF_TELANGANA), ("Andhra Pradesh", OF_ANDHRA)):
        assert [line for line in TABLE if line.state == state] == [Line(state, COMMON, "", "2018-12-31"), Line(state, own, "2019-01-01", "")]


def test_27_4_the_year_says_which_court_the_name_high_court_of_andhra_pradesh_is():
    assert [courts.court_of(HC, year) for year in (1956, 2018, 2019, 2026)] == [COMMON, COMMON, OF_ANDHRA, OF_ANDHRA]
    assert courts.court_of("Andhra HC (Pre-Telangana)", 2010) == COMMON and courts.court_of("Andhra HC (Pre-Telangana)", 2019) is None
    assert courts.court_of(TG, 2019) == OF_TELANGANA and courts.court_of(TG, 2018) is None and courts.court_of("Court of Ruritania", 2010) is None
    assert courts.serving(["Telangana"]) == {OF_TELANGANA: (2019, 9999), COMMON: (0, 2018)}


# ------------------------------------------------------------------------------------------------------------ which courts are searched ---

def test_27_1_and_27_5_each_state_gets_its_own_courts_answer_and_the_supreme_courts(more):
    for state, own, other in (("Telangana", "Narsimlu vs Kistavva 2021", "Polayya vs Gangamma 2021"), ("Andhra Pradesh", "Polayya vs Gangamma 2021", "Narsimlu vs Kistavva 2021")):
        found = more.search(EMAIL, states=[state])
        assert named(found, SUPREME) == ["K. Ramayya vs Sitamma And Others 1999"]
        forum = named(found, f"High Courts for {state}")
        assert forum[0] == own and other not in named(found) and {"Balayya vs State 2004", "Balayya vs State 2005"} <= set(forum), "and the court that served both before"
        assert len(named(found)) == 1 + len(forum) and not any(one["persuades"] for one in found["judgments"])


def test_27_2_the_state_comes_from_its_field_alone_and_only_from_the_list(more):
    for looking_for in (EMAIL + " The forum is in Telangana, under the High Court for the State of Telangana.", "High Court of Andhra Pradesh"):
        assert [one["court"] for one in more.search(looking_for)["courts"]] == [SUPREME]
    fields = {name: one.kind for name, one in H19.tasks["search"].takes.items()}
    assert fields["states"].schema["items"]["enum"] == list(STATES) == fields["other_states"].schema["items"]["properties"]["state"]["enum"]
    for wrong in (["Telengana"], ["telangana"], "Telangana", ["Hyderabad"]):
        with pytest.raises(Failure) as refused:
            more.search(EMAIL, states=wrong)
        assert refused.value.code == "handover.refused" and refused.value.field == "states"


def test_27_6_the_courts_of_every_named_state_are_searched_and_with_none_the_supreme_courts_at_once(more):
    both = more.search(EMAIL, states=["Telangana", "Andhra Pradesh"])
    assert {"Narsimlu vs Kistavva 2021", "Polayya vs Gangamma 2021", "Balayya vs State 2004"} <= set(named(both, "High Courts for Telangana and Andhra Pradesh"))
    assert [one["court"] for one in both["courts"]] == [SUPREME, OF_TELANGANA, OF_ANDHRA, COMMON], "today's first, and the one that they shared once"
    alone = more.search(EMAIL)
    assert named(alone) == ["K. Ramayya vs Sitamma And Others 1999"] and [one["court"] for one in alone["courts"]] == [SUPREME]
    assert "You named no State of the forum, so its own High Court was not searched." in told(more, looking_for=EMAIL).words
    assert "You named no State" not in told(more, looking_for=EMAIL, states=["Telangana"]).words


def test_27_7_another_states_high_court_is_searched_only_when_it_is_named_with_the_reason_and_only_persuades(more):
    keeper = "May the keeper of a godown hold back the goods?"
    assert not any("Basava" in one for one in named(more.search(keeper, states=["Telangana"])))
    with pytest.raises(Failure) as refused:
        more.search(keeper, states=["Telangana"], other_states=[{"state": "Karnataka"}])
    assert refused.value.field == "other_states" and "why" in refused.value.problem
    other = [{"state": "Karnataka", "why": "The courts that bind the forum are silent on this."}]
    found = more.search(keeper, states=["Telangana"], other_states=other)
    assert named(found, "High Courts for Karnataka") == ["Basava vs Mallamma 2010"]
    assert {one["part"] for one in found["judgments"] if one["persuades"]} == {"High Courts for Karnataka"}
    answer = told(more, looking_for=keeper, states=["Telangana"], other_states=other)
    beside = next(line for line in answer.words.splitlines() if "Basava vs Mallamma" in line)
    assert "which only persuades here" in beside
    assert not any("only persuades" in line for line in answer.words.splitlines() if line.startswith("[") and "Basava" not in line)
    # Each other State has a part of its own.
    several = more.search(EMAIL, states=["Telangana"], other_states=[{"state": state, "why": "x"} for state in ("Andhra Pradesh", "Karnataka")])
    assert named(several, "High Courts for Andhra Pradesh") == ["Polayya vs Gangamma 2021"] and named(several, "High Courts for Karnataka") == ["Basava vs Mallamma 2010"]
    # A State that is the forum's as well as another's has the courts that bind, and they are said once.
    twice = more.search(EMAIL, states=["Telangana"], other_states=[{"state": "Telangana", "why": "x"}, {"state": "Andhra Pradesh", "why": "y"}])
    assert named(twice, "High Courts for Andhra Pradesh") == ["Polayya vs Gangamma 2021"]
    assert [(one["court"], one["persuades"]) for one in twice["courts"]] == [(SUPREME, False), (OF_TELANGANA, False), (COMMON, False), (OF_ANDHRA, True)]


def test_27_8_with_the_results_stands_which_courts_were_searched_up_to_which_year_and_which_is_not_held(tmp_path):
    reader = opened(tmp_path, [*JUDGED, *invented(5, folder="Telangana HC", court=HC, first_year=2010)])
    found = reader.search(EMAIL, states=["Telangana"], other_states=[{"state": "Karnataka", "why": "x"}])
    assert found["courts"] == [
        {"court": SUPREME, "state": SEARCHED, "persuades": False, "first": 1999, "last": 1999, "held_to": 1999},
        {"court": OF_TELANGANA, "state": NOT_HELD, "persuades": False, "when": "since 1 January 2019"},
        {"court": COMMON, "state": SEARCHED, "persuades": False, "first": 2004, "last": 2015, "held_to": 2015},
        {"court": KA, "state": NOT_HELD, "persuades": True}]
    words = told(reader, looking_for=EMAIL, states=["Telangana"]).words
    assert f"Judgments of these courts were searched: {SUPREME}, 1999 to 1999; {COMMON}, 2004 to 2015." in words
    assert f"The library holds no judgment of these courts, so they were not searched: {OF_TELANGANA} (since 1 January 2019)." in words
    # Kept to some years, it says so of what it searched, and up to which year the court is held.
    found = reader.search(EMAIL, states=["Telangana"], from_year=2004, to_year=2012)
    assert [(one["state"], one.get("first"), one.get("last"), one.get("held_to")) for one in found["courts"]] == [
        (NONE_OF_THESE_YEARS, 1999, 1999, None), (NOT_HELD, None, None, None), (SEARCHED, 2004, 2012, 2015)]
    words = told(reader, looking_for=EMAIL, states=["Telangana"], from_year=2004, to_year=2012).words
    assert f"Of the years asked for the library holds no judgment of these courts, only: {SUPREME}, 1999 to 1999." in words
    assert f"{COMMON}, 2004 to 2012 (held up to 2015)." in words


def test_27_10_a_new_court_needs_a_line_and_its_judgments_and_nothing_else(tmp_path, monkeypatch):
    filed = "High Court of the Northern Bench"
    reader = opened(tmp_path, [*OF_MORE_COURTS, ("Northern HC", _judgment("NB_2024_A_VS_B", "Yellayya vs Buchamma", filed, 2024, [
        ("1", 1, 1, "1. A notice by email ends a lease.")]))])
    before = reader.search(EMAIL, states=["Karnataka"])
    assert not any("Yellayya" in one for one in named(before)) and any(filed in one and "not searched" in one for one in before["about"])
    monkeypatch.setattr(courts, "TABLE", (*TABLE, Line("Karnataka", filed, since="2023-01-01")))
    reader = Reader(tmp_path)
    after = reader.search(EMAIL, states=["Karnataka"])
    assert "Yellayya vs Buchamma 2024" in named(after, "High Courts for Karnataka")[:2] and {filed, KA} < {one["court"] for one in after["courts"]}
    assert not any(filed in one for one in after["about"])


def withdrawn(*_, **__):
    raise Failure("library.unavailable", kind="Withdrawn")


def test_27_21_no_court_is_said_to_be_searched_of_which_nothing_could_be_given(more, monkeypatch):
    held, passage, opened = more.library._held(JUDGMENTS), more.library._held(JUDGMENTS).passage, []
    # The judgments are found and opened, and only then withdrawn.
    monkeypatch.setattr(held, "passage", lambda source: opened.append(source) or passage(source))
    monkeypatch.setattr(held, "check_text", lambda: withdrawn() if opened else None)
    found = more.search(EMAIL, states=["Telangana"])
    assert opened and found["acts"] and not found["judgments"] and {one["state"] for one in found["courts"]} == {"failed"}
    # Its courts are known, but it can be searched in no way.
    opened.clear()
    monkeypatch.setattr(held, "by_words", withdrawn)
    monkeypatch.setattr(held, "by_meaning", withdrawn)
    found = more.search(EMAIL, states=["Telangana"])
    assert not opened and found["acts"] and not found["judgments"] and {one["state"] for one in found["courts"]} == {"failed"}


def test_27_21_no_court_is_said_to_be_searched_that_could_not_be(more, tmp_path):
    more.library._held(JUDGMENTS).check_text = withdrawn
    found = more.search(EMAIL, states=["Telangana"])
    assert found["acts"] and not found["judgments"] and {one["state"] for one in found["courts"]} == {"failed"}
    (tmp_path / ".nm" / "retrieval" / "judgments.lineage.json").unlink()
    found = Reader(tmp_path).search(EMAIL, states=["Telangana"])
    assert found["acts"] and not found["judgments"] and {one["state"] for one in found["courts"]} == {"failed"}
    answer = told(Reader(tmp_path), looking_for=EMAIL, states=["Telangana"])
    assert "These courts could not be searched just now: " in answer.words and "were searched" not in answer.words and answer.status == "partial"


# -------------------------------------------------------------------------------------------------------- how a judgment gets its place ---

CASES = [case for case, *_ in ((rows[0]["case"],) for _, rows in [
    *invented(60), *invented(40, folder="Telangana HC", court=HC, seed=2, first_year=1960, years=58), *invented(15, folder="New HC", court=TG, seed=3, first_year=2019, years=8)])]


@pytest.fixture(scope="module")
def large(tmp_path_factory):
    """A hundred judgments and more of three courts, which cite each other at random."""
    place = tmp_path_factory.mktemp("large")
    judged = [*invented(60, cites=CASES), *invented(40, folder="Telangana HC", court=HC, seed=2, first_year=1960, years=58, cites=CASES),
              *invented(15, folder="New HC", court=TG, seed=3, first_year=2019, years=8, cites=CASES)]
    make(place, judged=judged)
    return SimpleNamespace(reader=Reader(place), judged=judged)


def in_the_agreed_order(large, looking_for, page=Page()):
    """27.11 and 27.12 written out here once more: for each court that is searched, its judgments in their order."""
    import numpy as np
    store = large.reader.library._held(JUDGMENTS)
    passages = [(rows[0]["case"], [case for one in row["blob"].get("cited_cases", ()) for case in one["case_ids"]]) for _, rows in large.judged for row in rows]
    court = {rows[0]["case"]: SUPREME if rows[0]["blob"]["court_as_filed"] == SC else OF_TELANGANA if rows[0]["blob"]["court_as_filed"] == TG else COMMON
             for _, rows in large.judged}
    found, worth = {}, {}
    for one in (SUPREME, OF_TELANGANA, COMMON):
        mask = np.array([court[case] == one for case, _ in passages])
        found[one] = [store.by_meaning(Meanings().of(looking_for), [mask])[0], store.by_words(looking_for, [mask])[0]]
        assert all(len(places) <= 100 for places in found[one])
        for places in found[one]:
            for rank, at in enumerate(places, 1):
                case, cites = passages[at]
                for cited in dict.fromkeys(cites):
                    if cited != case:
                        worth[cited] = worth.get(cited, 0) + 1 / (60 + rank)
    order = {}
    for one, both in found.items():
        lists = [list(dict.fromkeys(passages[at][0] for at in places)) for places in both]
        lists.append([case for case in sorted(worth, key=lambda case: -worth[case]) if court[case] == one])
        turns = []
        for together in zip_longest(*lists):
            turns += [case for case in dict.fromkeys(filter(None, together)) if case not in turns]
        twice = [case for case in turns[:10] if sum(case in each[:10] for each in lists) > 1]
        order[one] = [*twice, *(case for case in turns if case not in twice)]
    return order


def places_of(large, looking_for, **asked):
    """Every place of each part, page after page, by its judgment."""
    parts, number = {}, 1
    while True:
        page = large.reader.search(looking_for, kind="judgments", page=number, **asked)
        for one in page["judgments"]:
            document = large.reader.store.resolve(account=large.reader.account, matter=large.reader.matter, label=one["label"])["document"]
            parts.setdefault(one["part"], []).append(document)
        if not page["more"]:
            return parts
        number += 1


def test_27_11_and_27_12_each_court_has_three_lists_and_they_are_taken_in_turn(large):
    differed = 0
    for looking_for in looked_for(11, 25):
        wanted = in_the_agreed_order(large, looking_for)
        given = places_of(large, looking_for, states=["Telangana"])
        assert given.get(SUPREME, []) == wanted[SUPREME], looking_for
        # The forum's two courts share a part, and take their places in it in turn.
        both = [one for together in zip_longest(wanted[OF_TELANGANA], wanted[COMMON]) for one in together if one]
        assert given.get("High Courts for Telangana", []) == both, looking_for
        differed += wanted[SUPREME] != sorted(wanted[SUPREME])
    assert differed > 20


def test_27_11_what_a_judgment_cites_of_itself_counts_for_nothing_and_a_passage_counts_once_for_each():
    assert most_cited([[("a", ("b", "b", "a")), ("c", ("d",))], [("a", ("d",))]]) == ["d", "b"], "1/62 + 1/61 is more than 1/61"
    assert most_cited([[("a", ("a",))]]) == []


def test_27_19_and_27_1_many_judgments_of_one_court_keep_none_of_the_other_out_of_view(tmp_path):
    many = [("Supreme Court", _judgment(f"SC_{at}", f"Party{at} vs Other{at}", SC, 1960 + at % 60, [("1", 1, 1, EMAIL)])) for at in range(300)]
    reader = opened(tmp_path, [*many, *OF_MORE_COURTS])
    found = reader.search(EMAIL, states=["Telangana"])
    assert len(named(found, SUPREME)) == 20 and named(found, "High Courts for Telangana")[0] == "Narsimlu vs Kistavva 2021"
    reader.library.page = TODAY
    assert not any("Narsimlu" in one for one in named(reader.search(EMAIL, states=["Telangana"]))), "as it was, the Supreme Court's took every place"


def test_27_20_what_kind_a_paragraph_is_said_to_be_changes_nothing(tmp_path):
    def marked(kind):
        judged = invented(12) + invented(6, folder="Telangana HC", court=HC, seed=2)
        for number, row in enumerate(row for _, rows in judged for row in rows):
            row["blob"]["paragraph_type"] = kind(number)
        return judged
    pages = []
    for name, kind in (("one", lambda number: "argument"), ("other", lambda number: ("order", "reasoning", "argument", None)[number % 4])):
        found = opened(tmp_path / name, marked(kind)).search("notice of the sale of a mill", states=["Telangana"])
        pages.append([(one["points_to"], one["words"], one["shown"]) for one in found["judgments"]])
    assert pages[0] == pages[1] and len(pages[0]) == 18


# ------------------------------------------------------------------------------------------------------------------ what a page shows ---

def test_27_13_the_places_of_each_part_and_how_much_each_shows(large):
    found = large.reader.search("notice to the tenant of a godown", states=["Telangana"])
    supreme, forum = ([one for one in found["judgments"] if one["part"] == part] for part in (SUPREME, "High Courts for Telangana"))
    assert [one["shown"] for one in supreme] == [IN_FULL] * 3 + [A_FEW_LINES] * 3 + [ONE_LINE] * 14
    assert [one["shown"] for one in forum] == [IN_FULL] * 2 + [A_FEW_LINES] * 2 + [ONE_LINE] * 6
    given = large.reader.library
    for one in found["judgments"]:
        whole = given.read(account=large.reader.account, matter=large.reader.matter, label=one["label"])["passages"][0]["words"]
        inside = one["words"].removeprefix("… ").removesuffix(" …")
        assert inside in whole and one["whole"] == (one["words"] == whole)
        assert one["shown"] != ONE_LINE or len(inside) <= 130
    lines = told(large.reader, looking_for="notice to the tenant of a godown", states=["Telangana"]).words.splitlines()
    for one in found["judgments"]:
        if one["shown"] == ONE_LINE:
            line = next(line for line in lines if line.startswith(f"[{one['label']}]"))
            assert line == f"[{one['label']}] {one['points_to']}{cited(one)}: {one['words']}" and any(word in line for word in ("notice", "tenant", "godown", "intimation"))


def test_27_13_what_one_part_leaves_unused_goes_to_the_other():
    assert shared_out([(3, 20), (2, 10)]) == [3, 2] and shared_out([(3, 1), (2, 10)]) == [1, 4] and shared_out([(3, 20), (2, 0)]) == [5, 0]
    assert shared_out([(3, 1), (2, 1)]) == [1, 1]


def test_27_13_another_states_court_has_a_part_of_its_own_and_takes_nothing_from_those_that_bind(large):
    other = [{"state": "Andhra Pradesh", "why": "The other side relies on it."}]
    alone, beside = (large.reader.search("notice to the tenant of a godown", states=["Karnataka"], **more) for more in ({}, {"other_states": other}))
    def shown(found, part):
        return [one["shown"] for one in found["judgments"] if one["part"] == part]
    assert shown(alone, SUPREME) == shown(beside, SUPREME) == [IN_FULL] * 5 + [A_FEW_LINES] * 5 + [ONE_LINE] * 10, "none of Karnataka's is held"
    assert shown(beside, "High Courts for Andhra Pradesh") == [IN_FULL] * 2 + [A_FEW_LINES] * 2 + [ONE_LINE] * 6
    without = large.reader.search("notice to the tenant of a godown", other_states=other)
    assert [shown(without, part) for part in (SUPREME, "High Courts for Andhra Pradesh")] == [
        shown(beside, part) for part in (SUPREME, "High Courts for Andhra Pradesh")], "nor where no State of the forum is named"


def test_27_13_the_few_lines_are_the_courts_own_words_around_the_match():
    words = "The facts are long and tedious. " * 20 + "The tenant left after a notice by email was read. " + "The rest is of no moment. " * 20
    cut = around_the_match(words, "notice by email", 130)
    assert "notice by email" in cut and cut.startswith("… ") and cut.endswith(" …") and cut.strip("… ") in words and len(cut) <= 134
    assert around_the_match("Short words.", "x", 130) == "Short words."
    assert around_the_match(words, "zebra", 60).startswith("The facts are long"), "where nothing matches, it is the beginning"


def test_27_14_a_place_that_only_a_cross_reference_brought_shows_the_nearest_paragraph(tmp_path):
    near = [("Supreme Court", _judgment(f"SC_{at}", f"Party{at} vs Other{at}", SC, 1960 + at % 60, [
        ("1", 1, 1, "1. notice email", *([citing("CITED")] if at == 7 else []))])) for at in range(110)]
    cited = ("Supreme Court", _judgment("CITED", "Ramulamma vs Yadagiri", SC, 1975, [
        ("1", 1, 1, "1. The mill was built upon a hill."), ("2", 1, 1, "2. The rent of the mill and the notice were in dispute."), ("3", 1, 1, "3. The boundary of the mill is clear.")]))
    reader = opened(tmp_path, [*near, cited])
    found = reader.search("notice email", kind="judgments")
    one = next(one for one in found["judgments"] if "Ramulamma" in one["points_to"])
    assert one["points_to"].endswith("paragraph 2") and "notice" in one["words"]
    # Where the search by meaning cannot be used, it is the paragraph that shares the most words.
    reader.library.page = Page(by_meaning=False)
    one = next(one for one in reader.search("notice email", kind="judgments")["judgments"] if "Ramulamma" in one["points_to"])
    assert one["points_to"].endswith("paragraph 2")
    reader.library.page = Page(by_citation=False)
    assert not any("Ramulamma" in one["points_to"] for one in reader.search("notice email", kind="judgments")["judgments"])


def test_27_15_the_acts_keep_their_order_and_beside_them_stand_the_provisions_that_the_judgments_cite(more, tmp_path):
    question = "hire of a mill"
    found = more.search(question, states=["Telangana", "Andhra Pradesh"])
    more.library.page = TODAY
    before = more.search(question)
    assert [one["points_to"] for one in found["acts"]] == [one["points_to"] for one in before["acts"]] and not before["cited"]
    more.library.page = Page(acts=1)
    found = more.search(EMAIL, states=["Telangana", "Andhra Pradesh"])
    first = found["acts"][0]["points_to"]
    # Held provisions of held Acts, each once, in the order of the judgments that cite them. No section 99 is held, nor is the Rent Control Act.
    cited = [one for one in ("The Leases Act, 1901, section 12", "The Periods Act, 1930, Article 54") if one != first]
    assert [one["points_to"] for one in found["cited"]] == cited and len(cited) >= 1
    answer = told(more, looking_for=EMAIL, states=["Telangana", "Andhra Pradesh"]).words
    assert answer.index("From the Acts") < answer.index("Provisions that the judgments found cite:") < answer.index("From the judgments")
    assert not more.search(EMAIL, kind=ACTS)["cited"], "a search that is kept to the Acts looks through no judgment"
    assert not more.search(EMAIL, kind=JUDGMENTS, states=["Telangana", "Andhra Pradesh"])["cited"], "and one that is kept to the judgments gives no Act"
    of_one = more.search(EMAIL, act="The Periods Act, 1930", states=["Telangana", "Andhra Pradesh"])
    assert {one["points_to"].rpartition(",")[0] for one in [*of_one["acts"], *of_one["cited"]]} == {"The Periods Act, 1930"}
    # What stands among the Acts already takes no place from what does not.
    more.library.page = Page(acts=1, cited_provisions=1)
    assert first == "The Leases Act, 1901, section 12", "which the first of the judgments cites"
    assert [one["points_to"] for one in more.search(EMAIL, states=["Telangana", "Andhra Pradesh"])["cited"]] == ["The Periods Act, 1930, Article 54"]
    more.library.page = Page(acts=1, cited_provisions=0)
    assert not more.search(EMAIL, states=["Telangana"])["cited"]


def test_27_15_a_title_that_two_acts_have_leads_to_neither():
    titles = {"A": "The Rent Act, 1950", "B": "Rent Act, 1950", "C": "The Mill Act, 1960"}
    assert Acts.by_title.func(SimpleNamespace(titles=titles)) == {"mill act 1960": "C"}


def test_27_16_the_next_page_has_the_next_places_without_a_new_search(large, monkeypatch):
    store, searches = large.reader.library._held(JUDGMENTS), []
    for way in ("by_meaning", "by_words"):
        search = getattr(store, way)
        monkeypatch.setattr(store, way, lambda *given, way=way, search=search: searches.append(way) or search(*given))
    question = {"looking_for": "a mill that was sold with its tenant", "kind": "judgments", "states": ["Telangana"]}
    pages = [large.reader.search(**question)]
    assert Counter(searches) == {"by_meaning": 1, "by_words": 1}
    while pages[-1]["more"]:
        pages.append(large.reader.search(**question, page=len(pages) + 1))
        assert pages[-1]["page"] == len(pages)
    assert Counter(searches) == {"by_meaning": 1, "by_words": 1}, "no later page is searched for again"
    given = [one["label"].partition(".")[0] for page in pages for one in page["judgments"]]
    found = in_the_agreed_order(large, question["looking_for"])
    assert len(given) == len(set(given)) == sum(map(len, found.values())) and len(pages) == 6, "every judgment that was found has its place once"
    after = large.reader.search(**question, page=len(pages) + 1)
    assert not after["judgments"] and not after["more"]
    assert "This search has no more places." in told(large.reader, **question, page=len(pages) + 1).words
    assert "More places of this search come with page 2." in told(large.reader, **question).words
    # A worker that was started afresh has kept nothing: it searches again, and the places are the same.
    large.reader.library._orders._kept.clear()
    assert [one["label"] for one in large.reader.search(**question, page=2)["judgments"]] == [one["label"] for one in pages[1]["judgments"]]


def test_27_16_a_page_belongs_to_the_search_it_continues(large):
    first, second = "a mill that was sold", "the boundary of a godown"
    for looking_for in (first, second):
        large.reader.search(looking_for, kind="judgments")
    of = {looking_for: [one["label"] for one in large.reader.search(looking_for, kind="judgments", page=2)["judgments"]] for looking_for in (first, second)}
    assert of[first] != of[second]
    narrowed = large.reader.search(first, kind="judgments", page=2, from_year=1990)["judgments"]
    assert narrowed and all(int(one["points_to"].rpartition(", ")[0][-5:-1]) >= 1990 for one in narrowed)


def test_27_17_what_the_reader_has_already_comes_as_its_label_and_gives_its_place_to_something_new(large):
    question = {"looking_for": "notice of the sale of a mill", "states": ["Telangana"]}
    before = large.reader.search(**question)
    had = [one["label"] for one in before["judgments"] if one["shown"] == IN_FULL]
    after = large.reader.search(**question, has=had)
    assert len(had) == 5 and [one["label"] for one in after["judgments"] if one["shown"] == IN_FRONT] == had
    count = lambda found, shown: sum(one["shown"] == shown for one in found["judgments"])
    assert [count(after, shown) for shown in (IN_FULL, A_FEW_LINES, ONE_LINE)] == [5, 5, 20], "the page has as much that is new as before"
    old, new = ([one["label"] for one in found["judgments"]] for found in (before, after))
    assert set(old) < set(new) and len(new) == len(set(new)) == 35
    assert set(told(large.reader, **question).whole) == {one["label"] for one in (*before["acts"], *before["cited"], *before["judgments"]) if one["whole"]}, (
        "what was cut short is not in front of it")
    assert not all(one["whole"] for one in before["judgments"])
    words = told(large.reader, **question, has=had).words
    for one in after["judgments"]:
        if one["shown"] == IN_FRONT:
            assert f"[{one['label']}] {one['points_to']}{cited(one)}: in front of you already." in words
    # Turning the page then leaves nothing out.
    everything = set(new)
    for number in (2, 3, 4, 5, 6):
        everything |= {one["label"] for one in large.reader.search(**question, has=had, page=number)["judgments"]}
    assert {one.partition(".")[0] for one in everything if one.startswith("J")} == {one.partition(".")[0] for one in _all(large, question)}
    large.reader.library.page = Page(had=False)
    try:
        assert not any(one["shown"] == IN_FRONT for one in large.reader.search(**question, has=had)["judgments"])
    finally:
        large.reader.library.page = Page()


def _all(large, question):
    found, number = [], 1
    while True:
        page = large.reader.search(**question, page=number)
        found += [one["label"] for one in page["judgments"]]
        if not page["more"]:
            return found
        number += 1


def test_the_steps_lead_from_the_page_as_it_was_to_the_page_as_it_is():
    assert STEPS[0][1] == TODAY and STEPS[-1][1] == Page() and len({page for _, page in STEPS}) == len(STEPS) == 7


# ------------------------------------------------------------------------------------------- a judgment is told by its court and its year ---

MILLS = "Zenora Mills vs Velgonda"


def of_both(year):
    """A judgment of each of the two High Courts, between the same parties and in the same year, among those of strangers."""
    return OnlyNames((MILLS, HC, year, []), (MILLS, TG, year, []), *crowd(40))


@pytest.mark.parametrize("said, whose", [
    ("Telangana High Court, 2021", TG), ("High Court for the State of Telangana, 2021", TG), ("High Court at Hyderabad, 2021", TG), ("A.P. High Court, 2021", HC),
    ("High Court of Andhra Pradesh at Amaravati, 2021", HC)])
def test_27_4_since_2019_a_judgment_of_the_one_high_court_is_not_opened_for_one_of_the_other(said, whose):
    both, asked = of_both(2021), f"Zenora Mills v. Velgonda ({said})"
    assert next(one.court for one in both.held if one.case == both.find(asked).case) == whose
    other = OnlyNames((MILLS, HC if whose == TG else TG, 2021, []), *crowd(40))
    assert other.opened(asked) is None and other.near(asked) == [MILLS] and "it is from the " in " ".join(other.find(asked).about)


@pytest.mark.parametrize("said", ["Telangana High Court", "A.P. High Court", "High Court at Hyderabad", "High Court for the State of Telangana, 2018"])
def test_27_4_up_to_2018_they_had_one_court_by_whichever_name_it_is_called(said):
    one = OnlyNames((MILLS, HC, 2018, []), *crowd(40))
    assert one.opened(f"Zenora Mills v. Velgonda ({said})") == MILLS
    if "," not in said:
        assert OnlyNames((MILLS, HC, 1999, []), *crowd(40)).opened(f"Zenora Mills v. Velgonda ({said})") == MILLS


def test_27_4_a_courts_own_number_and_its_state_go_by_the_year_as_well():
    for court, own, others in ((TG, "2021 TSHC 5", "2021 APHC 5"), (HC, "2021 APHC 5", "2021 TSHC 5")):
        held = OnlyNames((MILLS, court, 2021, []), ("Kistavva vs State", court, 2021, []), *crowd(40))
        assert held.opened(f"Zenora Mills v. Velgonda, {own}") == MILLS and held.opened(f"Zenora Mills v. Velgonda, {others}") is None
        assert f"cannot be {others}" in " ".join(held.find(f"Zenora Mills v. Velgonda, {others}").about)
        its, strange = ("Telangana", "Andhra Pradesh") if court == TG else ("Andhra Pradesh", "Telangana")
        assert held.opened(f"Kistavva v. State of {its}") == "Kistavva vs State" and held.opened(f"Kistavva v. State of {strange}") is None
    before = OnlyNames(("Kistavva vs State", HC, 2010, []), *crowd(40))
    assert before.opened("Kistavva v. State of Telangana") == before.opened("Kistavva v. State of Andhra Pradesh") == "Kistavva vs State"


def test_27_10_the_judgments_of_a_third_high_court_are_told_by_their_names_and_their_own_air():
    held = OnlyNames((MILLS, KA, 1984, [("1984 AIR 121", True)]), ("Kistavva vs Dharmoji", SC, 1984, [("1984 AIR 121", True)]),
                     ("Dharmoji vs Kistavva", HC, 1984, [("1984 AIR 121", True)]), ("Pullamma vs State", KA, 1990, []), *crowd(40))
    for name, its in ((MILLS, "Karnataka High Court"), ("Kistavva vs Dharmoji", "SC"), ("Dharmoji vs Kistavva", "A.P. High Court")):
        assert held.opened(f"1984 AIR 121 ({its})") == name or held.opened(f"{name.replace(' vs ', ' v. ')}, 1984 AIR 121 ({its})") == name
    assert set(held.near("1984 AIR 121")) == {MILLS, "Kistavva vs Dharmoji", "Dharmoji vs Kistavva"}, "written so, it may be any court's"
    assert held.opened("Zenora Mills v. Velgonda (A.P. High Court)") is None
    assert held.opened("Pullamma v. State of Karnataka") == "Pullamma vs State" and held.opened("Pullamma v. State of Telangana") is None
