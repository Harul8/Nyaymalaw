"""A judgment found by the names of its parties, however they are typed, and by its citation, its court and its year (FR-12).

The library does not hold every judgment, so the one that comes near may not be the one that was meant. Four rules keep a wrong one from being
opened as if it were the one asked for:

1. **All that was given has to be borne out by the judgment itself:** each party on its own side, the year, the court and the citation. What the
   library has too little of to check, such as the end of a name that it cut short, is said.
2. **What is borne out has to lead to that judgment, and not by accident.** Where a party was named only in part, or only a part can be checked,
   that part could be another's. So it is worked out how many held judgments would bear as much out by accident: from how many others have the
   part of the one party, and how many have that of the other. If it is more than one in ten, the judgment is offered, not opened.
3. **Another spelling is a slip only where it cannot be another name.** A letter dropped, doubled or moved, or another vowel, within a longer word,
   may be a slip. A changed consonant is another name, and so are two spellings that the library knows as two names: Ramesh and Rakesh, Kiran and
   Karan.
4. **What fits more than one is never chosen.** All are offered, the closest first. Initials that only one of two names has, or "& Ors", tell
   nobody apart. Only the very name that was given opens beside others that have more to them, and those are then named.

Nothing here is a search by meaning, and no name leaves this computer.
"""
from __future__ import annotations

import re
from bisect import bisect_left
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from heapq import nlargest, nsmallest
from math import log
from typing import NamedTuple

from nm.authority_sources import citations
from nm.authority_sources.asked import SUPREME, Asked, court, court_reported, may_be
from nm.authority_sources.parties import BODIES, FORMS, STATE, Compared, Party, compare, initials, lost, one_letter, party, same, sound

#: How many judgments are offered at most, and of how many of the nearest it is said what does not fit.
OFFERED, EXPLAINED = 10, 3
#: How many names are compared word by word: of those that have every word that was given, and of those that have the most of them.
COMPARED, NEAREST = 300, 60
#: A word in more names than this tells little. It is looked for only among the judgments that have the rarer words.
COMMON = 1_000
#: How many held judgments, at most, may be expected to bear a name out by accident, for one that does to be opened.
LUCK = 0.1
#: One of two spellings is a slip if the other is at least this many times as common in the library.
SCARCE = 100
#: No judgment's name is as long as this, nor any word of one.
LONGEST, LONGEST_WORD = 1_000, 40

Key = tuple[str, int, str, int]


class Held(NamedTuple):
    """A judgment as the library names it. `title` is its full title, and `cited` its citations, each with whether it is confirmed."""
    case: str
    title: str
    name: str
    court: str
    year: int
    cited: tuple[tuple[str, bool], ...] = ()


@dataclass(frozen=True)
class Found:
    """The judgment that was asked for, if only one fits; or the titles of those that come near. And what there is to say about it."""
    case: str | None = None
    near: tuple[str, ...] = ()
    about: tuple[str, ...] = ()


_NUMBERED = re.compile(r",?\s*number (\d+) of \d+ with this title\W*$", re.I)
_VERSUS = re.compile(r"\b(?:v|vs|versus)\b")
_NOT_LETTERS = {ord(mark): None for mark in map(chr, range(128)) if not mark.isalnum()} | dict.fromkeys(map(ord, "‘’“”–—… "))


def _letters(name: str) -> str:
    """A name as letters alone, so that spacing, stops and capitals do not matter."""
    return _VERSUS.sub("vs", name.casefold()).translate(_NOT_LETTERS)


def _tells(given: Party, place: int) -> bool:
    """Whether a judgment is looked for by a word: not by an initial, nor by how a State is described, or what a company is by law."""
    return len(given.words[place]) > 1 and given.words[place] not in FORMS and not (given.public and place)


def _written_otherwise(given: Party, held: Party) -> Iterator[tuple[int, str]]:
    """The words of a party that a held one has in another spelling of the same sound, by their places, each with the held spelling."""
    for place, word in enumerate(given.words):
        if " " not in word and word not in held.words and (there := next((one for one in held.words if same(word, one)), None)):
            yield place, there


def _otherwise(given: Party, seen: Compared, held: Party) -> list[tuple[str, str]]:
    """Each word that the library writes otherwise than it was given, as both write it."""
    return [(held.as_said([held.words.index(word)]), given.as_said([place]))
            for place, word in sorted({**dict(_written_otherwise(given, held)), **seen.otherwise}.items())]


