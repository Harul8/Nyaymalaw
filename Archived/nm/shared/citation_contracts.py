"""How an advocate writes a provision reference. ONE copy, and this is it.

THE SECOND COPY BIT, EXACTLY AS THE RULE SAYS IT WILL
------------------------------------------------------
`nm/Archives/legal_brain/verify/grounding.py` had a pattern for reading provision references out of
emitted text. `nm/Archives/legal_brain/retrieve/corpus_evidence.py` had a different one for reading
them out of a question. When the first was hardened against a false positive --
`O.S. 442/2023` parsing as "section 442", because `O.S. 442` contains `S. 442`
-- the second was not, because nothing connected them.

The consequence, found by running one realistic seven-turn scenario rather than
a unit test:

    "We act for the plaintiff in O.S. 442/2023 ... what is the step under
     section 6 of the Specific Relief Act?"

retrieved SECTION 442 of the Specific Relief Act, found nothing (there is no
s.442), reported NOT_HELD -- and the grounding gate then correctly withheld the
whole turn because the answer cited s.6 and s.6 had never been retrieved. Two
correct components, one wrong answer, and the defect living in the gap between
them.

CLAUDE.md's rule 4 is the fix: the question is not "where is the other copy"
but "what makes a second copy impossible". This module is that answer. Both
call sites import from here, and `tests/test_citation_patterns.py` asserts that
neither defines its own.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from nm.shared.clock_contracts import FORUM
from nm.shared.text_contracts import fold

# The two guards, each learned by firing wrongly:
#
#   (?<![A-Za-z]\.)   a section marker preceded by another abbreviation
#                     letter-dot belongs to that abbreviation. `O.S. 442` is an
#                     Original Suit; `R.S.A. 12` a Regular Second Appeal.
#   (?![/ ]\s*(?:of\s*)?\d{4})
#                     `442/2023` and `442 of 2023` are numbers of record. No
#                     one writes a section that way.
_NOT_ABBREV = r"(?<![A-Za-z]\.)"
_NOT_CASE_NUMBER = r"(?![/ ]\s*(?:of\s*)?\d{4})"
_NUM = _NOT_CASE_NUMBER + r"(\d+[A-Za-z]{0,2})"

#: A section reference: `section 138`, `s. 6`, `sec 53A`.
SECTION = re.compile(_NOT_ABBREV + r"\b(?:sections?|sec\.?|s\.)\s*" + _NUM + r"\b", re.I)

#: A Schedule Article: `Article 65`, `art. 137`.
ARTICLE = re.compile(r"\b(?:articles?|art\.)\s*" + _NUM + r"\b", re.I)

#: An Order of the CPC: `Order XXXIX`.
ORDER = re.compile(r"\b(?:order)\s+([IVXL]+)\b", re.I)

#: Every provision reference in one pass, for coverage checking.
ANY_PROVISION = re.compile(
    SECTION.pattern + "|" + ARTICLE.pattern + "|" + ORDER.pattern, re.I)

#: A case name. Requires the ` v ` pivot with a capitalised token on each side,
#: so ordinary prose does not match. A false positive here withholds a good
#: turn, which is a real cost -- but a false NEGATIVE puts an invented citation
#: in front of a judge.
_PIVOT = r"(?:v\.?|vs\.?|versus)"
CASE = re.compile(
    r"\b([A-Z][\w.&'-]*(?:\s+[A-Z][\w.&'-]*){0,5})\s+"
    + _PIVOT + r"\s+"
    r"([A-Z][\w.&'-]*(?:\s+[A-Z][\w.&'-]*){0,5})")


#: A provision unit that NAMES ITS OWN KIND. An Act is not made only of
#: sections: the Limitation Act's periods are SCHEDULE ARTICLES, the CPC's
#: procedure is ORDERS and RULES, and a constitution has ARTICLES throughout.
#: Where the unit says what it is, it is rendered as it says.
_NAMES_ITS_KIND = re.compile(
    r"^\s*(article|order|rule|schedule|clause|regulation|part|chapter|form|"
    r"proviso|paragraph|para)\b", re.I)


#: The prefix the store adds to India Code names: "Telangana 1960 0 ", "Union Of India 1963 1 ".
_LISTING_PREFIX = re.compile(r"^(?:Telangana|Union Of India)\s+\d{4}\s+\d+\s+", re.I)
_TITLE_YEAR = re.compile(r"\b(?:1[6-9]|20)\d\d\b")
_ID_YEAR = re.compile(r"_((?:1[6-9]|20)\d\d)$")
#: The State's name as statute titles print it.
STATE_NAME = re.compile(r"\bAndhra\s+Pradesh\b|\bA\.\s?P\.|\bAP\b")
TELANGANA = re.compile(r"\bTelangana\b", re.I)
TELANGANA_AREA = re.compile(r"\(\s*Telangana\s+Area\s*\)", re.I)
#: Central Acts named after the State keep their names (checked 11 October 2026 against
#: the held copies' enacting formula; any further one is flagged by
#: pipeline/instrument_copies.py for review before it can be renamed by mistake).
CENTRAL_ACTS_NAMED_FOR_THE_STATE = frozenset(title.casefold() for title in (
    "The Andhra Pradesh And Madras (Alteration Of Boundaries) Act, 1959",
    "The Andhra Pradesh And Mysore (Transfer Of Territory) Act, 1968",
    "The Andhra Pradesh Legislative Council Act, 2005",
    "Andhra State Act, 1953",
    # Added with the Act store rebuilt from India Code (19 Oct 2026): Parliament's Act 6 of 2014.
    "The Andhra Pradesh Reorganisation Act, 2014",
))


def without_listing_prefix(stored: str) -> str:
    """A stored statute name with the store's listing prefix taken off, and nothing else changed. ONE COPY of that pattern
    (plan AN.53, 53j, D225; AN.48 register item 7): what shows an Act's name to the advocate takes it from here."""
    return _LISTING_PREFIX.sub("", stored or "")


def statute_own_title(stored: str, act_id: str = "") -> str:
    """A held statute's own title: the store's listing prefix removed, and the year taken
    from its identifier when the stored name lacks it. No renaming."""
    title = " ".join(without_listing_prefix(stored).split())
    year = _ID_YEAR.search(act_id or "")
    if year and not _TITLE_YEAR.search(title):
        title = f"{title}, {year.group(1)}"
    return title


def statute_title(stored: str, act_id: str = "") -> str:
    """The name a held statute is shown under. ONE COPY, and this is it.

    Owner decisions of 10-11 October 2026: every Andhra Pradesh State law is shown as
    a Telangana law. The store's listing prefix ("Union Of India 1980 10 ") is not
    part of any title; a source whose name lacks its year takes it from its identifier.
    A title already led by Telangana is a Telangana instrument, so an Andhra Pradesh
    body it names keeps its name; central Acts named after the State keep theirs. This
    names the instrument only -- the statute's own words are never changed, so quotes
    stay exact. Saved responses replay under the rendering version they were made
    with; a changed rule is a new rendering version, never a silent edit.
    """
    title = statute_own_title(stored, act_id)
    if (title.casefold() in CENTRAL_ACTS_NAMED_FOR_THE_STATE
            or re.match(r"(?:The\s+)?Telangana\b", title, re.I) or not STATE_NAME.search(title)):
        return title
    renamed = STATE_NAME.sub(FORUM, title)
    renamed = re.sub(r"Telangana\s*\(\s*Telangana\s+Area\s*\)", FORUM, renamed, flags=re.I)
    return " ".join(renamed.split())


#: A key's closing year: "limitation act 1963", "<name> act 1317 fasli".
_KEY_YEAR = re.compile(r"\s+(?:1\d{3}|20\d\d)(?:\s+fasli)?$")


