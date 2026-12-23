"""The exact words and identity of checked changes to a matter's standing."""
from __future__ import annotations

import json
import calendar
import re
from datetime import date, timedelta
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
    about=required(words(), "the point or passage it concerns"),
    wrong=required(words(), "what is wrong or missing, and why"))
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
    before, after = _draft_parts(draft)
    return words.startswith(before) and words.endswith(after) and len(words) > len(before) + len(after)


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


# DR-018 as the owner revised it on 21 December 2026: the lead names each last day with the date it counts from and the period, both
# copied from the matter or the law, and code counts again. A last day code's own count does not reach is refused.
_MONTHS = {name: number for number, names in enumerate((("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"),
                                                        ("may",), ("june", "jun"), ("july", "jul"), ("august", "aug"),
                                                        ("september", "sep", "sept"), ("october", "oct"), ("november", "nov"),
                                                        ("december", "dec")), 1) for name in names}
_MONTH = "(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\.?"
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
_DATES = ((re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)"), lambda m: (int(m[1]), int(m[2]), int(m[3]))),
          (re.compile(rf"(?<![\w]){_DAY}(?:\s+(?:day\s+)?of)?\s+{_MONTH},?\s+(\d{{4}})(?!\d)", re.I),
           lambda m: (int(m[3]), _MONTHS[m[2].lower()], int(m[1]))),
          (re.compile(rf"(?<![\w]){_MONTH}\s+{_DAY},?\s+(\d{{4}})(?!\d)", re.I), lambda m: (int(m[3]), _MONTHS[m[1].lower()], int(m[2]))),
          (re.compile(r"(?<![\d.\/-])(\d{1,2})[./-](\d{1,2})[./-](\d{4})(?![\d])"), lambda m: (int(m[3]), int(m[2]), int(m[1]))))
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
            begins = date_written(start["text"])
            if begins is None:
                return counted, f"last day {at}: the words given for its start do not write exactly one date"
            working = f"{period['text'].strip()} counted from {begins.day} {begins:%B %Y}, that day itself left out"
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
