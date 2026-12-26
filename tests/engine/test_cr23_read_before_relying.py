"""CR-23: a reply that rests on a judgment of which NM has had only what a search gave goes back to the lead once, and nothing waits for that alone
(docs/step-4/report.md, whose lines the numbers name). With scripted models. Every judgment, person and place here is invented."""
import json

import pytest

from nm.engine.lead import READ_FIRST
from standins.gateway import Scripted, asks, compared, hand_in, in_order, reads_on
from standins.library import PASSAGES, LibraryStandIn
from tests.engine.test_lead import SEARCH, Turn, read
from tests.test_cr27_in_front_and_below import in_front
from tests.test_cr06_checks import handed
from tests.test_cr40_source_lines import rests
from tests.test_cr_days_and_counts import UNCOUNTED, WORDS, figures, kept
from tests.test_cr_full_work import follow, full, held, part, passes, reader, told
from tests.test_s11_review import FAULT, _board, _engine, decision
from tests.test_s44_standing import BEFORE, E1, E2, EXACT, ISSUE, NEW, OLD, POINT, SIDE, claim, compare

__all__ = ["kept"]
BACK = READ_FIRST.partition("{0}")[0].strip()
WHOLE = ("read_exactly", {"judgment": "K. Ramayya vs Sitamma", "whole": True})
NAMED = "- [J1.17] K. Ramayya vs Sitamma And Others, (1999) 1 SCC 1 (Supreme Court of India, 1999)"
#: What the tenant argued, which the court went on to reject, stands nearest to the question that is asked.
ARGUED = "9. It was argued for the tenant that a notice sent by email is no notice at all, for the Act speaks of a writing."
HELD = "17. We do not accept that. A notice sent by email is a notice in writing, and the tenant had it."
JUDGED = (PASSAGES[0], *({"kind": "J", "document": "RAMAYYA", "place": place, "words": words,
                          "points_to": f"K. Ramayya vs Sitamma And Others, (1999) 1 SCC 1 (Supreme Court of India, 1999), paragraph {place}"}
                         for place, words in (("9", ARGUED), ("17", HELD))))
WRONG = "The Court held that a notice by email is no notice [J1.9]."
RIGHT = "The Court rejected that argument, and held that an email is a notice in writing [J1.17]."


def run(turn, checked, library=None):
    return _engine(turn.store, turn.model, checked, library).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)


def sent_back(model):
    """In which of its rounds the model was told to read first, each time that it was."""
    return [at for at, words in enumerate(one for call in model.given[-1:] for round_ in call["rounds"] for one in ["\n\n".join(round_["then"])]) if BACK in words]


def test_23_2_code_knows_which_paragraphs_of_a_judgment_the_lead_has_in_front_of_it():
    turn = Turn(in_order(asks(WHOLE), asks(SEARCH), hand_in("Yes.")))
    turn.library = LibraryStandIn(turn.store, passages=JUDGED)
    assert turn.run()["saved"] == "yes" and in_front(turn.library) == [["J1.17", "J1.9"]]


def test_23_3_a_reply_that_rests_on_a_judgment_of_which_only_the_page_was_had_goes_back_once_with_its_name():
    turn = Turn(in_order(asks(SEARCH), hand_in(WRONG), reads_on(asks(WHOLE)), hand_in(RIGHT)))
    checked = reader(*passes())
    assert run(turn, checked, LibraryStandIn(turn.store, passages=JUDGED)) == {"saved": "yes", "entry": "M2"}
    assert turn.reply() == RIGHT and sent_back(turn.model) == [1], told(turn)
    assert "- [J1.9] K. Ramayya vs Sitamma And Others, (1999) 1 SCC 1 (Supreme Court of India, 1999)" in read(turn.model.given[2])
    assert f"[J1.17]" in read(turn.model.given[3]) and HELD in read(turn.model.given[3])
    assert len(turn.model.given) == 4 and len(checked.given) == 3, "read by the independent reader once, when the lead was done"


