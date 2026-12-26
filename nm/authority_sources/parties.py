"""The parties in a judgment's name, read however they are typed, and how far one that was given is borne out by one that the library holds (FR-12).

A party is a person or a body: a company, an office, a State. A person's names stand in any order, and initials stand for some of them. A body's
name is its words in their order from the beginning, so that Bank of India is not State Bank of India, and a company is not its workers' union.

Nothing here opens anything.
"""
from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import lru_cache

# ------------------------------------------------------------------------------------------------------------ the words of a name ---


def _each(table: dict[str, str]) -> dict[str, str]:
    """A table by each way of writing, from one by what they all stand for."""
    return {short: whole for whole, shorts in table.items() for short in shorts.split()}


SHORT = _each({
    "additional": "addl", "ahmed": "ahmad", "assistant": "asst", "association": "assn assocn", "brothers": "bros", "commissioner": "commr commnr",
    "company": "co", "corporation": "corpn corp", "department": "dept deptt", "deputy": "dy", "district": "dist distt", "government": "govt",
    "hussain": "husain hussein husein", "inspector": "insp", "limited": "ltd", "mohammad": "md mohd mohammed mohamed muhammad muhammed",
    "private": "pvt", "rahman": "rehman", "secretary": "secy", "shaik": "shaikh sheikh sheik", "special": "spl", "superintendent": "supdt",
    "university": "univ", "workman": "workmen"})
#: What a company is by law. A name is the same with it and without it.
FORMS = frozenset(("private", "limited", "llp", "inc", "plc"))
_NOISE = frozenset("the of and for to in at mr mrs ms smt sri shri sree shree kum km dr prof capt col late hon honble justice retd &".split())
#: Words that make another body of the one they are added to: its workers' union is not the company.
_ANOTHER = frozenset("association creditor employee federation pensioner samithi samiti sangh sangham shareholder society staff union worker workman".split())
#: Words of a company, an office or another body. All other names are taken for persons'.
BODIES = _ANOTHER | frozenset("""
    academy acquisition agency airline airport army assembly assistant assurance authority bank bar board brothers builder bureau cement central
    chairman chemical chief church club college collector commandant commercial commission commissioner committee company construction contractor
    controller cooperative corporation council court customs dairy department depot deputy developer development devasthanam director directorate
    district division drug electrical electricity electronic engineer engineering enterprise estate excise executive export factory fertilizer
    finance firm food forest foundation fund gas general government highway hospital hotel housing income india industry inspector institute
    institution insurance investment laboratory land limited magistrate management manager manufacturing market medical mill mine ministry motor
    municipal municipality office officer oil panchayat paper petroleum pharmaceutical plantation plastic police port power press private product
    project prosecutor provident public railway refinery regional registrar research revenue road roadway rubber sales school secretary service son
    spinning state station steel store sugar superintendent supply syndicate system tahsildar tax technology telecom temple textile tobacco trader
    trading transport travel treasury tribunal trust university wakf water weaving work
""".split())
STATES = _each({
    "andhra pradesh": "andhrapradesh ap", "arunachal pradesh": "arunachalpradesh", "assam": "assam", "bihar": "bihar", "bombay": "bombay",
    "chhattisgarh": "chhattisgarh", "delhi": "delhi nctdelhi", "goa": "goa", "gujarat": "gujarat", "haryana": "haryana",
    "himachal pradesh": "himachalpradesh hp", "hyderabad": "hyderabad", "jammu kashmir": "jammukashmir jk", "jharkhand": "jharkhand",
    "karnataka": "karnataka", "kerala": "kerala", "madhya pradesh": "madhyapradesh mp", "madras": "madras", "maharashtra": "maharashtra",
    "manipur": "manipur", "meghalaya": "meghalaya", "mizoram": "mizoram", "mysore": "mysore", "nagaland": "nagaland", "odisha": "odisha orissa",
    "puducherry": "puducherry pondicherry", "punjab": "punjab", "rajasthan": "rajasthan", "sikkim": "sikkim", "tamil nadu": "tamilnadu tn",
    "telangana": "telangana ts tg", "tripura": "tripura", "uttar pradesh": "uttarpradesh up", "uttarakhand": "uttarakhand uttaranchal",
    "west bengal": "westbengal wb"})
#: A State as a party, whatever it is called, and the Union. No other word of a name has a space in it.
STATE, UNION = "state of", "union of india"

