"""Full work, step by step in the advocate's sight: the change requests CR-07 to CR-12 (docs/01_requirements.md, Appendix C), in the test copy,
with scripted models. Every person, place, paper and amount is invented."""
import json
from contextlib import closing
from types import SimpleNamespace

import pytest

from nm import matter_store
from nm.matter_store.cards import ASKED_AT_WORK, UNDERSTANDING
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.protected_position import Positions
from standins import matter_store as standin_store
from standins.gateway import Scripted, asks, hand_in, in_order
from tests.engine.test_lead import Turn, read
from tests.test_s11_review import FAULT, OPEN, SEARCH, _board, _paused, _run, decision
from tests.test_s18_p5_core import _prepare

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


def test_what_an_earlier_setting_worked_out_is_not_shown_and_the_lead_shows_it_afresh():
    """A round saved under instructions that have changed since is carried over as history. Its words do not go before the advocate."""
    turn, checked = Turn(in_order(shows("You act for Mrs. Kolluri [M1]."), full()), words=SAID), reader(SEARCH, OPEN, decision("full"))
    owner, step = dict(account=turn.account, turn=turn.turn, hold=turn.hold), identifiers.step_name(turn.turn, "lead", 1)
    turn.store.read_inbox(**owner, step=step)
    turn.store.save_step(**owner, step=step, request=identifiers.new("request"), state="started")
    turn.store.save_step(**owner, step=step, request=identifiers.new("request"), state="done", working="[]", instructions="a" * 64, model="stand-in",
                         tokens_in=1, cost=25, produced=json.dumps({"output": "", "asks": shows(UNDERSTOOD, WHEN)}))
    turn.crashed()
    assert _run(turn, checked)["entry"] == "M3" and [words for _, _, words in said(turn)] == [SAID, "You act for Mrs. Kolluri [M1].", ADVICE]
    assert "worked out under an earlier setting" in "\n".join(turn.model.given[0]["material"])


def test_a_request_to_show_that_cannot_be_read_shows_nothing_and_the_lead_is_told():
    turn = Turn(in_order(asks(("show_understanding", "no list at all"), ("show_understanding", {"questions": None}), ("ask_while_working", {"questions": "When?"}),
                              ("ask_while_working", {"questions": []})), full()), words=SAID)
    assert _run(turn, reader(SEARCH, OPEN, decision("full")))["entry"] == "M2"
    assert [answer["words"].startswith("This could not be done.") for answer in turn.model.given[1]["rounds"][0]["answers"]] == [True] * 4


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


