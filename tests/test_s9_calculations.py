"""S9 distinct calculation inputs and versioned references, using invented evidence."""
import pytest
from playwright.sync_api import expect, sync_playwright

from nm.checks import Checks
from nm.checks.calculation import Calculations
from nm.engine import Engine
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from standins.library import LibraryStandIn
from tests.engine.test_lead import Turn
from tests.test_s2_invariants import disk, _served, _screenshot, _outgoing
from tests.test_s3_invariants import _browser, _type


def _operand(text, source="M1", **meant):
    """Words copied from a source, and beside them what they mean: a figure, a date, or a number and its unit (CR-40)."""
    return dict(source=source, text=text, **meant)


def _amount(text, figure=None, source="M1"):
    return _operand(text, source, figure=figure or text)


def _date(text, date=None, source="M1"):
    return _operand(text, source, date=date or text)


def _length(text, number, unit="day", source="M1"):
    return _operand(text, source, number=number, unit=unit)


def _scope(turn, revision=1, ordinal=1):
    step = identifiers.step_name(turn.turn, "library", 1, ordinal)
    if turn.store.find_step(account=turn.account, turn=turn.turn, step=step)["state"] == "none":
        turn.store.save_step(account=turn.account, turn=turn.turn, hold=turn.hold, step=step,
                             request=identifiers.new("request"), state="started")
    return dict(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold,
                step=step, expected_revision=revision)


def test_s9_interest_exact_intervals_and_wrong_operand():
    evidence = "Principal 10000. From 2026-04-01 to 2026-04-11 at 36.5%. Then to 2026-04-21 at 18.25%. Actual/365. Capitalise on 2026-04-11."
    turn = Turn(hand_in, words=evidence)
    calc = Calculations(turn.store)
    scope = _scope(turn)
    intervals = [
        {"start": _date("2026-04-01"), "end": _date("2026-04-11"), "rate": _amount("36.5")},
        {"start": _date("2026-04-11"), "end": _date("2026-04-21"), "rate": _amount("18.25")},
    ]
    args = dict(principal=_amount("10000"), basis="365", rule=_operand("Actual/365"), intervals=intervals,
                rounding="half_up", places=2)
    simple = calc.interest(**scope, **args, capitalise=[])
    compound = calc.interest(**_scope(turn, ordinal=2), **args, capitalise=[_date("2026-04-11")])
    assert "Interest 150.00" in simple["words"]
    assert "Interest 150.50" in compound["words"]
    assert simple["label"] != compound["label"]
    assert calc.interest(**scope, **args, capitalise=[]) == simple
    with pytest.raises(Failure):
        calc.interest(**scope, **dict(args, principal=_amount("1000")), capitalise=[])
    with pytest.raises(Failure):
        calc.interest(**scope, **args, capitalise=[_date("2026-04-11")])
    turn.store.shown(account=turn.account, matter=turn.matter, turn=turn.turn, step=scope["step"], labels=[simple["label"]])
    turn.store.save_step(account=turn.account, turn=turn.turn, hold=turn.hold, step=scope["step"],
                         request=identifiers.new("request"), state="done", produced=simple["words"])
    assert not Checks(turn.store).check(account=turn.account, matter=turn.matter, turn=turn.turn,
                                       revision=1, words=f"The result [{simple['label']}].")["faults"]
    turn.write("The principal is disputed and changed to 12000.")
    # CR-06 (the owner, 23 December 2026) governs: code cannot tell whether what came since matters to it, so the independent reader is told.
    overtaken = Checks(turn.store).check(account=turn.account, matter=turn.matter, turn=turn.turn,
                                         revision=2, words=f"The result [{simple['label']}].")
    assert overtaken["faults"] == [] and "before the advocate's latest message" in overtaken["doubts"][0]["wrong"]
    with pytest.raises(Failure):
        calc.interest(**scope, **args, capitalise=[])


def test_s9_calendar_exclusions_and_last_day_shift():
    turn = Turn(hand_in, words="Trigger 2026-03-01. Count day 2 through day 5 excluding the trigger. Exclude 2026-03-03, 2026-03-04, 2026-03-05. Local calendar verified: 2026-03-09 closed.")
    calc = Calculations(turn.store)
    args = dict(trigger=_date("2026-03-01"), first=_operand("2", number=2), last=_length("5", 5),
                rule=_operand("Count day 2 through day 5 excluding the trigger"), include_trigger="no",
                excluded=[_date("2026-03-03"), _date("2026-03-04"), _date("2026-03-04"), _date("2026-03-05")],
                shift="yes", closed=[_date("2026-03-09")])
    with pytest.raises(Failure):
        calc.window(**_scope(turn), **args)
    outcome = calc.window(**_scope(turn), **args, calendar=_operand("Local calendar verified"))
    assert "Unadjusted window 2026-03-06 to 2026-03-09" in outcome["words"]
    assert "Final window 2026-03-06 to 2026-03-10" in outcome["words"]


