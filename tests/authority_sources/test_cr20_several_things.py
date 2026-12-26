"""CR-20: one request can carry several things to look for, and each has a page of its own (docs/step-4/report.md, whose lines the numbers name). Every
Act, judgment and party here is invented."""
import json
from types import SimpleNamespace

import pytest

from nm.authority_sources import search
from nm.authority_sources.cards import ACTS, H19, IN_FRONT, IN_FULL, JUDGMENTS, NOT_REACHED, REFUSED, each_thing
from nm.authority_sources.cards import FAILED as COULD_NOT
from nm.authority_sources.page import TODAY
from nm.engine.tools import Tools
from nm.shared.failures import Failure
from tests.authority_sources.small_library import OF_MORE_COURTS, Reader, _judgment, make
from tests.authority_sources.test_cr27_courts_and_page import EMAIL, OF_TELANGANA, named, told

SUPREME = "Supreme Court of India"
RENT, GODOWN = "When does the hire fall due?", "May the keeper of a godown hold back the goods?"
#: What makes up a page, and nothing that is said once for the whole request.
A_PAGE = ("acts", "cited", "judgments", "courts", "page", "more", "not_searched", "coverage")


@pytest.fixture
def more(tmp_path):
    make(tmp_path, judged=OF_MORE_COURTS)
    return Reader(tmp_path)


def pages(found):
    return [found, *found["also"]]


def places(page):
    return [*page["acts"], *page["cited"], *page["judgments"]]


# ----------------------------------------------------------------------------------------------- each has a page of its own (20.1) ---


def test_20_1_each_thing_has_the_page_that_it_would_have_by_itself(more):
    """Each with its own Act, courts, States and years. What an earlier one has given is told apart, so each is asked here about something else."""
    things = [{"looking_for": EMAIL, "kind": JUDGMENTS, "states": ["Telangana"]}, {"looking_for": "godown", "act": "The Telangana Godowns Act, 1960", "kind": ACTS},
              {"looking_for": GODOWN, "kind": JUDGMENTS, "other_states": [{"state": "Karnataka", "why": "The courts here are silent."}]},
              {"looking_for": "the boundary in dispute", "kind": JUDGMENTS, "states": ["Andhra Pradesh"], "from_year": 2004, "to_year": 2004}]
    together = more.search(**things[0], also=things[1:])
    assert len(pages(together)) == 4
    for thing, page in zip(things, pages(together), strict=True):
        alone = more.search(**({"states": ["Telangana"]} | thing))
        assert [one["label"] for one in places(page)] == [one["label"] for one in places(alone)] != []
        assert {name: page[name] for name in ("courts", "page", "more", "coverage", "not_searched")} == {
            name: alone[name] for name in ("courts", "page", "more", "coverage", "not_searched")}
    # The words of each are its own: nothing of one page stands on another.
    assert [one["points_to"] for one in pages(together)[1]["acts"]] == ["The Telangana Godowns Act, 1960, section 3"]
    assert named(pages(together)[2], "High Courts for Karnataka") == ["Basava vs Mallamma 2010"]
    assert named(pages(together)[3]) == ["Balayya vs State 2004"]


def test_20_1_the_states_of_the_forum_hold_for_every_thing_that_names_none_of_its_own(more):
    found = more.search(EMAIL, states=["Telangana"], also=[{"looking_for": RENT}, {"looking_for": RENT, "states": ["Andhra Pradesh"]}, {"looking_for": GODOWN, "states": None}])
    courts = [[one["court"] for one in page["courts"]] for page in pages(found)]
    assert courts[0] == courts[1] == courts[3] and OF_TELANGANA in courts[0]
    assert OF_TELANGANA not in courts[2] and "High Court of Andhra Pradesh" in courts[2]
    assert each_thing({"looking_for": "a", "act": "X", "from_year": 2000, "states": ["Goa"], "page": 2, "also": [{"looking_for": "b", "act": None}]}) == [
        {"looking_for": "a", "act": "X", "from_year": 2000, "states": ["Goa"], "page": 2}, {"looking_for": "b", "states": ["Goa"]}], "nothing else is taken over"


def test_20_1_a_request_for_one_thing_is_what_it_was(more):
    alone = more.search(EMAIL, states=["Telangana"])
    assert "also" not in alone
    for nothing in ([], None):
        assert more.search(EMAIL, states=["Telangana"], **({} if nothing is None else {"also": nothing})) == alone


