"""Checking a reply before it is shown: every label is real, and every quotation is in its source (docs/03_design/part-08-checks.md,
section 3.1).

CR-06: code is certain of little, that a label stands for nothing, that quoted words are in nothing NM has, that a count does not come out.
The lead is told that at once, and the advocate below the reply if it stays. What code only doubts goes to the independent reader, who has the
whole matter in view. Only what may never be shown is taken out.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from types import SimpleNamespace
from typing import Any

from nm.checks.calculation import taken_as_given
from nm.checks.cards import H24
from nm.checks.figures import slips
from nm.checks.sources import OWN, Sources
from nm.shared import clock
from nm.shared.labels import Citing, cited_in, left_out, read
from nm.shared.projection import can_name, date_written, dates_in, last_days_counted, projection_text
from nm.shared.wording import changed_in, writes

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
NOT_THERE = ("These words are not in {} as they are quoted here, nor in anything else you have been given. Quote the passage word for word, or say it in "
             "your own words without the marks. Where nothing supports the point, leave the point out.")
NOT_NAMED = ("No message and no paper writes this number. If they name the provision in other words, use theirs. Otherwise it is law that nobody has checked "
             "for the advocate yet: leave it out here, and keep it for your reply.")
NOT_DATED = ("No message and no paper writes this date. If they give the day in other words, use theirs. Otherwise you worked it out, and nobody has checked "
             "it for the advocate yet: leave it out here, and keep it for your reply.")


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
        self.withhold = H24.provides("withhold", self._withhold)

    def _check(self, *, words: str, conversation: bool = False, unread: bool = False, **whose: Any) -> dict[str, Any]:
        sources = Sources(self._store, whose)
        found, labels, quotations = (_secrets(words, words.translate(_MARKS)), 0, 0) if conversation else _look(words, sources)
        return _given([*found, *(_unnamed(words, sources) if unread else [])]) | {"labels": labels, "quotations": quotations}

    def _check_board(self, *, board: dict[str, Any], **whose: Any) -> dict[str, Any]:
        sources = Sources(self._store, whose)
        found, _, _ = _look(projection_text(board), sources)
        return _given([*found, *_issues(board, sources), *_last_days(board, sources)])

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
    return {"faults": _once([{"about": one.about, "wrong": one.wrong, "source": one.source, **told(one)} for one in found if not one.doubt]),
            "doubts": _once([{"about": one.about, "wrong": one.wrong} for one in found if one.doubt])}


def _once(given: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What is wrong in the same way at two places, as with one last day in two issues, is told once."""
    return [one for place, one in enumerate(given) if one not in given[:place]]


def _look(words: str, sources: Sources) -> tuple[list[Finding], int, int]:
    # What was taken out already is code's own words, and is not looked at.
    even, citing = _WITHHELD.sub(_blank, words.translate(_MARKS)), list(cited_in(words))
    apart = list(_set_apart(even, citing))
    # The marks inside a quotation set apart are its source's own.
    rest = _without(even, apart)
    in_marks, unpaired = _in_marks(rest)
    in_marks += _in_single_marks(_without(rest, in_marks), citing)
    quotations = [*apart, *in_marks]
    named_for = {one: _named_for(even, one, citing) for one in quotations if one.sure}
    named_for = {one: _said_by(even, one, citing, sources) or named if one in in_marks else named for one, named in named_for.items()}
    own = _without(rest, in_marks)
    found = [*_labels(words, even, citing, sources), *_quoted(words, named_for, sources), *unpaired,
             *_renderings(even, citing, named_for, sources), *_secrets(words, own), *_slips(words, own, citing, sources)]
    return sorted(found, key=lambda one: one.start), len({label for one in citing for label in one.cites}), len(quotations)


def _unnamed(words: str, sources: Sources) -> list[Finding]:
    """The provisions of law and the dates that these words give and that no message or paper does (CR-07, CR-08). Law stated without a number, and a
    day told in other words, are for the independent reader: code cannot tell them from what the matter itself says."""
    named = {found[0]: found[1] or found[2] for found in _PROVISION.finditer(words)}
    days = [day for day in dates_in(words) if not can_name(clock.today().isoformat(), day)]
    return [*(Finding(one, NOT_NAMED) for one, written in zip(named, sources.given(list(named.values())), strict=True) if not written),
            *(Finding(day, NOT_DATED) for day, written in zip(days, sources.given(days, dates=True), strict=True) if not written)]


