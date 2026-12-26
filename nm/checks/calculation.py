"""H50 arithmetic. Legal conventions remain sourced inputs, selected by the investigator."""
from __future__ import annotations

import operator
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP, localcontext
from functools import reduce
from typing import Any

from nm.checks.cards import H50, ORIGINALS
from nm.checks.sources import Sources
from nm.shared.failures import Failure
from nm.shared.labels import named_in
from nm.shared.projection import AGAINST, counted_on, date_meant, date_written, number_written, period_written

#: One amount or rate as papers write it: 10000, Rs. 4,85,000/-, 36.5%, Rs. 5 lakh. Commas stand where India or the rest of the world puts them.
_COMMAS = r"\d{1,3}(?:,\d{2,3})*,\d{3}(?:\.\d+)?"
_FIGURE = rf"-?(?:{_COMMAS}|\d+(?:\.\d+)?)"
_MANY = {"hundred": 2, "thousand": 3, "k": 3, "lakh": 5, "lakhs": 5, "lac": 5, "lacs": 5, "l": 5, "million": 6, "millions": 6, "mn": 6, "m": 6,
         "crore": 7, "crores": 7, "cr": 7, "crs": 7, "billion": 9, "billions": 9, "bn": 9}
_TIMES = rf"(?:\s*(?P<times>{'|'.join(sorted(_MANY, key=len, reverse=True))})\b)?"
_RATE = r"\s*(?:/-|%|per\s?cent\b)"
_ALONE = re.compile(rf"(?:(?:Rs\.?|INR|₹)\s*)?(?P<figure>{_FIGURE})(?:{_RATE})?{_TIMES}", re.IGNORECASE)
#: Among other words a figure is an amount or a rate only where it is written as one: a year, a clause and "the 5th" are neither.
_AMONG = re.compile(rf"(?:Rs\.?|INR|₹)\s*(?P<figure>{_FIGURE})(?![\w,.]*\d){_TIMES}|(?<![\w.,])(?P<rate>\d+(?:\.\d+)?){_RATE}|"
                    rf"(?<![\w.,])(?P<commas>{_COMMAS})(?!,?\d){_TIMES.replace('times', 'more')}", re.IGNORECASE)


#: What may stand straight after an amount and carry it on: a smaller part of the same amount, "2 crore 50 lakh", which is added to it; or
#: something that leaves the figure read so far only a part of the amount, or one end of a range, which code does not guess at.
_UNIT = "|".join(sorted((one for one in _MANY if len(one) > 1), key=len, reverse=True))
_NEXT_PART = re.compile(rf"\s*(?P<joined>,|and\b|&)?\s*(?P<figure>\d+(?:\.\d+)?)\s*(?P<times>{_UNIT})\b", re.IGNORECASE)
_IN_WORDS = "|".join("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen "
                     "twenty thirty forty fifty sixty seventy eighty ninety".split())
_GOES_ON = re.compile(rf"\s*(?:[¼½¾]|(?:{_UNIT}|arab|kharab|trillion)\b|(?:and\s+)?(?:a\s+)?(?:half|quarter)\b|and\s+three[\s-]quarters\b|"
                      rf"(?:,|and\b|&)?\s*\d+\s*(?:paise|paisa|ps)\b|[-\u2010-\u2015]\s*(?:Rs\.?|INR|₹)?\s*\d|"
                      rf"(?:to|or)\s+(?:Rs\.?|INR|₹)?\s*{_FIGURE}\s*(?:{_UNIT})\b|"
                      rf"(?:,|and\b|&)?\s*(?:(?:{_IN_WORDS})[\s-]+(?:and\s+)?)+(?:{_UNIT})\b)", re.IGNORECASE)
_STRAIGHT_AFTER = re.compile(r"\s*\d")
#: What may still close the words of an amount: "only", "/-", a bracket or a stop.
_NOTHING_MORE = re.compile(r"[\s/().,;:-]*(?:only\b[\s/().,;:-]*)?", re.IGNORECASE)


#: What the trace says beside an input that code took as it was given, since it could not check it by itself (CR-06).
_TAKEN, _NOT_THERE, _APART, _UNSURE = ("taken to mean", "which are not the words there as NM read it: that reading can itself be wrong",
                                      "which do not stand together there", "where the reading is uncertain")
_AS_GIVEN = re.compile(rf"(?m)^.*\], (?:{_TAKEN}|{_NOT_THERE}|{_APART}|{_UNSURE}).*$")


def taken_as_given(trace: str) -> list[str]:
    """The inputs of a saved calculation that are for the independent reader to check, each with its source and with why."""
    return _AS_GIVEN.findall(trace)


