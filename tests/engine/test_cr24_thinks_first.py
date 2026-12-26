"""CR-24: the independent reader works out what the answer needs before it has the response, and then checks the research instead of doing it again
(docs/step-4/report.md, whose lines the numbers name). With scripted models, on a small library in the shape of the real one. Every person, Act and
judgment here is invented."""
import json
from itertools import chain, pairwise

import pytest

from nm.authority_sources import Library
from nm.authority_sources.cards import FAILED, NOT_REACHED, REFUSED
from nm.engine import review
from nm.engine.inquiry import Inquiry
from nm.engine.review import (ASSESSMENT, COMPARED, FALLS_SHORT, FIRST_LOOK, GOES_ON, IN_FULL, LIST_FIRST, NOTHING_LOOKED_FOR, ONE_PART, OPENED, RESEARCH,
                              SECOND_LOOK, SHOWN_ALREADY, SHOWN_UNREAD, STILL_LACKS, THE_WHOLE, THINK_FIRST)
from nm.engine.tools import NOT_READ, NOTHING_LISTED, Answer
from nm.shared import identifiers
from nm.shared.cards import schema_of
from nm.shared.failures import Failure
from nm.shared.projection import FULL_READING, THE_LIST, held_law, opened_in_place, supplied_law
from standins.gateway import Scripted, asks, compared, hand_in, in_order
from standins.library import PASSAGES, LibraryStandIn
from tests.authority_sources.small_library import JUDGED, SC, Meanings, _judgment, make
from tests.engine.test_lead import Turn
from tests.gateway.test_cr_route import _strict
from tests.test_cr23_account_of_the_law import law, point
from tests.test_cr40_source_lines import rests
from tests.test_cr_full_work import RENT, SAID, SECOND, WHEN, follow, full, keeps, last, part, passes, shows, view
from tests.test_cr_shown_first import Reading, shown_first
from tests.test_s11_review import FAULT, _engine, _run, decision
from tests.test_s16_supplied import M5, _admit, _direct, _eligible, _scope, exact
from tests.test_s21_drafts import proposed
from tests.test_s35_intake import _exercise
from tests.test_s44_standing import BEFORE, E1, E2, EXACT, NEW, OLD, POINT, claim, compare
from tests.test_s44_standing import engine as comparing

ASKED = "My client gave the tenant notice by email, and has since taken a part of the rent. Does the notice stand?"
#: What the lead looks up and says. It takes what one side argued for what the Court held, and never looks for what taking the rent does.
ACT, PERIODS = ("read_exactly", {"act": "The Leases Act, 1901", "provision": "section 12"}), ("read_exactly", {"act": "The Periods Act, 1930", "provision": "section 3"})
FOUND = asks(ACT, PERIODS, ("read_exactly", {"judgment": "Raju vs Kamala", "paragraph": "2"}))
SAYS = 'A notice "must be in writing" [P1], and an email is none: "Counsel argued that an email is no writing" [J1.2]. So it does not stand.'
ARGUED = ("Supreme Court", _judgment("SC_2008_RAJU_VS_KAMALA", "Raju vs Kamala", SC, 2008, [
    ("1", 1, 1, "1. The facts are short."), ("2", 1, 1, "2. Counsel argued that an email is no writing."), ("3", 1, 1, "3. We do not accept that argument."),
    ("5", 1, 1, "5. The other points were given up."), ("10", 1, 1, "10. The appeal fails.")]))
#: The judgment that decides it, which only the reader's own list brings up.
WAIVED = "2. Whoever takes the hire after a notice has waived the notice."
DECIDES = ("Supreme Court", _judgment("SC_2011_LAKSHMI_VS_GOPAL", "Lakshmi vs Gopal", SC, 2011, [
    ("1", 1, 1, "1. The landlord took a part of the hire."), ("2", 1, 1, WAIVED), ("3", 1, 1, "3. The suit is dismissed.")]))
WRITING, WAIVER, EMAIL = "a notice ending a lease must be in writing", "whoever takes the hire after a notice waives it", "a notice by electronic mail is not enough"

#: The stand-in library's own law, for the work whose helpers use that.
LAW, OPENS = ("search_the_library", {"looking_for": "notice ending lease in writing"}), ("read_exactly", {"act": "The Leases Act", "provision": "section 12"})
ADVISES, SEARCHES = full(SAYS, "full advice"), asks(("search_the_library", {"looking_for": WAIVER}))


def listed(*looking_for, **more):
    """The reader's list, as a model fills it in."""
    return asks((THE_LIST, {"needs": [{"what": f"point {number}", "looking_for": one} for number, one in enumerate(looking_for, 1)],
                            "against": None, "last_days": None, "states": None} | more))


def reads(*answers, thinks=None):
    return Scripted(in_order(*answers), identity="stand-in-review", thinks=[listed(WRITING, WAIVER)] if thinks is None else thinks)


@pytest.fixture
def goes(tmp_path):
    """The turn's work, on the small library. `looked_up` is what this was asked, in its order."""
    make(tmp_path / "held", judged=[*JUDGED, ARGUED, DECIDES])

    def run(turn, checked):
        if not isinstance(turn.library, Library):
            turn.library, turn.looked_up = Library(turn.store, tmp_path / "held", meaning=Meanings()), []
            for name in ("search", "read"):
                setattr(turn.library, name, _noted(turn, getattr(turn.library, name)))
        return _engine(turn.store, turn.model, checked, turn.library).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
    return run


def _noted(turn, does):
    def noted(**asked):
        turn.looked_up.append({name: value for name, value in asked.items() if name not in ("account", "matter")})
        if getattr(turn, "fails", lambda asked: False)(asked):
            raise Failure("library.unavailable")
        return does(**asked)
    noted.card = does.card
    return noted


def then(call, round_number=1):
    """What came to the reader beside the answers to one of its rounds."""
    return call["rounds"][round_number - 1]["then"]


def answered(call, round_number=1):
    return "\n\n".join(one["words"] for one in call["rounds"][round_number - 1]["answers"])


def recorded(turn):
    """What the store is given of each reading that lets a response go out."""
    kept, records = [], turn.store.record_review
    turn.store.record_review = lambda **given: (kept.append(given), records(**given))[1]
    return kept


def opened(turn):
    """The passages that code had opened in their place, in the order in which it did."""
    return [one["label"] for one in turn.looked_up if one.get("around") == 1]


def the_law(call, round_number=1):
    """The passages that the response rests on, as the reader was given them."""
    told = then(call, round_number)
    after = told[told.index(OPENED) + 1:]
    return after[:next(place for place, one in enumerate(after) if not one.startswith("["))]


# ------------------------------------------------------------------------------------------------------------------ first by itself ---


