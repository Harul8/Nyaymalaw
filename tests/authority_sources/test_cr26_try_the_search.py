"""CR-26: the search has a test of its own (docs/step-4/report.md). The numbers in the names are the lines of that list."""
import hashlib
import json
import random
import re
from dataclasses import replace
from itertools import zip_longest
from types import SimpleNamespace

import pytest

from nm.authority_sources import Library
from nm.authority_sources.cards import ACTS, JUDGMENTS
from nm.authority_sources.page import STEPS, TODAY, Page
from nm.engine.tools import Tools
from nm.shared import identifiers
from nm.shared.failures import Failure
from tests.authority_sources.small_library import HC, KNOWN, LEASES_AP, LEASES_TG, SC, TG, Meanings, _judgment, invented, make
from tools import try_the_search
from tools.try_the_search import Labels


# Twelve judgments of twelve words each. The more often one says "godown", the nearer it stands when the search goes by words.
def _godown(at):
    return f"GODOWN_{at:02}"


GODOWNS = [("Supreme Court", _judgment(_godown(at), f"Party{at} vs Other{at}", SC, 1980 + at, [("1", 1, 1, " ".join(["godown"] * (13 - at) + ["mill"] * (at - 1)))]))
           for at in range(1, 13)]


@pytest.fixture
def library(tmp_path_factory):
    """The folder of a library with those twelve judgments, and what opens it."""
    place = tmp_path_factory.mktemp("library")
    make(place, judged=GODOWNS)
    return SimpleNamespace(place=place, opened=lambda labels: Library(labels, place, meaning=Meanings()))


@pytest.fixture
def run(library, tmp_path, capsys):
    """Puts some questions through the tool, and gives what it printed."""
    def run(questions, *given, opened=None):
        file = tmp_path / "questions.jsonl"
        file.write_text(questions if isinstance(questions, str) else "\n".join(json.dumps(one) for one in questions), encoding="utf-8")
        capsys.readouterr()
        try_the_search.main([str(file), *given], opened=opened or library.opened)
        return capsys.readouterr().out
    return run


def question(name, *right, asked="godown", of="by hand", **more):
    return {"id": name, "set": of, "asked": asked, "right": [one if isinstance(one, dict) else {"judgment": one} for one in right], **more}


def figures(printed):
    """The table, by set: how many questions, how many in the first 1, 3, 5 and 10, on the page, not found."""
    rows = [re.split(r"\s{2,}", line.strip()) for line in printed.splitlines()]
    at = next(number for number, row in enumerate(rows) if row[0] == "set")
    assert rows[at] == ["set", "questions", "in first 1", "in first 3", "in first 5", "in first 10", "on the page", "on a later one", "not found",
                        "seconds, middle", "nine in ten at most", "characters"]
    return {row[0]: [int(one) for one in row[1:9]] for row in rows[at + 1:] if len(row) == 12}


BY_WORDS = ("--set", "by_meaning=false")


def test_26_1_and_26_3_each_set_says_how_often_the_right_law_stands_in_the_first_places(run, library):
    questions = [question("a", _godown(1)), question("b", _godown(3)), question("c", _godown(4)), question("d", _godown(10)), question("e", _godown(11)),
                 question("f", _godown(2), of="by machine")]
    questions.append(question("g", "NOT_HELD"))
    printed = run(questions, *BY_WORDS, "--set", "places=10")
    assert figures(printed) == {"by hand": [6, 1, 2, 3, 4, 4, 1, 1], "by machine": [1, 0, 1, 1, 1, 1, 0, 0], "all": [7, 1, 3, 4, 5, 5, 1, 1]}
    # What is counted is what the lead is given, letter for letter.
    labels = Labels()
    asked = library.opened(labels)
    asked.page = Page(by_meaning=False, places=10)
    answer = Tools(SimpleNamespace(search=asked.search, read=asked.read)).use(
        "search_the_library", '{"looking_for": "godown"}', account=identifiers.new("user"), matter=identifiers.new("matter"))
    row = next(re.split(r"\s{2,}", line) for line in printed.splitlines() if line.startswith("by machine"))
    assert row[11] == f"{len(answer.words):,}" and "godown" in answer.words
    assert all(re.fullmatch(r"\d+\.\d\d", one) for one in row[9:11])


def test_26_2_the_library_is_left_as_it_was_and_nothing_is_written_beside_it(run, library, tmp_path, monkeypatch):
    beside = tmp_path / "beside"
    beside.mkdir()
    monkeypatch.chdir(beside)
    before = _bytes_of(library.place)
    run([question("a", _godown(1), {"act": LEASES_AP, "provision": "3"}, asked="let by the year")])
    assert _bytes_of(library.place) == before and not list(beside.iterdir())


def _bytes_of(place):
    return {str(path.relative_to(place)): hashlib.sha256(path.read_bytes()).hexdigest() for path in place.rglob("*") if path.is_file()}


