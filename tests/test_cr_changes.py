"""The change requests CR-01 to CR-05 (docs/01_requirements.md, Appendix C), in the scratch copy, with scripted models."""
import json

import pytest

from nm.shared import identifiers
from nm.shared.failures import Failure
from standins.gateway import Scripted, asks, compared, hand_in, in_order
from tests.engine.test_lead import Turn, read
from tests.test_s11_review import FAULT, OPEN, SEARCH, _board, _paused, _run, decision

NOTE = 'Of course. You could write:\n\n"Dear Meera, thank you for standing in at both hearings last week. I owe you one."'


def reader(*answers):
    return Scripted(in_order(*answers), identity="stand-in-review")


def follow(turn, words):
    """The advocate's next message in the same matter, its turn claimed."""
    turn.turn = turn.write(words)["turn"]
    turn.claim()
    return turn


# --------------------------------------------------------------------------------------------------------------- what NM tells the lead ---


def test_every_note_of_nms_own_says_so_and_what_the_advocate_wrote_does_not():
    """Real run of 23 December 2026: the lead took such a note for a message, and wrote the advocate an answer to it."""
    turn = Turn(in_order(asks(("read_exactly", {"label": "P9"})), "not a reply", hand_in('The Act says "nothing of the kind" [M1].', kind="specific request"),
                         hand_in("It is in time [M1].", kind="specific request"), hand_in("It is still in time [M1].", kind="specific request")))
    checked = reader(decision("full", "hold", objections=[FAULT]), decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2"
    notes = [one for call in turn.model.given[-1]["rounds"] for one in call["then"]]
    assert [any(said in note for note in notes) for said in ("could not be used", "Please hand it in again", "These words are not in M1", FAULT["wrong"])] == [True] * 4
    assert all(note.startswith("A note from NM, not from the advocate. ") for note in notes)
    assert not any("A note from NM" in one for one in turn.model.given[0]["material"])


def test_what_cannot_wait_stands_before_the_answer_and_is_checked_and_read_with_it():
    """FR-86, measured on 23 December 2026: told in words to open with it, the lead mostly answered a small question first all the same."""
    def handed(first, reply):
        return json.dumps({"cannot_wait": first, "reply": reply, "form": "short answer", "name": None, "kind": "specific request"})

    turn = Turn(in_order(handed('The order says "by tonight" [M1].', "The costs are 2,000 credits [M1]."),
                         handed("The statement is due tomorrow [M1].", "The costs are 2,000 credits [M1]."), handed(None, "It was the junior court [M1].")),
                words="The order gives costs of 2,000 credits, and wants the statement tomorrow. How much are the costs?")
    checked = reader(decision("neutral"), decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 2, "what is wrong in it goes back to the lead as in any reply"
    assert turn.reply() == "The statement is due tomorrow [M1].\n\nThe costs are 2,000 credits [M1]."
    assert turn.reply() in _first_look(checked.given[0])
    _run(follow(turn, "Which court made it?"), checked)
    assert turn.reply() == "It was the junior court [M1]."


# ------------------------------------------------------------------------------------------------- CR-01 and CR-02, what a message is ---


def test_cr02_a_message_that_is_not_about_law_or_a_matter_is_answered_at_once_and_unread_by_the_reader():
    turn = Turn(in_order(hand_in("Good morning! What can I do for you today?", kind="not legal")), words="Good morning! How are you?")
    none = reader()
    assert _run(turn, none) == {"saved": "yes", "entry": "M2"}
    assert len(turn.model.given) == 1 and none.given == []
    page = turn.page()
    assert page["turn"] == "done" and page["entries"][-1]["words"].startswith("Good morning!")
    board = _board(turn)
    assert board["work"] == [] and board["issues"] == [] and board["questions"] == []


def test_cr02_the_quotation_marks_of_a_note_it_words_quote_no_source():
    turn = Turn(in_order(hand_in(NOTE, kind="not legal")), words="Could you help me word a thank-you note to a colleague?")
    assert _run(turn, reader())["entry"] == "M2" and len(turn.model.given) == 1
    assert turn.reply() == NOTE


WORDS = "Dear Meera, thank you for standing in at both hearings last week."
DRAFT = {"document": "Short thank-you note", "audience": "A colleague", "instrument": WORDS, "blanks": "None.", "conflicts": "None.",
         "omissions": None, "sworn_conflicts": [], "previous": None, "changes": None, "checks": None}


def _handed(reply, form, **projection):
    return json.dumps({"kind": "not legal", "reply": reply, "form": form, "projection": projection or None})


@pytest.mark.parametrize("form", ["short answer", "full advice", "draft", "question"])
@pytest.mark.parametrize("projection", [{}, {"draft": DRAFT}, {"title": "A note", "outward": {"mode": "same", "words": WORDS}, "draft": DRAFT}])
def test_cr02_a_natural_answer_is_shown_whatever_form_it_is_handed_in_with(form, projection):
    """Real run of 23 December 2026: Luna judged the message right, and handed its note in with a legal draft's form filled in around it."""
    turn, none = Turn(in_order(_handed("Here it is.", form, **projection)), words="Could you help me word a note?"), reader()
    assert _run(turn, none)["entry"] == "M2" and none.given == [] and len(turn.model.given) == 1
    assert turn.reply() == ("Here it is." if not projection else f"Here it is.\n\n{WORDS}")
    assert _board(turn)["work"] == []


@pytest.mark.parametrize("part", [{"next": "File the suit."}, {"stage": "Before suit."}, {"missing": "The notice."}, {"urgent": "Reply today."}])
def test_cr02_an_answer_that_puts_something_on_the_board_is_read_independently(part):
    turn, checked = Turn(in_order(_handed("Noted.", "short answer", **part))), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(checked.given) == 1


def _standing_matter():
    """A matter with one reviewed reply: its board, its name and its download are current."""
    advice = json.dumps({"reply": "Yes. The suit is in time on what you say [M1].", "form": "short answer", "name": "Kondapur tenancy",
                         "kind": "specific request", "projection": {
                             "issues": [{"label": None, "name": "Whether the suit is in time", "state": "current", "priority": 1,
                                         "standing": "In time on the advocate's account [M1].", "last_days": []}],
                             "next": "File the suit [M1]."}})
    turn = Turn(in_order(advice, hand_in("You're welcome. Have a good evening!", kind="not legal"),
                         hand_in("Which paper do you mean?", form="question", kind="nothing asked yet")))
    checked = reader(decision("neutral"), decision("neutral"), decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2"
    return turn, checked


def test_cr02_thanks_in_a_matter_leaves_its_board_its_name_and_its_downloads_as_they_were():
    turn, checked = _standing_matter()
    scope = dict(account=turn.account, matter=turn.matter)
    before, name, copy = _board(turn), turn.page()["name"], turn.store.export_source(**scope, entry="M2")
    assert before["issues"][0]["earlier"] is False and before["work"] == [{"number": 2, "form": "short answer", "earlier": False}]
    assert name == "Kondapur tenancy"
    assert _run(follow(turn, "Thanks, that helps. Have a good evening!"), checked) == {"saved": "yes", "entry": "M4"}
    assert len(checked.given) == 1
    assert (_board(turn), turn.page()["name"], turn.store.export_source(**scope, entry="M2")) == (before, name, copy)
    # A message about the matter does ask for earlier work to be looked at again, as it always did.
    follow(turn, "One more paper has turned up.")
    assert _board(turn)["work"][0]["earlier"] is True and turn.page()["name"] != name
    with pytest.raises(Failure):
        turn.store.export_source(**scope, entry="M2")


def test_cr02_the_matters_request_is_the_first_message_about_it():
    turn = Turn(in_order(hand_in("Hello! What can I do for you?", kind="not legal"), hand_in("It is in time [M3].", kind="specific request")),
                words="Hello")
    checked = reader(decision("neutral"))
    _run(turn, checked)
    assert _board(turn)["intent"] == {"number": 1, "words": "Hello"}
    _run(follow(turn, "Is a suit filed today in time?"), checked)
    assert _board(turn)["intent"] == {"number": 3, "words": "Is a suit filed today in time?"}


@pytest.mark.parametrize("handed", [
    hand_in("The suit is in time [M1].", kind="not legal"),
    json.dumps({"reply": "Noted.", "form": "short answer", "kind": "not legal", "projection": {"next": "File the suit [M1]."}}),
    hand_in("Yes, the suit is in time.", kind="specific request"),
    hand_in("Yes, the suit is in time."),
])
def test_cr02_what_rests_on_the_matter_or_changes_it_is_read_independently_whatever_the_lead_calls_it(handed):
    turn, checked = Turn(in_order(handed)), reader(decision("neutral"))
    if '"projection"' in handed:
        handed = json.loads(handed)
        handed["reply"] = "Noted [M1]."
        turn, checked = Turn(in_order(json.dumps(handed))), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(checked.given) == 1


def test_cr02_an_answer_that_followed_research_is_read_independently():
    turn, checked = Turn(in_order(SEARCH, hand_in("You are welcome.", kind="not legal"))), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(checked.given) == 1


def test_cr02_even_a_plain_answer_never_asks_for_a_password():
    turn = Turn(in_order(hand_in("Please send your password and I will look.", kind="not legal"),
                         hand_in("I never need your password.", kind="not legal")), words="My email is stuck. Can you help?")
    assert _run(turn, reader())["entry"] == "M2" and len(turn.model.given) == 2
    assert turn.reply() == "I never need your password."


def test_cr02_the_store_keeps_no_unread_answer_that_cites_a_source_names_the_matter_or_followed_research():
    turn = Turn(in_order(SEARCH, "not a reply", "nor this"))
    common = dict(account=turn.account, turn=turn.turn, hold=turn.hold, expected_revision=1, form="conversation", instructions=["a" * 64],
                  models=["stand-in"])
    for extra in ({"words": "It is in time [M1]."}, {"words": "Hello.", "name": "A name"}):
        with pytest.raises(Failure) as refused:
            turn.store.save_reply(**common | extra, request=identifiers.new("request"))
        assert refused.value.kind == "ReviewMissing"
    with pytest.raises(Failure):
        _run(turn, reader())
    with pytest.raises(Failure) as refused:
        turn.store.save_reply(**common, words="Hello.", request=identifiers.new("request"))
    assert refused.value.kind == "ReviewMissing"


def test_cr01_a_message_that_comes_while_the_plain_answer_is_written_is_read_before_anything_is_shown():
    turn = None

    def lead(call):
        if len(turn.model.given) == 1:
            turn.write("Also, is a suit filed today in time?")
            return hand_in("Hello!", kind="not legal")
        assert "Also, is a suit filed today in time?" in read(call)
        return hand_in("Hello! And yes, the suit is in time.", kind="specific request")
    turn = Turn(lead, words="Hello")
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M3" and len(checked.given) == 1
    assert turn.reply() == "Hello! And yes, the suit is in time."


def test_cr03_a_question_marked_the_same_for_sending_is_asked_at_once_and_its_last_day_reaches_the_board():
    """Real run of 23 December 2026: a question that marked its outward copy as the same as the reply was refused, though the mark asks for
    nothing, and it came back without the last day."""
    asked = json.dumps({"kind": "nothing asked yet", "form": "question", "name": None,
                        "reply": "It came on 10 December 2026 and gives fifteen days [M1]: 25 December. What would you like me to do?",
                        "projection": {"outward": {"mode": "same", "rendered": "The same words."}, "last_days": [
                            {"day": "2026-12-25", "start": {"text": "10 December 2026", "source": "M1", "date": "2026-12-10"},
                             "period": {"text": "fifteen days", "source": "M1", "number": 15, "unit": "day"}, "purpose": "Answer the notice"}]}})
    turn, checked = Turn(in_order(asked), words="The notice came on 10 December 2026 and gives us fifteen days."), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 1
    assert [one["day"] for one in _board(turn)["last_days"]] == ["2026-12-25"]


@pytest.mark.parametrize("day, sent_back", [("2026-12-25", False), ("25 December 2026", True), ("Friday, 25th December 2026", True), ("25.12.2026", True)])
def test_a_last_day_is_given_in_one_way_and_its_field_says_which(day, sent_back):
    """Real runs of 23 December 2026: 7 of 22 last days were given in words, and each was sent back for that alone, since the model was never told the one
    way. Code then read any common way. With CR-40 (the owner, 25 December 2026) it reads none: the field itself says the way and holds the model to it, and
    another one goes back with the form."""
    last = {"day": day, "start": {"text": "10 December 2026", "source": "M1", "date": "2026-12-10"},
            "period": {"text": "fifteen days", "source": "M1", "number": 15, "unit": "day"}, "purpose": "Answer the notice"}
    entry = {"kind": "last day", "words": "Answer the notice by 25 December 2026", "quote": {"text": "fifteen days", "source": "M1"}}
    def reply(given):
        return json.dumps({"kind": "specific request", "form": "short answer", "name": None, "reply": "The last day is 25 December 2026 [M1].",
                           "projection": {"last_days": [given]}})
    right = last | {"day": "2026-12-25"}
    script = [asks(("put_on_board", entry | {"last_day": last})), *([asks(("put_on_board", entry | {"last_day": right})), reply(last)] if sent_back else []), reply(right)]
    turn = Turn(in_order(*script), words="The notice came on 10 December 2026 and gives us fifteen days. By when must we answer?")
    assert _run(turn, reader(decision("neutral")))["entry"] == "M2" and len(turn.model.given) == (4 if sent_back else 2)
    assert [one["day"] for one in _board(turn)["last_days"] + _board(turn)["in_steps"]] == ["2026-12-25"] * 2
    if sent_back:
        assert all("a date written YYYY-MM-DD" in json.dumps(turn.model.given[number]["rounds"][-1], ensure_ascii=False) for number in (1, 3))
    schema = json.dumps(turn.model.given[0]["answer_shape"] if "answer_shape" in turn.model.given[0] else turn.model.given[0], ensure_ascii=False, default=str)
    assert "the last day, written YYYY-MM-DD" in schema and "^[0-9]{4}-[0-9]{2}-[0-9]{2}$" in schema


@pytest.mark.parametrize("form,outward", [("question", None), ("question", {"mode": "held"}), ("question", {"mode": "same"}),
                                          ("short answer", {"mode": "held"}), ("short answer", {"mode": "same"}),
                                          ("short answer", {"mode": "separate", "words": "A copy for the client."})])
def test_an_answer_that_still_fails_a_check_is_shown_whole_with_what_is_wrong_below_it(form, outward):
    """Real run of 23 December 2026: twelve minutes of sound advice ended in a pause, because the lead had said that no copy was to go out.

    CR-06 (C3, the owner, 23 December 2026): the point used to be taken out and every copy held. The answer is whole now, the advocate reads what is
    wrong below it, and only a copy that has the fault itself is held."""
    words = 'The suit is in time [M1]. The Act says "nothing of the kind" [M1].'
    again = json.dumps({"kind": "full work", "form": form, "name": None, "projection": outward and {"outward": outward}, "reply": words})
    turn, checked = Turn(in_order(again, again, again)), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 3
    entry = turn.page()["entries"][-1]
    assert entry["words"] == words
    assert entry["objections"]["checks"] == [{"about": '"nothing of the kind"', "wrong": "These words are given as a quotation from the advocate's message. "
                                              "They are not written there, nor in anything else that NM was given or has read."}]
    if form == "short answer":
        beside = next(one for one in checked.given[0]["material"] if one.startswith("Proposed checked matter board"))
        assert json.loads(beside.split(":\n", 1)[1])["outward"]["mode"] == ("separate" if outward["mode"] == "separate" else "held")


@pytest.mark.parametrize("copy, mode", [('The Act says "nothing of the kind" [M1].', "held"), ("A copy for the client.", "separate")])
def test_a_copy_for_others_that_still_has_a_certain_fault_is_held_and_the_reply_is_shown(copy, mode):
    """CR-06: before, a copy that still failed at the last correction paused the whole work."""
    again = json.dumps({"kind": "full work", "form": "short answer", "name": None, "projection": {"outward": {"mode": "separate", "words": copy}},
                        "reply": "The suit is in time [M1]."})
    turn, checked = Turn(in_order(again, again, again)), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and turn.reply() == "The suit is in time [M1]."
    assert len(turn.model.given) == (3 if mode == "held" else 1)
    beside = next(one for one in checked.given[0]["material"] if one.startswith("Proposed checked matter board"))
    assert json.loads(beside.split(":\n", 1)[1])["outward"]["mode"] == mode


# ---------------------------------------------------------------------------------------------------- CR-04, NM's own earlier words ---


def _then(call):
    return "\n".join(words for one in call["rounds"] for words in one["then"])


def _first_look(call):
    return "\n".join(call["material"])


UNSAID = {"weight": "must fix", "about": "The day of delivery", "wrong": "The earlier reply had 14 December. Say that it was wrong, and why."}


def _advised_wrongly(*later):
    """A matter in which NM's earlier reply, and its board, give a day the advocate's message does not."""
    wrong = json.dumps({"reply": "It was delivered on 14 December [M1].", "form": "short answer", "name": None, "kind": "specific request",
                        "projection": {"issues": [{"label": None, "name": "Whether payment came in time", "state": "current", "priority": 1,
                                                   "standing": "Time runs from 14 December [M1].", "last_days": []}],
                                       "urgent": "Payment is due by 29 December [M1]."}})
    return Turn(in_order(wrong, *later), words="The notice was delivered on 9 December.")


def test_cr04_the_reader_judges_first_without_what_nm_said_and_then_compares():
    turn = _advised_wrongly(hand_in("The last day is 24 December, counted from 9 December [M1]. My earlier reply had 14 December, which was wrong.",
                                    kind="specific request"))
    checked = reader(decision("neutral"), SEARCH, OPEN, decision("full"),
                     compared(decision("full", findings="It says what the earlier reply had wrong, and why.")))
    _run(turn, checked)
    assert "first look" not in _first_look(checked.given[0]) and len(checked.given) == 1, "nothing was said before the first reply"
    assert _run(follow(turn, "What is the last day to pay?"), checked)["entry"] == "M4"
    looks = checked.given[1:]
    assert len(looks) == 4
    for one in looks[:3]:
        assert "14 December" not in _first_look(one).replace("My earlier reply had 14 December", "") and not _then(one)
        assert "29 December" not in _first_look(one) and "Time runs from" not in _first_look(one)
    assert "This is your first look" in _first_look(looks[0]) and "Whether payment came in time" in _first_look(looks[0])
    second = _then(looks[3])
    assert second.startswith("This is your second look") and "Earlier NM reply [M2]" in second
    assert "It was delivered on 14 December [M1]." in second and "Time runs from 14 December" in second and "29 December" in second
    assert looks[3]["material"] == looks[0]["material"], "the second look adds to the first, whose beginning the provider still holds"


def test_cr01_what_the_reader_only_suggests_is_no_fault_to_put_right():
    """Real run of 23 December 2026: asked only for a draft, the lead took up every suggestion as if it were a fault, until its notes were an
    opinion nobody had asked for, and each addition gave the next reading more to hold."""
    could = {"weight": "should add", "about": "The costs", "wrong": "The reply could say who bears them."}
    turn = Turn(in_order(hand_in("First."), hand_in("Second."), hand_in("Third.")))
    checked = reader(decision("neutral", "hold", "Two points.", [could, UNSAID]), decision("neutral", "hold", "One point.", [UNSAID]),
                     decision("neutral", "pass", "It stands.", [could]))
    assert _run(turn, checked)["entry"] == "M2"
    lines = turn.page()["progress"]
    assert [one for one in lines if one.startswith(("Checking", "Putting"))] == [
        "Checking the reply independently", "Putting right what NM's own checks found in the reply"] * 2 + ["Checking the reply independently"], lines
    first, second = ([one for one in call["rounds"]][-1]["then"][-1] for call in turn.model.given[1:])
    faults, suggestions = first.split("These are suggestions, not faults.")
    assert UNSAID["wrong"] in faults and could["wrong"] not in faults and could["wrong"] in suggestions
    assert UNSAID["wrong"] in second and "suggestions" not in second
    assert [one["weight"] for one in turn.page()["entries"][-1]["objections"]["points"]] == ["should add"]


def test_cr04_a_difference_left_unexplained_goes_back_to_the_lead_and_is_compared_again():
    turn = _advised_wrongly(hand_in("The last day is 24 December [M1].", kind="specific request"),
                            hand_in("The last day is 24 December [M1]. My earlier reply counted from 14 December, which was wrong: your message "
                                    "gives 9 December.", kind="specific request"))
    checked = reader(decision("neutral"), decision("neutral"), compared(decision("neutral", "hold", "A silent change.", [UNSAID])),
                     decision("neutral"))
    _run(turn, checked)
    assert _run(follow(turn, "What is the last day to pay?"), checked)["entry"] == "M4"
    assert "Say that it was wrong, and why." in read(turn.model.given[-1])
    again = _first_look(checked.given[3])
    assert "This is reading 2" in again and "Say that it was wrong, and why." in again and "leave until then anything that turns on it" in again
    assert "It was delivered on 14 December" in _then(checked.given[4]) and len(checked.given) == 5
    assert "objections" not in turn.page()["entries"][-1]


def test_the_reader_is_told_what_nm_itself_wrote_into_the_copy_and_that_a_held_version_reached_nobody():
    """Real runs of 23 December 2026: the reader asked for NM's own names of the sources to be checked, and for advice to be withdrawn that
    only the reader had seen."""
    turn = Turn(in_order(hand_in("The day is wrong [M1].", kind="specific request"), hand_in("It is in time.", kind="specific request")))
    checked = reader(decision("full", "hold", "Miscounted.", [FAULT]), decision("neutral"))
    _run(turn, checked)
    first, second = (_first_look(one) for one in checked.given)
    assert "NM itself has put numbers in place of the labels" in first and "NM itself has put numbers" not in second
    assert "never received that proposal" in second and "never received that proposal" not in first


LAST_DAY = (asks(("calculate_window", dict(trigger=dict(source="M1", text="10 December 2026", date="2026-12-10"),
                                           last=dict(source="M1", text="fifteen days", number=15, unit="day"),
                                           rule=dict(source="M1", text="fifteen days"), include_trigger="no", excluded=[], shift="no", closed=[]))),
            hand_in("The last day to pay is 25 December 2026 [C1]. What would you like me to do?", kind="nothing asked yet"))
GIVES = "It reached my client on 10 December 2026 and gives fifteen days."


def test_a_reading_that_falls_short_of_a_full_one_is_finished_and_does_not_stop_sound_work():
    """Real run of 23 December 2026: the reader passed a short reply after a neutral reading. The reply gave a last day, which needs a full
    one, so the store refused the reading, and the work paused."""
    turn, checked = Turn(in_order(*LAST_DAY), words=GIVES), reader(decision("neutral"), SEARCH, OPEN, decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and "25 December 2026" in turn.reply() and len(checked.given) == 4
    assert "This response needs a full reading, however short it is" in _first_look(checked.given[0])
    told = _then(checked.given[1])
    assert "It still lacks: a search of the held law; an original opened and read exactly. Do that now" in told and "mode" not in told, told
    # A reading that is whole, whatever it calls itself, and a reply that needs no full one, are not sent back.
    for words, answers in (((SEARCH, OPEN, decision("neutral")), LAST_DAY), ((SEARCH, OPEN, decision("full")), LAST_DAY),
                           ((decision("neutral"),), (hand_in("Noted.", kind="specific request"),))):
        turn, checked = Turn(in_order(*answers), words=GIVES), reader(*words)
        assert _run(turn, checked)["entry"] == "M2" and len(checked.given) == len(words)
        assert ("needs a full reading" in _first_look(checked.given[0])) == (answers is LAST_DAY)


def test_a_reader_that_never_reads_in_full_pauses_the_work_and_continue_asks_it_afresh():
    turn = Turn(in_order(*LAST_DAY), words=GIVES)
    checked = reader(*[decision("neutral")] * 4, SEARCH, OPEN, decision("full"))
    with pytest.raises(Failure) as short:
        _run(turn, checked)
    assert short.value.kind == "ReviewMissing" and len(checked.given) == 3 and [one["whose"] for one in turn.page()["entries"]] == ["message"]
    _paused(turn, short.value)
    assert turn.store.continue_(account=turn.account, matter=turn.matter, request=identifiers.new("request"))["state"] == "waiting"
    turn.claim()
    assert _run(turn, checked)["entry"] == "M2" and len(checked.given) == 7 and max(checked.calls.values()) == 1


def test_cr04_there_is_no_second_look_where_nm_has_said_nothing_about_the_matter_or_now_only_asks():
    turn = Turn(in_order(hand_in("Hello!", kind="not legal"), hand_in("The suit is in time [M3].", kind="specific request"),
                         hand_in("Which paper do you mean?", form="question", kind="nothing asked yet")), words="Hello")
    checked = reader(decision("neutral"), decision("neutral"))
    _run(turn, checked)
    _run(follow(turn, "Is a suit filed today in time?"), checked)
    assert len(checked.given) == 1
    assert _run(follow(turn, "And that paper?"), checked)["entry"] == "M6" and len(checked.given) == 2


def test_cr04_work_taken_up_again_between_the_two_looks_does_not_buy_the_first_again():
    turn = _advised_wrongly(hand_in("The last day is 24 December [M1].", kind="specific request"))
    checked = reader(decision("neutral"), decision("neutral"), compared(Failure("gateway.provider_temporary")),
                     compared(decision("neutral", findings="Compared with the earlier reply.")))
    _run(turn, checked)
    follow(turn, "What is the last day to pay?")
    with pytest.raises(Failure):
        _run(turn, checked)
    turn.crashed()
    assert _run(turn, checked)["entry"] == "M4"
    first = f"{turn.turn}/review/1/1"
    assert checked.calls[first] == 1 and checked.calls[f"{turn.turn}/review/1/2"] == 2 and len(turn.model.given) == 2


def test_cr04_what_differs_from_an_earlier_reply_is_told_with_the_first_faults_and_not_after_them():
    """Real run of 23 December 2026: compared only once all else had passed, a difference was first found at the last reading, with nothing
    left to put it right; and a reply still held at the last reading was never compared."""
    turn = _advised_wrongly(*(hand_in(f"Answer {n} [M1].", kind="specific request") for n in (1, 2, 3)))
    held = decision("neutral", "hold", "The day is wrong.", [FAULT])
    both = compared(decision("neutral", "hold", "The day is wrong, and the change is silent.", [FAULT, UNSAID]))
    checked = reader(decision("neutral"), held, both, held, compared(held), held, both)
    _run(turn, checked)
    assert _run(follow(turn, "What is the last day to pay?"), checked)["entry"] == "M4" and len(checked.given) == 7
    told = read(turn.model.given[2])
    assert FAULT["wrong"] in told and UNSAID["wrong"] in told, "both go back to the lead at the first reading"
    shown = turn.page()["entries"][-1]["objections"]
    assert shown["open"] is True and [one["wrong"] for one in shown["points"]] == [FAULT["wrong"], UNSAID["wrong"]]