_NO_NAME = re.compile(r"\bm\s*/\s*s\b\.?|\bmessrs\b\.?|\b(?:l\.?\s?rs?\b\.?|legal\s+(?:heirs|representatives))\s+of\b")
#: Short forms that are more than one word, or are one only where they stand: "(P) Ltd." and "Co-operative", but not the initial in "P. Appa Rao".
_IN_PLACE = ((re.compile(r"\(\s*p\s*\)"), " private "), (re.compile(r"\(\s*i\s*\)"), " india "), (re.compile(r"\bco-?\s?op(?:erative)?\b\.?"), "cooperative"))
CUT_SHORT = re.compile(r"\s*(?:\.\.+|…)\s*$")
#: What stands after a party, and says only who appears for it, or came after it, or whose child it is.
_FOR_IT = re.compile(r"[\s,(]*\b(?:rep(?:resented|td)?\b|through|thr\b\.?|per\s+l\.?\s?rs?\b|(?:since\s+)?(?:dead|died|deceased)\b"
                     r"|[swd]\s*/\s*o\b|by\s+(?:its|his|her|the|l\.?\s?rs?\b|legal|power|(?:sub-?\s?)?inspector|public|police|superintendent|secretary)).*$")
_OTHERS = re.compile(r"(?:[\s,(]*(?:(?:\band\b|&)\s*(?:\(?(?:\d+|two|three|four|five|six|seven|eight|nine|ten)\)?\s+)?)?"
                     r"\b(?:ors|others?|anrs?|another|etc)\b[.)]*)+(?:[\s,]*(?:\band\b|&))?\s*$")
_APART = re.compile(r"[,;:()\[\]/@]|\balias\b")


@lru_cache(maxsize=1 << 18)
def sound(word: str) -> str:
    """One name for the spellings that English gives one Indian name: Lakshmi and Laxmi, Murthy and Moorthy, Ramaiah and Ramayya. A short word
    stays as it is: too many of those differ by one of these letters alone, such as Shah and Sah, or Kotha and Kota."""
    if " " in word:
        return word
    heard = re.sub(r"([tdbgs])h", r"\1", word.replace("ksh", "ks").replace("x", "ks")).replace("ph", "f").replace("brahm", "bram")
    heard = re.sub(r"au|o[uw]", "o", heard).replace("w", "v").replace("ee", "i").replace("oo", "u").replace("aa", "a")
    heard = re.sub(r"[iy]+", "i", heard)
    heard = heard[:-1] if heard[-1] in "eh" else heard
    return heard if len(heard) >= 5 else word


def _words(piece: str) -> list[str]:
    found = [SHORT.get(word, word) for word in re.findall(r"[a-z0-9]+|&", piece)]
    for at, word in enumerate(found):
        if word[-1] == "s" and (one := word[:-3] + "y" if word.endswith("ies") else word[:-1]) in BODIES:
            found[at] = one
    return found


@dataclass(frozen=True, slots=True)
class Party:
    said: str
    #: Its words, in its pieces: a comma parts one from the next, and so does an "and" between persons.
    pieces: tuple[tuple[str, ...], ...]
    words: tuple[str, ...]
    body: bool
    #: A State, or the Union.
    public: bool
    #: The library cut the name short; it has "& Ors"; and its last word, if nothing stands after it. That word may have lost letters.
    cut: bool
    others: bool
    last: str

    def as_said(self, places: Collection[int]) -> str:
        """Some of its words, given by their places, as they were written."""
        if self.public and 0 in places:
            return self.said
        written = {_words(one.casefold())[0]: one for one in reversed(re.findall(r"[A-Za-z0-9]+", self.said))}
        return " ".join(written.get(self.words[place], self.words[place]) for place in sorted(places))


@lru_cache(maxsize=1 << 16)
def party(said: str) -> Party:
    text = _NO_NAME.sub(" ", said.casefold().replace("’", "").replace("'", ""))
    for short, whole in _IN_PLACE:
        text = short.sub(whole, text)
    seen = CUT_SHORT.sub("", text)
    named = _FOR_IT.sub("", seen)
    named = named if re.search(r"\w", named) else seen
    alone = _OTHERS.sub("", named)
    alone = alone if re.search(r"\w", alone) else named
    pieces: list[list[str]] = []
    for piece in map(_words, _APART.split(alone)):
        pieces += [piece] if BODIES.intersection(piece) else _at_and(piece)
    pieces = [kept for piece in pieces if (kept := [word for word in piece if word not in _NOISE])]
    pieces = [_as_the_state(piece, first=not at) for at, piece in enumerate(pieces)]
    if len(pieces) > 1 and pieces[0] == [STATE] and (state := _state("".join(pieces[1]))):
        pieces[:2] = [[f"{STATE} {state}"]]  # "State (NCT of Delhi)"
    pieces = pieces[:1] + [piece for piece in pieces[1:] if piece != pieces[0]]  # "Union Of India (Uoi)"
    public = bool(pieces) and pieces[0][0].startswith((STATE, UNION))
    return Party(said, tuple(map(tuple, pieces)), tuple(word for piece in pieces for word in piece),
                 public or bool(pieces) and not BODIES.isdisjoint(pieces[0]), public, seen != text and alone == seen,
                 alone != seen, pieces[-1][-1] if pieces and alone == text else "")