def test_24_1_24_13_the_reader_has_the_messages_alone_until_it_has_written_its_list(goes):
    turn, checked = Turn(in_order(FOUND, full(SAYS)), words=ASKED), reads(decision("full"))
    assert goes(turn, checked)["entry"] == "M2" and len(checked.raw) == 2
    first, second = checked.raw
    assert first["rounds"] == [] and first["material"][0] == f"The advocate [M1]:\n{ASKED}" and first["material"][-1] == THINK_FIRST
    assert len(first["material"]) == 4, "the message, what is said of the web, the date, and what to do"
    assert first["tools"][0]["name"] == THE_LIST and not any(one in json.dumps(first) for one in ("Leases Act", "Kamala", "[P1]", "[J1.2]"))
    assert then(second)[0] == f"Proposed response (short answer) for independent assessment:\n{SAYS}"


def test_24_14_the_leads_own_line_on_what_a_judgment_decides_never_comes_to_it(goes):
    own = "It decides that no email will do."
    turn = Turn(in_order(FOUND, keeps(point(law("an email is no writing", "J1.2", own))), full(SAYS)), words=ASKED)
    checked = reads(decision("full"), decision("full"), thinks=[listed(WRITING, WAIVER)] * 2)
    assert goes(turn, checked)["saved"] == "yes"
    follow(turn, "And by post?", rests(SAYS, ("P1", "12. Ending a lease."), ("J1.2", "an email is no writing"), form="full advice"))
    assert goes(turn, checked)["saved"] == "yes" and own in view(turn), "what the lead kept stands before the lead"
    assert len(checked.raw) == 5 and own not in json.dumps(checked.raw)


def test_24_1_what_was_asked_at_work_comes_without_its_reason_first_and_whole_with_the_response(goes):
    turn = Turn(in_order(shows("You act for the landlady [M1].", WHEN), FOUND, full(SAYS)), words=ASKED)
    checked = reads(decision("full"))
    assert goes(turn, checked)["saved"] == "yes"
    first, second = checked.raw
    assert WHEN["question"] in json.dumps(first["material"]) and WHEN["why"] not in json.dumps(first) and "You act for the landlady" not in json.dumps(first)
    [asked] = [one for one in then(second) if one.startswith("Earlier NM question")]
    assert WHEN["question"] in asked and WHEN["why"] in asked and then(second).index(asked) == 0, "it stands before the response"
    [unread] = [one for one in then(second) if one.startswith(SHOWN_UNREAD)]
    assert "You act for the landlady [M1]." in unread


def test_24_1_what_it_decides_before_it_has_the_response_counts_for_nothing(goes):
    """It is told once to write down its list. Where it decides again, it is given the response all the same, and the decision after that is the one."""
    early = decision("full", "hold", "There is nothing to read.")
    turn = Turn(in_order(FOUND, ADVISES), words=ASKED)
    checked = reads(SEARCHES, decision("full"), thinks=[early, early])
    kept = recorded(turn)
    assert goes(turn, checked)["entry"] == "M2" and [len(one["rounds"]) for one in checked.raw] == [0, 1, 2, 3]
    assert then(checked.raw[1]) == [LIST_FIRST] and then(checked.raw[2], 2)[0].startswith("Proposed response (full advice)")
    assert STILL_LACKS.format(FULL_READING["search_the_library"]) == then(checked.raw[2], 2)[-1]
    assert [one["findings"] for one in kept] == [json.loads(decision("full"))["findings"]] and WAIVED in answered(checked.raw[3], 3)


def test_24_1_a_list_after_all_is_taken_as_if_it_had_come_first(goes):
    turn, checked = Turn(in_order(FOUND, full(SAYS)), words=ASKED), reads(decision("full"), thinks=[decision("full"), listed(WAIVER)])
    assert goes(turn, checked)["entry"] == "M2" and len(checked.raw) == 3
    assert then(checked.raw[1]) == [LIST_FIRST] and WAIVED in answered(checked.raw[2], 2) and then(checked.raw[2], 2)[0].startswith("Proposed response")


# -------------------------------------------------------------------------------------------------------------- what it wrote down ---


def test_24_2_all_of_it_goes_to_the_library_in_one_request_and_only_what_is_new_comes_in_full(goes):
    """The brief's test: the judgment that decides it was left out of the lead's work, and the reader has it all the same."""
    more = dict(against={"what": "an email is no writing", "looking_for": EMAIL}, states=["Telangana"],
                last_days=[{"what": "the suit", "looking_for": "a suit out of time is dismissed"}, {"what": "the reply, which the message settles", "looking_for": None}])
    turn, checked = Turn(in_order(FOUND, full(SAYS)), words=ASKED), reads(decision("full"), thinks=[listed(WRITING, None, WAIVER, **more)])
    assert goes(turn, checked)["saved"] == "yes"
    [asked] = [one for one in turn.looked_up if "looking_for" in one]
    assert asked == {"looking_for": WRITING, "states": ["Telangana"], "has": ["J1.1", "J1.2", "P1", "P2"],
                     "also": [{"looking_for": WAIVER}, {"looking_for": EMAIL}, {"looking_for": "a suit out of time is dismissed"}]}
    came = answered(checked.raw[1])
    assert [came.count(f"What a search for \u201c{one}\u201d gave:") for one in (WRITING, WAIVER, EMAIL, "a suit out of time is dismissed")] == [1, 1, 1, 1]
    assert "[P1] The Leases Act, 1901, section 12: the lead had this, and the response rests on it." in came
    assert "[P2] The Periods Act, 1930, section 3: the lead had this, and the response does not rest on it." in came
    assert came.count("section 12: the lead had this, and the response rests on it.") == 4, "under each thing that brought it up"
    assert came.count(WAIVED) == 1 and "[J2.2] Lakshmi vs Gopal (Supreme Court of India, 2011), paragraph 2" in came and "It may be given by hand" not in came
    assert "in front of you already" in came.partition(f"\u201c{WAIVER}\u201d gave:")[2], "what an earlier thing on its list brought"
    assert "High Court" in came, "of the State that it names"


def test_24_2_what_it_looks_up_by_itself_first_is_no_list_and_comes_in_full(goes):
    """It has not been told what the lead had. What it has seen for itself is then told as that, and never as the lead's."""
    by_itself = asks(("search_the_library", {"looking_for": WRITING}))
    turn, checked = Turn(in_order(FOUND, full(SAYS)), words=ASKED), reads(decision("full"), thinks=[by_itself, listed(WRITING, WAIVER)])
    assert goes(turn, checked)["saved"] == "yes" and len(checked.raw) == 3
    assert "(1) A notice ending a lease must be in writing." in answered(checked.raw[1]) and then(checked.raw[1]) == []
    came = answered(checked.raw[2], 2)
    assert "[P1] The Leases Act, 1901, section 12: in front of you already." in came and "the lead had this" not in came
    assert then(checked.raw[2], 2)[0].startswith("Proposed response")