def test_20_1_a_later_page_of_one_of_them_goes_on_where_it_stopped(tmp_path):
    """The next page is asked for with that thing alone, or beside others."""
    from tests.authority_sources.small_library import invented
    make(tmp_path, judged=[*OF_MORE_COURTS, *invented(60)])
    reader = Reader(tmp_path)
    first = reader.search("suit", also=[{"looking_for": "notice of appeal", "kind": JUDGMENTS}])["also"][0]
    assert first["more"] is True
    next_page = reader.search("notice of appeal", kind=JUDGMENTS, page=2)
    beside = reader.search("mill", also=[{"looking_for": "notice of appeal", "kind": JUDGMENTS, "page": 2}])["also"][0]
    assert named(next_page) == named(beside) and next_page["page"] == beside["page"] == 2
    assert not set(named(first)) & set(named(next_page))


def test_20_1_what_is_said_for_the_whole_request_is_said_once(more):
    answer = told(more, looking_for=EMAIL, states=["Telangana"], also=[{"looking_for": RENT}, {"looking_for": GODOWN}])
    assert answer.words.count("Library edition ") == 1 and answer.words.count("Holdings are incomplete.") == 1
    at = [answer.words.index(f"\u201c{one}\u201d") for one in (EMAIL, RENT, GODOWN)]
    assert at == sorted(at), "each page stands under what was looked for, in the order in which it was asked"
    assert "section 12A: in front of you already." in answer.words[at[1]:at[2]]
    boundary = "(1) It names the boundary of the godown."
    assert boundary in answer.words[at[2]:] and boundary not in answer.words[:at[2]], "found by its own words, and by none of the others"
    alone = told(more, looking_for=EMAIL, states=["Telangana"])
    assert "\u201c" + EMAIL not in alone.words, "one thing alone reads as it did"


# ---------------------------------------------------------------------------------------------------------------- once in full (20.2) ---


def test_20_2_what_two_of_them_bring_up_is_given_in_full_once(more):
    found = more.search(EMAIL, states=["Telangana"], also=[{"looking_for": "A notice by email", "states": ["Telangana"]}])
    first, second = pages(found)
    in_full = [{one["label"] for one in places(page) if one["shown"] == IN_FULL} for page in (first, second)]
    again = {one["label"]: one["shown"] for one in places(second) if one["label"] in in_full[0]}
    assert in_full[0] and again and set(again.values()) == {IN_FRONT} and not in_full[0] & in_full[1]
    answer = told(more, looking_for=EMAIL, states=["Telangana"], also=[{"looking_for": "A notice by email", "states": ["Telangana"]}])
    words = "1. The tenant had a notice by email."
    assert answer.words.count(words) == 1 and "in front of you already." in answer.words
    # Every label is before the lead once, however often it came up.
    assert len(answer.labels) == len(set(answer.labels)) and len(answer.whole) == len(set(answer.whole))


def test_20_2_a_passage_too_long_for_a_page_comes_once_with_the_same_words_and_again_with_others(tmp_path):
    """Of a long passage the page shows the part that was found."""
    lease, mill = "The lease of the godown ends. " * 80, "The mill was closed by the notice. " * 80
    make(tmp_path, judged=[("Supreme Court", _judgment("SC_2001_LONG_VS_SHORT", "Long vs Short", SUPREME, 2001, [("1", 1, 2, lease), ("1", 2, 2, mill)]))])
    reader = Reader(tmp_path)
    same = reader.search("lease of the godown", kind=JUDGMENTS, also=[{"looking_for": "the godown and its lease", "kind": JUDGMENTS}])
    [one], [two] = (page["judgments"] for page in pages(same))
    assert one["shown"] == IN_FULL and not one["whole"] and len(one["words"]) == 2_000 and two["shown"] == IN_FRONT
    other = reader.search("lease of the godown", kind=JUDGMENTS, also=[{"looking_for": "the mill was closed", "kind": JUDGMENTS}])
    [one], [two] = (page["judgments"] for page in pages(other))
    assert one["label"] == two["label"] and one["shown"] == two["shown"] == IN_FULL and one["words"][:20] != two["words"][:20]


