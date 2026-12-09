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
- R5.3, names (D510): a case named is a judgment put before the lead and its sentence cites it, unless a page or message the
  sentence cites names it; in a sentence citing a provision, an Act named with its year or by a checked short name is the Act
  of a provision it cites - by the shared exact keys only.
- R5.5, figures and dates (D511): an amount or date in a sentence that cites a source is on a source it cites, by value, unless
  NM worked it out and showed the working, or a time limit in the message comes to it; each working is worked again.
- R5.9, every confirmed dispute covered (D512): before the full advice is shown, each dispute the advocate confirmed has
  findings in its case-file entry or a stated reason it has none, and its own part in the advice (coverage).
- R4.7, questions to the advocate (D517): no question carries a link or asks for a password, a code or a card number (the one
  filter, nm.core_engine.questions.unsafe), and none is one NM asked before in the conversation or twice in the message, its
  words matched as the shared fold matches them. Whether an earlier one was answered is the lead's and the review's.

Each failure names the words it lies in (or, for a time limit, where the limit is) and what failed, in the words file. The lead
corrects the points named (lead._speak, D506 (2)-(4)). The date and amount readings (dates_in, amounts_in) are D472's.
"""
from __future__ import annotations

import bisect
import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import lru_cache

from nm.core_engine.questions import unsafe
from nm.engine import instructions as words
from nm.engine import library_tools
from nm.shared.citation_contracts import (
    CASE,
    case_short_names,
    find_reporter_citations,
    instrument_key,
    reporter_key,
)
from nm.shared.text_contracts import fold, split_passages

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
        self.law, self.judgments, self.acts, self._values, self._dates = set(), {}, {}, {}, {}
        gathered = {}
        for text in (law or {}).values():
            for each in library_tools.under_labels(library_tools.from_json(text)):
                gathered.setdefault(each.label, []).append(each)
        for label, items in gathered.items():
            self.law.add(label)
            self.texts[label] = _plain("\n".join(part for each in items for part in _law_words(each)))
            self.ids |= {piece.chunk_id for each in items for piece in _pieces(each)}
            if items[0].kind == "judgment":
                self.judgments[label] = items[0]
            else:
                self.acts[label] = instrument_key(items[0].title)
        self.ids = {each for each in self.ids if len(each) >= 8 and not each.isalpha()}
        self.case_names = [(label, pattern) for label, judgment in self.judgments.items() for pattern in _written_as(judgment)]

    def values(self, label) -> set:
        """The amounts and bare figures on a source, by value (D511 (2)), read once."""
        if label not in self._values:
            text = self.texts.get(label, "")
            self._values[label] = ({amount.value for amount in amounts_in(text)}
                                   | {_number(figure) for figure in _BARE_FIGURE.findall(text)})
        return self._values[label]

    def dates(self, label) -> set:
        if label not in self._dates:
            self._dates[label] = dates_in(self.texts.get(label, ""))
        return self._dates[label]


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


def run(message, *, places, arrived=(), law=None, today: date, aliases=None, asked=()) -> list[dict]:
    """Every failure of code's checks in a message as the lead wrote it (its case-file entries included), each once: the check,
    the words it lies in (empty for a time limit, which is named by where it is), and what failed. aliases: the owner's checked
    short names of Acts (Library.short_names). asked: the questions NM has asked before in the conversation, by their words
    (R4.7); a time limit's or a question's failure names where it is in the message (path)."""
    given = Given(places, arrived, law)
    limits = list(_limits(message))
    counted = {today} | {day for _, limit in limits for day in _limit_days(limit)}
    shown = {text: workings(text) for _, text in _strings(message) if "=" in text}
    worked = {each.result.value for found in shown.values() for each in found}
    failures = []
    for path, text in _strings(message):
        if path and path[-1] == "label":
            failures += _label_field(text, given)
            continue
        failures += _citations(text, given)
        failures += _quotations(text, given)
        failures += _names(text, given, aliases or {})
        failures += _figures(text, given, worked, counted)
        failures += _workings(text, shown.get(text, ()))
        failures += _code_words(text, given)
        failures += _effects(text)
    for path, limit in limits:
        failures += [{"check": "time_limit", "words": "", "path": list(path), "step": limit["step"], "fault": fault}
                     for fault in working(limit, given, today)]
    failures += _questions(message, asked)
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


@lru_cache(maxsize=4096)
def _spans(text):
    """The text's sentences as (start, end), the text cut by the shared splitter (text_contracts.split_passages); each text
    is cut once however many checks read it."""
    spans, at = [], 0
    for piece in split_passages(text):
        spans.append((at, at + len(piece)))
        at += len(piece)
    return tuple(spans)


@lru_cache(maxsize=4096)
def _stops(spans):
    return [stop for _, stop in spans]


def _sentence(text, spans, start, end):
    """The sentences a span of the text lies across, with a bracket that follows them alone (a citation set after a closing
    quotation mark that ends a sentence)."""
    stops = _stops(spans)
    first = bisect.bisect_right(stops, start)
    last = bisect.bisect_left(stops, end)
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
    return {day for _, _, day in dates_written(text)}


def dates_written(text) -> list[tuple[int, int, date]]:
    """Each date as dates_in reads it, with where it is written."""
    out = []

    def put(match, year, month, day):
        try:
            out.append((match.start(), match.end(), date(int(year) + (2000 if len(year) == 2 else 0), int(month), int(day))))
        except ValueError:
            pass

    for match in _NUMERIC.finditer(text or ""):
        day, month, year = match.groups()
        put(match, year, month, day)
    for match in _ISO.finditer(text or ""):
        year, month, day = match.groups()
        put(match, year, month, day)
    for match in _DAY_MONTH.finditer(text or ""):
        day, month, year = match.groups()
        put(match, year, _MONTHS[month.lower()], day)
    for match in _MONTH_DAY.finditer(text or ""):
        month, day, year = match.groups()
        put(match, year, _MONTHS[month.lower()], day)
    return sorted(out)


def _limit_days(limit):
    """The dates a time limit's working counts from and comes to, as written (D511 (2))."""
    for value in (limit["last_day"], *(step[key] for step in limit["working"] for key in ("from_date", "to_date"))):
        day = _day(value)
        if day is not None:
            yield day


