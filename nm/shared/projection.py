"""The exact words and identity of checked changes to a matter's standing."""
from __future__ import annotations

import json
import calendar
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from nm.shared import labels
from nm.shared.cards import group, many, one_of, optional, required, words
from nm.shared.outward import omission_note

#: DR-047: a reply is read independently three times at most in one turn, the first reading and two after corrections; Continue does not
#: renew them. After the third, the reply is shown with the reader's open objections.
READINGS = 3
#: An objection's weight. A fault to put right holds the reply and is shown in red; a point to add is shown in amber and holds nothing.
MUST, SHOULD = "must fix", "should add"
OBJECTION = group(
    weight=required(one_of(MUST, SHOULD), "must fix: a wrong date, section or fact, or a contrary authority not dealt with; should add: an "
                                          "angle or remedy not covered"),
    about=required(words(), "the point or passage it concerns, in words: the advocate never sees a source's label"),
    wrong=required(words(), "what is wrong or missing, and why, with each source named in words too"))
OBJECTIONS = required(many(OBJECTION),
                      "each open objection; none when the candidate stands; a gap the candidate already states is not an objection")
#: CR-06: the advocate reads these below the reply, whatever the independent reading made of the rest.
CHECK_LEFT = group(about=required(words(), "the point it concerns, as the reply has it"),
                   wrong=required(words(), "what is wrong with it, as the advocate is told"),
                   last_day=optional(group(day=required(words(), "its day"), purpose=required(words(), "what it is for")),
                                     "the last day it concerns, as the reply gives it: the board marks that beside the date"))
CHECKS_LEFT = optional(many(CHECK_LEFT), "what code's own checks were still certain of when the reply was shown")


def holds(decision: dict) -> bool:
    """Whether a reader's decision holds the candidate back: a fault to put right, or a hold that names no objection. A point to add alone
    never holds (DR-047)."""
    objections = decision.get("objections") or []
    return any(one["weight"] == MUST for one in objections) or (decision["outcome"] == "hold" and not objections)


def open_objections(decision: dict) -> list[dict]:
    """The objections a reply is shown with: those the reader gave, or its findings as one fault where it held and named none."""
    objections = [dict(one) for one in decision.get("objections") or []]
    if decision["outcome"] == "hold" and not objections:
        objections = [{"weight": MUST, "about": "NM's independent reading", "wrong": decision["findings"]}]
    return objections


def objections_text(objections: list[dict], released: bool) -> str:
    """The objections as words, for a download: faults first."""
    if not objections:
        return ""
    heading = ("Not cleared by NM's independent reading. These points are still open:" if released
               else "NM's independent reading suggests adding:")
    lines = [f"- {'Red' if one['weight'] == MUST else 'Amber'}: {one['about']}. {one['wrong']}"
             for one in sorted(objections, key=lambda one: one["weight"] != MUST)]
    return heading + "\n" + "\n".join(lines)


def folder_use_text(uses: list[dict] | None) -> str:
    if not uses:
        return ""
    return "**Personal folder guidance**\n\n" + "\n\n".join(
        f"Item {one['item']} · version {one['revision']}: {one['reason']}" for one in uses)


def _draft_parts(draft: dict) -> tuple[str, str]:
    before = [f"## {'Incomplete reviewed draft' if draft.get('omissions') else 'Reviewed draft'}: {draft['document']}", f"Intended audience: {draft['audience']}",
              draft["instrument"], "## Private notes for the advocate"]
    after = [f"**Open instructions:** {draft['blanks']}", f"**Prior positions:** {draft['conflicts']}"]
    if draft.get("omissions"):
        after.append("**Incomplete draft — required disclosure and risk**\n\n" + omission_note(draft))
    for conflict in draft.get("sworn_conflicts") or []:
        resolution = (f"Confirmation [{conflict['confirmation']}]" if conflict.get("confirmation") else "Awaiting confirmation")
        after.append(f"Sworn fact: {conflict['fact']} [{conflict['prior']}]. {resolution}.")
    if draft.get("previous"):
        after.extend((f"**Previous draft:** {draft['previous']}", f"**Changes:** {draft['changes']}",
                      f"**Affected checks:** {draft['checks']}"))
    return "\n\n".join(before) + "\n\n", "\n\n" + "\n\n".join(after)