def test_26_3_the_library_is_checked_before_the_first_question_so_that_no_search_is_timed_with_it(run, library):
    order = []

    def opened(labels):
        held = library.opened(labels)
        verify, search = held.verify_now, held.search
        held.verify_now = lambda: order.append("checked") or verify()
        held.search = lambda **asked: order.append("searched") or search(**asked)
        return held
    run([question("a", _godown(1)), question("b", _godown(1))], opened=opened)
    assert order == ["checked", "searched", "searched"]


def test_26_4_the_best_placed_of_several_answers_counts_each_in_its_own_list(run):
    asked = "let year godown"
    printed = run([question("a", _godown(11), _godown(9), _godown(3)), question("b", _godown(12), {"act": LEASES_AP, "provision": "3"}, asked=asked),
                   question("c", {"act": LEASES_TG, "provision": "3"}, asked=asked), question("d", {"act": LEASES_AP, "provision": "4"}, asked=asked)], *BY_WORDS)
    # The two Acts' provisions stand first and second among the provisions, whatever stands among the judgments. One of another number is not there.
    assert figures(printed) == {"by hand": [4, 1, 3, 3, 3, 3, 0, 1]}
    assert "the library holds none of the right answers: 1 (d)." in printed


def test_26_5_what_is_hidden_is_on_no_page_of_that_question_and_on_those_of_the_others(run, library):
    given = []

    def opened(labels):
        held = library.opened(labels)
        search = held.search
        held.search = lambda **asked: given.append((search(**asked), dict(labels.document))) or given[-1][0]
        return held
    printed = run([question("a", _godown(2), hide=_godown(1)), question("b", _godown(1))], opened=opened)
    assert [_godown(1) in documents.values() for _, documents in given] == [False, True]
    assert all(_godown(2) in documents.values() for _, documents in given)
    assert figures(printed)["by hand"][5] == 2
    # Both ways of searching keep to it, each by itself.
    for way in ("by_meaning=false", "by_words=false"):
        given.clear()
        run([question("a", _godown(2), hide=_godown(1))], "--set", way, opened=opened)
        assert _godown(1) not in given[0][1].values() and len(given[0][1]) > 5


def test_26_6_what_is_kept_aside_is_counted_only_when_it_is_asked_for_and_then_by_itself(run):
    questions = [question("a", _godown(1)), question("b", _godown(2), kept_aside=True), question("c", _godown(12), kept_aside=True, of="another")]
    printed = run(questions, *BY_WORDS)
    assert figures(printed) == {"by hand": [1, 1, 1, 1, 1, 1, 0, 0]} and "Kept aside, and not asked: 2." in printed and "another" not in printed
    printed = run(questions, "--kept-aside", *BY_WORDS)
    assert figures(printed) == {"by hand": [1, 0, 1, 1, 1, 1, 0, 0], "another": [1, 0, 0, 0, 0, 1, 0, 0], "all": [2, 0, 1, 1, 1, 2, 0, 0]}
    assert "Only the questions that are kept aside." in printed
    with pytest.raises(SystemExit, match="every one is kept aside"):
        run(questions[1:])


# ------------------------------------------------------------------------------------------------------------------- the settings ---

def as_it_was(library, looking_for):
    """The page of results of step 3, written out here once more: ten places of each kind, from one list by meaning and one by words in turn, and of
    what is longer than 2,000 characters the part that was found."""
    page = {}
    for kind in (ACTS, JUDGMENTS):
        store, lists = library._held(kind), []
        for places, in (store.by_meaning(Meanings().of(looking_for)), store.by_words(looking_for)):
            first = {}
            for hit in store.found_at(places):
                first.setdefault(hit.source, hit.words)
            lists.append(list(first.items()))
        chosen = {}
        for pair in zip_longest(*lists):
            for source, words in filter(None, pair):
                if len(chosen) < 10:
                    chosen.setdefault(source, words)
        page[kind] = []
        for source, words in chosen.items():
            one = store.passage(source)
            whole = len(one.words) <= 2_000
            page[kind].append((one.document, one.place, one.points_to, one.words if whole else words[:2_000], whole))
    return page


def looked_for(seed, how_many):
    """Things to look for, made of the words that the searches know and of some that they do not."""
    chance = random.Random(seed)
    return [" ".join(chance.choices([*KNOWN, "12", "boundary,", "unheard"], k=chance.randint(1, 6))) for _ in range(how_many)]