def test_20_2_it_comes_once_also_where_the_page_is_that_of_step_3(more):
    """The switches of the page say what is told apart between two requests, never whether one request says the same twice."""
    more.library.page = TODAY
    first, second = pages(more.search(EMAIL, also=[{"looking_for": EMAIL}]))
    in_full = [{one["label"] for one in places(page) if one["shown"] == IN_FULL} for page in (first, second)]
    assert in_full[0] and not in_full[0] & in_full[1] and in_full[0] <= {one["label"] for one in places(second) if one["shown"] == IN_FRONT}


# ----------------------------------------------------------------------------------------------------- what cannot be done, or not in time ---


def ticking(monkeypatch, each):
    """Every search of one thing takes so many seconds."""
    now = [100.0]
    monkeypatch.setattr(search, "perf_counter", lambda: now[0])
    looks = search.Searching._look

    def slow(self, *given):
        now[0] += each.pop(0) if isinstance(each, list) else each
        return looks(self, *given)
    monkeypatch.setattr(search.Searching, "_look", slow)


@pytest.mark.parametrize("each, done", [(0.5, 10), (2, 2), (2.5, 2), (2.6, 1), (60, 1)])
def test_20_3_a_request_that_would_take_longer_than_its_card_allows_gives_what_is_ready(more, monkeypatch, each, done):
    ticking(monkeypatch, each)
    found = more.search(EMAIL, also=[{"looking_for": f"{RENT} {at}"} for at in range(9)])
    reached = [page for page in pages(found) if "not_done" not in page]
    assert len(reached) == done and len(pages(found)) == 10, "the first is always looked for"
    assert each * done <= H19.bound or done == 1
    assert all(page["not_done"] == {"why": NOT_REACHED} and not places(page) and not page["courts"] for page in pages(found)[done:])


def test_20_3_it_goes_by_the_longest_of_them_so_far(more, monkeypatch):
    ticking(monkeypatch, [0.1, 2.4, 0.3, 0.1])
    found = more.search(EMAIL, also=[{"looking_for": RENT}, {"looking_for": GODOWN}, {"looking_for": "mill"}])
    assert ["not_done" in page for page in pages(found)] == [False, False, False, True]


def test_20_3_the_lead_is_told_what_was_not_reached_and_to_ask_for_it_again(more, monkeypatch):
    ticking(monkeypatch, 3)
    answer = told(more, looking_for=EMAIL, also=[{"looking_for": RENT}, {"looking_for": GODOWN}])
    assert f"Not looked for yet, because one request has only so much time: \u201c{RENT}\u201d; \u201c{GODOWN}\u201d. Ask for them again." in answer.words
    assert answer.status == "partial" and answer.complete, "what was looked for was looked for"
    assert "nothing was found" not in answer.words[answer.words.index(RENT):], "20.7"


def test_what_is_wrong_with_one_thing_is_said_of_that_thing_alone(more):
    wrong = {"looking_for": "hire", "act": "The Leases Act, 1902"}
    for request, at in (({"looking_for": EMAIL, "also": [wrong, {"looking_for": RENT}]}, 1), ({**wrong, "also": [{"looking_for": EMAIL}, {"looking_for": RENT}]}, 0)):
        found = more.search(**request)
        assert [page.get("not_done", {}).get("why") for page in pages(found)] == [REFUSED if one == at else None for one in range(3)]
        assert pages(found)[at]["not_done"]["field"] == "act" and "The Leases Act, 1901" in pages(found)[at]["not_done"]["near"]
        assert all(places(page) for one, page in enumerate(pages(found)) if one != at)
        answer = told(more, **request)
        assert "\u201chire\u201d: this could not be done. act: the library holds no Act of exactly this title. Search without it, or with one of these: The Leases Act, 1901" in answer.words
        assert answer.status == "partial" and answer.complete
    for empty, field in (({"looking_for": "  "}, "looking_for"), ({"looking_for": RENT, "from_year": 2001, "to_year": 2000}, "to_year")):
        assert more.search(EMAIL, also=[empty])["also"][0]["not_done"]["field"] == field
        with pytest.raises(Failure) as alone:
            more.search(**empty)
        assert alone.value.code == "handover.refused" and alone.value.field == field, "one thing alone is refused as it was"


def test_where_nothing_of_it_can_be_done_the_request_is_refused_and_not_searched(more):
    answer = told(more, looking_for="hire", act="The Leases Act, 1902", also=[{"looking_for": "godown", "act": "The Godown Act"}])
    assert (answer.status, answer.complete, answer.labels) == ("refused", False, ()) and answer.words.count("this could not be done.") == 2