def draft_preview(draft: dict, notes: str) -> str:
    """Bind the proposed instrument and its private review notes as one preview."""
    before, after = _draft_parts(draft)
    return before + notes + after


def draft_matches(draft: dict, words: str) -> bool:
    """Whether a response holds the draft exactly as it was handed in. Only what cannot wait may stand before it (FR-86)."""
    before, after = _draft_parts(draft)
    _, found, rest = words.partition(before)
    return bool(found) and rest.endswith(after) and len(rest) > len(after)


def candidate_fingerprint(key, matter: str, turn: str, revision: int, form: str, words: str,
                          projection: dict | None) -> str:
    fields = (matter, turn, str(revision), form, "advocate", words)
    if projection:
        fields += (json.dumps(projection, sort_keys=True, ensure_ascii=False),)
    return key.fingerprint(*fields)


def all_last_days(projection: dict | None) -> list[dict]:
    """Every last day that a reply puts on the board, each issue's first and then the matter's."""
    return [one for part in (*((projection or {}).get("issues") or []), projection or {}) for one in part.get("last_days") or []]


def projection_text(projection: dict | None) -> str:
    """The displayed board's proposed wording, including actual citations."""
    if not projection:
        return ""
    words = [f"Issue {issue.get('name') or issue.get('label')}: {issue['standing']}"
             for issue in projection.get("issues") or []]
    words.extend(point["reason"]+" "+point["action"] for point in projection.get("comparison") or [])
    words.extend(projection[key] for key in ("stage", "urgent", "next", "missing") if projection.get(key))
    words.extend(f"Last day {one['day']}: {one['purpose']}" for one in all_last_days(projection))
    return "\n\n".join(words)


#: Work that is always read in full, however little of it there is.
READ_IN_FULL = ("full advice", "chronology", "draft", "brief", "hearing note", "draft examination")
#: What a reader must have done itself for its reading to be a full one.
FULL_READING = {"search_the_library": "a search of the held law", "read_exactly": "an original opened and read exactly"}


def supplied_law(words: str, projection: dict | None) -> set[str]:
    """The labels of the supplied instruments that a response and its board cite."""
    return {label for point in labels.cited_in(words + "\n\n" + projection_text(projection)) for label in point.cites if label.startswith("S")}


def reads_the_whole(form: str, more: bool, parts: list[dict]) -> bool:
    """Whether this response ends work that the advocate already has in parts: its reading is the one that has all of it together (CR-18). A
    question ends its turn, and not the work."""
    return bool(parts) and not more and form != "question"


def read_in_full(form: str, words: str, projection: dict | None) -> bool:
    """Whether only a full independent reading can let this response stand: for what it is, for a day or a sum that code worked out in it,
    for supplied law that it cites, and for a comparison with earlier work."""
    return (form in READ_IN_FULL or "[C" in words + "\n\n" + projection_text(projection) or bool((projection or {}).get("comparison"))
            or bool(supplied_law(words, projection)))


def supplied_opened(tool: str, given: str, shown: tuple[str, ...] | list[str]) -> set[str]:
    """The supplied law that one look-up opened by its label, with whatever of the same instrument came with it."""
    named = json.loads(given).get("label") if tool == "read_exactly" else None
    return {label for label in shown if label.startswith("S")} if named in shown and named.startswith("S") else set()


