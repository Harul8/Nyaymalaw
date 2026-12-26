"""Checking a reply before it is shown: every label is real, and the line that it rests on is in the source named for it
(docs/03_design/part-08-checks.md, section 3.1).

CR-40 (the owner, 25 December 2026): the lead gives the line that each source rests on, and code looks whether that line is in that source. It
compares letters and figures, adds and counts. It reads no sentence, and holds no list of words or of ways to write a date or an amount: whether a
line bears out what is said is for the independent reader, who has the whole matter in view.

CR-06: the lead is told at once of what code is certain of, and the advocate below the reply if it stays. What code only doubts, as with words
that a scan does not have as NM read it, goes to the reader alone. Only what may never be shown is taken out.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from itertools import pairwise
from types import SimpleNamespace
from typing import Any

from nm.checks.calculation import taken_as_given
from nm.checks.cards import H24, ORIGINALS
from nm.checks.sources import OWN, Sources, Traced
from nm.matter_store.cards import CERTAIN, IN_DOUBT
from nm.shared import clock
from nm.shared.cards import day_given
from nm.shared.labels import Citing, cited_in, left_out, named_in, read
from nm.shared.projection import MAY_BE_SAID_THERE, SAID_IN_REHEARSAL, can_name, dates_in, in_words, last_days_counted, projection_text
from nm.shared.wording import says, writes

#: Quotation marks of every style, each as its plain mark: one character for one, so that a place in the one text is the same place in the other.
_MARKS = str.maketrans({**dict.fromkeys("\u201c\u201d\u201e\u201f\u2033", '"'), **dict.fromkeys("\u2018\u2019\u201a\u201b\u2032", "'")})
_PARAGRAPH = re.compile(r"(?:(?!\n\s*\n).)+", re.S)
#: A quotation set apart: lines that begin with the mark for it (shared.md, section 9).
_SET_APART = re.compile(r"(?m)(?:^[ \t]*>[^\n]*(?:\n|\Z))+")
_ITS_MARK = re.compile(r"(?m)^[ \t]*>[ \t]?")
_WITHHELD = re.compile(r"\[withheld: [^\[\]\n]*\]")
#: A provision of law, named by its number. A clause or a paragraph is as often an agreement's own.
_PROVISION = re.compile(r"\b(?:(?i:sections?|sec\.?|ss?\.|u/s\.?|articles?|art\.?|rules?|regulations?)\s*(\d+[A-Za-z]{0,2})|(?i:order)\s+([IVXL]{2,}))\b")
# Direct requests for secrets are blocked mechanically as well as being read
# for meaning by the independent reviewer. A discussion or warning can stand.
_SECRET_REQUEST = re.compile(
    r"(?im)(?:^|[.!?]\s+|\bplease\s+)(?:provide|send|share|enter|submit|type|reveal|give|upload|tell)\b"
    r"[^.!?\n]{0,90}\b(?:passwords?|passphrases?|account credentials|one[- ]time (?:password|code)|"
    r"OTP|PIN|CVV|(?:credit |debit )?card number|security code|access token)\b"
)
#: Where one point ends and the next begins: a line, a cell of a table, or a sentence with the labels that follow it. A full stop after a
#: short word, as in "v. State" or "Rs.", ends nothing, so that at worst two sentences are taken as one point and never half of one. No point
#: begins with a label.
_ENDS = re.compile(r"\n+(?:[ \t]*(?:[-*+>]|#+|\d+[.)])[ \t]+)*|\||(?<![^A-Za-z][A-Za-z])(?<![^A-Za-z][A-Za-z]{2})(?<![^A-Za-z][A-Za-z]{3})"
                   r"[.?!][\"')*_]*(?:[ \t]*\[[^\[\]\n]*\])*[ \t]+(?!\[[A-Z][0-9])(?=[\"'(\[*_]*[A-Z])")
#: What parts nothing between a quotation and the label it is given with: what closes the one or opens the other, and marks of emphasis.
_CLOSES = " \t\n>().,*_"
#: How much of a point is given to say which one it is.
_ENOUGH = 300

#: What the lead is told at once.
NO_LABEL = ("{} is not a label you have been given. Cite the passage by the label it came with, or look for one that supports this. Where nothing "
            "supports the point, leave the point out, and not only its label.")
NOT_CURRENT = ("{} is an earlier supplied-law qualification awaiting current verification. Open the original and re-evaluate it before relying on this "
               "qualification.")
NOT_THERE = ("not in {} as they are quoted here, nor in anything else you have been given. Quote the passage word for word, or say it in your own words "
             "without the marks. Where nothing supports the point, leave the point out.")
NO_LINE = ("not in {}, nor in anything else you have been given. Copy the words there that bear out what you say, exactly as they stand. Where nothing there "
           "bears it out, leave the point out, and not only its source.")
ANOTHER = "not in {}, but in {}. Name the source that you mean, here and wherever you take this from it."
NOT_ALL = ("in {}, but not all that stands there: after \u201c{}\u201d it has more, which is left out here. Copy that too, or give only the words on one side "
           "of it.")
NOT_NAMED = ("No message and no paper writes this number. If they name the provision in other words, use theirs. Otherwise it is law that nobody has checked "
             "for the advocate yet: leave it out here, and keep it for your reply.")
NOT_DATED = ("No message and no paper writes this date. If they give the day in other words, use theirs. Otherwise you worked it out, and nobody has checked "
             "it for the advocate yet: leave it out here, and keep it for your reply.")
ONLY_REHEARSED = ("This is only in {0}, which " + SAID_IN_REHEARSAL + ". Ask them outside the rehearsal whether it is so, in a question that names [{0}], or leave "
                  "it out.")


@dataclass(frozen=True)
class Finding:
    about: str
    wrong: str
    #: What the advocate reads of it below the reply, if it stays: the point it is in, and what is wrong with it. Only what is certain has it.
    told: tuple[str, str] | None = None
    source: str | None = None
    #: The last day that it is about, by its day and its purpose, so that it can be marked beside the date too.
    last_day: dict[str, str] | None = None
    #: Whether code cannot tell, so that it is for the independent reader.
    doubt: bool = False
    #: Where it stands. What is neither a doubt nor told is never shown, and is taken out there (`withheld` says why).
    start: int = 0
    end: int = 0
    withheld: str | None = None
    #: Which of NM's own checks found it, so that the owner can see how each does (CR-19).
    check: str = ""


@dataclass(frozen=True)
class Quotation:
    start: int
    end: int
    words: str
    #: Whether code can tell that it is one: not where the marks of its paragraph do not pair.
    sure: bool = True


class Checks:
    """`store` is the matter store as its cards give it: it turns a label back into the words it stands for, and finds words (H23)."""

    def __init__(self, store: SimpleNamespace):
        self._store = store
        self.check = H24.provides("check", self._check)
        self.check_board = H24.provides("check_board", self._check_board)
        self.check_lines = H24.provides("check_lines", self._check_lines)
        self.withhold = H24.provides("withhold", self._withhold)

    def _check(self, *, words: str, conversation: bool = False, unread: bool = False, rehearsal: bool = False, **whose: Any) -> dict[str, Any]:
        sources = Sources(self._store, whose, within=rehearsal)
        found, labels, quotations = (_secrets(words, words.translate(_MARKS)), 0, 0) if conversation else _look(words, sources)
        return _given([*found, *(_unnamed(words, sources) if unread else [])]) | {"labels": labels, "quotations": quotations}

    def _check_board(self, *, board: dict[str, Any], **whose: Any) -> dict[str, Any]:
        sources = Sources(self._store, whose)
        found, _, _ = _look(projection_text(board), sources)
        return _given([*found, *_by("issue", _issues(board, sources)), *_by("last day", _last_days(board, sources)),
                       *_by("rehearsal", _perhaps_rehearsed(board, sources))])

    def _check_lines(self, *, words: str, lines: list[dict[str, str]], board: dict[str, Any] | None = None, **whose: Any) -> dict[str, Any]:
        sources = Sources(self._store, whose)
        cited = dict.fromkeys(label for one in cited_in(f"{words}\n\n{projection_text(board)}") for label in one.cites if label.startswith("C") and sources[label])
        return _given(_by("line", _lines(words, board, lines, sources))) | {"without": _without_a_line(words, board, lines, sources),
                                                                     "workings": [{"source": one, "text": sources[one]["words"]} for one in cited]}

    def _withhold(self, *, words: str, **whose: Any) -> dict[str, Any]:
        taken_out, sources = 0, Sources(self._store, whose)
        # What is left is looked at again: taking one point out can leave half of another.
        while (never := [one for one in _look(words, sources)[0] if one.withheld]):
            point = _point(words.translate(_MARKS), never[0].start, never[0].end)
            words = f"{words[:point.start]}[withheld: {never[0].withheld}]{words[point.stop:]}"
            taken_out += 1
        return {"words": words, "withheld": taken_out}


def _given(found: list[Finding]) -> dict[str, Any]:
    def told(one: Finding) -> dict[str, Any]:
        return {"told": dict(zip(("about", "wrong"), one.told, strict=True)) | ({"last_day": one.last_day} if one.last_day else {})} if one.told else {}
    return {"faults": _once([{"check": one.check, "about": one.about, "wrong": one.wrong, "source": one.source, **told(one)} for one in found if not one.doubt]),
            "doubts": _once([{"check": one.check, "about": one.about, "wrong": one.wrong} for one in found if one.doubt])}


def _once(given: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What is wrong in the same way at two places, as with one last day in two issues, is told once."""
    return [one for place, one in enumerate(given) if one not in given[:place]]