def instrument_key(title: str) -> str:
    """Same instrument, whichever State name or source spelling a copy carries.
    ONE COPY: the one-copy register (pipeline/instrument_copies.py) groups held copies
    by it, and research matches the Acts a plan names against those groups by it."""
    text = TELANGANA_AREA.sub(" ", title or "")
    text = STATE_NAME.sub(" state ", text)
    text = TELANGANA.sub(" state ", text).lower()
    text = re.sub(r"\bthe\b", " ", text)
    return fold(text)  # the words are text_contracts', their one owner (tests/test_one_fold.py)


def instrument_candidates(name: str, held_keys, aliases=None) -> tuple[str, ...]:
    """Held instruments a named Act may be, as search candidates only.

    The exact key when it is held; otherwise every held key with the same title apart
    from its year (a name given without a year, or with one no held copy carries). An
    ambiguous name keeps every candidate: this ranks search, never resolves identity.

    aliases (plan AN.47, D129-D131): the owner's CHECKED short forms (act_alias_index). Tried only where the name
    finds nothing by itself, so no name that finds an Act without them finds another with them. A short form
    proposes every held Act its alias names; a year written beside it must be the first year of one of them (the
    judgments' resolver says the same), and an Act the library does not hold proposes nothing. No narrowing by the
    years an Act was in force: a search has no judgment date, and what applied on a matter's dates is for the answer.
    """
    key = instrument_key(name)
    if not key:
        return ()
    if key in held_keys:
        return (key,)
    title = _KEY_YEAR.sub("", key)
    same_title = tuple(sorted(held for held in held_keys if _KEY_YEAR.sub("", held) == title))
    if same_title or not aliases:
        return same_title
    entry = aliases.get(key) or aliases.get(title)
    if not entry:
        return ()
    written = _written_year(key)
    return tuple(sorted({act["key"] for act in entry["acts"]
                         if act.get("key") in held_keys and (written is None or act.get("from") == written)}))


def _written_year(key: str) -> int | None:
    """The year a key closes on - the year written in an Act's name - or none. ONE COPY: the search's candidates, the reading of a
    named section and the judgments' resolver all ask it."""
    closing = _KEY_YEAR.search(key)
    return int(closing.group().split()[0]) if closing else None


#: Code's reason where a section is named in an Act of a year we do not hold while an Act of that title and another year is held.
ANOTHER_YEAR_HELD = "We hold an Act of this name of another year, not of the year written"


def instruments_to_read(name: str, held_keys, aliases=None) -> tuple[tuple[str, ...], str]:
    """Held instruments a section named in this Act may be READ from by its number, and code's reason where it is none because
    of the year (plan AN.51, 51a, D195; the review's F-02; AN.48 register item 8).

    As instrument_candidates - the exact name, every held Act of the title where no year is written, a checked short form -
    with ONE difference: a year written in the name that no held Act of that title carries reads nothing. The search may
    still rank by the other year's Act (instrument_candidates is unchanged), but a section's number in the Act of one year is
    not that number in the Act of another, so its words are never shown under the name written. The judgments' resolver
    (ActResolver.resolve) answers a written year the same way; both read the year through _written_year.
    """
    key = instrument_key(name)
    candidates = instrument_candidates(name, held_keys, aliases)
    if not key or key in held_keys or _written_year(key) is None:
        return candidates, ""
    title = _KEY_YEAR.sub("", key)
    if any(_KEY_YEAR.sub("", held) == title for held in held_keys):
        return (), ANOTHER_YEAR_HELD
    return candidates, ""


def provision_label(act: str, unit: str) -> str:
    """One rendering of "this provision of this Act". ONE COPY, and this is it.

    THE MEASURED DEFECT, 23 September 2026, on a live matter. A possession
    brief was served this, as the authority it rested on:

        Limitation Act, 1963 s.Article_64 -- "For possession of immovable
        property based on previous possession"

    `s.Article_64`. Four sites built the reference as `f"{act} s.{section}"`,
    hard-coding the prefix for EVERY provision -- and the corpus's
    `section_number` column holds `Article_64` for a schedule article just as
    it holds `53A` for a section. The advocate reads a citation that does not
    exist in the form given, on the one line whose whole job is to let them
    check the source themselves.

    THE GENERAL RULE: THE PREFIX BELONGS TO THE UNIT'S KIND, NOT TO THE
    RENDERER. An Act is not made only of sections. The Limitation Act's
    periods are Schedule Articles, the CPC's procedure is Orders and Rules,
    and a unit that names its own kind is rendered as it names itself. Only a
    bare designation -- `53A`, `138` -- is a section and takes `s.`.

    Underscores become spaces because they are a STORAGE artefact of the atom
    id, never how anyone writes a citation.

    It lives here because CLAUDE.md section 4 puts every provision-reference
    pattern in this module and `tests/test_citation_patterns.py` fails the
    build on a second one. A renderer of the same references answers to the
    same rule: `SECTION` and `ARTICLE` above already know the two are
    different, and a renderer elsewhere that did not would be that second
    definition wearing a different hat.
    """
    unit = " ".join(str(unit or "").replace("_", " ").split())
    act = " ".join(str(act or "").split())
    if not unit:
        return act
    if _NAMES_ITS_KIND.match(unit):
        # `Article 64`, `Order VII Rule 11`, `Schedule I` -- said as written,
        # with the leading word capitalised the way a citation is.
        head, _, rest = unit.partition(" ")
        unit = f"{head[:1].upper()}{head[1:].lower()}" + (f" {rest}" if rest else "")
        return f"{act} {unit}" if act else unit
    return f"{act} s.{unit}" if act else f"s.{unit}"


def wanted_section(text: str) -> str | None:
    """The provision a question is ASKING FOR, in the corpus's own key form.

    Sections come back as written; Schedule Articles as `Article_65`, because
    that is the `section_number` the chunks layer stores them under and all 137
    of them are absent from the parents layer entirely.
    """
    m = SECTION.search(text or "")
    if m:
        return m.group(1)
    a = ARTICLE.search(text or "")
    if a:
        return f"Article_{a.group(1)}"
    return None


def last_wanted_section(text: str) -> str | None:
    """The provision reference an ACCOUNT is asking for: the most recent one.

    `wanted_section` takes the first match, which is right for a single message
    -- an advocate leads with what they are asking about. It is wrong for an
    accumulated account, where the oldest sentence is the furthest from what
    they mean now. A thread that opened on one provision and moved to another
    would keep answering about the first, forever, and the answer would be
    correct about a provision nobody asked about.

    The rule, stated without naming a provision: IN A NARRATIVE, THE OPERATIVE
    REFERENCE IS THE LATEST ONE. In a question, it is the first.
    """
    text = text or ""
    last = None
    for m in SECTION.finditer(text):
        last = m.group(1)
    if last:
        # A section named later than any Article outranks it and vice versa, so
        # compare positions rather than preferring one kind outright.
        sec_at = max((m.start() for m in SECTION.finditer(text)), default=-1)
        art_at = max((m.start() for m in ARTICLE.finditer(text)), default=-1)
        if art_at > sec_at:
            arts = [m.group(1) for m in ARTICLE.finditer(text)]
            return f"Article_{arts[-1]}"
        return last
    arts = [m.group(1) for m in ARTICLE.finditer(text)]
    return f"Article_{arts[-1]}" if arts else None


#: One provision of a list a reference names (plan AN.35, piece 35b): a number with its own letters ("6A", "6-A"), never one in
#: brackets (a sub-section, read as its section) and never a run of letters a word begins ("6 and").
_LISTED_NUMBER = re.compile(r"(?<![A-Za-z0-9])(\d+)(?:-?([A-Z]{1,2}))?(?![A-Za-z0-9])")
_LISTED_RANGE = re.compile(r"(?<![A-Za-z0-9])(\d+)\s*(?:to|-|\u2013)\s*(\d+)(?![A-Za-z0-9])", re.I)
_LISTED_ORDER = re.compile(r"\b(?:order|o\.)\s*([IVXLCDM]+(?:-?[AB])?|\d+)\b", re.I)
_LISTED_RULE = re.compile(r"\b(?:rules?|r\.)\s*(?=\d)", re.I)
_LISTED_ARTICLE = re.compile(r"\b(?:articles?|arts?\.)\s*(?=\d)", re.I)
#: A range is expanded to its provisions only when it is short; a longer one keeps its two ends.
_LISTED_RANGE_MOST = 20


