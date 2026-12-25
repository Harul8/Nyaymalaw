"""The four faults that the independent review of 25 December 2026 asked to be repaired first, each with a case that must fail and a control
that must not change. No model is called: the lead and the readers are scripted.

The first repairs had code read more: amounts in parts, words of law, dates, sums and names in a sentence. The owner, later the same day (CR-40): the
models read, and code looks only whether the line that NM rests something on is really in the source that it names. No list of words and no pattern for
one more way of writing something is added any more, and those that were there are gone. The cases of the review are kept below, with what is expected of
them now. What code then no longer catches is written down where it stands, and is the independent reader's to find."""
import json
from datetime import date

import pytest

from nm.paper_reader.again import compared_page
from nm.shared.failures import Failure
from nm.shared.projection import last_days_counted
from standins.gateway import Scripted, hand_in, in_order
from tests.engine.test_lead import Turn
from tests.test_cr05_originals import SLIP, WRONG, WithPaper, call, case, last_day, look, page, photo, reader  # noqa: F401 (fixtures)
from tests.test_cr_changes import NOTE, _standing_matter
from tests.test_s11_review import FAULT, _run, decision
from tests.test_cr_changes import follow
from tests.test_s9_calculations import _one_sum


# ------------------------------------------------------------------------------------------------- an amount written in parts ---


@pytest.mark.parametrize("words,gives", [
    ("Rs. 1 crore 25 lakhs", 12500000), ("Rs. 2 crore, 50 lakh and 10 thousand", 25010000), ("Rs. 5 lakh and 20 thousand", 520000),
    ("a price of Rs. 1 crore 25 lakhs payable in 3 parts", 12500000), ("Rs. 1.25 crore", 12500000), ("Rs. 5,000 to 3 persons", 5000),
    ("Rs. 5 lakh and 12 months' rent", 500000), ("Rs. 5 lakh on 3 May", 500000), ("Rs. 5 lakh – paid on 3 May", 500000),
    ("Rs. 5000 for 2 thousand bricks", 5000), ("Rs.4,85,000/- (Rupees Four Lakhs Eighty Five Thousand only)", 485000),
    # Code could not read these whole, and refused them. Now NM says what they give.
    ("Rs 5-6 lakh", 600000), ("Rs. 5 to 6 lakh", 500000), ("Rs. 5 lakh twenty thousand", 520000), ("Rs. 2½ crore", 25000000), ("Rs. 2 and a half crore", 25000000),
    ("Rs. 1 lakh crore", 1000000000000), ("Rs. 500 and 50 paise", "500.50"), ("Rs. 1 crore 250 lakh", 35000000), ("Rs. 1 crore 25 lakh 500", 12500500), ("Rs. 5 arab", 5000000000),
    # Two amounts side by side, which code must never add. NM names the one that it means.
    ("Rs. 2 crore, 50 lakh of it in cash", 20000000), ("paid Rs. 2 crore, 50 lakh in cash and the rest by cheque", 20000000), ("Rs. 2 crore and 50 lakh respectively", 5000000)])
def test_an_amount_is_worked_with_whole_as_nm_gives_it_and_stands_beside_its_words(words, gives):
    """The fault that the review found is live: the calculator took "Rs. 1 crore 25 lakhs" for one crore, and said nothing."""
    made = _one_sum(words, str(gives))
    assert f"Result {float(gives):.2f}." in made and f"{words} [M1], taken to mean {gives}\n" in made


# ------------------------------------------------------------------------------------------------- law and dates in a natural answer ---


@pytest.mark.parametrize("message,answer", [
    ("Hello", "A suit for money can be filed at any time within three years. Good evening!"),
    ("Hello", "Section 138 covers that. Anything else?"),
    ("Is a month fine for a bounced cheque letter?", "Yes, that is fine."),
    ("Hello", "You must send a legal notice before you go to court."),
])
def test_whether_an_answer_is_about_law_is_the_leads_to_say(message, answer):
    """The review wanted these read whatever the lead calls them, and code looked for words of law in them. With CR-40 it looks for none, and an answer that
    the lead takes for no legal work goes out at once, as CR-02 has it. What the lead takes for law is read, as ever."""
    turn, none = Turn(in_order(hand_in(answer, kind="not legal")), words=message), reader()
    assert _run(turn, none)["entry"] == "M2" and none.given == []
    turn, checked = Turn(in_order(hand_in(answer, kind="specific request")), words=message), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(checked.given) == 1


