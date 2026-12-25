"""What a reply says in its own sentences that code can count again: a sum, a last day, a figure taken from a calculation; and the paragraphs
and names it gives that nothing NM has writes (CR-06). Code is certain only where the sentence leaves no other way to read it. The rest is for the
independent reader, who has the whole matter in view.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from decimal import Decimal
from itertools import combinations, pairwise

from nm.checks.calculation import amounts_in
from nm.checks.sources import Sources
from nm.shared.labels import Citing
from nm.shared.projection import counted_on, full_dates_in, period_written

_COMES_TO = re.compile(r"\b(?:comes?|came|adds?\s+up|added\s+up|amounts?|sums?)\s+to\b|\b(?:totals?|totall?ed|totall?ing|makes?|making)\b|=", re.I)
#: Between those words and their figure nothing else may be said: "come to a total of Rs. 1,50,000".
_NOTHING_ELSE = re.compile(r"[\s*_:]*(?:(?:a|the)\s+total\s+of\s+)?[\s*_]*", re.I)
#: A sentence that speaks of any of these may count in another way than by adding up.
_OTHER_WAY = re.compile(r"%|\bper\b|interest|\btimes\b|\beach\b|\bevery\b|\*\s*\d|(?:(?<![a-z])x|×)\s*(?:(?:rs|inr)\b\.?|₹)?\s*\d|\brates?\b|months?|years?|days?",
                        re.I)
_TAKES_AWAY = re.compile(r"\b(?:less|minus|deduct\w*|balance|remain\w*|after|out of|of which|includ\w*|already|paid|refund\w*|credit\w*|set[- ]?off|from|but|only|not)\b", re.I)
#: What may stand between amounts that are plainly added, and between the last of them and "come to". Anything more may be another way of counting.
_ADDED = re.compile(r"\s*(?:,|\+|\band\b|\bplus\b)\s*(?:(?:the|a|an|of|for|costs?|in)\s+|[A-Za-z]+\s+){0,5}", re.I)
_TOGETHER = re.compile(r"[\s,]*(?:(?:which|that|they|both|these|together|in\s+all|in\s+total|for\s+[A-Za-z]+)[\s,]*){0,3}", re.I)
#: Words by which an amount or a period counts more than once, or only in part: "five cheques of Rs. 2,700", "a third of Rs. 60,000", "GST on Rs. 20,000".
_COUNT = "two three four five six seven eight nine ten eleven twelve".split()
_NOT_ONCE = re.compile(rf"\b(?:{'|'.join(_COUNT)}|[a-z]+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|dozen|couple|pair|several|many|both|twice|thrice|"
                       r"double|triple|half|halves|quarters?|thirds?|fourths?|fifths?|sixths?|eighths?|tenths?|parts?|shares?|portions?|second|further|another|"
                       r"additional|extra|more|plus)\b", re.I)
_OF_IT_ONLY = re.compile(r"\b(?:on|upon|over|above|under|below|at|by|to)\s+(?:the\s+)?$|\b\d+\s+[a-z]+\s+of\s+$", re.I)
_ITS_LENGTH = re.compile(r"(?:\b(?:[a-z]+teen|[a-z]+ty|hundred|and|an?|one|" + "|".join(_COUNT) + r"|\d+)\b[\s()-]+)+(?:calendar\s+)?(?:days?|weeks?|fortnights?|months?|years?)\b", re.I)
_NOT_PLAIN = re.compile(r"\?|\b(?:round\w*|about|around|roughly|nearly|almost|approx\w*|another|others?|more|some|if|so|with)\b", re.I)
#: A sentence that tells what somebody else counts or claims, or that calls a sum or a day wrong, may give one that does not come out, and rightly.
_OF_ANOTHER = re.compile(r"\b(?:say(?:s|ing)?|said|stat(?:es?|ed|ing)|claim\w*|alleg\w*|assert\w*|contend\w*|argu\w*|demand\w*|according|puts?|gives?|gave|records?|"
                         r"recorded|shows?|showed|wrong\w*|incorrect\w*|mistak\w*|errors?)\b", re.I)
#: More amounts than this in one sentence are not tried in every way.
_MOST = 8
_ENDS_ON = re.compile(r"[\s,]*(?:that\s+)?(?:will\s+|would\s+)?(?:ends?|ended|expires?|expired|runs?\s+out|ran\s+out|lapses?|lapsed|closes?|closed|(?:is|are)\s+over)"
                      r"\s+(?:on\s+)?", re.I)
_FROM = re.compile(r"\b(?:from|after)\s+(?:the\s+)?$", re.I)
_TELLS_A_LAST_DAY = re.compile(r"\b(?:last\s+(?:day|date)|deadline|ends?|ended|expires?|expired|runs?\s+out|by|until|before)\b", re.I)
_COUNTED_OTHERWISE = re.compile(r"holiday|sunday|saturday|exclud|includ|extend|working|clear\s+days|reopen", re.I)
#: What stands in a sentence and is none of its words: labels, the marks of bold type, and the "/-" after an amount.
_NO_WORDS = re.compile(r"\[[^\[\]\n]*\]|\*\*|__|/-")
_A_NUMBERED_PLACE = re.compile(r"\b(paragraph|para|clause|section|article|rule)s?\.?\s+(\d+[A-Z]?)\b", re.I)
_OF_A_MESSAGE = re.compile(r"\s+(?:of|in)\s+your\s+(?:own\s+)?message\b", re.I)
_A_NAME = re.compile(r"[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})*")
_NO_NAME = frozenset("""January February March April May June July August September October November December Monday Tuesday Wednesday Thursday Friday
    Saturday Sunday Act Acts Court Courts High Supreme District Sessions Magistrate Judge Section Sections Order Rule Rules Article Code Civil Criminal
    Procedure Limitation Contract Evidence Constitution India Indian State Union Government Paragraph Clause Page Paper Papers Notice Reply Issue Board
    The This That These Those They There Then Their Your You Our His Her Its And But For From With Without When Where While What Which Who Whether How Why
    Yes Not Now Here Please Before After Until Unless Since Because Although Also Only Both Each Every Any All One Two Three First Second Third Next Last
    However Therefore Thus Under Within Once Even Still May Can Could Should Would Must Shall Will Are Was Were Has Have Had Does Did Let See Ask Send
    File Check Draft Drafts Advocate Client Tenant Landlord Plaintiff Defendant Petitioner Respondent Complainant Accused Annexure Schedule Rupees Lakh
    Crore Sources Note Original English Hindi Telugu Urdu Translation""".split())


@dataclass(frozen=True)
class Slip:
    """One place that does not come out, in the words of the lead's checks and of the advocate's note below the reply; or a doubt."""
    start: int
    end: int
    wrong: str
    told: str | None = None


#: Eleven months from 1 January end on 30 November in most agreements: so a day given one too early may count its first day in.
_FIRST_DAY_IN = " The sentence gives the day before, which counts the first day in, as a term in an agreement often does and a time given by law does not."


def slips(points: Iterable[tuple[int, str]], citing: list[Citing], sources: Sources) -> Iterator[Slip]:
    """`points` are the sentences of a reply with where each begins, what it quotes left blank: a quoted sum or name is its source's own."""
    numbered, named = [], []
    for start, point in points:
        here = [label for one in citing if start <= one.start < start + len(point) for label in one.cites]
        said = _NO_WORDS.sub(lambda one: " " * len(one[0]), point)
        for found in (_sum(said), _period(said)):
            if found:
                yield Slip(start, start + len(point), *found)
        yield from _not_in_the_calculation(start, said, here, sources)
        numbered += [(start + one.start(), start + one.end(), one[0], one[2], bool(_OF_A_MESSAGE.match(said, one.end())), here)
                     for one in _A_NUMBERED_PLACE.finditer(said)]
        if here and all(label[0] in "MD" for label in here) and all(map(sources.is_typed, here)):
            named += [(start + one.start(), one[0], here, not said[:one.start()].strip(" *_->#\"'(")) for one in _A_NAME.finditer(said)]
    yield from _numbered_places(numbered, sources)
    yield from _names(named, sources)


