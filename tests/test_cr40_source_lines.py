"""CR-40 (the owner's word, 25 December 2026): with every source that NM names it gives the line that it rests on, and code looks for one thing: whether that
line is really in that source. For sums and last days it also gives the figure or the date, and code calculates with it once the words are found. Beyond
that the models are believed: code reads no sentence, and holds no list of words or of ways to write a date or an amount.

What had to be true was written down before it was built. Its letters stand beside each case: A for what a reply, a draft and the board say, B for sums, C
for last days. What code no longer catches, and the independent reader has to, is in test_review_challenges.py and test_review_repairs.py. No model is
called: the lead and the reader are scripted, with the mistakes planted in what they hand in."""
import json

import pytest

from nm.checks import Checks
from nm.engine.lead import READ_FIRST
from nm.paper_reader import live
from nm.shared import identifiers
from nm.shared.failures import Failure
from standins.gateway import Scripted, asks, hand_in, in_order
from tests.checks.test_reply import Matter
from tests.engine.test_lead import Turn
from tests.test_cr05_originals import SLIP, WithPaper, call, case, page, photo  # noqa: F401  fixtures
from tests.test_cr06_checks import CERTAIN, COUNTED, DOUBTED, EARLIER, WORDS, last, reader, told
from tests.test_s11_review import OPEN, SEARCH, _board, _run, decision

NOTICE = "The deposit was Rs. 1,00,000 and the rent is Rs. 24,000 a month. The notice came on 10 December 2026, and gives us fifteen days."
TELUGU = "\u0c28\u0c4b\u0c1f\u0c40\u0c38\u0c41 10 \u0c21\u0c3f\u0c38\u0c46\u0c02\u0c2c\u0c30\u0c4d 2026 \u0c28 \u0c05\u0c02\u0c26\u0c3f\u0c02\u0c26\u0c3f."
HINDI = "\u0928\u094b\u091f\u093f\u0938 10 \u0926\u093f\u0938\u0902\u092c\u0930 2026 \u0915\u094b \u092e\u093f\u0932\u093e\u0964"
URDU = "\u0646\u0648\u0679\u0633 10 \u062f\u0633\u0645\u0628\u0631 2026 \u06a9\u0648 \u0645\u0644\u0627\u06d4"


def found(turn, words, *lines, board=None):
    """What code finds of the lines that a response rests on."""
    return Checks(turn.store).check_lines(account=turn.account, matter=turn.matter, words=words, board=board, lines=[{"source": one, "text": text} for one, text in lines])


def rests(reply, *lines, form="short answer", kind="specific request", **board):
    """What a model hands in, each line as the source that it names and the words that it copied from it."""
    return json.dumps({"kind": kind, "form": form, "name": None, "reply": reply, "projection": board or None,
                       "lines": [{"source": one, "text": text} for one, text in lines]}, ensure_ascii=False)


def shown_beside(call):
    """The part of what the independent reader was given that has the lines and the workings."""
    return next((one for one in call["material"] if one.startswith("What the lead rests this response on")), "")


# --------------------------------------------------------------------------------------------- the line is in the source, or it is not ---


@pytest.mark.parametrize("line", [
    "The notice came on 10 December 2026, and gives us fifteen days.",                                            # A1, word for word
    "gives us fifteen days", "the rent is Rs. 24,000 a month",                                                     # a part is enough
    "THE NOTICE came on\n10 December 2026", "the rent is Rs 24000 a month", "**gives us** fifteen  days",         # A2, only the layout differs
    "\u201cgives us fifteen days\u201d", "The deposit was \u2026 The notice came on 10 December 2026",           # marks round it; A12, words left out in order
])
def test_a_line_that_is_in_the_source_named_is_enough(line):
    turn = Turn(in_order(), words=NOTICE)
    checked = found(turn, "We have fifteen days to answer [M1].", ("M1", line))
    assert checked["faults"] == checked["doubts"] == checked["without"] == []


@pytest.mark.parametrize("line", [
    "gives us fifty days", "the rent is Rs. 42,000 a month", "The notice came on 11 December 2026", "The notice came on 10 December 2027",   # A3, one figure or word changed
    "The deposit was Rs. 1,00,000 and the monthly rent is", "gives us only fifteen days", "The notice did not come",                          # put in, turned round
    "The notice came on 10 December 2026 \u2026 The deposit was Rs. 1,00,000",                                                                # A12, not in that order
    "The rent has not been paid since June.",                                                                                              # nowhere at all
])
def test_a_line_that_is_in_nothing_nm_has_goes_back_to_nm(line):
    turn = Turn(in_order(), words=NOTICE)
    checked = found(turn, "We have fifteen days to answer [M1].", ("M1", line))
    [fault] = checked["faults"]
    assert "not in M1, nor in anything else you have been given" in fault["wrong"] and NOTICE in fault["source"]
    assert fault["told"]["about"] == "We have fifteen days to answer [M1]." and "It is not written there, nor in anything else that NM was given or has read." in fault["told"]["wrong"]