def test_a_day_a_length_of_time_and_a_sum_are_given_beside_the_words_that_papers_and_laws_write_and_a_refusal_says_why():
    # The same matter was read by code before 25 December 2026. The owner's word of that day governs (CR-40): the lead says what the words
    # mean, and code looks whether the words are in the source named, calculates with what was given, and shows the two side by side.
    turn = Turn(hand_in, words="Date of delivery: 09 / 12 / 2026. Pay within fifteen days of the receipt of the said notice. File within one month of "
                               "25 December 2026. The cheque is for Rs. 4,85,000/- and Rs. 1,44,000 was paid on 3 December.")
    calc, plain = Calculations(turn.store), dict(include_trigger="no", excluded=[], shift="no", closed=[])
    fifteen, month = _length("within fifteen days of the receipt", 15), _length("within one month of", 1, "month")
    counted = dict(last=fifteen, rule=_operand("within fifteen days of the receipt"))
    paid = calc.window(**_scope(turn), **plain, **counted, trigger=_date("Date of delivery: 09 / 12 / 2026", "2026-12-09"))
    assert "Final window 2026-12-10 to 2026-12-24" in paid["words"]
    assert "Date of delivery: 09 / 12 / 2026 [M1], taken to mean 9 December 2026\n" in paid["words"]
    assert "within fifteen days of the receipt [M1], taken to mean 15 days\n" in paid["words"]
    filed = calc.window(**_scope(turn, ordinal=2), **plain, trigger=_date("25 December 2026", "2026-12-25"), last=month, rule=_operand("within one month of"))
    assert "Final window 2026-12-26 to 2027-01-25" in filed["words"]
    assert "25 December 2026 [M1]\n" in filed["words"], "words that say it in NM's own way are not said twice"
    left = calc.arithmetic(**_scope(turn, ordinal=3), operands=[_amount("Rs. 4,85,000/-", "485000"), _amount("Rs. 1,44,000", "144000")], operation="subtract",
                           rounding="half_up", places=0)
    assert "Result 341000" in left["words"] and "Rs. 4,85,000/- [M1], taken to mean 485000\n" in left["words"]
    for trigger, why in ((_operand("3 December"), "it is missing"), (_date("9 December 2026", "2026-12-09"), "in nothing that you have been given"),
                         (_date("3 December", "3 December 2026"), "a date written YYYY-MM-DD"), (_date("3 December", "2026-02-30"), "a date written YYYY-MM-DD")):
        with pytest.raises(Failure) as refused:
            calc.window(**_scope(turn, ordinal=4), **plain, **counted, trigger=trigger)
        assert why in refused.value.problem


def test_a_date_is_counted_from_what_its_words_mean_in_the_whole_matter():
    """Live runs of 23 December 2026: "My client got it on the 17th". The calculator wanted one full date in those words, and NM passed its
    doubt on to the advocate, who had said it plainly for anyone who has the whole matter in view.

    Until 25 December 2026 code still refused a day that it read the words to speak against. The owner's word of that day governs (CR-40): code
    reads nothing out of them, and the day stands beside the words, where the independent reader and the advocate see both."""
    turn = Turn(hand_in, words="My client got it on the 17th. The reply went out yesterday. The rest came some time in December. Pay within ten days.")
    calc = Calculations(turn.store)
    plain = dict(include_trigger="no", excluded=[], shift="no", closed=[], last=_length("within ten days", 10), rule=_operand("within ten days"))
    for ordinal, (said, meant, last, read) in enumerate((("the 17th", "2026-12-17", "2026-12-27", "17 December 2026"),
                                                         ("My client got it on the 17th", "2026-12-17", "2026-12-27", "17 December 2026"),
                                                         ("yesterday", "2026-12-22", "2027-01-01", "22 December 2026"),
                                                         ("some time in December", "2026-12-10", "2026-12-20", "10 December 2026"),
                                                         ("the 17th", "2026-12-18", "2026-12-28", "18 December 2026")), 1):
        made = calc.window(**_scope(turn, ordinal=ordinal), **plain, trigger=_date(said, meant))
        assert f"to {last} under" in made["words"] and f"{said} [M1], taken to mean {read}\n" in made["words"]


