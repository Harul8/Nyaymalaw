"""An Act and its provision, found by the names they go by (docs/03_design/part-10-authority-sources.md, H20; FR-12).

An Act opens by its title, by a short name in common use such as IPC, or by a part of its title, where only one held Act fits what was given. The
library does not hold every Act, so the one that comes near may not be the one that was meant. That is why:

1. An Act of another year does not fit, nor does another State's; and an Act that amends another, or applies it elsewhere, is not opened for the
   other.
2. A part of a title is enough only if what was left out tells little: what the title has in brackets, or "Indian". Prisons Act may be an Act of
   its own, and is not opened as the Prisons Development Board Act.
3. A small misspelling is put right only where the whole name is then a title or a short name.
4. What fits several Acts opens none of them. They are offered, the closest first.

Taken from the archive (DR-019): `Archived/nm/shared/citation_contracts.py`, matching an Act's name and a provision.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from functools import cached_property, lru_cache

from nm.authority_sources.parties import one_letter, sound
from nm.authority_sources.short_names import SHORT_NAMES

#: How many near names are offered, and of how many of them it is said what does not fit. No name is longer than this.
NEAR, EXPLAINED, LONGEST = 10, 3, 1_000
#: Two titles of one year that begin with so many of the same letters are one Act's.
LONG = 90
#: A changed consonant is a slip in a word that is longer than this. In a shorter one it may make another word: Policy is not Police.
SURE = 6

# ------------------------------------------------------------------------------------------------------------ the words of a title ---

#: Hyderabad's older Acts have the years of its own calendar: "1348 F."
_YEAR = r"(?:1[0-36-9]|20)\d\d"
_FASLI = re.compile(rf"\b({_YEAR})\s*f(?:asli)?\b\.?")
_YEAR_LAST = re.compile(rf"[\s,(\[]*\b{_YEAR}\b\W*$")
#: An Act by its number: "(45 of 1860)", "Act No. XLV of 1860".
_NUMBERED = re.compile(rf"(?:[\[(]\s*(?:(?:central|telangana|andhra\s+pradesh|a\.?\s?p\.?|t\.?\s?s\.?)\s+)?act\s+(?:no\.?\s*)?|[\[(]\s*|\bact\s+no\.?\s*|\bno\.?\s*|\b)"
                       rf"((?:\d+|[ivxlc]+)\s+of\s+({_YEAR}))\b\s*[\])]?", re.I)
_BRACKETS = re.compile(r"[\[(][^()\[\]]*[)\]]")
_AREA = re.compile(r"\(\s*(?:telangana\s+area|t\.?\s?a\.?)\s*\)")
#: Many of Telangana's Acts are held under a title that still says Andhra Pradesh (reuse.md, section 6). Either name is read as this one word. But
#: an Act of a later year than the one in which the two parted is only the one's or the other's.
_STATE, STATE = re.compile(r"\bandhra\s+pradesh\b|\btelangana\b|\b(?:a\.?\s?p|t\.?\s?[sg])\b\.?"), "andhrapradesh"
PARTED = "2014"
_ONE_SPELLING = ((re.compile(r"\bco[- ]operative"), "cooperative"), (re.compile(r"(?<=\w)iz(?=ation|e|ing)"), "is"), (re.compile(r"\bwakf"), "waqf"),
                 (re.compile(r"\bmisc\b"), "miscellaneous"))
#: Words that people leave out of a title, or change; and with these, words that tell no Act from one that is called the same without them.
_SMALL = frozenset("and by for in of on or to with".split())
_LEFT_OUT = _SMALL | frozenset("act india indian other prevention prohibition protection".split()) | {STATE}
#: What an Act may be called instead; and what is made under an Act.
_ACTS = frozenset("adhiniyam code ordinance sanhita".split())
_RULES = frozenset("order regulation rule scheme".split())
#: Words that tell no Act from another.
_COMMON = _SMALL | _ACTS | _RULES | frozenset(f"act central general india indian law new provision special {STATE} state union".split())
#: Words of an Act that only changes another, or applies it elsewhere; and of one that is the second of its name: "Finance (No. 2) Act".
_CHANGES = frozenset("amending amendment application continuance enforcement extending extension inapplicability modification repeal repealing "
                     "supplementary temporary validating validation".split())
_COUNTED = frozenset("no second third fourth fifth".split())


@dataclass(frozen=True)
class Title:
    """An Act's title, or a name that someone gives an Act, with what is only spelling taken away."""
    #: In the singular.
    words: tuple[str, ...]
    #: Its year, if it gives one; or both that it may be of, if it gives only the Act's number: the Code of 1973 is Act 2 of 1974.
    years: tuple[str, ...]
    #: Which of the two States it names, if it names one, by its first letter.
    state: str
    number: str
    #: The letters as they were given, without the year. A short name is looked for by these, before anything is read into them.
    bare: str
    #: The words that it is known by, in their order: those that are not in brackets. But sets of rules made under one Act are told apart by that.
    main: tuple[str, ...]

    @cached_property
    def letters(self) -> str:
        """Without the small words."""
        return "".join(word for word in self.words if word not in _SMALL)

    @cached_property
    def key(self) -> str:
        """Its letters without a last "Act", which makes no difference to three letters or more: NDPS, but NI Act. An Act for the regulation of
        something is not the regulations made under it."""
        return self.letters if self.words[-2:-1] and self.words[-2] in _RULES else _without_act(self.letters)

    def has(self, word: str) -> bool:
        """A Code is an Act as well, and the last words of the longest titles are cut off."""
        return word in self.words or word == "act" and _RULES.isdisjoint(self.words[-1:])


