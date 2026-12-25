"""Whether a source writes some words: one comparison for a reply's quotations, the matter board, last days and the calculator (CR-06).

Only letters, figures and their order count. Capitals, spacing, a line's end, punctuation, emphasis and the style of a quotation mark do not,
so that code never takes a true quotation for a changed one because of how a page is set.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Container, Iterator
from itertools import accumulate
from typing import Any

#: Words left out where an ellipsis says so, or put in by the writer in square brackets.
_GAP = re.compile(r"\.\s?\.\s?\.|\u2026|\[[^\[\]]*\]")
#: One that stands where a text is parted in two.
_GAP_BESIDE = re.compile(rf"(?:{_GAP.pattern})[ ]?\n|\n[ ]?(?:{_GAP.pattern})")
#: The number of a paragraph at the head of it.
_ITS_NUMBER = re.compile(r"[\d\u00b7]+[a-z]?")
_FRACTIONS = "\u00bc\u00bd\u00be"


#: Words by which a text shows that it speaks of law, and those by which it then says what the law asks or allows. Capabilities, "I can draft a
#: notice", and pleasantries say neither a rule nor a time.
_OF_LAW = re.compile(r"\b(?:laws?|legal(?:ly)?|statut\w+|limitation|courts?|tribunals?|suits?|petitions?|appeals?|decrees?|plaints?|affidavits?|injunctions?|"
                     r"bail|fir|offences?|notices?|complaints?|che(?:que|ck)s?|summons|warrants?|evict\w*|leases?|contracts?|wills?|stamp duty|register\w*)\b", re.I)
_A_RULE = re.compile(r"\b(?:must|shall|mandatory|entitled|liable|barred|illegal|unlawful|lawful|(?:in)?valid|void(?:able)?|punishable|bailable|enforceable|"
                     r"admissible|maintainable|time-barred|no time limit|(?:can|may) be filed|required by)\b", re.I)
_AN_ACT = re.compile(r"\b(?:sections?|sec\.|s\.|articles?|rules?|order)\s*(?:\d|[IVXL]+\b)|\bAct,?\s+(?:of\s+)?\d{4}\b|§", re.I)


def may_state_law(words: str, gives_time_or_figure: Callable[[str], bool]) -> bool:
    """Whether a text seems to state law: a net under the lead's own judgement (CR-02), and no judge of what a message is. It knows English words
    alone, and only the independent reader decides whether the law is right."""
    return bool(_AN_ACT.search(words)) or bool(_OF_LAW.search(words)) and (bool(_A_RULE.search(words)) or gives_time_or_figure(words))


class _Kept(dict):
    """What each character counts as: itself, plainly written; nothing; or a gap between two words. Worked out once for each character."""

    def __missing__(self, code: int) -> str:
        one = chr(code)
        kind = unicodedata.category(one)
        self[code] = kept = (one if one in ",.\n" or one in _FRACTIONS
                             else "" if kind == "Cf"
                             # The signs of an Indian script are part of its letters. A raised figure is a note's number, and no part of a word.
                             else unicodedata.normalize("NFKD", one).casefold() if kind[0] in "LM" or kind == "Nd" else " ")
        return kept


_KEPT = _Kept()


class Wording:
    """A source's words, made ready once for all that is looked for in them."""

    def __init__(self, words: str):
        self._run, self._begins, self._lines = _run(words)
        self._anywhere = range(len(self._run) + 1)

    def writes(self, text: str, *, from_a_line: bool = False, to_a_line: bool = False) -> bool:
        """Whether these words stand here, whole and in their order: 'able to pay' is not in 'unable to pay', nor 5 days in 15 days. They can be
        asked for only where they begin a line, or end one."""
        at, parts = 0, list(_parts(text))
        for number, (part, whole_before, whole_after) in enumerate(parts, 1):
            begins = self._lines if from_a_line and number == 1 else self._begins if whole_before else self._anywhere
            ends = self._lines if to_a_line and number == len(parts) else self._begins if whole_after else self._anywhere
            while (at := self._run.find(part, at)) >= 0 and not (at in begins and self._is_edge(at + len(part), ends)):
                at += 1
            if at < 0:
                return False
            at += len(part)
        return True

    def _is_edge(self, end: int, edges: Container[int]) -> bool:
        # A mark that keeps two numbers apart belongs to neither.
        return end in edges or (self._run[end:end + 1] == "\u00b7" and end + 1 in edges)