# ---------------------------------------------------------------------------------------------------------------- R5.6


def _code_words(text, given):
    for match in (*_CODE_WORD.finditer(text), *_UUID.finditer(text)):
        yield {"check": "code_word", "words": match.group(0), "fault": words.CODE_WORD}
    for each in given.ids:
        if each in text:
            yield {"check": "code_word", "words": each, "fault": words.CODE_WORD}


def _unquoted(text) -> str:
    """The text with its marks evened out and the words in double quotation marks blanked, place for place."""
    return _QUOTE.sub(lambda quote: " " * len(quote.group(0)), (text or "").translate(_MARKS))


def _effects(text):
    """D509 (2): a sentence in which NM says it did what only code may say - outside quotation marks, in a sentence that cites
    no page or message."""
    plain = _unquoted(text)
    for start, end in _spans(plain):
        sentence = plain[start:end]
        if any(label[0] in PAPERS for _, label in cited(sentence)):
            continue
        for claim in _EFFECT.finditer(sentence):
            yield {"check": "effect", "words": text[start + claim.start():start + claim.end()],
                   "fault": words.EFFECT_CLAIM.format(verb=claim.group(1).lower())}


# ---------------------------------------------------------------------------------------------------------------- R5.3


_TITLE_WORD = r"(?:[A-Z][\w'().&/-]*|of|and|the|for|in|on|to|by|with|&)"
#: D510 (2): an Act named with its year - "the Transfer of Property Act, 1882", "the Bharatiya Nyaya Sanhita, 2023" - and
#: "the Code of Civil Procedure, 1908"; the words before the name are tried off one at a time.
_ACT_WITH_YEAR = re.compile(r"(?<![\w])(?:" + _TITLE_WORD + r"\s+){0,12}?(?:Act|Code|Sanhita|Adhiniyam)\s*,?\s*(?:of\s+)?"
                            r"(?:1[6-9]|20)\d\d\b")
