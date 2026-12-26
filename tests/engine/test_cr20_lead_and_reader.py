"""CR-20: the lead and the reader look for several things in one request, and each of them stands or falls by itself (docs/step-4/report.md, whose lines the
numbers name). With scripted models and the stand-in library."""
import json
from functools import partial

import pytest

from nm.authority_sources.cards import FAILED, H19, NOT_REACHED, REFUSED
from nm.engine.inquiry import Inquiry, recorded, recovered
from nm.engine.tools import Answer, Tools
from nm.shared.failures import Failure
from standins.gateway import Scripted, asks, hand_in, in_order
from standins.library import PASSAGES, LibraryStandIn
from tests.engine.test_lead import Turn, read
from tests.test_s11_review import _engine, decision
from tests.test_s44_standing import BEFORE, E1, E2, EXACT, NEW, OLD, POINT, claim, compare
from tests.test_s44_standing import engine as comparing

LETTER, SALE, TITLE = "a notice sent by email", "a suit on a sale of land", "notice under the wrong title"
EXACTLY = ("read_exactly", {"act": "The Leases Act", "provision": "section 12"})
UNDONE = {REFUSED: {"why": REFUSED, "field": "act", "problem": "the library holds no Act of exactly this title", "remedy": "Search with: The Leases Act, 1901.",
                    "near": ["The Leases Act, 1901"]}, FAILED: {"why": FAILED}, NOT_REACHED: {"why": NOT_REACHED}}


def together(first, *others, **more):
    """One request for several things, as a model fills it in: what it does not use it leaves empty."""
    blank = dict.fromkeys(("kind", "act", "states", "other_states", "from_year", "to_year", "page"))
    return "search_the_library", {"looking_for": first, **blank, **more, "also": [blank | (one if isinstance(one, dict) else {"looking_for": one}) for one in others]}


class Undone(LibraryStandIn):
    """A library that has no page for some of the things: what is looked for, and why there is none."""

    def __init__(self, store, without, **more):
        super().__init__(store, **more)
        self.search, self.without = H19.provides("search", self._partly), dict(without)

    def _partly(self, **asked):
        def page(thing, its):
            why = self.without.get(thing["looking_for"])
            return {"acts": [], "judgments": [], "not_searched": [], "not_done": UNDONE[why]} if why else its
        found = self._search(**asked)
        also = [page(thing, its) for thing, its in zip(asked.get("also") or (), found.pop("also", ()), strict=True)]
        edition = found.pop("library")
        return {**page(asked, found), "library": edition, **({"also": also} if also else {})}


@pytest.fixture
def used():
    """What a tool answers, and what is remembered of it, as in one turn of the lead's."""
    def make(without=()):
        turn, research = Turn(in_order()), Inquiry()
        library = Undone(turn.store, without)
        tools = Tools(library)

        def use(name, asked):
            given = json.dumps(asked)
            if (before := research.stopped(name, given, 1)) is None:
                before = tools.use(name, given, account=turn.account, matter=turn.matter)
            research.remember(name, given, 1, before)
            return before
        return use, research, library
    return make


# --------------------------------------------------------------------------------------------------------------- one request, several pages ---


def test_20_1_the_lead_gets_a_page_for_each_and_can_rest_on_all_of_them():
    turn = Turn(in_order(asks(together(LETTER, SALE)), hand_in('It "must be in writing" [P1], and a suit on the sale has three years [P2].')))
    assert turn.run()["saved"] == "yes" and len(turn.library.asked) == 1
    [answer] = turn.model.given[1]["rounds"][0]["answers"]
    first, second = (answer["words"].index(f"What a search for \u201c{one}\u201d gave:") for one in (LETTER, SALE))
    assert first < answer["words"].index("[P1] The Leases Act, 1901, section 12") < second < answer["words"].index("[P2] The Periods Act, 1930, Article 54")
    assert turn.page()["progress"][-1] == f"Searching the law: {LETTER}; {SALE}"


def test_20_1_the_same_answer_comes_back_after_a_break_and_nothing_is_looked_for_twice():
    def stops(call, left=iter([asks(together(LETTER, SALE)), KeyboardInterrupt, hand_in("Yes.")])):
        if (one := next(left)) is KeyboardInterrupt:
            raise one
        return one
    turn = Turn(stops)
    with pytest.raises(KeyboardInterrupt):
        turn.run()
    before = turn.model.given[1]["rounds"][0]["answers"]
    turn.crashed()
    assert turn.run()["saved"] == "yes" and turn.model.given[2]["rounds"][0]["answers"] == before and len(turn.library.asked) == 1


def test_20_1_all_that_is_known_of_such_an_answer_is_kept(used):
    use, _, _ = used({TITLE: REFUSED, SALE: NOT_REACHED})
    name, asked = together(LETTER, {"looking_for": TITLE, "act": "The Leases Act, 1902"}, SALE)
    answer = use(name, asked)
    assert [one.status for _, one in answer.things] == ["complete", "refused", "not reached"]
    assert recovered(recorded(name, json.dumps(asked), 1, answer), name, json.dumps(asked), 1) == answer
    # The words of a page are kept once, with the whole. A refusal's own words are what a corrected request is told by.
    assert [bool(one.words) for _, one in answer.things] == [False, True, False]


