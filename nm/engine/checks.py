"""Code's checks of each message to the advocate (Revamped build plan R5.1, R5.2, R5.4, R5.6; D506-D509; 9 Dec 2026).

Before a message is reviewed or shown, code checks what code can check exactly, with no model call (D506 (1)):

- R5.1, citations (D507 (1)-(2)): each label cited in square brackets, and each field that holds a label, names a provision or
  judgment put before the lead in this turn, or a page or message the matter holds; a page that could not be read is not cited.
- R5.2, quotations (D507 (3)-(4)): words in double quotation marks are found word for word in a source cited in their sentence,
  or, where it cites none, in any source given - only spacing and the style of quotation marks evened out; an ellipsis marks
  words left out; law is matched against what the lead was shown under its label.
- R5.4, time limits (D508): the model's own working is worked again by the calendar - each step, the steps following on, the
  last day, the days left from the turn's date; the limit's provision was put before the lead; the date the working starts
  from is on a page or message it cites. Code holds no table or formula of limits and never puts its own figure in.
- R5.6, what code alone may say (D509): none of NM's own code words or identifiers, and no sentence in which NM says it saved,
  filed, sent or did anything else outside this conversation.

Each failure names the words it lies in (or, for a time limit, where the limit is) and what failed, in the words file. The lead
corrects the points named (lead._speak, D506 (2)-(4)). The date reading (dates_in) is D472's, written once here for R5.5.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

from nm.engine import instructions as words
from nm.engine import library_tools
from nm.shared.text_contracts import split_passages

LAW = ("P", "J")
PAPERS = ("D", "M")

_BRACKET = re.compile(r"\[([^\[\]]*)\]")
_LABEL = re.compile(r"\b[PJDM]\d+\b")
_BARE_LABEL = re.compile(r"^\[?\s*([PJDM]\d+)\s*\]?$")
#: Quotation marks and apostrophes of every style, each evened out to its plain mark - one character for one, so that a place
#: in the evened text is the same place in the text as written.
_MARKS = str.maketrans({"“": '"', "”": '"', "„": '"', "‟": '"', "″": '"',
                        "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'"})
_QUOTE = re.compile(r'"([^"]+)"')
_ELLIPSIS = re.compile(r"\.\.\.|…")
_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)

#: D509 (2): the effects only code may claim - NM does nothing outside this conversation, and code says what is kept.
EFFECTS = ("saved", "filed", "sent", "served", "submitted", "emailed", "e-mailed", "lodged", "uploaded", "registered", "paid",
           "booked")
_EFFECT = re.compile(r"\b(?:I|we|NM)(?:'ve)?(?:\s+(?:have|has|had|already|now|just|also))*\s+(" + "|".join(EFFECTS)
                     + r")\b(?!\s+you\b)", re.I)


def _fields(schema, out):
    if isinstance(schema, dict):
        for key, value in schema.get("properties", {}).items():
            out.add(key)
            _fields(value, out)
        _fields(schema.get("items"), out)


def code_words() -> frozenset[str]:
    """D509 (1): the names of the moves offered to any agent and of their fields, where joined by underscores."""
    out: set[str] = set()
    for moves in (words.LEAD_MOVES, words.LIBRARY_TOOLS, words.SEARCH_AGENT_MOVES, words.COUNSEL_MOVES, words.REVIEWER_MOVES):
        for name, move in moves.items():
            out.add(name)
            _fields(move["parameters"], out)
    return frozenset(word for word in out if "_" in word)


_CODE_WORD = re.compile(r"\b(?:" + "|".join(sorted(map(re.escape, code_words()), key=len, reverse=True)) + r")\b")


class Given:
    """What a message may cite and quote: the law put before the lead in this turn (by label, as it was put), the pages and
    messages the matter holds, and the messages the advocate sent while NM worked - each evened out once for matching - with the
    pages that could not be read, and NM's own identifiers."""

    def __init__(self, places, arrived=(), law=None):
        self.texts, self.unread, self.ids = {}, set(), set()
        for label, place in places.items():
            if place.readable:
                self.texts[label] = _plain(place.text)
            else:
                self.unread.add(label)
            if place.document_ref:
                self.ids.add(place.document_ref)
        for each in arrived:
            self.texts[each["label"]] = _plain(each["text"])
        self.law = set()
        for label, text in (law or {}).items():
            item = library_tools.from_json(text)
            self.law.add(label)
            self.texts[label] = _plain("\n".join(_law_words(item)))
            self.ids |= {piece.chunk_id for piece in _pieces(item)}
        self.ids = {each for each in self.ids if len(each) >= 8 and not each.isalpha()}