_CODE_OF = re.compile(r"\b(?:Code|Constitution)\s+of(?:\s+" + _TITLE_WORD + r"){1,8}?\s*,?\s*(?:1[6-9]|20)\d\d\b")
_KEY_YEAR = re.compile(r"\s+(?:1\d{3}|20\d\d)(?:\s+fasli)?$")


def _same_act(named: str, held: str) -> bool:
    """Whether two instrument keys are one Act: the same key, or the same title where either is written without its year."""
    if named == held:
        return True
    if _KEY_YEAR.search(named) and _KEY_YEAR.search(held):
        return False
    return _KEY_YEAR.sub("", named) == _KEY_YEAR.sub("", held)


def _acts_named(text, aliases):
    """Each Act named with its year or by a checked short name: where it is, and every key it may be (D510 (2))."""
    found = []
    for match in (*_ACT_WITH_YEAR.finditer(text), *_CODE_OF.finditer(text)):
        written = match.group(0).split()
        keys = set()
        for start in range(len(written)):
            key = instrument_key(" ".join(written[start:]))
            keys.add(key)
            entry = aliases.get(key) or aliases.get(_KEY_YEAR.sub("", key))
            keys |= _alias_keys(entry)
        lead = re.match(r"(?:[a-z&]+\s+)*", match.group(0)).end()
        found.append((match.start() + lead, match.end(), keys))
    lowered = text.lower()
    for entry in {id(entry): entry for entry in aliases.values()}.values():
        for way in entry["as_written"]:
            at = re.search(r"(?<![A-Za-z])" + re.escape(way.lower()) + r"(?![A-Za-z])", lowered)
            if at and not any(start <= at.start() < end for start, end, _ in found):
                found.append((at.start(), at.end(), _alias_keys(entry)))
    return found


def _alias_keys(entry):
    return {act["key"] or instrument_key(act["title"]) for act in entry["acts"]} if entry else set()


def _written_as(judgment):
    """How a held judgment is written by one of its own short names with both parties (case_short_names: 'Bachhaj Nahar v
    Nilima Mandal' for 'Bachhaj Nahar vs Nilima Mandal & Ors'): whole words, case and spacing evened - nothing near (D510 (1))."""
    return [re.compile(r"(?<![\w])" + r"\s+".join(map(re.escape, name.split())) + r"(?![\w])", re.I)
            for name in sorted(case_short_names(judgment.title)) if re.search(r"\s(?:v|vs)\.?\s", name)]


def _citation_keys(citation) -> set:
    found = {key for each in find_reporter_citations(citation or "") for key in each.keys}
    return found | ({reporter_key(citation)} if citation else set())


def _cases_named(text, given):
    """Each case named in the text: where it is, how it is named, and the labels of the judgments given that it is. A case is
    found by the shared pattern (CASE); it is a judgment given where that judgment's own name is written over the same words."""
    hits = list(CASE.finditer(text))
    held = [(found.start(), found.end(), label) for label, pattern in given.case_names if hits
            for found in pattern.finditer(text)]
    for match in hits:
        over = [(start, end, label) for start, end, label in held if start < match.end() and match.start() < end]
        named = (fold(match.group(1)).split(), fold(match.group(2)).split())
        yield (min([match.start(), *(each[0] for each in over)]), max([match.end(), *(each[1] for each in over)]),
               ("name", named), sorted({label for _, _, label in over}))
    for citation in find_reporter_citations(text):
        keys = set(citation.keys)
        yield citation.start, citation.end, ("citation", keys), [
            label for label, judgment in given.judgments.items() if keys & _citation_keys(judgment.citation)]