def _air(where: str) -> str:
    """The AIR of one court, which counts its pages by themselves."""
    return {SUPREME: "airsc", court("High Court of Andhra Pradesh"): "airap"}.get(where, f"air, {where}")


class Names:
    """Every judgment the library holds, by its parties, its court, its year and its citations. Made once, when the library opens."""

    def __init__(self, held: Iterable[Held]):
        self.held = list(held)
        self.parties: list[tuple[Party, Party]] = []
        self.courts = [court(one.court, one.year) for one in self.held]
        #: Under what each court's own AIR stands here, the Supreme Court's first.
        self._airs = list(dict.fromkeys(map(_air, (SUPREME, *self.courts))))
        self.cited: list[dict[Key, tuple[str, bool]]] = []
        self._where: dict[str, list[int]] = {}
        self._reported: dict[Key, list[int]] = {}
        self._titled: dict[str, list[int]] = {}
        self._named: dict[str, list[int]] = {}
        #: How often the library writes a word so, but for the very end of a name, where letters were lost; and how many judgments a year has.
        self.written: Counter[str] = Counter()
        self.years = Counter(one.year for one in self.held)
        first_letters: dict[str, list[int]] = {}
        for at, one in enumerate(self.held):
            left, _, right = one.name.partition(" vs ")
            both = party(" ".join(left.split()).strip(" ,;:-")), party(" ".join(right.split()).strip(" ,;:-"))
            self.parties.append(both)
            self.cited.append({self.key(cited, at): (text, sure) for text, sure in one.cited for cited in citations.find(text)[0]})
            for key in self.cited[at]:
                self._reported.setdefault(key, []).append(at)
            for title in {_letters(one.title), _letters(f"{one.name}{one.court}{one.year}")}:
                self._titled.setdefault(title, []).append(at)
            self._named.setdefault(_letters(one.name), []).append(at)
            for side in both:
                self.written.update(side.words[:-1] if side.last else side.words)
                for piece in side.pieces:
                    for word in piece:
                        self._where.setdefault(sound(word), []).append(at)
                    if len(run := initials(piece)) > 1:
                        self._where.setdefault(sound(run), []).append(at)
                    if side.body:
                        first_letters.setdefault("".join(word[0] for word in piece), []).append(at)
        self._states = [key for key in self._where if key.startswith(STATE)]
        self._first_letters = sorted(first_letters.items())

    def key(self, cited: citations.Citation, at: int) -> Key:
        """A citation as one of this judgment. Some write AIR's year first and no court, "1984 AIR 121": it is then its own court's."""
        return (_air(self.courts[at]) if cited.series == "air" else cited.series, *cited.key[1:])

    def find(self, name: str) -> Found:
        if len(name) > LONGEST:
            return Found(about=("What was given is too long to be the name of a judgment.",))
        titled = self._titled.get(_letters(_NUMBERED.sub("", name)), [])
        if (numbered := _NUMBERED.search(name)) and 0 < int(numbered[1]) <= len(titled):
            titled = [titled[int(numbered[1]) - 1]]
        if len(titled) == 1:
            return Found(self.held[titled[0]].case)
        question = _Question(self, Asked.read(name, lambda word: sound(word) in self._where))
        return question.several(titled) if titled else question.answer(self._named.get(_letters(name), []))

    def title(self, at: int) -> str:
        """A judgment's full title. Where several share one, each has its number, by which it opens."""
        title = self.held[at].title
        alike = self._titled[_letters(title)]
        return title if len(alike) == 1 else f"{title}, number {alike.index(at) + 1} of {len(alike)} with this title"

    def reported(self, cited: citations.Citation) -> list[int]:
        """The judgments that have a citation. "1984 AIR 121" may be any court's."""
        return [at for one in (self._airs if cited.series == "air" else (cited.series,)) for at in self._reported.get((one, *cited.key[1:]), ())]

    # ------------------------------------------------------------------------------------------------ the judgments that have a word ---

    def having(self, word: str) -> set[int]:
        if word == STATE:
            return {at for key in self._states for at in self._where[key]}
        return {at for key in ((word, STATE) if word.startswith(STATE) else (sound(word),)) for at in self._where.get(key, ())}

    def others(self, word: str, at: int) -> int:
        """In how many other judgments' names a word stands."""
        return len(self.having(word) - {at})

    def hits(self, given: Party, letters: frozenset[str]) -> dict[int, set[int]]:
        """For each word that tells: the judgments whose names have it, however it stands there. It may be one word with its neighbour, or two words;
        the first letters of a body's name, or what such letters stand for."""
        words = given.words
        found: dict[int, set[int]] = {place: self.having(words[place]) for place in range(len(words)) if _tells(given, place)}
        for place in found:
            for parts in self._parted(words[place]):
                found[place] |= set.intersection(*(self.having(part) for part in parts))
            if words[place] in letters:
                found[place] |= self._by_first_letters(words[place])
        for first in range(len(words)):
            for after in range(first + 2, min(len(words), first + 8) + 1):
                run = words[first:after]
                keys = [sound("".join(run))] + (["".join(word[0] for word in run)] if given.body and len(run) > 2 else [])
                if places := {at for key in keys for at in self._where.get(key, ())}:
                    for place in range(first, after):
                        if place in found:
                            found[place] |= places
        if len(run := initials(words)) == len(given.pieces[0]):
            found[0] = self.having(run) | (self._by_first_letters(run) if len(run) > 2 else set())
        return found

    def _parted(self, word: str, most: int = 3) -> Iterator[tuple[str, ...]]:
        """The ways a word is two or three that the library knows: Subbarao."""
        for at in range(2, len(word) - 1):
            if sound(word[:at]) in self._where:
                if sound(word[at:]) in self._where:
                    yield word[:at], word[at:]
                elif most > 2:
                    yield from ((word[:at], *rest) for rest in self._parted(word[at:], 2))

    def _by_first_letters(self, letters: str) -> set[int]:
        found: set[int] = set()
        for key, places in self._first_letters[bisect_left(self._first_letters, (letters,)):]:
            if not key.startswith(letters):
                break
            found.update(places)
        return found

    def spelt_nearly(self, word: str) -> set[int]:
        """The judgments whose names have a word that is a letter away from this one."""
        cuts = [(word[:at], word[at:]) for at in range(1, len(word))] if 3 < len(word) <= LONGEST_WORD and " " not in word else []
        alphabet = "abcdefghijklmnopqrstuvwxyz"
        others = {left + right[1:] for left, right in cuts} | {left + right[1] + right[0] + right[2:] for left, right in cuts if len(right) > 1}
        others |= {left + letter + rest for left, right in cuts for letter in alphabet for rest in (right, right[1:])}
        return {at for key in {sound(other) for other in others} for at in self._where.get(key, ())}

    def spelt_short(self, word: str) -> set[int]:
        """The judgments whose names may have lost a letter or two of this word at their end."""
        return {at for size in (1, 2) if len(word) > size + 1 and word[:-size] not in self.written for at in self.having(word[:-size])}


