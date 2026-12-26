"""What the independent review of full work found on 24 December 2026, each as it has to be: CR-07 to CR-12 (docs/01_requirements.md, Appendix C),
in the test copy, with scripted models. Every person, place, paper and amount is invented."""
import json

import pytest

from nm.authority_sources import Library
from nm.checks import Checks
from nm.engine import Engine
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from standins.gateway import Scripted, asks, hand_in, in_order
from standins.library import PASSAGES, LibraryStandIn
from tests.authority_sources import small_library as holding
from tests.engine.test_lead import Turn
from tests.test_cr_full_work import (ADVICE, ENDED, FIRST, MONTHS, RENT, SAID, SECOND, UNDERSTOOD, WHEN, _unit, account, ask_now, coming, follow, full, given, held, issue,
                                     keeps, kept_by, last, note, part, passes, reader, said, shows, told, unreviewed, view)
from tests.test_s11_review import FAULT, OPEN, SEARCH, _board, _paused, _run, decision
from tests.test_research_limits import FIND, READ
from tests.test_s10_research import exact
from tests.test_s16_supplied import M5, _admit, _direct, _eligible
from tests.test_s16_supplied import SEARCH as ANY_LAW
from tests.test_s21_drafts import proposed
from tests.test_s23_folder import assessment, save
from tests.test_s35_intake import _exercise
from tests.test_s44_standing import E1, E2, EXACT, ISSUE, NEW, claim, compare, engine

__all__ = ["kept_by"]
WHOLE = "This response is the last part of the work."
ALREADY = "The advocate already has this from the work in hand."
RENTED = {"kind": "fact", "words": "The rent is Rs. 18,000 a month.", "quote": {"source": "M1", "text": "Rs. 18,000 a month"}}


def steps(*all_of_them):
    """A scripted model's answers in their order. One of them can do something itself first, or be a failure."""
    left = iter(all_of_them)

    def answer(call):
        one = next(left)
        if isinstance(one, Exception):
            raise one
        return one(call) if callable(one) else one
    return answer


class InCase(Turn):
    """A turn in a store that has a personal folder, which can change while NM works."""

    def __init__(self, case, *script):
        self.store, self.account = case.store, case.account
        self.library, self.go_on = LibraryStandIn(self.store), GoOn(self.store)
        self.model, self.revisions = Scripted(steps(*script)), {}
        sent = self.write(SAID, "new")
        self.matter, self.turn = sent["matter"], sent["turn"]
        self.claim()


@pytest.fixture
def folder(tmp_path):
    with _exercise(tmp_path, folder_assessor=assessment([])) as case:
        yield case


def changes(case, name="Another style"):
    """The advocate saves something in their folder while NM works. What the lead had done until then was done under the old one."""
    def then_searches(call):
        save(case, name=name)
        return SEARCH
    return then_searches


def changes_and(case, output, name="Another style"):
    """The same, and what the lead asks for in that very round was worked out before the change."""
    def then(call):
        save(case, name=name)
        return output
    return then


def on_board(**more):
    return asks(("put_on_board", RENTED | {"last_day": None, "instead_of": None} | more))


def answer(turn, words, question):
    """The advocate's answer to a question of NM's, by its button."""
    sent = turn.store.send(account=turn.account, matter=turn.matter, words=words, expected_revision=turn.revisions[turn.matter], answers=question,
                           request=identifiers.new("request"))
    turn.revisions[turn.matter] = int(sent["entry"][1:])
    return sent


