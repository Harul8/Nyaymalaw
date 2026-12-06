"""What a paragraph of a draft says, checked by code against the passages it rests on (plan AN.67, D383: AN.62's step 5).

A draft's paragraph is tied to what it rests on in ways that code can read, whatever the document: the words it puts in quotation
marks stand in a passage it cites; each provision it names by number is one a passage it cites is or names, or one its template is
about; a report citation it gives is one a given source gives; a case it names by its parties is one the given sources or papers
name; a judgment it cites is named; a paragraph that cites nothing states no figure; and, D387 and D388, no ID of NM's is in its words and
each figure it states is given somewhere, in digits or in words. Each is mechanical - it reads reference patterns
nm/shared/citation_contracts.py owns and compares words. Whether the passage supports what is said of it stays the independent
review's judgment.

Each finding says what is wrong to the writer (said, with the IDs the writer sees), says it to the advocate without them (plain), and
whether the paragraph may stand with it (withholds): what nothing given bears out may not; what is given, and only not cited or not
named, may, and is written again while a rewrite is left.
"""
from __future__ import annotations

import re
from decimal import Decimal

from nm.core_engine import law_named, response_writer
from nm.shared.citation_contracts import CASE, case_short_names, find_reporter_citations, reporter_key
from nm.shared.text_contracts import fold_spacing

#: The fewest words in quotation marks that are read as a quotation: fewer are a term the draft defines or a name it uses.
QUOTED_WORDS = 5
_QUOTED = re.compile(r"“([^”]+)”|\"([^\"]+)\"")
_BREAK = re.compile(r"\.\s?\.\s?\.|…|\[[^\[\]]*\]")
_TYPOGRAPHY = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-"})
_NUMBER = re.compile(r"\d+")
#: Words a sentence puts before a case's name, which are no part of it.
_SIGNALS = frozenset("in see also and but as per vide following the under case cf contra supra that".split())
#: Words of a case's name that tell no party from another.
_COMMON = frozenset("state union government govt india others another anr ors limited private company".split())
_HELD_LAW = frozenset({"provision", "judgment"})
#: A figure, however its digits are grouped, with the Indian word that multiplies it.
_FIGURE = re.compile(r"(\d+(?:,\d+)*(?:\.\d+)?)(?:\s*(lakhs?|lacs?|crores?)\b)?", re.I)
_TIMES = {"lakh": 10 ** 5, "lac": 10 ** 5, "crore": 10 ** 7}
#: The words before a mark that a paper is given in the document, and no ID or figure of what it says: Ex. P1, Annexure P-2.
_EXHIBIT = re.compile(r"\b(?:exs?|exhibits?|annexures?|marked(?:\s+as)?)\b[\s.-]*(?:[A-Z]{1,2}[\s.-]*)?$", re.I)


def finding(at, said, plain, withholds):
    """What code finds of a paragraph (at: its place in its part; None for the part), as a round of a draft keeps it."""
    return {"at": at, "said": said, "plain": plain, "withholds": withholds}


def _comparison_text(text):
    """Preserve punctuation while treating the permitted typography and case as equivalent."""
    return fold_spacing(str(text or "").translate(_TYPOGRAPHY)).casefold()


def quotations(text):
    """The words a paragraph puts in quotation marks, as they are written, where there are enough of them to be a quotation."""
    return [words for words in (one or other for one, other in _QUOTED.findall(text or "")) if len(words.split()) >= QUOTED_WORDS]


def quoted_stands(words, text):
    """Whether quoted words stand in a text: in order, whatever its spacing, case and typography - each piece between omissions (...)
    and words in square brackets."""
    pieces = [piece for piece in (_comparison_text(piece).strip(" ,;:.'\"") for piece in _BREAK.split(words)) if piece]
    held, at = _comparison_text(text), 0
    for piece in pieces:
        at = held.find(piece, at)
        if at < 0:
            return False
        at += len(piece)
    return bool(pieces)


def _party_words(name):
    """The words that tell a party, of a case's name: not the short words, nor those a sentence puts before it."""
    words = re.findall(r"[A-Za-z][\w'&-]*", name)
    return [word for word in words if len(word) >= 4 and word.casefold() not in _SIGNALS | _COMMON]


def _named_judgment(text, title):
    """Whether a paragraph names a judgment: by its title as held, or by a name an advocate gives it."""
    written = _comparison_text(text)
    return any(_comparison_text(name) in written for name in {title, *case_short_names(title)} if name)