def test_23_3_where_the_lead_leaves_its_reply_as_it_is_the_reply_goes_on():
    turn = Turn(in_order(asks(SEARCH), hand_in(RIGHT), reads_on(hand_in(RIGHT))))
    checked = reader(*passes())
    assert run(turn, checked) == {"saved": "yes", "entry": "M2"} and turn.reply() == RIGHT
    assert sent_back(turn.model) == [1] and len(turn.model.given) == 3 and len(checked.given) == 3, told(turn)
    assert NAMED in told(turn) and "Where what you have is enough, hand in the same reply again." in told(turn)
    [note] = turn.model.given[-1]["rounds"][-1]["then"]
    assert note.startswith("A note from NM, not from the advocate."), "the lead does not take it for the advocate's words"


@pytest.mark.parametrize("opened", [WHOLE, ("read_exactly", {"label": "J1.17"})], ids=["the whole of it", "one paragraph of it"])
def test_23_3_a_reply_on_a_judgment_that_was_opened_does_not_go_back(opened):
    turn = Turn(in_order(asks(SEARCH), asks(opened), hand_in(RIGHT)))
    assert run(turn, reader(*passes()))["entry"] == "M2" and sent_back(turn.model) == [] and len(turn.model.given) == 3


@pytest.mark.parametrize("words", ["The Act asks for a notice in writing [P1].", "You ask whether your client can still sue [M1]."], ids=["on an Act", "on the messages"])
def test_23_3_a_reply_on_an_act_or_on_the_messages_does_not_go_back(words):
    turn = Turn(in_order(asks(SEARCH), hand_in(words)))
    assert run(turn, reader(*passes()))["entry"] == "M2" and sent_back(turn.model) == [] and len(turn.model.given) == 2


def test_23_3_what_was_opened_in_an_earlier_turn_of_the_matter_counts():
    turn = Turn(in_order(asks(SEARCH, WHOLE), hand_in(RIGHT)))
    assert run(turn, reader(*passes()))["entry"] == "M2"
    follow(turn, "And if it was sent by post?", asks(SEARCH), hand_in(RIGHT))
    assert run(turn, reader(*passes()))["entry"] == "M4" and sent_back(turn.model) == [], told(turn)


def test_23_3_what_was_only_found_in_an_earlier_turn_or_opened_by_the_reader_alone_does_not_count():
    opened = asks(SEARCH, WHOLE)
    turn = Turn(in_order(asks(SEARCH), hand_in(RIGHT), reads_on(hand_in(RIGHT))))
    checked = Scripted(in_order(opened, decision("full")), identity="stand-in-review")
    assert run(turn, checked)["entry"] == "M2" and len(checked.given) == 2
    # Its line comes from the page of results of the turn before (CR-40).
    again = rests(RIGHT, ("J1.17", "a notice sent by email is a notice in writing"))
    follow(turn, "And if it was sent by post?", again, reads_on(again))
    assert run(turn, reader(*passes()))["entry"] == "M4" and sent_back(turn.model) == [0], told(turn)


def test_23_3_the_judgments_of_another_matter_do_not_count():
    turn = Turn(in_order(asks(SEARCH, WHOLE), hand_in(RIGHT)))
    assert run(turn, reader(*passes()))["entry"] == "M2"
    sent = turn.write("Can another client sue on a notice by email?", "new")
    turn.matter, turn.turn = sent["matter"], sent["turn"]
    turn.claim()
    turn.model.given.clear()
    turn.model._script = in_order(asks(SEARCH), hand_in(RIGHT), reads_on(hand_in(RIGHT)))
    assert run(turn, reader(*passes()))["entry"] == "M2" and sent_back(turn.model) == [1], told(turn)