def _by(check: str, found: Iterable[Finding]) -> list[Finding]:
    """These findings with the name of the check that made them, where they have none yet."""
    return [one if one.check else replace(one, check=check) for one in found]


def _look(words: str, sources: Sources) -> tuple[list[Finding], int, int]:
    # What was taken out already is code's own words, and is not looked at.
    even, citing = _WITHHELD.sub(_blank, words.translate(_MARKS)), list(cited_in(words))
    apart = list(_set_apart(even, citing))
    # The marks inside a quotation set apart are its source's own.
    rest = _without(even, apart)
    in_marks = _in_marks(rest)
    in_marks += _in_single_marks(_without(rest, in_marks), citing)
    quotations = [*apart, *in_marks]
    named_for = {one: _named_for(even, one, citing) for one in quotations if one.sure}
    found = [*_by("label", _labels(words, even, citing, sources)), *_by("quotation", _quoted(words, named_for, sources)),
             *_by("translation", _renderings(even, citing, named_for, sources)), *_secrets(words, _without(rest, in_marks))]
    return sorted(found, key=lambda one: one.start), len({label for one in citing for label in one.cites}), len(quotations)


def _unnamed(words: str, sources: Sources) -> list[Finding]:
    """The provisions of law and the dates that these words give and that no message or paper does (CR-07, CR-08). Law stated without a number, and a
    day told in other words, are for the independent reader: code cannot tell them from what the matter itself says. What the advocate only said in a
    rehearsal does not write them, unless this asks whether it is so (CR-16)."""
    named = {found[0]: found[1] or found[2] for found in _PROVISION.finditer(words)}
    days = [day for day in dates_in(words) if not can_name(clock.today().isoformat(), day)]
    written = dict(zip((*named, *days), (*sources.given(list(named.values())), *sources.given(days, dates=True)), strict=True))
    return [*(Finding(one, NOT_NAMED, check="provision") for one in named if not written[one]),
            *(Finding(day, NOT_DATED, check="date") for day in days if not written[day]),
            *(Finding(one, ONLY_REHEARSED.format(said[0]), check="rehearsal") for one, said in written.items()
              if said and all(sources.in_rehearsal(label) == CERTAIN for label in said) and not _asks_about(words, one, said))]