def provision_references(text: str) -> tuple[str, ...]:
    """Each provision a reference names, one by one, in the explicit form bind_provision_key reads (plan AN.35, piece 35b):
    "Sections 3, 5 and 9" -> 3, 5, 9; "Section 5(5)" -> 5 (the section is read whole); "Sections 6 and 6-A" -> 6, 6A;
    "Articles 226 and 227" -> Article 226, Article 227; "Order VII, rules 1 and 3" -> Order VII Rule 1, Order VII Rule 3;
    "Order XXXIX" -> Order XXXIX; "sections 3 to 5" -> 3, 4, 5. A reference that names no number gives none. This splits what
    the reference says; it never chooses an Act or decides that a provision is held."""
    plain = re.sub(r"\([^)]*\)", " ", " ".join(str(text or "").split()))

    def numbers(part):
        out = []
        for start, end in ((int(m[1]), int(m[2])) for m in _LISTED_RANGE.finditer(part)):
            if start < end and end - start <= _LISTED_RANGE_MOST:
                out.extend(str(number) for number in range(start, end + 1))
        part = _LISTED_RANGE.sub(lambda m: f" {m[1]} , {m[2]} ", part)
        out.extend(m[1] + (m[2] or "") for m in _LISTED_NUMBER.finditer(part))
        return list(dict.fromkeys(out))
    order = _LISTED_ORDER.search(plain)
    if order:
        designation, rest = order[1].replace("-", "").upper(), plain[order.end():]
        rules = numbers(rest) if _LISTED_RULE.search(rest) else []
        return tuple(f"Order {designation} Rule {rule}" for rule in rules) or (f"Order {designation}",)
    kind = "Article " if _LISTED_ARTICLE.search(plain) else "Rule " if _LISTED_RULE.search(plain) else ""
    return tuple(kind + number for number in numbers(plain))


def provisions_cited(text: str) -> set[str]:
    """Every provision NUMBER named in a piece of text, upper-cased."""
    out: set[str] = set()
    for groups in ANY_PROVISION.findall(text or ""):
        for g in (groups if isinstance(groups, tuple) else (groups,)):
            if g:
                out.add(g.upper())
    return out


def cases_named(text: str) -> set[str]:
    """Every case name in a piece of text."""
    return {f"{a.strip()} v {b.strip()}" for a, b in CASE.findall(text or "")}


_VERSUS = re.compile(r"\s+" + _PIVOT + r"\s+", re.I)
#: Party words a stored judgment title carries and an advocate drops when naming the case.
_PARTY_HEAD = re.compile(r"^(?:m/s\.?|messrs\.?)\s+", re.I)
_PARTY_TAIL = re.compile(
    r"(?:\s*\.\.\.|,?\s*(?:&|and)\s+(?:ors|anr|others|another)\.?"
    r"|\s*\((?:dead|d)\)\s*(?:by|thr\.?|through)\s+(?:lrs|l\.\s?rs)\.?|\s*\(minor\))\s*$", re.I)
#: Indian usage names a case against the State or the Union by the other party.
_GOVERNMENT = re.compile(r"^(?:the\s+)?(?:state\s+of\b|union\s+of\s+india\b)", re.I)


def _party(raw: str) -> str:
    party, previous = _PARTY_HEAD.sub("", raw.strip()), None
    while party != previous:
        previous, party = party, _PARTY_TAIL.sub("", party).strip(" ,")
    return party


def case_short_names(title: str) -> set[str]:
    """The shorter names an advocate writes for a stored judgment title (owner decision,
    15 Oct 2026): 'Bachhaj Nahar v Nilima Mandal' for 'Bachhaj Nahar vs Nilima Mandal &
    Ors', and the one-party name ('Hero Vinoth'; 'Nishkant Dubey' when the first party is
    the State or the Union). Mechanical spellings only: they never resolve which case is
    meant, so a caller links one only when it names exactly one of the sources a passage
    actually used."""
    parts = _VERSUS.split((title or "").strip(), maxsplit=1)
    if len(parts) != 2:
        return set()
    first, second = _party(parts[0]), _party(parts[1])
    if not first or not second:
        return set()
    names = {f"{first} {pivot} {second}" for pivot in ("v", "v.", "vs", "vs.")}
    single = (second if _GOVERNMENT.match(first) else first).split(",")[0].strip()
    if len(single.split()) >= 2 or len(single) >= 6:
        names.add(single)
    return names


#: Everything that is not a letter or a digit. THE EXACT KEY a reporter
#: citation is stored and looked up under: `AIR 1990 SC 1`, `AIR1990SC1` and
#: `A.I.R. 1990 S.C. 1` are one citation and one key. Upper-cased first, so
#: the class is written once.
_NOT_KEY = re.compile(r"[^A-Z0-9]")


def reporter_key(raw: str) -> str:
    """The exact key for a reporter citation. ONE OWNER, at build and at read.

    `pipeline/build_identity_index.py` writes `citations.citation_key` with this
    and `AuthorityIndexSearch.resolve` looks a typed citation up with it, so
    the two cannot disagree about what a citation is -- which is CLAUDE.md
    §4's question answered structurally. Exact match on this key reached
    90.9% of held judgments where name matching reached 0.83% (CLAUDE.md §5);
    nothing here ranks, and nothing here tolerates a near miss.
    """
    return _NOT_KEY.sub("", (raw or "").upper())


# ============================================ reporter citations in text ====
#
# HOW A CASE CITATION IS WRITTEN, ONE COPY. The identity build reads judgment
# bodies for treatment with this and the citation engine reads an advocate's
# text with it, so a citation the build could link is one the advocate's check
# can find.
#
# A citation yields EXACT KEYS: the key of the citation as written, then the
# keys of the reporter names listed below as meaning the same series. Every
# key is looked up exactly. When two keys lead to different judgments the
# caller reports both; nothing here or there picks one.
#
# THE EQUIVALENTS ARE MEASURED, NOT ASSUMED (9 October 2026, case identity
# index, 302,909 keys). The index holds 16,055 of its 18,041 AIR Supreme Court
# citations only as `AIR 1973 SUPREME COURT 1461`, so the form advocates write,
# `AIR 1973 SC 1461`, read as not held. Checked pair by pair:
#
#   AIR "SC" = "Supreme Court"     1,895 shared keys agree; 73 lead to the same
#                                  judgment held twice; 18 lead to different
#                                  judgments -- shown as ambiguous, never picked
#   AIR "AP" = "Andhra Pradesh"    1,091 agree; 1 is the same judgment held twice
#   ALT and "Andh LT",             NOT the same series: the same volume and page
#   ALD and "Andh LD"              lead to a High Court case under one and a
#                                  Supreme Court case under the other (18 of 20
#                                  and 14 of 16 overlaps), so they are never merged
#   "ALD (Cri)" and "ALD (Crl)"    4 of 19 overlaps disagree; kept apart
#   SCR volume order               `[1964] 1 SCR 561` is held as `1964 SCR (1) 561`:
#                                  2,271 keys held both ways agree, 100 lead to a
#                                  different judgment (shown as ambiguous)
#   SCC Supp order                 `1993 Supp (3) SCC 575` is held as `1993 SCC
#                                  Supp (3) 575`: 96 agree, 4 differ
#
# An equivalent is added only with a measurement like these.

_YEAR = r"(?:18|19|20)\d{2}"


