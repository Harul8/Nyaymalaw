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


def _operand(text, source="M1"):
    return dict(source=source, text=text)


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
        {"start": _operand("2026-04-01"), "end": _operand("2026-04-11"), "rate": _operand("36.5")},
        {"start": _operand("2026-04-11"), "end": _operand("2026-04-21"), "rate": _operand("18.25")},
    ]
    args = dict(principal=_operand("10000"), basis="365", rule=_operand("Actual/365"), intervals=intervals,
                rounding="half_up", places=2)
    simple = calc.interest(**scope, **args, capitalise=[])
    compound = calc.interest(**_scope(turn, ordinal=2), **args, capitalise=[_operand("2026-04-11")])
    assert "Interest 150.00" in simple["words"]
    assert "Interest 150.50" in compound["words"]
    assert simple["label"] != compound["label"]
    assert calc.interest(**scope, **args, capitalise=[]) == simple
    with pytest.raises(Failure):
        calc.interest(**scope, **dict(args, principal=_operand("1000")), capitalise=[])
    with pytest.raises(Failure):
        calc.interest(**scope, **args, capitalise=[_operand("2026-04-11")])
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
    args = dict(trigger=_operand("2026-03-01"), first=_operand("2"), last=_operand("5"),
                rule=_operand("Count day 2 through day 5 excluding the trigger"), include_trigger="no",
                excluded=[_operand("2026-03-03"), _operand("2026-03-04"), _operand("2026-03-04"), _operand("2026-03-05")],
                shift="yes", closed=[_operand("2026-03-09")])
    with pytest.raises(Failure):
        calc.window(**_scope(turn), **args)
    outcome = calc.window(**_scope(turn), **args, calendar=_operand("Local calendar verified"))
    assert "Unadjusted window 2026-03-06 to 2026-03-09" in outcome["words"]
    assert "Final window 2026-03-06 to 2026-03-10" in outcome["words"]


def test_dates_periods_and_sums_are_read_as_papers_and_laws_write_them_and_a_refusal_says_why():
    turn = Turn(hand_in, words="Date of delivery: 09 / 12 / 2026. Pay within fifteen days of the receipt of the said notice. File within one month of "
                               "25 December 2026. The cheque is for Rs. 4,85,000/- and Rs. 1,44,000 was paid on 3 December.")
    calc, plain = Calculations(turn.store), dict(include_trigger="no", excluded=[], shift="no", closed=[])
    fifteen, month = _operand("within fifteen days of the receipt"), _operand("within one month of")
    paid = calc.window(**_scope(turn), **plain, trigger=_operand("Date of delivery: 09 / 12 / 2026"), last=fifteen, rule=fifteen)
    assert "Final window 2026-12-10 to 2026-12-24" in paid["words"]
    filed = calc.window(**_scope(turn, ordinal=2), **plain, trigger=_operand("25 December 2026"), last=month, rule=month)
    assert "Final window 2026-12-26 to 2027-01-25" in filed["words"]
    left = calc.arithmetic(**_scope(turn, ordinal=3), operands=[_operand("Rs. 4,85,000/-"), _operand("Rs. 1,44,000")], operation="subtract", rounding="half_up", places=0)
    assert "Result 341000" in left["words"]
    spoken = calc.window(**_scope(turn, ordinal=5), **plain, trigger=_operand("3 December") | {"meant": "2026-12-03"}, last=fifteen, rule=fifteen)
    assert "Final window 2026-12-04 to 2026-12-18" in spoken["words"] and "3 December [M1], taken to mean 3 December 2026\n" in spoken["words"]
    written = calc.window(**_scope(turn, ordinal=6), **plain, trigger=_operand("25 December 2026") | {"meant": "2025-12-25"}, last=month, rule=month)
    assert "Trigger 2026-12-25" in written["words"] and "taken to mean" not in written["words"]
    for trigger, why in (("3 December", "leave part of it out"), ("9 December 2026", "in nothing that you have been given")):
        with pytest.raises(Failure) as refused:
            calc.window(**_scope(turn, ordinal=4), **plain, trigger=_operand(trigger), last=fifteen, rule=fifteen)
        assert why in refused.value.problem