def _without_act(letters: str) -> str:
    return letters[:-3] if len(letters) > 5 and letters.endswith("act") else letters


def _singular(word: str) -> str:
    """Easement Act and Easements Act are one name."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    return word[:-1] if len(word) > 3 and word[-1] == "s" and word[-2] != "s" else word


@lru_cache(maxsize=1 << 13)
def _read(said: str) -> Title:
    numbered = _NUMBERED.search(said)
    text = _FASLI.sub(r"\1", _NUMBERED.sub(" ", said).casefold().replace("&", " and ").replace("'", "").replace("’", ""))
    years: tuple[str, ...] = ()
    if dated := [*re.finditer(rf"(?<!\d){_YEAR}\b", text)]:
        text, years = f"{text[:dated[-1].start()]} {text[dated[-1].end():]}", (dated[-1][0],)
    elif numbered:
        years = numbered[2], str(int(numbered[2]) - 1)
    bare = "".join(word for word in re.findall(r"[a-z0-9]+", text) if word != "the" and word not in _SMALL)
    state = _STATE.search(text)
    text = _STATE.sub(f" {STATE} ", _AREA.sub(" ", text))
    for form, spelling in _ONE_SPELLING:
        text = form.sub(spelling, text)
    words, main = (tuple(_singular(word) for word in re.findall(r"[a-z0-9]+", one) if word != "the") for one in (text, _BRACKETS.sub(" ", text)))
    main, whole = (tuple(word for word in one if word not in _LEFT_OUT) for one in (main, words))
    return Title(words, years, state[0][0] if state else "", numbered[1] if numbered else "", bare, whole if words and words[-1] in _RULES else main or whole)


def _typed(said: str, word: str) -> str:
    """One of the words that were read, as it was typed."""
    if word == STATE and (state := _STATE.search(said.casefold())):
        return said[state.start():state.end()]
    return next((one for one in re.findall(r"\w+", said.replace("'", "").replace("’", "")) if word in _read(one).words), word)


def _spoken(said: str) -> list[str]:
    return re.findall(r"\w+", said.casefold().replace("&", " and "))


# -------------------------------------------------------------------------------------------------------------------- short names ---

#: What may stand before the short name of a State's Act, by the State's first letter: "A.P. PD Act", "TSGST Act".
_BEFORE = {"a": (STATE, "ap"), "t": (STATE, "telangana", "ts", "tg")}


@lru_cache(maxsize=1)
def _short_names() -> dict[str, list[tuple[Title, ...]]]:
    """By the letters of each short name, and of each full one, the Acts that it stands for: of each, the titles that it may be held under. NIA may
    be the Negotiable Instruments Act, or the National Investigation Agency's; "NIA Act" is only the latter. So each is here with its "Act" and
    without."""
    found: dict[str, list[tuple[Title, ...]]] = {}
    for titles, names in SHORT_NAMES:
        row = tuple(map(_read, titles.split(" | ")))
        keys = [key for one in (*map(_read, names.split("; ")), *row) for key in (one.bare, _without_act(one.bare), one.letters, one.key)]
        if row[0].state:
            keys += [before + key for before in _BEFORE[row[0].state] + (() if row[0].years > (PARTED,) else ("ap", "ts", "tg")) for key in keys]
        for key in dict.fromkeys(keys):
            found.setdefault(key, []).append(row)
    return found


def _called(name: Title) -> list[tuple[Title, ...]]:
    """The Acts that a name stands for as a short name. No rule for reading titles comes between: "N.D.P.S." is no plural, and "U.A.P. Act" has
    nothing of Andhra Pradesh."""
    listed = _short_names()
    return next((listed[key] for key in (name.bare, name.letters, name.key) if key in listed), [])


@lru_cache(maxsize=1)
def _in_full() -> dict[Title, str]:
    """The first title of each Act in the table, as it is written there."""
    return {_read(title): title for title in (titles.split(" | ")[0] for titles, _ in SHORT_NAMES)}


@lru_cache(maxsize=1)
def _their_words() -> dict[str, str]:
    """The longer words of the short names, such as SARFAESI, each with how it is written."""
    return {_read(word).words[0]: word for _, names in SHORT_NAMES for word in re.findall(r"[A-Za-z]{5,}", names)}


def _is(title: Title, meant: Title) -> bool:
    """Whether a held title is one that a short name stands for. The library cuts the longest short, before their year, and some have grown since."""
    if title.key == meant.key:
        return title.years == meant.years and (title.state == meant.state or title.years <= (PARTED,))
    short, long = sorted((title.key, meant.key), key=len)
    return len(short) > LONG and long.startswith(short) and title.years in ((), meant.years)


# ----------------------------------------------------------------------------------------------------------------- finding an Act ---

@dataclass(frozen=True)
class Named:
    """The held Act that a name leads to, if only one fits; or those that are offered, because they fit or come near. And what there is to say about
    it, in words for the advocate."""
    act: str | None = None
    near: tuple[str, ...] = ()
    about: tuple[str, ...] = ()
    #: Every Act that fits.
    fits: tuple[str, ...] = ()


_ONE_OF = re.compile(r",?\s*number (\d+) of \d+ with this title\W*$", re.I)
#: Another name beside the first, in brackets at the end: "Indian Penal Code (IPC), 1860", "IPC (Indian Penal Code, 1860)".
_BESIDE = re.compile(rf"(?P<name>.*\S)\s*\((?P<beside>[^()]*)\)(?P<year>\W*(?:{_YEAR})?)\W*", re.S)


def find_act(name: str, held: Mapping[str, str]) -> tuple[str | None, list[str]]:
    """The held Act of this name, by the library's own name for it; or none, and the near ones. `held` gives each Act's title. A name with a
    year that is not held reads nothing, rather than another year's Act."""
    found = act_named(name, held)
    return found.act, list(found.near)