@pytest.mark.parametrize("line, after", [
    ("gives fifteen days", "gives"), ("The notice came on 10 December, and gives us fifteen days", "notice came on 10 December,"),
    ("the rent is a month", "the rent is"),
])
def test_a_line_that_leaves_words_out_goes_back_to_nm_with_where_it_does(line, after):
    """R1d (26 December 2026): until then NM was told that such a line is nowhere, which it is not. What the advocate reads says the same."""
    turn = Turn(in_order(), words=NOTICE)
    [fault] = found(turn, "We have fifteen days to answer [M1].", ("M1", line))["faults"]
    assert f"in M1, but not all that stands there: after \u201c{after}\u201d it has more, which is left out here. Copy that too, or give only the words on one side of it." in fault["wrong"]
    assert NOTICE in fault["source"] and "It is not written there in one piece: some of the words there are left out." in fault["told"]["wrong"]


def test_a_true_line_with_the_wrong_source_goes_back_to_nm_with_where_it_is():
    """A4. The owner: the line has to come from the same source that the model names."""
    one = Matter()
    checked = Checks(one.store).check_lines(**one.whose, words="A notice has to be in writing [J1.17].", lines=[{"source": "J1.17", "text": "must be in writing"}])
    [fault] = checked["faults"]
    assert "not in J1.17, but in P1. Name the source that you mean" in fault["wrong"]
    assert "It is not written there. It stands in The Leases Act, 1901, section 12." in fault["told"]["wrong"] and "P1" not in fault["told"]["wrong"]


def test_a_source_that_was_never_given_is_told_once_and_not_for_its_line_too():
    turn = Turn(in_order(), words=NOTICE)
    whose, words = dict(account=turn.account, matter=turn.matter), "The deed allows it [D7]."
    assert [one["about"] for one in Checks(turn.store).check(**whose, words=words)["faults"]] == ["[D7]"]                  # A5
    checked = found(turn, words, ("D7", "The tenant may sublet."))
    assert checked["faults"] == checked["without"] == []


@pytest.mark.parametrize("source", ["the notice", "", "D1", "page 3"])
def test_a_line_whose_source_is_written_wrongly_counts_as_none_and_stops_nothing(source):
    turn = Turn(in_order(rests("We have fifteen days to answer [M1].", (source, "gives us fifteen days")), rests("We have fifteen days to answer [M1].", ("message [M1]", "gives us fifteen days"))), words=NOTICE)
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and "You gave no line for [M1]" in turn.model.given[1]["rounds"][0]["then"][0]
    assert not told(checked.given[0], DOUBTED) and "objections" not in last(turn)


@pytest.mark.parametrize("line", ["", " ", "\u2026", "- - -", "[the notice]", "\u201c \u201d"])
def test_a_line_without_a_word_in_it_is_no_line(line):
    turn = Turn(in_order(), words=NOTICE)
    checked = found(turn, "We have fifteen days to answer [M1].", ("M1", line))
    assert checked["faults"] == checked["doubts"] == [] and checked["without"] == ["M1"]


@pytest.mark.parametrize("script, changed", [(TELUGU, "10|11"), (HINDI, "10|11"), (URDU, "10|11"), (TELUGU, "\u0c05\u0c02\u0c26\u0c3f\u0c02\u0c26\u0c3f|\u0c05\u0c02\u0c26\u0c32\u0c47\u0c26\u0c41")])
def test_a_line_is_compared_in_its_own_script(script, changed):
    """A11: Telugu, Hindi and Urdu, a figure changed in each, and once the word that says it came for the one that says it did not."""
    turn = Turn(in_order(), words=script)
    assert found(turn, "The notice came on 10 December 2026 [M1].", ("M1", script))["faults"] == []
    assert len(found(turn, "The notice came on 10 December 2026 [M1].", ("M1", script.replace(*changed.split("|"))))["faults"]) == 1