def _law_words(item):
    yield from (part for part in (item.title, item.locator) if part)
    yield from (piece.text for piece in item.pieces)
    for treatment in item.adverse_treatments:
        yield from _law_words(treatment.source)
    for treatment in (item.citing.treatments if item.citing is not None else ()):
        yield from _law_words(treatment.source)


def _pieces(item):
    yield from item.pieces
    for treatment in item.adverse_treatments:
        yield from _pieces(treatment.source)


def _plain(text) -> str:
    return " ".join((text or "").translate(_MARKS).split())


def run(message, *, places, arrived=(), law=None, today: date) -> list[dict]:
    """Every failure of code's checks in a message as the lead wrote it (its case-file entries included), each once: the check,
    the words it lies in (empty for a time limit, which is named by where it is), and what failed."""
    given = Given(places, arrived, law)
    failures = []
    for path, text in _strings(message):
        if path and path[-1] == "label":
            failures += _label_field(text, given)
            continue
        failures += _citations(text, given)
        failures += _quotations(text, given)
        failures += _code_words(text, given)
        failures += _effects(text)
    for path, limit in _limits(message):
        failures += [{"check": "time_limit", "words": "", "path": list(path), "step": limit["step"], "fault": fault}
                     for fault in working(limit, given, today)]
    seen, out = set(), []
    for failure in failures:
        key = (failure["check"], failure["words"], failure["fault"], tuple(failure.get("path", ())))
        if key not in seen:
            seen.add(key)
            out.append(failure)
    return out


def _strings(value, path=()):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, each in value.items():
            yield from _strings(each, (*path, key))
    elif isinstance(value, list):
        for index, each in enumerate(value):
            yield from _strings(each, (*path, index))


def _limits(value, path=()):
    if isinstance(value, dict):
        for key, each in value.items():
            if key == "time_limits" and isinstance(each, list):
                for index, limit in enumerate(each):
                    yield (*path, key, index), limit
            else:
                yield from _limits(each, (*path, key))
    elif isinstance(value, list):
        for index, each in enumerate(value):
            yield from _limits(each, (*path, index))


# ---------------------------------------------------------------------------------------------------------------- R5.1


def cited(text) -> list[tuple[str, str]]:
    """Each label cited in square brackets, with its bracket as written, in order (D507 (1))."""
    return [(bracket.group(0), label.group(0)) for bracket in _BRACKET.finditer(text or "")
            for label in _LABEL.finditer(bracket.group(1))]


def label_fault(label, given) -> str | None:
    if label[0] in LAW:
        return None if label in given.law else words.LABEL_NOT_GIVEN.format(label=label)
    if label in given.unread:
        return words.PAGE_NOT_READ.format(label=label)
    return None if label in given.texts else words.LABEL_NOT_HELD.format(label=label)


def _citations(text, given):
    for bracket, label in cited(text):
        fault = label_fault(label, given)
        if fault:
            yield {"check": "citation", "words": bracket, "fault": fault}


def _label_field(text, given):
    found = _BARE_LABEL.match(text.strip())
    label = found.group(1) if found else text.strip()
    if not found or label[0] not in LAW or label not in given.law:
        yield {"check": "citation", "words": text, "fault": words.LABEL_NOT_GIVEN.format(label=label)}