def titles_of(acts: Iterable[str], held: Mapping[str, str]) -> list[str]:
    """The Acts' titles, as each opens by. Where several are held under one title, each has its number."""
    shown = []
    for act in acts:
        alike = [one for one, title in held.items() if title == held[act]]
        shown.append(held[act] if len(alike) == 1 else f"{held[act]}, number {alike.index(act) + 1} of {len(alike)} with this title")
    return shown


def act_named(name: str, held: Mapping[str, str]) -> Named:
    if len(name) > LONGEST:
        return Named(about=(NONE,))
    if numbered := _ONE_OF.search(name):
        alike = [act for act, title in held.items() if title.casefold() == name[:numbered.start()].strip().casefold()]
        if 0 < int(numbered[1]) <= len(alike):
            return Named(act := alike[int(numbered[1]) - 1], fits=(act,))
    found = _Question(name, held).answer()
    if found.act or not (two := _BESIDE.fullmatch(name)) or not _CHANGES.isdisjoint(_read(two["beside"]).words):
        return found
    one, other = act_named(two["name"] + two["year"], held), act_named(two["beside"], held)
    if not other.act and not other.near:
        return replace(one, about=(*one.about, _unchecked(two["beside"]))) if one.act else found
    if not one.act and not one.near:
        return Named(near=other.near or other.fits, about=(NOT_SURE,))
    return agreed(two["name"], one, two["beside"], other)