def _at_and(piece: list[str]) -> Iterator[list[str]]:
    part: list[str] = []
    for word in piece:
        if word in ("and", "&"):
            yield part
            part = []
        else:
            part.append(word)
    yield part


@lru_cache(maxsize=1 << 12)
def _state(name: str) -> str | None:
    """The State that some letters name, though a letter of a longer name slipped, or only its first word is there: "Government Of Himachal ..."."""
    if name in STATES:
        return STATES[name]
    near = {whole for one, whole in STATES.items() if whole.startswith(f"{name} ") or one_letter(name, one) in ("slip", "vowel")}
    return near.pop() if len(near) == 1 else None


def _as_the_state(piece: list[str], *, first: bool) -> list[str]:
    """A State or the Union as a party is one word of its own. In a body's name a State's initials are the State's name."""
    rest = [word for word in piece if word not in ("state", "government", "administration")]
    name, called = "".join(rest), len(rest) < len(piece)
    if not rest:
        return [STATE]
    if state := _state(name) if called else STATES.get(name) if first else None:
        return [f"{STATE} {state}"]
    if name in ("unionindia", "uoi", "unionindiauoi") or called and name in ("india", "central"):
        return [UNION]
    if said := next((at for at, word in enumerate(piece) if word in ("ministry", "department", "secretary")), 0):
        # "Union of India Ministry of Railways", with no comma.
        for at in range(said, 1, -1):
            if (its := _as_the_state(piece[:at], first=False))[0].startswith((STATE, UNION)):
                return [*its, *piece[at:]]
    if BODIES.isdisjoint(piece):
        return piece
    return _with_the_states(piece)


def _with_the_states(piece: list[str]) -> list[str]:
    """The same words, with a State's name for its initials."""
    read: list[str] = []
    at = 0
    while at < len(piece):
        after = at + 1
        while len(piece[at]) == 1 and after < len(piece) and len(piece[after]) == 1:
            after += 1
        letters = "".join(piece[at:after])
        read += STATES[letters].split() if len(letters) == 2 and letters in STATES else piece[at:after]
        at = after
    return read


def known_by(one: Party) -> list[str]:
    """The first two words that tell of a party, by their sound. A later court often leaves out the rest of a name."""
    return _telling(one.words)[:2]


class Naming:
    """A passage's words, read as those of a name are, to see whether the parties of a judgment are named in it (CR-22)."""

    def __init__(self, passage: str):
        text = passage.casefold().replace("\u2019", "").replace("'", "")
        self._letters = re.sub(r"[^a-z0-9]", "", text)
        for short, whole in _IN_PLACE:
            text = short.sub(whole, text)
        self._words = _telling(_with_the_states(_words(text)))

    def names(self, one: Party) -> bool:
        """Whether a party stands here: by the words that it is known by, side by side; or a State or the Union, in any way in which it is written."""
        if one.public:
            called = one.words[0].removeprefix(STATE).strip()
            return any(said in self._letters for said in (
                ("unionofindia",) if one.words[0] == UNION else [f"stateof{short}" for short, whole in STATES.items() if whole == called] or ("state",)))
        first = known_by(one)
        return bool(first) and any(self._words[at:at + len(first)] == first for at in range(len(self._words)))


def _telling(words: Iterable[str]) -> list[str]:
    """The words by which a person or a body is known, by their sound: no initials, and nothing that says only what a company is by law."""
    return [sound(word) for word in words if len(word) > 1 and word not in _NOISE and word not in FORMS]


# --------------------------------------------------------------------------------------------------------------- comparing names ---

