"""How a judgment's report is cited, read as one key, so that a judgment is found by any citation the library holds for it, however that is written
(FR-12): "(1999) 1 SCC 1", "1999 (1) S.C.C. 1" and "1999 SCC (1) 1" are one citation.

Taken from the archive (DR-019): `Archived/nm/shared/citation_contracts.py`, which measured on the library which ways of writing a reporter name one
series and which do not. ALT is not Andh LT, ALD is not Andh LD, and ALD (Cri) and ALD (Crl) were found to disagree, so they stay apart here too.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

YEAR = r"(?:18|19|20)\d\d"
#: A word is read to its end or not at all, so that a long run of letters is not tried in every way it could be cut.
_WORD = r"(?:[a-z&][a-z&.]*(?![a-z&.])|\([a-z&.\s]+\))"
_SUPPLEMENT = r"\(?\s*supp?l?(?:ement(?:ary)?)?(?![a-z])\.?\s*\)?"
_VOLUME = r"[\[(]\s*\d{1,3}\s*[\])]"
#: A volume without brackets. The library writes many without a space too: "(1999)1SCC1". Its reporter then has capitals, as "3rd" has not.
_BARE_VOLUME = r"\d{1,3}(?=\s|(?-i:[A-Z]))"
#: The reporters that come before their year: "AIR 2004 SC 1950", "JT 1999 (1) SC 100".
_NAME_FIRST = re.compile(rf"(?<![a-z.])(?P<name>a\.?\s?i\.?\s?r\.?(?:\s*on\s?line)?|j\.?\s?t\.?|i\.?\s?l\.?\s?r\.?)\s*[\[(]?(?P<year>{YEAR})[\])]?\s*"
                         rf"(?P<volume>{_VOLUME}|\d{{1,3}}(?=\s))?\s*(?P<court>(?:{_WORD}\s*){{1,4}})(?P<page>\d{{1,5}})(?![\d/])", re.I)
#: All the others: "(1999) 1 SCC 1", "2007(4)ALD137", "1991 Supp (2) SCC 40", "1984 AIR 121". The volume may stand before the name or after it.
_YEAR_FIRST = re.compile(rf"(?<![\w/])[\[(]?(?P<year>{YEAR})[\])]?\s*(?P<before>(?:(?:{_SUPPLEMENT}|{_VOLUME}|{_BARE_VOLUME})\s*){{0,3}})"
                         rf"(?P<name>(?:{_WORD}\s*){{1,4}}?)(?P<after>(?:(?:{_SUPPLEMENT}|{_VOLUME})\s*){{0,2}})(?P<page>\d{{1,5}})(?![\d/])", re.I)
#: A database's own number: "MANU/SC/0123/1999".
_NUMBERED = re.compile(rf"(?<!\w)(?P<name>manu)\s*/\s*(?P<court>[a-z]{{2,4}})\s*/\s*(?P<page>\d{{1,5}})\s*/\s*(?P<year>{YEAR})(?!\w)", re.I)
#: Words that stand between a year and a number, and name no reporter.
_NO_REPORTER = re.compile(r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
                          r"|at|and|by|case|dated|decided|in|judge?ment|nos?|of|on|order|pages?|paras?|paragraphs?|sections?|the|v|vs|versus|with)\b", re.I)
#: One series under more than one name, by the letters of the name.
_ONE_SERIES = {"supremecourtcases": "scc", "scccrl": "scccri", "scccriminal": "scccri", "supremecourtreports": "scr", "altcrl": "altcri", "crlj": "crilj",
               "crllj": "crilj", "criminallj": "crilj", "criminallawjournal": "crilj", "airsupremecourt": "airsc", "airandhrapradesh": "airap",
               "airandhpra": "airap", "aironlinesupremecourt": "aironlinesc", "jt": "jtsc"}


@dataclass(frozen=True)
class Citation:
    said: str
    #: The reporter by its letters alone, with the court where its numbering begins again for each: "scc", "airsc".
    series: str
    year: int
    volume: str
    page: int

    @property
    def key(self) -> tuple[str, int, str, int]:
        return self.series, self.year, self.volume, self.page


@lru_cache(maxsize=1 << 10)
def _series(name: str) -> tuple[str, str]:
    """The reporter that some words name, if they name one, and "s" if they name its supplement."""
    if _NO_REPORTER.search(name):
        return "", ""
    plain, supplements = re.subn(_SUPPLEMENT, " ", name, flags=re.I)
    letters = re.sub(r"[^a-z&]", "", plain.casefold())
    return _ONE_SERIES.get(letters, letters), "s" if supplements else ""


def _read(found: re.Match[str]) -> Citation | None:
    parts = found.groupdict("")
    around = parts.get("before", "") + parts.get("after", "") + parts.get("volume", "")
    series, supplement = _series(parts["name"] + parts.get("court", ""))
    if not series:
        return None
    if re.search(_SUPPLEMENT, around, re.I):
        supplement = "s"
    volume = re.search(r"\d+", around)
    return Citation(" ".join(found[0].split()), series, int(parts["year"]), supplement + (str(int(volume[0])) if volume else ""), int(parts["page"]))


def find(text: str) -> tuple[list[Citation], str]:
    """The citations in some words, and the words without them."""
    citations: list[Citation] = []

    def take(found: re.Match[str]) -> str:
        if (one := _read(found)) is None:
            return found[0]
        citations.append(one)
        return " ; "
    # The courts' own numbers are written with colons: "2023:INSC:123".
    text = re.sub(r"(?<=\w):(?=\w)", " ", text)
    for form in (_NUMBERED, _NAME_FIRST, _YEAR_FIRST):
        text = form.sub(take, text)
    return citations, text
