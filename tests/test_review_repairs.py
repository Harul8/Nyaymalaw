"""The four faults that the independent review of 25 December 2026 asked to be repaired first, each with a case that must fail and a control
that must not change. No model is called: the lead and the readers are scripted."""
import json
from datetime import date

import pytest

from nm.checks.calculation import _decimal
from nm.paper_reader.again import compared_page, shares_a_detail
from nm.shared.failures import Failure
from nm.shared.projection import gives_time_or_figure, last_days_counted
from nm.shared.wording import may_state_law
from standins.gateway import Scripted, hand_in, in_order
from tests.engine.test_lead import Turn
from tests.test_cr05_originals import SLIP, WRONG, WithPaper, call, case, last_day, look, page, photo, reader  # noqa: F401 (fixtures)
from tests.test_cr_changes import NOTE, _standing_matter
from tests.test_s11_review import _run, decision
from tests.test_cr_changes import follow


# ------------------------------------------------------------------------------------------------- an amount written in parts ---


@pytest.mark.parametrize("words,gives", [
    ("Rs. 1 crore 25 lakhs", 12500000), ("Rs. 2 crore, 50 lakh and 10 thousand", 25010000), ("Rs. 5 lakh and 20 thousand", 520000),
    ("a price of Rs. 1 crore 25 lakhs payable in 3 parts", 12500000), ("Rs. 1.25 crore", 12500000), ("Rs. 5,000 to 3 persons", 5000),
    ("Rs. 5 lakh and 12 months' rent", 500000), ("Rs. 5 lakh on 3 May", 500000), ("Rs. 5 lakh – paid on 3 May", 500000),
    ("Rs. 5000 for 2 thousand bricks", 5000), ("Rs.4,85,000/- (Rupees Four Lakhs Eighty Five Thousand only)", 485000)])
def test_an_amount_is_read_whole_and_what_only_follows_it_is_left_alone(words, gives):
    assert _decimal(words) == gives


@pytest.mark.parametrize("words", ["Rs 5-6 lakh", "Rs. 5 to 6 lakh", "Rs. 5 lakh twenty thousand", "Rs. 2½ crore", "Rs. 2 and a half crore", "Rs. 1 lakh crore",
                                   "Rs. 500 and 50 paise", "Rs. 1 crore 250 lakh", "Rs. 1 crore 25 lakh 500", "Rs. 5 arab"])
def test_an_amount_that_code_cannot_read_whole_is_refused_and_never_cut_short(words):
    with pytest.raises(Failure) as refused:
        _decimal(words)
    assert "do not write exactly one" in refused.value.problem


# ------------------------------------------------------------------------------------------------- law and dates in a natural answer ---


@pytest.mark.parametrize("message,answer", [
    ("Hello", "A suit for money can be filed at any time within three years. Good evening!"),
    ("Hello", "Section 138 covers that. Anything else?"),
    ("Is a month fine for a bounced cheque letter?", "Yes, that is fine."),
    ("Hello", "You must send a legal notice before you go to court."),
])
def test_an_answer_that_seems_to_state_law_is_read_whatever_the_lead_calls_it(message, answer):
    turn, checked = Turn(in_order(hand_in(answer, kind="not legal")), words=message), reader(decision("neutral"))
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


@pytest.mark.parametrize("message,answer,read", [
    ("So we can leave it till Monday?", "Yes, of course.", True), ("I am off now.", "Good. The last day is 2 January 2027.", True),
    ("I am off now.", "Good. You still have ten days.", True), ("I am off now.", "Good. See to it by Monday.", True),
    ("Thanks, that helps.", "You're welcome. Have a good evening!", False)])
def test_with_work_in_hand_what_was_asked_and_what_gives_a_time_is_read_and_thanks_is_not(message, answer, read):
    turn, checked = _standing_matter()
    turn.model = Scripted(in_order(hand_in(answer, kind="not legal")))
    _run(follow(turn, message), checked)
    assert (len(checked.given) > 1) is read                                    # its two looks (CR-04), or none


def test_after_a_paper_was_dealt_with_thanks_is_again_only_thanks(case, photo):  # noqa: F811
    turn = WithPaper(case, photo, "What is our last day to reply?", in_order(last_day(13), hand_in("You're welcome!", kind="not legal")), page(SLIP), look())
    checked = reader(decision("neutral"))
    _run(turn, checked)
    turn.revisions[turn.matter] = 1
    turn.follow("Thank you.")
    _run(turn, checked)
    assert turn.reply() == "You're welcome!" and len(checked.given) == 1