# ---------------------------------------------------------------------------------------------------------------- R5.2


def _spans(text):
    """The text's sentences as (start, end), the text cut by the shared splitter (text_contracts.split_passages)."""
    spans, at = [], 0
    for piece in split_passages(text):
        spans.append((at, at + len(piece)))
        at += len(piece)
    return spans


def _sentence(text, spans, start, end):
    """The sentences a span of the text lies across, with a bracket that follows them alone (a citation set after a closing
    quotation mark that ends a sentence)."""
    first = next(index for index, (_, stop) in enumerate(spans) if start < stop)
    last = next(index for index, (_, stop) in enumerate(spans) if end <= stop)
    while last + 1 < len(spans) and text[spans[last + 1][0]:spans[last + 1][1]].lstrip().startswith("["):
        last += 1
    return text[spans[first][0]:spans[last][1]]


def found(quoted, source) -> bool:
    """Whether the quoted words are in the source as written (both evened out, D507 (3)): each part between ellipses in order,
    and a comma or full stop just inside the closing mark taken as the writer's own where the source goes on without it."""
    parts = [part for part in (" ".join(each.split()) for each in _ELLIPSIS.split(quoted)) if part]
    if not parts:
        return True
    endings = [parts[-1]] + ([parts[-1][:-1].rstrip()] if parts[-1][-1] in ",." and len(parts[-1]) > 1 else [])
    for ending in endings:
        at, whole = 0, True
        for part in [*parts[:-1], ending]:
            place = source.find(part, at)
            if place < 0:
                whole = False
                break
            at = place + len(part)
        if whole:
            return True
    return False


def _quotations(text, given):
    plain = (text or "").translate(_MARKS)
    spans = _spans(plain) if '"' in plain else []
    for quote in _QUOTE.finditer(plain):
        if not quote.group(1).strip():
            continue
        labels = [label for _, label in cited(_sentence(plain, spans, quote.start(), quote.end()))]
        usable = [label for label in labels if label in given.texts]
        if labels and not usable:
            continue  # its citations fail R5.1; the quotation is checked once they are put right
        if any(found(quote.group(1), given.texts[label]) for label in (usable or given.texts)):
            continue
        fault = words.QUOTE_NOT_IN.format(labels=", ".join(usable)) if usable else words.QUOTE_NOT_FOUND
        yield {"check": "quotation", "words": text[quote.start(1):quote.end(1)], "fault": fault}


# ---------------------------------------------------------------------------------------------------------------- R5.4


def add(start: date, count: int, unit: str) -> date:
    """D508 (1): a date plus whole days, months or years; a month or year added to a day the month reached lacks comes to that
    month's last day. Calendar arithmetic only."""
    if unit == "days":
        return start + timedelta(days=count)
    months = start.month - 1 + count * (12 if unit == "years" else 1)
    year, month = start.year + months // 12, months % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def _day(value):
    if not isinstance(value, str) or not _ISO_DAY.match(value.strip()):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def working(limit, given, today: date) -> list[str]:
    """What does not come out in one time limit's working (D508), each in its line."""
    faults = []
    steps = limit["working"]
    if not steps:
        faults.append(words.NO_WORKING)
    before = None
    for step in steps:
        start, end = _day(step["from_date"]), _day(step["to_date"])
        for value, day in ((step["from_date"], start), (step["to_date"], end)):
            if day is None:
                faults.append(words.NOT_A_DATE.format(value=value))
        if start is not None and end is not None:
            try:
                right = add(start, step["add"], step["unit"])
            except (ValueError, OverflowError):
                right = None
            if right is None:
                faults.append(words.NOT_A_DATE.format(value=step["to_date"]))
            elif right != end:
                faults.append(words.STEP_DOES_NOT_COME_OUT.format(from_date=start, add=step["add"], unit=step["unit"],
                                                                  right=right, to_date=end))
        if before is not None and start is not None and start != before:
            faults.append(words.STEP_NOT_FOLLOWING.format(from_date=start, before=before))
        before = end
    last = _day(limit["last_day"])
    if last is None:
        faults.append(words.NOT_A_DATE.format(value=limit["last_day"]))
    else:
        if before is not None and last != before:
            faults.append(words.LAST_DAY_NOT_LAST_STEP.format(last_day=last, right=before))
        if limit["days_left"] != (last - today).days:
            faults.append(words.DAYS_LEFT_WRONG.format(today=today, last_day=last, right=(last - today).days,
                                                       days_left=limit["days_left"]))
    provision = limit["provision"].strip().strip("[]").strip()
    if provision not in given.law:
        faults.append(words.LIMIT_PROVISION_NOT_GIVEN.format(label=provision))
    first = _day(steps[0]["from_date"]) if steps else None
    if first is not None:
        papers = {label for text in (limit["step"], *(step["why"] for step in steps)) for _, label in cited(text)
                  if label[0] in PAPERS}
        if not any(first in dates_in(given.texts.get(label, "")) for label in papers):
            faults.append(words.START_NOT_ON_PAGE.format(date=first))
    return faults