def reading_lacks(mode: str, used: set[str], opened: set[str], form: str, words: str, projection: dict | None, *, whole: bool = False) -> list[str]:
    """What an independent reading still lacks before it can count for this response. The store holds to it, and the reader is told of it while
    it can still be done. `used` is each tool that gave the reader a whole answer, `opened` the supplied law it opened by its label, and `whole`
    whether it reads all of the work together, however short what ends it is. What was done makes a reading a full one, and not the name the
    reader gives it: told that its decision had to be in full mode, a reader that had searched, opened and rightly passed a short reply went on
    to ask for advice that nobody wanted (real run of 23 December 2026)."""
    if mode == "neutral" and not whole and not read_in_full(form, words, projection):
        return []
    return [*(said for tool, said in FULL_READING.items() if tool not in used),
            *(f"[{one}] opened and read exactly" for one in sorted(supplied_law(words, projection) - opened))]


# DR-018 as the owner revised it on 21 December 2026: the lead names each last day with the date it counts from and the period, both
# copied from the matter or the law, and code counts again. CR-06: where its count comes to another day, the lead is told at once, and the
# date is marked where that stays. What code cannot count is for the independent reader.
_MONTHS = {name: number for number, names in enumerate((("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"),
                                                        ("may",), ("june", "jun"), ("july", "jul"), ("august", "aug"),
                                                        ("september", "sep", "sept"), ("october", "oct"), ("november", "nov"),
                                                        ("december", "dec")), 1) for name in names}
_MONTH = "(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\.?"
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
#: What stands between a day and its month: 9 December, 9th day of December, 9-DEC.
_TO_MONTH = r"(?:\s*[./-]\s*|\s+(?:(?:day\s+)?of\s+)?)"
_DATES = ((re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)"), lambda m: (int(m[1]), int(m[2]), int(m[3]))),
          (re.compile(rf"(?<![\w]){_DAY}{_TO_MONTH}{_MONTH}(?:\s*[,./-]\s*|\s+)(\d{{4}})(?!\d)", re.I),
           lambda m: (int(m[3]), _MONTHS[m[2].lower()], int(m[1]))),
          # A year in two figures follows a month's name only behind a mark of its own: '10 December 12 noon' gives no year.
          (re.compile(rf"(?<![\w]){_DAY}{_TO_MONTH}{_MONTH}\s*[/'\u2019-]\s*(\d{{2}})(?!\d)", re.I),
           lambda m: (int(m[3]) + 2000, _MONTHS[m[2].lower()], int(m[1]))),
          (re.compile(rf"(?<![\w]){_MONTH}\s+{_DAY},?\s+(\d{{4}})(?!\d)", re.I), lambda m: (int(m[3]), _MONTHS[m[1].lower()], int(m[2]))),
          (re.compile(r"(?<![\d.\/-])(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4}|\d{2})(?![\d])"),
           lambda m: (int(m[3]) + (2000 if len(m[3]) == 2 else 0), int(m[2]), int(m[1]))))
#: A day and a month alone, as most people write and say a date.
_NO_YEAR = ((re.compile(rf"(?<![\w]){_DAY}{_TO_MONTH}{_MONTH}(?!\w)", re.I), lambda m: (None, _MONTHS[m[2].lower()], int(m[1]))),
            (re.compile(rf"(?<![\w]){_MONTH}\s+{_DAY}(?!\w)", re.I), lambda m: (None, _MONTHS[m[1].lower()], int(m[2]))))
#: A day alone, as people say it of a month that both sides know: 'on the 17th'. Only with its ending: a bare figure can be anything.
_DAY_ALONE = (re.compile(r"(?<![\w.,/-])(\d{1,2})(?:st|nd|rd|th)(?!\w)", re.I), lambda m: (None, None, int(m[1])))
#: A month's name with no day beside it. 'may' in small letters is mostly the other word.
_MONTH_ALONE = (re.compile(rf"(?<!\w)(?!may(?!\w)){_MONTH}(?!\w)|(?<!\w)(?-i:May|MAY)(?!\w)", re.I),
                lambda m: (None, _MONTHS[(m[1] or "may").lower()], None))