@pytest.mark.parametrize("message,answer", [
    ("Good morning! How are you?", "Good morning! What can I do for you today?"),
    ("What can you do?", "I can research a point of law, read your papers, draft notices and petitions, and work out dates. What do you need?"),
    ("When did India become free?", "On 15 August 1947."),
    ("How long do I boil an egg?", "About seven minutes, and three for a soft one."),
    ("Could you help me word a note?", NOTE),
])
def test_everyday_answers_still_go_at_once_and_unread(message, answer):
    turn, none = Turn(in_order(hand_in(answer, kind="not legal")), words=message), reader()
    assert _run(turn, none)["entry"] == "M2" and none.given == [] and turn.reply() == answer


@pytest.mark.parametrize("message,answer", [
    ("So we can leave it till Monday?", "Yes, of course."), ("I am off now.", "Good. The last day is 2 January 2027."),
    ("I am off now.", "Good. You still have ten days."), ("I am off now.", "Good. See to it by Monday."),
    ("Thanks, that helps.", "You're welcome. Have a good evening!")])
def test_with_work_in_hand_too_the_lead_says_what_is_no_legal_work(message, answer):
    """All but the last were read by the reader after the review, because code looked for a time, a figure or a question in them. With CR-40 it does not."""
    turn, checked = _standing_matter()
    turn.model = Scripted(in_order(hand_in(answer, kind="not legal")))
    _run(follow(turn, message), checked)
    assert len(checked.given) == 1 and turn.reply() == answer                   # the one reading that the matter's first reply had


def test_after_a_paper_was_dealt_with_thanks_is_again_only_thanks(case, photo):  # noqa: F811
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(13), hand_in("You're welcome!", kind="not legal")), page(SLIP), look())
    checked = reader(decision("neutral"))
    _run(turn, checked)
    turn.revisions[turn.matter] = 1
    turn.follow("Thank you.")
    _run(turn, checked)
    assert turn.reply() == "You're welcome!" and len(checked.given) == 1


# ------------------------------------------------------------------------------------------------- a last day that proves itself ---


def _count(start, date_given, day):
    [one] = last_days_counted([{"day": day, "start": {"text": start, "source": "M1", "date": date_given},
                                "period": {"text": "fifteen days", "source": "M2", "number": 15, "unit": "day"}, "purpose": "Reply"}])
    return one


@pytest.mark.parametrize("start,date_given,right,wrong", [
    ("yesterday", "2026-12-24", date(2027, 1, 8), "2027-01-09"), ("on the 17th", "2026-12-17", date(2027, 1, 1), "2027-01-02"),
    ("10 December", "2026-12-10", date(2026, 12, 25), "2030-12-25"), ("10 December 2026", "2026-12-10", date(2026, 12, 25), "2026-12-26")])
def test_a_wrong_last_day_is_found_however_its_start_is_written(start, date_given, right, wrong):
    """Code took what such words leave out back from the last day itself, so that every last day came out right. The review had it tell the reader so.
    With CR-40 the lead says which date it is, so nothing is assumed, and a wrong day is certain."""
    assert _count(start, date_given, right.isoformat()).gives is None and _count(start, date_given, right.isoformat()).doubt is None
    assert _count(start, date_given, wrong).gives == right


# ------------------------------------------------------------------------------------------------- the second look at an original ---


def _seen(*but):
    rows = json.loads(look())["details"]
    return [{"what": one["what"], "words": one["characters"].replace("   ", "|").replace(" ", "").replace("|", " "), "other": "", "by_hand": False}
            for one in rows if one["what"] not in but]


def test_two_readings_that_differ_where_the_look_is_silent_leave_that_place_in_doubt_and_only_that():
    silent = _seen("the day it was delivered")
    settled = compared_page(WRONG, silent, SLIP)
    assert settled.text is None and len(settled.doubts) == 1 and "18 December" in settled.doubts[0] and "13 December" in settled.doubts[0]
    assert compared_page(SLIP, silent, SLIP).doubts == ()                      # both readings agree
    assert compared_page(SLIP, _seen(), None).doubts == ()                     # the look bears it all out
    assert compared_page(WRONG, _seen(), SLIP).text == SLIP                    # the look settles it


