"""The exact words and identity of checked changes to a matter's standing."""
from __future__ import annotations

import json
import calendar
import re
from datetime import date, timedelta
from typing import Any

from nm.shared import labels
from nm.shared.cards import group, many, one_of, required, words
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


def with_note(draft: dict | None, words: str, note: str) -> str:
    """The response with a note added to what NM says, ahead of a draft's private notes, so the draft still matches it."""
    if not draft:
        return words + "\n\n" + note
    after = _draft_parts(draft)[1]
    return words[:-len(after)] + "\n\n" + note + after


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


def projection_text(projection: dict | None) -> str:
    """The displayed board's proposed wording, including actual citations."""
    if not projection:
        return ""
    words = [f"Issue {issue.get('name') or issue.get('label')}: {issue['standing']}"
             for issue in projection.get("issues") or []]
    words.extend(point["reason"]+" "+point["action"] for point in projection.get("comparison") or [])
    words.extend(projection[key] for key in ("stage", "urgent", "next", "missing") if projection.get(key))
    days = [one for issue in projection.get("issues") or [] for one in issue.get("last_days") or []] + list(projection.get("last_days") or [])
    words.extend(f"Last day {one['day']}: {one['purpose']}" for one in days)
    return "\n\n".join(words)


#: Work that is always read in full, however little of it there is.
READ_IN_FULL = ("full advice", "chronology", "draft", "brief", "hearing note", "draft examination")
#: What a reader must have done itself for its reading to be a full one.
FULL_READING = {"search_the_library": "a search of the held law", "read_exactly": "an original opened and read exactly"}


def supplied_law(words: str, projection: dict | None) -> set[str]:
    """The labels of the supplied instruments that a response and its board cite."""
    return {label for point in labels.cited_in(words + "\n\n" + projection_text(projection)) for label in point.cites if label.startswith("S")}


def read_in_full(form: str, words: str, projection: dict | None) -> bool:
    """Whether only a full independent reading can let this response stand: for what it is, for a day or a sum that code worked out in it,
    for supplied law that it cites, and for a comparison with earlier work."""
    return (form in READ_IN_FULL or "[C" in words + "\n\n" + projection_text(projection) or bool((projection or {}).get("comparison"))
            or bool(supplied_law(words, projection)))


def supplied_opened(tool: str, given: str, shown: tuple[str, ...] | list[str]) -> set[str]:
    """The supplied law that one look-up opened by its label, with whatever of the same instrument came with it."""
    named = json.loads(given).get("label") if tool == "read_exactly" else None
    return {label for label in shown if label.startswith("S")} if named in shown and named.startswith("S") else set()


def reading_lacks(mode: str, used: set[str], opened: set[str], form: str, words: str, projection: dict | None) -> list[str]:
    """What an independent reading still lacks before it can count for this response. The store holds to it, and the reader is told of it while
    it can still be done. `used` is each tool that gave the reader a whole answer, `opened` the supplied law it opened by its label. What was
    done makes a reading a full one, and not the name the reader gives it: told that its decision had to be in full mode, a reader that had
    searched, opened and rightly passed a short reply went on to ask for advice that nobody wanted (real run of 23 December 2026)."""
    if mode == "neutral" and not read_in_full(form, words, projection):
        return []
    return [*(said for tool, said in FULL_READING.items() if tool not in used),
            *(f"[{one}] opened and read exactly" for one in sorted(supplied_law(words, projection) - opened))]


# DR-018 as the owner revised it on 21 December 2026: the lead names each last day with the date it counts from and the period, both
# copied from the matter or the law, and code counts again. A last day code's own count does not reach is refused.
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
_NO_YEAR = ((re.compile(rf"(?<![\w]){_DAY}{_TO_MONTH}{_MONTH}(?!\w)", re.I), lambda m: (_MONTHS[m[2].lower()], int(m[1]))),
            (re.compile(rf"(?<![\w]){_MONTH}\s+{_DAY}(?!\w)", re.I), lambda m: (_MONTHS[m[1].lower()], int(m[2]))))
#: A day alone, as people say it of a month that both sides know: 'on the 17th'. Only with its ending: a bare figure can be anything.
_DAY_ALONE = re.compile(r"(?<![\w.,/-])(\d{1,2})(?:st|nd|rd|th)(?!\w)", re.I)
#: A month's name with no day beside it. 'may' in small letters is mostly the other word.
_MONTH_ALONE = re.compile(rf"(?<!\w)(?!may(?!\w)){_MONTH}(?!\w)|(?<!\w)(?-i:May|MAY)(?!\w)", re.I)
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
    """What a model handed in, with the day of each last day in the one form that NM keeps, in whatever common way it was written there."""
    if isinstance(given, list):
        return [days_as_kept(one) for one in given]
    if not isinstance(given, dict):
        return given
    kept = {name: days_as_kept(one) for name, one in given.items()}
    found = date_written(kept["day"]) if {"day", "period"} <= kept.keys() and isinstance(kept["day"], str) else None
    return kept | {"day": found.isoformat()} if found else kept


