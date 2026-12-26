"""Which High Court serves a State, and from when to when: one table, for people to check.

A court is added by its line here and its judgments in the library, and nothing else has to change. The library keeps the year of a judgment and not its
day, so in a year in which one court took over from another both count. Only the changes since 2000 are here. An older one needs its own line when the
judgments of the court that served the State before are held.
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import NamedTuple

SUPREME = "Supreme Court of India"
#: It has the name of today's court of Andhra Pradesh, and the year of a judgment says which of the two gave it.
COMMON = "High Court of Andhra Pradesh (common to Telangana and Andhra Pradesh until 31 December 2018)"


class Line(NamedTuple):
    state: str
    court: str
    #: The first and the last day on which the court served the State, or as much of it as is certain. Nothing: since before this table, or to this day.
    since: str = ""
    until: str = ""

    @property
    def years(self) -> tuple[int, int]:
        return int(self.since[:4] or 0), int(self.until[:4] or 9999)


TABLE = (
    Line("Andaman and Nicobar Islands", "High Court at Calcutta"),
    Line("Andhra Pradesh", COMMON, until="2018-12-31"),
    Line("Andhra Pradesh", "High Court of Andhra Pradesh", since="2019-01-01"),
    Line("Arunachal Pradesh", "Gauhati High Court"),
    Line("Assam", "Gauhati High Court"),
    Line("Bihar", "High Court of Judicature at Patna"),
    Line("Chandigarh", "High Court of Punjab and Haryana"),
    Line("Chhattisgarh", "High Court of Madhya Pradesh", until="2000-10-31"),
    Line("Chhattisgarh", "High Court of Chhattisgarh", since="2000-11-01"),
    Line("Dadra and Nagar Haveli and Daman and Diu", "High Court of Judicature at Bombay"),
    Line("Delhi", "High Court of Delhi"),
    Line("Goa", "High Court of Judicature at Bombay"),
    Line("Gujarat", "High Court of Gujarat"),
    Line("Haryana", "High Court of Punjab and Haryana"),
    Line("Himachal Pradesh", "High Court of Himachal Pradesh"),
    Line("Jammu and Kashmir", "High Court of Jammu and Kashmir and Ladakh"),
    Line("Jharkhand", "High Court of Judicature at Patna", until="2000-11-14"),
    Line("Jharkhand", "High Court of Jharkhand", since="2000-11-15"),
    Line("Karnataka", "High Court of Karnataka"),
    Line("Kerala", "High Court of Kerala"),
    Line("Ladakh", "High Court of Jammu and Kashmir and Ladakh"),
    Line("Lakshadweep", "High Court of Kerala"),
    Line("Madhya Pradesh", "High Court of Madhya Pradesh"),
    Line("Maharashtra", "High Court of Judicature at Bombay"),
    Line("Manipur", "Gauhati High Court", until="2013-03"),
    Line("Manipur", "High Court of Manipur", since="2013-03"),
    Line("Meghalaya", "Gauhati High Court", until="2013-03"),
    Line("Meghalaya", "High Court of Meghalaya", since="2013-03"),
    Line("Mizoram", "Gauhati High Court"),
    Line("Nagaland", "Gauhati High Court"),
    Line("Odisha", "High Court of Orissa"),
    Line("Puducherry", "High Court of Judicature at Madras"),
    Line("Punjab", "High Court of Punjab and Haryana"),
    Line("Rajasthan", "High Court of Judicature for Rajasthan"),
    Line("Sikkim", "High Court of Sikkim"),
    Line("Tamil Nadu", "High Court of Judicature at Madras"),
    Line("Telangana", COMMON, until="2018-12-31"),
    Line("Telangana", "High Court for the State of Telangana", since="2019-01-01"),
    Line("Tripura", "Gauhati High Court", until="2013-03"),
    Line("Tripura", "High Court of Tripura", since="2013-03"),
    Line("Uttar Pradesh", "High Court of Judicature at Allahabad"),
    Line("Uttarakhand", "High Court of Judicature at Allahabad", until="2000-11-08"),
    Line("Uttarakhand", "High Court of Uttarakhand", since="2000-11-09"),
    Line("West Bengal", "High Court at Calcutta"),
)
#: The names that the library files a court's judgments under, where they are not its name above.
FILED = {COMMON: ("High Court of Andhra Pradesh", "Andhra HC (Pre-Telangana)")}

#: The States and Union Territories, as a search names them.
STATES = tuple(dict.fromkeys(line.state for line in TABLE))


def court_of(filed: str, year: int) -> str | None:
    """The court that gave a judgment, by the name that the library files it under and by its year. None, where no line has a court of that name then."""
    named = filed.casefold()
    if named == SUPREME.casefold():
        return SUPREME
    return next((line.court for line in TABLE if named in map(str.casefold, FILED.get(line.court, (line.court,)))
                 and line.years[0] <= year <= line.years[1]), None)


def serving(states: Iterable[str]) -> dict[str, tuple[int, int]]:
    """The High Courts that serve these States, those of today first and then those that did before, each with the years in which it served one of them."""
    lines = sorted((line for state in dict.fromkeys(states) for line in TABLE if line.state == state), key=lambda line: bool(line.until))
    found: dict[str, tuple[int, int]] = {}
    for line in lines:
        first, last = found.get(line.court, line.years)
        found[line.court] = min(first, line.years[0]), max(last, line.years[1])
    return found


def when(court: str, states: Iterable[str]) -> str:
    """Since when, or until when, a court serves one of these States, in words. Nothing, where the table has no such day, or its name says it."""
    states = set(states)
    its = [line for line in TABLE if line.court == court and line.state in states]
    since, until = ({getattr(line, one) for line in its} for one in ("since", "until"))
    said = " ".join([*(["since " + _said(min(since))] if its and "" not in since else []), *(["until " + _said(max(until))] if its and "" not in until else [])])
    return "" if said in court else said


def _said(day: str) -> str:
    whole = date.fromisoformat(day + "-01" * (day.count("-") == 1))
    return f"{whole.day} {whole:%B %Y}" if day.count("-") == 2 else f"{whole:%B %Y}"