def test_24_2_a_list_with_nothing_on_it_is_refused_and_can_be_put_right(goes):
    turn, checked = Turn(in_order(FOUND, full(SAYS)), words=ASKED), reads(decision("full"), thinks=[listed(), listed(WAIVER)])
    assert goes(turn, checked)["saved"] == "yes" and len(checked.raw) == 3
    assert "Write down what the answer needs." in answered(checked.raw[1]) and then(checked.raw[1]) == []
    assert WAIVED in answered(checked.raw[2], 2) and then(checked.raw[2], 2)[0].startswith("Proposed response")


def test_24_2_24_5_where_nothing_on_it_is_to_be_looked_for_a_search_is_still_lacking(goes):
    """The original that the response rests on was opened for it. A search of its own was not made, and without one its reading does not count."""
    turn, checked = Turn(in_order(FOUND, ADVISES), words=ASKED), reads(decision("full"), SEARCHES, decision("full"), thinks=[listed(None)])
    assert goes(turn, checked)["saved"] == "yes" and [len(one["rounds"]) for one in checked.raw] == [0, 1, 2, 3]
    assert answered(checked.raw[1]) == NOTHING_LISTED and then(checked.raw[1])[-1] == STILL_LACKS.format(FULL_READING["search_the_library"])
    assert then(checked.raw[2], 2) == [FALLS_SHORT.format(FULL_READING["search_the_library"])]


def test_24_2_24_5_a_library_that_could_not_be_read_is_no_search_and_the_reading_goes_on(goes):
    turn, checked = Turn(in_order(FOUND, ADVISES), words=ASKED), reads(SEARCHES, decision("full"))
    once = iter([True])
    turn.fails = lambda asked: "looking_for" in asked and next(once, False)
    assert goes(turn, checked)["saved"] == "yes" and len(checked.raw) == 3
    assert answered(checked.raw[1]) == NOT_READ[0].upper() + NOT_READ[1:] and then(checked.raw[1])[0].startswith("Proposed response")
    assert then(checked.raw[1])[-1] == STILL_LACKS.format(FULL_READING["search_the_library"]) and WAIVED in answered(checked.raw[2], 2)


# --------------------------------------------------------------------------------------------------------------- with the response ---


def test_24_3_each_passage_of_law_that_it_rests_on_comes_word_for_word_with_what_stands_around_it(goes):
    """The brief's test: a point that rests on what one side argued. That the Court did not accept it stands in the next paragraph."""
    turn, checked = Turn(in_order(FOUND, full(SAYS)), words=ASKED), reads(decision("neutral"), thinks=[listed(None)])
    assert goes(turn, checked)["saved"] == "yes" and opened(turn) == ["J1.2", "P1"]
    judgment, act = the_law(checked.raw[1])
    in_its_order = ("[J1.1] Raju vs Kamala", "1. The facts are short.", "[J1.2] Raju vs Kamala", "2. Counsel argued that an email is no writing.",
                    "The response rests on these words in it: \u201c2. Counsel argued that an email is no writing.\u201d", "[J1.3] Raju vs Kamala",
                    "3. We do not accept that argument.", "The judgment has 5 numbered paragraphs.")
    assert [judgment.index(one) for one in in_its_order] == sorted(judgment.index(one) for one in in_its_order)
    assert "12. Ending a lease.\n(1) A notice ending a lease must be in writing.\n(2) It may be given by hand.\nThe response rests on these words in it: " in act
    assert "[P2]" not in act, "the section beside it is of another matter: the lead had no use for it"


def test_24_3_with_a_judgment_comes_what_its_opening_says_of_the_bench_and_the_day_and_once(goes):
    turn = Turn(in_order(asks(("read_exactly", {"judgment": "K. Ramayya vs Sitamma", "whole": True})),
                         full('Counsel "argued that it was not enough" [J1.2], and the appeal was allowed [J1.3].')), words=ASKED)
    checked = reads(decision("neutral"), thinks=[listed(None)])
    assert goes(turn, checked)["saved"] == "yes" and opened(turn) == ["J1.2", "J1.3"]
    first, second = the_law(checked.raw[1])
    assert "which mostly says how many judges sat, and when:\n\n[J1.opening.1]" in first and "JUDGMENT: Leave granted." in first and "opening" not in second


def test_24_5_a_passage_that_code_hands_over_counts_as_opened_and_the_list_as_a_search_of_its_own(goes):
    """The reader asks for nothing more, and its full reading counts. What it was given is in the record of it."""
    turn, checked = Turn(in_order(FOUND, ADVISES), words=ASKED), reads(decision("full"))
    kept = recorded(turn)
    assert goes(turn, checked)["saved"] == "yes" and len(checked.raw) == 2
    assert not any(one.startswith(STILL_LACKS.partition("{}")[0]) or one == IN_FULL for one in then(checked.raw[1])), "nothing more is asked of it"
    step = f"{turn.turn}/review-source/2"
    assert [(one["mode"], sorted(one["inspections"])) for one in kept] == [("full", [f"{step}/0/1", f"{step}/0/2", f"{step}/1/1"])]


def test_24_5_a_passage_that_could_not_be_opened_does_not_count_and_the_reader_is_told(goes):
    """Being told of a passage is no reading of it. The reader opens it itself, or its reading does not count."""
    turn, checked = Turn(in_order(FOUND, ADVISES), words=ASKED), reads(decision("full"), asks(ACT), decision("full"))
    turn.fails = lambda asked: asked.get("around") == 1
    kept = recorded(turn)
    assert goes(turn, checked)["saved"] == "yes" and [len(one["rounds"]) for one in checked.raw] == [0, 1, 2, 3]
    unread = NOT_READ[0].upper() + NOT_READ[1:]
    assert the_law(checked.raw[1]) == [f"[J1.2]: {unread}", f"[P1]: {unread}"]
    lacks = FULL_READING["read_exactly"]
    assert then(checked.raw[1])[-1] == STILL_LACKS.format(lacks) and then(checked.raw[2], 2) == [FALLS_SHORT.format(lacks)]
    assert f"{turn.turn}/review-source/2/3/1" in kept[0]["inspections"]