@dataclass(frozen=True)
class _Reporter:
    name: str
    written: str
    token: str | None
    """The letters the index keys carry for this series, when a written
    spelling differs from them (`Crl LJ` is held as `CRILJ`). None: the
    citation is looked up only as written."""
    example: str
    volume_order: str | None = None
    """The measured other order of the same parts, used when a volume is written."""
    supplement_order: str | None = None
    """The measured other order, used when a supplementary volume is written."""


#: Year-first reporters: `(2018) 5 SCC 379`, `2005 (3) ALT 456`, `2023 INSC 123`.
#: Order matters: a longer name is tried before its own prefix.
_VOLUME_REPORTERS = (
    _Reporter("SCC (Cri)", r"S\.?\s?C\.?\s?C\.?\s*\(\s*Cri?(?:l|minal)?\.?\s*\)", "SCCCRI",
              "(2010) 1 SCC (Cri) 123"),
    _Reporter("SCC (L&S)", r"S\.?\s?C\.?\s?C\.?\s*\(\s*L\s*&\s*S\s*\)", "SCCLS", "(2015) 2 SCC (L&S) 45"),
    _Reporter("SCC (Tax)", r"S\.?\s?C\.?\s?C\.?\s*\(\s*Tax\s*\)", "SCCTAX", "(2014) 3 SCC (Tax) 12"),
    _Reporter("SCC OnLine SC", r"S\.?\s?C\.?\s?C\.?\s*On\s?Line\s*S\.?\s?C\.?", "SCCONLINESC",
              "2021 SCC OnLine SC 512"),
    _Reporter("SCC", r"S\.?\s?C\.?\s?C\.?", "SCC", "(2018) 5 SCC 379",
              supplement_order="{year}SCCSUPP{volume}{page}"),
    _Reporter("SCR", r"S\.?\s?C\.?\s?R\.?", "SCR", "[1964] 1 SCR 561",
              volume_order="{year}SCR{volume}{page}"),
    _Reporter("SCALE", r"SCALE", "SCALE", "(2019) 4 SCALE 101"),
    _Reporter("INSC", r"INSC", "INSC", "2023 INSC 123"),
    _Reporter("SCJ", r"S\.?\s?C\.?\s?J\.?", "SCJ", "1956 SCJ 243"),
    _Reporter("Cri LJ", r"Cr(?:i|l)?\.?\s?L\.?\s?J\.?", "CRILJ", "2005 Cri LJ 1234"),
    _Reporter("AIR SCW", r"A\.?\s?I\.?\s?R\.?\s?S\.?\s?C\.?\s?W\.?", "AIRSCW", "2005 AIR SCW 123"),
    _Reporter("AIR", r"A\.?\s?I\.?\s?R\.?", "AIR", "1973 AIR 1461"),
    _Reporter("ALT (Cri)", r"A\.?\s?L\.?\s?T\.?\s*\(\s*Cri?l?\.?\s*\)", "ALTCRI", "2008 (2) ALT (Crl) 34"),
    _Reporter("ALT", r"A\.?\s?L\.?\s?T\.?", "ALT", "2005 (3) ALT 456"),
    _Reporter("ALD (Cri)", r"A\.?\s?L\.?\s?D\.?\s*\(\s*Cri?l?\.?\s*\)", None, "2006 (1) ALD (Crl) 580"),
    _Reporter("ALD", r"A\.?\s?L\.?\s?D\.?", "ALD", "(2005) 3 ALD 123"),
    _Reporter("APLJ", r"A\.?\s?P\.?\s?L\.?\s?J\.?", "APLJ", "(1990) 2 APLJ 123"),
    _Reporter("Andh LT", r"Andh\.?\s?L\.?\s?T\.?", "ANDHLT", "(1990) 3 Andh LT 605"),
    _Reporter("Andh LD", r"Andh\.?\s?L\.?\s?D\.?", "ANDHLD", "(1998) 3 Andh LD 273"),
)

#: AIR courts whose two written names are measured as one series (see above).
#: The SCW weekly is held year-first (`2005 AIR SCW 123`) and written either way.
_AIR_EQUIVALENTS = {
    "SC": ("AIR{year}SC{page}", "AIR{year}SUPREMECOURT{page}"),
    "SUPREMECOURT": ("AIR{year}SC{page}", "AIR{year}SUPREMECOURT{page}"),
    "AP": ("AIR{year}AP{page}", "AIR{year}ANDHRAPRADESH{page}"),
    "ANDHRAPRADESH": ("AIR{year}AP{page}", "AIR{year}ANDHRAPRADESH{page}"),
    "SCW": ("AIR{year}SCW{page}", "{year}AIRSCW{page}"),
}
_AIR_EXAMPLES = ("AIR 1973 SC 1461", "AIR 1978 Supreme Court 597", "AIR 1990 AP 123",
                 "AIR 2005 SCW 123", "AIROnline 2019 SC 123")

_VOLUME_FORM = re.compile(
    r"(?<![\w/])[\(\[]?(?P<year>" + _YEAR + r")[\)\]]?\s*"
    r"(?:(?P<supp>Suppl?\.?)\s*)?"
    r"(?:[\(\[]?(?P<volume>\d{1,2})[\)\]]?\s*)?"
    r"(?P<reporter>" + "|".join(f"(?P<r{i}>{r.written})" for i, r in enumerate(_VOLUME_REPORTERS)) + r")"
    r"\s*(?P<page>\d{1,5})(?![\d/])", re.I)

_AIR_FORM = re.compile(
    r"(?<![A-Za-z])A\.?\s?I\.?\s?R\.?\s*(?P<online>On\s?line\s*)?(?P<year>" + _YEAR + r")\s*"
    r"(?P<court>S\.?\s?C\.?\s?W\.?|S\.?\s?C\.?|Supreme\s+Court|A\.?\s?P\.?|Andhra\s+Pradesh"
    r"|(?:[A-Z]\.){1,3}|[A-Z][A-Za-z]{1,14}\.?)\s*"
    r"(?:\((?P<series>[A-Za-z]{2,10})\.?\)\s*)?"
    r"(?P<page>\d{1,5})(?![\d/])", re.I)


@dataclass(frozen=True)
class ReporterCitation:
    """A case citation found in text, with every exact key it may be held under."""

    start: int
    end: int
    text: str
    reporter: str
    keys: tuple[str, ...]
    """The citation as written first, then its measured equivalents."""
    year: int
    """The reporter year. A judgment is reported in its own year or the next."""


#: The formats the recogniser reads, one example each, shown to an advocate
#: when nothing in their text was recognised. Each is tested to be read.
READ_FORMATS = tuple(r.example for r in _VOLUME_REPORTERS) + _AIR_EXAMPLES


def _volume_citation(m: re.Match) -> ReporterCitation:
    reporter = next(r for i, r in enumerate(_VOLUME_REPORTERS) if m.group(f"r{i}") is not None)
    written = reporter_key(m.group(0))
    keys = [written]
    parts = {"year": m.group("year"), "volume": m.group("volume") or "", "page": m.group("page")}
    if reporter.token:
        keys.append(reporter_key(m.group("year") + (m.group("supp") or "") + (m.group("volume") or ""))
                    + reporter.token + m.group("page"))
    if m.group("supp") and reporter.supplement_order:
        keys.append(reporter.supplement_order.format(**parts))
    elif m.group("volume") and reporter.volume_order:
        keys.append(reporter.volume_order.format(**parts))
    return ReporterCitation(m.start(), m.end(), m.group(0), reporter.name, tuple(dict.fromkeys(keys)),
                            int(m.group("year")))


def _air_citation(m: re.Match) -> ReporterCitation:
    court = reporter_key(m.group("court"))
    keys = [reporter_key(m.group(0))]
    if not m.group("online") and not m.group("series") and court in _AIR_EQUIVALENTS:
        keys.extend(form.format(year=m.group("year"), page=m.group("page"))
                    for form in _AIR_EQUIVALENTS[court])
    name = "AIR Online" if m.group("online") else "AIR"
    return ReporterCitation(m.start(), m.end(), m.group(0), name, tuple(dict.fromkeys(keys)),
                            int(m.group("year")))