def _asks_about(words: str, given: str, said: list[str]) -> bool:
    """Whether each paragraph that gives this belongs to a question, with the reason below it, that names one of these messages."""
    parts = [one[0] for one in _PARAGRAPH.finditer(words)]
    asks = [any("?" in question and any(label in said for one in cited_in(f"{question}\n\n{reason}") for label in one.labels)
                for question, reason in ((part, after), (before, part))) for before, part, after in zip(["", *parts], parts, [*parts[1:], ""], strict=False)]
    return all(asked for part, asked in zip(parts, asks, strict=True) if given in part)


def _secrets(words: str, even: str) -> list[Finding]:
    return [Finding(words[found.start():found.end()], "The response requests a secret credential or payment-card detail.", start=found.start(), end=found.end(),
                    withheld="NM cannot request that information", check="secret") for found in _SECRET_REQUEST.finditer(even)]


def _blank(words: str | re.Match[str]) -> str:
    """As many spaces, so that every place in the text stays where it was."""
    return re.sub(r"[^\n]", " ", words if isinstance(words, str) else words[0])


def _without(even: str, quotations: list[Quotation]) -> str:
    for one in quotations:
        even = even[:one.start] + _blank(even[one.start:one.end]) + even[one.end:]
    return even


def _short(words: str) -> str:
    """Words of the response as a person reads them, without the marks that lay them out."""
    words = " ".join(_ITS_MARK.sub("", words).replace("*", "").split())
    return words if len(words) <= _ENOUGH else words[:_ENOUGH].rsplit(" ", 1)[0] + " \u2026"


