"""CR-23: a whole judgment, or a stretch of it, opens in one request, and a long one comes in parts (docs/step-4/report.md, whose lines the numbers name).
Every judgment here is invented."""
import json

import pytest

from nm.engine.tools import Tools
from nm.shared.failures import Failure
from tests.authority_sources.small_library import JUDGED, SC, Reader, _judgment, make

RAMAYYA = {"judgment": "K. Ramayya vs Sitamma"}
#: Twelve paragraphs of some 9,500 characters each, after an opening of one passage.
LONG = "Chandraiah vs Durgamma"
PARAGRAPHS = [f"{number}. " + f"The court turns to point {number} of the lease. " * 230 for number in range(1, 13)]


@pytest.fixture(scope="module")
def place(tmp_path_factory):
    folder = tmp_path_factory.mktemp("whole")
    make(folder, judged=[*JUDGED, ("Supreme Court", _judgment("SC_2008_CHANDRAIAH_VS_DURGAMMA", LONG, SC, 2008, [
        ("opening of the judgment", 1, 1, "Before three judges, on 2 July 2008."), *((str(at), 1, 1, words) for at, words in enumerate(PARAGRAPHS, 1))]))])
    return folder


@pytest.fixture
def reader(place):
    return Reader(place)


def labels(answer):
    return [one["label"].partition(".")[2] for one in answer["passages"]]


def told(reader, **asked):
    """What the lead reads."""
    return Tools(reader.library).use("read_exactly", json.dumps(asked), account=reader.account, matter=reader.matter).words


def test_23_1_a_whole_judgment_opens_in_one_request(reader):
    whole = reader.read(**RAMAYYA, whole=True)
    assert labels(whole) == ["opening.1", "opening.2", "1", "2", "3"], "every paragraph of it, in its own order"
    assert (whole["part"], whole["parts"]) == (1, 1)
    assert "opening" not in whole, "its opening is there already"
    assert reader.read(label="J1.2", whole=True)["passages"] == whole["passages"], "by the label of any of its passages too"
    assert labels(reader.read(judgment="Balayya vs State (2004)", whole=True)) == ["passage.1", "passage.2"], "where its paragraphs have no numbers"


@pytest.mark.parametrize(("asked", "read"), [
    ({"paragraph": "1", "until": "2"}, ["1", "2"]), ({"until": "1"}, ["opening.1", "opening.2", "1"]), ({"paragraph": "3", "until": "2"}, ["2", "3"]),
    ({"paragraph": "2", "until": "paragraph 3"}, ["2", "3"]), ({"paragraph": "2", "until": "2"}, ["2"]), ({"paragraph": "2", "until": "2", "around": 1}, ["1", "2", "3"])])
def test_23_1_a_stretch_of_it_opens_in_one_request(reader, asked, read):
    assert labels(reader.read(**RAMAYYA, **asked)) == read


def test_23_1_a_stretch_begins_where_a_label_stands_and_must_end_in_the_judgment(reader):
    reader.read(**RAMAYYA)
    reader.read(**RAMAYYA, paragraph="1")
    assert labels(reader.read(label="J1.1", until="3")) == ["1", "2", "3"]
    with pytest.raises(Failure) as refused:
        reader.read(**RAMAYYA, paragraph="1", until="9")
    assert (refused.value.field, refused.value.remedy) == ("until", "It runs from opening.1 to 3.")


