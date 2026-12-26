"""H50 arithmetic. Legal conventions remain sourced inputs, selected by the investigator."""
from __future__ import annotations

import operator
import re
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP, localcontext
from functools import reduce
from typing import Any

from nm.checks.cards import H50, INPUTS, ORIGINALS
from nm.checks.sources import Sources
from nm.matter_store.cards import CERTAIN, IN_DOUBT
from nm.shared.failures import Failure
from nm.shared.labels import named_in
from nm.shared.projection import counted_on, in_words

#: What the trace says beside an input whose words code could not find in the source as NM has it (CR-06).
_NOT_THERE, _APART, _UNSURE = ("which are not the words there as NM read it: that reading can itself be wrong", "which do not stand together there",
                               "where the reading is uncertain")
#: And beside one that the advocate said in a rehearsal, or may have (CR-16).
_REHEARSED = {CERTAIN: "which was said in a rehearsal", IN_DOUBT: "which may have been said in a rehearsal"}
_DOUBTED = re.compile(rf"(?m)^.*\].*, (?:{'|'.join((_NOT_THERE, _APART, _UNSURE, *_REHEARSED.values()))})$")


def taken_as_given(trace: str) -> list[str]:
    """The inputs of a saved calculation that code did not find where they are said to be, or that a rehearsal alone writes, each with its source and
    with why."""
    return _DOUBTED.findall(trace)


def _incomplete(problem: str = "the inputs do not make a calculation") -> Failure:
    return Failure("handover.refused", kind="CalculationIncomplete", problem=problem,
                   remedy="Check the original operand and state the applicable rule or convention.")


def _copied(given: Any, called: str) -> Iterator[tuple[str, dict[str, Any]]]:
    """Each input that comes from a source, with what the model knows it by: 'trigger', 'operands 2', 'intervals 1 rate'."""
    if isinstance(given, dict) and "text" in given:
        yield called, given
    elif isinstance(given, dict):
        for name, one in given.items():
            yield from _copied(one, f"{called} {name}")
    elif isinstance(given, (list, tuple)):
        for place, one in enumerate(given, 1):
            yield from _copied(one, f"{called} {place}")


def _meaning(operand: dict[str, Any]) -> str | None:
    """What the model took the words to mean, for the trace to show beside them."""
    if "date" in operand:
        return in_words(date.fromisoformat(operand["date"]))
    if "unit" in operand:
        return f"{operand['number']} {operand['unit']}{'s' * (operand['number'] > 1)}"
    return str(operand["number"]) if "number" in operand else operand.get("figure")


def _value(operand: dict[str, Any]) -> Decimal:
    return Decimal(operand["figure"])


def _day(operand: dict[str, Any]) -> date:
    return date.fromisoformat(operand["date"])


def _round(value: Decimal, places: int, rounding: str) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding={"half_up": ROUND_HALF_UP, "half_even": ROUND_HALF_EVEN}[rounding])


def _input(sources: Sources, called: str, operand: dict[str, Any]) -> tuple[str, str]:
    """The source of one input, and the input as the trace gives it: its words, that source, and what the model took them to mean. Refused where the
    source has other words, and the model is told which input it is and where its words are."""
    kinds = INPUTS if operand.keys() & {"figure", "date"} else ORIGINALS
    text, named = " ".join(operand["text"].split()), [one for one in named_in(operand["source"]) if one[0] in kinds]
    if not text or len(text) > 2000 or not named:
        raise _incomplete(f"the words given for {called} do not come from a message, a paper or the law")
    [found] = sources.trace([(text, tuple(named))], originals=True)
    # What was said in a rehearsal can be tried in a sum, which then says so (CR-16).
    there = found.there or (found.rehearsed if found.rehearsed in named else None)
    elsewhere = found.elsewhere or ((found.rehearsed,) if found.rehearsed else ())
    if not there and elsewhere:
        raise _incomplete(f"the words given for {called} are not in {' or '.join(named)}. They are in {', '.join(elsewhere[:3])}. Name the one that you mean")
    if not there and (found.missing or not any(sources[one] for one in named)):
        raise _incomplete(f"the words given for {called} are in nothing that you have been given. Copy them exactly from the message, the paper or the law "
                          "that writes them")
    label, meaning = there or named[0], _meaning(operand)
    noted = (_UNSURE if (sources[label] or {}).get("unavailable") else _REHEARSED.get(sources.in_rehearsal(label)) or (
             None if there else _APART if found.runs_over else _NOT_THERE))
    return label, ", ".join(filter(None, (f"{text} [{label}]", meaning and meaning != text and f"taken to mean {meaning}", noted)))