def test_23_3_each_judgment_is_named_once_and_the_opened_ones_are_not():
    other = {"kind": "J", "document": "LAKSHMI", "place": "4", "words": "4. A notice was sent by email there too.",
             "points_to": "Lakshmi vs Gopal, (2011) 2 SCC 2 (Supreme Court of India, 2011), paragraph 4"}
    third = {"kind": "J", "document": "MALLIAH", "place": "2", "words": "2. The notice there was sent by post.",
             "points_to": "Malliah vs Sarojini, (1990) 3 SCC 3 (Supreme Court of India, 1990), paragraph 2"}
    words = "Three judgments bear on it [J1.9] [J1.17] [J2.4] [J3.2]."
    turn = Turn(in_order(asks(SEARCH), asks(("read_exactly", {"judgment": "Lakshmi vs Gopal"})), hand_in(words), reads_on(hand_in(words))))
    assert run(turn, reader(*passes()), LibraryStandIn(turn.store, passages=(*JUDGED, other, third)))["entry"] == "M2"
    [note] = [one for one in read(turn.model.given[-1]).split("\n\nYour ") if one.startswith("reply rests on")] or [read(turn.model.given[-1]).partition(BACK)[2]]
    assert note.count("K. Ramayya vs Sitamma And Others") == 1 and note.count("Malliah vs Sarojini") == 1 and "Lakshmi" not in note, note


def test_23_3_a_label_that_stands_for_nothing_is_no_judgment_to_read():
    turn = Turn(in_order(asks(SEARCH), *[hand_in("An email will do [J9.9].")] * 3))
    assert run(turn, reader(*passes()))["entry"] == "M2" and sent_back(turn.model) == [] and len(turn.model.given) == 4


def test_23_3_the_board_of_the_matter_counts_as_the_reply_does():
    board = {"issues": [{"label": None, "name": "whether the notice was good", "state": "current", "standing": "An email will do [J1.17].", "priority": 1, "last_days": []}]}
    words = full("The notice was good [M1].", projection=board)
    turn = Turn(in_order(asks(SEARCH), words, reads_on(words)))
    assert run(turn, reader(*passes()))["entry"] == "M2" and sent_back(turn.model) == [1], told(turn)
    assert _board(turn)["issues"][0]["name"] == "whether the notice was good"


def test_23_8_a_reply_that_the_reader_held_back_does_not_go_back_a_second_time_for_it():
    turn = Turn(in_order(asks(SEARCH), hand_in(RIGHT), reads_on(hand_in(RIGHT)), hand_in(RIGHT + " It came by email [M1].")))
    checked = reader(*held(FAULT), *passes())
    assert run(turn, checked)["entry"] == "M2" and sent_back(turn.model) == [1] and len(turn.model.given) == 4, told(turn)


def test_23_3_each_part_of_the_full_work_is_a_reply_of_its_own():
    one, two = part("The notice was good: an email will do [J1.17]."), full("He owes the rent, as an email will do [J1.17].")
    turn = Turn(in_order(asks(SEARCH), one, reads_on(one), two, reads_on(two)), words="Work the whole matter.")
    assert run(turn, reader(*passes(2)))["entry"] == "M3", told(turn)
    assert sent_back(turn.model) == [1, 3]


def test_23_3_a_comparison_after_the_library_changed_does_not_go_back_and_what_nm_doubts_in_it_counts(kept):
    """It says only what has changed since, and is checked by rules of its own (FR-83)."""
    turn = Turn(in_order(asks(SEARCH), hand_in(BEFORE, form="short answer")), words=OLD)
    whose, library = dict(account=turn.account, matter=turn.matter), LibraryStandIn(turn.store, edition=E1)
    assert run(turn, reader(*passes()), library)["entry"] == "M2" and figures(kept[0]) == {}
    library.edition, library._passages = E2, (*PASSAGES, NEW)
    job = turn.store.plan_standing(**whose, edition=E2, epoch=1)["standing"]["work"]
    # The judgment was found for the earlier work, so its line is given again (CR-40). What NM itself said is no evidence, which is the doubt here.
    compared = json.loads(compare([POINT], f"{SIDE} An email will do [J1.17], as NM said before [M2]."))
    lines = [("P3", "A notice ending a lease may now be made electronically"), ("J1.17", "a notice sent by email is a notice in writing")]
    lead = Scripted(in_order(ISSUE, EXACT, json.dumps(compared | {"lines": [{"source": one, "text": text} for one, text in lines]})))
    checked = reader(ISSUE, EXACT, decision("full"))
    assert _engine(turn.store, lead, checked, library).run_turn(**whose, turn=job, hold=claim(turn.store, turn.account, job))["saved"] == "yes"
    assert sent_back(lead) == [] and len(lead.given) == 3 and figures(kept[0]) == {("label, in doubt", "stayed"): 1}