def test_26_7_one_setting_gives_the_page_of_step_3_exactly(tmp_path):
    make(tmp_path, judged=[*invented(40), *invented(25, folder="Telangana HC", court="High Court of Andhra Pradesh", seed=2)])
    labels = Labels()
    library = Library(labels, tmp_path, meaning=Meanings())
    library.page = TODAY
    account, matter = identifiers.new("user"), identifiers.new("matter")
    for asked in looked_for(7, 150):
        labels.begin()
        found, was = library.search(account=account, matter=matter, looking_for=asked), as_it_was(library, asked)
        for kind, one in ((ACTS, "acts"), (JUDGMENTS, "judgments")):
            assert [(labels.document[each["label"]], each["points_to"], each["words"], each["whole"]) for each in found[one]] == [
                (document, points_to, words, whole) for document, _, points_to, words, whole in was[kind]], asked


def test_26_7_each_setting_changes_its_own_part_and_nothing_else(run, library):
    questions = [question("a", _godown(2)), question("b", _godown(7))]
    assert figures(run(questions, *BY_WORDS))["by hand"] == [2, 0, 1, 1, 2, 2, 0, 0]
    printed = run(questions, *BY_WORDS, "--set", "places=5")
    assert figures(printed)["by hand"] == [2, 0, 1, 1, 1, 1, 1, 0] and "places=5, places_forum=10," in printed and "by_meaning=false, by_words=true" in printed
    assert figures(run(questions, *BY_WORDS, "--set", "shows=20"))["by hand"] == [2, 0, 1, 1, 2, 2, 0, 0]
    asked, whose = library.opened(Labels()), {"account": identifiers.new("user"), "matter": identifiers.new("matter")}
    asked.page = TODAY
    longer = asked.search(looking_for="godown", **whose)["judgments"]
    asked.page = replace(TODAY, shows=20)
    shorter = asked.search(looking_for="godown", **whose)["judgments"]
    assert [one["label"] for one in shorter] == [one["label"] for one in longer] and not any(one["whole"] for one in shorter)
    assert [one["words"] for one in shorter] == [one["words"][:20] for one in longer] and all(one["whole"] for one in longer)
    for name, left in (("by_meaning", "by words"), ("by_words", "by meaning")):
        asked.page = Page(**{name: False})
        assert {row["method"] for row in asked.search(looking_for="godown", **whose)["coverage"]} == {left}
    for wrong, told in (("scores=true", "There is no setting 'scores'. The settings are: own_part, once, by_citation,"),
                        ("places=many", "places is now 20. Give a value of the same kind."), ("places=true", "places is now 20"), ("by_words=1", "by_words is now true")):
        with pytest.raises(SystemExit, match=re.escape(told)):
            run(questions, "--set", wrong)


def test_26_8_a_search_that_is_made_worse_comes_out_worse(run):
    # The right section says "hire", and no word of the question.
    questions = [question("a", {"act": "UNION_1901_LEASES", "provision": "12A"}, asked="rent"), question("b", _godown(4))]
    assert figures(run(questions))["by hand"][5] == 2
    assert figures(run(questions, "--set", "by_meaning=false"))["by hand"][5] == 1
    assert figures(run(questions, "--set", "places=1"))["by hand"][5] < 2


def test_26_9_a_line_that_is_no_question_is_refused_by_its_number_and_nothing_is_counted(run):
    whole = question("a", _godown(1))
    assert figures(run("\ufeff" + json.dumps(whole) + "\n\n"))["by hand"][0] == 1, "nothing but the four fields that must stand there; an empty line is none"
    separated = json.dumps(question("a", _godown(1), asked="godown\u2028mill"), ensure_ascii=False)
    assert figures(run(separated))["by hand"][0] == 1, "a line ends where the file says, and at no mark within a question"
    for wrong, told in ((whole | {"kept_asde": True}, "an unrecognised field: the card has no such field"), ({**whole, "right": []}, "right: "),
                        ({**whole, "right": [{"act": "X"}]}, "right: "), ({**whole, "right": [{"judgment": "A", "provision": "1"}]}, "right: "),
                        ({name: value for name, value in whole.items() if name != "asked"}, "asked: it is missing"), ({**whole, "asked": " "}, "asked: it is empty"),
                        (whole, "id: another question has the same"), ({**whole, "id": "b", "hide": _godown(1)}, "hide: it is the only right answer"),
                        ({**whole, "states": "Telangana"}, "states: it is not a list"), ({**whole, "states": ["Telengana"]}, "states: "),
                        ({**whole, "kept_aside": "no"}, "kept_aside: ")):
        with pytest.raises(SystemExit) as told_so:
            run([whole, wrong])
        assert str(told_so.value).startswith(f"Line 2 of the questions cannot be used: {told}") and str(told_so.value).endswith("Nothing was counted.")
    with pytest.raises(SystemExit, match="Line 3 of the questions cannot be used: it is not JSON"):
        run(json.dumps(whole) + "\n\n{'id': 'b'}")


