"""CR-31: a character that nobody can see goes before a page's words are saved, and before a file is made of a draft. Inside a name it would
otherwise go on, unseen, into a letter's address. What can be seen stays, and so does the space or the line between two words."""
from __future__ import annotations

import re
import unicodedata

#: The two joiners, which show nothing, and which some Indian scripts need between two letters to write them joined or apart.
JOINERS = "\u200c\u200d"
#: The scripts of India that need them, as their letters are named: Urdu is written in the Arabic script.
_NEED_JOINERS = frozenset({"DEVANAGARI", "BENGALI", "GURMUKHI", "GUJARATI", "ORIYA", "TAMIL", "TELUGU", "KANNADA", "MALAYALAM", "ARABIC"})
#: Controls that end a line, and characters that show nothing and take up room as a space does.
_LINE, _ROOM = r"\x0b\x0c\x1c-\x1e\x85\u2028\u2029", r"\x1f\u2800\u3164\uffa0"
#: All else that shows nothing: the other controls, what Unicode calls ignorable or a format character, a half of a character without its
#: other half, and codes that stand for no character. A format character that does show, as the Arabic number sign, is not among them.
_NOTHING = (r"\x00-\x08\x0e-\x1b\x7f-\x84\x86-\x9f\xad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b\u200e\u200f\u202a-\u202e"
            r"\u2060-\u206f\ud800-\udfff\ufdd0-\ufdef\ufe00-\ufe0f\ufeff\ufff0-\ufffb\ufffe\uffff"
            r"\U00013430-\U0001343f\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0000-\U000e0fff"
            + "".join(rf"\U{plane:04x}fffe\U{plane:04x}ffff" for plane in range(1, 17)))
_ANY = re.compile(f"[\r{_LINE}{_ROOM}{_NOTHING}{JOINERS}]")
_LINES, _ROOMS, _NOTHINGS, _JOINED = re.compile(f"\r\n?|[{_LINE}]"), re.compile(f"[{_ROOM}]"), re.compile(f"[{_NOTHING}]"), re.compile(f"[{JOINERS}]+")


def shows_nothing(letter: str) -> bool:
    """Whether a character shows nothing of its own, whatever room it takes up. The space, the tab and the ends of lines are not asked about."""
    return letter not in "\r" and _ANY.match(letter) is not None


def without_hidden(text: str) -> str:
    """The same words without what nobody can see in them. A joiner stays where it stands between two letters of one script that needs it."""
    if not _ANY.search(text):
        return text
    # Two halves of one character are that character. A half alone is none.
    text = text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "ignore")
    text = _NOTHINGS.sub("", _ROOMS.sub(" ", _LINES.sub("\n", text)))
    return _JOINED.sub(_needed, text)


def _needed(joiners: re.Match[str]) -> str:
    before, after = (_script(joiners.string[place:place + 1]) for place in (max(joiners.start() - 1, 0), joiners.end()))
    return joiners[0][0] if before and before == after else ""


def _script(letter: str) -> str | None:
    """The script that this is a letter or a vowel sign of, where it is one that needs joiners."""
    name = unicodedata.name(letter, "").partition(" ")[0] if letter and unicodedata.category(letter)[0] in "LM" else None
    return name if name in _NEED_JOINERS else None