def agreed(name: str, one: Named, beside: str, other: Named) -> Named:
    """What an Act that is named twice leads to: both names have to lead there."""
    both = tuple(act for act in one.fits if act in other.fits)
    if len(both) == 1:
        return one if one.act else other if other.act else Named(both[0], about=(ONLY,), fits=both)
    if both:
        return Named(near=both[:NEAR], about=(_several(len(both)),), fits=both)
    near = dict.fromkeys(act for act in (one.act, other.act, *one.near, *other.near) if act)
    return Named(near=tuple(near)[:NEAR], about=(f'"{name}" and "{beside}" are not the same Act, so none was opened.',))


NONE = "The library holds no Act that fits what was given."
NOT_SURE = "No held Act is sure to fit all that was given, so none was opened."
ONLY = "This is the only held Act that fits what was given."
PART = "What was given is only part of this Act's title. No other held Act fits it."


def _several(many: int) -> str:
    return f"{many} held Acts fit what was given, so none was opened." + (f" The {NEAR} closest are given." if many > NEAR else "")


def _unchecked(what: str) -> str:
    return f"The library has nothing to check this against, so it was not checked: {what}."


class _Question:
    """A name that was given for an Act, beside the titles that the library holds."""

    def __init__(self, name: str, held: Mapping[str, str]):
        self._name, self._held, self._asked = name, held, _read(name)
        self._titles = {act: _read(title) for act, title in held.items()}
        #: What was misspelt, each with the word it was read as; and whether one of them may be another word.
        self._slips: dict[str, str] = {}
        self._doubtful = False
        #: The Acts that have the whole name, and those that have it but for the State's name.
        self._whole: list[str] = []
        self._but_for_the_state: list[str] = []

    def answer(self) -> Named:
        self._look()
        if not self._whole + self._but_for_the_state and not self._meant and (slips := self._misspelt()):
            self._slips, self._asked = slips, replace(self._asked, words=tuple(slips.get(word, word) for word in self._asked.words))
            self._look()
        named = self._whole + self._but_for_the_state
        having = [act for act in self._lacking(0) if act not in named]
        parts = [act for act in having if self._suits(act) and (self._titles[act].years or not self._asked.years)]
        rivals = [act for act in parts if not self._is_another(act)]
        stateless = [act for act in self._but_for_the_state if self._suits(act)]
        if whole := [act for act in self._whole if self._suits(act)]:
            # Where only a short name leads there, so may its words: "Public Premises Act" is Parliament's, and Telangana's.
            short = not any(self._titles[act].key == self._asked.key for act in whole)
            return self._one_or_several(whole + stateless + [act for act in rivals if short and self._in_brief(act)])
        if not self._stands_for():  # or else the Act that the short name stands for is not held
            if stateless:
                return self._one_or_several(stateless + [act for act in rivals if self._mostly(act)])
            if not named and (any(map(self._near, rivals)) if len(rivals) > 1 else any(map(self._in_brief, rivals))):
                return self._one_or_several(rivals)
        return self._none(named + [*filter(self._near, parts)] or [*filter(self._near, having)] or self._all_but_one())

    # ------------------------------------------------------------------------------------------------------- which Acts to look at ---

    @property
    def _meant(self) -> list[tuple[Title, ...]]:
        return _called(self._asked)

    def _look(self) -> None:
        asked, meant = self._asked, [title for row in self._meant for title in row]
        keys = {asked.key} if asked.key else set()
        if asked.years and asked.words[:1] == ("indian",):
            keys.add(asked.key.removeprefix("indian"))  # "Indian Companies Act, 1956"
        self._whole = [act for act, title in self._titles.items() if title.key in keys or any(_is(title, one) for one in meant)]
        self._but_for_the_state = [act for act, title in self._titles.items() if keys and title.key == STATE + asked.key]

    def _misspelt(self) -> dict[str, str]:
        """Each longer word that no title and no short name has, where one letter would make it one word of theirs, and only one: with that word.
        Its first letter is taken as it is: Farms is not Arms."""
        known = {word for title in self._titles.values() for word in title.words} | _their_words().keys()
        found = {}
        for word in self._asked.words:
            if len(word) > 3 and word not in known:
                near = {one: one_letter(word, one) for one in known if one[0] == word[0] and (one_letter(word, one) or sound(word) == sound(one))}
                if len(near) == 1:
                    found[word], = near
                    sure = len(word) > (SURE if near[found[word]] == "names" else 4)
                    self._doubtful |= not sure and sound(word) != sound(found[word])
        return found

    def _lacking(self, many: int) -> list[str]:
        """The Acts whose titles have all the words that were given but so many. The rules made under an Act are not the Act."""
        needed = [word for word in self._asked.words if word not in _SMALL]
        rules = needed[-1] if needed and needed[-1] in _RULES else ""
        return [act for act, title in self._titles.items() if needed and sum(not title.has(word) for word in needed) == many
                and (many or not rules or rules == title.words[-1])]

    def _all_but_one(self) -> list[str]:
        """The Acts that have all the words but one, if that one tells nothing or two that tell are left: of the year that was given, if any are."""
        near = [act for act in self._lacking(1) if len({*self._titles[act].words}.intersection(self._asked.words) - _COMMON - _LEFT_OUT) > 1
                or self._near(act) and any(word in _COMMON and not self._titles[act].has(word) for word in self._asked.words)]
        return [act for act in near if self._asked.years and self._of_its_year(act)] or near

    # ----------------------------------------------------------------------------------------------------- how much of a title it is ---

    def _left_out(self, act: str) -> int:
        """How many of the words that an Act is known by were not given."""
        return len({*self._titles[act].main}.difference(self._asked.words))

    def _mostly(self, act: str) -> bool:
        return 2 * self._left_out(act) <= len({*self._titles[act].main})

    def _near(self, act: str) -> bool:
        """Whether enough of a title was given for the Act to be offered: half of the words that it is known by, the first, or two with its State."""
        its = self._titles[act]
        given = len({*its.main}.intersection(self._asked.words))
        return self._mostly(act) or given > 0 and (its.main[0] in self._asked.words or given + bool(its.state and self._asked.state) > 1)

    def _in_brief(self, act: str) -> bool:
        """Whether what was given may be a title in brief: its words in their order, but for what tells little. Whoever gives what is in the brackets
        gives the whole title."""
        words = iter(self._titles[act].words)
        in_order = all(word in words for word in self._asked.words if word not in _SMALL | {"act", STATE})
        return in_order and not self._left_out(act) and "(" not in self._name and not self._slips and not _COMMON.issuperset(self._asked.words)

    def _is_another(self, act: str) -> bool:
        """Whether its title says that it changes another Act, or is the second of its name, and the name that was given does not."""
        its, asked = {*self._titles[act].words}, self._asked.words
        return bool(its & _CHANGES) and _CHANGES.isdisjoint(asked) or not (its & _COUNTED).issubset(asked)

    def _suits(self, act: str) -> bool:
        """Whether an Act is of the year and of the State that were given, as far as its title says."""
        return self._of_its_year(act) and self._of_its_state(act)

    def _of_its_year(self, act: str) -> bool:
        years = self._titles[act].years
        return not self._asked.years or not years or years[0] in self._asked.years

    def _of_its_state(self, act: str) -> bool:
        its = self._titles[act]
        return its.state in ("", self._asked.state) or not self._asked.state or its.years <= (PARTED,)

    def _stands_for(self) -> list[str]:
        """The Acts that a short name stands for, of the year that was given."""
        return [_in_full()[row[0]] for row in self._meant if not self._asked.years or row[0].years[0] in self._asked.years]

    # ----------------------------------------------------------------------------------------------------------- what is said of them ---

    def _one_or_several(self, fits: list[str]) -> Named:
        others: list[str] = []
        if len(fits) > 1 and self._one_act(fits):
            fits, others = (kept := self._of_these_words(fits)), [act for act in fits if act not in kept]
        if len(fits) > 1:
            return Named(near=self._closest(fits), about=(_several(len(fits)), *self._number()), fits=tuple(fits))
        act = fits[0]
        if self._doubtful:
            return self._none(fits)
        about = [f'"{_typed(self._name, word)}" was read as "{self._written(right, act)}".' for word, right in self._slips.items()]
        about += self._number() or [_unchecked(year) for year in self._asked.years if not self._titles[act].years]
        if others:
            about.append(f"Other held Acts may fit too: {'; '.join(titles_of(others, self._held))}.")
        elif act not in self._whole:
            about.append(ONLY if act in self._but_for_the_state else PART)
        return Named(act, about=tuple(about), fits=(act,))

    def _written(self, word: str, act: str) -> str:
        """A word as it is written in the title of an Act, or else in another title or a short name."""
        title = next((title for title in (self._held[act], *self._held.values()) if word in _read(title).words), None)
        return _typed(title, word) if title else _their_words().get(word, word)

    def _one_act(self, fits: list[str]) -> bool:
        """Whether these are one Act that the library holds more than once: under both States' names, or under its old name and its new one."""
        titles = [self._titles[act] for act in fits]
        return len({(title.key, title.years) for title in titles}) == 1 or any(all(any(_is(title, one) for one in row) for title in titles) for row in self._meant)

    def _of_these_words(self, fits: list[str]) -> list[str]:
        """Those that are held under the very words that were given: the State's name, if it was given in full, and then the rest."""
        state, given = _STATE.search(self._name.casefold()), _spoken(self._name)
        loosely = [[word for word in _spoken(said) if word != "the" and not re.fullmatch(rf"{_YEAR}f?|f(?:asli)?", word)] for said in (
            self._name, *(self._held[act] for act in fits))]
        alike = {act for act, words in zip(fits, loosely[1:], strict=True) if words == loosely[0]}
        for those in ({act for act in fits if state and len(state[0]) > 5 and self._titles[act].state == self._asked.state}, alike,
                      {act for act in fits if _spoken(self._held[act]) == given}):
            fits = [act for act in fits if act in those] or fits
        return fits

    def _closest(self, acts: Iterable[str]) -> tuple[str, ...]:
        """Those whose titles have the least that was not given."""
        return tuple(sorted(acts, key=lambda act: (self._left_out(act), len(self._held[act])))[:NEAR])

    def _number(self) -> list[str]:
        return [_unchecked(self._asked.number)] if self._asked.number else []

    def _none(self, near: list[str]) -> Named:
        """No Act, but those that come near, if they are not too many to tell anything, and what does not fit."""
        shown = self._closest(near) if len(near) <= NEAR else ()
        about = [NOT_SURE if shown else NONE]
        if (meant := self._stands_for()) and not any(_read(title).key == self._asked.key for title in meant):
            about.append(f'"{self._name}" stands for {" or ".join(meant)}.')
        if not shown and not self._meant and sum(len(word) > 1 for word in self._asked.words if word not in _COMMON) < 2:
            about.append(f'If "{self._name}" is a short name, NM does not know it, and the Act may be held under its full title.')
        about += [f"{self._held[act]}: {amiss}." for act in shown[:EXPLAINED] if (amiss := self._amiss(act))]
        return Named(near=shown, about=(*about, *self._number()))

    def _amiss(self, act: str) -> str:
        its, title = self._titles[act], self._held[act]
        said = [f'it has "{_typed(title, right)}" where "{_typed(self._name, word)}" was given' for word, right in self._slips.items() if its.has(right)]
        if act not in self._whole + self._but_for_the_state:
            given = {right: word for word, right in self._slips.items()}
            lacks = [f'"{_typed(self._name, given.get(word, word))}"' for word in self._asked.words if word not in _SMALL and not its.has(word)]
            said += [f"{', '.join(lacks)} {'is' if len(lacks) == 1 else 'are'} not in its title"] if lacks else []
            changes = [word for word in its.words if word in _CHANGES] if self._is_another(act) else []
            if changes:
                said.append(f'its title has "{_typed(title, changes[0])}", which was not given')
            elif not lacks:
                said.append(f'"{_YEAR_LAST.sub("", self._name)}" is only part of its title')
        elif not self._of_its_state(act):
            said.append(f'"{_typed(self._name, STATE)}" is not in its title')
        return "; ".join(said if self._of_its_year(act) else [*said, f"it is of {its.years[0]}, not {self._asked.years[0]}"])


