"""Whether a source writes some words: one comparison for a reply's quotations, the matter board, last days and the calculator (CR-06).

Only letters, figures and their order count. Capitals, spacing, a line's end, punctuation, emphasis and the style of a quotation mark do not,
so that code never takes a true quotation for a changed one because of how a page is set.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Container, Iterable, Iterator
from itertools import accumulate, pairwise
from typing import Any

#: Words left out where an ellipsis says so, or put in by the writer in square brackets.
_GAP = re.compile(r"\.\s?\.\s?\.|\u2026|\[[^\[\]]*\]")
#: One that stands where a text is parted in two.
_GAP_BESIDE = re.compile(rf"(?:{_GAP.pattern})[ ]?\n|\n[ ]?(?:{_GAP.pattern})")
#: What stands between the parties of a judgment. A 'V.' in capitals is mostly the beginning of somebody's name.
_AGAINST = re.compile(r"\s(?:v|[Vv]s|VS|[Vv]ersus)\.?\s")
#: The number of a paragraph at the head of it.
_ITS_NUMBER = re.compile(r"[\d\u00b7]+[a-z]?")
_FRACTIONS = "\u00bc\u00bd\u00be"


#: Words by which a text shows that it speaks of law, and those by which it then says what the law asks or allows. Capabilities, "I can draft a
#: notice", and pleasantries say neither a rule nor a time.
_OF_LAW = re.compile(r"\b(?:laws?|legal(?:ly)?|statut\w+|limitation|courts?|tribunals?|suits?|petitions?|appeals?|decrees?|plaints?|affidavits?|injunctions?|"
                     r"bail|fir|offences?|notices?|complaints?|cheques?|summons|warrants?|evict\w*|leases?|contracts?|(?:a|the|his|her|their|last)\s+will|wills|"
                     r"stamp duty|register\w*)\b", re.I)
_A_RULE = re.compile(r"\b(?:must|shall|mandatory|entitled|liable|barred|illegal|unlawful|lawful|(?:in)?valid|void(?:able)?|punishable|bailable|enforceable|"
                     r"admissible|maintainable|time-barred|no time limit|(?:can|may) be filed|required by)\b", re.I)
_AN_ACT = re.compile(r"\b(?:sections?|sec\.|s\.|articles?|rules?|order)\s*(?:\d|[IVXL]+\b)|\bAct,?\s+(?:of\s+)?\d{4}\b|§", re.I)


def may_state_law(words: str, gives_time_or_figure: Callable[[str], bool]) -> bool:
    """Whether a text seems to state law: a net under the lead's own judgement (CR-02), and no judge of what a message is. It knows English words
    alone, and only the independent reader decides whether the law is right."""
    return bool(_AN_ACT.search(words)) or bool(_OF_LAW.search(words)) and (bool(_A_RULE.search(words)) or gives_time_or_figure(words))


#: What turns a rule or a statement round, or limits it.
_TURNS = re.compile(r"\b(?:not|no|nor|never|none|without|unless|except|excepting|excluding|only|cannot|provided|neither)\b|n't\b", re.I)
_COURTESY = re.compile(r"(?i)^\W*(?:(?:many\s+)?(?:thanks|thank\s+you)\b[^,]*|(?:good\s+(?:morning|afternoon|evening|night|day)|hello|hi|hey|bye|"
                       r"how\s+(?:are\s+(?:you|things)|is\s+(?:it\s+going|everything|life)|was\s+your\s+(?:day|weekend|morning|evening|night)))\b\W*(?:\w+\W*){0,2})$")
#: A sentence that says only that something looks or reads well, and nothing after that.
_PRAISE = re.compile(r"(?i)^\W*(?:(?:many\s+)?(?:thanks|thank\s+you|perfect|great|excellent|okay|ok|yes|wonderful|brilliant|super|nice|lovely)\W+){0,3}"
                     r"(?:[^\W\d_]+\s+){1,4}(?:looks?|reads?|sounds?)\s+(?:[^\W\d_]+\s+){0,2}"
                     r"(?:good|great|fine|perfect|excellent|well|right|nice|lovely|wonderful|brilliant|helpful)(?:\s+to\s+me)?\W*$")
#: What makes such a sentence no praise of what NM wrote: "The draft does not look right.", "The other side looks right."
_NO_PRAISE = re.compile(r"\b(?:no|not|nothing|nobody|none|never|neither|nor|hardly|barely|only|less|other|his|her|their)\b", re.I)
#: What happens in a matter, and changes it.
_HAPPENED = re.compile(r"\b(?:paid|repaid|settled|compromised?|withdr[ae]wn?|signed|served|filed|died|dead|arrested|vacated|evicted|sold|dismissed|adjourned|"
                       r"dishonou?red|bounced|replied|refused|admitted|cancelled)\b", re.I)
_ORDINARY = frozenset("""about after again also another back been before being best better bright came come coming could does doing done enjoy evening ever every
    everyone fine from glad goes going gone good great happy have having hello help helped helps here hope into just know last late later like little look lots
    lovely make many morning much need news next nice night okay over please really right same should some soon speak still such sure take talk than thank
    thanks that them then there these they thing things think this those time today tomorrow tonight very want wait week weekend well went were what when where
    which while will wish with work would yesterday your yours""".split())


def _points(message: str) -> list[str]:
    """What a message says, point by point, its thanks, greetings and praise left out."""
    return [one for one in re.split(r"(?<=[.!?\u061f])|\n+", message)
            if one.strip(" .!?\u061f") and not _COURTESY.match(one) and not (_PRAISE.match(one) and "?" not in one and not _NO_PRAISE.search(one))]


def asks_something(message: str) -> bool:
    """Whether a message asks more than how one is."""
    return any(mark in one for one in _points(message) for mark in "?\u061f")


def something_happened(message: str) -> bool:
    """Whether a message tells, by a common English word for it, that something has happened: paid, signed, dismissed."""
    return any(_HAPPENED.search(one) for one in _points(message))


def speaks_of(message: str, earlier: list[str]) -> bool:
    """Whether a message speaks of what was spoken of before, in any language, so that it is more than thanks or a greeting (CR-02)."""
    known = {word for text in earlier for word in re.findall(r"[^\W\d_]{4,}", text.casefold())} - _ORDINARY
    return any(word in known for one in _points(message) for word in re.findall(r"[^\W\d_]{4,}", one.casefold()))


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


def may_be(asked: str, held: str) -> bool:
    """Whether a judgment that the library holds under this name can be the one asked for: for each party that was named, the first word of the one
    name begins that of the other. The library's names can be cut short, misspelt or without their last letter, so code cannot say more. It is asked
    only of a judgment that NM was given, and chooses none (FR-12)."""
    ours, theirs = _parties(asked), _parties(held)
    return bool(ours) and len(ours) <= len(theirs) and all(one.startswith(other) or other.startswith(one) for one, other in zip(ours, theirs))


def _parties(name: str) -> list[str]:
    """The first word of each party in a judgment's name, left without what stands before many names."""
    sides = [[word for word in re.findall(r"[^\W\d_]{3,}", side.casefold()) if word != "the"] for side in _AGAINST.split(name)]
    return [side[0] for side in sides if side]