class Given:
    """What a draft was given to rest on: the conversation with its papers, the held law offered, the time limits, and the words of
    its template. own: the template's own words, whose provisions its paragraphs may name."""

    def __init__(self, sources, offered, time_limits, own, in_words=None, *, exact_date_spans=False):
        self.sources, self.offered, self.own_text = sources, offered, own
        self.limit_text = " ".join(str(limit) for limit in time_limits or ())
        self.law = [row for row in sources.values() if row.get("kind") in _HELD_LAW]
        self.own = law_named.designations(own)
        self.own_numbers = set(_NUMBER.findall(own))
        self.own_words = {word.casefold() for word in re.findall(r"[A-Za-z][\w'&-]*", own)}
        self.limits = law_named.designations(*(str(limit) for limit in time_limits or ()))
        self.texts = [part for row in sources.values() for part in (row.get("title"), row.get("text")) if part]
        self.words = {word.casefold() for text in self.texts for word in re.findall(r"[A-Za-z][\w'&-]*", text)}
        # What the given law and papers are, or name as a provision: a paragraph, page or line number of one is none of them.
        self.named = (law_named.designations(*(row["locator"] for row in self.law if row["kind"] == "provision"))
                      | {designation for text in self.texts for designation, _ in law_named.named(text)})
        self.in_words = in_words
        self.exact_date_spans = exact_date_spans
        self._reported = self._figures = None

    def cited(self, paragraph):
        """The passages a paragraph rests on, among those offered: those it lists and those its particulars stand in."""
        aliases = [*paragraph["source_ids"], *(one["source_id"] for one in paragraph["particulars"])]
        return [(alias, self.sources[self.offered[alias]]) for alias in dict.fromkeys(aliases) if alias in self.offered]

    def reported(self):
        """The key of every report citation the given words hold."""
        if self._reported is None:
            self._reported = {key for text in self.texts for one in find_reporter_citations(text) for key in one.keys}
        return self._reported

    def gives(self, value):
        """Whether what is given gives a figure: as a figure, or a whole one in words."""
        if self._figures is None:
            texts = [*self.texts, *(str(row["locator"]) for row in self.sources.values() if row.get("locator")), self.own_text, self.limit_text]
            self._figures = {value for text in texts for value in _values(text)}
            self._said = " " + re.sub(r"[^a-z]+", " ", " ".join(texts).casefold()) + " "
        if value in self._figures:
            return True
        words = self.in_words(int(value)).casefold() if self.in_words and value == int(value) and value > 0 else ""
        return bool(words) and f" {re.sub(r'[^a-z]+', ' ', words)} " in self._said

    def holds(self, alias):
        return self.sources[self.offered[alias]]


def _value(number, word):
    return Decimal(number.replace(",", "")) * _TIMES.get((word or "").casefold().rstrip("s"), 1)


def _values(text):
    """The value of each figure in a text."""
    return {_value(number, word) for number, word in _FIGURE.findall(text)}


def without_ids(paragraph):
    """A paragraph's words without the brackets that hold nothing but IDs of the passages it cites (D387): an ID is how NM names a
    passage to the writer, and what a paragraph rests on is kept beside it."""
    cited = sorted({*paragraph["source_ids"], *(one["source_id"] for one in paragraph["particulars"])} - {""}, key=len, reverse=True)
    if not cited:
        return paragraph["text"]
    one = rf"(?:{'|'.join(map(re.escape, cited))})"
    return re.sub(rf"\s*[(\[]{{1,2}}\s*(?:see\s+)?{one}(?:\s*(?:,|;|&|\band\b)\s*{one})*\s*[)\]]{{1,2}}", "", paragraph["text"])


def _ids(at, paragraph, given):
    text = paragraph["text"]
    for alias in given.offered:
        # A word of the papers or of the template is theirs, whatever NM calls its passages.
        if alias.casefold() in given.words | given.own_words:
            continue
        if any(not _EXHIBIT.search(text[:match.start()]) for match in re.finditer(rf"(?<![\w./-]){re.escape(alias)}(?![\w/-])", text)):
            yield finding(at, f"Paragraph {at} says {alias} in its words, which is only our ID for a passage: name the paper, the "
                              "provision or the judgment itself.", "its words name a passage by an ID of NM's, which its reader cannot "
                              "know", False)


def _quotes(at, paragraph, cited, given):
    for words in quotations(paragraph["text"]):
        if any(quoted_stands(words, row["text"]) for _, row in cited):
            continue
        where = [alias for alias in given.offered if quoted_stands(words, given.holds(alias)["text"])]
        if where:
            yield finding(at, f"Paragraph {at} quotes {words!r}, which stands in {where[0]}: cite it for this paragraph.",
                          f"the words it quotes ({words}) stand in a passage it does not cite", False)
        else:
            yield finding(at, f"Paragraph {at} quotes words that stand in no passage given: {words!r}. Quote only a passage's own "
                              "words, or say it without quotation marks as far as the passage goes.",
                          f"the words it quotes stand in nothing given: “{words}”", True)