def find_reporter_citations(text: str) -> tuple[ReporterCitation, ...]:
    """Every case citation in `text`, in order. Overlapping readings keep the earlier, longer one."""
    text = text or ""
    found = sorted([*map(_volume_citation, _VOLUME_FORM.finditer(text)),
                    *map(_air_citation, _AIR_FORM.finditer(text))],
                   key=lambda c: (c.start, -(c.end - c.start)))
    kept: list[ReporterCitation] = []
    for citation in found:
        if not kept or citation.start >= kept[-1].end:
            kept.append(citation)
    return tuple(kept)


# ================================== the search indexes' legal tokens =========
#
# FROZEN WITH THE INDEXES THEY BUILT. The word indexes over the bare acts and
# the judgments were cut with exactly these patterns, beside a lowercase
# whitespace split: "Section 138" is also `section_138`, "(2018) 5 SCC 379"
# also `(2018)_5_scc_379`. A query must be cut the same way or its words and
# the index's never meet -- and nothing errors when they do not, recall just
# goes. Measured 10 October 2026, the judgment index holds 36,523 SCC, 12,984
# AIR, 3,912 section, 1,776 article and 710 order-rule tokens cut this way
# (including the stray newlines and doubled underscores the replacement
# leaves), and `tests/test_search_tokens_match_the_built_index.py` checks the
# tokeniser still reproduces every one.
#
# They live HERE, beside the provision and citation readers, and not in the
# search, because two copies of them existed -- one in the live search, one in
# the archived search the index builds still import -- and a second copy is how
# a reader is hardened in one place and not the other. They are deliberately
# NOT those readers: SECTION refuses `O.S. 442` and these do not. Hardening
# them changes the tokens of an index already built, so a new tokenisation
# arrives only with a rebuilt index.
_SEARCH_NGRAMS = (
    re.compile(r"\bsection\s+\d+[a-z]{0,3}\b", re.I),
    re.compile(r"\bart(?:icle)?\.?\s+\d+[a-z]{0,3}\b", re.I),
    re.compile(r"\border\s+[ivx]+\s+rule\s+\d+\b", re.I),
    re.compile(r"\bair\s+\d{4}\s+(?:sc|hc|all|bom|cal|del|mad|kar|ker|gau|p&h)\s+\d+\b", re.I),
    re.compile(r"\(?\d{4}\)?\s+\(?\d+\)?\s+scc\s+\d+\b", re.I),
    re.compile(r"\b(?:ipc|crpc|cpc|ibc|sarfaesi|fema|cgst|sgst|igst|gst|ni\s+act|hma|hindu\s+marriage"
               r"|special\s+marriage|companies\s+act|negotiable\s+instruments|consumer\s+protection"
               r"|arbitration(?:\s+and\s+conciliation)?)\b", re.I),
)


def bm25_tokens(text: str) -> list[str]:
    """The search indexes' own tokenisation: lowercase whitespace split plus legal n-grams."""
    text = text or ""
    return text.lower().split() + [
        m.group(0).lower().replace(" ", "_").replace(".", "")
        for pattern in _SEARCH_NGRAMS for m in pattern.finditer(text)]


#: The provision a matter was FILED UNDER, read off a cause title to stratify
#: the evaluation frame (`pipeline/build_eval_frame.py`). It lives here for the
#: same reason as the search tokens, and it carries hardening SECTION does not
#: have: it reads `u/s` and refuses a detached letter.
#:
#: A TRAILING LETTER IS A SUB-SECTION ONLY WHEN IT IS ATTACHED. An earlier
#: form allowed whitespace before it and captured the first letter of the
#: NEXT word: "under Section 482 of Cr.P.C" became `482O`, "under Section 151
#: CPC" became `151C`, and 282 of 1,000 gold labels were wrong in a way that
#: reads exactly like the real sub-section suffixes (138A, 437A) it must be
#: able to tell them from. The letter must touch the digits and must not be
#: the start of a word.
FILED_UNDER = re.compile(
    r"\bunder\s+(?:sec(?:tion)?s?\.?|s\.|u/s\.?)\s*([0-9]+[A-Za-z]?)(?![A-Za-z])",
    re.I)