def _named_on(text, how) -> bool:
    """Whether a page or message names the case: its parties either way round in the same order, or its citation."""
    kind, named = how
    if kind == "citation":
        return bool(named & {key for each in find_reporter_citations(text) for key in each.keys})
    first, second = named
    for one, two in ((fold(a).split(), fold(b).split()) for a, b in CASE.findall(text)):
        if (first[-len(one):] == one or one[-len(first):] == first) and (second[:len(two)] == two or two[:len(second)] == second):
            return True
    return False


def _names(text, given, aliases):
    plain = _unquoted(text)
    spans = _spans(plain)
    for start, end in spans:
        own = plain[start:end]
        labels = [label for _, label in cited(_sentence(plain, spans, start, end))]
        papers = [label for label in labels if label[0] in PAPERS and label in given.texts]
        for case_start, case_end, how, judgments in _cases_named(own, given):
            name = text[start + case_start:start + case_end]
            if judgments:
                if not set(judgments) & set(labels):
                    yield {"check": "name", "words": name,
                           "fault": words.CASE_NOT_CITED.format(name=name, labels=", ".join(judgments))}
            elif not any(_named_on(given.texts[label], how) for label in papers):
                yield {"check": "name", "words": name, "fault": words.CASE_NOT_GIVEN.format(name=name)}
        provisions = [label for label in labels if label in given.acts]
        if provisions:
            held = {given.acts[label] for label in provisions}
            for act_start, act_end, keys in _acts_named(own, aliases):
                if not any(_same_act(key, each) for key in keys for each in held):
                    name = text[start + act_start:start + act_end]
                    yield {"check": "name", "words": name,
                           "fault": words.ACT_NOT_CITED.format(name=name, labels=", ".join(provisions))}


# ---------------------------------------------------------------------------------------------------------------- R5.5


@dataclass(frozen=True)
class Amount:
    """A figure as written: where it is, its value, the smallest step its writing shows (its unit), and its marks."""

    start: int
    end: int
    value: Decimal
    unit: Decimal
    rupees: bool = False
    scale: str = ""
    percent: bool = False


_RUPEE = r"(?<![A-Za-z])(?:Rs\.?|INR|\u20b9|Rupees)"
_FIG = r"(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?"
_SCALE = r"(?:lakhs?|lacs?|crores?|cr\.?)(?![A-Za-z])"
_SCALES = {"lakh": Decimal(10) ** 5, "lac": Decimal(10) ** 5, "crore": Decimal(10) ** 7, "cr": Decimal(10) ** 7}
_FIGURE_AMOUNT = re.compile(r"(?:(?P<mark>" + _RUPEE + r")\s*(?P<figure>" + _FIG + r")(?:\s*(?P<scale>" + _SCALE + r"))?"
                            r"|(?P<bare>" + _FIG + r")\s*(?P<bare_scale>" + _SCALE + r"))(?:\s*/-)?", re.I)
_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
         "eighteen nineteen").split()
