"""A judgment as someone asks for it: its parties, and beside them a citation, a court, a year, a case's number, a page (FR-12)."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from nm.authority_sources import citations
from nm.authority_sources.parties import BODIES, CUT_SHORT, FORMS, SHORT, STATES, Party, one_letter, party, sound

_KIND_OF_CASE = (r"(?:civil|criminal|crl?|cri|writ|special|leave|letters|patent|review|transfer|arbitration|original|second|first|regular|misc(?:ellaneous)?"
                 r"|contempt|appeals?|petitions?|suit|application|revision|reference|case|slp|w\.?\s?[pa]|c\.?\s?[ac]|crl\.?\s?[ap]|c\.?\s?r\.?\s?p"
                 r"|s\.?\s?a|a\.?\s?s|o\.?\s?s|c\.?\s?m\.?\s?a|l\.?\s?p\.?\s?a)\b[\s.]*(?:\((?:c|crl?|civil|criminal)\.?\)\s*)?")
_CASE_NUMBER = re.compile(rf"[\[(]?\s*(?:\b{_KIND_OF_CASE})*(?:\bnos?\b\.?\s*)?\d[\d\s,&-]*(?:\bof\b|/)\s*{citations.YEAR}\b\s*[\])]?", re.I)
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
_DATE = re.compile(rf"(?:\b(?:decided|dated|dt|on)\b[\s.]*)*(?:\b\d{{1,2}}(?:st|nd|rd|th)?[\s./-]+(?:{_MONTH}|\d{{1,2}})|\b{_MONTH}\s+\d{{1,2}})[\s.,/-]+({citations.YEAR})\b", re.I)
_CHILD = re.compile(r"\b[swd]\s*/\s*o\b\.?\s*[^,()]*?(?=\s+(?:v|vs|versus|and)\b|[,()&]|$)", re.I)
_YEAR_ALONE = re.compile(rf"[\[(]\s*({citations.YEAR})\s*[\])]|[\s,]({citations.YEAR})\s*$")
_PLACE = re.compile(r"[\s,(]*\b(?:at\s+)?(?:para(?:graph)?s?|pages?|pp?\.)\s*\d[\d\s,&-]*\)?|\bat\s+\d+\b", re.I)
_AT_THE_END = re.compile(r"\(([^()]*)\)\s*$|[,;]([^,;()]*)$")
#: What is said about a judgment around its name: "the decision in", "in re", "'s case", "reported in".
_ABOUT_IT = re.compile(r"^\W*(?:(?:in|the)\s+)*(?:(?:case|matter|judge?ment|decision|ruling)\s+(?:in|of)\s+(?:the\s+)?)+|^\W*(?:in\s+)?re\b\W"
                       r"|(?:'s|’s)?\s+(?:case|judge?ment)\W*$|\b(?:(?:as|and)\s+)?(?:reported|cited)\s+(?:in|at|as)\b", re.I)
_VERSUS = re.compile(r"\s(?:vs|versus|verses|vrs|v/s)\b\.?\s*|\sv\b\.?\s*", re.I)
#: What a "V." that is no initial can follow: a word, a State's initials, or a body that is called by its own; but not a title.
_PARTY_ENDS = re.compile(r"(?:\w\w|\bof\s+\w\.?\s?\w|^\W*(?:\w\.\s?){2,7}\w)\W*$", re.I)
_TITLE = re.compile(r"\b(?:smt|sri|shri|shree|kum|dr|mr|mrs|ms|m/s|messrs|prof|justice|late)\b\W*$", re.I)
#: Those who work in a court, and are a party by it: "Registrar, High Court of A.P.".
_OF_A_COURT = re.compile(r"\b(?:registrar|judges?|justice|officers?|employees?|staff)[\s(]*$", re.I)
_OF_ANDHRA = ("andhra pradesh", "telangana", "hyderabad")
SUPREME, HIGH = "supreme", "high"
#: Words that a slip can turn into a stranger's name.
_COMMON = sorted(word for one in BODIES | FORMS | {"versus", "others", "another"} | {part for name in STATES.values() for part in name.split()}
                 for word in (one, one[:-1] + "ies" if one[-1] == "y" else one + "s") if len(word) > 4)
_SOUNDS = {sound(word): word for word in _COMMON}


@lru_cache(maxsize=1 << 10)
def court(said: str) -> str:
    """Which court some words name: the Supreme Court, or a High Court by its State. The library's High Court has had several names, and is one
    court here. Nothing, if they name no court."""
    text = re.sub(r"[^a-z]", "", said.casefold().replace("honble", "").replace("hon'ble", "")).removeprefix("the").removesuffix("ofindia")
    if text in ("sc", "supremecourt", "apexcourt"):
        return SUPREME
    where = re.sub(r"highcourt|hc$|judicature|principalbench", "", text)
    if where == text and text not in ("ap", "ts", "tg"):
        return ""
    where = re.sub(r"^(?:of|at|for|the|state)+", "", where)
    state = STATES.get(where) or next((whole for one, whole in STATES.items() if len(one) > 5 and one in where), where)
    return f"{HIGH}, {_OF_ANDHRA[0] if state in _OF_ANDHRA else state}" if state else HIGH


def court_reported(series: str) -> str:
    """The one court whose judgments a series reports, if it reports only one's."""
    if series in ("scc", "scccri", "scr", "scale", "airscw") or re.fullmatch(r"(?:air|aironline|jt|sccol|scconline|in|manu)sc", series):
        return SUPREME
    where = re.fullmatch(r"(?:aironline|air|ilr|manu)(?!online$)([a-z&]+)|(ap|ts)hc", series)
    return f"{HIGH}, {where[1] if where[1] and where[1] not in ('ap', 'hyd', 'ts', 'tel') else _OF_ANDHRA[0]}" if where else ""