def test_a_look_that_gave_nothing_is_told_below_the_reply_and_a_good_one_is_not(case, photo):  # noqa: F811
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(13)), page(SLIP), '{"details": [{"words"')
    _run(turn, reader(decision("neutral")))
    [check] = turn.page()["entries"][-1]["objections"]["checks"]
    assert check["about"] == "Your paper 1, page or part 1" and "original" in check["wrong"]
    assert "28 December 2026" in turn.reply()


def test_a_look_that_worked_leaves_nothing_below_the_reply(case, photo):  # noqa: F811
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(13)), page(SLIP), look())
    _run(turn, reader(decision("neutral")))
    assert not turn.page()["entries"][-1].get("objections")


# ------------------------------------------------------------------------------------------- the remaining smaller findings ---

from tests.test_review_challenges import PRICE, checks_of  # noqa: E402

NOTICE = PRICE + " The tenant shall not sublet the shop. My client is Lakshmi Devi of Warangal, and her son's shop is in Hanamkonda."


@pytest.mark.parametrize("words", [
    "The deposit of Rs. 1,00,000 and the arrears of Rs. 50,000 come to Rs. 1,50,000 [M1].",
    "The deposit of Rs. 1,00,000 less the arrears of Rs. 50,000 comes to Rs. 50,000 [M1].",
    "Fifteen days from 10 December 2026 end on 25 December 2026 [M1].",
    'Your message says the notice "gives us fifteen days".', "The notice \u2018gives us fifteen days\u2019 [M1].",
    'Your message [M1] does not say whether the notice "gives us fifty days".', 'Write "we deny the claim" in the reply [M1].',
    'The tenant shall "... sublet the shop" is no fair way to put it.', "Lakshmi Devi's shop is in Warangal [M1].",
    'The rule is "The tenant shall not ... the shop" [M1].', "The client's shop and the tenants' shop are in Warangal [M1].",
])
def test_what_comes_out_is_neither_a_fault_nor_put_right(words):
    assert not checks_of(Turn(in_order(), words=NOTICE), words)["faults"]


@pytest.mark.parametrize("words", [
    "The deposit of Rs. 1,00,000 and the arrears of Rs. 50,000 come to Rs. 1,50,000 [M1].", "Fifteen days from 10 December 2026 end on 25 December 2026 [M1].",
    'Your message says the notice "gives us fifteen days".', "Lakshmi Devi's shop is in Warangal [M1].", "Paragraph 2 of your message gives the date.",
    "The shop let for Rs. 9,000. The deposit of Rs. 1,00,000 and the arrears of Rs. 50,000 come to Rs. 1,50,000 [M1].", 'It says "The tenant shall not ... the shop" [M1].'])
def test_a_right_sum_date_name_or_quotation_raises_no_doubt_either(words):
    assert not checks_of(Turn(in_order(), words=NOTICE), words)["doubts"]