def test_24_3_a_run_of_paragraphs_is_opened_from_its_beginning_and_each_of_them_comes_once(goes):
    """J1.4 is not held. The lead named the two ends of the run, so that is no fault of the response, and nothing is said of it."""
    words = 'The points were argued and given up [J1.3 to J1.5], and the appeal failed [J1.10]. Counsel "argued that an email is no writing" [J1.2].'
    turn = Turn(in_order(asks(("read_exactly", {"judgment": "Raju vs Kamala", "whole": True})), full(words)), words=ASKED)
    checked = reads(decision("neutral"), thinks=[listed(None)])
    assert goes(turn, checked)["saved"] == "yes" and opened(turn) == ["J1.2", "J1.3", "J1.4", "J1.5", "J1.10"]
    law = the_law(checked.raw[1])
    assert [one.partition("]")[0] for one in law] == ["[J1.1", "[J1.3", "[J1.5", "[J1.10"], "each opening begins with what it has first"
    whole = "\n\n".join(law)
    assert [whole.count(f"):\n{one}") for one in ("1. The facts", "2. Counsel argued", "3. We do not", "5. The other points", "10. The appeal")] == [1] * 5
    assert "[J1.3] Raju vs Kamala (Supreme Court of India, 2008), paragraph 3" in law[1] and "in front of you already." in law[1] and "J1.4" not in whole
    assert whole.count("The judgment has 5 numbered paragraphs.") == 1 and "its opening" not in whole, "what is said of a judgment is said once"


def test_24_3_the_reader_is_told_what_the_lead_looked_for_and_what_came_up_that_it_did_not_use(goes):
    """Each passage once, where it first came up. What could not be looked for is no part of that: it stands as a gap in the research, as before."""
    looked = asks(("search_the_library", {"looking_for": WRITING, "kind": "judgments", "also": [{"looking_for": EMAIL, "kind": "judgments"}]}),
                  ("read_later_courts", {"judgment": "Raju vs Kamala"}), ("search_the_library", {"looking_for": "the deposit"}))
    turn, checked = Turn(in_order(FOUND, looked, full(SAYS)), words=ASKED), reads(decision("neutral"), thinks=[listed(None)])
    turn.fails = lambda asked: asked.get("looking_for") == "the deposit"
    assert goes(turn, checked)["saved"] == "yes"
    ramayya = "K. Ramayya vs Sitamma And Others, (1999) 1 SCC 1 (Supreme Court of India, 1999)"
    assert then(checked.raw[1])[-1] == RESEARCH.format("") + "\n".join((
        "- Exact source read (act: The Leases Act, 1901, provision: section 12): nothing else.",
        "- Exact source read (act: The Periods Act, 1930, provision: section 3): [P2] The Periods Act, 1930, section 3.",
        "- Exact source read (judgment: Raju vs Kamala, paragraph: 2): [J1.1] Raju vs Kamala (Supreme Court of India, 2008).",
        f"- Library search (looking for: {WRITING}, kind: judgments): [J2.2] Lakshmi vs Gopal (Supreme Court of India, 2011); [J3.3] {ramayya}.",
        f"- Library search (looking for: {EMAIL}, kind: judgments): [J3.1] {ramayya}.",
        "- What later courts said (judgment: Raju vs Kamala): nothing was found."))
    [limits] = [one for one in then(checked.raw[1]) if one.startswith("The lead's actual unqualified inquiries")]
    assert "the deposit" in limits


def test_24_3_of_one_judgment_three_paragraphs_are_named_and_the_rest_counted():
    research, name = Inquiry(), "Raju vs Kamala, (2008) 1 SCC 1 (Supreme Court of India, 2008)"
    whole = Answer("its words", tuple(f"J1.{place}" for place in range(1, 9)), True, "complete", "e1", passages=tuple(f"{name}, paragraph {place}" for place in range(1, 9)))
    research.remember("read_exactly", json.dumps({"judgment": "Raju vs Kamala", "whole": True}), 1, whole)
    # What later courts said of it: that judgment's own name comes first, and has no label beside it. An answer that an older version kept has no names.
    later = Answer("their words", ("J2.4", "J1.8"), True, "complete", "e1", passages=(name, "Lakshmi vs Gopal (Supreme Court of India, 2011), paragraph 4", f"{name}, paragraph 8"))
    research.remember("read_later_courts", json.dumps({"label": "J1.2"}), 1, later)
    research.remember("search_the_library", json.dumps({"looking_for": WAIVER}), 1, Answer("its words", ("J3.1",), True, "complete", "e1"))
    assert list(research.looked_for({"J1.2"}).values()) == [
        f"Exact source read (judgment: Raju vs Kamala): [J1.1], [J1.3], [J1.4] and 4 more of its paragraphs {name}.",
        "What later courts said (label: J1.2): [J2.4] Lakshmi vs Gopal (Supreme Court of India, 2011).", f"Library search (looking for: {WAIVER}): nothing else."]


@pytest.mark.parametrize("status", [REFUSED, FAILED, NOT_REACHED])
def test_24_3_what_was_not_really_looked_for_is_not_told_as_looked_for(status):
    research = Inquiry()
    research.remember("search_the_library", json.dumps({"looking_for": WAIVER}), 1, Answer("not now", status=status))
    research.remember("put_on_board", json.dumps({"words": "The notice was by email."}), 1, Answer("On the board.", complete=True, status="complete"))
    assert research.looked_for(set()) == {}


def test_24_3_where_the_lead_looked_for_nothing_the_reader_is_told_that(goes):
    turn = Turn(in_order(full("Your message gives no date for the notice [M1]. Look at that first.", "full advice")), words=ASKED)
    checked = reads(decision("full"), asks(ACT), decision("full"))
    assert goes(turn, checked)["saved"] == "yes" and NOTHING_LOOKED_FOR in then(checked.raw[1]) and OPENED not in then(checked.raw[1])
    assert then(checked.raw[1])[-1] == STILL_LACKS.format(FULL_READING["read_exactly"])


# ------------------------------------------------------------------------------------------- the second look, and a later reading ---


def test_24_4_what_nm_said_earlier_comes_last_when_it_has_decided_on_the_evidence(goes):
    turn, checked = Turn(in_order(FOUND, full(SAYS)), words=ASKED), reads(*[decision("full")] * 2, thinks=[listed(WAIVER)] * 2)
    assert goes(turn, checked)["saved"] == "yes"
    follow(turn, "And by post?", rests(SAYS, ("P1", "12. Ending a lease."), ("J1.2", "an email is no writing")))
    checked.raw.clear()
    assert goes(turn, checked)["saved"] == "yes"
    first, second, third = checked.raw
    assert first["material"][-2:] == [FIRST_LOOK, THINK_FIRST] and SAYS not in json.dumps(first)
    assert then(second)[0].startswith("Proposed response") and SECOND_LOOK not in then(second)
    assert then(third, 2)[0] == SECOND_LOOK and any(SAYS in one for one in then(third, 2))


