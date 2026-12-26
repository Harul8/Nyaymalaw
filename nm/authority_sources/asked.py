"""A judgment as someone asks for it: its parties, and beside them a citation, a court, a year, a case's number, a page (FR-12)."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from nm.authority_sources import citations
from nm.authority_sources.courts import COMMON, TABLE
from nm.authority_sources.parties import BODIES, SHORT, STATES, Party, one_letter, party, sound

_KIND_OF_CASE = (r"(?:civil|criminal|crl?|cri|writ|special|leave|letters|patent|review|transfer|arbitration|original|second|first|regular|misc(?:ellaneous)?"
                 r"|contempt|appeals?|petitions?|suit|application|revision|reference|case|s\.?\s?l\.?\s?p|w\.?\s?[pa]|c\.?\s?[ac]|crl\.?\s?[ap]|c\.?\s?r\.?\s?p"
                 r"|s\.?\s?a|a\.?\s?s|o\.?\s?s|c\.?\s?m\.?\s?a|l\.?\s?p\.?\s?a)\b[\s.]*(?:\((?:c|crl?|civil|criminal)\.?\)\s*)?")
_CASE_NUMBER = re.compile(rf"[\[(]?\s*(?:\b{_KIND_OF_CASE})*(?:\bnos?\b\.?\s*)?(?<![\d/])\d[\d\s,&-]*(?:\bof\b|/)\s*{citations.YEAR}\b\s*[\])]?", re.I)
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
_DATE = re.compile(rf"(?:\b(?:decided|dated|dt|on)\b[\s.]*)*(?:\b\d{{1,2}}(?:st|nd|rd|th)?[\s./-]+(?:{_MONTH}|\d{{1,2}})|\b{_MONTH}\s+\d{{1,2}})[\s.,/-]+({citations.YEAR})\b", re.I)
_CHILD = re.compile(r"\b[swd]\s*/\s*o\b\.?\s*[^,()]*?(?=\s+(?:v|vs|versus|and)\b|[,()&]|$)", re.I)
_YEAR_ALONE = re.compile(rf"[\[(]\s*({citations.YEAR})\s*[\])]|[\s,]({citations.YEAR})\s*$")
_PLACE = re.compile(r"[\s,(]*\b(?:para(?:graph)?s?|pages?|pp?\.)\s*\d[\d\s,&-]*\)?|\bat\s+\d+\b", re.I)
_AT_THE_END = re.compile(r"\(([^()]*)\)\s*$|[,;]([^,;()]*)$")
#: What is said about a judgment around its name: "the decision in", "in re", "'s case", "reported in".
_ABOUT_IT = re.compile(r"^\W*(?:(?:in|the)\s+)*(?:(?:case|matter|judge?ment|decision|ruling)\s+(?:in|of)\b\s*)+|^\W*(?:in\s+)?re\b\W"
                       r"|(?:'s|’s)?\s+(?:case|judge?ment)\W*$|\b(?:as\s+)?(?:reported|cited)\s+(?:in|at|as)\b", re.I)
_VERSUS = re.compile(r"\s(?:vs|versus|verses|vrs|v/s)\b\.?\s*|\sv\b\.?\s*", re.I)
#: What a "V." that is no initial can follow: a word, a State's initials, or a body that is called by its own; but not a title.
_PARTY_ENDS = re.compile(r"(?:\w\w|\bof\s+\w\.?\s?\w|^\W*(?:\w\.\s?){2,7}\w)\W*$", re.I)
_TITLE = re.compile(r"\b(?:smt|sri|shri|shree|kum|dr|mr|mrs|ms|messrs|prof|justice|late)\b\W*$", re.I)
#: Those who work in a court, and are a party by it: "Registrar, High Court of A.P.".
_OF_A_COURT = re.compile(r"\b(?:registrar|judges?|justice|officers?|employees?|staff)[\s(]*$", re.I)
_OF_ANDHRA = ("andhra pradesh", "telangana", "hyderabad")
#: The last year in which these had one High Court.
_IN_COMMON = max(line.years[1] for line in TABLE if line.court == COMMON)
SUPREME, HIGH = "supreme", "high"
#: Words that a slip can turn into a stranger's name.
_COMMON = sorted(word for one in BODIES | {"versus", "others", "another"} | {part for name in STATES.values() for part in name.split()}
                 for word in (one, one[:-1] + "ies" if one[-1] == "y" else one + "s") if len(word) > 4)
_SOUNDS = {sound(word): word for word in _COMMON}


@lru_cache(maxsize=1 << 10)
def court(said: str, year: int | None = None) -> str:
    """Which court some words name: the Supreme Court, or a High Court by its State. The High Court that Telangana and Andhra Pradesh shared has had
    several names, and is one court here. For a year after it, each of the two has its own. Nothing, if they name no court."""
    text = re.sub(r"\b([a-z])\.\s?(?=[a-z]\b)", r"\1", said.casefold())  # "H.C. of A.P."
    text = " ".join(re.sub(r"hon'?ble|\bthe\b|[^a-z]+", " ", text).split())
    if re.fullmatch(r"(?:sc|(?:supreme|apex) court)(?: of india)?", text):
        return SUPREME
    where = re.sub(r"\bhigh court\b|hc\b", " ", text)
    if where == text and text not in ("ap", "ts", "tg"):
        return ""
    # "Of A.P. at Amaravati", but "of Judicature at Madras".
    named, seat = ("".join(re.sub(r"\b(?:of|for|state|judicature)\b", " ", one).split()) for one in f"{where} at ".split(" at ")[:2])
    return _high_court(named or seat, year)


def _high_court(where: str, year: int | None) -> str:
    state = STATES.get(where) or next((whole for one, whole in STATES.items() if len(one) > 2 and one in where), where)
    if state in _OF_ANDHRA:
        andhra, telangana, _ = _OF_ANDHRA
        state = andhra if year is None or year <= _IN_COMMON or state == andhra else telangana  # Whose court has its seat at Hyderabad.
    return f"{HIGH}, {state}"


def may_be(one: str, other: str) -> bool:
    """Whether two courts may be the same. A High Court that is not named may be any, and so may a court that could not be read."""
    return one.startswith(other) or other.startswith(one)


def court_reported(series: str, year: int) -> str:
    """The one court whose judgments a series reports, if it reports only one's: "AIR SC", "SCC OnLine AP", "INSC", "TSHC"."""
    if series in ("scc", "scccri", "scr", "scale", "airscw", "insc"):
        return SUPREME
    found = re.fullmatch(r"(?:aironline|air(?!online$)|jt|ilr|manu|scconline|sccol)([a-z&]+)|([a-z]+)hc", series)
    if found is None:
        return ""
    where = found[1] or found[2]
    return SUPREME if where == "sc" else _high_court({"hyd": "hyderabad", "tel": "telangana", "tl": "telangana"}.get(where, where), year)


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
            return " ; "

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
        text = _YEAR_ALONE.sub(dated, text).rstrip(" ,;:=-")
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