@dataclass(slots=True)
class _Seen:
    """A held judgment beside what was asked for."""
    at: int
    #: Each party that was given, the held one that it was laid beside, and how far that bears it out.
    given: tuple[Party, ...]
    held: list[Party]
    parties: list[Compared]
    #: What does not fit, and what the library cannot tell, in words for the advocate.
    against: list[str]
    unknown: list[str]
    cited: bool

    @property
    def exact(self) -> bool:
        """Whether it has the very names that were given, both of them."""
        return len(self.parties) > 1 and not any(seen.further or seen.initials or seen.unseen for seen in self.parties)

    @property
    def lesser(self) -> bool:
        """Whether the very name that was given would be nearer: this one has more words, or lacks an initial."""
        return any(seen.further or any(len(given.words[place]) == 1 for place in seen.unseen) for given, seen in zip(self.given, self.parties, strict=False))


class _Question:
    """What was asked for, beside the judgments that the library holds."""

    def __init__(self, names: Names, asked: Asked):
        self._names, self._asked = names, asked
        self._hits = [names.hits(given, asked.letters) for given in asked.parties]
        #: How much each word tells by which a judgment is looked for: the more, the rarer it is.
        self._tell = [{place: log(1 + len(names.held) / (1 + len(places))) for place, places in hits.items()} for hits in self._hits]
        self._counted: dict[tuple[int, frozenset[tuple[int, str]]], set[int]] = {}

    def answer(self, alike: list[int]) -> Found:
        """`alike` are the judgments whose names have the very letters that were given. They fit, however a name is read into its parties."""
        asked = self._asked
        if not asked.parties and not asked.citations:
            return Found(about=("Neither a party nor a citation was given, so no judgment was looked for.",))
        places, every = self._nearest()
        seen = [self._see(at) for at in places]
        fits = sorted(((one, sure) for one in seen if (sure := self._fits(one)) is not None), key=lambda fit: (
            fit[0].at not in alike, fit[0].lesser, not fit[1], sum(len(one.otherwise) for one in fit[0].parties),
            sum(one.further for one in fit[0].parties), sum(one.initials for one in fit[0].parties), fit[0].at))
        closest = [one for one, _ in fits]
        alike = [at for at in alike if all(one.at != at for one in closest)]
        if every and not alike and fits and fits[0][1] and (len(fits) == 1 or closest[0].exact and all(one.lesser for one in closest[1:])):
            return self._opened(closest[0], closest[1:])
        if len(alike) + len(fits) > 1 or fits and not every:
            return self.several([*alike, *(one.at for one in closest)], every)
        return Found(self._names.held[alike[0]].case) if alike else self._none(seen, closest, every)

    # ------------------------------------------------------------------------------------------------------- which judgments to compare ---

    def _nearest(self) -> tuple[list[int], bool]:
        """The judgments to compare with what was given: those whose names have every word of it, of the year that was given and the shortest first,
        and those that have the most of the rest; and whether that is every one that could fit. One party counts as much as the other."""
        found: list[tuple[set[int], set[int], float]] = []
        for given, hits, tell in zip(self._asked.parties, self._hits, self._tell, strict=True):
            for place, exact in hits.items():
                near = self._names.spelt_short(given.words[place]) | self._names.spelt_nearly(given.words[place])
                found.append((exact, near - exact, tell[place] / sum(tell.values())))
        found.sort(key=lambda one: len(one[0]) + len(one[1]))
        scores: dict[int, float] = {}
        had: dict[int, int] = {}
        for number, (exact, near, weight) in enumerate(found):
            for places, share in ((exact, weight), (near, 0.7 * weight)):
                for at in places if not number or len(places) <= COMMON else places & scores.keys():
                    scores[at] = scores.get(at, 0.0) + share
                    had[at] = had.get(at, 0) + 1
        whole = {at for at, count in had.items() if count == len(found)}
        able = {at for at in whole if not self._other_years(at)}
        most = nlargest(NEAREST, scores.keys() - whole, key=lambda at: (scores[at], -self._length(at), -at))
        cited = {at for one in self._asked.citations for at in self._names.reported(one)}
        return sorted({*nsmallest(COMPARED, whole, key=lambda at: (at not in able, self._length(at), at)), *most, *cited}), len(able) <= COMPARED

    def _length(self, at: int) -> int:
        return sum(len(one.words) for one in self._names.parties[at])

    def _other_years(self, at: int) -> set[int]:
        """The years that were given and are not the judgment's, nor those of its reports."""
        return self._asked.years - {self._names.held[at].year, *(key[1] for key in self._names.cited[at])}

    # ------------------------------------------------------------------------------------------------- one judgment beside the question ---

    def _see(self, at: int) -> _Seen:
        asked, held, mine, cited = self._asked, self._names.held[at], self._names.courts[at], self._names.cited[at]
        its = asked.court and court(asked.court_said, held.year)
        against: list[str] = []
        unknown = list(asked.unknown)
        both = self._names.parties[at]
        sides = [(self._compare(given, one, at), one) for given, one in zip(asked.parties, both, strict=False)]
        if len(sides) == 1 or any(one.amiss[0] for one, _ in sides):
            turned = [(self._compare(given, one, at), one) for given, one in zip(asked.parties, both[::-1], strict=False)]
            if len(sides) == 1:
                sides = min(sides, turned, key=lambda one: one[0][0].amiss)
            elif sum(not one.amiss[0] for one, _ in turned) > sum(not one.amiss[0] for one, _ in sides):
                sides = turned
                against.append("its parties stand the other way round")
        if years := self._other_years(at):
            against.append(f"it is of {held.year}, not {min(years)}")
        if not may_be(mine, its):
            against.append(f"it is from the {held.court}, not the {asked.court_said}")
        elif asked.court and not mine:
            unknown.append(asked.court_said)
        found = False
        for one in asked.citations:
            key = self._names.key(one, at)
            if key in cited:
                found = True
            elif others := self._names.reported(one):
                against.append(f"{one.said} is the citation of {self._names.title(others[0])}")
            elif there := [text for (series, *_), (text, _) in cited.items() if series == key[0]]:
                against.append(f"its citation there is {there[0]}, not {one.said}")
            elif one.year not in (held.year, held.year + 1) or not may_be(mine, court_reported(one.series, held.year)):
                against.append(f"it is of the {held.court}, {held.year}, and cannot be {one.said}")
            else:
                unknown.append(one.said)
        return _Seen(at, asked.parties, [one for _, one in sides], [one for one, _ in sides], against, unknown, found)

    def _compare(self, given: Party, held: Party, at: int) -> Compared:
        """A party beside a held one. In a High Court "State" alone is that court's State; elsewhere it does not say which."""
        found = compare(given, held, self._asked.letters)
        if held.words[:1] == (STATE,) and given.words[0].startswith(f"{STATE} "):
            where = self._names.courts[at]
            if where == court(f"High Court of {given.words[0].removeprefix(STATE)}", self._names.held[at].year):
                return found
            (found.unseen if where in ("", SUPREME) else found.lacks).add(0)
        return found

    def _fits(self, one: _Seen) -> bool | None:
        """Whether a judgment fits what was given: surely, or as far as can be seen, which may be an accident. None, if something does not fit."""
        if one.against or any(side.lacks or side.another for side in one.parties):
            return None
        spelt = [self._spelt(one, side) for side in range(len(one.parties))]
        if None in spelt:
            return None
        return one.cited or all(spelt) and not any(side.unseen or side.further for side in one.parties) or self._luck(one) <= LUCK

    def _spelt(self, one: _Seen, side: int) -> bool | None:
        """Whether a party's name is spelt as the library spells it, or what was given is plainly a slip. False, if the rest has to lead to this
        judgment: the odd spelling may be the library's, or both are in use, as Misra and Mishra are. None, if it is another name."""
        given, seen = one.given[side], one.parties[side]
        written = self._names.written
        sure = all(written[given.words[place]] * SCARCE <= written[word] for place, word in _written_otherwise(given, one.held[side]))
        for place, word in seen.otherwise.items():
            if lost(given.words[place], word, one.held[side].last) and word not in written:
                sure = False
                continue
            kind = one_letter(given.words[place], word)
            here, there = self._names.others(word, one.at), self._names.others(given.words[place], one.at)
            if len(seen.otherwise) > 1 or kind not in ("slip", "vowel") or min(here, there) * SCARCE > max(here, there):
                return None
            if kind == "vowel" and not one.cited and not self._named(one):
                return None
            sure = sure and kind == "slip" and here >= there
        return sure

    @staticmethod
    def _named(one: _Seen) -> bool:
        """Whether a name that was given is borne out as it is spelt: not only what says of which kind a body is, or a State."""
        return any(_tells(given, place) and not given.public and word not in BODIES and place not in {*seen.otherwise, *seen.unseen}
                   for given, seen in zip(one.given, one.parties, strict=True) for place, word in enumerate(given.words))

    def _luck(self, one: _Seen) -> float:
        """How many held judgments would bear out as much as this one does by accident, if the one that was meant were not held. A word that the
        library spells oddly counts for nothing, and one that was given oddly counts as the library spells it."""
        luck, held = 1.0, len(self._names.held)
        for side, (given, seen) in enumerate(zip(one.given, one.parties, strict=True)):
            borne = {place: given.words[place] for place in self._hits[side] if place not in seen.unseen and place not in seen.otherwise}
            borne |= {place: word for place, word in seen.otherwise.items() if self._names.others(word, one.at) >= self._names.others(given.words[place], one.at)
                      and one_letter(given.words[place], word)}
            luck *= len(self._bearing(side, borne) - {one.at}) / (held if side else 1)
        # A judgment is reported in its own year or the next.
        years = [self._names.years[year] for year in self._asked.years] + [
            self._names.years[cited.year] + self._names.years[cited.year - 1] for cited in self._asked.citations]
        return luck * min([held, *years]) / held

    def _bearing(self, side: int, words: dict[int, str]) -> set[int]:
        """The judgments whose names have all of these words of a party."""
        if (key := (side, frozenset(words.items()))) not in self._counted:
            given = self._asked.parties[side]
            each = sorted((self._hits[side][place] if word == given.words[place] else self._names.having(word) for place, word in words.items()), key=len)
            self._counted[key] = set.intersection(*each) if each else set(range(len(self._names.held)))
        return self._counted[key]

    # -------------------------------------------------------------------------------------------------------------- what is said of it ---

    def _opened(self, one: _Seen, others: list[_Seen]) -> Found:
        about = []
        for given, seen, held in zip(one.given, one.parties, one.held, strict=True):
            about += [f'The library writes "{there}" where "{word}" was given.' for there, word in _otherwise(given, seen, held)]
            if unchecked := given.as_said(seen.unseen | seen.described):
                about.append(f'The library names this party "{held.said}", so "{unchecked}" was not checked.')
        if one.unknown:
            about.append(f"The library has nothing to check this against, so it was not checked: {'; '.join(one.unknown)}.")
        its = [self._names.cited[one.at].get(self._names.key(cited, one.at)) for cited in self._asked.citations]
        about += [f"The library has not confirmed that {there[0]} is this judgment's citation." for there in its if there and not there[1]]
        if others:
            about.append(f"Other held judgments may fit too: {'; '.join(self._names.title(other.at) for other in others[:EXPLAINED])}.")
        elif len(one.given) == 1 or any(seen.further or seen.initials or seen.unseen for seen in one.parties):
            about.append("This is the only held judgment that fits what was given.")
        return Found(self._names.held[one.at].case, about=tuple(about))

    def several(self, places: list[int], every: bool = True) -> Found:
        shown = f" The {OFFERED} closest are given." if len(places) > OFFERED else ""
        fit = f"{len(places)} held judgments fit" if len(places) > 1 else "1 held judgment fits"
        return Found(near=tuple(map(self._names.title, places[:OFFERED])), about=(
            f"{'' if every else 'At least '}{fit} what was given, so none was opened.{shown}",))

    def _none(self, seen: list[_Seen], fits: list[_Seen], every: bool) -> Found:
        """`fits` are those that fit as far as can be seen, and `every` is whether all that could fit were compared."""
        # A State or the Union tells nothing by itself, and nor does what describes it.
        weights = [[0 if given.public else tell.get(place, 0.5) for place in range(len(given.words))]
                   for given, tell in zip(self._asked.parties, self._tell, strict=True)]
        shares = {one.at: self._share(one, weights) for one in seen}
        first = {one.at for one in seen if one.cited or one in fits}
        near = sorted((one for one in seen if one.at in first or shares[one.at] >= 0.5),
                      key=lambda one: (one.at not in first, -shares[one.at], len(one.against), one.at))
        if len(near) > OFFERED:
            # More come equally near than can be offered: what they share with the question tells nothing.
            least = shares[near[OFFERED].at]
            near = [one for one in near if one.at in first or shares[one.at] > least][:OFFERED]
        if not every:
            about = [f"More than {COMPARED} held judgments have every word that was given. Not all were compared, and none was opened."]
        elif near:
            about = ["No held judgment is sure to fit all that was given, so none was opened."]
        else:
            about = [f"The library holds no judgment {'that fits what was given' if self._asked.parties else 'with that citation'}."]
        about += [f"{self._names.title(one.at)}: {'; '.join(self._amiss(one))}." for one in near[:EXPLAINED]]
        return Found(near=tuple(self._names.title(one.at) for one in near), about=tuple(about))

    @staticmethod
    def _share(one: _Seen, weights: list[list[float]]) -> float:
        """How much of what was given the judgment's name bears out."""
        borne = sum(weight * (0.7 if place in seen.otherwise else 1) for weighed, seen in zip(weights, one.parties, strict=True)
                    for place, weight in enumerate(weighed) if place not in seen.lacks | seen.unseen)
        return borne / whole if (whole := sum(map(sum, weights))) else 1.0

    def _amiss(self, one: _Seen) -> list[str]:
        said = []
        for given, seen, held in zip(one.given, one.parties, one.held, strict=True):
            if seen.lacks or seen.another:
                said.append(f'"{given.said}" is not one of its parties')
                continue
            said += [f'it has "{there}" where "{word}" was given' for there, word in _otherwise(given, seen, held)]
            if seen.unseen:
                said.append(f'the library has too little of its party\'s name to check "{given.as_said(seen.unseen)}"')
            elif seen.further:
                said.append(f'"{given.said}" is only part of its party\'s name')
        return [*said, *one.against]