def test_what_needs_no_line_and_what_is_of_no_account():
    one = Matter()
    look = Checks(one.store).check_lines
    one.store.give_out(**one.whose, library="v1", passages=[{"kind": "J", "document": "RAMAYYA", "place": "18", "points_to": "K. Ramayya, paragraph 18", "words": "18. The appeal is allowed."}])
    # A9: one line is enough for a run of paragraphs, from any of them. A19: an empty one is none.
    run = "The Court took an email for writing, and allowed the appeal [J1.17 to J1.18]."
    assert look(**one.whose, words=run, lines=[{"source": "J1.18", "text": "The appeal is allowed."}])["without"] == []
    assert look(**one.whose, words=run, lines=[])["without"] == look(**one.whose, words=run, lines=[{"source": "J1.18", "text": " "}])["without"] == ["J1.17 to J1.18"]
    # A13: a line of a source that is not cited.
    checked = look(**one.whose, words="The notice is good [P1].", lines=[{"source": "P1", "text": "must be in writing"}, {"source": "J1.17", "text": "nothing of the kind"}])
    assert checked["faults"] == checked["doubts"] == checked["without"] == []
    # The board counts like the reply.
    board = {"next": "Send it by email [J1.17]."}
    assert look(**one.whose, words="Send it.", board=board, lines=[])["without"] == ["J1.17"]
    [fault] = look(**one.whose, words="Send it.", board=board, lines=[{"source": "J1.17", "text": "an email is no writing"}])["faults"]
    assert fault["told"]["about"] == "The matter board"