# Explicit tool/curation keys, not patterns for inference from narrative text.
# Keeping these here preserves the existing single provision-syntax owner.
#: A lettered Order keeps its letter: Order XXXII-A, held as "Order_XXXIIA_Rule_1" (Q18, 21 Oct
#: 2026). A and B are no Roman numerals, so the letter cannot be read as part of one.
_EXPLICIT_ORDER_RULE = re.compile(
    r"(?:Order|O)[_.\s]*([0-9]+|[IVXLCDM]+)(?:[-\s]?([AB]))?[_.\s]*"
    r"(?:Rule|R)[_.\s]*([0-9]+[A-Za-z]*)", re.I | re.ASCII,
)
_EXPLICIT_ORDER = re.compile(
    r"(?:Order|O)[_.\s]*([0-9]+|[IVXLCDM]+)(?:[-\s]?([AB]))?", re.I | re.ASCII,
)
_EXPLICIT_UNIT = re.compile(
    r"(Section|Sec|S|Article|Art|Rule|R)[_.\s]*([0-9]+[A-Za-z]*)", re.I | re.ASCII,
)
_EXPLICIT_NUMBER = re.compile(r"([0-9]+)([A-Za-z]*)", re.ASCII)
_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_ROMAN_PARTS = (
    (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
    (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
    (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
)


class ProvisionKeyState(str, Enum):
    BOUND = "bound"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"


@dataclass(frozen=True)
class ProvisionKeyBinding:
    reference: str
    state: ProvisionKeyState
    key: str | None
    candidate_keys: tuple[str, ...]
    reason: str


def _roman_number(raw: str) -> str | None:
    letters = raw.upper()
    numbers = [_ROMAN_VALUES[letter] for letter in letters]
    value = sum(
        -number if index + 1 < len(numbers) and number < numbers[index + 1] else number
        for index, number in enumerate(numbers)
    )
    remaining, parts = value, []
    for number, spelling in _ROMAN_PARTS:
        count, remaining = divmod(remaining, number)
        parts.append(spelling * count)
    # No permissive subtraction or malformed-key repair (IC is not XCIX).
    return str(value) if value > 0 and "".join(parts) == letters else None


def _designation(raw: str) -> str | None:
    match = _EXPLICIT_NUMBER.fullmatch(raw)
    if match is None or match[1].startswith("0"):
        return None
    return match[1] + match[2].upper()


#: The instruments whose numbered units are Articles while the held library keys, heads
#: and words them as sections (D365, 30 Nov 2026: acts_v5 holds the Constitution's
#: Article 226 as '226', headed 's.226'), by the instrument key without its year.
#: Inside one, "Article 226", "Art. 226", "Article_226", "226" and (as before)
#: "Section 226" are one provision. Nowhere else is an article the section of its
#: number: the Limitation Act keys its sections and its Schedule's Articles apart
#: ("3", "Article_3"), and an ordinary Act's "226" is a section - a number alone
#: never decides which a reference is.
NUMBERED_BY_ARTICLE = frozenset({"constitution of india"})


def numbered_by_article(instrument: str) -> bool:
    """Whether this held instrument's numbered units are Articles (NUMBERED_BY_ARTICLE)."""
    key = _KEY_YEAR.sub("", instrument_key(instrument))
    return bool(instrument) and key in NUMBERED_BY_ARTICLE


def _explicit_key_identity(raw: str, articles: bool = False) -> tuple[str, ...]:
    """A reference's or key's provision identity. articles: inside an instrument
    numbered by Articles, where a section, an article and a bare number of the same
    designation are one unit."""
    text = raw.strip()
    order_rule = _EXPLICIT_ORDER_RULE.fullmatch(text)
    if order_rule:
        numeral = order_rule[1]
        order = _designation(numeral) if numeral.isdecimal() else _roman_number(numeral)
        rule = _designation(order_rule[3])
        if order is not None and rule is not None:
            return ("order_rule", order + (order_rule[2] or "").upper(), rule)
        return ("exact", text)
    order_only = _EXPLICIT_ORDER.fullmatch(text)
    if order_only:
        numeral = order_only[1]
        order = _designation(numeral) if numeral.isdecimal() else _roman_number(numeral)
        return ("order", order + (order_only[2] or "").upper()) if order is not None else ("exact", text)
    unit = _EXPLICIT_UNIT.fullmatch(text)
    if unit:
        kind = {"section": "section", "sec": "section", "s": "section",
                "article": "article", "art": "article", "rule": "rule", "r": "rule"}
        number = _designation(unit[2])
        if number is not None:
            named = kind[unit[1].lower()]
            if articles and named == "section":
                named = "article"
            return (named, number)
        return ("exact", text)
    number = _designation(text)
    if number is None:
        return ("exact", text)
    return ("article" if articles else "section", number)


def bind_provision_key(
    reference: str, held_keys: tuple[str, ...], instrument: str = "",
) -> ProvisionKeyBinding:
    """Bind explicit syntax to one exact key in the actual routed source owner.

    This is identity normalization, not law, date, applicability or corpus
    ranking. The caller supplies the complete actual key population for its
    already-routed source. Unknown syntax can match only its exact spelling;
    missing keys and multiple equivalent keys never choose a neighbour or a
    fuller store. Historical narrative extraction above is deliberately unchanged.
    instrument (D365): the held title of the source's instrument, where the caller
    knows it; inside an instrument numbered by Articles (NUMBERED_BY_ARTICLE)
    "Article 226" binds its "226". Without it a binding is exactly as it always was.
    """
    _check_reference(reference)
    _check_held_keys(held_keys)
    articles = numbered_by_article(instrument)
    identity = _explicit_key_identity(reference, articles)
    return _binding(reference, tuple(sorted(
        key for key in held_keys if _explicit_key_identity(key, articles) == identity)))


def provision_key_binder(held_keys: tuple[str, ...], instrument: str = ""):
    """bind_provision_key for one key population, many references: the held keys'
    identities are worked out once (20 Oct 2026: binding the Income Tax Act's own
    references one by one took 79 s). Each binding is the one bind_provision_key gives,
    for the same instrument."""
    _check_held_keys(held_keys)
    articles = numbered_by_article(instrument)
    by_identity = {}
    for key in held_keys:
        by_identity.setdefault(_explicit_key_identity(key, articles), []).append(key)

    def bind(reference: str) -> ProvisionKeyBinding:
        _check_reference(reference)
        identity = _explicit_key_identity(reference, articles)
        return _binding(reference, tuple(sorted(by_identity.get(identity, ()))))
    return bind


def _check_reference(reference):
    if type(reference) is not str or not reference.strip():
        raise ValueError("a provision key is explicit nonblank text")


def _check_held_keys(held_keys):
    if (
        type(held_keys) is not tuple
        or any(type(key) is not str or not key.strip() for key in held_keys)
        or len(set(held_keys)) != len(held_keys)
    ):
        raise ValueError("held provision keys are one exact typed distinct owner population")


def _binding(reference, candidates):
    if len(candidates) == 1:
        return ProvisionKeyBinding(
            reference, ProvisionKeyState.BOUND, candidates[0], candidates,
            "one exact provision identity is held by the routed source; legal status not assessed",
        )
    if candidates:
        return ProvisionKeyBinding(
            reference, ProvisionKeyState.AMBIGUOUS, None, candidates,
            "multiple owner keys encode this provision identity; none selected",
        )
    return ProvisionKeyBinding(
        reference, ProvisionKeyState.NOT_FOUND, None, (),
        "the exact provision identity is not held in this routed source's key population",
    )


# --- The provisions a provision's own words name (owner decision P32, 20 Oct 2026) --------
#
# A statute links its provisions in words: "an offence under section 138", "subject to the
# provisions contained in sections 4 to 24 (inclusive)", "the certificate referred to in
# section 65B", "rule 3 of Order XXI". Research reads a provision with what its own Act links
# it to. This reader only finds the words. Binding them to held provisions stays
# bind_provision_key's, inside the one Act whose text it is. Words that name another
# instrument's provision ("section 2 of the Indian Penal Code", "of that Act", "the said
# Code") are marked, so that they are never bound inside this one.
_OWN_UNIT = r"\d+[A-Z]{0,3}(?![A-Za-z])"
_OWN_PARTS = r"(?:\s*\((?:\d+[A-Z]{0,2}|[a-z]{1,3}|[ivxl]{1,6})\))*"
_OWN_KIND = r"(?i:sections?|articles?|rules?)"
_OWN_JOIN = r"(?:\s*,\s*(?:and\s+|or\s+)?|\s+(?:and|or|to)\s+|\s*[-–]\s*)"
_OWN_ITEM = _OWN_UNIT + _OWN_PARTS
_OWN_LIST = _OWN_ITEM + r"(?:" + _OWN_JOIN + r"(?:" + _OWN_KIND + r"\s+)?" + _OWN_ITEM + r")*"
_OWN_ORDER = r"(?P<order>[IVXLC]+(?:-?A)?)(?![A-Za-z])"
#: "section 138", "sections 4 to 24", "rule 3 of Order XXI"; never "sub-section (2)" or "sub-rule".
NAMED_IN_TEXT = re.compile(
    r"(?<![\w-])(?P<kind>" + _OWN_KIND + r")\s+(?P<items>" + _OWN_LIST + r")"
    r"(?:\s*,?\s+(?i:of\s+order)\s+" + _OWN_ORDER + r")?")
#: "Order XXI, rule 3", "Order XXXIX rules 1 and 2".
NAMED_ORDER_FIRST = re.compile(
    r"(?<![\w-])(?i:order)\s+" + _OWN_ORDER + r"\s*,?\s+(?P<kind>(?i:rules?))\s+(?P<items>" + _OWN_LIST + r")")
_OWN_PIECE = re.compile(r"(?:(?P<kind>" + _OWN_KIND + r")\s+)?(?P<unit>" + _OWN_UNIT + r")" + _OWN_PARTS
                        + r"|(?P<join>" + _OWN_JOIN + r")")
_INSTRUMENT_WORD = r"(?:Act|Code|Ordinance|Regulations?|Rules|Constitution|Sanhita|Adhiniyam)\b"
#: What follows words naming another instrument's provision.
_ELSEWHERE = re.compile(
    r"\s*,?\s*(?:of|in|under|to|by)\s+(?:"
    r"(?:the\s+)?(?:said|that|principal|corresponding|repealed|former|aforesaid)\s+" + _INSTRUMENT_WORD
    + r"|the\s+(?:Act|Code|Constitution)\b"
    r"|(?:the\s+)?(?:[A-Z][\w'&.\-]*,?\s+|(?:of|and|for|the|in|on|to)\s+|\(\s*|\)\s*){0,14}?" + _INSTRUMENT_WORD
    + r"|(?:Central\s+|State\s+)?Act\s+(?:No\.\s*)?\d+\s+of\s+\d{4})")
#: What precedes them in an editor's note of amendment: "[Inserted by Act 21 of 2000, Section 92 ...]".
_AFTER_AN_ACT = re.compile(r"Act\s+(?:No\.\s*)?(?:\d+|[IVXLC]+)\s+of\s+\d{4}\s*,?\s*$")
#: An instrument that amends others: its provisions name the principal Act's provisions.
_AMENDING = re.compile(r"\(\s*Amendment\s*\)|\bAmendment\s+Act\b|\bFinance\s+(?:\(No\.\s*\d+\)\s+)?Act\b"
                       r"|\bRepealing\b|\bValidation\b", re.I)
#: Rules and regulations: their "section" is a section of the Act they are made under.
_SUBORDINATE = re.compile(r"\b(?:Rules|Regulations|Bye-?laws|Scheme)\b(?:\s*,?\s*(?:1[6-9]|20)\d\d)?\s*$", re.I)


@dataclass(frozen=True)
class NamedProvision:
    """Words in a provision that name a provision. `reference` is explicit key syntax that
    bind_provision_key reads ("section 65B", "Article 65", "Order XXI Rule 3"); `through`
    closes a range ("sections 4 to 24": section 4 through section 24); `elsewhere` marks
    words naming another instrument's provision; `start` and `end` place the words."""
    words: str
    start: int
    end: int
    reference: str
    through: str | None
    elsewhere: bool


def provisions_named(text: str, within: str | None = None, instrument: str = "") -> tuple[NamedProvision, ...]:
    """The provisions a provision's words name, in order. `within` is the key of the
    provision the text belongs to: a bare "rule 54" inside a rule of Order XXI names
    Order XXI Rule 54. Sub-sections, clauses and provisos of a named provision belong to
    it ("clause (b) of sub-section (1) of section 5" names section 5). `instrument` is the
    held title: every reference in an amending instrument names the principal Act's
    provision, and a "section" in rules or regulations names the parent Act's, so these
    are marked elsewhere; their own rules are bare designations."""
    text = text or ""
    own_order = _EXPLICIT_ORDER_RULE.fullmatch((within or "").strip())
    amending = bool(_AMENDING.search(instrument or ""))
    subordinate = bool(_SUBORDINATE.search(instrument or ""))
    found, taken = [], []
    for pattern in (NAMED_ORDER_FIRST, NAMED_IN_TEXT):
        for match in pattern.finditer(text):
            if any(match.start() < end and start < match.end() for start, end in taken):
                continue
            taken.append(match.span())
            elsewhere = bool(amending or _ELSEWHERE.match(text, match.end())
                             or _AFTER_AN_ACT.search(text, max(0, match.start() - 40), match.start()))
            order = ((match.group("order") or "").replace("-", "")
                     or (own_order[1] + (own_order[2] or "") if own_order else None))
            kind, previous, joined = match.group("kind").lower().rstrip("s"), None, None
            for piece in _OWN_PIECE.finditer(match.group("items")):
                if piece.group("join"):
                    joined = piece.group("join").strip(" ,")
                    continue
                kind = (piece.group("kind") or kind).lower().rstrip("s")
                unit, parent = piece.group("unit"), elsewhere or (subordinate and kind == "section")
                if kind == "rule" and order:
                    reference = f"Order {order} Rule {unit}"
                else:
                    reference = unit if subordinate and kind == "rule" else f"{kind} {unit}"
                if (joined in ("to", "-", "–") and previous is not None and previous.through is None
                        and previous.elsewhere == parent):
                    found[-1] = NamedProvision(previous.words, previous.start, previous.end,
                                               previous.reference, reference, parent)
                    previous, joined = found[-1], None
                    continue
                found.append(NamedProvision(match.group(0), match.start(), match.end(), reference, None, parent))
                previous, joined = found[-1], None
    return tuple(sorted(found, key=lambda named: named.start))


# ================================== what a judgment cites (plan AN.45, D102-D104) ===========
#
# The judgments are held with the court's own name and the provisions they cite as written. These readers say, from the words alone,
# which court's forum a judgment belongs to and which Act a cited provision belongs to - exactly, or by an alias the owner has
# CHECKED, or not at all. Nothing here chooses an Act by resemblance (CLAUDE.md: approximate matching ranks, it never resolves
# legal identity).


#: The court line the case index reads from the source's own headings: "Andhra HC (Pre-Telangana)".
_ANDHRA_HC = re.compile(r"\bAndhra\s+(?:HC|H\.\s?C\.)(?:\s*\(\s*Pre-Telangana\s*\))?", re.I)


def court_title(court: str) -> str:
    """A court as the library shows it: every Andhra Pradesh court is the Telangana forum's (owner decision, 5 Nov 2026: "all
    Andhra Pradesh Judgements should be marked as telangana judgements only"), by the one rule the statutes' titles use (STATE_NAME,
    FORUM), and the source's own label of that court ("Andhra HC (Pre-Telangana)") is that court. The court's own name is kept by
    whoever calls this (court_as_filed); a name already Telangana's is unchanged."""
    court = " ".join(str(court or "").split())
    if _ANDHRA_HC.search(court):
        return _ANDHRA_HC.sub(f"High Court of {FORUM}", court)
    return court if TELANGANA.search(court) or not STATE_NAME.search(court) else STATE_NAME.sub(FORUM, court)


def judgment_place(locator, part: int = 1) -> str:
    """How a sentence names a judgment passage from its locator (plan AN.45, D99): "paragraph 12" for the court's own number - every
    part of a paragraph cut in several is that paragraph, the later parts "(continued)" where the parts are listed - and as written
    for NM's own names, "opening of the judgment" and "passage 7"; nothing where the passage has no locator."""
    locator = " ".join(str(locator or "").split())
    place = f"paragraph {locator}" if locator[:1].isdigit() else locator
    later = isinstance(part, int) and not isinstance(part, bool) and part > 1
    return f"{place} (continued)" if place and later else place


#: Names that name no Act: what a judgment calls an Act it has named before, or any Act at all.
_GENERIC_ACTS = frozenset({
    "act", "code", "rules", "rule", "regulation", "regulations", "ordinance", "said act", "this act", "principal act", "central act",
    "state act", "amendment act", "impugned act", "parent act", "local act", "special act", "present act", "above act"})
#: "/34" after "section 302": another section of the same Act, which follows; "and" where the second number of the list was lost
#: from the text ("articles 21 and [22] of the Constitution"); then the words that join a provision to its Act.
_ACT_LEAD = re.compile(r"(?:\s*/\s*\d+[A-Za-z]?(?:\s*\([^)]{1,6}\))*)*\s*,?\s*(?:(?:and|or)\s+)?(?:(?:of|in|under|to|by)\s+)?(?:the\s+)?")
#: The Act's name as a judgment writes it: capitalised words and joining words, to the word that ends an instrument's name.
_ACT_HEAD = re.compile(
    r"(?:[A-Z][\w'&.\-]*\)?,?\s+|(?:of|and|for|the|in|on|to)\s+|\(\s*){0,14}?(?P<last>" + _INSTRUMENT_WORD + ")")
#: A name's instrument words can run on: "Foreign Exchange Regulation Act", "Mines and Minerals (Regulation and Development) Act".
_ACT_MORE = re.compile(r"\s+" + _INSTRUMENT_WORD)
#: "Code of Civil Procedure", "Constitution of India": the name goes on after these two words.
_ACT_TAIL_OF = re.compile(r"\s+(?:of|on)\s+((?:[A-Z][\w'&\-]*|and|of)(?:\s+(?:[A-Z][\w'&\-]*|and|of)){0,4})(?![\w'&\-])")
_ACT_YEAR = re.compile(r"\s*,?\s*(?:of\s+)?(?:1[6-9]\d\d|20\d\d)\b")
_WORD = re.compile(r"[A-Za-z0-9]+")
_NONSPACE = re.compile(r"\S+")
_ACT_ABBREVIATION_WORDS = 6


def _bare_name(key: str) -> str:
    """An instrument key without its year ("act of 1996" -> "act"): what is left to name the Act by."""
    return re.sub(r"\s+of$", "", _KEY_YEAR.sub("", key))


def _act_after(text: str, at: int, aliases) -> str | None:
    """The Act a provision reference ending at `at` names, as the words are written; None where it names none (a bare "the Act"
    names an Act mentioned elsewhere, which is not read here). A name ending in Act, Code, Ordinance, Rules or the Constitution is
    taken as written; an abbreviation only where `aliases` (instrument_key of each way of writing it) knows it."""
    tail = text[at:at + 200]
    lead = _ACT_LEAD.match(tail)
    start = lead.end() if lead else 0
    head = _ACT_HEAD.match(tail, start)
    if head:
        end = head.end()
        while True:
            if tail.count("(", start, end) > tail.count(")", start, end):  # "Mines and Minerals (Regulation and Development) Act"
                closing = tail.find(")", end, end + 80)
                if closing < 0:
                    break
                end = closing + 1
            more = _ACT_MORE.match(tail, end)
            if not more:
                break
            end = more.end()
        if head.group("last").startswith(("Code", "Constitution")):
            extended = _ACT_TAIL_OF.match(tail, end)
            if extended:
                tokens = list(_NONSPACE.finditer(extended.group(1)))
                while tokens and tokens[-1].group() in ("and", "of"):
                    tokens.pop()
                if tokens:
                    end = extended.start(1) + tokens[-1].end()
        year = _ACT_YEAR.match(tail, end)
        if year:
            end = year.end()
        return " ".join(tail[start:end].split())
    if aliases:
        tokens = list(_WORD.finditer(tail[:start + 70], start))[:_ACT_ABBREVIATION_WORDS]
        for count in range(len(tokens), 0, -1):
            if tokens[count - 1].group().lower() == "the":
                continue  # "IPC, the appellant": the word after the abbreviation is not part of it
            written = tail[tokens[0].start():tokens[count - 1].end()]
            if instrument_key(written) in aliases:
                return " ".join(written.split())
    return None


def cited_provisions(text: str, aliases=None) -> tuple[dict, ...]:
    """The provisions a judgment's words cite WITH THE ACT THEY NAME, in order (plan AN.45, D104): "section 138 of the Negotiable
    Instruments Act, 1881", "Article 226 of the Constitution of India", "Order XXI Rule 3 of the Code of Civil Procedure", and, where
    `aliases` knows the abbreviation, "Section 302 IPC". Each: the reference as provisions_named reads it, `through` where it closes
    a range, and the Act's words as written. A reference with no Act named beside it ("section 5", "section 5 of the Act") is not
    listed. Which held Act the words are is ActResolver's question, never this reader's."""
    found, seen = [], set()
    for named in provisions_named(text):
        act = _act_after(text, named.end, aliases)
        if not act or _bare_name(instrument_key(act)) in _GENERIC_ACTS:
            continue
        item = (named.reference, named.through, act)
        if item not in seen:
            seen.add(item)
            found.append({"reference": named.reference, "through": named.through, "act_as_written": act, "at": named.start})
    return tuple(found)


def act_alias_index(document, *, checked_only: bool = True) -> dict[str, dict]:
    """The owner's list of short forms and abbreviations as an index: instrument_key of each way of writing a name -> the entry.
    Each entry of document["aliases"]: {"as_written": [ways of writing it], "acts": [{"key": a held instrument's key or null,
    "title": the Act's title, "from": the first year it could be cited, "to": the last year it was in force or null}], "checked":
    whether the owner has checked it}. With checked_only (the default) an entry the owner has not checked is left out - a draft
    resolves nothing. ValueError where the document is not of this shape; two entries may not claim one way of writing."""
    if not isinstance(document, dict) or document.get("schema") != 1 or not isinstance(document.get("aliases"), list):
        raise ValueError("The Act alias list is not of its schema")
    index: dict[str, dict] = {}
    for entry in document["aliases"]:
        if (not isinstance(entry, dict) or not isinstance(entry.get("as_written"), list) or not entry["as_written"]
                or not all(isinstance(way, str) and instrument_key(way) for way in entry["as_written"])
                or type(entry.get("checked")) is not bool or not isinstance(entry.get("acts"), list) or not entry["acts"]):
            raise ValueError("An Act alias needs its ways of writing, whether it is checked and the Acts it may be")
        for act in entry["acts"]:
            if (not isinstance(act, dict) or not isinstance(act.get("title"), str) or not act["title"].strip()
                    or not (act.get("key") is None or isinstance(act["key"], str))
                    or any(act.get(edge) is not None and type(act[edge]) is not int for edge in ("from", "to"))):
                raise ValueError("An Act an alias names needs its title, its held key or none, and the years it was in force")
        if checked_only and not entry["checked"]:
            continue
        for way in entry["as_written"]:
            key = instrument_key(way)
            if index.get(key, entry) is not entry:
                raise ValueError(f"Two Act aliases claim {way!r}")
            index[key] = entry
    return index


class ActResolver:
    """Which held Act the words of a cited provision name (plan AN.45, D104): exactly by name; a name without its year by the held
    Acts of that title already enacted when the judgment was decided; a short form or abbreviation by an alias the owner checked,
    the years each Act was in force narrowing it. An Act the aliases name and the library does not hold is named as not held.
    What none of these decides stays unresolved - never guessed."""

    def __init__(self, held_keys, aliases=None):
        self.held = frozenset(held_keys)
        self.by_title: dict[str, list[str]] = {}
        for key in sorted(self.held):
            self.by_title.setdefault(_KEY_YEAR.sub("", key), []).append(key)
        self.aliases = dict(aliases or {})

    @staticmethod
    def _answer(state, keys=(), named=(), by=None, why=None):
        return {"state": state, "keys": list(keys), "named": list(named), "by": by, "why": why}

    @staticmethod
    def _enacted(key):
        return _written_year(key)

    def resolve(self, words: str, year: int | None = None) -> dict:
        """The held Act(s) these words name. year: the year the judgment was decided. A checked alias is the owner's word for what a
        short form means and comes before the title; a year written in the name must be that of an Act the alias names."""
        key = instrument_key(words)
        if not key or _bare_name(key) in _GENERIC_ACTS:
            return self._answer("unresolved", why="it names no Act")
        if key in self.held:
            return self._answer("held", [key], by="name")
        written = self._enacted(key)
        entry = self.aliases.get(key) or self.aliases.get(_KEY_YEAR.sub("", key))
        if entry:
            return self._by_alias(entry, year, written, " ".join(words.split()))
        if written is not None:
            return self._answer("not_held", named=[" ".join(words.split())], by="name",
                                why="no held Act has this name and year")
        known = self.by_title.get(key, [])
        if known:
            usable = [one for one in known if year is None or (self._enacted(one) or 0) <= year]
            if len(usable) == 1:
                return self._answer("held", usable, by="title" if len(known) == 1 else "title and year")
            if usable:
                return self._answer("ambiguous", usable, by="title")
            return self._answer("unresolved", why="every held Act of that title was enacted after the judgment")
        return self._answer("unresolved", why="no held Act has this name and it is on no checked alias")

    def _by_alias(self, entry, year, written, as_written):
        acts = entry["acts"]
        if written is not None:
            chosen = [act for act in acts if act.get("from") == written]
            if not chosen:
                return self._answer("not_held", named=[as_written], by="name", why="no Act this alias names has this year")
            by = "alias and the year written"
        else:
            enacted = [act for act in acts if year is None or act.get("from") is None or act["from"] <= year]
            in_force = [act for act in enacted if year is None or act.get("to") is None or year <= act["to"]]
            chosen = in_force or enacted or acts
            by = "alias and year" if len(chosen) < len(acts) else "alias"
        keys = [act["key"] for act in chosen if act.get("key") in self.held]
        named = [act["title"] for act in chosen if act.get("key") not in self.held]
        if len(chosen) == 1:
            return self._answer("held" if keys else "not_held", keys, named, by=by)
        return self._answer("ambiguous", keys, named, by=by)
