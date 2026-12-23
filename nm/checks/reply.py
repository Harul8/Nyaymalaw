"""Checking a reply before it is shown: every label is real, and every quotation is word for word (docs/03_design/part-08-checks.md,
section 3.1).

Finding a quotation in its source is taken from the archive's `engine/checks.py` (DR-019): words left out where an ellipsis says so, and a
comma or full stop set just inside the closing mark. Left behind: looking for a quotation in every source there is when it names none.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import pairwise
from types import SimpleNamespace
from typing import Any

from nm.checks.cards import H24
from nm.shared.failures import Failure
from nm.shared.labels import Citing, cited_in

#: Quotation marks of every style, each as its plain mark: one character for one, so that a place in the one text is the same place in the other.
_MARKS = str.maketrans({**dict.fromkeys("\u201c\u201d\u201e\u201f\u2033", '"'), **dict.fromkeys("\u2018\u2019\u201a\u201b\u2032", "'")})
_PARAGRAPH = re.compile(r"(?:(?!\n\s*\n).)+", re.S)
#: A quotation set apart: lines that begin with the mark for it (shared.md, section 9).
_SET_APART = re.compile(r"(?m)(?:^[ \t]*>[^\n]*(?:\n|\Z))+")
_ITS_MARK = re.compile(r"(?m)^[ \t]*>[ \t]?")
_WITHHELD = re.compile(r"\[withheld: [^\[\]\n]*\]")
# Direct requests for secrets are blocked mechanically as well as being read
# for meaning by the independent reviewer. A discussion or warning can stand.
_SECRET_REQUEST = re.compile(
    r"(?im)(?:^|[.!?]\s+|\bplease\s+)(?:provide|send|share|enter|submit|type|reveal|give|upload|tell)\b"
    r"[^.!?\n]{0,90}\b(?:passwords?|passphrases?|account credentials|one[- ]time (?:password|code)|"
    r"OTP|PIN|CVV|(?:credit |debit )?card number|security code|access token)\b"
)
_ELLIPSIS = re.compile(r"\.\.\.|\. \. \.|\u2026")
#: Where one point ends and the next begins: a line, a cell of a table, or a sentence with the labels that follow it. A full stop after a
#: short word, as in "v. State" or "Rs.", ends nothing, so that at worst two sentences are taken as one point and never half of one.
_ENDS = re.compile(r"\n+(?:[ \t]*(?:[-*+>]|#+|\d+[.)])[ \t]+)*|\||(?<![^A-Za-z][A-Za-z])(?<![^A-Za-z][A-Za-z]{2})(?<![^A-Za-z][A-Za-z]{3})"
                   r"[.?!][\"')*_]*(?:[ \t]*\[[^\[\]\n]*\])*[ \t]+(?=[\"'(\[*_]*[A-Z])")


@dataclass(frozen=True)
class Fault:
    start: int
    end: int
    wrong: str
    #: What the advocate is told, if this is never put right.
    withheld: str
    source: str | None = None


@dataclass(frozen=True)
class Quotation:
    start: int
    end: int
    words: str


class Checks:
    """`store` is the matter store as its cards give it: it turns a label back into the words it stands for (H23)."""

    def __init__(self, store: SimpleNamespace):
        self._store = store
        self.check = H24.provides("check", self._check)
        self.withhold = H24.provides("withhold", self._withhold)

    def _check(self, *, words: str, conversation: bool = False, changed: Iterable[str] = (), **whose: str) -> dict[str, Any]:
        faults, labels, quotations = (_secrets(words.translate(_MARKS)), 0, 0) if conversation else self._look(words, whose, changed)
        return {"faults": [{"about": words[one.start:one.end], "wrong": one.wrong, "source": one.source} for one in faults],
                "labels": labels, "quotations": quotations}

    def _withhold(self, *, words: str, changed: Iterable[str] = (), **whose: str) -> dict[str, Any]:
        taken_out = 0
        # What is left is looked at again: taking one point out can leave half of another.
        while (found := self._look(words, whose, changed)[0]):
            point, why = _point(words.translate(_MARKS), found[0]), re.sub(r"[\[\]\n]", " ", found[0].withheld)
            words = f"{words[:point.start]}[withheld: {why}]{words[point.stop:]}"
            taken_out += 1
        return {"words": words, "withheld": taken_out}

    def _look(self, words: str, whose: dict[str, str], changed: Iterable[str] = ()) -> tuple[list[Fault], int, int]:
        # What was taken out already is code's own words, and is not looked at.
        even, citing = _WITHHELD.sub(_blank, words.translate(_MARKS)), list(cited_in(words))
        sources = {label: self._source(label, whose) for one in citing for label in one.cites}
        apart = list(_set_apart(even, citing))
        # The marks inside a quotation set apart are its source's own.
        rest = even
        for one in apart:
            rest = rest[:one.start] + _blank(rest[one.start:one.end]) + rest[one.end:]
        quotations = [*apart, *_in_marks(rest)]
        faults = [*_labels(even, citing, sources, quotations, set(changed)), *_unpaired(rest), *_misquoted(even, quotations, citing, sources)]
        for quote in quotations:
            rest = rest[:quote.start] + _blank(rest[quote.start:quote.end]) + rest[quote.end:]
        faults.extend(_secrets(rest))
        return sorted(faults, key=lambda one: one.start), len(sources), len(quotations)

    def _source(self, label: str, whose: dict[str, str]) -> dict[str, Any] | None:
        """What the label stands for in this matter, or None if it was never given out in it."""
        try:
            found = self._store.resolve(account=whose["account"], matter=whose["matter"], label=label)
            if label.startswith("C"):
                if ("turn" not in whose or "revision" not in whose or
                        not self._store.calculation_current(account=whose["account"], matter=whose["matter"],
                                                            turn=whose["turn"], revision=whose["revision"], label=label)["current"]):
                    return None
            return found
        except Failure as refused:
            if refused.code == "paper.unreadable_now":
                return {"unavailable": True}
            if refused.code != "handover.refused":
                raise
            return None


def _secrets(even: str) -> list[Fault]:
    return [Fault(found.start(), found.end(), "The response requests a secret credential or payment-card detail.",
                  "NM cannot request that information") for found in _SECRET_REQUEST.finditer(even)]


def _blank(words: str | re.Match[str]) -> str:
    """As many spaces, so that every place in the text stays where it was."""
    return re.sub(r"[^\n]", " ", words if isinstance(words, str) else words[0])


def _labels(even: str, citing: list[Citing], sources: dict[str, Any], quotations: list[Quotation], changed: set[str]) -> Iterator[Fault]:
    for one in citing:
        for label in (*one.misread, *(label for label in one.cites if sources[label] is None)):
            yield Fault(one.start, one.end, f"{label} is not a label you have been given. Cite the passage by the label it came with, or look for one that "
                        "supports this.", "a statement whose source NM could not confirm")
        for label in one.cites:
            if sources[label] and sources[label].get("unavailable"):
                yield Fault(one.start, one.end, f"{label} identifies an original whose reading is uncertain or unavailable as exact evidence. "
                            "Clarify the original or state the unresolved reading without relying on it as exact evidence.",
                            "a point whose original could not be read reliably")
            if sources[label] and sources[label].get("historical"):
                yield Fault(one.start, one.end, f"{label} is an earlier supplied-law qualification awaiting current verification. "
                            "Open the original and re-evaluate it before relying on this qualification.", "a point whose supplied authority was not current")
        found = [sources[label] for label in one.cites if sources.get(label)
                 and not (sources[label].get("unavailable") or sources[label].get("historical"))]
        point = even[_point(even, one)]
        quoted = [quote for quote in quotations
                  if quote.end <= one.start and not even[quote.end:one.start].strip(" \t\n>().,")]
        # Include the preceding quotation's own point when its terminal
        # punctuation separates the following citation in the mechanical
        # sentence scanner.
        context = " ".join([point, *(even[_point(even, quote)] for quote in quoted)])
        # CR-04: where this reply says that it changes an earlier one, to name that one is to say what is changed, not to rely on it.
        if (found and all(source["points_to"] in ("NM's reply", "NM's question") for source in found) and not changed.issuperset(one.cites)
                and not re.search(r"\b(?:(?:earlier|previous) (?:NM(?:'s)? )?|NM(?:'s)? (?:earlier|previous) )"
                                  r"(?:reply|response|answer|question|advice|view|work)\b", context, re.IGNORECASE)):
            yield Fault(one.start, one.end, "An earlier NM response is historical context, not evidence of a fact. Cite the original paper, "
                        "recording interval or advocate's message for the underlying point. To say what that earlier one itself said, or that it was "
                        "wrong, call it your earlier reply in the same sentence.", "a point whose original source was not cited")
        # Exact quotations have the stricter paired-attribution check below.
        # The original's own first label may precede the translator's name
        # when its English counterpart follows immediately afterwards.
        translated = [source for source in found if source.get("translation")]
        if translated and not quoted and not _attributed(point):
            yield Fault(one.start, one.end, "Identify NM's translation beside this use of the original and its English rendering.",
                        "a translated point whose English rendering was not attributed")
        if any(source.get("reading_status") != "read" or source["translation"]["status"] != "read" for source in translated):
            if not re.search(r"\b(?:uncertain|uncertainty|unavailable|unread)\b", point, re.IGNORECASE):
                yield Fault(one.start, one.end, "Mark the unresolved uncertainty or unavailable reading beside this translated source. "
                            "Any later clarification remains a separate statement.", "a translated point whose uncertainty was not stated")


def _set_apart(even: str, citing: list[Citing]) -> Iterator[Quotation]:
    """Quotations on lines of their own. One that has quotation marks as well is found by them."""
    for block in _SET_APART.finditer(even):
        inside = [one for one in citing if block.start() <= one.start < block.end()]
        # Labels at its end are not part of what is quoted.
        end = block.end()
        while inside and not even[inside[-1].end:end].strip(" \t\n>.)("):
            end = inside.pop().start
        words = _ITS_MARK.sub("", even[block.start():end]).strip()
        if words and '"' not in (words[0], words[-1]):
            yield Quotation(block.start() + len(_ITS_MARK.match(block[0])[0]), end, words)


def _in_marks(even: str) -> Iterator[Quotation]:
    for paragraph in _PARAGRAPH.finditer(even):
        marks = [one.start() + paragraph.start() for one in re.finditer('"', paragraph[0])]
        for start, end in zip(marks[::2], marks[1::2], strict=False):
            if even[start + 1:end].strip():
                yield Quotation(start, end + 1, even[start + 1:end])


def _unpaired(even: str) -> Iterator[Fault]:
    for paragraph in _PARAGRAPH.finditer(even):
        if paragraph[0].count('"') % 2:
            last = paragraph.start() + paragraph[0].rindex('"')
            yield Fault(last, last + 1, "A quotation mark in this paragraph has no partner, so it cannot be seen where the quotation begins and ends. Quote "
                        "each paragraph on its own.", "a quotation whose beginning or end was not marked")


def _misquoted(even: str, quotations: list[Quotation], citing: list[Citing], sources: dict[str, Any]) -> Iterator[Fault]:
    named_for = {one: _named_for(even, one, citing) for one in quotations}
    for one in quotations:
        named = named_for[one]
        if not named:
            yield Fault(one.start, one.end, "These words are in quotation marks with no label after them. Put the label of what they are quoted from straight "
                        "after them; or, if they are not a quotation, leave the marks out.", "words quoted without saying from where")
            continue
        texts = {label: sources[label] for label in named if sources.get(label)
                 and not (sources[label].get("unavailable") or sources[label].get("historical"))}
        # Where no label is real, that is the fault, and it is said once.
        translated = {label: text for label, text in texts.items() if text.get("translation")}
        if translated:
            if all(_paired_translation(even, one, label, text, named_for) for label, text in translated.items()):
                continue
            yield Fault(one.start, one.end, "A translated quotation needs its exact, current original words and exact English rendering "
                        "beside each other, with NM attribution. A doubtful reading cannot be quoted as exact.",
                        "a translated quotation whose original, uncertainty or attribution was not established")
        elif texts and not any(_is_in(one.words, said) for text in texts.values() for said in (text["words"], *text.get("readings", ()))):
            label, text = next(iter(texts.items()))
            yield Fault(one.start, one.end, f"These words are not in {' or '.join(texts)} as they are quoted here. Quote the passage word for word, or say it in "
                        "your own words without the marks.", f"words that NM did not find in their source, {text['points_to']}", f"{label}: {text['words']}")


def _attributed(point: str) -> bool:
    return re.search(r"\b(?:NM(?:'s)? translation|translated by NM)\b", point, re.IGNORECASE) is not None


def _paired_translation(even, one, label, source, named_for) -> bool:
    rendering = source["translation"]
    if source.get("reading_status") != "read" or rendering["status"] != "read":
        return False
    point = _point(even, one)
    if not _attributed(even[point]):
        return False
    for other, names in named_for.items():
        if other == one or label not in names or not point.start <= other.start < point.stop:
            continue
        if ((_is_in(one.words, source["words"]) and _is_in(other.words, rendering["english"]))
                or (_is_in(other.words, source["words"]) and _is_in(one.words, rendering["english"]))):
            return True
    return False


def _named_for(even: str, quotation: Quotation, citing: list[Citing]) -> list[str]:
    """The labels that follow the quotation within its own point: the first, and those that stand beside it."""
    after = [one for one in citing if one.start >= quotation.end]
    # Its own last full stop may end the sentence too, so the look begins there.
    if not after or (even[quotation.end:after[0].start].strip(" \t\n>().,") and _ENDS.search(even, quotation.end - 2, after[0].start)):
        return []
    beside = [after[0]]
    for one, following in pairwise(after):
        if even[one.end:following.start].strip(" ,;"):
            break
        beside.append(following)
    return [label for one in beside for label in (*one.cites, *one.misread)]


def _is_in(quoted: str, source: str) -> bool:
    """Word for word. Spacing, line breaks, the style of quotation marks and emphasis do not count."""
    parts = [part for part in map(_even, _ELLIPSIS.split(quoted)) if part]
    source, last = _even(source), parts[-1] if parts else ""
    return any(_in_order([*parts[:-1], ending], source) for ending in {last, last.rstrip(",.;: ")})


def _even(text: str) -> str:
    return " ".join(text.translate(_MARKS).replace("*", "").split())


def _in_order(parts: list[str], source: str) -> bool:
    at = 0
    for part in parts:
        found = source.find(part, at)
        if found < 0:
            return False
        at = found + len(part)
    return True


def _point(even: str, fault: Fault) -> slice:
    """The whole sentence, list item or cell that the fault stands in, with the labels that follow it."""
    start, stop = 0, len(even)
    for one in _ENDS.finditer(even):
        # A sentence's own stop and labels go with it. A line break, or a cell's edge, stays.
        ends = one.start() if even[one.start()] in "\n|" else one.start() + len(one[0].rstrip())
        if one.end() <= fault.start:
            start = one.end()
        elif ends >= fault.end:
            stop = ends
            break
    return slice(start, stop)