def _money(amount: Decimal) -> str:
    whole, _, part = f"{amount:.2f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    while len(head) > 2:
        head, tail = head[:-2], f"{head[-2:]},{tail}"
    return "Rs. " + (f"{head},{tail}" if head else tail) + ("" if part == "00" else f".{part}")


def _sum(said: str) -> tuple[str, str | None] | None:
    """The amounts of a sentence that are said to come to another. In every way of adding or taking away a doubt is raised only where none does."""
    amounts = amounts_in(said)
    places = [(start, end) for _, start, end in amounts]
    for words in _COMES_TO.finditer(said):
        parts = [one for one, _, end in amounts if end <= words.start()]
        result = next((one for one, start, _ in amounts if start >= words.end() and _NOTHING_ELSE.fullmatch(said[words.end():start])), None)
        if result is None or not 2 <= len(parts) <= _MOST or _OTHER_WAY.search(said):
            continue
        ways = {sum(some) for size in range(2, len(parts) + 1) for some in combinations(parts, size)}
        ways |= {abs(2 * one - sum(some)) for size in range(2, len(parts) + 1) for some in combinations(parts, size) for one in some}
        if result in ways:
            continue
        those = places[:len(parts)]
        plain = (all(_ADDED.fullmatch(said[end:start]) for (_, end), (start, _) in pairwise(those)) and _TOGETHER.fullmatch(said[those[-1][1]:words.start()])
                 and not _NOT_PLAIN.search(said) and _each_once(said, those) and not _repeated(result, parts))
        gives = f"NM's own sum of these amounts is {_money(sum(parts))}, and not {_money(result)}."
        if not plain or _TAKES_AWAY.search(said) or _OF_ANOTHER.search(said):
            return "Code could not make these amounts come to the one that is given. Work it out.", None
        return gives + " Give the sum that they come to, or say which amounts it is made up of.", gives
    return None