#: What the lead says once it has the law that the reader found, and what the reader then says of it.
CHANGED = 'A notice "must be in writing" [P1]. Whoever takes the rent after it "has waived the notice" [J2.2]. So it does not stand.'
MISSED = {"weight": "must fix", "about": "Whether the notice stands", "wrong": "Taking the rent after it gives the notice up. The response does not say so.", "law": ["J2.2"]}
HOLDS = decision("full", "hold", objections=[MISSED])


def test_24_6_a_later_reading_of_the_same_work_goes_on_from_the_one_before_it(goes):
    """It keeps its list and all that was opened, and has only what is new: the changed response, its own objections, the law that this now rests on, and
    what the lead has looked for since."""
    turn = Turn(in_order(FOUND, ADVISES, asks(("read_exactly", {"judgment": "Lakshmi vs Gopal", "paragraph": "3"})), full(CHANGED, "full advice")), words=ASKED)
    checked = reads(HOLDS, decision("full"))
    kept = recorded(turn)
    assert goes(turn, checked)["saved"] == "yes" and turn.reply() == CHANGED and len(checked.raw) == 3
    _, first, later = checked.raw
    assert later["material"] == first["material"] and later["rounds"][:1] == first["rounds"], "all that it had stands as it was"
    assert [one["asking"] for one in later["rounds"][1]["answers"]] == [] and len(later["rounds"]) == 2, "no list and no search is asked of it again"
    now = then(later, 2)
    assert now[0] == GOES_ON and now[1] == f"Proposed response (full advice) for independent assessment:\n{CHANGED}"
    assert any(one.startswith("This is reading 2 of at most 3.") and MISSED["wrong"] in one for one in now) and ASKED not in json.dumps(now)
    assert opened(turn) == ["J1.2", "P1", "J2.2"], "what it had opened is not opened again"
    [judgment] = the_law(later, 2)
    assert "1. The landlord took a part" in judgment and "[J2.2] Lakshmi vs Gopal (Supreme Court of India, 2011), paragraph 2: in front of you already.\nThe response rests" in judgment
    assert now[-1] == RESEARCH.format(" since") + "- Exact source read (judgment: Lakshmi vs Gopal, paragraph: 3): [J2.3], [J2.1] Lakshmi vs Gopal (Supreme Court of India, 2011)."
    step = f"{turn.turn}/review-source"
    assert [(one["after"], one["inspections"]) for one in kept] == [([2], [f"{step}/2/1/1", f"{step}/2/0/1", f"{step}/2/0/2", f"{step}/4/0/1"])]


def test_24_6_it_goes_on_too_where_the_changed_response_rests_on_no_law_any_more(goes):
    """By itself such a response would be read at once, and all that the reader has worked out would be lost."""
    asks_for_it = "Your message gives no date for the notice [M1]. Send me the email first."
    turn, checked = Turn(in_order(FOUND, full(SAYS), full(asks_for_it)), words=ASKED), reads(HOLDS, decision("neutral"))
    assert goes(turn, checked)["saved"] == "yes" and turn.reply() == asks_for_it and [len(one["rounds"]) for one in checked.raw] == [0, 1, 2]
    assert then(checked.raw[2], 2)[0] == GOES_ON and checked.raw[2]["material"] == checked.raw[0]["material"]


def test_24_6_a_third_reading_goes_on_from_both_and_what_stays_open_is_shown_as_before(goes):
    """At the last reading the response goes out with what is open. Which passage shows it stays between the reader and the lead."""
    turn, checked = Turn(in_order(FOUND, ADVISES, ADVISES, ADVISES), words=ASKED), reads(HOLDS, HOLDS, HOLDS)
    kept = recorded(turn)
    assert goes(turn, checked)["saved"] == "yes" and [len(one["rounds"]) for one in checked.raw] == [0, 1, 2, 3]
    assert [one["after"] for one in kept] == [[2, 3]] and opened(turn) == ["J1.2", "P1"]
    assert not any(one.startswith((OPENED, RESEARCH.partition("{}")[0], NOTHING_LOOKED_FOR)) for one in then(checked.raw[3], 3)), "nothing of that is new"
    [open_] = turn.page()["entries"][-1]["objections"]["points"]
    assert open_ == {name: MISSED[name] for name in ("weight", "about", "wrong")}


@pytest.mark.parametrize("when", ["at the first look", "at the second look"])
def test_24_6_what_was_compared_with_what_nm_said_earlier_is_not_compared_afresh(goes, when):
    turn, checked = Turn(in_order(FOUND, full(SAYS)), words=ASKED), reads(decision("full"), thinks=[listed(WAIVER)] * 2)
    assert goes(turn, checked)["saved"] == "yes"
    again = rests(SAYS, ("P1", "12. Ending a lease."), ("J1.2", "an email is no writing"))
    follow(turn, "And by post?", again, again)
    checked.raw.clear()
    checked._script = in_order(*([HOLDS] if when == "at the first look" else [decision("full"), compared(HOLDS)]), decision("full"))
    assert goes(turn, checked)["saved"] == "yes"
    _, first, second, later = checked.raw
    assert then(second, 2)[0] == SECOND_LOOK and then(later, 3)[:2] == [GOES_ON, COMPARED] and len(later["rounds"]) == 3
    assert not any(one == SECOND_LOOK for one in then(later, 3)) and json.dumps(later).count("This is your second look") == 1


def test_24_6_where_the_advocate_has_written_since_the_reading_begins_afresh(goes):
    """What they wrote can change what the answer needs. The reader works that out again, by itself."""
    def writes(call):
        turn.write("The rent that he took was for the month before the notice.")
        return ADVISES
    turn, checked = Turn(None, words=ASKED), reads(HOLDS, decision("full"), thinks=[listed(WAIVER)] * 2)
    left = iter([FOUND, ADVISES, writes, ADVISES])
    turn.model._script = lambda call: one(call) if callable(one := next(left)) else one
    kept = recorded(turn)
    assert goes(turn, checked)["saved"] == "yes" and [len(one["rounds"]) for one in checked.raw] == [0, 1, 0, 1]
    assert "for the month before the notice" in json.dumps(checked.raw[2]["material"]) and checked.raw[2]["material"][-1] == THINK_FIRST
    assert GOES_ON not in then(checked.raw[3]) and "after" not in kept[0] and any(one.startswith("This is reading 2") for one in then(checked.raw[3]))


# ------------------------------------------------------------------------------------------------- what it found goes to the lead ---