def _slips(words: str, own: str, citing: list[Citing], sources: Sources) -> Iterator[Finding]:
    """What the reply's own sentences count, number or name: a quoted sum or name is its source's own."""
    ends = [0, *(place for one in _ENDS.finditer(own) for place in one.span()), len(own)]
    # What ends a point, its full stop and the labels after it, goes with it.
    points = [(start, own[start:following]) for start, following in zip(ends[::2], [*ends[2::2], len(own)], strict=True) if own[start:following].strip()]
    for one in slips(points, citing, sources):
        about = _short(words[one.start:one.end])
        yield Finding(about, one.wrong, told=(about, one.told) if one.told else None, doubt=not one.told, start=one.start, end=one.end)


def _secrets(words: str, even: str) -> list[Finding]:
    return [Finding(words[found.start():found.end()], "The response requests a secret credential or payment-card detail.", start=found.start(), end=found.end(),
                    withheld="NM cannot request that information") for found in _SECRET_REQUEST.finditer(even)]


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
            elif all((sources[other] or {}).get("points_to") in OWN for other in one.cites):
                why = "This is what NM itself said earlier. It shows that NM said it, and is no evidence of a fact."
            if why:
                # Said once: the reader looks at every place where the label stands.
                doubted.setdefault(label, Finding(f"[{label}]", why, doubt=True, **place))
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


def _in_marks(even: str) -> tuple[list[Quotation], list[Finding]]:
    """What stands in quotation marks, paragraph by paragraph. Where the marks of one do not pair, code cannot tell what is quoted in it."""
    quotations, unpaired = [], []
    for paragraph in _PARAGRAPH.finditer(even):
        marks = [one.start() + paragraph.start() for one in re.finditer('"', paragraph[0])]
        sure = len(marks) % 2 == 0
        if not sure:
            unpaired.append(Finding(_short(even[marks[-1]:paragraph.end()]), "The quotation marks in this paragraph do not pair, so code could not tell what "
                                    "is quoted in it, and checked none of it.", doubt=True, start=marks[-1], end=marks[-1] + 1))
        quotations += [Quotation(start, end + 1, even[start + 1:end], sure) for start, end in zip(marks[::2], marks[1::2], strict=False)
                       if even[start + 1:end].strip()]
    return quotations, unpaired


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


#: A source that speaks, in the words before a quotation: "the notice says", "[M1] states that", "Your message says the notice".
_SPEAKS = r"(?:says?|said|states?|stated|reads?|provides?|provided|gives?|requires?|records?|recorded|writes?|wrote|declares?|declared)"
_LABEL_SPEAKS = re.compile(rf"\b{_SPEAKS}\b[^.;:\n]{{0,60}}[,:]?\s*[*_(]*$", re.I)
_MESSAGE_SPEAKS = re.compile(rf"\byour\s+(?:own\s+)?message\b\s*(?:\[[^\[\]\n]*\]\s*)?{_SPEAKS}\b[^.;:\n]{{0,60}}[,:]?\s*[*_(]*$", re.I)
#: The quotation is what its subject says: The notice "gives us fifteen days".
_SUBJECT = re.compile(r"(?:^|[.!?\n]\s*|,\s*|\band\s+)(?:the|their|this|that)\s+(?:notice|message|agreement|deed|lease|contract|order|judgment|memo|letter|section|act|"
                      r"clause)\s*[*_(]*$", re.I)
_WHAT_IT_SAYS = re.compile(rf"{_SPEAKS}\b", re.I)
#: Words by which a sentence proposes words, or says what a source does not say. What it then quotes is no quotation of the source.
_PROPOSES = re.compile(r"\b(?:should|could|would|might|must|suggest\w*|propos\w*|draft\w*|instead|not|nothing|no|never|nowhere|silent|if|whether|without|add|replace|"
                       r"rather|so|we|can|will|write|unless|meaning|means|mean|call\w*|term\w*)\b|n't\b", re.I)