# ----------------------------------------------------------------------------------------------------------- a provision and its Act ---

#: A number that is no year: "420", "498-A", "16(1)(b)", "43 D"; but the "A" of "34 A & C Act" is the Act's.
_NO = (rf"(?!{_YEAR}\b)(?!\d+(?:st|nd|rd|th)\b)\d+(?:\s?-\s?[a-z]{{1,3}}\b|[a-z]{{1,4}}\b|\s(?-i:[A-Z])\b(?!\s?[.&]|\s(?-i:[A-Z])\b))?"
       r"(?:\s*\(\w{1,5}\))*(?:,?\s+part\s+(?:i+|\d)\b)?")
_NOS = rf"{_NO}(?:\s*(?:,|/|&|\band\b|\bor\b|\bto\b|\br\s?/\s?w\b|\bread\s+with\b)\s*{_NO})*"
_PLACE = (rf"(?:(?:order|o)(?![a-z])\.?\s*(?:[ivxlc]+|\d+)(?:\s?-?\s?[ab])?[\s,]+(?:rules?|r)(?![a-z])\.?\s*{_NOS}|(?:(?:u\s?/\s?)?ss?|sections?|secs?|articles?"
          rf"|arts?|rules?|r|regulations?|regs?|schedules?|sch|paragraphs?|paras?)(?![a-z])\.?\s*{_NOS})")