def _each_once(said: str, places: list[tuple[int, int]]) -> bool:
    """Whether a sentence takes each of its amounts once and whole, as far as code can tell. "The two payments, …" only says how many they are."""
    opening = {one.lower() for one in _NOT_ONCE.findall(said[:places[0][0]])} - {dict(enumerate(_COUNT, 2)).get(len(places))}
    return (not opening and not any(_NOT_ONCE.search(re.sub(r"^\s*plus\b", "", said[end:start], flags=re.I)) for (_, end), (start, _) in pairwise(places))
            and not any(_OF_IT_ONLY.search(said[:start]) for start, _ in places))


def _repeated(result: Decimal, parts: list[Decimal]) -> bool:
    """Whether the sum comes out where one amount, or all of them, count up to twelve times: "the instalments of Rs. 50,000"."""
    beyond = result - sum(parts)
    return beyond > 0 and any(one and beyond % one == 0 and beyond / one < 12 for one in (*parts, sum(parts)))


def _period(said: str) -> tuple[str, str | None] | None:
    """A period that is said to run from one full date and to end on another."""
    dates = full_dates_in(said)
    if len(dates) != 2:
        return None
    (first, begins, after), (last, at, _) = dates
    plain = bool(_FROM.search(said[:begins]) and _ENDS_ON.fullmatch(said[after:at]) and (period := period_written(said[:begins])))
    if not plain:
        # "The last day" is no length of time.
        period = period_written(re.sub(r"\blast day\b", "deadline", said, flags=re.I))
        if not period or not re.search(r"\b(?:from|after|of)\b", said, re.I) or not _TELLS_A_LAST_DAY.search(said) or \
                (counted_on(last, period) - first).days in (0, 1):                      # the last day stands first in the sentence
            return None
    day = counted_on(first, period)
    if day == last:
        return None
    gives = f"NM's own count of this period gives {day.day} {day:%B %Y}, the day it runs from left out."
    if (day - last).days == 1:
        return gives + _FIRST_DAY_IN, None
    if not plain:
        return "This gives a period and two dates, and by code's own count the one does not lead to the other. Work out whether the last day is right.", None
    if _COUNTED_OTHERWISE.search(said) or _OF_ANOTHER.search(said) or _NOT_ONCE.search(_ITS_LENGTH.sub(" ", said[:begins], count=1)):
        return gives + " The sentence gives another day, and may say why.", None
    return gives + " Give that day. If the law counts it in another way here, explain that in the response.", gives