def _said_by(even: str, quotation: Quotation, citing: list[Citing], sources: Sources) -> Named | None:
    """The source that a sentence itself says it quotes, where its label does not follow straight after the quotation."""
    point = _point(even, quotation.start, quotation.end)
    before = even[point.start:quotation.start]
    here = [one for one in citing if point.start <= one.start < point.stop]
    after = [one for one in here if one.start >= quotation.end]
    if (after and not even[quotation.end:after[0].start].strip(_CLOSES)) or _PROPOSES.search(before):
        return None
    earlier = [one for one in here if one.end <= quotation.start]
    if earlier and _LABEL_SPEAKS.search(even[earlier[-1].end:quotation.start]):
        return Named((*earlier[-1].labels, *earlier[-1].misread), True)
    if _MESSAGE_SPEAKS.search(before):
        return Named(tuple(sources.messages()), True)
    if after and _SUBJECT.search(before) and _WHAT_IT_SAYS.match(quotation.words):
        return Named((*after[0].labels, *after[0].misread), True)
    return None


def _quoted(words: str, named_for: dict[Quotation, Named], sources: Sources) -> Iterator[Finding]:
    traced = sources.trace((one.words, named.labels) for one, named in named_for.items())
    for (one, named), found in zip(named_for.items(), traced, strict=True):
        place = dict(start=one.start, end=one.end)
        real = [label for label in named.labels if sources[label]]
        # Words of the matter's own need no label, and where no label is real, that is the fault, and it is said of the label.
        if found.there or ((found.elsewhere or found.runs_over or named.labels) and not real):
            written = (found.there,) if found.there else found.elsewhere
            if why := changed_in((source for label in written if (source := sources[label]) and not source.get("unavailable")), one.words):
                yield Finding(words[one.start:one.end].strip(), why + " Read it against its source.", doubt=True, **place)
            continue
        about, those = words[one.start:one.end].strip(), " or ".join(real)
        if found.missing and named.beside:
            source = sources[real[0]]
            yield Finding(about, NOT_THERE.format(those), told=(_short(about), "These words are given as a quotation from " +
                          " or ".join(sources[label]["points_to"] for label in real) + ". They are not written there, nor in anything else that NM was given or has "
                          "read."), source=f"{real[0]}: {source['words']}", **place)
            continue
        why = (f"These words are not in {those} as they are quoted. They are in {_listed(found.elsewhere)}." if found.elsewhere else
               "No source is named for these words, and they are in nothing that NM has. They may be words proposed for use, or an ordinary expression."
               if not real else
               "These words do not stand together in anything that NM has. They may run over from one page or paragraph to the next." if found.runs_over else
               f"These words are in nothing that NM has. The source further on in the sentence, {those}, may be for something else that it says." if found.missing else
               f"These words are in nothing that NM has as it was read. {those} is a reading of a picture or a recording, or a translation, and can itself be "
               "wrong there.")
        yield Finding(about, why, doubt=True, **place)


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
            about, itself = f"Last day {_in_words(date_written(one['day'])) or one['day']}: {left_out(one['purpose'])}", {name: one[name] for name in ("day", "purpose")}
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
                    yield Finding(about, f"{said} not in {part['source']}, which is named for them. They are in {_listed(found.elsewhere)}.", doubt=True)
                elif found.missing:
                    yield Finding(about, f"{said} in nothing that you have been given. Copy them from the message, the paper or the law that writes them, or "
                                  "leave this day out of the board.", told=(about, f"{said} in nothing that NM was given or has read."), last_day=itself)
                elif not found.there:
                    yield Finding(about, f"{said} not together in one place in anything that NM has." if found.runs_over else
                                  f"{said} not in {part['source']} as it was read, and that reading can itself be wrong.", doubt=True)
                elif sources[found.there].get("unavailable"):
                    yield Finding(about, f"{said} in {found.there}, whose reading is uncertain.", doubt=True)
            if count.gives:
                gives = f"{_in_words(count.gives)}: {count.working[:1].lower()}{count.working[1:]}."
                yield Finding(about, f"NM's own count does not give this day. It gives {gives} Give the day that the count comes to. If it counts from another date "
                              "than those words write, give only the words that write that date. If the law counts it in another way here, explain that in the "
                              "response and leave the day out of the board.", told=(about, f"NM's own count gives {gives}"), last_day=itself)
            elif count.doubt:
                yield Finding(about, f"NM's own count could not check this day: {count.doubt}.", doubt=True)
            elif count.assumed:
                yield Finding(about, f"{count.assumed}.", doubt=True)


def _in_words(day: date | None) -> str:
    return f"{day.day} {day:%B %Y}" if day else ""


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