def goes_on(turn):
    """The advocate selects Continue after a pause."""
    turn.store.continue_(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
    turn.claim()


def the_file(turn, entry):
    return turn.store.export_source(account=turn.account, matter=turn.matter, entry=entry)


# ------------------------------------------------------------------------------------ what is shown before anyone has read it (CR-07, CR-08) ---


AGREED = SAID + " The agreement is dated 01.04.2023, for eleven months. He paid something on the 5th, and stopped in June. He relies on section 106 of the Act."
ELEVEN = {"source": "M1", "text": "for eleven months"}


@pytest.mark.parametrize("words", ["The claim falls under Article 67.", "It goes by Order XXXVII.", "He relies on section 106 of the Act [M1].", "The agreement ran to 29 February 2024 [M1].",
                                   "It was agreed on 1st April [M1].", "He paid by the 5th [M1].", "Today is {:%d %B %Y}.".format(clock.today())])
def test_code_reads_no_section_and_no_date_out_of_what_nm_shows(words):
    """Until 25 December 2026 a section or a date that no message and no paper wrote held back what NM shows before any reading. The owner's word of that
    day governs (CR-40): code takes no date and no number out of a sentence. What such a word is worth the reader sees, who comes to it first."""
    turn, checked = Turn(in_order(shows(words), full()), words=AGREED), reader(*passes())
    assert _run(turn, checked)["entry"] == "M3" and said(turn)[1] == ("M2", "reply", words)
    assert "to state no law and work out no last day, so check any that it has." in given(checked, 1) and f"[M2]:\n{words}" in given(checked, 1)


@pytest.mark.parametrize("shown", [lambda words, lines: asks(("show_understanding", {"words": words, "questions": None, "lines": lines})),
                                   lambda words, lines: asks(("ask_while_working", {"questions": [{"question": "Did he stay on?", "why": words}], "lines": lines}))])
def test_what_nm_shows_before_any_reading_rests_on_lines_that_are_there(shown):
    """CR-40: with each source comes the line that it rests on, and code looks whether that line is there. Until it is, nothing is shown."""
    words = "The agreement was for eleven months [M1]."
    turn = Turn(in_order(shown(words, [{"source": "M1", "text": "for twelve months"}]), shown(words, [ELEVEN]), full()), words=AGREED)
    assert _run(turn, reader(*passes()))["entry"] == "M3"
    assert told(turn).count("Nothing was shown.") == 1 and "The words of this line are not in M1" in told(turn) and words in said(turn)[1][2]


@pytest.mark.parametrize("again", [None, [ELEVEN]])
def test_a_line_that_is_missing_is_asked_for_once_and_then_what_nm_shows_goes_out(again):
    words = "The agreement was for eleven months [M1]."
    shown = lambda lines: asks(("show_understanding", {"words": words, "questions": None, "lines": lines}))
    turn = Turn(in_order(shown(None), shown(again), asks(("ask_while_working", {"questions": [WHEN], "lines": None})), full()), words=AGREED)
    assert _run(turn, reader(*passes()))["entry"] == "M4"
    assert told(turn).count("Nothing was shown.") == 1 and [whose for _, whose, _ in said(turn)] == ["message", "reply", "question", "reply"]


def test_what_names_no_source_needs_no_line():
    turn = Turn(in_order(shows("Two things are in issue: the notice, and the rent."), full()), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M3" and "Nothing was shown" not in told(turn)


def test_what_the_words_say_of_the_law_without_a_number_is_the_readers_to_look_for():
    """Code cannot tell a rule of law in plain words from what the matter itself says. The reader comes to it first, and is told what to look for."""
    turn, checked = Turn(in_order(shows(UNDERSTOOD + " The law gives him six months."), full()), words=SAID), reader(*passes())
    assert _run(turn, checked)["entry"] == "M3"
    assert "It was to rest on the messages and papers alone, and to state no law and work out no last day, so check any that it has." in given(checked, 1)


def test_what_nm_has_understood_is_shown_once_until_the_advocate_writes_again():
    def writes(call):
        turn.write("I was wrong: we act for Mr. Pulla.")
        return SEARCH
    right = "You act for Mr. Pulla, the tenant [M3]."
    turn = Turn(steps(shows(), shows("You act for Mrs. Kolluri [M1]."), writes, shows(right), full()), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M5"
    assert [words for _, _, words in said(turn)] == [SAID, UNDERSTOOD, "I was wrong: we act for Mr. Pulla.", right, ADVICE]
    assert "the advocate already has what you have understood, as M2, and has not written since" in told(turn)


def test_what_is_asked_of_the_lead_puts_first_what_cannot_wait_and_leaves_the_law_of_a_question_for_its_reply():
    turn = Turn(in_order(full()), words=SAID)
    _run(turn, reader(*passes()))
    offered = {one["name"]: one for one in turn.model.given[0]["tools"]}
    means = offered["show_understanding"]["means"]
    assert means.index("cannot wait") < means.index("whose side the advocate is on") < means.index("in the order of the dates")
    for name in ("show_understanding", "ask_while_working"):
        assert "Where the law raises it, say what the answer would decide, and leave the law for your reply" in offered[name]["takes"]


# ------------------------------------------------------------------ a change of the personal folder, or a pause, while the advocate has a part of it ---


def test_after_a_change_of_the_folder_the_lead_goes_on_from_what_the_advocate_has(folder):
    turn = InCase(folder, shows(UNDERSTOOD, WHEN), changes(folder), part(), changes(folder, "A third style"), last())
    checked = reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M5"
    assert [label for label, _, _ in said(turn)] == ["M1", "M2", "M3", "M4", "M5"]
    first, second = ("\n\n".join(turn.model.given[number]["material"]) for number in (2, 4))
    assert ALREADY in first and f"[M2]:\n{UNDERSTOOD}" in first and f"[M3]:\n{WHEN['question']}" in first and "[M4]" not in first
    assert ALREADY in second and f"[M2]:\n{UNDERSTOOD}" in second and f"[M4], on the board under [X1] {ENDED}:\n{FIRST}" in second
    assert "[M2]:\n" + UNDERSTOOD in given(checked, 1) and "You are the first to review it" in given(checked, 1)
    assert WHOLE in given(checked, 2) and f"[M4]:\n{FIRST}" in given(checked, 2) and "You are the first to review it" not in given(checked, 2)


CAME = "It reached him on 2 December 2026."


@pytest.mark.parametrize("paused", [False, True])
def test_what_the_advocate_sent_meanwhile_is_still_before_the_lead_after_a_change_of_the_folder(folder, paused):
    def answers(call):
        answer(turn, CAME, "M3")
        return SEARCH
    turn = InCase(folder, shows(UNDERSTOOD, WHEN), answers, changes(folder), *([Failure("gateway.provider_refused")] if paused else []), full())
    checked = reader(*passes())
    if paused:
        with pytest.raises(Failure) as refused:
            _run(turn, checked)
        _paused(turn, refused.value)
        goes_on(turn)
    assert _run(turn, checked)["entry"] == "M5"
    before = "\n\n".join(turn.model.given[3]["material"])
    assert f"The advocate [M4], answering [M3]:\n{CAME}" in before and before.count(CAME) == before.count(SAID) == 1 and ALREADY in before
    assert all("\n\n".join(call["material"]).count(CAME) == 1 for call in turn.model.given[3:]), "nor is it lost, or given twice, after a pause"


def test_words_worked_out_before_a_change_of_the_folder_are_not_shown_after_it(folder):
    """A reply made with an item that the advocate has since changed or removed is held back. So is what NM shows before its reply."""
    save(folder, name="The first style")
    turn = InCase(folder, changes_and(folder, shows("He wants more time [M1].")), shows(UNDERSTOOD, WHEN), full())
    checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M4"
    assert [words for _, _, words in said(turn)] == [SAID, UNDERSTOOD, f"{WHEN['question']}\n\n{WHEN['why']}", ADVICE]
    assert "He wants more time" not in given(checked, 1)


def test_after_a_change_of_the_folder_and_a_pause_nothing_that_was_shown_goes_unread(folder):
    turn = InCase(folder, shows(UNDERSTOOD, WHEN), changes(folder), Failure("gateway.provider_refused"), full())
    checked = reader(*passes())
    with pytest.raises(Failure):
        _run(turn, checked)
    assert unreviewed(turn) == [2, 3]
    _paused(turn, Failure("gateway.provider_refused"))
    goes_on(turn)
    assert _run(turn, checked)["entry"] == "M4"
    assert ALREADY in "\n\n".join(turn.model.given[-1]["material"])
    assert "[M2]:\n" + UNDERSTOOD in given(checked, 1) and "The questions put to them, which stand above: [M3]." in given(checked, 1)
    assert unreviewed(turn) == []


def test_an_answer_that_follows_research_done_under_the_old_folder_is_read(folder):
    """No answer goes unread after research, whatever the lead calls it. The research still counts when the folder has changed since and the work
    is taken up again after a pause."""
    turn = InCase(folder, SEARCH, changes(folder), Failure("gateway.provider_refused"), full("Good luck tomorrow!", kind="not legal"))
    checked = reader(*passes())
    with pytest.raises(Failure):
        _run(turn, checked)
    _paused(turn, Failure("gateway.provider_refused"))
    goes_on(turn)
    assert _run(turn, checked)["entry"] == "M2" and len(checked.given) == 3


# ----------------------------------------------------------------------------------------- the last look at work shown in parts (CR-09, CR-18) ---


def test_the_end_of_work_shown_in_parts_is_read_in_full_however_short_it_is():
    turn = Turn(in_order(part(), full("That completes the work.")), words=SAID)
    checked = reader(*passes(), decision("neutral"), SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M3" and len(checked.given) == 7
    assert "This response needs a full reading, however short it is" in given(checked, 2)
    assert "Your decision cannot count yet." in checked.given[4]["rounds"][0]["then"][0]


def test_the_store_itself_takes_no_glance_for_the_reading_of_the_whole(monkeypatch):
    monkeypatch.setattr("nm.engine.review.reading_lacks", lambda *_, **__: [])
    turn = Turn(in_order(part(), full("That completes the work.")), words=SAID)
    with pytest.raises(Failure) as refused:
        _run(turn, reader(*passes(), decision("neutral")))
    assert refused.value.kind == "ReviewMissing" and [label for label, _, _ in said(turn)] == ["M1", "M2"]


def test_the_store_ends_no_turn_with_the_reading_of_a_part():
    """The reader was told that the rest was still to come. What it passed so is not the end of the work."""
    turn = Turn(in_order(part()), words=SAID)
    issues = turn.store.issue_checked
    turn.store.issue_checked = lambda **fields: issues(**{name: value for name, value in fields.items() if name != "more"})
    with pytest.raises(Failure) as refused:
        _run(turn, reader(*passes()))
    assert refused.value.kind == "ReviewMissing" and [label for label, _, _ in said(turn)] == ["M1"]


def _named(checked, reading):
    """What the reader is told of the parts whose words it is not given again."""
    [words] = [one for one in given(checked, reading).split("\n\n") if one.startswith("These parts of the work have been read as often")]
    return json.loads(words.split("\n", 1)[1])


def test_a_part_read_as_often_as_anything_is_comes_to_the_last_look_by_what_it_deals_with():
    turn = Turn(in_order(part(), part(FIRST + " He got it."), part(FIRST + " It reached him."), last()), words=SAID)
    checked = reader(*held(), *held(), *held(), *passes())
    assert _run(turn, checked)["entry"] == "M3"
    assert _named(checked, 4) == [{"part": "M2", "issues": [{"label": "X1", "name": ENDED, "standing": "As worked out so far [M1]."}], "left open": [FAULT]}]
    assert "[M2]:\n" not in given(checked, 4) and WHOLE in given(checked, 4)


def test_a_part_that_put_nothing_on_the_board_is_known_by_how_it_begins():
    longer = FIRST + " He got it, and he says so himself." * 9
    turn = Turn(in_order(*[full(words, still_to_come=coming(RENT)) for words in (FIRST, FIRST + " He got it.", longer)], last()), words=SAID)
    checked = reader(*held(), *held(), *passes(2))
    assert _run(turn, checked)["entry"] == "M3"
    assert _named(checked, 4) == [{"part": "M2", "begins": longer[:200]}]


def test_parts_whose_turn_ended_with_a_question_are_read_with_the_reply_to_its_answer():
    turn = Turn(in_order(part(), hand_in(MONTHS["question"], form="question"), last("He owes four months [M4].")), words=SAID)
    checked = reader(*passes(), decision("neutral"), *passes())
    assert _run(turn, checked)["entry"] == "M3"
    first = turn.turn
    turn.turn = answer(turn, "For April.", "M3")["turn"]
    turn.claim()
    assert turn.turn != first and _run(turn, checked)["entry"] == "M5"
    assert WHOLE in given(checked, 3) and f"[M2]:\n{FIRST}" in given(checked, 3) and "This response needs a full reading" in given(checked, 3)
    assert _unit(turn) == (first, "M5") and _unit(turn, first) == (first, "M5")


@pytest.mark.parametrize("times", [1, 2])
def test_a_part_counts_as_read_only_by_the_readings_that_had_it(times):
    """What the reader held back after a part, a question or another part, was read without that part. Only an end of the work is read with it."""
    ways = [hand_in(MONTHS["question"] + " Please say." * number, form="question") for number in range(times + 1)]
    turn = Turn(in_order(part(), *ways, last("He owes four months [M4].")), words=SAID)
    checked = reader(*passes(), *(one for _ in range(times) for one in held()), decision("neutral"), *passes())
    assert _run(turn, checked)["entry"] == "M3"
    turn.turn = answer(turn, "For April.", "M3")["turn"]
    turn.claim()
    assert _run(turn, checked)["entry"] == "M5" and f"{WHOLE}" in given(checked, times + 3) and f"[M2]:\n{FIRST}" in given(checked, times + 3)
    turn = Turn(in_order(part(), *[part(f"{SECOND} So far{'.' * number}", MONTHS["question"], name=RENT) for number in range(times)], last()), words=SAID)
    checked = reader(*passes(), *(one for _ in range(times) for one in held()), *passes())
    assert _run(turn, checked)["entry"] == "M3" and f"[M2]:\n{FIRST}" in given(checked, times + 2)


def test_a_part_shown_after_an_answer_settles_nothing_of_the_work_that_had_asked():
    seen = []

    def looks(call):
        seen.append(_unit(turn, first))
        return last("He owes four months [M4].")
    turn = Turn(steps(hand_in(MONTHS["question"], form="question"), part(), looks), words=SAID)
    checked = reader(decision("neutral"), *passes(2))
    assert _run(turn, checked)["entry"] == "M2"
    first = turn.turn
    turn.turn = answer(turn, "For April.", "M2")["turn"]
    turn.claim()
    assert _run(turn, checked)["entry"] == "M5" and seen == [(first, None)] and _unit(turn, first) == (first, "M5")


# ------------------------------------------------------------------------------------- each part has checks, corrections and readings of its own ---


MADE_UP = 'He said "he will never pay a single rupee of it" [M1].'


def test_a_later_part_has_corrections_of_its_own():
    """A fault that code is certain of goes back to the lead up to twice. What an earlier part used up does not count for a later one."""
    turn = Turn(in_order(part(f"{FIRST} {MADE_UP}"), part(f"{FIRST} So: {MADE_UP}"), part(), last(f"{SECOND} {MADE_UP}"), last()), words=SAID)
    assert _run(turn, reader(*passes(2)))["entry"] == "M3" and len(turn.model.given) == 5
    assert "single rupee" not in json.dumps(said(turn))


def test_what_the_research_did_not_reach_is_told_with_the_first_part_it_bears_on_and_not_again():
    wrongly_put = READ, {"label": "J1.17", "judgment": "Nobody v. Nothing"}
    turn = Turn(in_order(asks(FIND), asks(wrongly_put), part(), last()), words=SAID)
    assert _run(turn, reader(*passes(2)))["entry"] == "M3"
    assert ["**Research limits**" in words and "Nobody v. Nothing" in words for _, whose, words in said(turn) if whose == "reply"] == [True, False]


def test_a_later_part_is_not_told_of_the_faults_of_an_earlier_one():
    turn = Turn(in_order(part(f"{FIRST} {MADE_UP}"), part(), part(FIRST + " He got it."), last()), words=SAID)
    checked = reader(*held(), *passes(2))
    assert _run(turn, checked)["entry"] == "M3"
    earlier = "NM's own checks found these faults in earlier versions of this response"
    assert earlier in given(checked, 1) and earlier in given(checked, 2) and earlier not in given(checked, 3)
    assert "This is reading 2 of at most 3" in given(checked, 2)
    assert "Your objections to the last proposal" not in given(checked, 3) and FAULT["wrong"] not in given(checked, 3)


# --------------------------------------------------------------------------------------- the entries on the board while NM works (DR-047, CR-09) ---


def test_an_entry_on_the_board_is_given_to_the_reader_until_one_reading_has_settled_it():
    seen = []

    def looks(call):
        seen.append([one["status"] for one in _board(turn)["in_steps"]])
        return last()
    later = on_board(words="She wants him out.", quote={"source": "M1", "text": "wants him out"})
    turn = Turn(steps(on_board(), part(), later, looks), words=SAID)
    checked = reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M3"
    assert [(RENTED["words"] in given(checked, n), "She wants him out." in given(checked, n)) for n in (1, 2)] == [(True, False), (False, True)]
    assert seen == [["settled", "not yet reviewed"]] and [one["status"] for one in _board(turn)["in_steps"]] == ["settled", "settled"]


def test_an_entry_left_unverified_by_a_part_with_a_fault_open_is_read_again():
    seen = []

    def looks(call):
        seen.append([one["status"] for one in _board(turn)["in_steps"]])
        return last()
    turn = Turn(steps(on_board(), part(), part(FIRST + " He got it."), part(FIRST + " It reached him."), looks), words=SAID)
    checked = reader(*held(), *held(), *held(), *passes())
    assert _run(turn, checked)["entry"] == "M3"
    assert seen == [["unverified"]] and RENTED["words"] in given(checked, 4)
    assert [one["status"] for one in _board(turn)["in_steps"]] == ["settled"]


def test_an_entry_changed_after_a_reading_had_it_is_read_again():
    turn = Turn(in_order(on_board(), part(), on_board(words="He pays Rs. 18,000 a month.", instead_of=1), last()), words=SAID)
    checked = reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M3"
    assert "He pays Rs. 18,000 a month." in given(checked, 2) and [one["status"] for one in _board(turn)["in_steps"]] == ["settled"]


# ---------------------------------------------------------------------------------- how a part stands once the work it belongs to has ended (CR-08, CR-09) ---


def _stand(turn):
    board = _board(turn)
    return {one["name"]: one["earlier"] for one in board["issues"]}, {one["number"]: one["earlier"] for one in board["work"]}


def test_a_part_stands_with_the_reply_that_ended_its_work_though_an_answer_came_between():
    seen = []

    def answers(call):
        answer(turn, "It reached him on 2 December 2026.", "M3")
        seen.append(_stand(turn))
        return SEARCH
    turn = Turn(steps(shows(UNDERSTOOD, WHEN), part(), answers, last("The date fits: the notice stands. He owes Rs. 54,000 [M1].")), words=SAID)
    checked = reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M6" and f"[M4]:\n{FIRST}" in given(checked, 2) and "It reached him on 2 December 2026." in given(checked, 2)
    assert seen == [({ENDED: True}, {4: True})], "until the whole has been read with the answer, it needs another look"
    assert _stand(turn) == ({ENDED: False, RENT: False}, {4: False, 6: False}) and "it gave him fifteen days" in the_file(turn, "M4")["text"]
    turn.write("He has now left the shop.")
    assert _stand(turn) == ({ENDED: True, RENT: True}, {4: True, 6: True})
    for entry in ("M4", "M6"):
        with pytest.raises(Failure) as refused:
            the_file(turn, entry)
        assert refused.value.kind == "ExportChanged"


def test_a_part_stands_with_the_reply_to_the_answer_that_its_work_had_stopped_for():
    turn = Turn(in_order(part(), hand_in(MONTHS["question"], form="question"), last("He owes four months [M4].")), words=SAID)
    checked = reader(*passes(), decision("neutral"), *passes())
    _run(turn, checked)
    turn.turn = answer(turn, "For April.", "M3")["turn"]
    assert _stand(turn) == ({ENDED: True}, {2: True})
    turn.claim()
    assert _run(turn, checked)["entry"] == "M5" and _stand(turn) == ({ENDED: False, RENT: False}, {2: False, 5: False})


def test_a_part_that_a_message_overtook_waits_for_the_end_of_its_work_and_not_for_another_part():
    """The second part was read by itself. Then NM had to stop for an answer, so nobody has read the first one with the message yet."""
    def writes(call):
        turn.write("He has now left the shop.")
        return SEARCH
    turn = Turn(steps(part(), writes, part("The rent is counted from April [M1].", "the costs", name=RENT), hand_in(MONTHS["question"], form="question")), words=SAID)
    assert _run(turn, reader(*passes(2), decision("neutral")))["entry"] == "M5" and turn.page()["turn"] == "done"
    assert _stand(turn) == ({ENDED: True, RENT: False}, {2: True, 4: False})


def _advised_before(words="It was Rs. 16,000. Work the whole matter."):
    """NM has answered once (M2), and the advocate then writes again (M3)."""
    turn = Turn(in_order(hand_in("The rent was Rs. 18,000 [M1].", kind="specific request")), words="What was the rent?")
    assert _run(turn, reader(decision("neutral")))["entry"] == "M2"
    turn.turn = turn.write(words)["turn"]
    turn.claim()
    return turn


def _compares(output, *entries, state="changed"):
    made = json.loads(output)
    made["projection"]["comparison"] = [{"entry": entry, "state": state, "topic": "the rent", "reason": "The rent was Rs. 16,000 [M3].",
                                         "action": "Use the new figure.", "priority": 1} for entry in entries]
    return json.dumps(made)


def test_a_copy_of_a_part_made_with_the_latest_message_is_not_named_as_a_copy_of_what_that_message_changed():
    """Each part of the work was made with the message that put the earlier advice right, and not only the last."""
    turn = _advised_before()
    turn.model._script = in_order(_compares(part(FIRST.replace("M1", "M3")), "M2"), last(SECOND.replace("M1", "M3")))
    assert _run(turn, reader(*passes(2)))["entry"] == "M5"
    scope = {"account": turn.account, "matter": turn.matter}
    sent = {}
    for entry, mark in ((2, "a"), (4, "b"), (5, "c")):
        view = turn.store.view_open(**scope, browser=mark * 64, previous=None, operation=identifiers.new("request"))["view"]
        sent[entry] = identifiers.new("request")
        fields = scope | {"browser": mark * 64, "view": view, "delivery": sent[entry], "guard": mark * 64}
        turn.store.issue_prepare(**fields, digest=mark * 64, rendition=json.dumps({"entries": [entry], "format": "word"}), caution="")
        turn.store.issue_consume(**fields)
    [point] = turn.store.standing_status(**scope)["standing"]["points"]
    assert point["entry"] == "M2" and [one["delivery"] for one in point["copies"]] == [sent[2]]


def test_only_a_reply_is_earlier_work_that_a_later_one_can_change():
    """What NM has understood and what it asks are no advice. A lead that says it has changed them is not sent back for it, and nothing is kept of it."""
    turn = _advised_before()
    turn.model._script = in_order(shows("You act for the landlady [M3].", MONTHS),
                                  _compares(full(ADVICE.replace("M1", "M3"), projection={"issues": [issue(ENDED)]}), "M2", "M4", "M5"))
    turn.model.given.clear()
    assert _run(turn, reader(*passes()))["entry"] == "M6" and len(turn.model.given) == 2
    assert [point["entry"] for point in turn.store.standing_status(account=turn.account, matter=turn.matter)["standing"]["points"]] == ["M2"]


def test_no_file_is_given_of_a_part_that_a_later_part_took_back():
    taken_back = {"entry": "M2", "state": "changed", "reason": "The notice was a day short [M1].", "action": "Serve a fresh notice.", "priority": 1}
    turn = Turn(in_order(part(), full("The notice was a day short after all [M1]: serve a fresh one. He owes Rs. 54,000 [M1].",
                                      projection={"issues": [issue(RENT)], "comparison": [taken_back]})), words=SAID)
    assert _run(turn, reader(*passes(2)))["entry"] == "M3"
    with pytest.raises(Failure) as refused:
        the_file(turn, "M2")
    assert refused.value.kind == "StandingChanged" and "a day short after all" in the_file(turn, "M3")["text"]


@pytest.mark.parametrize("law", ["P3", "P1"])
def test_a_comparison_with_a_new_library_brings_back_nothing_that_nms_own_later_work_took_back(law):
    """It speaks of the law alone. A letter that the last part said not to send stays held, and the page says why."""
    letter = json.loads(proposed("## Demand notice\nReceipt date: [TO CONFIRM]")) | {"still_to_come": coming(RENT)}
    taken_back = {"entry": "M2", "state": "changed", "reason": "The letter claims a month too many [M1].", "action": "Do not send it.", "priority": 1}
    turn = Turn(in_order(SEARCH, OPEN, json.dumps(letter), full("Do not send the letter: it claims a month too many [M1]. He owes Rs. 54,000 [M1].",
                                                               projection={"issues": [issue(RENT)], "comparison": [taken_back]})), words=SAID)
    scope, library = {"account": turn.account, "matter": turn.matter}, LibraryStandIn(turn.store, edition=E1)
    assert engine(turn.store, turn.model, reader(*passes(2)), library).run_turn(**scope, turn=turn.turn, hold=turn.hold)["entry"] == "M3"
    library.edition, library._passages = E2, PASSAGES + (NEW,)
    job = turn.store.plan_standing(**scope, edition=E2, epoch=1)["standing"]
    assert job["scope"] == ["M2", "M3"] and [(one["entry"], one["state"]) for one in turn.store.standing_status(**scope)["standing"]["points"]] == [("M2", "changed")]
    hold = claim(turn.store, turn.account, job["work"])
    same = [{"entry": one, "state": "unchanged", "reason": f"The law leaves it as it was [{law}].", "action": "None.", "priority": 1} for one in job["scope"]]
    # From memory, the lead gives a line of a law that it has not opened here. It is there.
    said_so = json.loads(compare(same)) | {"lines": [{"source": "P1", "text": "must be in writing"}, {"source": "P3", "text": "remains operative"}]}
    said_so = json.dumps(said_so) if law == "P1" else compare(same)
    compared = engine(turn.store, Scripted(in_order(ISSUE, EXACT, said_so)), reader(ISSUE, EXACT, decision("full")), library)
    if law == "P1":
        with pytest.raises(Failure) as refused:
            compared.run_turn(**scope, turn=job["work"], hold=hold)
        assert refused.value.kind == "StandingSource", "this comparison has not read that law itself"
        return
    assert compared.run_turn(**scope, turn=job["work"], hold=hold)["saved"] == "yes"
    points = turn.store.standing_status(**scope)["standing"]["points"]
    assert [(one["entry"], one["state"]) for one in points] == [("M2", "unchanged"), ("M2", "changed"), ("M3", "unchanged")] and points[1]["action"] == "Do not send it."
    with pytest.raises(Failure) as refused:
        the_file(turn, "M2")
    assert refused.value.kind == "StandingChanged" and "He owes Rs. 54,000" in the_file(turn, "M3")["text"]


def test_a_matter_opens_whatever_law_a_later_reply_names_for_what_it_changes():
    """The law was read for the earlier reply alone, and nobody opened it again for the later one. The page gives it all the same."""
    because = {"entry": "M2", "state": "changed", "reason": "It took the notice as served, and the Act asks for writing [P1].", "action": "Serve it.", "priority": 1}
    turn = Turn(in_order(SEARCH, OPEN, full("The notice was good [P1].")), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    follow(turn, "It was never served.", full("Then the notice was not good [M3].", projection={"comparison": [because]},
                                              lines=[{"source": "M3", "text": "never served"}, {"source": "P1", "text": "must be in writing"}]))
    other = asks(("search_the_library", {"looking_for": "sale land years"})), asks(("read_exactly", {"act": "The Periods Act", "provision": "Article 54"}))
    assert _run(turn, reader(*other, decision("full"), decision("full")))["entry"] == "M4"
    point, = turn.store.standing_status(account=turn.account, matter=turn.matter)["standing"]["points"]
    assert point["reason"] == because["reason"] and [one["label"] for one in point["sources"]] == ["P1"]


def test_an_order_that_the_advocate_supplied_stays_approved_where_a_later_part_rests_on_it(tmp_path):
    """The reading that approved it was of that part. The part before it says nothing of the order."""
    holding.make(tmp_path / "holding")
    with _exercise(tmp_path, (M5,)) as case:
        current = _direct(case, M5)
        scope = {name: current[name] for name in ("account", "matter")}
        lead = Scripted(in_order(asks(_admit("D1.1")), part(), last("The order has the register preserved [S1.1].")))
        checked = reader(asks(ANY_LAW, exact(act="The Courts Code, 1908", provision="Order 39, Rule 1")), decision("full"),
                         asks(ANY_LAW, exact(label="S1.1")), _eligible("S1.1"))
        made = Engine(case.store, lead, Library(case.store, tmp_path / "holding", meaning=holding.Meanings()), Checks(case.store), GoOn(case.store), reviewer=checked)
        assert made.run_turn(**scope, turn=current["turn"], hold=current["hold"]) == {"saved": "yes", "entry": "M3"}
        assert case.store.resolve(**scope, label="S1.1")["approved"]
        assert [one["label"] for one in case.store.supplied_current(**scope)["passages"]] == ["S1.1"]


# --------------------------------------------------------------------------------------------------- what the lead is told of a fault found ---


def test_the_lead_puts_right_what_code_is_certain_of_and_may_keep_its_view_only_against_the_reader():
    """CR-06: what code is certain of, the model corrects. CR-18: on what the reader objects to, it goes back to the source, and may keep its view."""
    keep = "Where the source bears out what you said, keep it and show why. Leave everything else word for word as it was."
    turn = Turn(in_order(full(f"{ADVICE} {MADE_UP}"), full()), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    assert "Put each of them right, with whatever depends on it. Leave everything else word for word as it was." in told(turn) and keep not in told(turn)
    turn = Turn(in_order(full(), full("Six months' notice was needed [M1].")), words=SAID)
    assert _run(turn, reader(*held(), *passes()))["entry"] == "M2" and keep in told(turn) and "Put each of them right" not in told(turn)


# ------------------------------------------------------------------------------------------------------------------- the account (CR-12) ---


def test_what_the_reader_finds_wrong_is_to_be_put_right_in_the_account_too():
    correct_it = "Where your account of the issues says what was wrong, correct it there too."
    turn = Turn(in_order(keeps(note("Fifteen days' notice had to be given.", "M1")), full(), full("Six months' notice was needed [M1].")), words=SAID)
    assert _run(turn, reader(*held(), *passes()))["entry"] == "M2" and correct_it in told(turn)
    follow(turn, "And now?", full(), full("Six months, as I said [M1]."))
    assert _run(turn, reader(*held(), *passes()))["entry"] == "M4" and correct_it in told(turn), "an account from an earlier message counts as well"
    turn = Turn(in_order(full(), full("Six months' notice was needed [M1].")), words=SAID)
    assert _run(turn, reader(*held(), *passes()))["entry"] == "M2" and correct_it not in told(turn), "there is none to correct"


def test_a_fault_left_open_in_a_reply_is_before_the_lead_with_the_next_message():
    """The third reading still objected, so the reply went out with that. No later round could put the account right: the next message's work can."""
    wrong = "Fifteen days' notice had to be given."
    turn = Turn(in_order(keeps(note(wrong, "M1")), full(), full("Fifteen days were needed [M1]."), full("Fifteen days, then [M1].")), words=SAID)
    assert _run(turn, reader(*held(), *held(), *held()))["entry"] == "M2"
    follow(turn, "And now?", keeps(note("Six months' notice had to be given.", "M1", entry=1)), full())
    assert _run(turn, reader(*passes()))["entry"] == "M4"
    begins = view(turn)
    assert f"Entry 1, what shows it: {wrong}" in begins and "or a fault left open in an earlier reply, shows an entry to be wrong, correct that entry" in begins
    left = "These faults were still open in it when it went out, and the advocate sees them below it:\n\n- " + FAULT["about"] + "\n  " + FAULT["wrong"]
    assert f"Fifteen days, then [M1].\n\n{left}" in begins
    follow(turn, "Thank you. And the rent?", full())
    assert _run(turn, reader(*passes()))["entry"] == "M6" and view(turn).count("These faults were still open") == 1, "only the reply that has them"


def test_the_same_words_with_something_new_bring_that_entry_up_to_date():
    served = "The notice was served."
    turn = Turn(in_order(keeps(note(served, "M1", kind="what must be proved", stands="Nothing shows it yet."), note("So the time ran.", rests_on=[1])),
                         full(projection={"issues": [issue(ENDED)]})), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    follow(turn, "The postal slip shows delivery on 3 November 2026.",
           keeps(note("The  notice was served.", "M3", issue="X1", kind="what must be proved", stands="Proved by the postal slip.")), full())
    assert _run(turn, reader(*passes()))["entry"] == "M4"
    assert "Kept as entry 1.\nLook at entry 2 again: entry 1 has been corrected since." in told(turn)
    follow(turn, "And now?", full())
    assert [(one["entry"], one["words"], one.get("stands"), one["sources"]) for one in account(turn)["entries"]] == [
        (1, "The  notice was served.", "Proved by the postal slip.", ["M3"]), (2, "So the time ran.", None, [])]


def test_the_same_words_with_nothing_new_are_not_another_version(kept_by):
    first = note("The notice was served.", "M1", stands="Nothing shows it yet.")
    assert kept_by.keep(1, first)["kept"] == [1] and kept_by.keep(2, first, note("The notice was served.", "M1", stands="Nothing shows it yet."))["kept"] == [1, 1]
    assert [(number, version) for number, version, _ in kept_by.rows()] == [(1, 1)]
    assert kept_by.keep(3, note("The notice was served.", "M1", stands="It is admitted."))["kept"] == [1]
    assert [(number, version) for number, version, _ in kept_by.rows()] == [(1, 1), (1, 2)], "its earlier version is kept"


def test_a_fact_put_right_in_a_message_marks_what_rests_on_it_once_the_lead_corrects_its_entry():
    """Code cannot know which fact an ordinary message takes back. The lead is told to correct that entry, and code then names what rests on it."""
    turn = Turn(in_order(keeps(note("The rent is Rs. 18,000 a month.", "M1"), note("So five months come to Rs. 90,000.", rests_on=[1])), full()), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    follow(turn, "I was wrong: the rent was Rs. 20,000 a month.", keeps(note("The rent is Rs. 20,000 a month.", "M3", entry=1)), full())
    assert _run(turn, reader(*passes()))["entry"] == "M4"
    assert ("Where something that has come since, or a fault left open in an earlier reply, shows an entry to be wrong, correct that entry, and NM tells "
            "you which others rest on it.") in view(turn)
    assert "Look at entry 2 again: entry 1 has been corrected since." in told(turn)
    follow(turn, "And now?", full())
    assert {one["entry"]: one.get("look_again") for one in account(turn)["entries"]} == {1: None, 2: ["entry 1 has been corrected since"]}


# ------------------------------------------------------------------------------------- the second real run of 24 December 2026 ---


def test_an_issue_whose_name_stands_in_its_labels_place_is_taken_by_that_name():
    """The lead put its account's name for an issue where the board's label belongs. Sent back for it, it left every issue out, twice, and the
    board had none."""
    named = [{**issue(ENDED), "label": ENDED, "name": None}, {**issue(RENT), "label": RENT, "name": ""}]
    turn = Turn(in_order(full(projection={"issues": named}, kind="specific request")), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2" and len(turn.model.given) == 1
    assert [one["name"] for one in _board(turn)["issues"]] == [ENDED, RENT]
    # The board has them by those names now, so the same names mean the same issues.
    follow(turn, "And now?", full(SECOND, projection={"issues": [{**named[1], "standing": "He owes Rs. 54,000 [M1]."}]}))
    assert _run(turn, reader(*passes()))["entry"] == "M4"
    assert {one["name"]: one["standing"].split(" [")[0] for one in _board(turn)["issues"]} == {ENDED: issue(ENDED)["standing"].split(" [")[0], RENT: "He owes Rs. 54,000"}


@pytest.mark.parametrize("given", [{"label": "X9", "name": None}, {"label": "[X1]", "name": None}, {"label": "X1, X2", "name": None}, {"label": RENT, "name": ENDED}])
def test_a_label_that_names_no_issue_and_a_name_beside_one_are_still_sent_back(given):
    turn = Turn(in_order(full(projection={"issues": [{**issue(ENDED), **given}]}), full(projection={"issues": [issue(ENDED)]})), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2" and len(turn.model.given) == 2
    assert [one["name"] for one in _board(turn)["issues"]] == [ENDED]


def _issues(turn):
    """The matter's issues with the labels that NM gave them."""
    return [(one["label"], one["name"]) for one in turn.store.disputes(account=turn.account, matter=turn.matter)["disputes"]]


@pytest.mark.parametrize("given", [{"label": "X2", "name": RENT}, {"label": "X7", "name": RENT}])
def test_a_new_issue_with_a_label_guessed_ahead_is_taken_by_its_name(given):
    """Told that the first part stands under [X1], the lead called the next issue X2, with its name. Sent back for giving both, it kept the label
    and dropped the name, and was sent back again."""
    turn = Turn(in_order(part(FIRST, "The rent that is owed"), full(SECOND, projection={"issues": [{**issue(RENT), **given}]})), words=SAID)
    checked = reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M3" and len(turn.model.given) == 2
    assert _issues(turn) == [("X1", ENDED), ("X2", RENT)]
    # The reader sees the board as it will be, and no label that the board does not have.
    proposal = next(one for one in checked.given[-1]["material"] if one.startswith("Proposed checked matter board"))
    assert RENT in proposal and given["label"] not in proposal


@pytest.mark.parametrize("stops", [False, True])
def test_a_label_guessed_ahead_means_the_same_issue_until_the_board_has_it(stops):
    """The reader held the second issue back, and the lead handed it in again by its label alone. The board refused that, then left it out, and
    the advocate's board never had the second issue."""
    def second(name):
        return full(SECOND, projection={"issues": [{**issue(RENT), "label": "X2", "name": name}]})
    turn = Turn(steps(part(FIRST, RENT), second(RENT), *([Failure("gateway.provider_refused")] if stops else []), second(None)), words=SAID)
    checked = reader(*passes(), *held(), *([] if stops else passes()))
    if stops:
        with pytest.raises(Failure):
            _run(turn, checked)
        _paused(turn, Failure("gateway.provider_refused"))
        turn.store.continue_(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
        turn.claim()
        checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M3" and len(turn.model.given) == 3 + stops
    assert _issues(turn) == [("X1", ENDED), ("X2", RENT)]


def test_a_label_with_the_boards_own_name_beside_it_is_that_issue_and_with_another_name_the_reader_is_told():
    turn = Turn(in_order(full(projection={"issues": [issue(ENDED)]})), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    both = {**issue(ENDED), "label": "X1", "standing": "He had fifteen days [M1]."}
    follow(turn, "And now?", full(SECOND, projection={"issues": [both]}))
    assert _run(turn, reader(*passes()))["entry"] == "M4" and len(turn.model.given) == 1
    assert _issues(turn) == [("X1", ENDED)] and _board(turn)["issues"][0]["standing"].startswith("He had fifteen days")
    # Which of the two it means, code cannot know. It was sent back for that until the real run of 26 December 2026, in which the lead was sent back for a
    # name that it had given right. What code cannot tell is the reader's to judge (CR-06): the board keeps its name, and the reader is told of the other.
    follow(turn, "And the rent?", full(SECOND, projection={"issues": [both | {"name": RENT}]}), full(SECOND, projection={"issues": [issue(RENT)]}))
    checked = reader(*held(), *passes())
    assert _run(turn, checked)["entry"] == "M6" and len(turn.model.given) == 2
    assert f"The lead calls this issue \u201c{RENT}\u201d. On the board it is \u201c{ENDED}\u201d" in given(checked, 1) and "The lead calls this issue" not in given(checked, 2)
    assert _issues(turn) == [("X1", ENDED), ("X2", RENT)] and _board(turn)["issues"][0]["standing"].startswith("He had fifteen days")


def test_the_reader_is_told_that_what_the_lead_leaves_as_it_is_stays():
    """It took issues left as they were for a board with none, and held sound advice for that, in both real runs."""
    turn = Turn(in_order(full(projection={"next": "Prove when the notice reached him [M1].", "issues": None})), words=SAID)
    checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M2"
    board = next(one for one in checked.given[0]["material"] if one.startswith("Proposed checked matter board"))
    assert '"issues": null' in board and "What is null is not changed, and stays as it stands" in board


@pytest.mark.parametrize("when", ["as the lead hands in", "while it is read"])
def test_the_lead_is_told_that_a_message_came_before_its_work_could_be_shown(when):
    """An answer came while the lead wrote its advice, which was held back for it. Told nothing of that, the lead handed in a few lines on
    "my earlier advice", which the advocate had never seen."""
    def writes(output):
        def then(call):
            answer(turn, "The notice reached him on 3 November.", "M3")
            return output
        return then
    lead, checked = (writes(full()), passes()) if when == "as the lead hands in" else (full(), [SEARCH, OPEN, writes(decision("full"))] + passes())
    turn = Turn(steps(shows(UNDERSTOOD, WHEN), lead, full(SECOND)), words=SAID)
    assert _run(turn, Scripted(steps(*checked), identity="stand-in-review"))["entry"] == "M5"
    [*_, held_back] = turn.model.given[-1]["rounds"][-1]["then"]
    assert "The advocate [M4], answering [M3]:\nThe notice reached him on 3 November." in turn.model.given[-1]["rounds"][-1]["then"]
    assert "they have been shown only [M2], [M3]. The advocate wrote that before what you just handed in could be shown to them" in held_back
    assert ADVICE not in [words for _, _, words in said(turn)] and said(turn)[-1][2] == SECOND


def test_a_message_that_comes_while_the_lead_looks_something_up_holds_nothing_back():
    def writes(call):
        turn.write("The notice reached him on 3 November.")
        return SEARCH
    turn = Turn(steps(writes, full()), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M3"
    assert turn.model.given[-1]["rounds"][-1]["then"] == ["The advocate [M2]:\nThe notice reached him on 3 November."]


def test_what_waits_for_the_advocate_does_not_keep_the_work_going():
    """The lead gave as still to come the reading of a letter that the advocate was yet to send. NM took its finished advice for a part, and the work
    went on for a letter that was not there."""
    awaited = coming("Review the signed letter when it comes.", waits_for="the advocate")
    turn, checked = Turn(in_order(full(still_to_come=awaited)), words=SAID), reader(*passes())
    assert _run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 1 and turn.page()["turn"] == "done"
    assert said(turn)[-1][2] == ADVICE and "one part of the work" not in given(checked, 1)
    # Beside work that it does go on with, only that is named as still to come, and the work ends with it.
    turn, checked = Turn(in_order(full(FIRST, still_to_come=awaited + coming(RENT)), full(SECOND, still_to_come=awaited)), words=SAID), reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M3" and len(turn.model.given) == 2
    assert [words for _, whose, words in said(turn) if whose == "reply"] == [f"{FIRST}\n\n**Still to come:** {RENT}.", SECOND]


BOTH = f"{FIRST}\n\n{SECOND}"
ALONE = "hand in the most pressing issue alone now"


def whole(words=BOTH, form="full advice", **more):
    """The work on both issues in one, as the real AI hands it in."""
    return full(words, form, **({"projection": {"issues": [issue(ENDED), issue(RENT, priority=2)]}} | more))


def test_work_on_more_than_one_issue_that_comes_in_whole_is_asked_for_one_issue_at_a_time_before_anything_is_read():
    """With the real AI every issue came in one hand-in, so the advocate saw none until all were read (runs of 24 and 25 December 2026)."""
    turn, checked = Turn(steps(whole(), part(), last()), words=SAID), reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M3" and told(turn).count(ALONE) == 1
    asked = turn.model.given[1]["rounds"][-1]["then"]
    assert len(asked) == 1 and asked[0].startswith("A note from NM, not from the advocate.") and "hand in all of it" not in asked[0]
    assert [words for _, whose, words in said(turn) if whose == "reply"] == [f"{FIRST}\n\n**Still to come:** {RENT}.", SECOND]
    assert len([one for one in checked.given if not one["rounds"]]) == 2 and SECOND not in given(checked, 1), "the whole was not read first"


def test_issues_that_cannot_be_told_apart_come_in_together_after_all_and_nm_asks_only_once():
    turn, checked = Turn(steps(whole(), whole()), words=SAID), reader(*passes())
    assert _run(turn, checked)["entry"] == "M2" and told(turn).count(ALONE) == 1
    assert said(turn)[-1][2] == BOTH and BOTH in given(checked, 1) and turn.page()["turn"] == "done"


@pytest.mark.parametrize("handed", [
    whole(kind="specific request"),
    whole(form="question"),
    whole(projection={"issues": [issue(ENDED), issue(RENT, state="superseded", priority=None)]}),
    whole(still_to_come=coming(RENT, waits_for="the advocate"), projection={"issues": [issue(ENDED)]}),
], ids=["a specific request", "a question back", "one issue that still stands", "one issue"])
def test_nm_asks_for_one_issue_at_a_time_only_in_full_work_on_more_than_one(handed):
    turn = Turn(steps(handed), words=SAID)
    try:
        _run(turn, reader(*passes()))
    except StopIteration:
        pass        # what else that hand-in may lack is no matter here: only what the lead is told of it
    assert ALONE not in json.dumps([one["rounds"] for one in turn.model.given], ensure_ascii=False)


def test_what_is_left_of_the_work_is_not_asked_for_in_parts_again():
    turn = Turn(steps(part(FIRST, RENT, "the costs"), whole(SECOND, projection={"issues": [issue(RENT), issue("The costs", priority=2)]})), words=SAID)
    assert _run(turn, reader(*passes(2)))["entry"] == "M3" and ALONE not in told(turn)


def test_a_message_that_overtook_the_whole_is_the_one_thing_that_the_lead_is_told_of():
    """The whole is held back for the message already, and has to be worked out with it first."""
    def writes(call):
        turn.write("He has now left the shop.")
        return whole()
    turn = Turn(steps(writes, part(), last()), words=SAID)
    assert _run(turn, reader(*passes(2)))["entry"] == "M4"
    after = "\n".join(turn.model.given[1]["rounds"][-1]["then"])
    assert "It was held back" in after and ALONE not in after


def test_a_turn_that_is_run_again_after_nm_asked_for_one_issue_goes_on_from_there():
    turn = Turn(steps(whole(), Failure("gateway.provider_refused"), part(), last()), words=SAID)
    with pytest.raises(Failure):
        _run(turn, reader())
    _paused(turn, Failure("gateway.provider_refused"))
    turn.store.continue_(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
    turn.claim()
    checked = reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M3" and told(turn).count(ALONE) == 1 and len(turn.model.given) == 4
    assert [words for _, whose, words in said(turn) if whose == "reply"] == [f"{FIRST}\n\n**Still to come:** {RENT}.", SECOND]