def test_a_source_named_among_other_words_or_beside_another_is_the_one_that_holds_the_words_copied():
    """Real runs of 23 December 2026: "D2.1, clause 3" and "D1.1; P1" were refused though the words copied stood in the source named."""
    turn = Turn(hand_in, words="Pay within ten days of receiving this. The rest is Rs. 5,000.")
    turn.write("It came on 17 December 2026. She has paid Rs. 2,000.")
    calc, plain = Calculations(turn.store), dict(include_trigger="no", excluded=[], shift="no", closed=[])
    ten = dict(last=_length("within ten days", 10, source="M1, its first line"), rule=_operand("within ten days", "M1, its first line"))
    came = lambda source: _date("17 December 2026", "2026-12-17", source)
    for ordinal, source in enumerate(("M2", "[M2]", "M1; M2", "what they said later (M2), read with M1"), 1):
        made = calc.window(**_scope(turn, 2, ordinal), **plain, **ten, trigger=came(source))
        assert "to 2026-12-27 under" in made["words"] and "17 December 2026 [M2]\n" in made["words"] and "within ten days [M1], taken to mean 10 days\n" in made["words"]
    made = calc.arithmetic(**_scope(turn, 2, 5), operands=[_amount("Rs. 5,000", "5000", "M1 and M2"), _amount("Rs. 2,000", "2000", "M1 and M2")],
                           operation="subtract", rounding="half_up", places=0)
    assert "Rs. 5,000 [M1], taken to mean 5000\nRs. 2,000 [M2], taken to mean 2000\n" in made["words"] and "Result 3000" in made["words"]
    # Before 25 December 2026 words that stand in another source than the one named were taken from there. The owner's word of that day governs
    # (CR-40): are they really in the source that NM named? If not, it goes back, and the lead is told where they are.
    # Until 26 December 2026 no calculation could be named here, and "Result 3000" was refused with the rest. A figure or a day can start from an
    # earlier result since then (R2a to R2e in test_cr40_source_lines.py), and what that calculation does not write is refused as before.
    for text, source, why in (("17 December 2026", "M1", "are not in M1. They are in M2."), ("17 December 2026", "M1; M9", "They are in M2."),
                              ("18 December 2026", "M1; M2", "in nothing that you have been given"), ("17 December 2026", "her second message", "source"),
                              ("Result 4000", f"M1 and {made['label']}", "in nothing that you have been given")):
        with pytest.raises(Failure) as refused:
            calc.window(**_scope(turn, 2, 8), **plain, **ten, trigger=_date(text, "2026-12-17", source))
        assert refused.value.code == "handover.refused" and why in f"{refused.value.field} {refused.value.problem}"


def _one_sum(words, figure):
    turn = Turn(hand_in, words=f"{words}\nAnd 0 beside it.")
    return Calculations(turn.store).arithmetic(**_scope(turn), operands=[_amount(words, figure), _amount("0")], operation="sum", rounding="half_up", places=2)["words"]


@pytest.mark.parametrize("words, gives", [
    ("Rs. 24,000 a month", "24000"), ("The Tenant has paid the Owner Rs. 1,44,000 as a security deposit", "144000"), ("The arrears are Rs. 96,000.", "96000"),
    ("Rs. 24,000 payable by the 5th of each month from August 2026", "24000"), ("Rs.4,85,000/- (Rupees Four Lakhs Eighty Five Thousand only)", "485000"),
    ("Rs. 5 lakh", "500000"), ("a deposit of Rs. 2.5 crore was paid", "25000000"), ("₹50k", "50000"), ("1,44,000 was paid", "144000"),
    ("with 18% interest a year", "18"), ("10.5 per cent for any delay", "10.5"), ("Rs. 10,000, and again Rs. 10,000", "10000"), ("Rs. 5 lakh, that is Rs. 5,00,000", "500000"),
    # The owner's own example, 25 December 2026, and the live fault of that day: the calculator took this for one crore alone.
    ("1 million two hundred fifty thousand", "1250000"), ("Rs. 1 crore 25 lakhs", "12500000"),
    # A number written in words, as a message or a paper gives a quantity (CR-12). Until CR-40 code read these too, and refused "four or six".
    ("Four", "4"), ("six", "6"), ("Twenty-five", "25"), ("one hundred and twenty", "120"), ("two hundred", "200"), ("four or six", "6"),
    # Refused before that day, because code read no single amount in them. Code no longer reads them: which one is meant, the lead says.
    ("Rs. 10,000 to Rs. 20,000", "20000"), ("ten thousand rupees", "10000"), ("పది వేల రూపాయలు", "10000")])
