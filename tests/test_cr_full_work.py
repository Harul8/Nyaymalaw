"""Full work, step by step in the advocate's sight: the change requests CR-07 to CR-12 (docs/01_requirements.md, Appendix C), in the test copy,
with scripted models. Every person, place, paper and amount is invented."""
import json

import pytest

from nm.matter_store.cards import ASKED_AT_WORK, UNDERSTANDING
from nm.shared import identifiers
from nm.shared.failures import Failure
from standins.gateway import Scripted, asks, hand_in, in_order
from tests.engine.test_lead import Turn, read
from tests.test_s11_review import FAULT, OPEN, SEARCH, _board, _paused, _run, decision

SAID = ("We act for Mrs. Sarvani Kolluri. She let Shop No. 7, Koti, to Mr. Devendra Pulla at Rs. 18,000 a month, and wants him out and the rent that is "
        "due. He says that he has paid part of it. Work the whole matter.")
UNDERSTOOD = "You act for Mrs. Kolluri, the landlady of Shop No. 7 [M1]. Two things are in issue: whether the tenancy was ended rightly, and what rent is owed [M1]."
WHEN = {"question": "On what date did the notice reach Mr. Pulla?", "why": "The time that he had to leave runs from it [M1]."}
MONTHS = {"question": "For which months was the money that he paid?", "why": "It decides how much is still owed [M1]."}
ADVICE = "The notice was good and five months' rent is owed [M1]."


def reader(*answers):
    return Scripted(in_order(*answers), identity="stand-in-review")


def shows(words=UNDERSTOOD, *questions):
    return asks(("show_understanding", {"words": words, "questions": list(questions) or None}))


def ask_now(*questions):
    return asks(("ask_while_working", {"questions": list(questions)}))


def full(words=ADVICE, form="short answer", **more):
    return json.dumps({"reply": words, "form": form, "name": None, "kind": "full work"} | more)


def said(turn):
    return [(one["label"], one["whose"], one["words"]) for one in turn.page()["entries"]]


def unreviewed(turn):
    """What the page marks as not yet reviewed."""
    browser = __import__("secrets").token_hex(32)
    view = turn.store.view_open(account=turn.account, matter=turn.matter, browser=browser, operation=identifiers.new("request"))["view"]
    return turn.store.status_in_view(account=turn.account, matter=turn.matter, browser=browser, view=view).get("unreviewed", [])


def told(turn, call=-1):
    """What NM has answered and told the lead since the turn began, by the given call."""
    return "\n\n".join(words for one in turn.model.given[call]["rounds"] for words in (*(answer["words"] for answer in one["answers"]), *one["then"]))


# ------------------------------------------------------------------------------------------------------- CR-07, what NM has understood ---


def test_a1_a2_the_understanding_is_on_the_page_before_any_reading_and_loses_its_mark_with_the_reply():
    seen = {}

    def looks(call):
        seen.update(entries=said(turn), turn=turn.page()["turn"], marked=unreviewed(turn), read=len(checked.given))
        return full()
    turn, checked = Turn(None, words=SAID), reader(SEARCH, OPEN, decision("full"))
    turn.model._script = lambda call, left=iter([shows(), looks]): (one(call) if callable(one := next(left)) else one)
    assert _run(turn, checked) == {"saved": "yes", "entry": "M3"}
    assert seen == {"entries": [("M1", "message", SAID), ("M2", "reply", UNDERSTOOD)], "turn": "running", "marked": [2], "read": 0}
    assert said(turn) == [*seen["entries"], ("M3", "reply", ADVICE)] and unreviewed(turn) == [] and turn.page()["turn"] == "done"
    assert "The advocate now has what you have understood, as [M2], marked as not yet reviewed." in told(turn)
    first = "\n\n".join(checked.given[0]["material"])
    assert "[M2]:\n" + UNDERSTOOD in first and "You are the first to review it" in first, "the reader comes to it with its first reading"
    assert "This is your second look" not in json.dumps([call["rounds"] for call in checked.given]), "it is no earlier work to be compared with"


@pytest.mark.parametrize("words, why", [
    ("The notice had to be given in writing [P1].", "their messages and papers alone"),
    ("The notice period ends on 20 January 2027 [C1].", "their messages and papers alone"),
    ("The tenancy is in issue [X1].", "their messages and papers alone"),
    ('The advocate says "he has paid it all" [M1].', "These words are not in M1"),
    ("The agreement was signed in April [D9.1].", "D9.1 is not a label you have been given")])