def _provisions(at, paragraph, cited, given):
    # A judgment's locator is its paragraph's number and a paper's its page's: neither is a provision.
    used = [row if row.get("kind") == "provision" else {**row, "locator": None} for _, row in cited]
    for words in law_named.named_without_source(law_named.REPORTS_THE_PAPERS, paragraph["text"], used, given.own | given.limits):
        if {designation for designation, _ in law_named.named(words)} <= given.named:
            yield finding(at, f"Paragraph {at} names {words}, which no passage it cites is or names: cite the passage that does.",
                          f"it names {words}, which no passage it cites is or names", False)
        else:
            yield finding(at, f"Paragraph {at} names {words}, which nothing given is or names: take it out, or say it only as far as "
                              "what is given goes.", f"it names {words}, which nothing given is or names", True)


def _reports(at, paragraph, given):
    for one in find_reporter_citations(paragraph["text"]):
        if not set(one.keys) & given.reported() and reporter_key(one.text) not in given.reported():
            yield finding(at, f"Paragraph {at} cites the report {one.text}, which no given source gives: name the judgment without it.",
                          f"it cites the report {one.text}, which nothing given gives", True)


def _cases(at, paragraph, given):
    for parties in CASE.findall(paragraph["text"]):
        unknown = [word for name in parties for word in _party_words(name) if word.casefold() not in given.words
                   and word.casefold() not in given.own_words]
        if unknown:
            named = " v ".join(parties)
            yield finding(at, f"Paragraph {at} names {named}, which nothing given names ({', '.join(unknown)}): name only a judgment or "
                              "a party that is given.", f"it names {named}, which nothing given names", True)


def _judgments(at, paragraph, cited):
    titles = {}
    for alias, row in cited:
        if row.get("kind") == "judgment" and row.get("title"):
            titles.setdefault(row["title"], alias)
    for title, alias in titles.items():
        if not _named_judgment(paragraph["text"], title):
            yield finding(at, f"Paragraph {at} rests on {alias} and does not name the judgment: name it ({title}).",
                          f"it rests on {title} without naming it", False)


def _figures(at, paragraph, given):
    if paragraph["source_ids"] or paragraph["particulars"]:
        return
    text = re.sub(r"\[\[[^\[\]]*\]\]", " ", paragraph["text"])
    stated = [number for number in _NUMBER.findall(text) if number not in given.own_numbers]
    if stated:
        yield finding(at, f"Paragraph {at} cites no passage and states figures ({', '.join(dict.fromkeys(stated))}): cite what they "
                          "stand in, or take them out.", "it states figures and rests on nothing given", True)


def _figures_given(at, paragraph, given):
    """D388: a figure that nothing given gives. Dates have a check of their own (response_writer.dates_not_given), and a paragraph that
    cites nothing has _figures. A total may be worked out, so it is told and noted and never withheld."""
    if not (paragraph["source_ids"] or paragraph["particulars"]):
        return
    text = re.sub(r"\[\[[^\[\]]*\]\]", " ", paragraph["text"])
    dates = [words for _, words in response_writer._dates(text)]
    if given.exact_date_spans:
        recognized = set(dates)
        text = response_writer._DATE.sub(lambda match: " " if match[0] in recognized else match[0], text)
    else:
        for words in dates:
            text = text.replace(words, " ")
    left = [" ".join(filter(None, match.groups())) for match in _FIGURE.finditer(text)
            if not _EXHIBIT.search(text[:match.start()]) and not given.gives(_value(*match.groups()))]
    if left:
        stated = ", ".join(dict.fromkeys(left))
        yield finding(at, f"Paragraph {at} states {stated}, which nothing given gives: state the figure as what is given gives it, or say "
                          "what it is worked out from.", f"it states a figure nothing given gives: {stated}", False)


def found(at, paragraph, given):
    """Everything code finds of what a paragraph quotes, names and cites, in order."""
    cited = given.cited(paragraph)
    return [*_quotes(at, paragraph, cited, given), *_provisions(at, paragraph, cited, given), *_reports(at, paragraph, given),
            *_cases(at, paragraph, given), *_judgments(at, paragraph, cited), *_figures(at, paragraph, given),
            *_figures_given(at, paragraph, given), *_ids(at, paragraph, given)]