_MONTH_NAMES = (("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"), ("may",), ("june", "jun"),
                ("july", "jul"), ("august", "aug"), ("september", "sept", "sep"), ("october", "oct"), ("november", "nov"),
                ("december", "dec"))
_MONTHS = {name: number for number, names in enumerate(_MONTH_NAMES, 1) for name in names}
_MONTH = "(" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\.?"
_NUMERIC = re.compile(r"(?<![\d/.-])(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})(?![\d])(?![./-]\d)")
_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_DAY_MONTH = re.compile(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?(?:\s+day)?(?:\s+of)?[\s-]+" + _MONTH + r"[\s,.-]+(\d{4}|\d{2})(?!\d)", re.I)
_MONTH_DAY = re.compile(r"\b" + _MONTH + r"\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})(?!\d)", re.I)


def dates_in(text) -> set[date]:
    """Every date written in the text in a form English papers in India use (D472): day first in figures (03/04/2024,
    03.04.2024, 03-04-2024 are 3 April 2024; a two-figure year is of this century), with the month's name (3rd April, 2024;
    the 3rd day of April 2024; 3-Apr-2024 and 3-Apr-24; April 3, 2024), and 2024-04-03."""
    out = set()

    def put(year, month, day):
        try:
            out.add(date(int(year) + (2000 if len(year) == 2 else 0), int(month), int(day)))
        except ValueError:
            pass

    for day, month, year in _NUMERIC.findall(text or ""):
        put(year, month, day)
    for year, month, day in _ISO.findall(text or ""):
        put(year, month, day)
    for day, month, year in _DAY_MONTH.findall(text or ""):
        put(year, _MONTHS[month.lower()], day)
    for month, day, year in _MONTH_DAY.findall(text or ""):
        put(year, _MONTHS[month.lower()], day)
    return out


# ---------------------------------------------------------------------------------------------------------------- R5.6


def _code_words(text, given):
    for match in (*_CODE_WORD.finditer(text), *_UUID.finditer(text)):
        yield {"check": "code_word", "words": match.group(0), "fault": words.CODE_WORD}
    for each in given.ids:
        if each in text:
            yield {"check": "code_word", "words": each, "fault": words.CODE_WORD}


def _effects(text):
    """D509 (2): a sentence in which NM says it did what only code may say - outside quotation marks, in a sentence that cites
    no page or message."""
    plain = _QUOTE.sub(lambda quote: " " * len(quote.group(0)), (text or "").translate(_MARKS))
    for start, end in _spans(plain):
        sentence = plain[start:end]
        if any(label[0] in PAPERS for _, label in cited(sentence)):
            continue
        for claim in _EFFECT.finditer(sentence):
            yield {"check": "effect", "words": text[start + claim.start():start + claim.end()],
                   "fault": words.EFFECT_CLAIM.format(verb=claim.group(1).lower())}
