"""CR-22: the lead and the reader can ask what later courts said of a judgment, and get it in those courts' own words (docs/step-4/report.md, whose lines
the numbers name). With scripted models. Every judgment here is invented."""
import json

import pytest

from nm.authority_sources import Library
from nm.engine.inquiry import Inquiry
from nm.engine.tools import Tools
from nm.shared.projection import FULL_READING, reading_lacks
from standins.gateway import Scripted, asks, hand_in, in_order
from standins.library import PASSAGES, LibraryStandIn
from tests.authority_sources.small_library import Meanings, make
from tests.authority_sources.test_cr22_later_courts import JUDGED
from tests.engine.test_lead import SEARCH, Turn
from tests.test_cr_shown_first import status
from tests.test_s11_review import _engine, decision

LATER = "read_later_courts"
EXACT = ("read_exactly", {"act": "The Leases Act", "provision": "section 12"})
OVERRULED = "18. The decision in Ramayya is not good law."
#: The stand-in's own passages, and a later judgment that is about its one judgment.
WITH_A_LATER = (*PASSAGES, {"kind": "J", "document": "LAKSHMI", "place": "18", "cites": ["RAMAYYA"], "words": OVERRULED,
                            "points_to": "Lakshmi vs Gopal, (2011) 2 SCC 2 (Supreme Court of India, 2011), paragraph 18"})


def went_back(model, round_number):
    """What the model was given of what it had asked for in the round before."""
    return json.dumps(model.given[round_number]["rounds"], ensure_ascii=False)


def test_22_3_the_lead_and_the_reader_ask_and_get_the_later_courts_own_words():
    asked = asks((LATER, {"judgment": "K. Ramayya vs Sitamma"}))
    turn = Turn(in_order(asks(SEARCH), asked, hand_in('The Supreme Court has since said that it "is not good law" [J2.18].')))
    checked = Scripted(in_order(asks(SEARCH, EXACT), asks((LATER, {"label": "J1.17"})), decision("full")), identity="stand-in-review")
    library = LibraryStandIn(turn.store, passages=WITH_A_LATER)
    assert _engine(turn.store, turn.model, checked, library).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)["saved"] == "yes"
    for given in (went_back(turn.model, 2), went_back(checked, 2)):
        assert f"[J2.18] Lakshmi vs Gopal, (2011) 2 SCC 2 (Supreme Court of India, 2011), paragraph 18:\\n{OVERRULED}" in given
    assert turn.reply().endswith('it "is not good law" [J2.18].'), "the reply can rest on it"


def test_22_3_every_reading_of_the_matter_is_offered_it():
    tools = Tools(LibraryStandIn(Turn(in_order()).store))
    for offered in (tools.offered, tools.review_offered, tools.compare_offered, tools.later_offered):
        assert LATER in {one["name"] for one in offered}
    takes = next(json.loads(one["takes"]) for one in tools.offered if one["name"] == LATER)
    assert set(takes["properties"]) == {"label", "judgment"}, "nothing that code puts in itself"
    assert tools.line(LATER, '{"judgment": "Lakshmi v. Gopal"}') == "Reading what later courts said: Lakshmi v. Gopal"
    assert tools.line(LATER, '{"label": "J1.17"}') == "Reading what later courts said"


def test_the_advocate_reads_that_nm_looks_at_later_courts_and_the_line_names_nobody():
    """Until 26 December 2026 the page said only that NM is at work: the line was not among those that it may show."""
    for asked in ({"judgment": "K. Ramayya vs Sitamma"}, {"label": "J1.17"}):
        turn = Turn(in_order(asks(SEARCH), asks((LATER, asked)), hand_in("It is still cited.")))
        turn.run()
        shown = status(turn)["progress"]
        assert "Reading what later courts said" in shown and "NM is at work" not in shown and "Ramayya" not in str(shown)


def test_looking_at_later_courts_is_neither_a_search_nor_a_reading_of_an_original():
    assert reading_lacks("full", {LATER}, set(), "full advice", "words", None) == list(FULL_READING.values())


@pytest.fixture
def held(tmp_path):
    make(tmp_path / "held", judged=JUDGED)
    return lambda turn: Library(turn.store, tmp_path / "held", meaning=Meanings())


def test_22_5_the_opening_of_a_judgment_comes_once_in_the_work_in_hand(held):
    one, two = (("read_exactly", {"judgment": "Malliah vs Sarojini", "paragraph": number}) for number in "12")
    turn = Turn(in_order(asks(one), asks(two), hand_in("Yes.")))
    turn.library = held(turn)
    assert turn.run()["saved"] == "yes"
    assert went_back(turn.model, 1).count("Before two judges, on 4 May 1990.") == 1 == went_back(turn.model, 2).count("Before two judges, on 4 May 1990.")
    assert "its opening, part 1: in front of you already." in went_back(turn.model, 2)


@pytest.mark.parametrize("instead", [{"judgment": "Malliah vs Sarojini"}, {"label": "J1.1"}])
def test_22_6_a_wrong_name_that_was_put_right_is_no_gap_in_the_research(held, instead):
    turn = Turn(in_order())
    tools, whose, research = Tools(held(turn)), dict(account=turn.account, matter=turn.matter), Inquiry()
    tools.use("read_exactly", json.dumps({"judgment": "Malliah vs Sarojini", "paragraph": "1"}), **whose)
    for at, given in enumerate(({"judgment": "Malliah vs State"}, instead), 1):
        research.remember(LATER, json.dumps(given), at, tools.use(LATER, json.dumps(given), **whose))
        assert len(research.limits()) == 2 - at, research.limits()