@pytest.mark.parametrize("words", [
    # What another reading could explain: the reader was told of each.
    "The deposit of Rs. 1,00,000 less what was paid, Rs. 50,000, comes to Rs. 70,000 [M1].",
    "The last day for the reply, fifteen days after 10 December 2026, is 28 December 2026 [M1].",
    "Fifteen days from 10 December 2026, with the holiday left out, end on 28 December 2026 [M1].",
    "Rs. 1,00,000 plus Rs. 50,000, rounded up, comes to Rs. 2,00,000 [M1].", "Three claims, Rs. 100, Rs. 200 and another of the same sort, amount to Rs. 500 [M1].",
    "The deposit is Rs. 1,00,000 and the advance Rs. 20,000; what is due comes to Rs. 75,000 [M1].",
    "Is it Rs. 1,00,000 and Rs. 50,000, or do they come to Rs. 1,60,000?", 'Your message [M1] gives the date, so we can write "within time".',
    # A term that counts its first day in, and what another says.
    "The licence of eleven months from 1 January 2026 ended on 30 November 2026.", "The lease for one year from 1 April 2025 ends on 31 March 2026.",
    "They claim that Rs. 1,00,000 and Rs. 50,000 come to Rs. 1,60,000.", "The notice says that fifteen days from 3 March 2026 ended on 20 March 2026.",
    "Rs. 1,00,000 and Rs. 50,000 come to Rs. 1,65,000 with costs.",
    # Wrong, and once certain for code.
    "We can answer it [M1]. Rs. 1,00,000 and Rs. 50,000 come to Rs. 1,60,000 [M1]. Ask her.", "**Rs. 5,000** and **Rs. 7,000** come to **Rs. 13,000**.",
    "Rs. 5,000/- and Rs. 7,000/- come to Rs. 13,000/-.", "The tax Rs. 5,000 and the fee Rs. 2,000 come to Rs. 8,000.",
    "The two payments, Rs. 5,000 and Rs. 7,000, come to Rs. 13,000.", "**Fifteen days** from **3 March 2026** end on **19 March 2026**.",
    "Fifteen days from 3 March 2026 end on 19 March 2026.", "Eleven months from 1 January 2026 end on 2 December 2026.",
    "Fifteen days from 3 March 2026 would end on 19 March 2026.", "Paragraph 412 of your message says so."])
def test_no_sentence_is_read_whether_it_is_right_or_wrong(words):
    """Until CR-40 code read the sums, the days and the paragraphs that a sentence speaks of. It was right about some and wrong about others, whichever way
    they were written. Now a sum goes through the calculator and a last day through its count, with their words looked for in the source, the reader has
    the line beside the sentence, and code says nothing of the sentence itself."""
    found = checks_of(Turn(in_order(), words=NOTICE), words)
    assert found["faults"] == found["doubts"] == []


def test_a_quotation_straight_beside_a_source_that_does_not_write_it_goes_back_to_nm():
    [fault] = checks_of(Turn(in_order(), words=NOTICE), 'She writes "we deny it all" [M1] and later "nothing is due".')["faults"]
    assert fault["about"] == '"we deny it all"' and "not in M1" in fault["wrong"]


def test_of_an_earlier_question_the_first_look_holds_what_was_asked():
    """CR-04. Until CR-40 what NM told beside its question was kept there unless code found a date, a figure or the law in it. Now it is left out, whatever
    it says, and compared in the second look where it names a source."""
    from nm.engine.inquiry import asked_alone
    for plain in ("On which day did it come?", "Tell me the day.", "On which day did it come? Who signed for it?"):
        assert asked_alone(plain) == plain
    for told in ("One thing is missing. On which day did it come?", "The last day is 2 January 2027 [M1]. On which day did it come?",
                 "The last day is 2 January 2027.\nOn which day did it come?", "\u0c1a\u0c3f\u0c35\u0c30\u0c3f \u0c24\u0c47\u0c26\u0c40 2 \u0c1c\u0c28\u0c35\u0c30\u0c3f [M1]. On which day did it come?"):
        assert asked_alone(told) == "\u2026 On which day did it come?"


@pytest.mark.parametrize("words", [
    "The deposit of Rs. 18,000 and five cheques of Rs. 2,700 come to Rs. 31,500.", "Rs. 1,00,000 and both instalments of Rs. 50,000 come to Rs. 2,00,000.",
    "Rs. 1,00,000 and the instalments of Rs. 50,000 come to Rs. 2,00,000.", "2 cheques of Rs. 5,000 and Rs. 7,000 come to Rs. 17,000.",
    "The rent of Rs. 20,000 and the GST on Rs. 20,000 come to Rs. 23,600.", "Rs. 10,000, a third of Rs. 60,000 and Rs. 5,000 come to Rs. 35,000.",
    "Half of Rs. 1,00,000 and Rs. 20,000 come to Rs. 70,000.", "Two periods of fifteen days from 3 March 2026 end on 2 April 2026.",
    "Half a month from 1 March 2026 ends on 16 March 2026.", "Thirty plus fifteen days from 3 March 2026 end on 17 April 2026."])