def date_in_year(text: str, year: int) -> date | None:
    """The one day and month a piece of text gives with no year, in the year that is meant; or None."""
    found = {parts(match) for pattern, parts in _NO_YEAR for match in pattern.finditer(text)}
    if len(found) != 1 or not 1 <= year <= 9999:
        return None
    month, day = found.pop()
    return date(year, month, day) if 1 <= day <= calendar.monthrange(year, month)[1] else None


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


def _start_read(text: str, length: tuple[int, str], day: str) -> tuple[date | None, str]:
    """The day a period runs from, where the words quoted for it do not write one full date, and what they leave out; or None. What such words
    mean, 'the 17th' or 'yesterday', the lead reads from the whole matter when it gives the last day, and the independent reader after it.
    Code has these few words alone, so it refuses only what they themselves speak against, and has the board say what they leave out."""
    last = date_written(day)
    starts = _starts(length, last) if last else []
    dates = {parts(match) for pattern, parts in _NO_YEAR for match in pattern.finditer(text)}
    alone = {int(match[1]) for match in _DAY_ALONE.finditer(text)}
    # More than one date, one that does not exist, or a month with no day: the words themselves leave the day open.
    if any(pattern.search(text) for pattern, _ in _DATES) or len(dates) > 1 or not dates and (len(alone) > 1 or _MONTH_ALONE.search(text)):
        return None, ""
    if dates:
        starts, left_out = [one for one in starts if (one.month, one.day) in dates], "its year is not written there"
    elif alone:
        starts, left_out = [one for one in starts if one.day in alone], "its month and year are not written there"
    else:
        left_out = "the date itself is not written there, and this is how NM reads those words"
    return (starts[0], left_out) if starts else (None, "")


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


def written_word_for_word(text: str, words: str) -> bool:
    """Whether a source's words hold this text exactly, word for word. A paper's lines wrap where its page ends, so any run of spaces or
    line breaks in one matches any run in the other; nothing else is loosened."""
    parts = text.split()
    return bool(parts) and re.search(r"(?<![\w.,])" + r"\s+".join(re.escape(part) for part in parts) + r"(?!\w|\.\d|,\d)", words) is not None


def _count_last_days(days: list[dict], written_in) -> tuple[list[tuple[str, str]], str | None]:
    counted: list[tuple[str, str]] = []
    for at, one in enumerate(days, 1):
        period, start, after = one["period"], one.get("start"), one.get("after")
        length = period_written(period["text"])
        if length is None:
            return counted, (f"last day {at}: its period is not a number of days, weeks, months or years that NM counts; explain clear "
                             "days, working days or any other way of counting in the response instead of listing it")
        if not written_in(period["source"], period["text"]):
            return counted, f"last day {at}: the words given for its period are not written in exactly those words in the source named"
        if (start is None) == (after is None):
            return counted, f"last day {at}: give either the date it counts from or the earlier last day it follows, not both or neither"
        if start is not None:
            if not written_in(start["source"], start["text"]):
                return counted, f"last day {at}: the words given for its start are not written in exactly those words in the source named"
            begins, unsaid = date_written(start["text"]), ""
            if begins is None:
                # What is left out is taken from the day the lead gives, which the count must still reach; the board says what nobody wrote.
                begins, left_out = _start_read(start["text"], length, one["day"])
                unsaid = f" ({left_out})"
            if begins is None:
                return counted, (f"last day {at}: the words given for its start do not write exactly one date from which its period "
                                 "comes to the day given")
            working = f"{period['text'].strip()} counted from {begins.day} {begins:%B %Y}{unsaid}, that day itself left out"
        else:
            if not 1 <= after <= len(counted):
                return counted, f"last day {at}: it follows a last day that is not earlier in the same list"
            begins = date.fromisoformat(counted[after - 1][0]) + timedelta(days=1)
            working = (f"{period['text'].strip()} counted from {begins.day} {begins:%B %Y}, the day after the last day to "
                       f"{days[after - 1]['purpose'].strip().rstrip('.')}, that day itself left out")
        day = counted_on(begins, length).isoformat()
        if day != one["day"]:
            return counted, (f"last day {at}: NM counts its period to a different day, leaving out the day it runs from; if the law "
                             "counts it differently here, explain that in the response instead of listing it")
        counted.append((day, working[:1].upper() + working[1:]))
    return counted, None


def last_days_counted(days: list[dict], written_in) -> list[tuple[str, str]] | None:
    """Code's own count of each last day in one list, with its working in plain words; None if any one is not what code counts.
    written_in(label, text) says whether the cited source writes those exact words."""
    counted, problem = _count_last_days(days, written_in)
    return None if problem else counted


def last_day_problem(days: list[dict], written_in) -> str | None:
    """Why code does not count one of these last days as given, by its place in the list and never in the matter's own words."""
    return _count_last_days(days, written_in)[1]