def test_a_date_is_counted_from_what_its_words_mean_in_the_whole_matter_and_refused_only_where_they_speak_against_it():
    # "some time in December" was refused before CR-06 (C1, the owner, 23 December 2026): code cannot tell what it means, so the lead's reading stands.
    """Live runs of 23 December 2026: "My client got it on the 17th". The calculator wanted one full date in those words, and NM passed its
    doubt on to the advocate, who had said it plainly for anyone who has the whole matter in view."""
    turn = Turn(hand_in, words="My client got it on the 17th. The reply went out yesterday. The rest came some time in December. Pay within ten days.")
    calc, ten = Calculations(turn.store), _operand("within ten days")
    plain = dict(include_trigger="no", excluded=[], shift="no", closed=[], last=ten, rule=ten)
    for ordinal, (said, meant, last, read) in enumerate((("the 17th", "2026-12-17", "2026-12-27", "17 December 2026"),
                                                         ("My client got it on the 17th", "17 December 2026", "2026-12-27", "17 December 2026"),
                                                         ("yesterday", "22.12.2026", "2027-01-01", "22 December 2026"),
                                                         ("some time in December", "2026-12-10", "2026-12-20", "10 December 2026")), 1):
        made = calc.window(**_scope(turn, ordinal=ordinal), **plain, trigger=_operand(said) | {"meant": meant})
        assert f"to {last} under" in made["words"] and f"{said} [M1], taken to mean {read}\n" in made["words"]
    for said, meant, why in (("the 17th", "2026-12-18", "speak against"), ("some time in December", "2026-11-10", "speak against"),
                             ("the 17th", "the 17th", "give the whole date that is meant"), ("the 17th", None, "give the whole date that is meant")):
        with pytest.raises(Failure) as refused:
            calc.window(**_scope(turn, ordinal=5), **plain, trigger=_operand(said) | ({"meant": meant} if meant else {}))
        assert why in refused.value.problem


def test_a_source_named_among_other_words_or_beside_another_is_the_one_that_holds_the_words_copied():
    """Real runs of 23 December 2026: "D2.1, clause 3" and "D1.1; P1" were refused though the words copied stood in the source named."""
    turn = Turn(hand_in, words="Pay within ten days of receiving this. The rest is Rs. 5,000.")
    turn.write("It came on 17 December 2026. She has paid Rs. 2,000.")
    calc, plain = Calculations(turn.store), dict(include_trigger="no", excluded=[], shift="no", closed=[])
    ten = _operand("within ten days", "M1, its first line")
    for ordinal, source in enumerate(("M2", "[M2]", "M1; M2", "what they said later (M2), read with M1"), 1):
        made = calc.window(**_scope(turn, 2, ordinal), **plain, trigger=_operand("17 December 2026", source), last=ten, rule=ten)
        assert "to 2026-12-27 under" in made["words"] and "17 December 2026 [M2]\n" in made["words"] and "within ten days [M1]\n" in made["words"]
    made = calc.arithmetic(**_scope(turn, 2, 5), operands=[_operand("Rs. 5,000", "M1 and M2"), _operand("Rs. 2,000", "M1 and M2")],
                           operation="subtract", rounding="half_up", places=0)
    assert "Rs. 5,000 [M1]\nRs. 2,000 [M2]\n" in made["words"] and "Result 3000" in made["words"]
    # CR-06 (C1 and C4): words that stand in another source than the one named are taken from there, and that source is the one that is shown.
    for ordinal, source in enumerate(("M1", "M2; M9"), 6):
        made_there = calc.window(**_scope(turn, 2, ordinal), **plain, trigger=_operand("17 December 2026", source), last=ten, rule=ten)
        assert "17 December 2026 [M2]\n" in made_there["words"]
    for text, source in (("18 December 2026", "M1; M2"), ("17 December 2026", "her second message"), ("Result 3000", f"M1 and {made['label']}")):
        with pytest.raises(Failure) as refused:
            calc.window(**_scope(turn, 2, 8), **plain, trigger=_operand(text, source) | {"meant": "2026-12-17"}, last=ten, rule=ten)
        assert refused.value.code == "handover.refused"