class Calculations:
    def __init__(self, store):
        self._store = store
        for task in H50.tasks:
            setattr(self, task, H50.provides(task, self._make(task)))

    def _make(self, task):
        def calculate(*, account: str, matter: str, turn: str, hold: int, step: str, expected_revision: int, **inputs: Any):
            sources = Sources(self._store, {"account": account, "matter": matter})
            # CR-40 (the owner, 25 December 2026): first the words, each looked for in the source named for it, and only then the calculation.
            seen = [_input(sources, called, one) for name in H50.tasks[task].takes for called, one in _copied(inputs.get(name), name)]
            try:
                with localcontext() as context:
                    context.prec = 80
                    trace = getattr(self, "_" + task)(**inputs)
            except (InvalidOperation, ZeroDivisionError, OverflowError, ValueError):
                raise _incomplete() from None
            return self._store.save_calculation(
                account=account, matter=matter, turn=turn, hold=hold, step=step, expected_revision=expected_revision,
                trace="\n".join(["Inputs", *(words for _, words in seen), trace]), rests_on=[label for label, _ in seen if label.startswith("C")])
        return calculate

    @staticmethod
    def _arithmetic(*, operands, operation, rounding, places):
        if not 2 <= len(operands) <= 32:
            raise _incomplete()
        values = [_value(one) for one in operands]
        calculate, sign = {"sum": (operator.add, "+"), "subtract": (operator.sub, "-"),
                           "multiply": (operator.mul, "*"), "divide": (operator.truediv, "/")}[operation]
        result = reduce(calculate, values)
        return f"Ordered calculation: {' '.join([str(values[0]), *(f'{sign} {value}' for value in values[1:])])}. Final rounding {rounding} to {places} places. Result {_round(result, places, rounding)}."

    @staticmethod
    def _line_total(*, lines, rounding, places):
        if not 1 <= len(lines) <= 64:
            raise _incomplete()
        trace = []
        total = Decimal(0)
        for line in lines:
            quantity, price = _value(line["quantity"]), _value(line["price"])
            subtotal = quantity * price
            total += subtotal
            trace.append(f"{quantity} × {price} = {subtotal}")
        trace.append(f"Final rounding {rounding} to {places} places. Result {_round(total, places, rounding)}.")
        return "\n".join(trace)

    @staticmethod
    def _window(*, trigger, last, rule, include_trigger, excluded, shift, closed, first=None, calendar=None):
        start, a, number, unit = _day(trigger), first["number"] if first else 1, last["number"], last["unit"]
        if len(excluded) > 10000 or len(closed) > 10000:
            raise _incomplete()
        if excluded and unit in ("month", "year"):
            raise _incomplete("single days are left out only of a time counted in days or weeks")
        skipped, closures = set(map(_day, excluded)), set(map(_day, closed))
        if shift == "yes" and calendar is None:
            raise _incomplete()
        begins = start if include_trigger == "yes" else start + timedelta(days=1)

        def counted_day(left):
            day = begins
            while left := left - (day not in skipped):
                day += timedelta(days=1)
            return day

        # A month or a year ends as the board counts it, from the day before the first day counted.
        day = unadjusted = (counted_on(begins - timedelta(days=1), (number, unit)) if unit in ("month", "year")
                            else counted_day(number * (7 if unit == "week" else 1)))
        earliest = counted_day(a)
        if earliest > unadjusted:
            raise _incomplete("the window would end before it opens")
        span = f"Counted days {a} to {number}" if unit == "day" else f"Counted from day {a} for {number} {unit}{'s' * (number > 1)}"
        if shift == "yes":
            while day in closures:
                day += timedelta(days=1)
        return (f"Trigger {start}. Include trigger {include_trigger}. {span}. "
                f"Excluded dates {', '.join(map(str, sorted(skipped)))}. Unadjusted window {earliest} to {unadjusted}. Final window {earliest} to {day} under the supplied rule.")

    @staticmethod
    def _interest(*, principal, basis, rule, intervals, capitalise, rounding, places):
        amount, boundaries = _value(principal), set(map(_day, capitalise))
        if amount < 0 or not 1 <= len(intervals) <= 64 or len(boundaries) > 64:
            raise _incomplete()
        base, accrued, prior = amount, Decimal(0), None
        trace = []
        start_date = None
        for one in intervals:
            start, end, rate = _day(one["start"]), _day(one["end"]), _value(one["rate"])
            if end <= start or rate < 0 or (prior is not None and prior != start):
                raise _incomplete()
            start_date = start if start_date is None else start_date
            for boundary in sorted({end} | {point for point in boundaries if start < point < end}):
                days = (boundary - start).days
                interest = base * rate / Decimal(100) * days / Decimal(basis)
                accrued += interest
                trace.append(f"{start} to {boundary} (exclusive), {days} days, principal {base}, rate {rate}%, accrual {interest}")
                if boundary in boundaries:
                    base += accrued
                    accrued = Decimal(0)
                    trace.append(f"Capitalised on {boundary}, new principal {base}")
                start = boundary
            prior = end
        if any(not start_date < point <= prior for point in boundaries):
            raise _incomplete()
        total = base + accrued - amount
        trace.append(f"Actual/{basis}, final rounding {rounding} to {places} places. Interest {_round(total, places, rounding)}, total {_round(amount + total, places, rounding)}.")
        return "\n".join(trace)