def test_the_net_knows_english_words_only():
    """What it cannot do, written down: an answer in another language outside a matter still rests on the lead's own judgement."""
    assert not may_state_law("मुकदमा तीन साल के भीतर दायर करना होगा।", gives_time_or_figure)


# ------------------------------------------------------------------------------------------------- a last day that proves itself ---


def _count(start, day):
    [one] = last_days_counted([{"day": day, "start": {"text": start, "source": "M1"}, "period": {"text": "fifteen days", "source": "M2"}, "purpose": "Reply"}])
    return one


@pytest.mark.parametrize("start,day", [("yesterday", "2027-01-08"), ("yesterday", "2027-01-09"), ("on the 17th", "2027-01-01"), ("10 December", "2030-12-25")])
def test_a_start_that_was_worked_back_from_the_last_day_is_told_as_assumed(start, day):
    one = _count(start, day)
    assert one.gives is None and one.doubt is None and "back from this last day itself" in one.assumed


def test_a_start_written_in_full_assumes_nothing_and_a_wrong_day_is_still_certain():
    assert _count("10 December 2026", "2026-12-25").assumed is None and _count("10 December 2026", "2026-12-25").gives is None
    wrong = _count("10 December 2026", "2026-12-26")
    assert wrong.gives == date(2026, 12, 25) and wrong.assumed is None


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


def test_a_detail_counts_as_the_pages_only_where_the_page_writes_it_and_the_advocate_did_not():
    assert shares_a_detail("It came on 13.12.2026.", SLIP) and shares_a_detail("a debt of 6,25,000", "Paid 625000")
    assert not shares_a_detail("It came on 14 December 2026.", SLIP)
    assert not shares_a_detail("It came on 13 December.", SLIP, ["It was delivered on 13 December 2026."])
    assert not shares_a_detail("In 2026, at 14:12.", SLIP)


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
    "The deposit of Rs. 1,00,000 less what was paid, Rs. 50,000, comes to Rs. 70,000 [M1].",
    "The last day for the reply, fifteen days after 10 December 2026, is 28 December 2026 [M1].",
    "Fifteen days from 10 December 2026, with the holiday left out, end on 28 December 2026 [M1].",
    "Rs. 1,00,000 plus Rs. 50,000, rounded up, comes to Rs. 2,00,000 [M1].", "Three claims, Rs. 100, Rs. 200 and another of the same sort, amount to Rs. 500 [M1].",
    "The deposit is Rs. 1,00,000 and the advance Rs. 20,000; what is due comes to Rs. 75,000 [M1].",
    "Is it Rs. 1,00,000 and Rs. 50,000, or do they come to Rs. 1,60,000?", 'Your message [M1] gives the date, so we can write "within time".',
    'She writes "we deny it all" [M1] and later "nothing is due".'])
def test_what_another_reading_could_explain_is_for_the_reader_and_is_not_called_certain(words):
    found = checks_of(Turn(in_order(), words=NOTICE), words)
    assert found["doubts"] and not any("own sum" in one["wrong"] or "own count" in one["wrong"] for one in found["faults"])


@pytest.mark.parametrize("said,earlier", [
    ("Thanks, that helps. Have a good evening!", False), ("Good night, Lakshmi!", False), ("Thank you for the note on the rent.", False),
    ("My sister sang at a wedding today.", False), ("The tenant paid it all.", True), ("Lakshmi has moved to Hanamkonda.", True)])
def test_only_a_message_that_tells_something_of_the_matter_changes_its_work(said, earlier):
    from nm.shared.wording import tells_of
    assert tells_of(said, [NOTICE]) is earlier


def test_a_question_that_concludes_nothing_is_read_whole_and_asks_for_no_second_look():
    from nm.engine.inquiry import asked_alone
    for plain in ("On which day did it come?", "One thing is missing. On which day did it come?", "Tell me the day."):
        assert asked_alone(plain) == plain
    assert asked_alone("The last day is 2 January 2027 [M1]. Did it come that day?") == "\u2026 Did it come that day?"


def test_a_wrong_sum_is_told_of_in_its_own_sentence_alone():
    [one] = checks_of(Turn(in_order(), words=NOTICE), "We can answer it [M1]. Rs. 1,00,000 and Rs. 50,000 come to Rs. 1,60,000 [M1]. Ask her.")["faults"]
    assert one["told"]["about"] == "Rs. 1,00,000 and Rs. 50,000 come to Rs. 1,60,000 [M1]."