def test_a3_a4_law_a_count_or_words_that_nobody_wrote_are_not_shown_and_the_lead_is_told(words, why):
    turn, checked = Turn(in_order(shows(words), full()), words=SAID), reader(SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M2"
    assert "Nothing was shown." in told(turn) and why in told(turn)
    assert [whose for _, whose, _ in said(turn)] == ["message", "reply"] and words not in json.dumps(said(turn))


def test_a5_a6_what_the_advocate_writes_first_is_read_first_and_a_correction_reaches_the_next_thing_shown():
    def writes(call):
        turn.write("I was wrong: we act for Mr. Pulla.")
        return shows()
    right = "You act for Mr. Pulla, the tenant [M2]."
    def corrects(call):
        turn.write("The rent was Rs. 16,000 a month.")
        return SEARCH
    turn, checked = Turn(None, words=SAID), reader(SEARCH, OPEN, decision("full"))
    turn.model._script = lambda call, left=iter([writes, shows(right), corrects, full("Rs. 16,000 a month is what he owes [M4].")]): (
        one(call) if callable(one := next(left)) else one)
    assert _run(turn, checked)["entry"] == "M5"
    assert [words for _, _, words in said(turn)] == [SAID, "I was wrong: we act for Mr. Pulla.", right, "The rent was Rs. 16,000 a month.",
                                                    "Rs. 16,000 a month is what he owes [M4]."]
    assert "because the advocate has written since" in told(turn, 1) and "I was wrong" in told(turn, 1)
    assert "Rs. 16,000 a month." in told(turn, 3) and "The rent was Rs. 16,000 a month." in "\n".join(checked.given[0]["material"])


@pytest.mark.parametrize("after", ["the entry", "the step"])
def test_a7_a8_a_crash_or_a_stop_leaves_it_once_and_the_work_goes_on(after):
    turn, checked = Turn(in_order(shows(UNDERSTOOD, WHEN), full()), words=SAID), reader(SEARCH, OPEN, decision("full"))
    keeps, broken = turn.store.save_step, []

    def breaks(**given):
        if given["step"].endswith("/library/1/1") and given["state"] == "done" and not broken:
            broken.append(1)
            if after == "the step":
                keeps(**given)
            raise Failure("store.write_failed")
        return keeps(**given)
    turn.store.save_step = breaks
    with pytest.raises(Failure):
        _run(turn, checked)
    assert [label for label, _, _ in said(turn)] == ["M1", "M2", "M3"]
    turn.crashed()
    assert _run(turn, checked)["entry"] == "M4" and len(turn.model.given) == 2
    assert [label for label, _, _ in said(turn)] == ["M1", "M2", "M3", "M4"]


def test_a9_a10_another_account_cannot_read_it_and_no_file_of_it_is_given():
    turn = Turn(in_order(shows(), Failure("gateway.provider_refused")), words=SAID)
    with pytest.raises(Failure):
        _run(turn, reader())
    stranger = dict(account=identifiers.new("user"), matter=turn.matter)
    for reads in (turn.store.conversation, turn.store.open):
        with pytest.raises(Failure) as refused:
            reads(**stranger)
        assert refused.value.code == "access.not_yours"
    for scope in (stranger, dict(account=turn.account, matter=turn.matter)):
        with pytest.raises(Failure):
            turn.store.export_source(**scope, entry="M2")


def test_a11_a_reply_that_shows_nothing_first_goes_as_it_did():
    turn, checked = Turn(in_order(hand_in("Yes, he can [M1].", kind="specific request")), words="Can he be asked to leave?"), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 1 and unreviewed(turn) == []


def test_the_notes_to_the_lead_say_what_the_advocate_has_and_what_they_do_not():
    turn = Turn(in_order(shows(), full('The Act says "nothing of the kind" [M1].'), full()), words=SAID)
    assert _run(turn, reader(SEARCH, OPEN, decision("full")))["entry"] == "M3"
    assert "they have been shown only [M2]" in told(turn) and "the first they read after that" in told(turn)
    assert "They see neither it nor anything" not in told(turn)


def test_what_code_can_no_longer_confirm_in_what_was_shown_goes_to_the_reader():
    turn, checked = Turn(in_order(shows('He is said to owe "five months of rent" to her [M1].'), full()), words=SAID), reader(SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M3"
    assert "Shown while NM worked [M2]" in "\n".join(checked.given[0]["material"])


# ------------------------------------------------------------------------------------------------------- CR-08, questions while NM works ---


def test_b1_each_question_stands_by_itself_with_its_reason_and_is_open_on_the_board():
    turn, checked = Turn(in_order(shows(UNDERSTOOD, WHEN, MONTHS), full()), words=SAID), reader(SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M5"
    assert said(turn)[2:4] == [("M3", "question", f"{WHEN['question']}\n\n{WHEN['why']}"), ("M4", "question", f"{MONTHS['question']}\n\n{MONTHS['why']}")]
    assert [(one["number"], one["words"]) for one in _board(turn)["questions"]] == [(3, WHEN["question"]), (4, MONTHS["question"])]
    assert [one["number"] for one in _board(turn)["work"]] == [5], "what NM showed while it worked is no work of its own on the board"
    assert "They have now been asked [M3] and [M4]." in told(turn)
    assert "The questions put to them, which stand above: [M3], [M4]." in "\n".join(checked.given[0]["material"])


def test_b2_b5_an_answer_given_while_nm_works_joins_the_work_and_the_other_question_stays_open():
    def answers(call):
        sent = turn.store.send(account=turn.account, matter=turn.matter, words="On 14 November 2026.", expected_revision=1, answers="M3",
                               request=identifiers.new("request"))
        assert sent["turn"] == turn.turn and sent["joined"] == "open turn"
        return SEARCH
    turn, checked = Turn(None, words=SAID), reader(SEARCH, OPEN, decision("full"))
    turn.model._script = lambda call, left=iter([shows(UNDERSTOOD, WHEN, MONTHS), answers, full("He had until the end of November [M5].")]): (
        one(call) if callable(one := next(left)) else one)
    assert _run(turn, checked)["entry"] == "M6"
    assert "The advocate [M5], answering [M3]:\nOn 14 November 2026." in told(turn)
    assert [one["number"] for one in _board(turn)["questions"]] == [4]


def test_b3_b4_the_same_question_is_not_asked_twice_and_a_second_round_follows_when_the_law_shows_more():
    again = {"question": "On what date did the notice  reach Mr. Pulla?", "why": "The Act counts from it."}
    turn = Turn(in_order(shows(UNDERSTOOD, WHEN), asks(SEARCH_THE_LAW), ask_now(again, MONTHS, MONTHS), full()), words=SAID)
    assert _run(turn, reader(SEARCH, OPEN, decision("full")))["entry"] == "M5"
    assert [(label, whose) for label, whose, _ in said(turn)] == [("M1", "message"), ("M2", "reply"), ("M3", "question"), ("M4", "question"), ("M5", "reply")]
    assert "They have now been asked [M4]. [M3] and [M4] had asked the same before, so that was not asked again." in told(turn)
    assert turn.page()["progress"][:4] == ["Reading what you wrote", "Setting out what it has understood", "Going on with the work",
                                           "Searching the law: the notice that ends a tenancy"]


SEARCH_THE_LAW = ("search_the_library", {"looking_for": "the notice that ends a tenancy"})


def test_b6_the_question_that_ends_its_turn_is_as_it_was_and_is_known_again_when_it_was_asked_at_work():
    turn = Turn(in_order(shows(UNDERSTOOD, WHEN), hand_in(WHEN["question"], form="question"), hand_in("Which month did he pay for?", form="question")), words=SAID)
    assert _run(turn, reader(decision("neutral"), decision("neutral")))["entry"] == "M4"
    assert "The same question [M3] is already saved." in told(turn) and turn.page()["turn"] == "done"


def _unit(turn, which=None):
    scope = dict(account=turn.account, turn=which or turn.turn)
    return turn.store.earning_origin(**scope)["unit"], turn.store.earning_witness(**scope)["entry"]


def test_b7_b8_the_work_is_settled_once_by_its_last_reply_and_a_later_answer_is_a_piece_of_its_own():
    seen = []

    def answers(call):
        turn.store.send(account=turn.account, matter=turn.matter, words="On 14 November 2026.", expected_revision=1, answers="M3",
                        request=identifiers.new("request"))
        seen.append(_unit(turn))
        return SEARCH
    turn, checked = Turn(None, words=SAID), reader(SEARCH, OPEN, decision("full"), SEARCH, OPEN, decision("full"))
    turn.model._script = lambda call, left=iter([shows(UNDERSTOOD, WHEN, MONTHS), answers, full(), full("It was for April and May [M7].")]): (
        one(call) if callable(one := next(left)) else one)
    assert _run(turn, checked)["entry"] == "M6"
    first = turn.turn
    assert seen == [(first, None)] and _unit(turn) == (first, "M6"), "nothing it showed on the way settles it, and an answer in the same work is no other unit"
    later = turn.store.send(account=turn.account, matter=turn.matter, words="For April and May.", expected_revision=5, answers="M4", request=identifiers.new("request"))
    turn.turn = later["turn"]
    turn.claim()
    assert _unit(turn) == (later["turn"], None) and _unit(turn, first) == (first, "M6")
    assert _run(turn, checked)["entry"] == "M8" and _unit(turn) == (later["turn"], "M8") and _unit(turn, first) == (first, "M6")


def test_b7_a_unit_whose_turn_ended_with_a_question_is_settled_by_the_reply_to_its_answer_alone():
    """As before step 2, though the understanding was shown first."""
    turn = Turn(in_order(shows(), hand_in("Which month did he pay for?", form="question"), shows("You say that it was for April [M4]."), full("He owes four months [M4].")),
                words=SAID)
    checked = reader(decision("neutral"), SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M3"
    first = turn.turn
    assert _unit(turn) == (first, None)
    turn.turn = turn.store.send(account=turn.account, matter=turn.matter, words="April.", expected_revision=1, answers="M3", request=identifiers.new("request"))["turn"]
    turn.claim()
    assert _run(turn, checked)["entry"] == "M6"
    assert _unit(turn) == (first, "M6") and _unit(turn, first) == (first, "M6")


def test_b9_a_question_that_rests_on_law_or_a_count_is_not_put():
    turn = Turn(in_order(ask_now({"question": "Did he get the notice?", "why": "Section 106 asks for it [P1]."}), full()), words=SAID)
    assert _run(turn, reader(SEARCH, OPEN, decision("full")))["entry"] == "M2" and "their messages and papers alone" in told(turn)


# ------------------------------------------------------------------------------------------------- what only the store itself may do ---


def test_nobody_but_the_store_saves_the_step_that_says_what_was_shown_and_it_takes_no_law_and_no_blank():
    turn = Turn(in_order(full()), words=SAID)
    scope = dict(account=turn.account, turn=turn.turn, hold=turn.hold)
    with pytest.raises(Failure) as refused:
        turn.store.save_step(**scope, step=f"{turn.turn}/shown/1/1", state="done", produced="{}", request=identifiers.new("request"))
    assert refused.value.kind == "ReviewMissing"
    turn.store.read_inbox(**scope, step=f"{turn.turn}/lead/1")
    now = dict(scope, step=f"{turn.turn}/library/1/1", expected_revision=1, instructions=["a" * 64], models=["stand-in"])
    for words, kind in (("A notice is needed [P1].", "ReviewMissing"), ("It ends on 20 January [C1].", "ReviewMissing"), ("As in [X1].", "ReviewMissing"), ("  ", None)):
        with pytest.raises(Failure) as refused:
            turn.store.show_understanding(**now, words=words)
        assert refused.value.kind == kind and len(said(turn)) == 1
    with pytest.raises(Failure):
        turn.store.show_understanding(**now | {"step": f"{turn.turn}/lead/1"}, words=UNDERSTOOD)
    assert turn.store.show_understanding(**now | {"expected_revision": 0}, words=UNDERSTOOD) == {"saved": "no", "stale": "yes"}
    assert turn.store.show_understanding(**now | {"hold": turn.hold + 1}, words=UNDERSTOOD) == {"saved": "no"}
    first = turn.store.show_understanding(**now, words=UNDERSTOOD, questions=[WHEN])
    assert first == {"saved": "yes", "shown": ["M2", "M3"], "repeats": []} == turn.store.show_understanding(**now, words=UNDERSTOOD, questions=[WHEN])
    forms = [one["at_work"] for one in turn.store.conversation(account=turn.account, matter=turn.matter)["entries"] if one["whose"] != "message"]
    assert forms == [True, True] and {UNDERSTANDING, ASKED_AT_WORK} == {"understanding", "asked while working"}


def test_the_lead_is_offered_both_tools_by_their_own_words_and_the_reader_neither():
    turn, checked = Turn(in_order(full()), words=SAID), reader(SEARCH, OPEN, decision("full"))
    _run(turn, checked)
    offered = {one["name"]: one for one in turn.model.given[0]["tools"]}
    assert "before your research" in offered["show_understanding"]["means"] and "go on working meanwhile" in offered["ask_while_working"]["means"]
    for hidden in ("instructions", "models", "expected_revision", "step", "hold"):
        assert hidden not in json.loads(offered["show_understanding"]["takes"])["properties"]
    assert not {"show_understanding", "ask_while_working"} & {one["name"] for one in checked.given[0]["tools"]}