#: Why some words alone settle no day: they leave it open, which is for those who have the whole matter in view, or they name another one.
OPEN, AGAINST = "open", "against"
_ONES = {word: number for number, word in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                                    "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {word: number * 10 for number, word in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_UNITS = {"day": "day", "days": "day", "week": "week", "weeks": "week", "month": "month", "months": "month", "year": "year", "years": "year"}


def date_written(text: str) -> date | None:
    """The one date a piece of text gives, in any common way of writing it (Indian day-first for figures), or None."""
    found = set()
    for pattern, parts in _DATES:
        for match in pattern.finditer(text):
            year, month, day = parts(match)
            if not (1 <= year and 1 <= month <= 12 and 1 <= day <= calendar.monthrange(year, month)[1]):
                return None
            found.add(date(year, month, day))
    return found.pop() if len(found) == 1 else None


def days_as_kept(given: Any) -> Any:
    """What a model handed in, with the day of each last day in the one form that NM keeps, in whatever common way it was written there. What
    it gives there over and above, a source beside the purpose or a second place to count from, is left out rather than sent back."""
    if isinstance(given, list):
        return [days_as_kept(one) for one in given]
    if not isinstance(given, dict):
        return given
    kept = {name: days_as_kept(one) for name, one in given.items()}
    if not {"day", "period"} <= kept.keys():
        return kept
    if isinstance(kept["day"], str) and (found := date_written(kept["day"])):
        kept["day"] = found.isoformat()
    if isinstance(kept.get("purpose"), str):
        kept["purpose"] = labels.left_out(kept["purpose"])
    if kept.get("start") and kept.get("after"):
        kept["after"] = None
    return kept


def _found(text: str, ways: tuple) -> Iterator[tuple[str, tuple[int | None, int | None, int | None]]]:
    """What a piece of text writes in any of these ways: its words, and the year, the month and the day, as far as they give them."""
    for pattern, parts in ways:
        yield from ((one[0], parts(one)) for one in pattern.finditer(text))
        text = pattern.sub(" ", text)


def _named(text: str) -> list[tuple[int | None, int | None, int | None]]:
    """Each date, day or month that a piece of text names, once, as far as it names it: a year, a month and a day."""
    return list(dict.fromkeys(parts for _, parts in _found(text, (*_DATES, *_NO_YEAR, _DAY_ALONE, _MONTH_ALONE))))


def dates_in(text: str) -> list[str]:
    """Each date that a piece of text writes with its day and its month, as it stands there."""
    return list(dict.fromkeys(words for words, _ in _found(text, (*_DATES, *_NO_YEAR))))


def can_name(text: str, day: str) -> bool:
    """Whether a piece of text names this day, or names a part of it and nothing against it: 2 November 2026 is 02.11.2026, and can be 'the 2nd'
    or 'in November'. Which day such words mean is for those who have the whole matter in view."""
    return any(all(None in both or both[0] == both[1] for both in zip(one, asked, strict=True)) for asked in _named(day) for one in _named(text))


def date_meant(text: str, days: list[date]) -> tuple[date | None, str]:
    """The first of these days that a piece of text can mean where it does not write one full date, and what it leaves out; or None, and
    whether the words leave the day open or speak against all of these. What such words mean, 'the 17th' or 'yesterday', is read by the lead
    and by the independent reader, who have the whole matter. Code has these few words alone, and has it said what they leave out."""
    named = _named(text)
    can_be = [day for day in days if not named or any(all(part in (None, own) for part, own in zip(one, (day.year, day.month, day.day), strict=True))
                                                      for one in named)]
    if not can_be:
        return None, AGAINST if named and days else OPEN
    if len(named) > 1 or named and named[0][2] is None:
        return None, OPEN
    return can_be[0], ("the date itself is not written there, and this is how NM reads those words" if not named else
                       "its month and year are not written there" if named[0][1] is None else "its year is not written there")


def _starts(length: tuple[int, str], last: date) -> list[date]:
    """Each day from which a period comes to this last day: one, but where the end of a month takes in more."""
    number, unit = length
    if unit in ("day", "week"):
        first = last.toordinal() - number * (7 if unit == "week" else 1)
        return [date.fromordinal(first)] if first >= 1 else []
    months = last.year * 12 + last.month - 1 - number * (12 if unit == "year" else 1)
    year, month = months // 12, months % 12 + 1
    days = range(calendar.monthrange(year, month)[1], 0, -1) if year >= 1 else ()
    return [date(year, month, day) for day in days if counted_on(date(year, month, day), length) == last]


def _number(tokens: list[str]) -> int | None:
    if len(tokens) == 1 and tokens[0].isdigit():
        return int(tokens[0])
    if tokens in (["a"], ["an"]):
        return 1
    total = current = 0
    for token in tokens:
        if token in _ONES:
            current += _ONES[token]
        elif token in _TENS:
            current += _TENS[token]
        elif token == "hundred" and current:
            current *= 100
        elif token != "and":
            return None
    total += current
    return total or None


#: A number below a thousand in words, as people write one: 'four', 'twenty-five', 'one hundred and twenty'.
_IN_WORDS = re.compile(rf"(?:(?:{'|'.join(list(_ONES)[1:10])})\s+hundred(?:\s+(?:and\s+)?(?=\w)|$))?"
                       rf"(?:(?:{'|'.join(_TENS)})(?:[\s-]+(?:{'|'.join(list(_ONES)[1:10])}))?|{'|'.join(sorted(list(_ONES)[1:], key=len, reverse=True))})?", re.I)


def number_written(text: str) -> int | None:
    """The number that a piece of text writes in words, where it writes nothing else, or None."""
    text = text.strip()
    return _number(re.findall(r"[a-z]+", text.lower())) if text and _IN_WORDS.fullmatch(text) else None


def full_dates_in(text: str) -> list[tuple[date, int, int]]:
    """Each full date that a text writes, in its order, with where it begins and ends."""
    found = []
    for pattern, parts in _DATES:
        for match in pattern.finditer(text):
            year, month, day = parts(match)
            if year and 1 <= month <= 12 and 1 <= day <= calendar.monthrange(year, month)[1]:
                found.append((date(year, month, day), match.start(), match.end()))
        text = pattern.sub(lambda one: " " * len(one[0]), text)
    return sorted(found, key=lambda one: one[1])


def period_written(text: str) -> tuple[int, str] | None:
    """The one period a piece of text gives, such as 'fifteen days', '30 days' or 'one month', or None. Clear or working days are not
    a plain count, so code leaves them to the advocate."""
    tokens = re.findall(r"\d+|[a-z]+", text.lower())
    if {"clear", "working", "business"} & set(tokens):
        return None
    found = set()
    for place, token in enumerate(tokens):
        if token not in _UNITS:
            continue
        end = place - (1 if place and tokens[place - 1] == "calendar" else 0)
        if end and tokens[end - 1].isdigit() and end > 1 and _number(tokens[end - 2:end - 1]) == int(tokens[end - 1]):
            end -= 1  # 'fifteen (15) days'
        start = end
        while start and (tokens[start - 1] in _ONES or tokens[start - 1] in _TENS or tokens[start - 1] in ("hundred", "and")
                         or (start == end and (tokens[start - 1].isdigit() or tokens[start - 1] in ("a", "an")))):
            start -= 1
            if tokens[start].isdigit() or tokens[start] in ("a", "an"):
                break
        while start < end and tokens[start] == "and":
            start += 1
        number = _number(tokens[start:end]) if start < end else None
        if number is None or number > 10000:
            return None
        found.add((number, _UNITS[token]))
    return found.pop() if len(found) == 1 else None


#: The weekdays, by which a last day is often told.
_WEEKDAY = re.compile(r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b", re.I)


def gives_time_or_figure(text: str) -> bool:
    """Whether a text gives a figure, a weekday or a length of time, in figures or words."""
    return any(one.isdecimal() for one in text) or bool(_WEEKDAY.search(text)) or any(
        period_written(one) for one in re.split(r"[.,;:!?\n]", text))


def dates_named(text: str) -> set[tuple[int, int]]:
    """Each date that a text names by a day and a month, in any common way of writing it."""
    return {(month, day) for _, month, day in _named(text) if month and day}


def counted_on(start: date, period: tuple[int, str]) -> date:
    """The last day of a period that begins after the day it counts from (the first day left out, General Clauses Act s.9). A month
    ends on the same date of the later month, or that month's last day where it has no such date."""
    number, unit = period
    if unit in ("day", "week"):
        return start + timedelta(days=number * (7 if unit == "week" else 1))
    months = start.month - 1 + number * (12 if unit == "year" else 1)
    year, month = start.year + months // 12, months % 12 + 1
    following = date(year + (month == 12), month % 12 + 1, 1)
    return date(year, month, min(start.day, (following - timedelta(days=1)).day))


@dataclass(frozen=True)
class Count:
    """What code's own count makes of one last day: its working in plain words, and what does not fit."""
    working: str
    #: The day that the count comes to, where that is not the day given (CR-06: of that code is certain).
    gives: date | None = None
    #: Why code cannot count this one, which is no fault in it.
    doubt: str | None = None
    #: What the words given for its start leave out, where the count took that from the day given. It then comes to that day whichever day it
    #: is, so the count proves nothing of it, and the independent reader is told so.
    assumed: str | None = None


def last_days_counted(days: list[dict]) -> list[Count]:
    """Code's own count of each last day in one list, in its order. One that code cannot count leaves the others as they are."""
    counted: list[Count] = []
    for one in days:
        counted.append(_count(one, days, counted))
    return counted


def _count(one: dict, days: list[dict], earlier: list[Count]) -> Count:
    period, start, after = one["period"]["text"].strip(), one.get("start"), one.get("after")
    length, last = period_written(period), date_written(one["day"])
    given = " and ".join(f"\u201c{part}\u201d" for part in (period, *([start["text"].strip()] if start else [])))

    def uncounted(why: str) -> Count:
        return Count(f"Worked out from {given}", doubt=why)
    if length is None:
        return uncounted("its period is not one plain number of days, weeks, months or years")
    if last is None:
        return uncounted("no such day exists")
    left_out = ""
    if start:
        begins, left_out = _start(start["text"], length, last)
        if begins is None:
            return uncounted("the words given for its start do not settle the one date that it counts from")
        begun = f" ({left_out})" if left_out else ""
    elif after and after <= len(earlier):
        before = earlier[after - 1].gives or date_written(days[after - 1]["day"])
        if before is None:
            return uncounted("the last day that it follows is no day")
        begins, begun = before + timedelta(days=1), f", the day after the last day to {days[after - 1]['purpose'].strip().rstrip('.')}"
    else:
        return uncounted("it names neither a date to count from nor an earlier last day in the same list")
    day = counted_on(begins, length)
    return Count(f"{period[:1].upper()}{period[1:]} counted from {begins.day} {begins:%B %Y}{begun}, that day itself left out", None if day == last else day,
                 assumed=f"NM took the date that it counts from, {begins.day} {begins:%B %Y}, back from this last day itself, since {left_out}. So that the count "
                         "comes out shows nothing. Work out from the whole matter which date is meant, and whether the last day is right"
                         if left_out and day == last else None)


def _start(text: str, length: tuple[int, str], last: date) -> tuple[date | None, str]:
    """The day that a period counts from by the words given for it, and what they leave out. What is left out is taken from the last day
    given; where the one date that they name cannot give that day, it is taken as near to it as they allow."""
    if written := date_written(text):
        return written, ""
    begins, left_out = date_meant(text, _starts(length, last))
    if left_out == AGAINST:
        near = _starts(length, last)[0].toordinal()
        around = sorted((date.fromordinal(one) for one in range(max(1, near - 366), near + 367)), key=lambda one: abs(counted_on(one, length) - last))
        begins, left_out = date_meant(text, around)
    return begins, left_out