def test_where_the_library_cannot_be_read_for_one_thing_that_is_said_of_it_and_the_others_stand(more, monkeypatch):
    held = more.library._held
    monkeypatch.setattr(more.library, "_held", lambda kind: held(kind) if kind == JUDGMENTS else (_ for _ in ()).throw(Failure("library.unavailable")))
    found = more.search(RENT, kind=ACTS, also=[{"looking_for": EMAIL, "kind": JUDGMENTS}])
    assert pages(found)[0]["not_done"] == {"why": COULD_NOT} and places(pages(found)[1])
    answer = told(more, looking_for=RENT, kind=ACTS, also=[{"looking_for": EMAIL, "kind": JUDGMENTS}])
    assert f"\u201c{RENT}\u201d: the library could not be read just now, so this was not looked up. That does not mean that the library holds nothing on it." in answer.words
    # Where no part of the library can be read, the request fails as it did.
    with pytest.raises(Failure) as nothing:
        more.search(RENT, kind=ACTS, also=[{"looking_for": GODOWN, "kind": ACTS}])
    assert nothing.value.code == "library.unavailable"


def test_a_fault_that_is_not_about_the_one_thing_fails_the_request(more, monkeypatch):
    """Of one thing it is said that it was refused, or that the library could not be read for it. Any other failure is kept from nobody."""
    a_page = more.library._a_page

    def breaks(*given, looking_for, **asked):
        if looking_for == RENT:
            raise Failure("store.busy")
        return a_page(*given, looking_for=looking_for, **asked)
    monkeypatch.setattr(more.library, "_a_page", breaks)
    with pytest.raises(Failure) as broken:
        more.search(EMAIL, also=[{"looking_for": RENT}])
    assert broken.value.code == "store.busy"


def test_supplied_law_comes_once_with_the_first_pages_and_not_with_later_ones(more, monkeypatch):
    circular = {"label": "S1.1", "points_to": "An invented circular, page 1", "words": "The keeper of a godown keeps a register."}
    monkeypatch.setattr(more.library._store, "supplied_current", lambda **_: {"passages": [circular]})
    for first, second in ((1, 1), (1, 2), (2, 1)):
        found = more.search(EMAIL, page=first, also=[{"looking_for": RENT, "page": second}])
        assert [one["label"] for one in found["supplied"]] == ["S1.1"] and "supplied" not in found["also"][0]
    assert "supplied" not in more.search(EMAIL, page=2, also=[{"looking_for": RENT, "page": 2}])


def test_20_7_a_page_with_nothing_on_it_says_what_was_done_and_not_that_there_is_no_such_law(more):
    answer = told(more, looking_for="zzz", kind=JUDGMENTS, also=[{"looking_for": "yyy", "kind": JUDGMENTS, "from_year": 1900, "to_year": 1901}])
    assert "From the judgments: nothing was found in this search." in answer.words
    assert "does not establish the absence of law" in answer.words and "not held" not in answer.words.casefold()


# -------------------------------------------------------------------------------------------------------------- what the lead may ask ---


def test_20_6_and_20_8_the_field_may_be_left_out_and_names_no_number(more):
    tools = Tools(SimpleNamespace(search=more.library.search, read=more.library.read))
    offered = next(one for one in tools.offered if one["name"] == "search_the_library")
    takes = json.loads(offered["takes"])
    assert "null" in takes["properties"]["also"]["type"] and "maxItems" not in json.dumps(takes["properties"]["also"]) and "minItems" not in json.dumps(takes)
    its = takes["properties"]["also"]["items"]["properties"]
    assert set(its) == set(takes["properties"]) - {"also"}, "a further thing can say all that the first can"
    assert tools.line("search_the_library", json.dumps({"looking_for": EMAIL, "also": [{"looking_for": RENT}, {"looking_for": GODOWN}]})) == (
        f"Searching the law: {EMAIL}; {RENT}; {GODOWN}")
    for wrong in ("x", [1], [{"act": "x"}], {"looking_for": "x"}, 3):
        assert tools.line("search_the_library", json.dumps({"looking_for": EMAIL, "also": wrong})) == f"Searching the law: {EMAIL}"
        answer = tools.use("search_the_library", json.dumps({"looking_for": EMAIL, "also": wrong}), account=more.account, matter=more.matter)
        assert answer.status == "refused" and answer.words.startswith("This could not be done. also")