def test_23_1_a_long_one_comes_in_parts_and_each_says_which_it_is(reader):
    parts = [reader.read(judgment=LONG, whole=True, part=number) for number in (1, 2, 3)]
    assert [(one["part"], one["parts"]) for one in parts] == [(1, 3), (2, 3), (3, 3)]
    assert [place for one in parts for place in labels(one)] == ["opening.1", *(str(at) for at in range(1, 13))], "each paragraph once, and in its order"
    assert [passage["words"] for one in parts for passage in one["passages"]][1:] == [words.strip() for words in PARAGRAPHS], "and none is cut"
    assert all(20_000 < sum(len(passage["words"]) for passage in one["passages"]) < 50_000 for one in parts)
    assert reader.read(judgment=LONG, whole=True)["passages"] == parts[0]["passages"], "the first, where none is named"
    said = told(reader, judgment=LONG, whole=True, part=2)
    assert said.startswith("Part 2 of 3") and "part 3" in said.partition("\n")[0]
    assert "part 4" not in told(reader, judgment=LONG, whole=True, part=3) and told(reader, judgment=LONG, whole=True, part=3).startswith("Part 3 of 3")
    assert "Part 1" not in told(reader, **RAMAYYA, whole=True), "what comes whole is not called a part"
    stretch = reader.read(judgment=LONG, paragraph="2", until="7")
    assert (labels(stretch), stretch["parts"]) == (["2", "3", "4"], 2), "a stretch that is long comes so too"


def test_23_2_what_came_of_a_long_one_is_in_front_of_the_lead_and_the_rest_is_not(reader):
    whose = dict(account=reader.account, matter=reader.matter)
    second = Tools(reader.library).use("read_exactly", json.dumps({"judgment": LONG, "whole": True, "part": 2}), **whose)
    came = {one["label"] for one in reader.read(judgment=LONG, whole=True, part=2)["passages"]}
    assert came < set(second.whole) and set(second.whole) - came == {"J1.opening.1"} and len(came) == 4, second.whole


def test_23_1_a_part_that_is_not_there_is_refused_with_how_many_there_are(reader):
    with pytest.raises(Failure) as refused:
        reader.read(judgment=LONG, whole=True, part=4)
    assert (refused.value.field, refused.value.problem) == ("part", "what was asked for comes in 3 parts")


def test_23_1_a_single_paragraph_that_is_longer_than_a_part_stays_whole(tmp_path):
    long = "1. " + "The lease was for a year. " * 4000
    make(tmp_path, judged=[("Supreme Court", _judgment("SC_2009_ONE_VS_OTHER", "Eeranna vs Fakiraiah", SC, 2009, [
        ("1", 1, 1, long), ("2", 1, 1, "2. The appeal is allowed.")]))])
    first, second = (Reader(tmp_path).read(judgment="Eeranna vs Fakiraiah", whole=True, part=part) for part in (1, 2))
    assert (labels(first), first["passages"][0]["words"], first["parts"]) == (["1"], long.strip(), 2)
    assert labels(second) == ["2"]


def test_23_1_its_name_is_said_once_for_all_its_paragraphs(reader):
    said = told(reader, **RAMAYYA, whole=True)
    name = "K. Ramayya vs Sitamma And Others, (1999) 1 SCC 1 (Supreme Court of India, 1999)"
    assert said.count(name) == 1 and said.startswith(name)
    assert "[J1.2] paragraph 2:\n2. Counsel argued that it was not enough. We do not agree." in said
    assert f"[J1.1] {name}, paragraph 1" in told(reader, **RAMAYYA, paragraph="1", around=1), "a paragraph with those around it is told as before"


def test_a_provision_is_always_read_whole_and_a_stretch_is_for_judgments(reader):
    section = {"act": "The Leases Act, 1901", "provision": "section 12"}
    assert reader.read(**section, whole=True)["passages"] == reader.read(**section)["passages"]
    with pytest.raises(Failure) as refused:
        reader.read(**section, until="section 13")
    assert (refused.value.field, refused.value.problem) == ("until", "it is for a judgment that the library holds")


def test_of_an_earlier_edition_no_more_than_the_passage_can_be_read_and_that_is_said(reader, tmp_path):
    reader.read(**RAMAYYA, paragraph="1")
    make(tmp_path, revised=True)
    reader.library = Reader(tmp_path).library.__class__(reader.store, tmp_path, meaning=reader.library._meaning)
    for asked in ({"whole": True}, {"until": "3"}):
        found = reader.read(label="J1.1", **asked)
        assert (labels(found), found["about"]) == (["1"], ["Additional historical context is unavailable."])