def _not_in_the_calculation(start: int, said: str, here: list[str], sources: Sources) -> Iterator[Slip]:
    """An amount that a sentence takes from NM's own calculation, and that neither it nor anything else cited there gives."""
    if not any(label.startswith("C") and sources[label] for label in here):
        return
    texts = [found.get("words") or "" for label in here if (found := sources[label])]
    known = {Decimal(one.replace(",", "")) for text in texts for one in re.findall(r"\d[\d,]*(?:\.\d+)?", text)} | {
        one for text in texts for one, _, _ in amounts_in(text)}
    for amount, begins, ends in amounts_in(said):
        if amount not in known:
            yield Slip(start + begins, start + ends, "This amount is in neither the inputs nor the result of the calculation that is cited for it.")


def _numbered_places(numbered: list[tuple[int, int, str, str, bool, list[str]]], sources: Sources) -> Iterator[Slip]:
    """A paragraph, clause or section that is named by its number, where nothing NM has writes that number."""
    wanted = [one for one in numbered if not any(re.search(rf"\b{one[3]}\b", (sources[label] or {}).get("points_to", "")) for label in one[5])]
    for (start, end, words, number, of_message, _), found in zip(
            wanted, sources.trace((number, tuple(here)) for *_, number, _, here in wanted), strict=True):
        if found.there or found.elsewhere or found.runs_over:
            continue
        # Paragraphs without numbers can be counted, so what decides is how many the longest message could have at most.
        most = max((len(re.split(r"[.!?\n]+", sources[one]["words"])) for one in sources.messages()), default=0) if of_message and number.isdigit() else None
        if most is not None and int(number) <= most:
            continue
        if most is not None:
            yield Slip(start, end, f"None of the advocate's messages has a paragraph {number}. Name the place where the words stand, or leave the point out.",
                       f"None of your messages has a paragraph {number}.")
        else:
            yield Slip(start, end, f"The number of this place, {number}, is in nothing that NM was given or has read. It may not exist, or may only be numbered in "
                                   "a way that NM cannot see.")


def _names(named: list[tuple[int, str, list[str], bool]], sources: Sources) -> Iterator[Slip]:
    """Names in sentences that rest on typed messages and papers alone, and that nothing NM has writes. One doubt holds them all."""
    # An ordinary word has a capital too where a sentence begins, so one that stands there alone is left out.
    parts = [(start, word, here) for start, run, here, opens in named if not opens or len(run.split()) > 1
             for word in run.split() if word not in _NO_NAME]
    traced = sources.trace((word, tuple(here)) for _, word, here in parts)
    lost = {word: start for (start, word, _), found in reversed(list(zip(parts, traced, strict=True))) if not (found.there or found.elsewhere)}
    if lost:
        start = min(lost.values())
        yield Slip(start, start + 1, "Code did not find these in anything that NM was given, and they may be names written wrongly: " +
                   ", ".join(sorted(lost, key=lost.get)[:10]) + ".")