def _one_sum(words):
    turn = Turn(hand_in, words=f"{words}\nAnd 0 beside it.")
    return Calculations(turn.store).arithmetic(**_scope(turn), operands=[_operand(words), _operand("0")], operation="sum", rounding="half_up", places=2)["words"]


@pytest.mark.parametrize("words, gives", [
    ("Rs. 24,000 a month", "24000"), ("The Tenant has paid the Owner Rs. 1,44,000 as a security deposit", "144000"), ("The arrears are Rs. 96,000.", "96000"),
    ("Rs. 24,000 payable by the 5th of each month from August 2026", "24000"), ("Rs.4,85,000/- (Rupees Four Lakhs Eighty Five Thousand only)", "485000"),
    ("Rs. 5 lakh", "500000"), ("a deposit of Rs. 2.5 crore was paid", "25000000"), ("₹50k", "50000"), ("1,44,000 was paid", "144000"),
    ("with 18% interest a year", "18"), ("10.5 per cent for any delay", "10.5"), ("Rs. 10,000, and again Rs. 10,000", "10000"), ("Rs. 5 lakh, that is Rs. 5,00,000", "500000"),
    # A number written in words, as a message or a paper gives a quantity: by itself, as a figure by itself is.
    ("Four", "4"), ("six", "6"), ("Twenty-five", "25"), ("one hundred and twenty", "120"), ("two hundred", "200")])
def test_an_amount_is_taken_from_the_words_that_write_it(words, gives):
    """Real runs of 23 December 2026: "Rs. 24,000 a month" was refused until the model cut the figure out of it."""
    assert f"Result {float(gives):.2f}." in _one_sum(words)


@pytest.mark.parametrize("words", [
    "August, September, October and November 2026", "four months", "the 5th of each month", "clause 3", "Rs. 6,25,000 with 18% interest", "Rs. 10,000 to Rs. 20,000",
    "Rs. 10,000-20,000", "Rs. 24,000 or 25,000", "10% of Rs. 62,50,000", "Rs. 1,2345", "about Rs. 1.2.3", "reference N339260077145",
    "four, six", "four or six", "twenty thirty", "no one", "a", "and", "hundred", "one of the four units"])
def test_words_that_write_no_amount_or_more_than_one_are_refused(words):
    with pytest.raises(Failure) as refused:
        _one_sum(words)
    assert "do not write exactly one" in refused.value.problem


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
        args = dict(trigger=_operand("2026-04-05"), first=_operand("1"), last=_operand("10"),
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
        revised = dict(args, trigger=_operand("2026-04-07", "M3"))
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
        base = dict(lines=[{"quantity": _operand("4"), "price": _operand("100")},
                           {"quantity": _operand("6"), "price": _operand("75")}], places=2, rounding="half_up")
        _worker(store, in_order(asks(("calculate_line_total", base)), hand_in("The total is 850.00 [C1].")))
        expect(page.locator(".nms .reply")).to_contain_text("850.00")
        page.locator(".nms .source").last.click()
        expect(page.get_by_role("complementary")).to_contain_text("4 × 100 = 400")
        _screenshot(page, "S9-B-original")
        page.get_by_role("button", name="Back", exact=False).first.click() if page.get_by_role("button", name="Back", exact=False).count() else page.keyboard.press("Escape")
        _type(page, "Hypothetical signed amendment: May price 50. April unchanged.")
        expect(page.locator(".yours .words")).to_have_count(2)
        amended = dict(base, lines=[base["lines"][0], {"quantity": _operand("6"), "price": _operand("50", "M3")}])
        _worker(store, in_order(asks(("calculate_line_total", amended)), hand_in("Hypothetical total 700.00 [C2].")))
        expect(page.locator(".nms .reply").last).to_contain_text("700.00")
        page.locator(".nms .source").last.click()
        expect(page.get_by_role("complementary")).to_contain_text("4 × 100 = 400")
        expect(page.get_by_role("complementary")).to_contain_text("6 × 50 = 300")
        _screenshot(page, "S9-B-amended")
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        context.close()