@dataclass(slots=True)
class Compared:
    """How far a party that was given is borne out by one that the library holds. The words that were given are told by their places."""
    #: Not in the held name; and in it, but a letter apart, with the held word.
    lacks: set[int] = field(default_factory=set)
    otherwise: dict[int, str] = field(default_factory=dict)
    #: What the held name is too short to show: beyond where it was cut, among its "& Ors", or where it has only a first letter or none.
    unseen: set[int] = field(default_factory=set)
    #: What was given to describe a State or the Union, where the held name has nothing more than that.
    described: set[int] = field(default_factory=set)
    #: How many words more the held name has; how many initials more, or words for an initial; and whether those words make another body of it.
    further: int = 0
    initials: int = 0
    another: bool = False

    @property
    def amiss(self) -> tuple[int, ...]:
        return len(self.lacks) + self.another, len(self.otherwise) + len(self.unseen), self.further, self.initials


def same(given: str, held: str) -> bool:
    return sound(given) == sound(held) or STATE in (given, held) and given.startswith(STATE) and held.startswith(STATE)


@lru_cache(maxsize=1 << 16)
def one_letter(given: str, held: str) -> str | None:
    """How two different words that are a letter apart differ. By what may be a "slip" within a longer word: a letter dropped, added or moved. By a
    "vowel" within it. Or as two "names" do: by another consonant, or at either end. None, if by more than a letter."""
    if min(len(given), len(held)) < 4:
        return None
    short, long = sorted((given, held), key=len)
    at = next((place for place, (one, other) in enumerate(zip(short, long, strict=False)) if one != other), len(short))
    within = 0 < at < len(short) and len(long) > 4
    if len(short) < len(long):
        return ("slip" if within else "names") if short[at:] == long[at + 1:] else None
    if short[at + 1:] == long[at + 1:]:
        return "vowel" if within and at < len(short) - 1 and {short[at], long[at]} <= set("aeiou") else "names"
    return ("slip" if within else "names") if short[at:at + 2] == long[at:at + 2][::-1] and short[at + 2:] == long[at + 2:] else None


def lost(given: str, held: str, last: str) -> bool:
    """Whether the last word of a held name may be the word that was given, less a letter or two at its end: "P. Appa Ra"."""
    return held == last and len(held) > 1 and given.startswith(held) and len(given) - len(held) < 3


def initials(words: Iterable[str]) -> str:
    """The single letters that stand at the beginning of these words, as one."""
    found = ""
    for word in words:
        if len(word) > 1:
            break
        found += word
    return found


def _stands_for(letters: str, words: Sequence[str], *, cut: bool = False, bodies: int = 1) -> int:
    """How many of these words, from the first, some letters are the first letters of, as SBI is of State Bank of India."""
    over = words[:len(letters)]
    return len(over) if len(letters) >= 3 and (len(over) == len(letters) or cut and len(over) >= 3) and sum(word in BODIES for word in over) >= bodies and all(
        word[0] == letter for word, letter in zip(over, letters, strict=False)) else 0


def _step(asked: Sequence[str], words: Sequence[str], held: Party, letters: frozenset[str]) -> tuple[int, int] | None:
    """How many of the words that were given, and of the held ones, are the same from here, though they may be written otherwise."""
    word, here = asked[0], words[0]
    if same(word, here):
        return 1, 1
    first, begun = initials(asked), initials(words)
    if word == begun or first == here:
        return len(first) or 1, len(begun) or 1  # "SPAI" and "S.P.A.I."
    if over := _stands_for(word if word in letters else first, words, cut=held.cut):
        return 1 if word in letters else len(first), over
    if over := _stands_for(begun or here, asked, bodies=1 if begun or held.body or len(here) > 3 else 2):
        return over, len(begun) or 1
    if len(words) > 1 and same(word, here + words[1]):
        return 1, 2
    return (2, 1) if len(asked) > 1 and same(word + asked[1], here) else None