_ONLY_A_PLACE = re.compile(rf"\W*(?:under\s+)?(?:{_PLACE}|{_NOS})\W*", re.I)
_FIRST = re.compile(rf"(?:under\s+)?({_PLACE}|{_NOS})\s*,?\s*(?:(?:in|of|under)\b\s*)?(?=[a-z])(?!(?:in|of|under)\b)", re.I)
_LAST, _NUMBER_LAST = (re.compile(rf"(?<=[\w.)])[\s,:;(-]+({place})\)?\.?$", re.I) for place in (_PLACE, _NO))
#: What a name has that is an Act's, if it is not one of the short names; and what says only that there is one.
_OF_AN_ACT = _ACTS | _RULES | {"act", "constitution"}
_NO_ACT = _OF_AN_ACT - {"constitution"} | frozenset("above aforesaid said same such that this".split())


def apart(said: str) -> tuple[str, str] | None:
    """The provision and the Act, where both are named together: "section 420 IPC", "420 IPC", "Indian Penal Code, 1860, section 420"."""
    if len(said) > LONGEST:
        return None
    text = re.sub(r"(?<=\d)-?([A-Za-z]{3,})\b", lambda found: f" {found[1]}" if _called(_read(found[1])) else found[0], " ".join(said.split()))
    if _ONLY_A_PLACE.fullmatch(text):
        return None
    if found := _FIRST.match(text):
        place, name = found[1], text[found.end():]
    elif found := _LAST.search(text) or _NUMBER_LAST.search(text):
        place, name = found[1], text[:found.start()]
    else:
        return None
    words = _read(name).words
    if found.re is not _NUMBER_LAST and _NO_ACT.issuperset(words):
        return place, ""  # "section 5 of the said Act"
    return (place, name) if _called(_read(name)) or found.re is not _NUMBER_LAST and not _OF_AN_ACT.isdisjoint(words) else None