class Wording:
    """A source's words, made ready once for all that is looked for in them."""

    def __init__(self, words: str):
        self._run, self._begins, self._lines = _run(words)
        self._anywhere = range(len(self._run) + 1)

    def writes(self, text: str, *, from_a_line: bool = False, to_a_line: bool = False) -> bool:
        """Whether these words stand here, whole and in their order: 'able to pay' is not in 'unable to pay', nor 5 days in 15 days. They can be
        asked for only where they begin a line, or end one."""
        return self._places(text, from_a_line, to_a_line) is not None

    def turned_round(self, text: str) -> str | None:
        """What this source says between two parts of a quotation, and the quotation leaves out behind its dots, where that turns the meaning
        round or limits it."""
        places = self._places(text) or []
        for (_, end), (start, _) in pairwise(places):
            words = sorted({end, start, *(one for one in self._begins if end < one < start)})
            left = " ".join(self._run[one:following] for one, following in pairwise(words))
            if _TURNS.search(left):
                return left
        return None

    def _places(self, text: str, from_a_line: bool = False, to_a_line: bool = False) -> list[tuple[int, int]] | None:
        """Where each part of these words stands, a gap apart, or None where one does not."""
        at, parts, places = 0, list(_parts(text)), []
        for number, (part, whole_before, whole_after) in enumerate(parts, 1):
            begins = self._lines if from_a_line and number == 1 else self._begins if whole_before else self._anywhere
            ends = self._lines if to_a_line and number == len(parts) else self._begins if whole_after else self._anywhere
            while (at := self._run.find(part, at)) >= 0 and not (at in begins and self._is_edge(at + len(part), ends)):
                at += 1
            if at < 0:
                return None
            places.append((at, at + len(part)))
            at += len(part)
        return places

    def _is_edge(self, end: int, edges: Container[int]) -> bool:
        # A mark that keeps two numbers apart belongs to neither.
        return end in edges or (self._run[end:end + 1] == "\u00b7" and end + 1 in edges)


def writes(source: dict[str, Any], text: str) -> bool:
    """Whether what a label stands for (H23) writes these words, in any wording of it."""
    return any(Wording(one).writes(text) for one in wordings(source))


def changed_in(sources: Iterable[dict[str, Any]], text: str) -> str | None:
    """Why a quotation that is written in its source may still say something else than it: a word that turns it round was put in between square
    brackets, or left out behind the dots. Neither is a certain fault: a fair quotation may do both, so it is for a reader to see."""
    for put_in in re.findall(r"\[([^\[\]]*)\]", text):
        if _TURNS.search(put_in):
            return f"The words in square brackets, \u201c{put_in.strip()}\u201d, are the writer's own and may turn the quotation round."
    if len(list(_parts(text))) < 2:
        return None
    left = [Wording(one).turned_round(text) for source in sources for one in wordings(source) if writes({"words": one}, text)]
    return (f"The dots leave out words that may turn it round or limit it: \u201c{left[0]}\u201d." if left and all(left) else None)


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