@pytest.mark.parametrize("others", [(), (SALE,)], ids=["one thing", "two things"])
def test_20_1_what_is_kept_of_a_search_names_each_passage_once(used, others):
    use, _, _ = used()
    answer = use(*together(LETTER, *others))
    assert len(answer.passages) == len(set(answer.passages)) == len(answer.labels) > 0


def test_20_1_the_reader_can_ask_so_too_and_it_counts_as_the_search_that_a_full_reading_needs():
    """Asked for one at a time, the one that was found would count. That another was not to be had does not undo it."""
    turn = Turn(in_order(asks(together(LETTER, SALE)), hand_in('It "must be in writing" [P1].')))
    library = Undone(turn.store, {TITLE: FAILED})
    checked = Scripted(in_order(asks(together(LETTER, TITLE), EXACTLY), decision("full")), identity="stand-in-review")
    run = _engine(turn.store, turn.model, checked, library).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
    assert run["saved"] == "yes" and len(checked.given) == 2
    assert f"\u201c{TITLE}\u201d: the library could not be read just now" in read(checked.given[1])


@pytest.mark.parametrize("why, enough", [(None, True), (FAILED, False), (REFUSED, False), (NOT_REACHED, False)])
def test_20_1_a_comparison_with_the_new_library_needs_each_of_them(why, enough):
    """What was not looked for in the new library is not compared with it, whatever else the same request brought."""
    turn = Turn(in_order(asks(together(LETTER)), asks(EXACTLY), hand_in(BEFORE, form="short answer")), words=OLD)
    whose, library = dict(account=turn.account, matter=turn.matter), Undone(turn.store, {}, edition=E1)
    checked = Scripted(in_order(asks(together(LETTER)), asks(EXACTLY), decision("full")), identity="stand-in-review")
    assert comparing(turn.store, turn.model, checked, library).run_turn(**whose, turn=turn.turn, hold=turn.hold)["entry"] == "M2"
    library.edition, library._passages, library.without = E2, (*PASSAGES, NEW), {TITLE: why} if why else {}
    job = turn.store.plan_standing(**whose, edition=E2, epoch=1)["standing"]["work"]
    both = asks(together("notice ending lease agreement", TITLE))
    lead = Scripted(in_order(both, EXACT, *[compare([POINT])] * 3))
    checked = Scripted(in_order(both, EXACT, *[decision("full")] * 3), identity="stand-in-review")
    does = partial(comparing(turn.store, lead, checked, library).run_turn, **whose, turn=job, hold=claim(turn.store, turn.account, job))
    if enough:
        assert does()["saved"] == "yes"
    else:
        with pytest.raises(Failure) as refused:
            does()
        assert refused.value.kind == "IncompleteComparison"


# ---------------------------------------------------------------------------------------- each of them is put right, or left open, by itself ---


def test_20_3_what_there_was_no_time_for_is_asked_for_again_and_then_lacks_nothing(used):
    """However often there was no time for it, it was never looked for, so to ask again is no repetition."""
    for again in (together(SALE, states=["Telangana"]), together(TITLE, {"looking_for": SALE, "states": ["Telangana"]}), together(TITLE, SALE, states=["Telangana"])):
        use, research, library = used({SALE: NOT_REACHED})
        for _ in range(3):
            answer = use(*together(LETTER, SALE, states=["Telangana"]))
            assert answer.status == "partial" and answer.complete
        [limit] = research.limits()
        assert SALE in limit and "one request had no time left for it" in limit and LETTER not in limit
        library.without.clear()
        assert use(*again).status == "complete" and research.limits() == [], again


def test_what_was_refused_of_several_is_put_right_by_itself(used):
    use, research, _ = used({TITLE: REFUSED})
    wrong = {"looking_for": TITLE, "act": "The Leases Act, 1902"}
    use(*together(LETTER, wrong))
    [limit] = research.limits()
    assert TITLE in limit and LETTER not in limit
    again = use(*together(TITLE, act="The Leases Act, 1902"))
    assert again.status == "unresolved" and "was not repeated without a correction" in again.words, "the very same was refused already"
    # It is put right by the name that the library offered, in a request of its own or among others.
    for right in (together(TITLE, act="The Leases Act, 1901"), together(SALE, wrong | {"act": "The Leases Act, 1901"})):
        use, research, library = used({TITLE: REFUSED})
        use(*together(LETTER, wrong))
        library.without.clear()
        use(*right)
        assert research.limits() == [], right


def test_the_courts_below_a_reply_are_those_of_all_that_was_looked_for():
    research = Inquiry()
    courts = lambda *of: Answer("", complete=True, status="complete", courts=tuple(  # noqa: E731
        (court, "searched", first, last, None, False) for court, first, last in of))
    research.remember("search_the_library", "{}", 1, Answer("Words.", complete=True, status="partial", things=(
        ('{"looking_for": "a"}', courts(("Supreme Court of India", 1950, 2000))), ('{"looking_for": "b"}', courts(("Supreme Court of India", 2001, 2026))),
        ('{"looking_for": "c", "states": ["Karnataka"]}', courts(("High Court of Karnataka", 1973, 2026))))))
    assert research.courts() == ["Supreme Court of India: judgments of 1950 to 2026", "High Court of Karnataka: judgments of 1973 to 2026"]
