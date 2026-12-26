"""The exact words and identity of checked changes to a matter's standing."""
from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from nm.shared import labels
from nm.shared.cards import day_given, group, many, one_of, optional, required, words
from nm.shared.outward import omission_note

#: DR-047: a reply is read independently three times at most in one turn, the first reading and two after corrections; Continue does not
#: renew them. After the third, the reply is shown with the reader's open objections.
READINGS = 3
#: An objection's weight. A fault to put right holds the reply and is shown in red; a point to add is shown in amber and holds nothing.
MUST, SHOULD = "must fix", "should add"
_OBJECTION = dict(
    weight=required(one_of(MUST, SHOULD), "must fix: a wrong date, section or fact, or a contrary authority not dealt with; should add: an "
                                          "angle or remedy not covered"),
    about=required(words(), "the point or passage it concerns, in words: the advocate never sees a source's label"),
    wrong=required(words(), "what is wrong or missing, and why, with each source named in words too"))
OBJECTION = group(**_OBJECTION)
OBJECTIONS = required(many(OBJECTION),
                      "each open objection; none when the candidate stands; a gap the candidate already states is not an objection")
#: CR-24: the same as the reader hands them in, each with the law that shows it. The lead is given that law with the objection; nobody else sees which it is.
OBJECTIONS_FOUND = required(many(group(**_OBJECTION, law=optional(many(words()), "the labels of the passages of law that show it, out of those that you were given. "
                                                                                 "NM gives their words to the lead with the objection. Null where no law shows it"))),
                            OBJECTIONS.means)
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
    objections = [{name: one[name] for name in _OBJECTION} for one in decision.get("objections") or []]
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


#: CR-16: what a message that the advocate wrote in a rehearsal is, to all that reads it; and what one can be where code cannot tell.
SAID_IN_REHEARSAL = "was said in a rehearsal, and is no fact of the matter until the advocate has agreed outside it"
MAY_BE_SAID_THERE = "may have been said in a rehearsal, and is then no fact of the matter until the advocate has agreed outside it"


def part_taken(projection: dict | None) -> str | None:
    """Whose part NM takes in a reply that belongs to a rehearsal of the other side's questions (CR-16)."""
    return " ".join(((projection or {}).get("rehearsal") or "").split()) or None


def projection_text(projection: dict | None) -> str:
    """The displayed board's proposed wording, including actual citations; and what the advocate reads below the reply of what was not found (CR-20)."""
    if not projection:
        return ""
    words = [f"Issue {issue.get('name') or issue.get('label')}: {issue['standing']}"
             for issue in projection.get("issues") or []]
    words.extend(point["reason"]+" "+point["action"] for point in projection.get("comparison") or [])
    words.extend(projection[key] for key in ("stage", "urgent", "next", "missing") if projection.get(key))
    words.extend(f"Last day {one['day']}: {one['purpose']}" for one in all_last_days(projection))
    words.extend("\n".join(["Not found:", one["what"], *one["tried"]]) for one in projection.get("not_found") or [])
    return "\n\n".join(words)


#: Work that is always read in full, however little of it there is.
READ_IN_FULL = ("full advice", "chronology", "draft", "brief", "hearing note", "draft examination")
#: What a reader must have done itself for its reading to be a full one.
FULL_READING = {"search_the_library": "a search of the held law", "read_exactly": "an original opened and read exactly"}
#: CR-24: the reader's own list of what the answer needs, written before it has the response. Code sends all of it to the library, so it is a search of its own.
THE_LIST = "what_the_answer_needs"


def counts_as(tool: str) -> str:
    """The tool by which what an agent did is known."""
    return "search_the_library" if tool == THE_LIST else tool


def supplied_law(words: str, projection: dict | None) -> set[str]:
    """The labels of the supplied instruments that a response and its board cite."""
    return {label for point in labels.cited_in(words + "\n\n" + projection_text(projection)) for label in point.cites if label.startswith("S")}