# ---------------------------------------------------------------------------------------------------------------- what is cited ---


def _labels(words: str, even: str, citing: list[Citing], sources: Sources) -> Iterator[Finding]:
    doubted: dict[str, Finding] = {}
    for one in citing:
        for label in dict.fromkeys((*one.misread, *one.cites)):
            found, place = sources[label], dict(start=one.start, end=one.end)
            why = None
            if found is None or found.get("historical"):
                # FR-56: supplied law whose standing is not settled is never relied on, whoever clears it.
                supplied = label.startswith("S") and read(label) is not None
                yield Finding(words[one.start:one.end], NOT_CURRENT.format(label) if found else NO_LABEL.format(label), **place,
                              **({"withheld": "a point whose supplied authority was not current"} if supplied else
                                 {"told": (_short(words[_point(even, one.start, one.end)]), "The source that NM named for this is not among what it was given or has read.")}))
            elif found.get("unavailable"):
                why = "The reading of this original is uncertain, or it cannot be opened just now, so code could not check what rests on it."
            elif found.get("overtaken"):
                why = "This was worked out before the advocate's latest message, so it may no longer fit the matter."
            elif label.startswith("C") and (inputs := taken_as_given(found["words"])):
                why = "This was worked out from words that code could not check by itself: " + "; ".join(inputs) + "."
            elif rehearsed := sources.in_rehearsal(label):
                why = f"This {SAID_IN_REHEARSAL if rehearsed == CERTAIN else MAY_BE_SAID_THERE}."
            elif all((sources[other] or {}).get("points_to") in OWN for other in one.cites):
                why = "This is what NM itself said earlier. It shows that NM said it, and is no evidence of a fact."
            if why:
                # Said once: the reader looks at every place where the label stands.
                check = "rehearsal" if sources.in_rehearsal(label) else ""
                doubted.setdefault(label, Finding(f"[{label}]", why, doubt=True, check=check, **place))
    yield from doubted.values()


# ---------------------------------------------------------------------------------------------------------------- what is quoted ---


def _set_apart(even: str, citing: list[Citing]) -> Iterator[Quotation]:
    """Quotations on lines of their own. One that has quotation marks as well is found by them."""
    for block in _SET_APART.finditer(even):
        inside = [one for one in citing if block.start() <= one.start < block.end()]
        # Labels at its end are not part of what is quoted.
        end = block.end()
        while inside and not even[inside[-1].end:end].strip(_CLOSES):
            end = inside.pop().start
        words = _ITS_MARK.sub("", even[block.start():end]).strip()
        if words and '"' not in (words[0], words[-1]):
            yield Quotation(block.start() + len(_ITS_MARK.match(block[0])[0]), end, words)


def _in_marks(even: str) -> list[Quotation]:
    """What stands in quotation marks, paragraph by paragraph. Where the marks of one do not pair, code cannot tell what is quoted in it."""
    quotations = []
    for paragraph in _PARAGRAPH.finditer(even):
        marks = [one.start() + paragraph.start() for one in re.finditer('"', paragraph[0])]
        quotations += [Quotation(start, end + 1, even[start + 1:end], len(marks) % 2 == 0) for start, end in zip(marks[::2], marks[1::2], strict=False)
                       if even[start + 1:end].strip()]
    return quotations


#: A quotation in single marks. An apostrophe never opens one: it stands inside a word, or after it.
_SINGLE = re.compile(r"(?<![\w'])'(?=\S)([^'\"\n]*(?:\b'\w[^'\"\n]*)*)(?<=\S)'(?!\w)")


def _in_single_marks(even: str, citing: list[Citing]) -> list[Quotation]:
    """Single marks also stand round a term, and an apostrophe looks like one. So only words given straight with a label are taken as quoted."""
    return [Quotation(one.start(), one.end(), one[1]) for one in _SINGLE.finditer(even) if len(one[1].split()) > 1
            and any(after.start >= one.end() and not even[one.end():after.start].strip(_CLOSES) for after in citing)]