def test_a_sum_is_worked_out_with_the_figure_given_and_shows_it_beside_the_words(words, gives):
    """Real runs of 23 December 2026: "Rs. 24,000 a month" was refused until the model cut the figure out of it."""
    made = _one_sum(words, gives)
    assert f"Result {float(gives):.2f}." in made and f"{words} [M1], taken to mean {gives}\n" in made


@pytest.mark.parametrize("figure", ["24,000", "Rs. 24000", "24 thousand", "", "2.4e4", "٢٤٠٠٠"])
def test_a_figure_that_is_not_in_plain_digits_is_sent_back(figure):
    with pytest.raises(Failure) as refused:
        turn = Turn(hand_in, words="Rs. 24,000 a month, and 0.")
        Calculations(turn.store).arithmetic(**_scope(turn), operands=[_operand("Rs. 24,000 a month", figure=figure), _amount("0")], operation="sum", rounding="half_up", places=2)
    assert "a number in plain digits" in refused.value.problem


def _worker(store, script):
    model = Scripted(script)
    worker = Runner(store, Engine(store, model, LibraryStandIn(store), Checks(store), GoOn(store)), wait=0)
    run = worker.next_work()
    assert run
    run.do()
    assert all(count == 1 for count in model.calls.values())


@pytest.mark.browser
def test_s9_m1_changed_trigger_keeps_both_original_windows(disk):
    folder, _, accounts, kept, store, _ = disk
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        _type(page, "AMBER-41. Receipt 2026-04-05. Count day 1 through day 10 excluding the trigger. Give the arithmetic only.")
        expect(page.locator(".yours .words")).to_have_count(1)
        args = dict(trigger=_date("2026-04-05"), first=_operand("1", number=1), last=_length("10", 10),
                    rule=_operand("Count day 1 through day 10 excluding the trigger"),
                    include_trigger="no", excluded=[], shift="no", closed=[])
        _worker(store, in_order(asks(("calculate_window", args)), hand_in("Arithmetic result 15 April [C1]. Legal timeliness remains to be checked.")))
        expect(page.locator(".nms .reply")).to_contain_text("15 April")
        page.locator(".nms .source").last.click()
        expect(page.get_by_role("complementary")).to_contain_text("2026-04-15")
        _screenshot(page, "S9-A-first")
        page.keyboard.press("Escape")
        _type(page, "Correction: the register records 2026-04-07. Give the alternate arithmetic.")
        expect(page.locator(".yours .words")).to_have_count(2)
        revised = dict(args, trigger=_date("2026-04-07", source="M3"))
        _worker(store, in_order(asks(("calculate_window", revised)), hand_in("Alternate arithmetic result 17 April [C2]. Legal timeliness remains to be checked.")))
        expect(page.locator(".nms .reply").last).to_contain_text("17 April")
        page.locator(".nms .source").last.click()
        expect(page.get_by_role("complementary")).to_contain_text("2026-04-17")
        _screenshot(page, "S9-A-corrected")
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        context.close()


@pytest.mark.browser
def test_s9_m4_rate_change_reopens_actual_arithmetic(disk):
    folder, _, accounts, kept, store, _ = disk
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        _type(page, "INDIGO-27. April 4 units at 100. May 6 units at 75. Find the total.")
        expect(page.locator(".yours .words")).to_have_count(1)
        base = dict(lines=[{"quantity": _amount("4"), "price": _amount("100")},
                           {"quantity": _amount("6"), "price": _amount("75")}], places=2, rounding="half_up")
        _worker(store, in_order(asks(("calculate_line_total", base)), hand_in("The total is 850.00 [C1].")))
        expect(page.locator(".nms .reply")).to_contain_text("850.00")
        page.locator(".nms .source").last.click()
        expect(page.get_by_role("complementary")).to_contain_text("4 × 100 = 400")
        _screenshot(page, "S9-B-original")
        page.get_by_role("button", name="Back", exact=False).first.click() if page.get_by_role("button", name="Back", exact=False).count() else page.keyboard.press("Escape")
        _type(page, "Hypothetical signed amendment: May price 50. April unchanged.")
        expect(page.locator(".yours .words")).to_have_count(2)
        amended = dict(base, lines=[base["lines"][0], {"quantity": _amount("6"), "price": _amount("50", source="M3")}])
        _worker(store, in_order(asks(("calculate_line_total", amended)), hand_in("Hypothetical total 700.00 [C2].")))
        expect(page.locator(".nms .reply").last).to_contain_text("700.00")
        page.locator(".nms .source").last.click()
        expect(page.get_by_role("complementary")).to_contain_text("4 × 100 = 400")
        expect(page.get_by_role("complementary")).to_contain_text("6 × 50 = 300")
        _screenshot(page, "S9-B-amended")
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        context.close()
