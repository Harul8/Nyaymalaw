"""H50 arithmetic. Legal conventions remain sourced inputs, selected by the investigator."""
from __future__ import annotations

import operator
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP, localcontext
from functools import reduce
from typing import Any

from nm.checks.cards import H50
from nm.shared.failures import Failure
from nm.shared.projection import counted_on, date_in_year, date_written, period_written, written_word_for_word

#: One amount or rate as papers write it: 10000, Rs. 4,85,000/-, 36.5%. Commas stand where India or the rest of the world puts them.
_AMOUNT = re.compile(r"(?:(?:Rs\.?|INR|₹)\s*)?(-?(?:\d{1,3}(?:,\d{2,3})*,\d{3}|\d+)(?:\.\d+)?)\s*(?:/-|%|per cent)?", re.IGNORECASE)


def _incomplete(problem: str = "the inputs do not make a calculation") -> Failure:
    return Failure("handover.refused", kind="CalculationIncomplete", problem=problem,
                   remedy="Check the original operand and state the applicable rule or convention.")


def _decimal(text: str) -> Decimal:
    found = _AMOUNT.fullmatch(text)
    if found is None or len(text) > 25:
        raise _incomplete("the words given for an amount or a rate are not that one figure alone")
    return Decimal(found[1].replace(",", ""))


def _date(original, operand: dict[str, Any]) -> date:
    text = original(operand)
    found = date_written(text) or (date_in_year(text, operand["year"]) if operand.get("year") else None)
    if found is None:
        raise _incomplete("the words given for a date do not write one full date. Where they leave out only its year, give the year that is meant beside them")
    return found


def _length(text: str) -> tuple[int, str]:
    """A length of time as a law or a paper writes it. A figure alone is a number of days."""
    found = (int(text), "day") if re.fullmatch(r"\d{1,5}", text) else period_written(text)
    if found is None or not 1 <= found[0] <= 10000:
        raise _incomplete("the words given for a length of time do not hold one plain number of days, weeks, months or years")
    return found


def _round(value: Decimal, places: int, rounding: str) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding={"half_up": ROUND_HALF_UP, "half_even": ROUND_HALF_EVEN}[rounding])


class Calculations:
    def __init__(self, store):
        self._store = store
        for task in H50.tasks:
            setattr(self, task, H50.provides(task, self._make(task)))

    def _make(self, task):
        def calculate(*, account: str, matter: str, turn: str, hold: int, step: str, expected_revision: int, **inputs: Any):
            seen = []

            def original(operand):
                found = self._store.resolve(account=account, matter=matter, label=operand["source"])
                text = operand["text"]
                if not text or len(text) > 2000 or found["points_to"] in ("NM's reply", "NM's question", "a dispute"):
                    raise _incomplete("an input does not come from a message, a paper or the law")
                if not written_word_for_word(text, found["words"]):
                    raise _incomplete("the words given for an input are not written in exactly those words in the source named")
                meant = f", its year taken to be {operand['year']}" if operand.get("year") and not date_written(text) else ""
                seen.append(f'{text} [{operand["source"]}]{meant}')
                return text

            try:
                with localcontext() as context:
                    context.prec = 80
                    trace = getattr(self, "_" + task)(original, **inputs)
            except (InvalidOperation, ZeroDivisionError, OverflowError, ValueError):
                raise _incomplete() from None
            return self._store.save_calculation(account=account, matter=matter, turn=turn, hold=hold, step=step,
                                                expected_revision=expected_revision, trace="Inputs\n" + "\n".join(seen) + "\n" + trace)
        return calculate

    @staticmethod
    def _arithmetic(original, *, operands, operation, rounding, places):
        if not 2 <= len(operands) <= 32:
            raise _incomplete()
        values = [_decimal(original(value)) for value in operands]
        calculate, sign = {"sum": (operator.add, "+"), "subtract": (operator.sub, "-"),
                           "multiply": (operator.mul, "*"), "divide": (operator.truediv, "/")}[operation]
        result = reduce(calculate, values)
        return f"Ordered calculation: {' '.join([str(values[0]), *(f'{sign} {value}' for value in values[1:])])}. Final rounding {rounding} to {places} places. Result {_round(result, places, rounding)}."

    @staticmethod
    def _line_total(original, *, lines, rounding, places):
        if not 1 <= len(lines) <= 64:
            raise _incomplete()
        trace = []
        total = Decimal(0)
        for line in lines:
            quantity, price = _decimal(original(line["quantity"])), _decimal(original(line["price"]))
            subtotal = quantity * price
            total += subtotal
            trace.append(f"{quantity} × {price} = {subtotal}")
        trace.append(f"Final rounding {rounding} to {places} places. Result {_round(total, places, rounding)}.")
        return "\n".join(trace)

    @staticmethod
    def _window(original, *, trigger, last, rule, include_trigger, excluded, shift, closed, first=None, calendar=None):
        start = _date(original, trigger)
        a, (number, unit) = _decimal(original(first)) if first else 1, _length(original(last))
        original(rule)
        if a != int(a) or not 1 <= a <= 10000 or len(excluded) > 10000 or len(closed) > 10000:
            raise _incomplete()
        if excluded and unit in ("month", "year"):
            raise _incomplete("single days are left out only of a time counted in days or weeks")
        skipped = {_date(original, one) for one in excluded}
        closures = {_date(original, one) for one in closed}
        if shift == "yes" and calendar is None:
            raise _incomplete()
        if calendar is not None:
            original(calendar)
        begins = start if include_trigger == "yes" else start + timedelta(days=1)

        def counted_day(left):
            day = begins
            while left := left - (day not in skipped):
                day += timedelta(days=1)
            return day

        # A month or a year ends as the board counts it, from the day before the first day counted.
        day = unadjusted = (counted_on(begins - timedelta(days=1), (number, unit)) if unit in ("month", "year")
                            else counted_day(number * (7 if unit == "week" else 1)))
        earliest = counted_day(int(a))
        if earliest > unadjusted:
            raise _incomplete("the window would end before it opens")
        span = f"Counted days {int(a)} to {number}" if unit == "day" else f"Counted from day {int(a)} for {number} {unit}{'s' * (number > 1)}"
        if shift == "yes":
            while day in closures:
                day += timedelta(days=1)
        return (f"Trigger {start}. Include trigger {include_trigger}. {span}. "
                f"Excluded dates {', '.join(map(str, sorted(skipped)))}. Unadjusted window {earliest} to {unadjusted}. Final window {earliest} to {day} under the supplied rule.")

    @staticmethod
    def _interest(original, *, principal, basis, rule, intervals, capitalise, rounding, places):
        amount = _decimal(original(principal))
        original(rule)
        boundaries = {_date(original, one) for one in capitalise}
        if amount < 0 or not 1 <= len(intervals) <= 64 or len(boundaries) > 64:
            raise _incomplete()
        base, accrued, prior = amount, Decimal(0), None
        trace = []
        start_date = None
        for one in intervals:
            start, end, rate = _date(original, one["start"]), _date(original, one["end"]), _decimal(original(one["rate"]))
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