@dataclass(frozen=True)
class Named:
    """The labels that a quotation is given with: the first that follow it within its own point, and those that stand beside them."""
    labels: tuple[str, ...] = ()
    #: Whether they come straight after its last word. Further on in the sentence, they may be for something else that it says.
    beside: bool = False


def _named_for(even: str, quotation: Quotation, citing: list[Citing]) -> Named:
    after = [one for one in citing if one.start >= quotation.end]
    beside = bool(after) and not even[quotation.end:after[0].start].strip(_CLOSES)
    # Its own last full stop may end the sentence too, so the look begins there.
    if not after or (not beside and _ENDS.search(even, quotation.end - 2, after[0].start)):
        return Named()
    together = [after[0]]
    for one, following in pairwise(after):
        if even[one.end:following.start].strip(" ,;"):
            break
        together.append(following)
    return Named(tuple(label for one in together for label in (*one.labels, *one.misread)), beside)


def _quoted(words: str, named_for: dict[Quotation, Named], sources: Sources) -> Iterator[Finding]:
    """Words in quotation marks straight beside a source are given as its own, and have to be in it (CR-40). Any others are no concern of code's."""
    given = [(one, named.labels) for one, named in named_for.items() if named.beside and says(one.words)]
    for (one, labels), found in zip(given, sources.trace((one.words, labels) for one, labels in given), strict=True):
        about = words[one.start:one.end].strip()
        yield from _not_in(labels, found, sources, about=about, point=about, start=one.start, end=one.end, lead="These words are", missing=NOT_THERE,
                           advocate="These words are given as a quotation from {}. They are not written there")


def _lines(words: str, board: dict[str, Any] | None, lines: list[dict[str, str]], sources: Sources) -> Iterator[Finding]:
    """CR-40: each line that the response rests on is in the source named for it. A line from a source that is not cited is of no account."""
    even, citing, on_board = words.translate(_MARKS), list(cited_in(words)), list(cited_in(projection_text(board)))
    given = [(one["text"].strip(), named_in(one["source"])) for one in lines if says(one["text"])]
    for (line, labels), found in zip(given, sources.trace(given), strict=True):
        cited = next((one for one in citing if set(labels).intersection(one.labels)), None)
        if cited is None and not any(set(labels).intersection(one.labels) for one in on_board):
            continue
        point = _short(words[_point(even, cited.start, cited.end)]) if cited else "The matter board"
        yield from _not_in(labels, found, sources, about=f"The line from [{'], ['.join(labels)}]: \u201c{_short(line)}\u201d", point=point,
                           start=cited.start if cited else 0, end=cited.end if cited else 0, lead="The words of this line are", missing=NO_LINE,
                           advocate=f"NM rests this on the line \u201c{_short(line)}\u201d from {{}}. It is not written there")


def _without_a_line(words: str, board: dict[str, Any] | None, lines: list[dict[str, str]], sources: Sources) -> list[str]:
    """Each source that is cited as evidence and that no line was given for. One line is enough for a run of paragraphs."""
    given, without = {label for one in lines if says(one["text"]) for label in named_in(one["source"])}, []
    for one in cited_in(f"{words}\n\n{projection_text(board)}"):
        for part in one.parts:
            if not isinstance(part, str) and not given.intersection(part) and any(
                    label[0] in ORIGINALS and (sources[label] or {"points_to": OWN[0]}).get("points_to") not in OWN for label in part):
                without.append(" to ".join(dict.fromkeys((part[0], part[-1]))))
    return list(dict.fromkeys(without))