def test_24_7_the_law_that_shows_an_objection_goes_to_the_lead_with_it_in_its_own_words(goes):
    turn = Turn(in_order(FOUND, ADVISES, SEARCHES, full(CHANGED, "full advice")), words=ASKED)
    checked = reads(HOLDS, decision("full"))
    assert goes(turn, checked)["saved"] == "yes" and turn.reply() == CHANGED, "it can rest on it without looking for it"
    told = "\n\n".join(turn.model.given[2]["rounds"][-1]["then"])
    assert (f"- Whether the notice stands (must fix)\n  {MISSED['wrong']}\n  The law that shows it:\n[J2.2] Lakshmi vs Gopal (Supreme Court of India, 2011), "
            f"paragraph 2:\n{WAIVED}") in told
    assert [one["has"] for one in turn.looked_up if one.get("looking_for") == WAIVER and "also" not in one] == [["J1.1", "J1.2", "J2.2", "P1", "P2"]], "it is not brought to it again"


def test_24_7_what_the_lead_has_already_is_only_named_and_a_label_that_nm_never_gave_out_is_passed_over(goes):
    law_of_it = MISSED | {"law": ["P1", "J2.2, paragraph 2", "J9.9", "the Act", "M1"]}
    turn = Turn(in_order(FOUND, ADVISES, full(CHANGED, "full advice")), words=ASKED)
    assert goes(turn, reads(decision("full", "hold", objections=[law_of_it, FAULT]), decision("full")))["saved"] == "yes"
    told = "\n\n".join(turn.model.given[2]["rounds"][-1]["then"])
    shown = told.partition("The law that shows it:\n")[2].partition("\n\n")[0]
    assert shown == f"[P1] The Leases Act, 1901, section 12: in front of you already.\n[J2.2] Lakshmi vs Gopal (Supreme Court of India, 2011), paragraph 2:\n{WAIVED}"
    assert told.count("The law that shows it") == 1, "the other objection names none"


# ------------------------------------------------------------------------------------------------------------ what stays as it was ---


def all_at_once(call):
    """Whether a reading's first call has the response already, and nothing in it of a list."""
    [response] = [one for one in call["material"] if one.startswith("Proposed response (")]
    told = json.dumps(call["material"])
    assert THE_LIST not in {one["name"] for one in call["tools"]} and THE_LIST not in told and call["shape"] == json.dumps(schema_of(ASSESSMENT))
    return bool(response)


@pytest.mark.parametrize("words, form, holds, thinks", [
    ("On which day did the notice reach him?", "question", None, False), ("Write to him again today [M1].", "short answer", ["advice"], False),
    ("Yes, it can be put right [M1].", "short answer", None, False), ("Section 12 asks for writing.", "short answer", ["law"], True),
    ("He has to be out by 4 May.", "short answer", ["a time limit"], True), (SAYS, "short answer", None, True),
    ("Your message gives no date for it [M1].", "full advice", None, True)])
def test_24_8_only_what_rests_on_law_or_has_to_be_read_in_full_brings_a_list_and_a_search(goes, words, form, holds, thinks):
    turn, checked = Turn(in_order(FOUND, full(words, form, holds=holds)), words=ASKED), reads(SEARCHES, asks(ACT), decision("full"))
    assert goes(turn, checked)["saved"] == "yes"
    if thinks:
        assert checked.raw[0]["material"][-1] == THINK_FIRST and len(checked.raw) == 4
    else:
        assert all_at_once(checked.raw[0]) and len(checked.raw) == 3 and opened(turn) == [], "all that is looked up is what the reader asks for"


def test_24_9_what_was_shown_first_is_read_as_before():
    turn = shown_first()
    reading = Reading(turn, [decision("neutral")])
    assert reading.run()["saved"] == "yes" and all_at_once(reading.checked.raw[0]) and SHOWN_ALREADY in reading.checked.raw[0]["material"]


def test_24_9_a_comparison_with_a_new_library_is_read_as_before():
    """It compares NM's earlier work with law that has changed, so it has that work from the start."""
    turn = Turn(in_order(asks(LAW), hand_in(BEFORE)), words=OLD)
    whose, library = dict(account=turn.account, matter=turn.matter), LibraryStandIn(turn.store, edition=E1)
    engine = lambda lead, checked: comparing(turn.store, lead, checked, library)  # noqa: E731
    checked = Scripted(in_order(asks(LAW, OPENS), decision("full")), identity="stand-in-review")
    assert engine(turn.model, checked).run_turn(**whose, turn=turn.turn, hold=turn.hold)["entry"] == "M2"
    library.edition, library._passages = E2, (*PASSAGES, NEW)
    job = turn.store.plan_standing(**whose, edition=E2, epoch=1)["standing"]["work"]
    lead = Scripted(in_order(asks(LAW), EXACT, compare([POINT])))
    checked = Scripted(in_order(asks(LAW), EXACT, decision("full")), identity="stand-in-review")
    assert engine(lead, checked).run_turn(**whose, turn=job, hold=claim(turn.store, turn.account, job))["saved"] == "yes"
    assert all_at_once(checked.raw[0]) and any("NM reply" in one or BEFORE in one for one in checked.raw[0]["material"])


def test_24_9_a_part_that_rests_on_law_and_the_whole_have_a_list_of_their_own_and_all_that_they_had_before():
    """What ends the work is always read in full. What an earlier part said comes with the response, and not with the list."""
    of_law = 'The notice "must be in writing" [P1].'
    turn, checked = Turn(in_order(asks(LAW), part(of_law), last()), words=SAID), reads(*passes(2), thinks=[listed(EMAIL), listed(WAIVER)])
    assert _run(turn, checked)["saved"] == "yes" and [len(one["rounds"]) for one in checked.raw] == [0, 1, 2, 3] * 2
    first, whole = checked.raw[1], checked.raw[5]
    assert ONE_PART.format(RENT) in then(first) and any(one.startswith(THE_WHOLE) and of_law in one for one in then(whole))
    assert not any("must be in writing" in json.dumps(one) or SECOND in json.dumps(one) for one in (checked.raw[0], checked.raw[4]))


def test_24_9_a_draft_is_read_after_a_list_by_its_own_reader_and_exactly_as_it_would_go_out():
    instrument = "## Notice\nTo the tenant\nPlease leave by [DATE TO CONFIRM]."
    turn, checked = Turn(in_order(proposed(instrument, document="Notice")), words="Draft a notice to the tenant."), reads(*passes())
    assert _run(turn, checked)["saved"] == "yes" and {one["model"] for one in checked.raw} == {"terra"}
    assert checked.raw[0]["material"][-1] == THINK_FIRST and instrument in then(checked.raw[1])[0] and instrument not in json.dumps(checked.raw[0])


# --------------------------------------------------------------------------------------------------- a crash, a Stop, and the switch ---