def test_what_code_only_doubts_in_what_was_shown_goes_to_the_reader():
    """Until CR-40 the example was words in quotation marks with no source beside them, which are no concern of code's since then."""
    turn = Turn(in_order(full()), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    follow(turn, "And the rent?", shows("The notice was good, as I said [M2]."), full("He owes five months' rent [M1]."))
    checked = reader(*passes())
    assert _run(turn, checked)["entry"] == "M5"
    assert "Shown while NM worked [M4]: [M2]" in "\n".join(checked.given[0]["material"]), "NM's own words are no evidence of a fact"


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
    turn.model._script = lambda call, left=iter([shows(UNDERSTOOD, WHEN, MONTHS), answers, full(
        "He had until the end of November [M5].", projection={"resolutions": [{"question": "M3", "answer": "M5"}]})]): (
        one(call) if callable(one := next(left)) else one)
    assert _run(turn, checked)["entry"] == "M6"
    assert "The advocate [M5], answering [M3]:\nOn 14 November 2026." in told(turn)
    assert [one["number"] for one in _board(turn)["questions"]] == [4]


def test_a_question_answered_by_its_button_is_linked_already_and_the_leads_saying_so_is_no_fault():
    """Real run of 24 December 2026: sound advice was sent back three times because the lead, rightly, said which message had answered NM's
    question. A message can answer another question too, and only the lead can say that."""
    def answers(call):
        turn.store.send(account=turn.account, matter=turn.matter, words="On 14 November 2026. The money was for May.", expected_revision=1, answers="M3",
                        request=identifiers.new("request"))
        return SEARCH
    linked = full("He had until the end of November [M5].", projection={"resolutions": [{"question": "M3", "answer": "M5"}, {"question": "M4", "answer": "M5"}]})
    turn, checked = Turn(None, words=SAID), reader(SEARCH, OPEN, decision("full"))
    turn.model._script = lambda call, left=iter([shows(UNDERSTOOD, WHEN, MONTHS), answers, linked]): (one(call) if callable(one := next(left)) else one)
    assert _run(turn, checked)["entry"] == "M6" and len(turn.model.given) == 3, "it is taken as it is handed in"
    assert _board(turn)["questions"] == [] and "In resolutions" not in told(turn)
    assert turn.store.conversation(account=turn.account, matter=turn.matter)["resolved"] == [{"question": "M4", "answer": "M5"}], "and what is linked is not linked twice"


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


# ------------------------------------------------------------------------------- CR-09 and CR-18, issue by issue, and how often each is read ---

ENDED, RENT = "whether the tenancy was ended rightly", "what rent is owed"
FIRST = "The notice ended the tenancy: it gave him fifteen days [M1]."
SECOND = "He owes Rs. 54,000 after what he paid [M1]. File for the shop and the money together."


def issue(name, standing="As worked out so far [M1].", **more):
    return {"label": None, "name": name, "state": "current", "standing": standing, "priority": 1, "last_days": []} | more


def coming(*what, waits_for="nothing"):
    """What is still to come, as the lead hands it in."""
    return [{"what": one, "waits_for": waits_for} for one in what]


def part(words=FIRST, *to_come, name=ENDED):
    return full(words, still_to_come=coming(*(to_come or (RENT,))), projection={"issues": [issue(name)]})


def last(words=SECOND, name=RENT):
    return full(words, projection={"issues": [issue(name)]})


def passes(count=1):
    """A reader that passes what it is given, after a search and an opening of its own."""
    return [one for _ in range(count) for one in (SEARCH, OPEN, decision("full"))]


def held(*objections):
    return [SEARCH, OPEN, decision("full", "hold", objections=list(objections) or [FAULT])]


def given(checked, reading):
    """What the reader was given for its reading of that number."""
    first = [call for call in checked.given if not call["rounds"]]
    return "\n\n".join(first[reading - 1]["material"])


def test_c1_c2_each_issue_is_read_and_shown_when_it_is_finished_and_the_whole_is_read_together_at_the_end():
    seen = []

    def looks(call):
        seen.append((turn.page()["turn"], [one[0] for one in said(turn)], len([one for one in checked.given if not one["rounds"]]), unreviewed(turn)))
        return last()
    turn, checked = Turn(None, words=SAID), reader(*passes(2))
    turn.model._script = lambda call, left=iter([shows(), part(), looks]): (one(call) if callable(one := next(left)) else one)
    assert _run(turn, checked) == {"saved": "yes", "entry": "M4"}
    assert seen == [("running", ["M1", "M2", "M3"], 1, [])], "the first is on the page, read, while the lead works on the second"
    assert said(turn)[2] == ("M3", "reply", f"{FIRST}\n\n**Still to come:** {RENT}.") and said(turn)[3] == ("M4", "reply", SECOND)
    assert "The advocate now has this part, as [M3]." in told(turn) and f"On the board it is under [X1] {ENDED}." in told(turn)
    one, whole = given(checked, 1), given(checked, 2)
    assert f"The lead is still working on: {RENT}." in one and "[M2]:\n" + UNDERSTOOD in one and "last part of the work" not in one
    assert "This response is the last part of the work." in whole and f"[M3]:\n{FIRST}" in whole and "You are the first to review it" not in whole
    assert "NM reply [M3]" not in whole and "This is your second look" not in json.dumps([call["rounds"] for call in checked.given]), "it is no earlier work"
    board = _board(turn)
    assert [(one["name"], one["reply"], one["earlier"]) for one in board["issues"]] == [(ENDED, 3, False), (RENT, 4, False)]
    assert [one["number"] for one in board["work"]] == [4, 3] and turn.page()["turn"] == "done"


def test_a_question_asked_at_work_with_its_reason_is_no_earlier_conclusion_and_costs_no_second_look():
    """Its reason names a source, as NM's own conclusions do (CR-04). But it was read with the first issue, as part of this same work."""
    turn = Turn(in_order(shows(UNDERSTOOD, WHEN, MONTHS), part(), last()), words=SAID)
    checked = reader(SEARCH, OPEN, decision("full"), SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["saved"] == "yes" and len(checked.given) == 6
    assert not any("This is your second look" in "\n".join(words for one in call["rounds"] for words in one["then"]) for call in checked.given)


def test_c9_no_part_can_be_seen_or_had_as_a_file_before_it_is_read():
    seen = []

    def looks(call):
        entries = turn.store.conversation(account=turn.account, matter=turn.matter)["entries"]
        seen.append([one["label"] for one in entries])
        assert FIRST not in repr([entries, said(turn), _board(turn)])
        with pytest.raises(Failure):
            turn.store.export_source(account=turn.account, matter=turn.matter, entry="M2")
        return decision("full")
    turn, checked = Turn(in_order(part(), last()), words=SAID), Scripted(None, identity="stand-in-review")
    checked._script = lambda call, left=iter([SEARCH, OPEN, looks, *passes()]): (one(call) if callable(one := next(left)) else one)
    assert _run(turn, checked)["entry"] == "M3" and seen == [["M1"]]
    assert turn.store.export_source(account=turn.account, matter=turn.matter, entry="M2") and turn.store.export_source(account=turn.account, matter=turn.matter, entry="M3")


def test_c3_c5_each_part_has_three_readings_of_its_own_and_none_is_read_a_fourth_time():
    """The first is held twice and shown after its third reading with a point still open. The second can be held twice as well."""
    turn = Turn(in_order(part(), part(FIRST + " He got it."), part(FIRST + " It reached him."), last(), last(SECOND + " Now."), last(SECOND + " At once.")), words=SAID)
    checked = reader(*held(), *held(), *held(), *held(), *held(), *passes())
    assert _run(turn, checked) == {"saved": "yes", "entry": "M3"}
    entries = turn.page()["entries"]
    assert [one["label"] for one in entries] == ["M1", "M2", "M3"] and entries[1]["objections"]["open"] is True and "objections" not in entries[2]
    assert len([one for one in checked.given if not one["rounds"]]) == 6
    after = told(turn)
    assert "The independent reading left these points open" in after and FAULT["wrong"] in after
    assert "Leave everything else word for word as it was." in after
    for reading in (4, 5, 6):
        assert FIRST not in given(checked, reading), "read three times already, its words are not given again"
        assert "read as often as NM reads anything" in given(checked, reading) and ENDED in given(checked, reading)
    assert "This is reading 2 of at most 3" in given(checked, 5) and "This is reading 3 of at most 3" in given(checked, 6)


@pytest.mark.parametrize("before, again", [(0, [True, True, False]), (1, [True, False, False])])
def test_c5_the_look_at_the_whole_counts_as_a_reading_of_each_part(before, again):
    """A part read once is there for two readings of the last part, one read twice for one."""
    turn = Turn(in_order(*[part(FIRST + " Yes." * n) for n in range(before + 1)], last(), last(SECOND + " Now."), last(SECOND + " At once.")), words=SAID)
    checked = reader(*[one for _ in range(before) for one in held()], *passes(), *held(), *held(), *passes())
    assert _run(turn, checked)["entry"] == "M3"
    assert [f"[M2]:\n{FIRST}" in given(checked, before + 1 + n) for n in (1, 2, 3)] == again


def test_c4_what_the_whole_shows_to_be_wrong_in_a_part_is_put_right_in_the_last_and_the_part_stays_as_it_was():
    wrong = {"weight": "must fix", "about": "The first part [M2]", "wrong": "Its date and this part's date cannot both be right [M1]."}
    puts_right = SECOND + " I said earlier that fifteen days were given; it was ten [M1]."
    turn = Turn(in_order(part(), last(), last(puts_right)), words=SAID)
    assert _run(turn, reader(*passes(), *held(wrong), *passes()))["entry"] == "M3"
    assert wrong["wrong"] in told(turn) and "they have been shown only [M2]" in told(turn)
    assert [words for _, _, words in said(turn)][1:] == [f"{FIRST}\n\n**Still to come:** {RENT}.", puts_right]


def test_c6_a_message_that_comes_while_a_part_is_read_is_read_first():
    def writes(call):
        turn.write("The notice gave him ten days.")
        return decision("full")
    turn, checked = Turn(in_order(part(), part("Ten days were enough [M2]."), last()), words=SAID), Scripted(None, identity="stand-in-review")
    checked._script = lambda call, left=iter([SEARCH, OPEN, writes, *passes(2)]): (one(call) if callable(one := next(left)) else one)
    assert _run(turn, checked)["entry"] == "M4"
    assert [label for label, _, _ in said(turn)] == ["M1", "M2", "M3", "M4"] and said(turn)[1][1] == "message" and FIRST not in json.dumps(said(turn))
    assert "The notice gave him ten days." in told(turn, 1)


@pytest.mark.parametrize("writes", [False, True])
def test_c7_a_crash_just_after_a_part_went_out_shows_it_once_and_pays_for_no_second_reading(writes):
    """With a message that comes while NM's program is down, too: the part is on the page, and is not taken for one that was not shown."""
    turn, checked = Turn(in_order(shows(), part(), last()), words=SAID), reader(*passes(2))
    issues, broken = turn.store.issue_checked, []

    def breaks(**fields):
        answer = issues(**fields)
        if not broken:
            broken.append(1)
            raise Failure("store.write_failed")
        return answer
    turn.store.issue_checked = breaks
    with pytest.raises(Failure):
        _run(turn, checked)
    assert [label for label, _, _ in said(turn)] == ["M1", "M2", "M3"]
    if writes:
        turn.write("He has since paid Rs. 18,000 more.")
    turn.crashed()
    assert _run(turn, checked)["entry"] == ("M5" if writes else "M4")
    assert len(turn.model.given) == 3 and len([one for one in checked.given if not one["rounds"]]) == 2
    assert "The advocate now has this part, as [M3]." in told(turn) and ("He has since paid" in told(turn)) == writes
    assert f"[M3]:\n{FIRST}" in given(checked, 2)


def test_c7_a_run_that_begins_again_later_tells_the_lead_the_same_and_reads_nothing_twice():
    turn = Turn(in_order(shows(), part(), Failure("gateway.provider_refused"), part("The rent is counted from April [M1].", "the costs", name=RENT),
                         last("Ask for costs too [M1].", name="the costs")), words=SAID)
    checked = reader(*passes(3))
    with pytest.raises(Failure):
        _run(turn, checked)
    first = turn.model.given[-1]["rounds"]
    _paused(turn, Failure("gateway.provider_refused"))
    turn.store.continue_(account=turn.account, matter=turn.matter, request=identifiers.new("request"))
    turn.claim()
    assert _run(turn, checked)["entry"] == "M5"
    assert turn.model.given[3]["rounds"] == first, "the same rounds, with the same answers and notes"
    assert len([one for one in checked.given if not one["rounds"]]) == 3
    assert [f"[{one}]:\n" in given(checked, 3) for one in ("M3", "M4")] == [True, True]


def test_c8_one_issue_only_is_one_reply_with_one_reading():
    turn, checked = Turn(in_order(shows(), last()), words=SAID), reader(*passes())
    assert _run(turn, checked)["entry"] == "M3" and len([one for one in checked.given if not one["rounds"]]) == 1
    assert "part of the work" not in given(checked, 1) and "Still to come" not in said(turn)[-1][2]


def test_what_ends_work_shown_in_parts_is_read_whatever_the_lead_calls_it():
    """An answer with no law in it goes unread where nothing legal was done. After a part of the work it is the end of that work."""
    turn, checked = Turn(in_order(part(), full("That is all. Good luck tomorrow!", kind="not legal")), words=SAID), reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M3" and len([one for one in checked.given if not one["rounds"]]) == 2


def test_c10_the_store_shows_no_part_with_points_open_that_was_not_held_twice_itself(monkeypatch):
    """The readings that held an earlier part do not count for a later one, whoever asks."""
    import nm.engine.review as reading

    def gives_up_early(call):
        monkeypatch.setattr(reading, "READINGS", 1)
        return last()
    turn, checked = Turn(None, words=SAID), reader(*held(), *held(), *held(), *held())
    turn.model._script = lambda call, left=iter([part(), part(FIRST + " Yes."), part(FIRST + " Yes. Yes."), gives_up_early]): (
        one(call) if callable(one := next(left)) else one)
    with pytest.raises(Failure) as refused:
        _run(turn, checked)
    assert refused.value.kind == "ReviewMissing" and [label for label, _, _ in said(turn)] == ["M1", "M2"]


def test_a_part_settles_nothing_and_the_last_settles_the_work_once():
    finished, seen = [], []
    from nm.checks import Checks
    from nm.engine import Engine
    from nm.turn_runner import GoOn

    def looks(call):
        seen.append(_unit(turn))
        return last()
    turn, checked = Turn(None, words=SAID), reader(*passes(2))
    turn.model._script = lambda call, left=iter([part(), looks]): (one(call) if callable(one := next(left)) else one)
    engine = Engine(turn.store, turn.model, turn.library, Checks(turn.store), GoOn(turn.store), reviewer=checked,
                    finish_work=lambda account, which, entry: finished.append(entry))
    assert engine.run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)["entry"] == "M3"
    assert finished == ["M3"] and seen == [(turn.turn, None)] and _unit(turn) == (turn.turn, "M3")


def test_a_later_part_settles_again_what_it_says_of_earlier_work_and_adds_to_the_rest():
    """The comparison with NM's earlier advice (FR-81): the first part's findings are not lost, nor kept where the later part says otherwise."""
    turn, checked = Turn(in_order(hand_in("The rent was Rs. 18,000 [M1].", kind="specific request")), words="What was the rent?"), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2"

    def compares(*points):
        return [{"entry": "M2", "state": state, "topic": topic, "reason": f"{topic}, looked at again [M3].", "action": "None.", "priority": 1} for topic, state in points]
    turn.turn = turn.write("It was Rs. 16,000. Work the whole matter.")["turn"]
    turn.claim()
    one = json.loads(part(FIRST.replace("M1", "M3")))
    one["projection"]["comparison"] = compares(("the rent", "unchanged"), ("the notice", "changed"))
    two = json.loads(last(SECOND.replace("M1", "M3")))
    two["projection"]["comparison"] = compares(("the rent", "changed"))
    turn.model._script = in_order(json.dumps(one), json.dumps(two))
    turn.model.given.clear()
    checked._script = in_order(*passes(2))
    assert _run(turn, checked)["entry"] == "M5"
    standing = turn.store.standing_status(account=turn.account, matter=turn.matter)["standing"]
    assert sorted((point["topic"], point["state"]) for point in standing["points"]) == [("the notice", "changed"), ("the rent", "changed")]


def test_a_draft_can_be_a_part_and_says_what_is_to_come_among_its_private_notes():
    from tests.test_s21_drafts import proposed
    draft = json.loads(proposed("## Demand notice\nReceipt date: [TO CONFIRM]"))
    turn = Turn(in_order(json.dumps(draft | {"still_to_come": coming(RENT)}), last()), words=SAID)
    checked = reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M3"
    instrument = draft["projection"]["draft"]["instrument"]
    shown = said(turn)[1][2]
    assert instrument in shown and "Still to come" in shown and "Still to come" not in instrument and turn.page()["entries"][1]["draft"]


# --------------------------------------------------------------------------------------- CR-12, the account of each issue ---


def note(words, *sources, entry=None, issue=ENDED, kind="what shows it", rests_on=(), **more):
    return {"entry": entry, "issue": issue, "kind": kind, "words": words, "stands": None, "sources": list(sources), "rests_on": list(rests_on) or None,
            "dropped": None} | more


def keeps(*entries):
    return asks(("keep_account", {"entries": list(entries)}))


THREE = (note("Fifteen days' notice had to be given.", "M1", kind="what must be proved"), note("The notice gave him fifteen days.", "M1"),
         note("So the notice was long enough.", rests_on=[1, 2], stands="Shown so far; it helps us."))


def account(turn, account_=None):
    return turn.store.account_of_issues(account=account_ or turn.account, turn=turn.turn)


def follow(turn, words, *script):
    """The advocate's next message, and what the lead then does."""
    turn.turn = turn.write(words)["turn"]
    turn.claim()
    turn.model.given.clear()
    turn.model._script = in_order(*script)


def view(turn):
    return "\n\n".join(turn.model.given[0]["material"])


def test_d1_d3_what_is_kept_comes_back_with_the_next_message_as_a_guide_and_only_to_the_lead():
    turn, checked = Turn(in_order(keeps(*THREE), full()), words=SAID), reader(*passes(2))
    assert _run(turn, checked)["entry"] == "M2" and "Kept as entries 1, 2 and 3." in told(turn)
    assert "Your own account of the issues" not in view(turn), "there was none when this turn began"
    assert "Noting where each issue stands" in turn.page()["progress"]
    follow(turn, "He now says that it never came.", full("It has to be proved that it came [M3]."))
    checked._script = in_order(*passes())
    assert _run(turn, checked)["entry"] == "M4"
    assert (f"The next new entry is entry 4.\n\n{ENDED}\nEntry 1, what must be proved: Fifteen days' notice had to be given.\nIt rests on [M1].\n"
            "Entry 2, what shows it: The notice gave him fifteen days.\nIt rests on [M1].\nEntry 3, what shows it: So the notice was long enough.\n"
            "It stands so: Shown so far; it helps us.\nIt rests on entry 1, entry 2.") in view(turn)
    assert "is no evidence: work out whatever matters from the messages, the papers and the law again" in view(turn)
    for call in checked.given:
        assert "long enough" not in json.dumps(call), "the independent reader is not given what NM tells itself"


def test_d2_a_correction_names_all_that_rests_on_it():
    turn = Turn(in_order(keeps(*THREE, note("He had to leave by then.", rests_on=[3])), keeps(note("The notice gave him ten days.", "M1", entry=2)),
                         keeps(note("So the notice was too short.", entry=3, rests_on=[1, 2])), full()), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    answers = [answer["words"] for one in turn.model.given[-1]["rounds"] for answer in one["answers"]]
    assert answers[1] == ("Kept as entry 2.\nLook at entry 3 again: entry 2 has been corrected since.\n"
                          "Look at entry 4 again: entry 3, on which it rests, needs another look.")
    assert answers[2] == "Kept as entry 3.\nLook at entry 4 again: entry 3 has been corrected since."


@pytest.fixture
def kept_by(tmp_path):
    """The store itself, with a matter whose lead has kept an account: its rows can be looked at."""
    key = Key.new()
    with closing(Positions.make(tmp_path / "independent.db", Key.new())) as positions, closing(standin_store.make(key=key, positions=positions)) as itself:
        store, owner = matter_store.asked_by_card(itself), identifiers.new("user")
        sent = store.send(account=owner, matter="new", words=SAID, expected_revision=0, request=identifiers.new("request"))
        hold = store.claim(account=owner, turn=sent["turn"], worker=identifiers.new("job"), seconds=120)["hold"]

        def keep(place, *entries):
            return store.keep_account(account=owner, turn=sent["turn"], hold=hold, step=identifiers.step_name(sent["turn"], "library", 1, place),
                                      expected_revision=1, entries=[{name: value for name, value in one.items() if value is not None} for one in entries])

        def rows():
            with itself._database.reading() as db:
                return [(row["number"], row["version"], row["item"]) for row in db.execute("SELECT * FROM issue_account ORDER BY number,version")]
        yield SimpleNamespace(itself=itself, store=store, key=key, owner=owner, matter=sent["matter"], turn=sent["turn"], hold=hold, keep=keep, rows=rows)


def test_d2_a_corrected_entry_keeps_its_earlier_version(kept_by):
    assert kept_by.keep(1, *THREE)["kept"] == [1, 2, 3]
    assert kept_by.keep(2, note("The notice gave him ten days.", "M1", entry=2))["look_again"] == [{"entry": 3, "why": ["entry 2 has been corrected since"]}]
    assert [(number, version) for number, version, _ in kept_by.rows()] == [(1, 1), (2, 1), (2, 2), (3, 1)]
    words = [json.loads(kept_by.itself._unlock(item, kept_by.matter, "issue", number, version))["words"] for number, version, item in kept_by.rows() if number == 2]
    assert words == ["The notice gave him fifteen days.", "The notice gave him ten days."]
    assert all(b"notice" not in bytes(item) for _, _, item in kept_by.rows()), "it is locked, as the matter is"


def test_nothing_is_shown_or_kept_for_a_turn_that_another_worker_has_or_while_input_is_missing_after_recovery(kept_by, monkeypatch):
    now = dict(account=kept_by.owner, turn=kept_by.turn, step=f"{kept_by.turn}/library/1/9", expected_revision=1)
    assert kept_by.store.keep_account(**now, hold=kept_by.hold + 1, entries=[{"issue": ENDED, "kind": "a gap", "words": "The date.", "sources": []}]) == {"saved": "no"}
    monkeypatch.setattr(kept_by.itself, "_missing_revision", lambda db, matter: True)
    with pytest.raises(Failure) as refused:
        kept_by.store.show_understanding(**now, hold=kept_by.hold, words=UNDERSTOOD, instructions=["a" * 64], models=["stand-in"])
    assert refused.value.kind == "MissingRevision" and not kept_by.rows()


def test_d7_it_goes_with_its_matter(kept_by):
    kept_by.keep(1, *THREE)
    assert kept_by.store.delete_confirm(**_prepare(kept_by.store, kept_by.key, kept_by.owner, kept_by.matter))["phase"] == "accepted" and not kept_by.rows()


def test_what_cannot_be_kept_as_it_was_given_is_told_and_nothing_is_refused_for_its_form():
    turn = Turn(in_order(keeps(note("He paid part of it.", "M1", "D7.1", "the receipt", rests_on=[9, 1]), note(" ", "M1"), note("Rent is due.", entry=5)),
                         keeps(note("He  paid part of it.", "M1"), note("He paid part of it.", entry=1, dropped=True)), full()), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    one, two = [answer["words"] for answer in (turn.model.given[-1]["rounds"][n]["answers"][0] for n in (0, 1))]
    assert one.splitlines() == ["Kept as entries 1 and 2.", "One entry had no words, so it was not kept.",
                                "There is no entry 5, so what you gave for it is entry 2.",
                                "D7.1 stands for nothing in this matter, so entry 1 does not name it.",
                                "the receipt stands for nothing in this matter, so entry 1 does not name it.",
                                "There is no entry 9, so entry 1 does not rest on it."]
    assert two == "Kept as entry 1.", "what was said again is not kept twice, and a point that no longer stands is history"
    follow(turn, "And now?", full())
    assert _run(turn, reader(*passes()))["entry"] == "M4"
    assert "Entry 2, what shows it: Rent is due.\nIt rests on nothing named yet." in view(turn) and "He paid part of it." not in view(turn)
    assert "The next new entry is entry 3." in view(turn)


def test_d4_an_entry_whose_question_was_answered_or_whose_count_is_out_of_date_is_marked():
    days = dict(source="M1", text="fifteen days")
    count = asks(("calculate_window", dict(trigger=dict(source="M1", text="20 November 2026", date="2026-11-20"), last=days | {"number": 15, "unit": "day"}, rule=days,
                                           include_trigger="no", excluded=[], shift="no", closed=[])))
    turn = Turn(in_order(shows(UNDERSTOOD, WHEN), count, keeps(note("Asked when it came.", "M3", kind="a question"), note("He had until 5 December.", "C1"),
                                                               note("The notice gave him fifteen days.", "M1")), full()),
                words=SAID + " On 20 November 2026 she gave him fifteen days to leave.")
    assert _run(turn, reader(*passes()))["entry"] == "M4"
    assert "Kept as entries 1, 2 and 3." in told(turn) and "again" not in told(turn).split("Kept as entries")[1].split("\n\n")[0]
    sent = turn.store.send(account=turn.account, matter=turn.matter, words="It came on 24 November 2026.", expected_revision=1, answers="M3",
                           request=identifiers.new("request"))
    turn.turn = sent["turn"]
    turn.claim()
    marked = {one["entry"]: one.get("look_again") for one in account(turn)["entries"]}
    assert marked == {1: ["[M3] has been answered since, in [M5]"], 2: ["[C1] is no longer current"], 3: None}
    turn.model.given.clear()
    turn.model._script = in_order(full())
    assert _run(turn, reader(*passes()))["entry"] == "M6"
    assert "It rests on [M3] (NM's own words, no evidence).\nLook at it again: [M3] has been answered since, in [M5]." in view(turn)


def test_d4_an_entry_that_rests_on_law_of_an_earlier_edition_is_marked():
    turn = Turn(in_order(SEARCH, keeps(note("Notice must be in writing.", "P1", kind="law")), full()), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    turn.turn = turn.write("Go on.")["turn"]
    edition = turn.store.resolve(account=turn.account, matter=turn.matter, label="P1")["library"]
    same, later = (turn.store.account_of_issues(account=turn.account, turn=turn.turn, library=one)["entries"][0] for one in (edition, "another edition"))
    assert "look_again" not in same and later["look_again"] == ["[P1] is from an earlier edition of the library"]


def test_d5_a_turn_that_keeps_none_goes_as_it_did():
    turn = Turn(in_order(full()), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    follow(turn, "And now?", full())
    assert _run(turn, reader(*passes()))["entry"] == "M4" and "account of the issues" not in view(turn)


@pytest.mark.parametrize("after", ["the entries", "the step"])
def test_d6_a_crash_keeps_them_once(after):
    turn = Turn(in_order(keeps(*THREE), full()), words=SAID)
    saves, broken = turn.store.save_step, []

    def breaks(**given):
        if given["step"].endswith("/library/1/1") and given["state"] == "done" and not broken:
            broken.append(1)
            if after == "the step":
                saves(**given)
            raise Failure("store.write_failed")
        return saves(**given)
    turn.store.save_step = breaks
    with pytest.raises(Failure):
        _run(turn, reader())
    turn.crashed()
    assert _run(turn, reader(*passes()))["entry"] == "M2" and "Kept as entries 1, 2 and 3." in told(turn)
    follow(turn, "And now?", full())
    assert [one["entry"] for one in account(turn)["entries"]] == [1, 2, 3]


def test_d7_another_account_cannot_read_or_write_it():
    turn = Turn(in_order(keeps(*THREE), full()), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    stranger = identifiers.new("user")
    with pytest.raises(Failure) as refused:
        account(turn, stranger)
    assert refused.value.code == "access.not_yours"
    with pytest.raises(Failure) as refused:
        turn.store.keep_account(account=stranger, turn=turn.turn, hold=turn.hold, step=identifiers.step_name(turn.turn, "library", 9, 1),
                                expected_revision=1, entries=[note("Mine now.", "M1")])
    assert refused.value.code == "access.not_yours"


def test_d8_the_board_is_as_it_was():
    boards = []
    for script in ((full(),), (keeps(*THREE), full())):
        turn = Turn(in_order(*script), words=SAID)
        assert _run(turn, reader(*passes()))["entry"] == "M2"
        boards.append({name: value for name, value in _board(turn).items() if name != "revision"})
    assert json.dumps(boards[0], default=str, sort_keys=True) == json.dumps(boards[1], default=str, sort_keys=True)


def test_an_issue_that_the_board_has_is_named_as_the_board_names_it():
    turn = Turn(in_order(keeps(*THREE, note("He owes three months.", "M1", issue="something else")), full(projection={"issues": [issue(ENDED)]})), words=SAID)
    assert _run(turn, reader(*passes()))["entry"] == "M2"
    follow(turn, "And now?", keeps(note("He was given time.", "M1", issue="X1")), full())
    assert [one["issue"] for one in account(turn)["entries"]] == [f"[X1] {ENDED}"] * 3 + ["something else"]
    assert _run(turn, reader(*passes()))["entry"] == "M4"
    follow(turn, "And then?", full())
    assert [one["issue"] for one in account(turn)["entries"]][-1] == f"[X1] {ENDED}"