def test_23_8_a_question_reaches_the_advocate_without_waiting_for_it():
    asking = json.dumps({"reply": "An email will do [J1.17].", "form": "short answer", "name": None, "kind": "full work",
                         "questions": [{"question": "On what date did the notice go?", "why": "The time to leave runs from it [M1]."}]})
    script, seen = in_order(asks(SEARCH), asking, reads_on(hand_in(RIGHT))), []

    def looks(call):
        seen.append([one["words"] for one in turn.page()["entries"]])
        return script(call)
    turn = Turn(looks)
    run(turn, reader(*passes()))
    assert sent_back(turn.model) == [1] and "On what date did the notice go?" in seen[2][-1], "asked before the lead went back to read"


def test_23_8_what_nm_doubted_in_a_reply_that_went_back_to_read_first_does_not_count(kept):
    """A doubt of NM's own checks counts as an objection once the reader has it (CR-19), and this reply never came before the reader."""
    turn = Turn(in_order(asks(SEARCH), handed(RIGHT, last_days=UNCOUNTED), reads_on(hand_in(RIGHT))), words=WORDS)
    assert run(turn, reader(*passes()))["entry"] == "M2" and sent_back(turn.model) == [1] and figures(kept[0]) == {}


def test_23_7_the_advocate_is_shown_nothing_of_it_and_the_reader_is_told_nothing_of_it():
    turn = Turn(in_order(asks(SEARCH), hand_in(RIGHT), reads_on(hand_in(RIGHT))))
    checked = reader(*passes())
    assert run(turn, checked)["entry"] == "M2" and sent_back(turn.model) == [1]
    plain = Turn(in_order(asks(SEARCH), asks(WHOLE), hand_in(RIGHT)))
    assert run(plain, reader(*passes()))["entry"] == "M2" and sent_back(plain.model) == []
    seen, usual = ([{name: value for name, value in one.items() if name in ("label", "whose", "words", "counts", "beside", "open", "objections")}
                    for one in every.page()["entries"]] for every in (turn, plain))
    assert seen == usual, "below the reply stands what stands below any other"
    assert all("what a search gave" not in json.dumps(call) and BACK not in json.dumps(call) for call in checked.given)


def test_23_3_a_crash_after_it_asks_nothing_twice():
    turn = Turn(in_order(asks(SEARCH), hand_in(RIGHT), RuntimeError("the worker is gone"), hand_in(RIGHT)))
    turn.model._script = _once_gone(turn.model._script)
    with pytest.raises(RuntimeError):
        run(turn, reader(*passes()))
    turn.crashed()
    assert run(turn, reader(*passes()))["entry"] == "M2" and sent_back(turn.model) == [1]
    assert [count for step, count in turn.model.calls.items() if not step.endswith("/3")] == [1, 1], "what was paid for is not asked for again"


def _once_gone(script):
    """The model's third call never comes back; asked again, it answers."""
    gone = []

    def give(call):
        if call["step"].endswith("/lead/3") and not gone:
            gone.append(1)
            raise RuntimeError("the worker is gone")
        return hand_in(RIGHT) if gone else script(call)
    return give