@dataclass(frozen=True)
class Asked:
    #: Two, or one if only one was given, or none.
    parties: tuple[Party, ...]
    citations: tuple[citations.Citation, ...]
    years: frozenset[int]
    court: str
    court_said: str
    #: What the library cannot be asked: a case's number, the day of a judgment, whose child a party is.
    unknown: tuple[str, ...]
    #: Words that may be the first letters of a longer name: those in capitals, and those that the library does not know.
    letters: frozenset[str]

    @classmethod
    def read(cls, name: str, known: Callable[[str], bool] = lambda word: True) -> Asked:
        cited, text = citations.find(name)
        years: set[int] = set()
        unknown: list[str] = []

        def aside(found: re.Match[str]) -> str:
            unknown.append(found[0].strip(" ,;()[]"))
            return " ; " if found.re is not _CHILD else " "

        def dated(found: re.Match[str]) -> str:
            years.add(int(found[1]))
            return aside(found)
        text, where, said = _the_court(_PLACE.sub(" ", _CHILD.sub(aside, _DATE.sub(dated, _CASE_NUMBER.sub(aside, text)))), years)
        text = re.sub(r"[A-Za-z]{4,}", lambda found: _meant(found[0], known), _ABOUT_IT.sub(" ", text))
        letters = {word.casefold() for word in re.findall(r"\b[A-Z]{3,8}\b", text)} if text.upper() != text else set()
        letters |= {word for word in re.findall(r"\b[a-z]{3,8}\b", text.casefold()) if not known(word)}
        read = [party(" ".join(side.split()).strip(" ,;:-")) for side in sides(text)]
        return cls(tuple(side for side in read if side.pieces), tuple(cited), frozenset(years), where, said, tuple(unknown), frozenset(letters))


def _the_court(text: str, years: set[int]) -> tuple[str, str, str]:
    """What is left of a name without the court and the year at its end, and the court. The year goes into `years`."""
    where = said = ""

    def dated(found: re.Match[str]) -> str:
        years.add(int(found[1] or found[2]))
        return " ; "
    while True:
        text = _YEAR_ALONE.sub(dated, text).rstrip(" ,;:=-") if not CUT_SHORT.search(text) else text
        last = _AT_THE_END.search(text)
        if last is None or _OF_A_COURT.search(text[:last.start()]):
            return text, where, said
        parts = [part.strip() for part in (last[1] or last[2] or "").split(",")]
        courts, dates = [part for part in parts if court(part)], [part for part in parts if re.fullmatch(citations.YEAR, part)]
        if any(part and part not in courts + dates and part.casefold() not in ("db", "fb") for part in parts):
            return text, where, said
        years.update(map(int, dates))
        where, said = (court(courts[0]), courts[0]) if courts else (where, said)
        text = text[:last.start()]


@lru_cache(maxsize=1 << 12)
def _slip_of(word: str) -> str | None:
    near = [common for common in _COMMON if one_letter(word, common) in ("slip", "vowel")]
    return near[0] if len(near) == 1 else None


def _meant(word: str, known: Callable[[str], bool]) -> str:
    """A common word of these names in place of a slip that is no name: "Limted", "Sttate", "Indiia"."""
    plain = word.casefold()
    if plain in _COMMON or plain in SHORT:
        return word
    return _SOUNDS.get(sound(plain)) or (word if known(plain) else _slip_of(plain) or word)


def sides(text: str) -> list[str]:
    """The two sides of a name. A "V." can be an initial: "K. V. Reddy v. State"."""
    text = f" {text} "
    marks = list(_VERSUS.finditer(text))
    marks = ([one for one in marks if len(one[0].strip(" .")) > 1] or [one for one in marks if one[0].strip()[0] == "v"]
             or [one for one in marks if _PARTY_ENDS.search(text[:one.start()]) and not _TITLE.search(text[:one.start()])])
    return [text[:marks[0].start()], text[marks[0].end():]] if marks else [text]