def act_and_place(name: str, held: Mapping[str, str]) -> tuple[Named, str]:
    """The Act that a name leads to, and the provision, if the name gives that too."""
    found = act_named(name, held)
    if found.act is None and (both := apart(name)):
        return act_named(both[1], held), both[0]
    return found, ""


_ORDER = re.compile(r"(?:order|o)\.? *([ivxlc]+|\d+)[ -]?([a-b]?)[ ,]+(?:rules?|r)\.? *(\d+)[ -]?([a-z]*)")
_UNIT = re.compile(r"(?:([a-z]+)[./]? *(?:s\.? *)?)?(\d+)[ -]?([a-z]{0,4})")
#: "Section 304, Part II" is read with the whole of its section too.
_PART = re.compile(r"(?<=[\w)]),?\s+part\s+(?:i+|\d)$", re.I)
_KINDS = {"s": "section", "ss": "section", "sec": "section", "sections": "section", "u": "section", "art": "article", "articles": "article",
          "r": "rule", "rules": "rule", "reg": "regulation", "sch": "schedule"}
_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


def _number(written: str) -> str:
    if written.isdecimal():
        return written
    values = [_ROMAN[letter] for letter in written]
    return str(sum(-one if one < after else one for one, after in zip(values, [*values[1:], 0], strict=True)))