_TENS = {name: 10 * number for number, name in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_WORD_VALUES = {**{name: number for number, name in enumerate(_ONES)}, **_TENS}
_WORD_SCALES = {"hundred": 100, "thousand": 1000, "lakh": 10 ** 5, "lakhs": 10 ** 5, "lac": 10 ** 5, "lacs": 10 ** 5,
                "crore": 10 ** 7, "crores": 10 ** 7}
_NUMBER_WORD = r"(?:" + "|".join(sorted([*_WORD_VALUES, *_WORD_SCALES, "and"], key=len, reverse=True)) + r")"
_WORDS_AMOUNT = re.compile(_RUPEE + r"\s+(?P<words>" + _NUMBER_WORD + r"(?:[\s-]+" + _NUMBER_WORD + r")*)(?:\s+only)?(?![A-Za-z])", re.I)
_BARE_FIGURE = re.compile(r"(?<![\d,])" + _FIG)


def _number(figure: str) -> Decimal:
    return Decimal(figure.replace(",", ""))


def _scale(word: str) -> Decimal:
    return _SCALES[re.sub(r"(es|s|\.)$", "", word.lower()).rstrip(".")]


def amounts_in(text) -> list[Amount]:
    """Every amount written in the text in a form English papers in India use (D472, D511 (1)): a figure marked as rupees, in
    the Indian or the western grouping, with '/-' or decimals; a figure in lakh or crore; and an amount in words (Rupees Two
    Lakhs Fifty Thousand only). A number with no rupee mark and no lakh or crore is not an amount."""
    out = []
    for match in _FIGURE_AMOUNT.finditer(text or ""):
        figure = match.group("figure") or match.group("bare")
        scale = match.group("scale") or match.group("bare_scale") or ""
        places = len(figure.split(".")[1]) if "." in figure else 0
        size = _scale(scale) if scale else Decimal(1)
        out.append(Amount(match.start(), match.end(), _number(figure) * size, Decimal(1).scaleb(-places) * size,
                          rupees=bool(match.group("mark")), scale=scale))
    for match in _WORDS_AMOUNT.finditer(text or ""):
        said = [word for word in re.split(r"[\s-]+", match.group("words").lower()) if word != "and"]
        if not any(word in _WORD_VALUES for word in said):
            continue
        total = current = 0
        for word in said:
            if word in _WORD_VALUES:
                current += _WORD_VALUES[word]
            elif word == "hundred":
                current = (current or 1) * 100
            else:
                total += (current or 1) * _WORD_SCALES[word]
                current = 0
        out.append(Amount(match.start(), match.end(), Decimal(total + current), Decimal(1), rupees=True))
    return sorted(out, key=lambda amount: amount.start)


@dataclass(frozen=True)
class Working:
    """A figure NM worked out and showed (D511 (3)): where the working is, what code makes of it, and its result as written."""

    start: int
    end: int
    right: Decimal | None
    result: Amount


_TOKEN = re.compile(r"(?P<number>" + _FIG + r")(?P<percent>\s*%)?|(?P<op>[+\-\u2212\u00d7*\u00f7/]|x(?![A-Za-z]))|(?P<equals>=)"
                    r"|(?P<word>[A-Za-z]+)|(?P<space>\s+)|(?P<other>.)", re.S)
_TIMES, _DIVIDED, _MINUS = ("\u00d7", "x", "*"), ("\u00f7", "/"), ("-", "\u2212")


def _tokens(text):
    """The text as amounts, numbers, signs and words, an amount read whole (so that the '/-' after a figure is no sign)."""
    amounts = {amount.start: amount for amount in amounts_in(text)}
    tokens, at = [], 0
    while at < len(text):
        if at in amounts:
            tokens.append(("value", amounts[at]))
            at = amounts[at].end
            continue
        match = _TOKEN.match(text, at)
        kind = match.lastgroup if match.lastgroup != "percent" else "number"
        if kind == "number":
            figure = match.group("number")
            places = len(figure.split(".")[1]) if "." in figure else 0
            percent = bool(match.group("percent"))
            factor = Decimal("0.01") if percent else Decimal(1)
            tokens.append(("value", Amount(match.start(), match.end(), _number(figure) * factor,
                                           Decimal(1).scaleb(-places) * factor, percent=percent)))
        else:
            tokens.append((kind, match))
        at = match.end()
    return tokens


def workings(text) -> list[Working]:
    """Each working in the text - values joined by signs, then = and a value - worked again, multiplying and dividing before
    adding and taking away; a unit word or two may follow a value (6 months x Rs. 50,000)."""
    tokens, out = _tokens(text or ""), []
    for index, (kind, _) in enumerate(tokens):
        if kind != "equals":
            continue
        after = next((token for token in tokens[index + 1:] if token[0] != "space"), None)
        if after is None or after[0] != "value":
            continue
        values, signs, at, wanting, words_skipped = [], [], index - 1, "value", 0
        while at >= 0:
            kind_at, token = tokens[at]
            if kind_at == "space":
                at -= 1
                continue
            if wanting == "value":
                if kind_at == "value":
                    values.insert(0, token)
                    wanting, words_skipped = "sign", 0
                elif kind_at == "word" and token.group(0).islower() and words_skipped < 2:
                    words_skipped += 1
                else:
                    break
            elif kind_at == "op":
                signs.insert(0, token.group(0))
                wanting = "value"
            else:
                break
            at -= 1
        if len(signs) == len(values):
            signs = signs[1:]
        if not signs or len(values) != len(signs) + 1:
            continue
        out.append(Working(values[0].start, after[1].end, _worked(values, signs), after[1]))
    return out


def _worked(values, signs) -> Decimal | None:
    try:
        terms, joins, current = [], [], values[0].value
        for sign, value in zip(signs, values[1:], strict=True):
            if sign in _TIMES:
                current *= value.value
            elif sign in _DIVIDED:
                current /= value.value
            else:
                terms.append(current)
                joins.append(sign)
                current = value.value
        terms.append(current)
        total = terms[0]
        for sign, term in zip(joins, terms[1:], strict=True):
            total = total - term if sign in _MINUS else total + term
        return total
    except (ArithmeticError, InvalidOperation):
        return None


def _indian(value: Decimal, places: int) -> str:
    """A figure in the Indian grouping (3,00,000), to the places written."""
    value = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    sign, whole, _, fraction = "-" if value < 0 else "", *f"{abs(value):.{places}f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    whole = ",".join([part for part in (head, *groups) if part] + [tail])
    return sign + whole + (f".{fraction}" if places else "")


def _as_written(amount: Amount, value: Decimal) -> str:
    """A value in the form the result was written in: rupees, lakh or crore, a percentage, to the same places."""
    size = _scale(amount.scale) if amount.scale else (Decimal("0.01") if amount.percent else Decimal(1))
    places = max(0, -(amount.unit / size).normalize().as_tuple().exponent)
    figure = _indian(value / size, places)
    return ("Rs. " if amount.rupees else "") + figure + (f" {amount.scale}" if amount.scale else "") + ("%" if amount.percent else "")


def _workings(text, found):
    for each in found:
        if each.right is None:
            continue
        step = each.result.unit
        right = (each.right / step).quantize(Decimal(1), rounding=ROUND_HALF_UP) * step
        if right != each.result.value:
            written = text[each.result.start:each.result.end]
            yield {"check": "working", "words": text[each.start:each.end],
                   "fault": words.WORKING_WRONG.format(right=_as_written(each.result, right), written=written)}


def _figures(text, given, worked, counted):
    """D511 (2): each amount and date in a sentence that cites a source, on a source it cites."""
    plain = _unquoted(text)
    spans = _spans(plain)
    for start, end in spans:
        labels = [label for _, label in cited(_sentence(plain, spans, start, end)) if label in given.texts]
        if not labels:
            continue
        own = plain[start:end]
        for amount in amounts_in(own):
            if amount.value in worked or any(amount.value in given.values(label) for label in labels):
                continue
            written = text[start + amount.start:start + amount.end]
            yield {"check": "amount", "words": written,
                   "fault": words.AMOUNT_NOT_IN.format(amount=written, labels=", ".join(labels))}
        for day_start, day_end, day in dates_written(own):
            if day in counted or any(day in given.dates(label) for label in labels):
                continue
            written = text[start + day_start:start + day_end]
            yield {"check": "date", "words": written, "fault": words.DATE_NOT_IN.format(date=written, labels=", ".join(labels))}


# -------------------------------------------------------------------------------------------------- R4.7, questions (D517)

#: Where a message carries its questions: the read-back's and a message of questions' (questions), a dispute's findings' and
#: the full advice's (need_from_you). A case-file entry's legal question is not one.
QUESTION_LISTS = ("questions", "need_from_you")


def questions_in(message):
    """Each question a message asks the advocate, with where it is in the message."""
    for key in QUESTION_LISTS:
        for index, item in enumerate(message.get(key) or ()):
            if isinstance(item, dict) and isinstance(item.get("question"), str):
                yield (key, index), item


def asked_in(spoken) -> list[str]:
    """The questions NM asked in the messages it showed (lead.Work.spoken, as released): one taken out, or in a message sent
    back, was never asked (D517 (3))."""
    return [item["question"] for each in spoken for _, item in questions_in(each["data"])]


def _questions(message, asked):
    """D517 (2): a question that carries a link or asks for a secret, in any of its words; one asked before; one asked twice."""
    before, seen, out = {fold(text) for text in asked}, set(), []
    for path, item in questions_in(message):
        choices = [choice for choice in item.get("choices") or () if isinstance(choice, str)]
        said = " ".join([item["question"], str(item.get("why") or ""), *choices, str(item.get("would_assume") or "")])
        key = fold(item["question"])
        faults = [words.QUESTION_UNSAFE] if unsafe(said) else []
        if key in before:
            faults.append(words.QUESTION_ASKED_BEFORE)
        elif key in seen:
            faults.append(words.QUESTION_TWICE)
        seen.add(key)
        out += [{"check": "question", "words": item["question"], "path": list(path), "fault": fault} for fault in faults]
    return out


# ---------------------------------------------------------------------------------------------- R5.9, every dispute covered

#: D512 (2): the states that say why a dispute has no findings (D478 (2)), and of them the one that must name another dispute.
REASONS = ("set aside by the advocate", "taken with another dispute", "waiting for the advocate's answer")
TAKEN_WITH = REASONS[1]


def coverage(advice, case_file) -> list[dict]:
    """R5.9 (D512 (2)): each dispute the advocate confirmed, as the case file will stand with the full advice, counted - its
    label and heading; findings, whether its entry holds at least one point of what the law requires; reason, the state saying
    why it has none, where it says so and says why; part, whether the advice has its own part on it, by label; and missing,
    what it lacks in the words file's words, empty where it is covered. Counting only: whether findings are sound, a reason
    holds or a part answers the dispute is the review's (D478 (6), (7))."""
    parts = {item.get("dispute") for item in advice.get("disputes") or () if _said(item.get("advice"))}
    worked = {label for label, entry in case_file.items() if _findings(entry)}
    counted = []
    for label in sorted((label for label, entry in case_file.items() if entry.get("confirmed") is True),
                        key=lambda label: (len(label), label)):
        entry = case_file[label]
        why = (entry.get("why_no_findings") or "").strip()
        reason = entry.get("state") if label not in worked and entry.get("state") in REASONS and why else ""
        missing = []
        if label not in worked and not reason:
            missing.append(words.NO_FINDINGS)
        elif reason == TAKEN_WITH:
            named = [other for other in case_file if other != label and _names_dispute(why, other, case_file[other])]
            if not named:
                missing.append(words.TAKEN_WITH_NONE)
            elif not any(other in worked for other in named):
                missing.append(words.TAKEN_WITH_UNWORKED.format(other=case_file[named[0]].get("heading", named[0])))
        if label not in parts:
            missing.append(words.NO_PART)
        counted.append({"dispute": label, "heading": entry.get("heading", ""), "findings": label in worked, "reason": reason,
                        "why": why if reason else "", "part": label in parts, "missing": missing})
    return counted


def _findings(entry) -> bool:
    """Whether a case-file entry holds findings: at least one point of what the law requires (D512 (2))."""
    return any(_said(point.get("requirement")) for point in entry.get("requirements") or () if isinstance(point, dict))


def _said(text) -> bool:
    return isinstance(text, str) and bool(text.strip())


def _names_dispute(text, label, entry) -> bool:
    """Whether a reason names a dispute: by its label as a whole word, or by its heading, case and spacing evened."""
    if re.search(r"(?<![\w])" + re.escape(label) + r"(?![\w])", text):
        return True
    heading = " ".join((entry.get("heading") or "").split()).casefold()
    return bool(heading) and heading in " ".join(text.split()).casefold()