def test_26_10_no_setting_is_offered_to_an_ai_and_none_can_be_given(library):
    asked = library.opened(Labels())
    tools = Tools(SimpleNamespace(search=asked.search, read=asked.read))
    settings = set(vars(TODAY)) | {"hidden"}
    for one in tools.offered:
        assert not settings & set(json.loads(one["takes"])["properties"])
    whose = {"account": identifiers.new("user"), "matter": identifiers.new("matter")}
    for name, value in vars(TODAY).items():
        assert tools.use("search_the_library", json.dumps({"looking_for": "godown", name: value}), **whose).status == "refused"
    assert asked.page == Page()


def test_26_11_what_is_printed_has_no_words_of_a_question(run, capsys):
    secret = "zamorin godown quinquereme"
    printed = run([question("a", _godown(12), asked=secret, states=["Goa"]), question("b", _godown(1), asked=secret, kept_aside=True)])
    assert "Goa" not in printed
    for wrong in (question("a", asked=secret), question("a", _godown(1), asked=secret, states=["Ruritania"])):
        with pytest.raises(SystemExit) as told:
            run([wrong])
        printed += str(told.value) + capsys.readouterr().out
    assert not [word for word in (*secret.split(), "Ruritania") if word in printed]


def test_a_library_that_cannot_be_searched_gives_no_figures(library, run):
    class Gone:
        def of(self, _):
            raise Failure("library.unavailable", kind="NoModel")
    printed = run([question("a", _godown(1))], opened=lambda labels: Library(labels, library.place, meaning=Gone()))
    assert "Not searched in every way: 1 (a)." in printed
    for name in ("bare_acts.lineage.json", "judgments.lineage.json"):
        (library.place / ".nm" / "retrieval" / name).unlink()
    with pytest.raises(SystemExit, match="nothing was counted"):
        run([question("a", _godown(1))])
    with pytest.raises(SystemExit, match="not one that the owner has approved"):
        run([question("a", _godown(1))], opened=lambda labels: Library(labels, library.place, meaning=Meanings(), expected_edition="another"))


# --------------------------------------------------------------------------------------------- what CR-27 adds to it: the courts and the page ---

@pytest.fixture
def courts(tmp_path_factory):
    """Thirty judgments of the Supreme Court on a godown, thirty of Telangana's High Court since 2019, and one of Andhra Pradesh's since then."""
    place = tmp_path_factory.mktemp("courts")
    rows = lambda court, letter, count, year: [_judgment(f"{letter}_{at:02}", f"{letter}{at} vs Other{at}", court, year, [("1", 1, 1, " ".join(
        ["godown"] * (count + 1 - at) + ["mill"] * (at - 1)))]) for at in range(1, count + 1)]
    make(place, judged=[*(("Supreme Court", one) for one in rows(SC, "S", 30, 1990)), *(("Telangana HC", one) for one in rows(TG, "T", 30, 2020)),
                        *(("Andhra HC", one) for one in rows(HC, "A", 1, 2020))])
    return lambda labels: Library(labels, place, meaning=Meanings())


def test_a_judgments_place_is_the_one_in_its_courts_part_and_the_states_go_to_the_search(run, courts):
    questions = [question("a", "S_02", states=["Telangana"]), question("b", "T_02", states=["Telangana"]), question("c", "T_12", states=["Telangana"]),
                 question("d", "S_25"), question("e", "A_01", states=["Telangana"]), question("f", "A_01", states=["Andhra Pradesh"])]
    printed = run(questions, *BY_WORDS, opened=courts)
    # In "c" and "d" the right judgment stands after the twenty and the ten places of the first page; "e" names a State whose court it is not.
    assert figures(printed) == {"by hand": [6, 1, 3, 3, 3, 3, 2, 1]}


def test_the_page_of_step_3_and_each_step_from_it_can_be_counted_in_one_run(run, courts):
    questions = [question("a", "S_12", states=["Telangana"]), question("b", "T_01", states=["Telangana"])]
    today, now = run(questions, "--today", *BY_WORDS, opened=courts), run(questions, *BY_WORDS, opened=courts)
    assert "own_part=false" in today and "places=10" in today and "own_part=true" in now and "places=20" in now
    assert figures(today)["by hand"][5] == 1 and figures(now)["by hand"][5] == 2, "twelve of the Supreme Court's come first, and ten places were all"
    steps = run(questions, "--steps", *BY_WORDS, opened=courts)
    tables = steps.split("Page of results: ")[1:]
    assert len(tables) == len(STEPS) and [figures(one) for one in (tables[0], tables[-1])] == [figures(today), figures(now)]
    assert tables[0].startswith("own_part=false") and tables[1].startswith("own_part=true") and all(len(one.partition(".\n")[0].split(", ")) < 8 for one in tables[1:])
    for name, _ in STEPS:
        assert f"{name[0].upper()}{name[1:]}." in steps
    with pytest.raises(SystemExit):
        run(questions, "--today", "--steps", opened=courts)