def _provision(named: str) -> tuple[str, ...]:
    """What kind of provision it is, and its number. A sub-section or clause is read with the whole of its section."""
    text = " ".join(re.sub(r"\([^)]*\)", " ", named.casefold().replace("_", " ")).split())
    if order := _ORDER.fullmatch(text):
        return "order", _number(order[1]) + order[2], order[3] + order[4]
    if unit := _UNIT.fullmatch(text):
        kind = unit[1] or "section"
        return _KINDS.get(kind, kind), unit[2] + unit[3]
    return "", text


def find_provision(named: str, held: Iterable[str]) -> tuple[str | None, list[str]]:
    """The provision of this number, by the library's own name for it; or none, and the near ones."""
    asked, keys = _provision(named), {key: _provision(key) for key in held}
    if (whole := _provision(_PART.sub("", named)))[0] == "section":
        asked = whole
    same = [key for key, read in keys.items() if read == asked]
    if not same and asked[0] not in {read[0] for read in keys.values()}:
        # The Constitution's Articles and a set of rules are held by their numbers alone.
        same = [key for key, read in keys.items() if read == ("section", *asked[1:])]
    if len(same) == 1:
        return same[0], []
    return None, (same or [key for key, read in keys.items() if read[1].startswith(asked[1]) or read[-1] == asked[-1]])[:NEAR]


#: What a title's own words call its numbered parts. The rest are sections.
_CALLED = {"constitution": "Article", "rules": "rule", "regulations": "regulation", "scheme": "paragraph", "order": "paragraph"}


def provision_for_a_reader(key: str, title: str) -> str:
    if key[0].isdigit():
        return f"{next((called for word, called in _CALLED.items() if word in title.casefold().split()), 'section')} {key}"
    if key.startswith("Text"):
        return "its text" + key.removeprefix("Text").replace("_part_", ", part ")
    return key.replace("_Rule_", ", Rule ").replace("_part_", ", part ").replace("_", " ")