def test_a_calculation_and_nms_own_words_need_no_line():
    """A10. What the calculator worked out has the words of its inputs in it, and what NM said earlier is no evidence."""
    rent = {"text": "Rs. 24,000", "source": "M1", "figure": "24000"}
    count = asks(("calculate_arithmetic", dict(operands=[rent, rent], operation="sum", rounding="half_up", places=0)))
    turn, checked = Turn(in_order(count, rests("Two months come to Rs. 48,000 [C1].")), words=NOTICE), reader(SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 2 and not told(checked.given[0], DOUBTED)
    assert found(turn, "Two months come to Rs. 48,000 [C1], as I said in [M2].")["without"] == []


# ----------------------------------------------------------------------------------------------------- what a scan or a page's end leaves open ---


@pytest.mark.skipif(not live.FFMPEG.is_file(), reason="the project's own ffmpeg (DR-046) is not in .tools/ffmpeg")
def test_a_line_that_a_scan_does_not_have_as_nm_read_it_is_for_the_reader_alone(case, photo):
    """A6: NM's reading of a picture can itself be wrong there, so code is not certain."""
    said = rests("The slip was signed by the shop's cashier [D1.1].", ("D1.1", "Signed: the cashier"))
    turn, checked = WithPaper(case, photo, "Who signed the slip?", in_order(said), page(SLIP), json.dumps({"details": []}), page(SLIP)), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(turn.lead_calls()) == 1
    assert "not in D1.1 as NM read it. That is a reading of a picture" in told(checked.given[0], DOUBTED) and not told(checked.given[0], CERTAIN)
    assert "Signed: the cashier" not in json.dumps(last(turn).get("objections") or {})


@pytest.mark.skipif(not live.FFMPEG.is_file(), reason="the project's own ffmpeg (DR-046) is not in .tools/ffmpeg")
def test_words_that_stand_on_a_page_whose_reading_is_uncertain_are_told_without_its_name(case, photo):
    """Past replies showed it: such a page has no name that can be given, and the check broke off there."""
    wrong = rests("The parcel came on 13 December 2026 [M1].", ("M1", "Delivered on 13 December 2026"))
    turn = WithPaper(case, photo, "Please see this slip.", in_order(*[wrong] * 3), page(SLIP + "\nSigned: [?]", "uncertain", "One line cannot be read."))
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and "not in M1, but in D1.1" in told(checked.given[0], CERTAIN)
    [note] = last(turn)["objections"]["checks"]
    assert note["wrong"].endswith("It is not written there. It stands somewhere else in what NM has.")


def test_a_line_that_runs_over_into_the_next_paragraph_is_for_the_reader_alone():
    """A7."""
    one = Matter()
    one.store.give_out(**one.whose, library="v1", passages=[{"kind": "J", "document": "RAMAYYA", "place": "18", "points_to": "K. Ramayya, paragraph 18", "words": "18. The appeal is allowed."}])
    look = dict(**one.whose, words="The appeal was allowed [J1.17].")
    over = Checks(one.store).check_lines(**look, lines=[{"source": "J1.17", "text": "The contrary view is overruled. The appeal is allowed."}])
    assert over["faults"] == [] and "They may run over from one page or paragraph to the next." in over["doubts"][0]["wrong"]


# ------------------------------------------------------------------------------------------------------------- from the lead to the page ---


def test_a_missing_line_is_asked_for_once_and_then_the_reader_looks_for_itself():
    """A8. The advocate sees no note for it: nothing is wrong yet."""
    bare = rests("We have fifteen days to answer [M1].")
    turn, checked = Turn(in_order(bare, bare), words=NOTICE), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 2
    assert "You gave no line for [M1]" in turn.model.given[1]["rounds"][0]["then"][0]
    assert "[M1]" in told(checked.given[0], DOUBTED) and "gave no line of it" in told(checked.given[0], DOUBTED) and "objections" not in last(turn)


def test_a_line_that_is_given_when_asked_leaves_nothing_open():
    turn = Turn(in_order(rests("We have fifteen days to answer [M1]."), rests("We have fifteen days to answer [M1].", ("M1", "gives us fifteen days"))), words=NOTICE)
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and not told(checked.given[0], DOUBTED) and "gives us fifteen days" in shown_beside(checked.given[0])


def test_the_reply_that_follows_a_new_message_is_asked_for_its_lines_as_any_other():
    """Each reply is asked once. One that a message overtook while it was being read is another reply when it comes again."""
    bare = rests("We have fifteen days to answer [M1].")

    def writes(call):
        turn.write("They wrote on 8 December 2026, by the way.")
        return decision("neutral")
    turn = Turn(in_order(bare, bare, bare, rests("We have fifteen days to answer [M1].", ("M1", "gives us fifteen days"))), words=NOTICE)
    left = iter([writes])
    checked = Scripted(lambda call: next(left, lambda _: decision("neutral"))(call), identity="stand-in-review")
    assert _run(turn, checked)["entry"] == "M3" and len(turn.model.given) == 4
    assert sum("You gave no line for [M1]" in words for one in turn.model.given[-1]["rounds"] for words in one["then"]) == 2


def test_the_reader_has_the_lines_and_is_told_what_their_being_there_shows():
    """A18. That a line is there does not say that it bears out the statement. That is the reader's to see."""
    turn = Turn(in_order(rests("We have fifty days to answer [M1].", ("M1", "gives us fifteen days"))), words=NOTICE)
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 1
    beside = shown_beside(checked.given[0])
    assert '{"source": "M1", "text": "gives us fifteen days"}' in beside and "That shows no more than that the words are there." in beside
    assert "whether something that matters was left out, is for you to see" in beside and not told(checked.given[0], DOUBTED)


def test_an_invented_line_goes_back_and_nm_puts_it_right():
    turn = Turn(in_order(rests("The rent has been unpaid since June [M1].", ("M1", "The rent has not been paid since June.")),
                         rests("We have fifteen days to answer [M1].", ("M1", "gives us fifteen days"))), words=NOTICE)
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and turn.reply() == "We have fifteen days to answer [M1]."
    assert "Copy the words there that bear out what you say, exactly as they stand." in turn.model.given[1]["rounds"][0]["then"][0]
    assert "The rent has not been paid since June." in told(checked.given[0], EARLIER) and not told(checked.given[0], CERTAIN) and "objections" not in last(turn)


def test_an_invented_line_that_stays_is_told_below_the_reply_which_stands_as_it_is():
    invented = rests("The rent has been unpaid since June [M1]. We have fifteen days to answer [M1].", ("M1", "The rent has not been paid since June."), ("M1", "gives us fifteen days"))
    turn, checked = Turn(in_order(*[invented] * 3), words=NOTICE), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and turn.reply().startswith("The rent has been unpaid since June [M1].")
    assert "The rent has not been paid since June." in told(checked.given[0], CERTAIN)
    [note] = last(turn)["objections"]["checks"]
    assert note["wrong"] == ("NM rests this on the line \u201cThe rent has not been paid since June.\u201d from the advocate's message. It is not written there, nor in anything "
                             "else that NM was given or has read.")


def test_small_talk_needs_no_line_and_goes_out_at_once():
    """A14."""
    turn, checked = Turn(in_order(hand_in("You're welcome. Have a good evening!", kind="not legal")), words="Thanks for all that!"), reader()
    assert _run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 1 and checked.given == []


def test_a_question_of_nms_that_rests_on_nothing_is_asked_at_once():
    turn = Turn(in_order(rests("Which of the two shops do you mean?", form="question", kind="nothing asked yet")), words=NOTICE)
    assert _run(turn, reader(decision("neutral")))["entry"] == "M2" and len(turn.model.given) == 1


def test_an_answer_without_a_source_is_let_be_where_the_matter_has_no_papers():
    """Asked for only where a paper could be behind it: a message is always in front of the reader whole."""
    turn, checked = Turn(in_order(rests("Yes, there is still time.")), words=NOTICE), reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 1 and not told(checked.given[0], DOUBTED)


# --------------------------------------------------------------------------------------------------- a judgment that was printed on pages ---

#: As the library has many judgments: the number of a page (19) stands inside a sentence, that of a note (2) at the end of a name, and between two
#: sentences the head of the next page. The 15 is the court's own.
PRINTED = ("If the buyer wants to withdraw, the promoter shall repay the 19 amount with interest to Green Homes Limited2 within ninety days.\n"
           "REPORTABLE 20\nHe is not bound to give a reason, and 15 others had asked for the same in 2019.")


def _printed(line, words=PRINTED, kind="J"):
    """What code finds of a line from a judgment, or from an Act, that has these words."""
    one = Matter()
    one.store.give_out(**one.whose, library="v1", passages=[{"kind": kind, "document": "PRINTED", "points_to": "Green Homes vs Devi, paragraph 16", "words": words}
                                                            | ({"place": "16"} if kind == "J" else {})])
    source = "J2.16" if kind == "J" else "P2"
    return Checks(one.store).check_lines(**one.whose, words=f"The promoter has to repay [{source}].", lines=[{"source": source, "text": line}])


@pytest.mark.parametrize("line", [
    "the promoter shall repay the amount with interest", "the promoter shall repay the 19 amount with interest", "repay the amount with interest to Green Homes Limited within ninety days.",
    "with interest to Green Homes Limited2 within", "repay the amount \u2026 within ninety days", "15 others had asked for the same in 2019", "If the buyer wants to withdraw \u2026 He is not bound to give a reason",
])
def test_a_pages_number_inside_a_judgments_sentence_does_not_count_against_a_line(line):
    """R1a. The first real reply of 26 December 2026: a true line from a judgment was refused twice, for a page's number that NM had rightly left out."""
    checked = _printed(line)
    assert checked["faults"] == checked["doubts"] == checked["without"] == []


@pytest.mark.parametrize("line", [
    "the promoter shall repay the 15 amount with interest", "the promoter shall repay the 1 amount", "repay the 19 whole amount", "repay the whole amount with interest", "repay the amounts",
    "Green Homes Limited3 within", "to Green Homes 2 Limited within", "within 90 days", "5 others had asked", "others 15 had asked for the same", "for the same in 2018", "for the same in 201", "shall pay the amount",
    "He is bound to give no reason",
])
def test_what_a_line_from_a_judgment_has_must_stand_there_at_its_place(line):
    """R1b. One thing changed each time: a figure, its place, a word, a part of a word."""
    [fault] = _printed(line)["faults"]
    assert "not in J2.16, nor in anything else you have been given" in fault["wrong"]


@pytest.mark.parametrize("line, after", [("He is bound to give a reason", "He is"), ("within ninety days. He is not bound to give a reason", "within ninety days.")])
def test_words_left_out_of_a_judgments_line_are_told_as_that(line, after):
    """R1d, in a judgment: a "not" left out, and the head of a page."""
    [fault] = _printed(line)["faults"]
    assert f"after \u201c{after}\u201d it has more, which is left out here" in fault["wrong"]


@pytest.mark.parametrize("source, words, line", [
    ("P2", "The tenant shall pay within 30 days of the demand.", "pay within days of the demand"), ("P2", PRINTED, "the promoter shall repay the amount with interest"),
    ("M1", "The rent is Rs. 24,000 a month.", "The rent is Rs. a month"), ("M1", "The rent is Rs. 24,000 a month.", "is Rs. 2 a month"),
])
def test_in_a_message_and_in_an_act_every_figure_counts(source, words, line):
    """R1c. Nobody printed them on pages here: a figure in them is what somebody wrote."""
    if source == "M1":
        checked = found(Turn(in_order(), words=words), "It is so [M1].", ("M1", line))
    else:
        checked = _printed(line, words, kind="P")
    assert len(checked["faults"]) == 1


# ---------------------------------------------------------------------------------------------------------------- the figure and the date ---


def _total(turn, *operands):
    """What the calculator answers the lead with, in a turn of its own."""
    turn.model = Scripted(in_order(asks(("calculate_arithmetic", dict(operands=list(operands), operation="sum", rounding="half_up", places=0))), rests("Done.")))
    _run(turn, reader(*[decision("neutral")] * 2))
    return turn.model.given[1]["rounds"][0]["answers"][0]["words"]


def _figure(text, figure, source="M1"):
    return {"text": text, "source": source, "figure": figure}


def _day(text, date, source="M1"):
    return {"text": text, "source": source, "date": date}


def test_the_owners_own_example():
    """B1. "If NM gives 1,250,000 and says it inferenced from 1 million two hundred fifty thousand from paper 1, checker should check whether 1 million two
    hundred fifty thousand is really in paper 1. After that so further calculations." """
    words = "The buyer paid 1 million two hundred fifty thousand, and then Rs. 1 crore 25 lakhs."
    answer = _total(Turn(in_order(), words=words), _figure("1 million two hundred fifty thousand", "1250000"), _figure("Rs. 1 crore 25 lakhs", "12500000"))
    assert "1 million two hundred fifty thousand [M1], taken to mean 1250000" in answer and "Rs. 1 crore 25 lakhs [M1], taken to mean 12500000" in answer
    assert "Result 13750000." in answer


@pytest.mark.parametrize("operand, why", [
    (_figure("1 million three hundred fifty thousand", "1350000"), "the words given for operands 2 are in nothing that you have been given"),               # B2
    (_figure("1 million two hundred fifty thousand", "1250000", source="M3"), "the words given for operands 2 are not in M3. They are in M1."),               # B3
])
def test_words_that_are_not_there_are_not_calculated_with(operand, why):
    turn = Turn(in_order(rests("Noted.")), words="The buyer paid 1 million two hundred fifty thousand, and before that 500.")
    _run(turn, reader(decision("neutral")))
    turn.turn = turn.write("What does it come to?")["turn"]
    turn.claim()
    answer = _total(turn, _figure("500", "500"), operand)
    assert why in answer and "Result" not in answer


def _sum(*operands, operation="sum"):
    return "calculate_arithmetic", dict(operands=list(operands), operation=operation, rounding="half_up", places=0)


FIRST = _sum(_figure("Rs. 1,00,000", "100000"), _figure("Rs. 24,000", "24000"))


def test_a_sum_or_a_day_can_start_from_an_earlier_result():
    """R2a, and R2c and R2e with it. On 26 December 2026 NM named an earlier calculation in 5 of 19, was refused each time, and did the sum in its head."""
    fifteen = {"text": "fifteen days", "source": "M1"}
    plain = dict(rule=fifteen, include_trigger="no", excluded=[], shift="no", closed=[])
    said, last_day = "Notice. " + NOTICE, "to 2026-12-25 under"
    turn = Turn(in_order(asks(FIRST),
                         asks(_sum(_figure("Result 124000.", "124000", "[C1]"), _figure("Rs. 24,000", "24000"), operation="subtract"),
                              _sum(_figure("Result 134000.", "134000", "C1"), _figure("Rs. 24,000", "24000")),
                              ("calculate_window", plain | dict(trigger=_day("10 December 2026", "2026-12-10"), last=fifteen | {"number": 15, "unit": "day"}))),
                         asks(("calculate_window", plain | dict(trigger=_day(last_day, "2026-12-25", "C3"), last=fifteen | {"number": 15, "unit": "day"})),
                              ("calculate_window", plain | dict(trigger=_day("10 December 2026", "2026-12-10"), last={"text": last_day, "source": "M1 and C3", "number": 15, "unit": "day"})),
                              ("calculate_window", plain | dict(rule={"text": last_day, "source": "C3"}, trigger=_day("10 December 2026", "2026-12-10"), last=fifteen | {"number": 15, "unit": "day"}))),
                         rests("Noted.")), words=said)
    _run(turn, reader(*[decision("neutral")] * 2))
    [_], [less, never, window], [later, length, rule] = ([one["words"] for one in each["answers"]] for each in turn.model.given[3]["rounds"])
    assert "Result 124000. [C1], taken to mean 124000" in less and "Result 100000." in less
    assert "in nothing that you have been given" in never and "Result" not in never
    assert last_day in window and "to 2027-01-09 under" in later and f"{last_day} [C3], taken to mean 25 December 2026" in later
    assert all("window" not in one.split("\n")[0] and "to 2026-12-25 under" not in one for one in (length, rule))


def test_a_result_from_before_the_last_message_has_to_be_worked_out_again():
    """R2b. What came since can have changed what it was worked out from."""
    turn = Turn(in_order(asks(FIRST), rests("Noted.")), words=NOTICE)
    _run(turn, reader(*[decision("neutral")] * 2))
    turn.turn = turn.write("The deposit was Rs. 1,50,000, not what I said.")["turn"]
    turn.claim()
    turn.model = Scripted(in_order(asks(_sum(_figure("Result 124000.", "124000", "C1"), _figure("Rs. 24,000", "24000"))), rests("Noted.")))
    _run(turn, reader(*[decision("neutral")] * 2))
    refused = turn.model.given[1]["rounds"][0]["answers"][0]["words"]
    assert "C1 was not worked out since the advocate's last message" in refused and "Work it out again" in refused and "Result 1" not in refused


def test_the_reader_can_start_from_the_leads_result_and_from_its_own():
    """R2d."""
    turn = Turn(in_order(asks(FIRST), rests("The two come to Rs. 1,24,000 [C1].")), words=NOTICE)
    checked = reader(asks(_sum(_figure("Result 124000.", "124000", "C1"), _figure("Rs. 1,00,000", "100000"), operation="subtract")),
                     asks(_sum(_figure("Result 24000.", "24000", "C2"), _figure("Rs. 24,000", "24000"), operation="subtract")), SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M2"
    first, second = (one["answers"][0]["words"] for one in checked.given[2]["rounds"])
    assert "Result 124000. [C1]" in first and "Result 24000." in first and "Result 24000. [C2]" in second and "Result 0." in second


def test_a_figure_that_does_not_match_its_words_is_the_readers_to_see():
    """B6. Code does not read, so it calculates with the figure given. The reader has the two side by side, and is told whose they are to compare."""
    wrong = asks(("calculate_arithmetic", dict(operands=[_figure("Rs. 1,00,000", "10000"), _figure("Rs. 24,000", "24000")], operation="sum", rounding="half_up", places=0)))
    turn, checked = Turn(in_order(wrong, rests("The two come to Rs. 34,000 [C1].")), words=NOTICE), reader(SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M2"
    beside = shown_beside(checked.given[0])
    assert "Rs. 1,00,000 [M1], taken to mean 10000" in beside and "is what those words mean: NM compares the words alone, and calculates with what the lead gave" in beside


@pytest.mark.skipif(not live.FFMPEG.is_file(), reason="the project's own ffmpeg (DR-046) is not in .tools/ffmpeg")
def test_words_that_a_scan_does_not_have_as_nm_read_it_are_calculated_with_and_the_reader_is_told(case, photo):
    """B4. As before CR-40: the reading of a scan can itself be wrong."""
    trigger = {"text": "Delivered on 14 December 2026", "source": "D1.1", "date": "2026-12-14"}
    fifteen = {"text": "fifteen days", "source": "M1"}
    count = asks(("calculate_window", dict(trigger=trigger, last=fifteen | {"number": 15, "unit": "day"}, rule=fifteen, include_trigger="no", excluded=[], shift="no", closed=[])))
    said = rests("The last day is 29 December 2026 [C1].")
    turn = WithPaper(case, photo, "The slip shows when it came, and we have fifteen days. What is the last day?", in_order(*[count, said] * 2), page(SLIP), json.dumps({"details": []}), page(SLIP))
    checked = reader(SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M2"
    assert "which are not the words there as NM read it: that reading can itself be wrong" in told(checked.given[0], DOUBTED)


#: A last day on the board, right but for what is changed in it, and what NM is told.
def test_dots_stand_for_no_words_beside_a_figure_or_a_date():
    turn = Turn(in_order(), words=NOTICE)
    board = {"last_days": [COUNTED | {"day": "2026-12-25", "start": COUNTED["start"] | {"text": "\u2026"}}]}
    [fault] = Checks(turn.store).check_board(account=turn.account, matter=turn.matter, board=board)["faults"]
    answer = _total(turn, _figure("\u2026", "100000"), _figure("Rs. 24,000", "24000"))
    assert "operands 1 are in nothing that you have been given" in answer and "Result" not in answer
    assert "in nothing that you have been given" in fault["wrong"]


@pytest.mark.parametrize("changed, says", [
    ({}, None),                                                                                                                                                       # C1
    ({"day": "2026-12-26"}, "It gives 25 December 2026: fifteen days counted from 10 December 2026, that day itself left out (10 December 2026 + 15 days)."),         # C2
    ({"start": COUNTED["start"] | {"text": "11 December 2026", "date": "2026-12-11"}, "day": "2026-12-26"}, "\u201c11 December 2026\u201d, are in nothing"),              # C4
    ({"period": COUNTED["period"] | {"text": "fifty days", "number": 50}, "day": "2027-01-29"}, "\u201cfifty days\u201d, are in nothing"),
])
def test_a_last_day_is_counted_with_the_date_and_the_length_that_nm_gives_once_their_words_are_found(changed, says):
    turn = Turn(in_order(), words=NOTICE)
    checked = Checks(turn.store).check_board(account=turn.account, matter=turn.matter, board={"last_days": [COUNTED | {"day": "2026-12-25"} | changed]})
    assert checked["doubts"] == [] and (checked["faults"] == [] if says is None else says in checked["faults"][0]["wrong"])


def test_the_board_shows_what_an_open_date_was_taken_to_mean_beside_its_words():
    """C3. Nothing is guessed: NM says which 10th it is, and the advocate sees both."""
    words = "It is December 2026. The notice came on the 10th, and gives us fifteen days."
    day = COUNTED | {"day": "2026-12-25", "start": {"text": "on the 10th", "source": "M1", "date": "2026-12-10"}}
    turn = Turn(in_order(rests("Answer it in time [M1].", ("M1", "gives us fifteen days"), last_days=[day])), words=words)
    checked = reader(decision("neutral"))
    assert _run(turn, checked)["entry"] == "M2" and len(turn.model.given) == 1 and not told(checked.given[0], DOUBTED)
    [shown] = _board(turn)["last_days"]
    assert shown["day"] == "2026-12-25" and shown["working"] == "Fifteen days counted from \u201con the 10th\u201d, that day itself left out (10 December 2026 + 15 days)"
    assert "objections" not in last(turn)


def test_the_board_opens_the_judgment_that_gives_a_period_across_a_printed_pages_number():
    """R1d. What the check of a line passes over, the board passes over too. It had looked for the words with the page's number in between."""
    turn = Turn(in_order(rests("Pay it back in time [J1.16, M1].", ("J1.16", "within ninety days"), ("M1", "gives us fifteen days"), last_days=[
        COUNTED | {"day": "2027-03-10", "period": {"text": "repay the amount with interest to Green Homes Limited within ninety days", "source": "J1.16", "number": 90, "unit": "day"}}])),
        words=NOTICE)
    turn.store.give_out(account=turn.account, matter=turn.matter, library="v1", passages=[
        {"kind": "J", "document": "PRINTED", "place": "16", "points_to": "Green Homes vs Devi, paragraph 16", "words": PRINTED}])
    assert _run(turn, reader(SEARCH, OPEN, decision("full")))["entry"] == "M2"
    # The lead was sent back once, to open the judgment that it had only seen named (CR-23), and for nothing else.
    assert [[READ_FIRST.partition("{0}")[0].strip() in note for note in one["then"]] for one in turn.model.given[-1]["rounds"]] == [[True]]
    [day] = _board(turn)["last_days"]
    assert day["day"] == "2027-03-10" and day["period"] == 1 and "objections" not in last(turn)


def test_what_nm_puts_on_the_board_while_it_works_is_held_to_the_same():
    """C7: refused on the spot, with where the words are or that they are nowhere, and with what the count gives."""
    def put(**changed):
        return asks(("put_on_board", {"kind": "last day", "words": "Answer the notice", "quote": {"text": "fifteen days", "source": "M1"}, "last_day": COUNTED | {"day": "2026-12-25"} | changed}))
    turn = Turn(in_order(put(day="2026-12-26"), put(start=COUNTED["start"] | {"text": "11 December 2026"}), put(), rests("Answer it in time [M1].", ("M1", "gives us fifteen days"))), words=NOTICE)
    assert _run(turn, reader(decision("neutral")))["entry"] == "M2"
    late, invented, right = (one["answers"][0]["words"] for one in turn.model.given[3]["rounds"])
    assert "25 December 2026: fifteen days counted from 10 December 2026" in late and "11 December 2026" in invented and "in nothing" in invented
    assert right != late and [one["day"] for one in _board(turn)["in_steps"]] == ["2026-12-25"]


def test_nothing_in_nms_code_reads_a_date_an_amount_or_the_law_out_of_words():
    """The owner: "we will not go increasing that same set of checks, different types of lists, keep on going." What did it is gone, by name. The last ones
    of each came with step 3, which was built before the owner's word was known to it, and went when it was joined."""
    import importlib
    import nm.shared.projection as projection
    import nm.shared.wording as wording
    from nm.checks import calculation, reply
    from nm.checks.sources import Sources
    for module, names in ((wording, ("may_state_law", "asks_something", "something_happened", "speaks_of", "changed_in", "turned_round")),
                          (projection, ("date_written", "dates_in", "gives_time_or_figure", "can_name")), (calculation, ("_decimal", "amounts_in", "_MONTHS")),
                          (reply, ("_sums", "_days", "_paragraphs", "_PROVISION", "_unnamed", "_asks_about", "NOT_NAMED", "NOT_DATED")), (Sources, ("given", "unnamed"))):
        assert [one for one in names if hasattr(module, one)] == []
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("nm.checks.figures")


def test_a_line_from_another_matter_stands_for_nothing_here():
    one, other = Turn(in_order(), words=NOTICE), Turn(in_order(), words="Another matter altogether.")
    with pytest.raises(Failure):
        Checks(one.store).check_lines(account=identifiers.new("user"), matter=one.matter, words="We have fifteen days [M1].", lines=[{"source": "M1", "text": "gives us fifteen days"}])
    assert "not in M1, nor in anything else" in found(other, "We have fifteen days [M1].", ("M1", "gives us fifteen days"))["faults"][0]["wrong"]


def test_the_reader_is_told_where_the_response_ends_and_nm_s_own_notes_begin():
    """R4 (26 December 2026). A real reader took NM's notes to it, which stood straight after the reply, for part of what the advocate would read. It objected
    to them, and the advocate got that objection below a right answer. What it is given beside this has not changed, nor its order."""
    words = "The two come to Rs. 1,24,000 [C1]. We have fifteen days to answer [M1]."
    turn, checked = Turn(in_order(asks(FIRST), rests(words, ("M1", "gives us fifteen days"))), words=NOTICE), reader(SEARCH, OPEN, decision("full"))
    assert _run(turn, checked)["entry"] == "M2" and len(checked.given) == 3
    for call in checked.given:
        [at] = [place for place, one in enumerate(call["material"]) if one.startswith("Proposed response (")]
        response, ends, lines, *_, whole = call["material"][at:]
        assert response == f"Proposed response (short answer) for independent assessment:\n{words}"
        assert ends == "The proposed response ends here. Any note below is from NM to you, and no part of it."
        assert whole.startswith("This response needs a full reading") and lines.startswith("What the lead rests this response on")