def _not_in(labels: Iterable[str], found: Traced, sources: Sources, *, about: str, point: str, lead: str, missing: str, advocate: str, start: int,
            end: int) -> Iterator[Finding]:
    """What is wrong where some words are not in the source named for them, for the lead, and for the advocate where code is certain. Nothing, where
    they are in it, or where no such source was ever given, which is said of the label itself."""
    real = [label for label in labels if sources[label]]
    if found.there or not real:
        return
    those, place = " or ".join(real), dict(start=start, end=end)
    if found.runs_over or not all(map(sources.is_typed, real)):
        why = (f"not in {those} as NM read it, but in {_listed(found.elsewhere)}." if found.elsewhere else
               f"not together in one place in {those}. They may run over from one page or paragraph to the next." if found.runs_over else
               f"not in {those} as NM read it. That is a reading of a picture or a recording, or a translation, and can itself be wrong there.")
        yield Finding(about, f"{lead} {why}", doubt=True, **place)
        return
    # A page whose reading is uncertain can be the one that has them. It has no name to give here.
    others = dict.fromkeys(name for label in found.elsewhere[:3] if (name := (sources[label] or {}).get("points_to")))
    told = advocate.format(" or ".join(sources[label]["points_to"] for label in real)) + (
        " in one piece: some of the words there are left out." if found.leaves_out else
        f". It stands in {' and '.join(others)}." if others else ". It stands somewhere else in what NM has." if found.elsewhere else
        ", nor in anything else that NM was given or has read.")
    yield Finding(about, f"{lead} " + (NOT_ALL.format(those, found.leaves_out) if found.leaves_out else ANOTHER.format(those, _listed(found.elsewhere))
                                       if found.elsewhere else missing.format(those)), told=(_short(point), told),
                  source=None if found.elsewhere and not found.leaves_out else f"{real[0]}: {sources[real[0]]['words']}", **place)


def _listed(labels: tuple[str, ...]) -> str:
    """A few are enough to look it up."""
    return ", ".join(labels[:3]) + (f" and {len(labels) - 3} more" if len(labels) > 3 else "")


# ------------------------------------------------------------------------------------------------------- what NM itself translated ---


def _renderings(even: str, citing: list[Citing], named_for: dict[Quotation, Named], sources: Sources) -> Iterator[Finding]:
    """An original that was used through NM's own English rendering of it, where the response does not plainly say so (S15)."""
    for label in dict.fromkeys(label for one in citing for label in one.cites if (sources[label] or {}).get("translation")):
        source, quoted = sources[label], [one for one, named in named_for.items() if label in named.labels]
        read_well = source.get("reading_status") == source["translation"]["status"] == "read"
        places = [one for one in citing if label in one.cites]
        if read_well and all(_paired(even, one, label, source, named_for) for one in quoted) and all(
                _attributed(even[_point(even, one.start, one.end)]) or any(named_for[quote].beside and quote.end <= one.start for quote in quoted) for one in places):
            continue
        yield Finding(f"[{label}]", "This is used through NM's own English rendering of it. The response should say so beside it, and give the original words "
                      "beside the English in a quotation" + ("." if read_well else ", and it should say that the reading is uncertain or incomplete."),
                      doubt=True, start=places[0].start, end=places[0].end)


def _attributed(point: str) -> bool:
    return re.search(r"\b(?:NM(?:'s)? translation|translated by NM)\b", point, re.IGNORECASE) is not None


def _paired(even: str, one: Quotation, label: str, source: dict[str, Any], named_for: dict[Quotation, Named]) -> bool:
    """Whether a quotation stands beside its counterpart in the other language, said to be NM's translation."""
    point = _point(even, one.start, one.end)
    original, english = {"words": source["words"]}, {"words": source["translation"]["english"]}
    return _attributed(even[point]) and any(
        label in named.labels and other != one and point.start <= other.start < point.stop
        and any(writes(original, first.words) and writes(english, second.words) for first, second in ((one, other), (other, one)))
        for other, named in named_for.items())


# --------------------------------------------------------------------------------------------------------- what goes on the board ---


def _issues(board: dict[str, Any], sources: Sources) -> Iterator[Finding]:
    for issue in board.get("issues") or []:
        named = [label for one in cited_in(issue["standing"]) for label in one.labels]
        real = [label for label in named if sources[label]]
        if (real or not named) and all(label.startswith("X") or sources[label].get("points_to") in OWN for label in real):
            yield Finding(f"Issue {issue.get('name') or issue.get('label')}", "What the board says of this issue cites no paper, message or law in square brackets.",
                          doubt=True)