def _incomplete(problem: str = "the inputs do not make a calculation") -> Failure:
    return Failure("handover.refused", kind="CalculationIncomplete", problem=problem,
                   remedy="Check the original operand and state the applicable rule or convention.")


def amounts_in(text: str) -> list[tuple[Decimal, int, int]]:
    """Each sum of money that a text writes, with where it begins and ends. Empty where one of them goes on in a way that code cannot add up."""
    found, end = [], 0
    for one in _AMONG.finditer(text):
        parts = one.groupdict()
        if one.start() < end or parts.get("rate"):
            continue
        figure, times = parts["figure"] or parts["commas"], parts.get("times") or parts.get("more")
        amount = Decimal(figure.replace(",", "")) * 10 ** (_MANY[times.casefold()] if times else 0)
        if (read := _whole(amount, times, text[one.end():])) is None:
            return []
        whole, rest = read
        end = len(text) - len(rest)
        found.append((whole, one.start(), end))
    return found


def _decimal(text: str) -> Decimal:
    """The one amount or rate that a piece of text gives. Which one is meant, where it gives two, is not for code to choose."""
    if (in_words := number_written(text)) is not None:
        return Decimal(in_words)
    alone = _ALONE.fullmatch(text.strip())
    amounts = set()
    for one in [alone] if alone else _AMONG.finditer(text):
        parts = one.groupdict()
        figure, times = parts["figure"] or parts.get("rate") or parts.get("commas"), parts.get("times") or parts.get("more")
        amount = Decimal(figure.replace(",", "")) * 10 ** (_MANY[times.casefold()] if times else 0)
        amounts.add(amount if alone else _carried_on(amount, times, text[one.end():]))
    if len(amounts) != 1 or len(text) > 2000:
        raise _incomplete("the words given for an amount or a rate do not write exactly one")
    return amounts.pop()


def _carried_on(amount: Decimal, times: str | None, rest: str) -> Decimal:
    if (read := _whole(amount, times, rest)) is None:
        raise _incomplete("the words given for an amount or a rate do not write exactly one: they go on after the first figure, with more of it or with "
                          "another amount. Give the words of the one amount alone, written in figures")
    return read[0]


def _whole(amount: Decimal, times: str | None, rest: str) -> tuple[Decimal, str] | None:
    """An amount with the smaller parts that stand straight after it, and what is left after them: Rs. 2 crore 50 lakh is one amount. None where
    what follows shows that the figure read so far is not the whole of it: taken alone it was counted short, with nothing to say so. None too
    where a comma or an "and" joins the parts and more is said after them: "Rs. 2 crore, 50 lakh of it in cash" is no 2.5 crore."""
    joined = False
    while times and (part := _NEXT_PART.match(rest)):
        more, unit = Decimal(part["figure"]) * 10 ** _MANY[part["times"].casefold()], 10 ** _MANY[times.casefold()]
        if more >= unit:
            break
        amount, times, rest, joined = amount + more, part["times"], rest[part.end():], joined or bool(part["joined"])
    if joined and not _NOTHING_MORE.fullmatch(rest) or _GOES_ON.match(rest) or times and (_NEXT_PART.match(rest) or _STRAIGHT_AFTER.match(rest)):
        return None
    return amount, rest


def _date(original, operand: dict[str, Any]) -> date:
    text = original(operand)
    found, meant = date_written(text), date_written(operand.get("meant") or "")
    if found is None and meant is None:
        raise _incomplete("the words given for a date do not write one full date. Where they leave part of it out, give the whole date that is meant beside them")
    if found is None and date_meant(text, [meant])[1] == AGAINST:
        raise _incomplete("the words given for a date speak against the date they are said to mean")
    # What they leave open is for the one who has the whole matter in view, and the trace says how it was taken (CR-06).
    return found or meant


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
            seen, sources = [], Sources(self._store, {"account": account, "matter": matter})

            def original(operand):
                text, named = operand["text"], [one for one in named_in(operand["source"]) if one[0] in ORIGINALS]
                if not text.strip() or len(text) > 2000 or not named:
                    raise _incomplete("an input does not come from a message, a paper or the law")
                [found] = sources.trace([(text, tuple(named))], originals=True)
                label = found.there or next(iter(found.elsewhere), None)
                if label is None and (found.missing or not any(sources[one] for one in named)):
                    raise _incomplete("the words given for an input are in nothing that you have been given")
                meant, label = None if date_written(text) else date_written(operand.get("meant") or ""), label or named[0]
                noted = (_UNSURE if (sources[label] or {}).get("unavailable") else None if found.there or found.elsewhere else
                         _APART if found.runs_over else _NOT_THERE)
                seen.append(", ".join(filter(None, (f"{text} [{label}]", meant and f"{_TAKEN} {meant.day} {meant:%B %Y}", noted))))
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