def test_what_takes_an_amount_or_a_period_more_than_once_or_in_part_is_never_called_certain(words):
    """All of these are right. A red mark would have the lead change a right figure into a wrong one."""
    assert not checks_of(Turn(in_order(), words=NOTICE), words)["faults"]


@pytest.mark.parametrize("words", ["On her reading it is \u20b918,000 + (5 \u00d7 \u20b92,700) = \u20b931,500.", "Rs. 18,000 + 5 x Rs. 2,700 = Rs. 31,500.",
                                   "**Rs. 5,000/-** and **Rs. 7,000/-** come to **Rs. 12,000/-**."])
def test_a_product_in_a_sum_and_a_sum_in_bold_type_that_come_out_raise_nothing(words):
    found = checks_of(Turn(in_order(), words=NOTICE), words)
    assert not found["faults"] and not found["doubts"]


@pytest.mark.parametrize("message,answer,form", [
    ("How are you today?", "Very well, thank you.", "short answer"), ("Thanks, the suit note looks good!", "You're welcome.", "short answer"),
    ("Thanks, the suit note is what I had in mind.", "You're welcome.", "short answer"),
    ("Can you suggest a toast for my senior's farewell dinner?", "To a wonderful senior, and to many happy years.", "short answer"),
    ("Could you help me word a short thank-you note to a colleague?", "Thanks so much for standing in for me. I owe you one.", "draft"),
    # What tells of something that happened. After the review code looked for that in the message, and earlier work then no longer stood.
    ("The tenant paid last night. Good night!", "Good night!", "short answer"), ("Lakshmi has moved to Hanamkonda.", "I hope she likes it there.", "short answer")])
def test_what_the_lead_takes_for_talk_leaves_the_matters_work_as_it_stood(message, answer, form):
    """CR-02 and, since 25 December 2026, CR-40: whether a message changes the matter is the lead's to say. Code reads neither it nor the answer."""
    turn, _ = _standing_matter()
    scope = dict(account=turn.account, matter=turn.matter)
    before, copy, checked = turn.page()["name"], turn.store.export_source(**scope, entry="M2"), reader()
    turn.model = Scripted(in_order(hand_in(answer, form=form, kind="not legal")))
    assert _run(follow(turn, message), checked)["entry"] == "M4" and checked.given == []
    assert (turn.page()["name"], turn.store.export_source(**scope, entry="M2")) == (before, copy)


@pytest.mark.parametrize("message,said", [("The tenant paid last night. Good night!", decision("neutral")),
                                          ("Can you suggest a toast for my senior?", decision("neutral", outcome="hold", objections=[FAULT]))])
def test_what_the_lead_takes_for_the_matters_own_is_read_and_earlier_work_no_longer_stands(message, said):
    turn, _ = _standing_matter()
    turn.model = Scripted(in_order(*[hand_in("Good night!", kind="specific request")] * 3))
    checked = reader(*[said] * 6)
    _run(follow(turn, message), checked)
    assert checked.given
    with pytest.raises(Failure):
        turn.store.export_source(account=turn.account, matter=turn.matter, entry="M2")


def test_what_is_wrong_with_one_last_day_in_two_issues_is_told_once():
    from nm.checks import Checks
    turn = Turn(in_order(), words="The notice came on 10 December and gives us fifteen days.")
    day = {"day": "2026-12-26", "purpose": "Reply to the notice", "start": {"text": "10 December", "source": "M1", "date": "2026-12-10"},
           "period": {"text": "fifteen days", "source": "M1", "number": 15, "unit": "day"}}
    issue = {"label": None, "state": "current", "priority": 1, "standing": "To be answered [M1].", "last_days": [day]}
    found = Checks(turn.store).check_board(account=turn.account, matter=turn.matter, turn=turn.turn, revision=1,
                                           board={"issues": [issue | {"name": "The notice"}, issue | {"name": "The rent", "priority": 2}], "next": "Reply [M1]."})
    assert [one["about"] for one in found["faults"]] == ["Last day 26 December 2026: Reply to the notice"] and found["doubts"] == []
    assert "It gives 25 December 2026: fifteen days counted from \u201c10 December\u201d, that day itself left out (10 December 2026 + 15 days)." in found["faults"][0]["wrong"]