def _as_given(call, turn):
    """A call without the random names of the turn that it belongs to."""
    return json.dumps({name: call[name] for name in ("material", "rounds", "tools", "shape")}, ensure_ascii=False).replace(turn.turn, "turn")


#: Every step of a reading that has its list, two openings by code, a search of its own and a decision, and holds the response; and of the one after it. In
#: between the lead's reply went back to it once, to read the judgment that it had from the reader (CR-23).
STEPS = ("review/2/1", "review-source/2/1/1", "review-source/2/0/1", "review-source/2/0/2", "review/2/2", "review-source/2/2/1", "review/2/3",
         "review-source/4/0/1", "review/4/1")


@pytest.mark.parametrize("how", ["crash", "Stop"])
@pytest.mark.parametrize("where", STEPS)
def test_24_10_wherever_it_breaks_off_it_goes_on_from_there_and_nothing_is_paid_for_twice(goes, where, how):
    def worked():
        return Turn(in_order(FOUND, ADVISES, full(CHANGED, "full advice")), words=ASKED), reads(SEARCHES, HOLDS, decision("full"))
    whole, unbroken = worked()
    assert goes(whole, unbroken)["saved"] == "yes" and [one["step"].partition("/")[2] for one in unbroken.raw] == [one for one in STEPS if one.startswith("review/")]
    turn, checked = worked()
    keeps, broken = turn.store.save_step, []

    def breaks(**given):
        kept = keeps(**given)
        if given["step"] == f"{turn.turn}/{where}" and given["state"] == "done" and not broken:
            broken.append(where)
            if how == "crash":
                raise RuntimeError("the worker is gone")
            turn.store.stop(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
        return kept
    turn.store.save_step = breaks
    if how == "crash":
        with pytest.raises(RuntimeError):
            goes(turn, checked)
        turn.crashed()
    else:
        assert goes(turn, checked)["saved"] == "no" and [whose["whose"] for whose in turn.page()["entries"]] == ["message"]
        turn.store.continue_(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
        turn.claim()
    assert goes(turn, checked)["saved"] == "yes" and turn.reply() == CHANGED
    assert [_as_given(one, turn) for one in checked.raw] == [_as_given(one, whole) for one in unbroken.raw], "each call once, and with the same words"
    assert [{**one, "step": ""} for one in turn.looked_up] == [{**one, "step": ""} for one in whole.looked_up], "and each look-up"


@pytest.mark.parametrize("begun, now", [(True, False), (False, True)], ids=["begun with a list", "begun with all at once"])
def test_24_10_24_12_a_reading_goes_on_in_the_order_in_which_it_began_whatever_the_switch_says_since(goes, monkeypatch, begun, now):
    monkeypatch.setattr(review, "THINKS_FIRST", begun)
    turn = Turn(in_order(FOUND, ADVISES), words=ASKED)
    checked = reads(SEARCHES, asks(ACT), decision("full"))
    keeps, broken = turn.store.save_step, []

    def breaks(**given):
        kept = keeps(**given)
        if given["step"].endswith("/review-source/2/1/1") and given["state"] == "done" and not broken:
            broken.append(1)
            raise RuntimeError("the worker is gone")
        return kept
    turn.store.save_step = breaks
    with pytest.raises(RuntimeError):
        goes(turn, checked)
    turn.crashed()
    monkeypatch.setattr(review, "THINKS_FIRST", now)
    assert goes(turn, checked)["saved"] == "yes" and len({one["step"] for one in checked.raw}) == len(checked.raw)
    assert {THE_LIST in {tool["name"] for tool in one["tools"]} for one in checked.raw} == {begun}
    assert [one["material"] for one in checked.raw] == [checked.raw[0]["material"]] * len(checked.raw)


def test_24_11_what_is_the_same_stands_first_in_each_call_of_a_reading_and_of_the_next(goes):
    """The provider charges a tenth for a beginning that it has had before. The tools and the shape of the answer belong to that beginning."""
    turn, checked = Turn(in_order(FOUND, ADVISES, full(CHANGED, "full advice")), words=ASKED), reads(SEARCHES, HOLDS, decision("full"))
    assert goes(turn, checked)["saved"] == "yes" and len(checked.raw) == 4
    for before, after in pairwise(checked.raw):
        assert all(after[name] == before[name] for name in ("instructions", "material", "tools", "shape")) and after["rounds"][:len(before["rounds"])] == before["rounds"]


def test_24_12_one_switch_gives_the_reading_as_it_was(goes, monkeypatch):
    monkeypatch.setattr(review, "THINKS_FIRST", False)
    turn = Turn(in_order(FOUND, ADVISES, ADVISES), words=ASKED)
    checked = reads(SEARCHES, asks(ACT), decision("full", "hold", objections=[FAULT]), SEARCHES, asks(ACT), decision("full"))
    kept = recorded(turn)
    assert goes(turn, checked)["saved"] == "yes" and [len(one["rounds"]) for one in checked.raw] == [0, 1, 2] * 2
    assert all(all_at_once(one) and IN_FULL in one["material"] for one in checked.raw) and opened(turn) == [] and "after" not in kept[0]
    assert "The law that shows it" not in json.dumps(turn.model.given) and THE_LIST not in json.dumps([one["tools"] for one in turn.model.given])


# ------------------------------------------------------------------------------------------------------- what the store lets count ---


def _tampered(turn, **changes):
    """The store is handed another record of a reading than the one that was made."""
    records = turn.store.record_review
    turn.store.record_review = lambda **given: records(**(given | {name: does(given) for name, does in changes.items()}))


def _refused(goes, turn, checked):
    with pytest.raises(Failure) as refused:
        goes(turn, checked)
    assert [one["whose"] for one in turn.page()["entries"]] == ["message"], "nothing goes out"
    return refused.value


def test_24_5_the_store_counts_no_decision_that_was_made_before_the_reader_had_the_response(goes):
    """A decision on nothing would let any response through."""
    turn = Turn(in_order(FOUND, full("Yes, it can be put right [M1].", holds=["law"])), words=ASKED)
    checked = reads(decision("neutral"), thinks=[decision("neutral")])
    _tampered(turn, step=lambda given: given["step"].rpartition("/")[0] + "/1", inspections=lambda _: [])
    assert _refused(goes, turn, checked).kind == "ReviewMissing"


def test_24_5_a_passage_that_the_response_does_not_rest_on_cannot_be_put_among_what_was_opened_for_it(goes, monkeypatch):
    """Code opens what the response rests on, and nothing else. A step that says otherwise is not what this reading had."""
    turn, checked = Turn(in_order(FOUND, ADVISES), words=ASKED), reads(decision("full"))
    monkeypatch.setattr(review, "opened_in_place", lambda label: opened_in_place("P2" if label == "P1" else label))
    assert _refused(goes, turn, checked).kind == "ReviewMissing"


@pytest.mark.parametrize("after", [[], [3], [4], [2, 4], [2, 2]])
def test_24_6_a_reading_goes_on_only_from_the_earlier_readings_that_it_names_in_their_order(goes, after):
    turn, checked = Turn(in_order(FOUND, ADVISES, SEARCHES, ADVISES), words=ASKED), reads(HOLDS, decision("full"))
    _tampered(turn, after=lambda given: after)
    assert _refused(goes, turn, checked).kind == "ReviewMissing"


def test_24_6_a_reading_does_not_go_on_from_one_by_another_reader(goes):
    turn, checked = Turn(in_order(FOUND, ADVISES, ADVISES), words=ASKED), reads()

    def another(call, left=iter([HOLDS, decision("full")])):
        checked.identity = "stand-in-review" if call["step"].endswith("/review/2/2") else "stand-in"
        return next(left)
    checked._script = another
    assert _refused(goes, turn, checked).kind == "ReviewMissing"


def test_24_2_the_lead_has_no_such_list():
    """It belongs to a reader that comes to the response after it. Asked for by anyone else it is a tool that does not exist."""
    turn = Turn(in_order(listed(WAIVER), full("Yes [M1].", form="short answer")), words=ASKED)
    assert _run(turn, reads(decision("neutral")))["saved"] == "yes"
    told = turn.model.given[1]["rounds"][0]["answers"][0]["words"]
    assert "there is no tool of that name" in told and THE_LIST not in told and THE_LIST not in {one["name"] for one in turn.model.given[0]["tools"]}


def test_what_the_reader_fills_in_and_hands_in_fits_a_strict_answer_form(goes):
    """What a tool or a field says is all that the model learns of it. So each is described, and none of what code puts in itself is told."""
    turn, checked = Turn(in_order(FOUND, full(SAYS)), words=ASKED), reads(decision("full"))
    goes(turn, checked)
    [takes] = [json.loads(one["takes"]) for one in checked.raw[0]["tools"] if one["name"] == THE_LIST]
    assert set(takes["properties"]) == {"needs", "against", "last_days", "states"} and all(one["description"] for one in takes["properties"].values())
    for shape in (takes, json.loads(checked.raw[0]["shape"])):
        _strict(shape)
    assert "law" in json.loads(checked.raw[0]["shape"])["properties"]["objections"]["items"]["properties"]


@pytest.fixture
def supplied(tmp_path):
    """Work that rests on law which only the advocate's own paper has."""
    make(tmp_path / "held")
    with _exercise(tmp_path, (M5,)) as case:
        current = _direct(case, M5)
        scope = _scope(current)
        lead = Scripted(in_order(asks(_admit("D1.1")), hand_in("The practice order asks for the original register [S1.1].")))
        case.run = lambda checked: _engine(case.store, lead, checked, Library(case.store, tmp_path / "held", meaning=Meanings())).run_turn(
            **scope, turn=current["turn"], hold=current["hold"])
        case.stands = lambda: [one["label"] for one in case.store.supplied_current(**scope)["passages"]]
        yield case


def test_24_5_law_that_the_advocate_supplied_is_in_no_library_so_the_reader_opens_it_itself(supplied):
    """The store asks for that before such law can stand, as it did before. The reader is told so with the response."""
    checked = reads(asks(exact(label="S1.1")), _eligible("S1.1"), thinks=[listed("a practice order of a court and its later treatment")])
    assert supplied.run(checked)["saved"] == "yes" and supplied.stands() == ["S1.1"]
    first, second, _ = checked.raw
    assert any("[D1.1]" in one and "must preserve the original register" in one for one in first["material"]) and "S1.1" not in json.dumps(first)
    assert OPENED not in then(second) and then(second)[-1] == STILL_LACKS.format("an original opened and read exactly; [S1.1] opened and read exactly")


def test_24_5_code_cannot_open_supplied_law_for_the_reader(supplied, monkeypatch):
    """The store holds to that too: such law stands only because an independent reader went to it."""
    monkeypatch.setattr(review, "held_law", lambda words, projection: held_law(words, projection) | supplied_law(words, projection))
    checked = reads(_eligible("S1.1"), thinks=[listed("a practice order of a court and its later treatment")])
    with pytest.raises(Failure) as refused:
        supplied.run(checked)
    assert refused.value.kind == "ReviewMissing" and OPENED in then(checked.raw[1]) and supplied.stands() == []


def test_24_5_what_was_decided_before_the_response_came_is_no_reading_that_held_it_back(goes, monkeypatch):
    """Only after two readings that held it back does a response go out with what is open (DR-047). The first of these two never had a response."""
    turn = Turn(in_order(FOUND, ADVISES, ADVISES, ADVISES), words=ASKED)

    def too_early():
        yield HOLDS
        turn.write("The notice was of 4 May.")
        raise RuntimeError("the worker is gone")
    checked = reads(HOLDS, HOLDS, thinks=chain(too_early(), [listed(WAIVER)]))
    monkeypatch.setattr(review, "READINGS", 2)  # an engine that lets it go out after the second reading
    with pytest.raises(RuntimeError):
        goes(turn, checked)
    turn.crashed()
    with pytest.raises(Failure) as refused:
        goes(turn, checked)
    assert refused.value.kind == "ReviewMissing" and len(checked.given) == 2
    assert {one["whose"] for one in turn.page()["entries"]} == {"message"}, "nothing goes out"


@pytest.mark.parametrize("edition, state", [(E1, "current"), (E2, "pending")])
def test_24_2_the_edition_that_the_readers_list_was_looked_up_in_belongs_to_the_work(edition, state):
    """Work for which two editions of the library were looked at is known to rest on neither, and is compared."""
    def goes_over(to, gives):
        def does(_):
            turn.library.edition = to
            return gives
        return does

    def steps(*all_of_them):
        left = iter(all_of_them)
        return lambda call: one(call) if callable(one := next(left)) else one
    turn = Turn(steps(asks(LAW), goes_over(edition, full("Your message gives no date for it [M1].", "full advice"))), words=OLD)
    turn.library = LibraryStandIn(turn.store, edition=E1)
    checked = Scripted(steps(goes_over(E1, asks(OPENS)), decision("full")), identity="stand-in-review", thinks=[listed("notice ending lease in writing")])
    whose = dict(account=turn.account, matter=turn.matter)
    assert _engine(turn.store, turn.model, checked, turn.library).run_turn(**whose, turn=turn.turn, hold=turn.hold)["saved"] == "yes"
    assert turn.store.plan_standing(**whose, edition=E1)["standing"]["state"] == state