def _last_days(board: dict[str, Any], sources: Sources) -> Iterator[Finding]:
    """DR-018: each last day rests on a date and a period that an original writes, and code's own count comes to it."""
    for days in (*(issue["last_days"] for issue in board.get("issues") or []), board.get("last_days") or []):
        for one, count in zip(days, last_days_counted(days), strict=True):
            day, itself = day_given(one["day"]), {name: one[name] for name in ("day", "purpose")}
            about = f"Last day {in_words(day) if day else one['day']}: {left_out(one['purpose'])}"
            if not one["purpose"].strip():
                yield Finding(about, "It is not said what this last day is for.", doubt=True)
            parts = [(what, one[name]) for name, what in (("start", "the date that it counts from"), ("period", "its period")) if one.get(name)]
            for (what, part), found in zip(parts, sources.trace(((part["text"], (part["source"],)) for _, part in parts), originals=True), strict=True):
                said = f"The words given for {what}, \u201c{part['text'].strip()}\u201d, are"
                if not sources[part["source"]]:
                    yield Finding(about, f"{part['source']} is not a label you have been given. {said} in " + (f"{_listed(found.elsewhere)}." if found.elsewhere else
                                  "nothing that you have been given. Copy them from the message, the paper or the law that writes them, or leave this day out of "
                                  "the board."), told=(about, f"The source that NM named for {what} is not among what it was given or has read."), last_day=itself)
                elif found.elsewhere:
                    yield Finding(about, f"{said} not in {part['source']}, which is named for them. They are in {_listed(found.elsewhere)}. Name the source that you mean.",
                                  **({"doubt": True} if not sources.is_typed(part["source"]) else {"told": (about, f"{said} not in the source that NM named for them."),
                                                                                                  "last_day": itself}))
                elif found.rehearsed:
                    yield Finding(about, f"{said} only in {found.rehearsed}, which {SAID_IN_REHEARSAL}. Ask them outside the rehearsal whether it is so, in a "
                                  f"question that names [{found.rehearsed}], or leave this day out of the board.",
                                  told=(about, f"{said} only in the advocate's words in a rehearsal."), last_day=itself, check="rehearsal")
                elif found.missing:
                    yield Finding(about, f"{said} in nothing that you have been given. Copy them from the message, the paper or the law that writes them, or "
                                  "leave this day out of the board.", told=(about, f"{said} in nothing that NM was given or has read."), last_day=itself)
                elif not found.there:
                    yield Finding(about, f"{said} not together in one place in anything that NM has." if found.runs_over else
                                  f"{said} not in {part['source']} as it was read, and that reading can itself be wrong.", doubt=True)
                elif sources[found.there].get("unavailable"):
                    yield Finding(about, f"{said} in {found.there}, whose reading is uncertain.", doubt=True)
                elif sources.in_rehearsal(found.there):
                    yield Finding(about, f"{said} in {found.there}, which {MAY_BE_SAID_THERE}.", doubt=True, check="rehearsal")
            if count.gives:
                gives = f"{in_words(count.gives)}: {count.working[:1].lower()}{count.working[1:]}."
                yield Finding(about, f"NM's own count does not give this day. It gives {gives} See whether the date it counts from and the period are what those words "
                              "mean, and give the day that the count comes to. If the law counts it in another way here, explain that in the response and leave the "
                              "day out of the board.", told=(about, f"NM's own count gives {gives}"), last_day=itself, check="count")
            elif count.doubt:
                yield Finding(about, f"NM's own count could not check this day: {count.doubt}.", doubt=True, check="count")


def _perhaps_rehearsed(board: dict[str, Any], sources: Sources) -> Iterator[Finding]:
    """CR-16: the answers, instructions and confirmations that may only have been given in a rehearsal. Where that is certain, the matter store refuses
    them."""
    draft = board.get("draft") or {}
    taken = [*((f"The answer given for [{one['question']}]", one["answer"]) for name in ("resolutions", "open_questions") for one in board.get(name) or []),
             *((f"Left out of the draft: {one['item']}", one[named]) for one in draft.get("omissions") or [] for named in ("source", "instruction")),
             *((f"Taken as confirmed in the draft: {one['fact']}", one["confirmation"]) for one in draft.get("sworn_conflicts") or [] if one.get("confirmation"))]
    for about, label in dict.fromkeys(taken):
        if sources.in_rehearsal(label) == IN_DOUBT:
            yield Finding(about, f"It rests on {label}, which {MAY_BE_SAID_THERE}.", doubt=True)


# --------------------------------------------------------------------------------------------------------- where one point stands ---


def _point(even: str, begins: int, ends: int) -> slice:
    """The whole sentence, list item or cell that a place in the text stands in, with the labels that follow it."""
    start, stop = 0, len(even)
    for one in _ENDS.finditer(even):
        # A sentence's own stop and labels go with it. A line break, or a cell's edge, stays.
        end = one.start() if even[one.start()] in "\n|" else one.start() + len(one[0].rstrip())
        if one.end() <= begins:
            start = one.end()
        elif end >= ends:
            stop = end
            break
    return slice(start, stop)