def _in_order(given: Party, held: Party, letters: frozenset[str]) -> Compared:
    """A body's name, or an office's, word after word. Only what stands between two commas may have been left out."""
    asked, words, found = given.words, held.words, Compared()
    starts, commas = ([sum(map(len, one.pieces[:at])) for at in range(len(one.pieces))] for one in (held, given))
    at = to = passed = 0

    def rest() -> set[int]:
        return {place for place in range(at, len(asked)) if asked[place] not in FORMS}
    while at < len(asked):
        word, here = asked[at], words[to] if to < len(words) else ""
        after = next((one for one in starts if one > to), None)
        if here and (step := _step(asked[at:], words[to:], held, letters)):
            at, to = at + step[0], to + step[1]
        elif word in FORMS:
            at += 1
        elif here in FORMS:
            to += 1
        elif one_letter(word, here) or lost(word, here, held.last):
            found.otherwise[at] = here
            at, to = at + 1, to + 1
        elif given.public and not at:
            return Compared(lacks=set(range(len(asked))))  # what follows a comma is where an office is, or whose
        elif given.public and not here:
            found.described = rest()
            break
        elif after is not None and (to in starts or at in commas):
            passed, to = passed + after - to, after
        elif not here and (held.cut or held.others and at in commas):
            # "Life Insurance Corporation Of ...": after as much as that, India tells nothing.
            found.unseen = {place for place in rest() if asked[place] != "india" or at < 3}
            break
        else:
            found.lacks = {place for place in rest() if not any(same(asked[place], one) for one in words)}
            found.another = not found.lacks
            break
    beyond = [word for word in words[to:] if word not in FORMS and not (word == "india" and to > 1)]
    found.further = 0 if given.public else passed + len(beyond)
    found.another = found.another or any(word in _ANOTHER and word not in asked for word in words) or any(asked[place] in _ANOTHER for place in found.unseen)
    return found


def _of_persons(given: Party, held: Party) -> Compared:
    found, first = Compared(), 0
    nears = []
    for piece in given.pieces:
        near = min((_person(piece, one, held.last) for one in held.pieces), key=lambda one: one.amiss)
        if len(near.lacks) == len(piece):
            (found.unseen if held.others and first else found.lacks).update(range(first, first + len(piece)))
        else:
            nears.append(near)
            found.lacks |= {first + place for place in near.lacks}
            found.unseen |= {first + place for place in near.unseen}
            found.otherwise |= {first + place: word for place, word in near.otherwise.items()}
        first += len(piece)
    if held.cut and found.lacks:
        # What the library cut away can only be the end of the name.
        whole = [word for word in held.pieces[-1] if len(word) > 1]
        seen = [place for place, word in enumerate(given.words) if any(same(word, one) for one in whole)]
        if seen and len(seen) == len(whole) and min(found.lacks) > max(seen):
            found.lacks, found.unseen = set(), found.unseen | found.lacks
    if nears:
        found.further, found.initials = min((near.further, near.initials) for near in nears)
    return found


def _person(given: tuple[str, ...], held: tuple[str, ...], last: str) -> Compared:
    """One person's name beside another's. Its words may stand in any order. An initial is borne out by the word, or the initial, that stands where
    it does; and a word by an initial only if there is no more to the name."""
    if given == held:
        return Compared()
    found, asked, left = Compared(), dict(enumerate(given)), dict(enumerate(held))
    beside: tuple[int, int] | None = None
    for turned, size in [(False, 1), *((turned, size) for turned in (False, True) for size in range(2, max(len(given), len(held)) + 1))]:
        one, other = (left, asked) if turned else (asked, left)
        for place in [place for place, word in one.items() if len(word) > 1]:
            for at in list(other):
                run = range(at, at + size)
                if all(step in other for step in run) and same(one[place], "".join(other[step] for step in run)):
                    beside = beside or ((at, place) if turned else (place, at))
                    del one[place]
                    for step in run:
                        del other[step]
                    break
    for place, word in list(asked.items()):
        if (at := next((at for at, one in left.items() if one_letter(word, one) or lost(word, one, last)), None)) is not None:
            beside, found.otherwise[place] = beside or (place, at), left[at]
            del asked[place], left[at]
    if beside is None:
        return Compared(lacks=set(range(len(given))))
    rest = list(left.items())
    for number, (place, word) in enumerate(asked.items()):
        at, one = rest[number] if number < len(rest) else (None, "")
        if at is None and len(word) == 1:
            found.unseen.add(place)
        elif at is None or word[0] != one[0] or len(word) > 1 < len(one) or len(word) + len(one) > 2 and (place < beside[0]) != (at < beside[1]):
            found.lacks.add(place)
        else:
            del left[at]
            if len(word) > 1:
                found.unseen.add(place)
            found.initials += len(word) < len(one)
    found.further = sum(len(word) > 1 for word in left.values())
    found.initials += len(left) - found.further
    if found.further:
        # An initial for a word, and other words besides: that is another name.
        found.lacks, found.unseen = found.lacks | found.unseen, set()
    return found


def compare(given: Party, held: Party, letters: frozenset[str] = frozenset()) -> Compared:
    """`letters` are the words that were given and may be the first letters of a longer name."""
    if not held.pieces:
        return Compared(lacks=set(range(len(given.words))))
    return _in_order(given, held, letters) if given.body or held.body else _of_persons(given, held)