def writes(source: dict[str, Any], text: str) -> bool:
    """Whether what a label stands for (H23) writes these words, in any wording of it."""
    return any(Wording(one).writes(text) for one in wordings(source))


def runs_over(first: Wording, following: Wording, text: str) -> bool:
    """Whether these words can begin in one page or paragraph and go on in the next: up to the end of a line there, and on from the beginning of
    one here, unless they say that something is left out between. A page's foot and the next one's head can stand between the two parts, so that
    this is for a person to see and nothing that code can be sure of."""
    words = text.split()

    def most(written: Callable[[int], bool]) -> int:
        low, high = 0, len(words)
        while low < high:
            middle = (low + high + 1) // 2
            low, high = (middle, high) if written(middle) else (low, middle - 1)
        return low

    def breaks(before: list[str], after: list[str]) -> bool:
        broken = not _GAP_BESIDE.search(f"{' '.join(before)}\n{' '.join(after)}")
        return first.writes(" ".join(before), to_a_line=broken) and following.writes(" ".join(after), from_a_line=broken)

    begins = most(lambda number: first.writes(" ".join(words[:number])))
    goes_on = most(lambda number: following.writes(" ".join(words[-number:])))
    if begins + goes_on == len(words) - 1:
        # The break can part a word, as one line's end does with a hyphen.
        parted = words[begins]
        return any(breaks([*words[:begins], parted[:place]], [parted[place:], *words[begins + 1:]]) for place in range(1, len(parted)))
    return any(breaks(words[:cut], words[cut:]) for cut in range(max(1, len(words) - goes_on), min(begins, len(words) - 1) + 1))


def wordings(source: dict[str, Any]) -> list[str]:
    """Every wording of a source: its own, how a doubtful place in it may also read (CR-05), and its rendering in English."""
    return [source["words"], *source.get("readings", ()), *([source["translation"]["english"]] if source.get("translation") else ())]


def _run(text: str) -> tuple[str, set[int], set[int]]:
    """The letters and figures of a text in one run, where its words begin, and where its lines do, with or without their own number. Two numbers
    side by side are kept apart, as the two parts of 1.5 are, or 15 would be read in either; the commas inside 4,85,000 part nothing."""
    text = re.sub(r"(?<=\d),(?=\d)", "", text.translate(_KEPT))
    text = re.sub(r"(?<=\d)\.(?=\d)", "\u00b7", text)
    text = re.sub(r"(?<=\d)[ .\n]+(?=\d)", lambda gap: "\u00b7\n" if "\n" in gap[0] else "\u00b7 ", text)
    lines = [line.split() for line in text.replace(",", " ").replace(".", " ").split("\n")]
    begins = [0, *accumulate(len(word) for line in lines for word in line)]
    first = [0, *accumulate(map(len, lines))]
    return ("".join(word for line in lines for word in line), set(begins),
            {begins[place] for place in first} | {begins[place + 1] for place, line in zip(first, lines, strict=False) if line and _ITS_NUMBER.fullmatch(line[0])})


def _parts(text: str) -> Iterator[tuple[str, bool, bool]]:
    """What must be found of a quotation, a gap apart, and whether each side of it is the edge of a word. It is not where the writer has
    changed a letter in brackets, as in '[T]he'."""
    ends = [0, *(place for gap in _GAP.finditer(text) for place in gap.span()), len(text)]
    for start, end in zip(ends[::2], ends[1::2], strict=True):
        if run := _run(text[start:end])[0]:
            yield (run, not (start and text[start - 1] == "]" and text[start].isalnum()),
                   not (end < len(text) and text[end] == "[" and text[end - 1].isalnum()))