def held_law(words: str, projection: dict | None) -> set[str]:
    """The labels of the library's law that a response rests on: what it and its board cite, and what a last day is counted from."""
    cited = {label for point in labels.cited_in(words + "\n\n" + projection_text(projection)) for label in point.labels}
    counted = {one[part]["source"] for one in all_last_days(projection) for part in ("start", "period") if one.get(part)}
    return {label for label in cited | counted if label.startswith(("P", "J"))}


def opened_in_place(label: str) -> tuple[str, str]:
    """CR-24: the look-up by which code opens for the reader a passage of held law that a response rests on, with the paragraphs around it."""
    return "read_exactly", json.dumps({"label": label, "around": 1})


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
    return [*(said for tool, said in FULL_READING.items() if tool not in set(map(counts_as, used))),
            *(f"[{one}] opened and read exactly" for one in sorted(supplied_law(words, projection) - opened))]


# DR-018 as the owner revised it on 21 December 2026: the lead names each last day with the date it counts from and the period, both
# copied from the matter or the law, and code counts again. CR-06: where its count comes to another day, the lead is told at once, and the
# date is marked where that stays. CR-40 (the owner, 25 December 2026): the lead also says which day and what length of time those words
# mean, and code counts with that. It reads nothing out of words.
def in_words(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def days_as_kept(given: Any) -> Any:
    """What a model handed in, with what a last day gives over and above left out rather than sent back: a source beside its purpose, or a second
    place to count from."""
    if isinstance(given, list):
        return [days_as_kept(one) for one in given]
    if not isinstance(given, dict):
        return given
    kept = {name: days_as_kept(one) for name, one in given.items()}
    if not {"day", "period"} <= kept.keys():
        return kept
    if isinstance(kept.get("purpose"), str):
        kept["purpose"] = labels.left_out(kept["purpose"])
    if kept.get("start") and kept.get("after"):
        kept["after"] = None
    return kept


# What steps 2 and 3 still look for in words, until that goes too: a date in what is shown before it has been read (CR-07, CR-08, CR-17), and the day
# of a last day in a reply (CR-19).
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


def last_days_counted(days: list[dict]) -> list[Count]:
    """Code's own count of each last day in one list, in its order. One that code cannot count leaves the others as they are."""
    counted: list[Count] = []
    for one in days:
        counted.append(_count(one, days, counted))
    return counted


def _count(one: dict, days: list[dict], earlier: list[Count]) -> Count:
    start, period, after, last = one.get("start"), one["period"], one.get("after"), day_given(one["day"])

    def uncounted(why: str) -> Count:
        return Count("Worked out from " + " and ".join(f"\u201c{part['text'].strip()}\u201d" for part in (period, start) if part), doubt=why)
    if last is None:
        return uncounted("no such day exists")
    number, unit = period.get("number"), period.get("unit")
    if not number or not unit:
        # From before CR-40, when code read these out of the words.
        return uncounted("NM did not say how many days, weeks, months or years its period is")
    if start:
        begins = day_given(start.get("date"))
        if begins is None:
            return uncounted("NM did not say which date it counts from")
        begun = in_words(begins) if start["text"].strip() == in_words(begins) else f"\u201c{start['text'].strip()}\u201d"
    elif after and after <= len(earlier):
        before = earlier[after - 1].gives or day_given(days[after - 1]["day"])
        if before is None:
            return uncounted("the last day that it follows is no day")
        begins = before + timedelta(days=1)
        begun = f"{in_words(begins)}, the day after the last day to {days[after - 1]['purpose'].strip().rstrip('.')}"
    else:
        return uncounted("it names neither a date to count from nor an earlier last day in the same list")
    if begins.year + number // {"day": 365, "week": 52, "month": 12, "year": 1}[unit] > 9000:
        return uncounted("its period is longer than the calendar")
    day = counted_on(begins, (number, unit))
    # The words as they are written, and then the calculation with what NM took them to mean, so that a person can compare the two.
    length = period["text"].strip()
    return Count(f"{length[:1].upper()}{length[1:]} counted from {begun}, that day itself left out ({in_words(begins)} + {number} {unit}{'s' * (number > 1)})",
                 None if day == last else day)
