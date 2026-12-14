"""The held law for the search agent: the library side of its tools (plan R3.3; D461, D462, D468, D477, D486; 8 Dec 2026).

The search agent (R4.3) decides every search: what to look for and in which words, where, how many results, what to read next.
This module runs each request exactly as asked, over the held library only, and gives back the held words found, labelled: P for a
provision, J for a judgment. A provision or a judgment keeps its first label however often and however it is reached again, so the
model cites one label for one authority and code checks every citation and quotation against the words given under it (R5).

Eight tools are here: (1) search by meaning and (2) by exact words or a phrase, each over the whole library, within named Acts or
over judgments only; (3) a provision by its Act and number; (4) an Act's contents; (5) a judgment read whole or around a paragraph;
(6) a held judgment found by its citation or its name, by exact keys only; (7) the provisions a provision refers to; (8) the held
judgment passages that cite a judgment already given. Judgment passages include checked sources for the case index's
adverse-treatment records (D468, D491).

What code does not do (D486). It never ranks for meaning or blends orders: each search gives its own index's order (nearness of
meaning for (1), the word index's own weighing for (2)), Acts and judgments each in their own list. It never fills a gap - no other
search in place of the one asked, no near name, no other store, no other year's Act. It never widens a request on its own: no
reranker, no ordering of judgments by citation counts, no provisions added because they are linked or beside, no classification of
a judgment's paragraphs put before the model. The only number it sets is the size of one page of results, which the agent may change
and turn. Nothing here judges relevance, governing law or binding force.

What a tool could not do is said in a note: nothing found, not held, more than one reading, one record that could not be read.
Where a store of law - the held Acts or the held judgments - cannot be searched or read, LawUnavailable stops the request and the
turn pauses (D454 (1); D490; R3.4): never an answer from one store without the other. Which of the two a failure is - the store out
of reach, or one record of a store that answers - code asks the store itself (_reachable). The request that failed is kept as it was
asked, with the stores out of reach, so that Continue runs it again (run) and no model call is repeated; check() asks both stores
before a turn's first model call. The case index is not a store of law: what it cannot show is said to be 'could not be checked'.

The words in which the results and the notes are put to the model are R4.3's, with the tools' descriptions, for the owner's yes
(D453 (6)); here they are data.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import string
import threading
import time
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone

from nm.core_engine.citations import IndexUnavailable, held_judgments
from nm.core_engine.retrieval import (
    EMBED_MODEL,
    WHOLE_SECTION_CHARACTERS,
    SearchUnavailable,
    _digest,
    in_force,
)
from nm.engine.citing_index import CitingIndexUnavailable, citation_targets
from nm.shared.citation_contracts import (
    ANOTHER_YEAR_HELD,
    court_title,
    find_reporter_citations,
    instruments_to_read,
    provision_label,
    statute_title,
)
from nm.shared.text_contracts import fold, words

PROVISION, JUDGMENT = "provision", "judgment"
#: The stores by the names D477 records them under.
STORE = {PROVISION: "acts", JUDGMENT: "judgments"}
#: The tools by name, as a request is recorded and run again (run); "check" is code's own question before a turn's first model call.
TOOLS = ("meaning", "words", "provision", "contents", "judgment", "find_judgment", "referred", "citing_judgments", "check")
#: The tools that search a store: where one cannot run, the store could not be searched, whatever a read of it says.
SEARCHES = ("meaning", "words")
#: Where a search looks: the whole library (the Acts and the judgments, each in its own list, never merged into one order), within
#: the Acts the agent names, or over judgments only (D462).
WHERE = ("library", "acts", "judgments")
#: One page of results unless the agent asks for another size; it may always ask for the next page (skip).
PAGE = 10
#: The most results one page may hold: a bound on one call against a malformed request, not on a search (the agent turns pages).
MOST = 50
#: A provision a search finds is given whole when it is no longer than this (P32's line, about 8,000 tokens; measured 8 Dec 2026,
#: 32 of the 66,327 held provisions are longer, the median is 685 characters); for a longer one the search gives the parts it found
#: and the provision's length, and asking for it by its Act and number (tool 3) gives it whole. A judgment's paragraph a search finds
#: is given whole under the same line (D489): a longer one, such as the text before a judgment's first numbered paragraph stored as
#: one passage of up to 90 parts (125,677 characters measured 9 Dec 2026), is given as the parts found with its length, and reading
#: the judgment around it (tool 5) gives it whole.
WHOLE = WHOLE_SECTION_CHARACTERS
#: Stored passages read at a time while a search's results are gathered into provisions and judgments.
BATCH = 64
#: Every note a tool may give, by its code; R4.3 puts each into words for the model.
NOTES = (
    "nothing_found",          # the search found nothing held (facts: kind)
    "no_words",               # the words given have nothing to search by
    "act_not_held",           # no held Act is this name (facts: act)
    "another_year",           # a held Act of this name is of another year than the one written (facts: act)
    "act_unchecked",          # the checked short names could not be read, so the name could not be checked (facts: act)
    "several_acts",           # the name may be more than one held Act; each is searched or read (facts: act, acts)
    "provision_not_held",     # the Act holds no provision of this number (facts: act, number)
    "provision_ambiguous",    # the number may be more than one provision of the Act (facts: act, number, readings)
    "provision_in_part",      # a long provision shown as the parts the search found (facts: label, characters)
    "paragraph_in_part",      # a long paragraph of a judgment shown as the parts the search found (facts: label, paragraph,
                              # characters)
    "parts_unread",           # some held parts or paragraphs could not be read or tied to the rest (facts: label)
    "record_unreadable",      # a held record asked for could not be read while its store answers (facts: the request as asked)
    "passages_unread",        # some passages a search found could not be read (facts: kind, count)
    "not_given",              # no passage of this label was given in this matter (facts: label)
    "paragraph_not_held",     # the judgment holds no paragraph by this name (facts: label, paragraph)
    "refers_to_none",         # the provision's words name no other provision of its Act (facts: label)
    "references_unmatched",   # references in its words that match no single provision of its Act (facts: label, count)
    "citation_not_read",      # no case citation was recognised in the words given (facts: citation)
    "case_not_held",          # no held judgment carries this citation or name (facts: citation or name)
    "case_unreadable",        # the case index names a judgment the judgment store could not read (facts: case)
    "cases_unchecked",        # the case index could not be read, so the judgment could not be looked for (facts: citation or name)
    "treatment_unchecked",    # some or all indexed treatment could not be checked (facts: label)
    "citing_unchecked",       # the citing index cannot answer for this store (facts: label)
    "citing_ambiguous",       # recorded references with several possible targets (facts: label, count)
    "citing_passages_unread",  # links on this page could not be placed (facts: label, count)
    "citing_treatment_unchecked",  # some target-relative treatment could not be checked (facts: label, target)
)


class Refused(ValueError):
    """A request the library cannot run as asked (D499): its message says why in the library's own sentence; the agent that asked
    is told it in words and may ask again (nm/engine/library_tools.py). Never a failure of the turn, and never raised for a fault
    of the library's own."""


class LawUnavailable(RuntimeError):
    """A store of law could not be searched or read (D454 (1); D490): the request stops and the turn pauses with its work kept
    (R4.10). stores: the stores out of reach ("acts", "judgments"); tool and asked: the request as it was asked, so that Continue
    runs it again (Library.run) and gives its result to the agent that asked."""

    def __init__(self, message, *, stores=(), tool="", asked=None):
        super().__init__(message)
        self.stores, self.tool, self.asked = tuple(stores), tool, dict(asked or {})


@dataclass(frozen=True)
class Piece:
    """One stored part of a provision or one stored passage of a judgment, as given: its exact words and where they are held."""

    position: int | str
    chunk_id: str
    text: str
    #: A judgment passage's name in its judgment ("14", "passage 3", "opening of the judgment") and which part of a paragraph cut in
    #: several it is; empty for a provision's part, whose own words carry its designation.
    place: str = ""
    part: int = 1
    digest: str = field(default="", repr=False)


@dataclass(frozen=True)
class Shown:
    """What one tool call shows of one provision or judgment, under its label."""

    label: str
    kind: str
    title: str
    pieces: tuple[Piece, ...]
    #: A provision's number as cited ("s.73", "Article 64"); empty for a judgment.
    locator: str = ""
    #: The library's mark on a provision whose Act India Code does not list as in force; no mark is no finding either way.
    mark: str = ""
    court: str = ""
    year: str = ""
    citation: str = ""
    #: False where a long provision, or a long paragraph of a judgment, is shown as the parts the search found (D489); characters is
    #: then its whole length.
    whole: bool = True
    characters: int = 0
    #: How many paragraphs the judgment holds, where it was read.
    paragraphs: int = 0
    #: On a page of search results: how many more of the judgment's paragraphs the search found, not given here (D488); the agent
    #: reads them with tool 5.
    found_more: int = 0
    #: None when this result gives no judgment passage. False can accompany independently verified records.
    treatment_checked: bool | None = None
    adverse_treatments: tuple[Treatment, ...] = ()
    citing: CitingEvidence | None = None


@dataclass(frozen=True)
class Treatment:
    """An indexed verb and the later judgment's exact held words under their own label."""

    verb: str
    source: Shown


@dataclass(frozen=True)
class CitingEvidence:
    """Information specific to this passage's relation to the requested target."""

    decided_on: str
    treatment_checked: bool
    treatments: tuple[Treatment, ...]


@dataclass(frozen=True)
class Note:
    code: str
    facts: dict

    def __post_init__(self):
        if self.code not in NOTES:
            raise ValueError(f"Unknown note: {self.code}")


@dataclass(frozen=True)
class Contents:
    """An Act's contents as held: each provision's number as cited and its heading, in the Act's order."""

    title: str
    entries: tuple[tuple[str, str], ...]
    mark: str = ""


@dataclass(frozen=True)
class Result:
    tool: str
    shown: tuple[Shown, ...] = ()
    notes: tuple[Note, ...] = ()
    contents: tuple[Contents, ...] = ()
    #: The kinds with more results beyond this page.
    more: tuple[str, ...] = ()
    treatment_index: str | None = None
    citing_index: str | None = None
    citing_treatment_index: str | None = None


@dataclass
class _Unit:
    label: str
    kind: str
    key: tuple
    title: str
    locator: str
    facts: dict
    given: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------------------------------------------- held words


def _held_words(row):
    """A stored Act part's own words. The store opens every part with a line naming the Act by its listing, the part and the
    section's heading; it repeats on every part (about a fifth of the stored characters, measured 8 Dec 2026) and names a State law
    by its old name, so it is taken off and the title is shown once, as the library shows it. A part without that line is given as
    held."""
    text = row["full_text"]
    first, newline, rest = text.partition("\n")
    name = str(row.get("act_name") or "")
    if name and newline and first.startswith(name) and " — " in first and rest.strip():
        return rest
    return text


def _distinct(segments):
    """The parts to give of a provision, in stored order: each part whose words no longer part given already holds. The store keeps
    a provision both whole, in its opening part, and in pieces (a sub-section, a clause, a proviso, each also inside its parent):
    measured 8 Dec 2026 on 252 Acts, every one of 6,863 provisions held in several parts had every part inside its opening part, and
    giving them all came to three quarters again as many characters. A part the opening does not hold is still given."""
    kept = []
    for segment in sorted(segments, key=lambda each: (-len(_held_words(each["row"])), position_order(each["position"]))):
        text = " ".join(_held_words(segment["row"]).split())
        if not any(text in other for _, other in kept):
            kept.append((segment, text))
    return sorted((segment for segment, _ in kept), key=lambda each: position_order(each["position"]))


def position_order(position):
    """Where a stored piece stands among its passage's pieces: the order every piece given under a label is shown in."""
    return (0, position) if type(position) is int else (1, str(position))


def _piece(segment):
    row = segment["row"]
    return Piece(segment["position"], row["chunk_id"], _held_words(row), digest=segment.get("content_digest") or _digest(row))


def _passage(position, row):
    locator = " ".join(str(row.get("locator") or row.get("paragraph_num") or "").split())
    part = row.get("part")
    return Piece(position, row["chunk_id"], row["full_text"], locator, part if type(part) is int and part > 0 else 1, _digest(row))


def _treatment_passages(rows, excerpt):
    """Find one exact span across consecutive held pieces, ignoring differences in whitespace."""
    text, ranges, offset = [], [], 0
    for position, row in rows:
        part = " ".join(row["full_text"].split())
        if part:
            text.append(part)
            ranges.append((offset, offset + len(part), position, row))
            offset += len(part) + 1
    combined = " ".join(text)
    start = combined.find(excerpt)
    if start < 0 or combined.find(excerpt, start + 1) >= 0:
        return ()
    end = start + len(excerpt)
    return tuple((position, row) for left, right, position, row in ranges if left < end and start < right)


def paragraph_key(value):
    """A paragraph's name as the agent may write it: "14", "para 14", "paragraph 14", "passage 3". Tool 5 reads a paragraph by it,
    and a search agent's hand-back is checked by it (D500)."""
    folded = fold(value)
    for lead in ("paragraphs ", "paragraph ", "paras ", "para "):
        if folded.startswith(lead):
            return folded[len(lead):]
    return folded


def _name_key(text):
    """A case name's exact key: its words, with "v", "vs" and "versus" one word. No near match: a name differing in any other word
    is another key."""
    return " ".join("v" if word in ("vs", "versus") else word for word in words(text))


def _fingerprint(path):
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest() if path is not None else None
    except OSError:
        return None


# ---------------------------------------------------------------------------------------------------------------- word index

#: Each word index's tokens grouped by the words in them, for the tokens that are not one plain word ("contract," "(contract"):
#: worked out once per index in a process.
_TOKEN_WORDS: dict[int, dict] = {}
_TOKEN_WORDS_LOCK = threading.Lock()
_PLAIN = set(string.ascii_lowercase + string.digits)


def _token_words(index):
    with _TOKEN_WORDS_LOCK:
        groups = _TOKEN_WORDS.get(id(index))
        if groups is None or groups[0] is not index:
            extra = {}
            for token in index.vocab_dict:
                if set(token) <= _PLAIN:
                    continue
                for word in words(token):
                    extra.setdefault(word, []).append(token)
            groups = _TOKEN_WORDS[id(index)] = (index, extra)
        return groups[1]


def _holding(index, wanted):
    """The stored positions whose words include every word wanted, from the word index's own lists of where each token is held -
    exact, whatever a token's weight - or None where a word is held nowhere."""
    import numpy as np

    extra = _token_words(index)
    scores = index.scores
    found = None
    for word in sorted(wanted, key=lambda each: len(extra.get(each, ())) + (each in index.vocab_dict)):
        tokens = ([word] if word in index.vocab_dict else []) + extra.get(word, [])
        if not tokens:
            return None
        lists = []
        for token in tokens:
            at = index.vocab_dict[token]
            lists.append(np.asarray(scores["indices"][int(scores["indptr"][at]):int(scores["indptr"][at + 1])], dtype="int64"))
        held = np.unique(np.concatenate(lists)) if lists else np.empty(0, dtype="int64")
        found = held if found is None else np.intersect1d(found, held, assume_unique=True)
        if not len(found):
            return found
    return found


# ---------------------------------------------------------------------------------------------------------------- the library


def _treatment_receipt(checked, records):
    return {"checked": checked, "records": [
        {"verb": record.verb, "label": record.source.label, "positions": [piece.position for piece in record.source.pieces]}
        for record in records]}


class Library:
    """The held law given in one turn, and the tools that fetch more. One Library serves every agent of a turn, so a provision or
    judgment keeps one label across them all.

    search: the held-law search (nm.core_engine.retrieval.HybridSearcher), whose two collections and checked short names of Acts are
    used as they are. cases: the case identity index. citing_index: the reverse citation index for Tool 8. Either auxiliary
    index can be absent."""

    def __init__(self, search, cases=None, *, citing_index=None):
        self.search = search
        self.cases = cases
        self.citing_index = citing_index
        self.calls: list[dict] = []
        self._units: dict[str, _Unit] = {}
        self._keys: dict[tuple, str] = {}
        self._used: set[str] = set()
        self._lock = threading.Lock()
        self._names = None

    # ------------------------------------------------------------------------------------------------ what the agent may ask

    def meaning(self, text, *, where="library", acts=(), count=PAGE, skip=0):
        """Tool 1: passages near in meaning to the agent's words, in the meaning index's own order."""
        return self._search("meaning", text, where, acts, count, skip, None)

    def words(self, text, *, phrase=False, where="library", acts=(), count=PAGE, skip=0):
        """Tool 2: passages holding every one of the words given, or (phrase) the words in that order, case, spacing and punctuation
        evened out; in the word index's own order."""
        return self._search("words", text, where, acts, count, skip, bool(phrase))

    def provision(self, act, number):
        """Tool 3: a provision by its Act and number, read whole from each held Act the name may be (exact name or a checked short
        name; never another year's Act)."""
        act, number = self._text(act, "An Act's name"), self._text(number, "A provision's number")
        return self._call("provision", {"act": act, "number": number}, (PROVISION,), lambda: self._read_provision(act, number))

    def contents(self, act):
        """Tool 4: an Act's contents, its provisions' numbers and headings in its order, for each held Act the name may be."""
        act = self._text(act, "An Act's name")
        return self._call("contents", {"act": act}, (PROVISION,), lambda: self._contents(act))

    def judgment(self, label, *, paragraph=None, around=0):
        """Tool 5: a judgment given earlier, read whole, or a paragraph of it with as many paragraphs either side as asked."""
        label = self._text(label, "A judgment's label")
        if paragraph is not None:
            paragraph = self._text(paragraph, "A paragraph")
        if type(around) is not int or around < 0:
            raise Refused("Paragraphs either side are a whole number, none or more")
        asked = {"label": label, "paragraph": paragraph, "around": around}
        return self._call("judgment", asked, (JUDGMENT,), lambda: self._judgment(label, paragraph, around))

    def find_judgment(self, *, citation=None, name=None):
        """Tool 6: a held judgment by its citation or its name, by exact keys only. Its paragraphs are read with tool 5."""
        if (citation is None) == (name is None):
            raise Refused("A judgment is looked for by its citation or by its name")
        value = self._text(citation if citation is not None else name, "A citation or a name")
        asked = {"citation": value} if citation is not None else {"name": value}
        return self._call("find_judgment", asked, (JUDGMENT,), lambda: self._find(asked))

    def referred(self, label):
        """Tool 7: the provisions of its own Act that a provision given earlier names in its words, each read."""
        label = self._text(label, "A provision's label")
        return self._call("referred", {"label": label}, (PROVISION,), lambda: self._referred(label))

    def citing_judgments(self, label, *, count=PAGE, skip=0):
        """Tool 8: the held passages that cite an owned judgment label, newest first."""
        label = self._text(label, "A judgment's label")
        self._check_page(count, skip)
        asked = {"label": label, "count": count, "skip": skip}
        return self._call("citing_judgments", asked, (JUDGMENT,), lambda: self._citing_judgments(label, count, skip))

    def check(self):
        """D490 (2): before a turn's first model call, whether both stores of law open, are unchanged and answer a read; no model
        call, milliseconds once they are open. Raises LawUnavailable naming each store out of reach, kept as a failed request."""
        started = time.perf_counter()
        failed = self._unreachable((PROVISION, JUDGMENT))
        if failed:
            raise self._failed("check", {}, failed, started)
        return Result("check")

    def run(self, tool, asked):
        """A request by its tool's name and what was asked, as kept (calls; LawUnavailable.tool and .asked). D490 (3): Continue runs
        the request that failed again and gives its result to the agent that asked, so that no model call is repeated."""
        if tool not in TOOLS or not isinstance(asked, dict):
            raise ValueError(f"A request is one of {', '.join(TOOLS)}, with what was asked")
        return getattr(self, tool)(**asked)

    # ------------------------------------------------------------------------------------------------ what is kept

    def passages(self):
        """Every provision and judgment given in this turn, by label, with every piece given under it: the source for the checks
        of citations and quotations (R5) and for the reading pane."""
        with self._lock:
            return {label: {"kind": unit.kind, "title": unit.title, "locator": unit.locator, **unit.facts,
                            "pieces": [{"position": piece.position, "chunk_id": piece.chunk_id, "place": piece.place,
                                        "part": piece.part, "text": piece.text, "digest": piece.digest}
                                       for piece in sorted(unit.given.values(), key=lambda each: position_order(each.position))]}
                    for label, unit in self._units.items()}

    def labels(self) -> list[dict]:
        """R4.10: the turn's label table, to be saved with the work, so that a Continue - in this process or after a restart - finds
        every provision and judgment under the label it was given: each label's identity, kind, heading, locator, facts and every
        piece given under it, in the order the labels were given."""
        with self._lock:
            return [{"label": unit.label, "kind": unit.kind, "key": list(unit.key), "title": unit.title, "locator": unit.locator,
                     "facts": dict(unit.facts), "given": [vars(piece).copy() for piece in unit.given.values()]}
                    for unit in self._units.values()]

    def restore(self, labels):
        """R4.10: take back a saved label table (labels()) before anything is read, so the labels go on as they were. Taking back
        the table this library already holds changes nothing; a table that gives a label another identity than this library has
        is refused, since a label means one provision or judgment for the whole conversation."""
        with self._lock:
            for row in labels:
                key = tuple(row["key"])
                unit = self._units.get(row["label"])
                if unit is None and key not in self._keys:
                    unit = _Unit(row["label"], row["kind"], key, row["title"], row["locator"], dict(row["facts"]))
                    self._units[unit.label], self._keys[key] = unit, unit.label
                elif unit is None or unit.key != key or self._keys.get(key) != unit.label:
                    raise ValueError(f"The saved label {row['label']} names another provision or judgment than this library's")
                for piece in row["given"]:
                    unit.given.setdefault(piece["position"], Piece(**piece))

    def stores(self):
        """D477: the held stores this library reads, each with the fingerprint of its manifest, the meaning model's name and which
        stores this turn searched. A manifest that cannot be read is recorded as None."""
        collections = self.search.collections
        acts, judgments = collections.get(PROVISION), collections.get(JUDGMENT)
        aliases = self._aliases()
        record = {
            "acts": {"manifest": _fingerprint(getattr(acts, "lineage", None)),
                     "revision": acts.revision() if acts is not None else None,
                     "copies": _fingerprint(getattr(acts, "copies", None)),
                     "short_names": (None if getattr(aliases, "unavailable", "")
                                     else hashlib.sha256(json.dumps(aliases, sort_keys=True, default=str).encode()).hexdigest())},
            "judgments": {"manifest": _fingerprint(getattr(judgments, "lineage", None)),
                          "revision": judgments.revision() if judgments is not None else None},
            "case_index": {"manifest": self._case_manifest()},
            "meaning_model": EMBED_MODEL,
            "searched": sorted(self._used),
        }
        return record

    # ------------------------------------------------------------------------------------------------ calls

    @staticmethod
    def _text(value, what):
        if not isinstance(value, str) or not value.strip():
            raise Refused(f"{what} is nonblank text")
        return value.strip()

    @staticmethod
    def _check_page(count, skip):
        if type(count) is not int or not 1 <= count <= MOST or type(skip) is not int or skip < 0:
            raise Refused(f"A page holds 1 to {MOST} results, after none or more skipped")

    def _call(self, tool, asked, kinds, work):
        started = time.perf_counter()
        try:
            result = self._with_treatment(work())
        except LawUnavailable as exc:
            stores = exc.stores or self._unreachable(kinds) or tuple(STORE[kind] for kind in kinds)
            raise self._failed(tool, asked, stores, started) from exc
        except SearchUnavailable as exc:
            stores = self._unreachable(kinds)
            if stores or tool in SEARCHES:
                raise self._failed(tool, asked, stores or tuple(STORE[kind] for kind in kinds), started) from exc
            # D490 (1): the store answers, so the one record asked for could not be read; said of it, and the turn goes on.
            result = Result(tool, notes=(Note("record_unreadable", {"tool": tool, **asked}),))
        receipt = {"tool": tool, "asked": asked, "labels": [shown.label for shown in result.shown],
                   "notes": [note.code for note in result.notes], "more": list(result.more),
                   "seconds": round(time.perf_counter() - started, 3)}
        treatment = {
            shown.label: _treatment_receipt(shown.treatment_checked, shown.adverse_treatments)
            for shown in result.shown if shown.treatment_checked is not None
        }
        if treatment:
            receipt.update(treatment=treatment, treatment_index=result.treatment_index)
        if result.citing_index is not None:
            receipt.update(citing_index=result.citing_index, citing_treatment_index=result.citing_treatment_index, citing=[
                {"label": shown.label, "position": shown.pieces[0].position, "decided_on": shown.citing.decided_on,
                 "treatment": _treatment_receipt(shown.citing.treatment_checked, shown.citing.treatments)}
                for shown in result.shown
            ])
        if tool == "citing_judgments":
            receipt["citing_notes"] = [{"code": note.code, "facts": note.facts} for note in result.notes]
        with self._lock:
            self._used.update(STORE[kind] for kind in kinds)
            if result.citing_index is not None:
                self._used.add("citing_index")
            if tool == "find_judgment" or result.treatment_index is not None or result.citing_treatment_index is not None:
                self._used.add("case_index")
            self.calls.append(receipt)
        return result

    def _failed(self, tool, asked, stores, started):
        """D490 (3): the request that failed, kept as it was asked with the stores out of reach and when; the error to raise."""
        stores = tuple(stores)
        with self._lock:
            self.calls.append({"tool": tool, "asked": asked, "failed": list(stores),
                               "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               "seconds": round(time.perf_counter() - started, 3)})
        names = " and ".join("Acts" if store == "acts" else "judgments" for store in stores)
        return LawUnavailable(f"The held {names} could not be searched or read", stores=stores, tool=tool, asked=asked)

    def _reachable(self, kind):
        """Whether a store of law opens, is unchanged since it was loaded and answers a read (D490): what tells a store out of reach
        from one record of it that cannot be read."""
        collection = self.search.collections.get(kind)
        if collection is None or not collection.revision():
            return False
        try:
            collection.read([0])
        except SearchUnavailable:
            return False
        return True

    def _unreachable(self, kinds):
        return tuple(STORE[kind] for kind in kinds if not self._reachable(kind))

    def _collection(self, kind):
        collection = self.search.collections.get(kind)
        if collection is None or not collection.revision():
            raise LawUnavailable(f"The held {'Acts' if kind == PROVISION else 'judgments'} cannot be reached", stores=(STORE[kind],))
        return collection

    @contextmanager
    def _snapshot(self, collection):
        # One checked snapshot for the call: a store that changes during it fails the call, so no result mixes two versions.
        with ExitStack() as scopes:
            scope = getattr(collection, "snapshot_scope", None)
            if callable(scope):
                scopes.enter_context(scope())
            yield

    # ------------------------------------------------------------------------------------------------ labels

    def _give(self, kind, key, title, locator, facts, pieces):
        """The unit's label, given now or kept from before, and every piece given under it."""
        with self._lock:
            label = self._keys.get(key)
            if label is None:
                prefix = "P" if kind == PROVISION else "J"
                label = f"{prefix}{1 + sum(1 for unit in self._units.values() if unit.kind == kind)}"
                self._units[label] = _Unit(label, kind, key, title, locator, facts)
                self._keys[key] = label
            unit = self._units[label]
            for piece in pieces:
                unit.given.setdefault(piece.position, piece)
            return label

    def _unit(self, label, kind):
        with self._lock:
            unit = self._units.get(label.strip().strip("[]"))
        return unit if unit is not None and unit.kind == kind else None

    # ------------------------------------------------------------------------------------------------ searches

    def _search(self, tool, text, where, acts, count, skip, phrase):
        text = self._text(text, "A search")
        if where not in WHERE:
            raise Refused(f"A search looks in one of {', '.join(WHERE)}")
        if (not isinstance(acts, (list, tuple)) or any(not isinstance(name, str) or not name.strip() for name in acts)
                or len({name.strip() for name in acts}) != len(acts)):
            raise Refused("Named Acts are distinct nonblank names")
        acts = tuple(name.strip() for name in acts)
        if bool(acts) != (where == "acts"):
            raise Refused("Acts are named exactly when a search looks within named Acts")
        self._check_page(count, skip)
        kinds = {"library": (PROVISION, JUDGMENT), "acts": (PROVISION,), "judgments": (JUDGMENT,)}[where]
        asked = {"text": text, "where": where, "acts": list(acts), "count": count, "skip": skip,
                 **({"phrase": phrase} if tool == "words" else {})}

        def work():
            # D490 (1): a store that cannot be searched stops the whole search; nothing from the other store is given without it.
            shown, notes, more = [], [], []
            for kind in kinds:
                collection = self._collection(kind)
                try:
                    with self._snapshot(collection):
                        found, said, further = self._search_one(tool, collection, kind, text, acts, count, skip, phrase)
                except SearchUnavailable as exc:
                    raise LawUnavailable("The held law could not be searched", stores=(STORE[kind],)) from exc
                shown += found
                notes += said
                if further:
                    more.append(kind)
            return Result(tool, tuple(shown), tuple(notes), more=tuple(more))

        return self._call(tool, asked, kinds, work)

    def _search_one(self, tool, collection, kind, text, acts, count, skip, phrase):
        notes, within = [], None
        if acts:
            within, notes = self._within(collection, acts)
            if not within:
                return [], notes, False
        hidden = frozenset() if within is not None or kind != PROVISION else self._hidden(collection)
        if tool == "meaning":
            ranked, keep = self._near(collection, text, within), None
        else:
            wanted = tuple(dict.fromkeys(words(text)))
            if not wanted:
                return [], [*notes, Note("no_words", {"text": text})], False
            ranked = self._holding_all(collection, text, wanted, within)
            needle = f" {fold(text)} " if phrase else None  # every word in its order, a repeated word too
            # The word index reads each Act part with the store's opening line; what is shown is the part's own words, so a part
            # is kept only where its own words hold what was asked.
            keep = ((lambda row: needle in f" {fold(_held_words(row))} ") if phrase
                    else (lambda row: set(wanted) <= set(words(_held_words(row)))))
        units, unread = self._gather(collection, kind, ranked, skip + count + 1, keep, hidden)
        page = units[skip:skip + count]
        if unread:
            notes.append(Note("passages_unread", {"kind": kind, "count": unread}))
        if not units:
            notes.append(Note("nothing_found", {"kind": kind}))
        shown = []
        for key, hits in page:
            found, said = (self._provision_shown(collection, hits) if kind == PROVISION
                           else self._passages_shown(collection, key, hits))
            shown.append(found)
            notes += said
        return shown, notes, len(units) > skip + count

    def _within(self, collection, acts):
        """The stored positions of the Acts named, each name read as tool 3 reads it; and what is said of names that are none."""
        notes, keys = [], set()
        held = collection.instrument_keys()
        for name in acts:
            readable, why = instruments_to_read(name, held, self._aliases())
            kept = collection.kept_acts(readable) if readable else ()
            if not kept:
                notes.append(self._unnamed(name, why))
                continue
            if len(kept) > 1:
                notes.append(Note("several_acts", {"act": name, "acts": len(kept)}))
            keys.update(readable)
        return (collection.instrument_positions(keys) if keys else frozenset()), notes

    def short_names(self):
        """The owner's checked short names of Acts (D129-D131) as the search holds them, for code's check that an Act named is the
        Act cited (D510 (2)); empty where none are read."""
        return self._aliases()

    def _aliases(self):
        # Kept as it is even when empty: an unread list (retrieval.UnreadAliases) is empty and says why.
        aliases = getattr(self.search, "aliases", None)
        return aliases if aliases is not None else {}

    def _unnamed(self, name, why):
        if why == ANOTHER_YEAR_HELD:
            return Note("another_year", {"act": name})
        if not why and getattr(self._aliases(), "unavailable", ""):
            return Note("act_unchecked", {"act": name})
        return Note("act_not_held", {"act": name})

    @staticmethod
    def _hidden(collection):
        # Copies the owner's one-copy register does not keep are never shown (owner, 10-11 Oct 2026); the register owns the rule.
        suppressed = getattr(collection, "suppressed_positions", None)
        return suppressed() if callable(suppressed) else frozenset()

    @staticmethod
    def _near(collection, text, within):
        """Positions in the meaning index's own order, read deeper only as the page needs."""
        depth, given = 4 * BATCH, set()
        while True:
            ranked = (collection.semantic_many((text,), depth)[0] if within is None
                      else collection.semantic_many_within((text,), depth, within)[0])
            for position in ranked:
                if position not in given:
                    given.add(position)
                    yield position
            if len(ranked) < depth:
                return
            depth *= 4

    @staticmethod
    def _holding_all(collection, text, wanted, within):
        """Positions holding every word wanted, in the word index's own weighing of the words."""
        import numpy as np

        index = collection._word_index()  # the collection's checked word index (retrieval.LocalCollection)
        try:
            found = _holding(index, wanted)
            if found is None or not len(found):
                return []
            if within is not None:
                found = np.intersect1d(found, np.fromiter(within, dtype="int64"), assume_unique=False)
            tokens = [word for word in wanted if word in index.vocab_dict]
            if not tokens:
                return [int(position) for position in found]
            weights = index.get_scores(tokens)[found]
            return [int(found[at]) for at in np.lexsort((found, -weights))]
        except (OSError, RuntimeError, ValueError, KeyError, IndexError) as exc:
            raise SearchUnavailable(f"word search failed: {type(exc).__name__}") from exc

    def _gather(self, collection, kind, ranked, enough, keep, hidden):
        """The search's results gathered into provisions or judgments in the order first met, until `enough` are found: each with
        the hits that found it. Returns them and how many found passages could not be read."""
        units, unread, batch = {}, 0, []

        def take(positions):
            nonlocal unread
            rows = collection.read(positions)
            for position in positions:
                row = rows.get(position)
                if row is None:
                    unread += 1
                    continue
                if keep is not None and not keep(row):
                    continue
                key, ancestry = self._key(collection, kind, position, row)
                if key not in units and len(units) >= enough:
                    continue
                units.setdefault(key, []).append((position, row, ancestry))

        for position in ranked:
            if position in hidden:
                continue
            batch.append(position)
            if len(batch) == BATCH:
                take(batch)
                batch = []
                if len(units) >= enough:
                    break
        else:
            if batch:
                take(batch)
        return list(units.items()), unread

    def _key(self, collection, kind, position, row):
        if kind == JUDGMENT:
            return (JUDGMENT, row["case_id"]), None
        ancestry = self._ancestry(collection, position, row)
        if ancestry is None:
            return (PROVISION, row["act_id"], ("alone", position)), None
        return (PROVISION, row["act_id"], ancestry["segments"][0]["position"]), ancestry

    # ------------------------------------------------------------------------------------------------ provisions

    def _provision_shown(self, collection, hits):
        """A provision a search found, given whole: its opening part, which holds every other part's words. Where that is longer
        than WHOLE and the search found smaller parts of it, those parts instead, with its length. Returns (Shown, notes)."""
        position, row, ancestry = hits[0]
        if ancestry is None:
            alone = {"position": position, "row": row}
            shown = self._show_provision(collection, alone, [alone])
            return shown, [Note("parts_unread", {"label": shown.label})]
        root = ancestry["segments"][0]
        found = {}
        for _, _, chain in hits:
            for segment in (chain or {}).get("segments", ())[1:]:
                found.setdefault(segment["position"], segment)
        size = len(_held_words(root["row"]))
        if size <= WHOLE or not found:
            return self._show_provision(collection, root, [root, *found.values()]), []
        shown = self._show_provision(collection, root, list(found.values()), whole=False, size=size)
        return shown, [Note("provision_in_part", {"label": shown.label, "characters": size})]

    def _show_provision(self, collection, root, segments, whole=True, size=0):
        """A provision's words given under its label, the label the provision's own however it is reached (root: its opening
        part, the label's key)."""
        row = root["row"]
        title = statute_title(str(row.get("act_name") or row.get("act_id") or ""), str(row.get("act_id") or ""))
        section = str(row.get("section_number") or "")
        locator = provision_label("", section) if section else ""
        pieces = tuple(_piece(segment) for segment in _distinct(segments))
        mark = in_force(row) or ""
        facts = {"act_id": row["act_id"], "section": section, "corpus_revision": collection.revision(), "mark": mark}
        label = self._give(PROVISION, (PROVISION, row["act_id"], root["position"]), title, locator, facts, pieces)
        return Shown(label, PROVISION, title, pieces, locator, mark, whole=whole, characters=0 if whole else size)

    def _ancestry(self, collection, position, row):
        """The provision a stored part belongs to; None where its parts cannot be tied while the Acts store answers (the part is
        then given alone and said to be so); the store out of reach stops the request (D490 (1))."""
        try:
            return collection.rank_context(position, row)
        except SearchUnavailable:
            if not self._reachable(PROVISION):
                raise
            return None

    def _acts(self, collection, act):
        """The held Acts a name may be, by its exact name or a checked short name and never another year's Act; or a note."""
        readable, why = instruments_to_read(act, collection.instrument_keys(), self._aliases())
        kept = collection.kept_acts(readable) if readable else ()
        return kept, (None if kept else self._unnamed(act, why))

    def _read_provision(self, act, number):
        collection = self._collection(PROVISION)
        with self._snapshot(collection):
            kept, note = self._acts(collection, act)
            if not kept:
                return Result("provision", notes=(note,))
            shown, notes, reads = [], [], []
            for act_id in kept:
                read = collection.read_provision(act_id, number)
                held_key = "_".join(number.split())
                if read["state"] == "not_held" and held_key != number:
                    # The number as an Act's contents shows a held key (tool 4 shows Schedule_1_part_3 as "Schedule 1 part 3"):
                    # read as that key, exactly.
                    read = collection.read_provision(act_id, held_key)
                reads.append(read)
                if read["state"] == "found" and read["sources"]:
                    segments = read["sources"][0]["context"]["segments"]
                    root = next((each for each in segments if not each["row"].get("parent_chunk_id")), segments[0])
                    shown.append(self._show_provision(collection, root, segments))
        if len(kept) > 1:
            notes.append(Note("several_acts", {"act": act, "acts": len(kept)}))
        for read in reads:
            if read["state"] == "ambiguous":
                notes.append(Note("provision_ambiguous", {"act": act, "number": number,
                                                          "readings": [provision_label("", key) for key in read["candidates"]]}))
        if not shown and all(read["state"] == "not_held" for read in reads):
            notes.append(Note("provision_not_held", {"act": act, "number": number}))
        if any(read["state"] == "unavailable" for read in reads):
            if not self._reachable(PROVISION):
                raise LawUnavailable("The held Acts could not be read", stores=(STORE[PROVISION],))
            # D490 (1): the store answers, so it is this provision of one of the Acts that could not be read; said of it.
            notes.append(Note("record_unreadable", {"tool": "provision", "act": act, "number": number}))
        return Result("provision", tuple(shown), tuple(notes))

    def _contents(self, act):
        collection = self._collection(PROVISION)
        with self._snapshot(collection):
            kept, note = self._acts(collection, act)
            if not kept:
                return Result("contents", notes=(note,))
            contents = []
            for act_id in kept:
                links = collection.act_links(act_id)
                first = next((links["roots"][key] for key in links["order"] if links["roots"].get(key) is not None), None)
                row = collection.read([first]).get(first) if first is not None else None
                title = statute_title(str((row or {}).get("act_name") or act_id), act_id)
                entries = tuple((provision_label("", key), " ".join(str(links["titles"].get(key) or "").split()))
                                for key in links["order"])
                contents.append(Contents(title, entries, in_force(row) or ""))
        notes = (Note("several_acts", {"act": act, "acts": len(kept)}),) if len(kept) > 1 else ()
        return Result("contents", notes=notes, contents=tuple(contents))

    def _referred(self, label):
        unit = self._unit(label, PROVISION)
        if unit is None:
            return Result("referred", notes=(Note("not_given", {"label": label}),))
        collection = self._collection(PROVISION)
        shown, notes = [], []
        with self._snapshot(collection):
            links = collection.act_links(unit.facts["act_id"])
            section = unit.facts["section"]
            for target in links["names"].get(section, {}):
                root = links["roots"].get(target)
                row = collection.read([root]).get(root) if root is not None else None
                if row is None:
                    notes.append(Note("references_unmatched", {"label": unit.label, "count": 1}))
                    continue
                found, said = self._provision_shown(collection, [(root, row, self._ancestry(collection, root, row))])
                shown.append(found)
                notes += said
            unmatched = links["unbound"].get(section, 0)
        if unmatched:
            notes.append(Note("references_unmatched", {"label": unit.label, "count": unmatched}))
        if not shown and not notes:
            notes.append(Note("refers_to_none", {"label": unit.label}))
        return Result("referred", tuple(shown), tuple(notes))

    # ------------------------------------------------------------------------------------------------ judgments

    def _paragraph(self, collection, position, row):
        """The whole paragraph a found passage is part of, where the court's paragraph was stored in several parts; else the
        passage alone, and whether a part could not be read."""
        part, parts = row.get("part"), row.get("parts")
        if not (type(part) is int and type(parts) is int and 1 <= part <= parts) or parts == 1:
            return [(position, row)], False
        span = list(range(position - part + 1, position - part + 1 + parts))
        rows = collection.read(span)
        if all(at in rows and rows[at].get("case_id") == row["case_id"] and rows[at].get("locator") == row.get("locator")
               and rows[at].get("part") == number for number, at in enumerate(span, 1)):
            return [(at, rows[at]) for at in span], False
        return [(position, row)], True

    def _passages_shown(self, collection, key, hits):
        """A judgment on a page of search results (D488): the first of its paragraphs the search found, whole, and how many more of
        its paragraphs the search found; those are read with tool 5. Measured 8 Dec 2026: giving every paragraph found put about
        42,000 characters on a page of 5 judgments, one judgment alone 6 paragraphs and 16,000 characters."""
        position, row, _ = hits[0]
        paragraph, gap = self._paragraph(collection, position, row)
        first = row.get("locator") or position
        others = {hit_row.get("locator") or at for at, hit_row, _ in hits[1:]} - {first}
        size = sum(len(each.get("full_text") or "") for _, each in paragraph)
        if gap or size <= WHOLE or len(paragraph) == 1:
            shown = self._show_judgment(collection, key[1], row, [_passage(at, each) for at, each in paragraph],
                                        found_more=len(others))
            return shown, ([Note("parts_unread", {"label": shown.label})] if gap else [])
        # Longer than a provision is given whole under (D489): the parts of it the search found, in stored order, with its length.
        found = {at for at, _, _ in hits}
        pieces = [_passage(at, each) for at, each in paragraph if at in found]
        shown = self._show_judgment(collection, key[1], row, pieces, found_more=len(others), whole=False, characters=size)
        return shown, [Note("paragraph_in_part", {"label": shown.label, "paragraph": pieces[0].place, "characters": size})]

    def _show_judgment(self, collection, case_id, row, pieces, paragraphs=0, found_more=0, whole=True, characters=0, *, revision=None):
        title = " ".join(str(row.get("case_name") or case_id).split())
        court, year = court_title(str(row.get("court") or "")), str(row.get("year") or "")
        citation = " ".join(str(row.get("citation") or "").split())
        facts = {"case_id": case_id, "corpus_revision": revision if revision is not None else collection.revision(),
                 "court": court, "year": year, "citation": citation}
        label = self._give(JUDGMENT, (JUDGMENT, case_id), title, "", facts, pieces)
        return Shown(label, JUDGMENT, title, tuple(pieces), court=court, year=year, citation=citation, whole=whole,
                     characters=characters, paragraphs=paragraphs, found_more=found_more)

    def _read_whole(self, collection, case_id):
        """Every held passage of one judgment in stored order, grouped into the court's paragraphs, within the call's snapshot."""
        paragraphs = []
        for position, row in collection.judgment_paragraphs(case_id):
            part = row.get("part")
            if paragraphs and type(part) is int and part > 1 and paragraphs[-1][-1][1].get("locator") == row.get("locator"):
                paragraphs[-1].append((position, row))
            else:
                paragraphs.append([(position, row)])
        return paragraphs

    def _judgment(self, label, paragraph, around):
        unit = self._unit(label, JUDGMENT)
        if unit is None:
            return Result("judgment", notes=(Note("not_given", {"label": label}),))
        collection = self._collection(JUDGMENT)
        with self._snapshot(collection):
            paragraphs = self._read_whole(collection, unit.facts["case_id"])
            revision = collection.revision()
        chosen = paragraphs
        if paragraph is not None:
            wanted = paragraph_key(paragraph)
            at = next((index for index, group in enumerate(paragraphs)
                       if wanted and wanted in {paragraph_key(str(group[0][1].get("locator") or "")),
                                                fold(str(group[0][1].get("paragraph_num") or ""))}), None)
            if at is None:
                return Result("judgment", notes=(Note("paragraph_not_held", {"label": unit.label, "paragraph": paragraph}),))
            chosen = paragraphs[max(0, at - around):at + around + 1]
        pieces = [_passage(position, row) for group in chosen for position, row in group]
        shown = self._show_judgment(collection, unit.facts["case_id"], paragraphs[0][0][1], pieces, len(paragraphs), revision=revision)
        return Result("judgment", (shown,))

    def _with_treatment(self, result):
        """Attach verified later sources to primary judgment passages (D491)."""
        targets = {shown.label: self._unit(shown.label, JUDGMENT).facts
                   for shown in result.shown if shown.kind == JUDGMENT and shown.pieces}
        if not targets:
            return result
        collection = self._collection(JUDGMENT)
        manifest, revision, resolved = None, None, {}
        if self.cases is not None:
            try:
                with self._snapshot(collection):
                    revision = collection.revision()
                    if not revision or any(facts["corpus_revision"] != revision for facts in targets.values()):
                        raise LawUnavailable("The judgment store changed during the request", stores=(STORE[JUDGMENT],))
                    case_ids = tuple(dict.fromkeys(facts["case_id"] for facts in targets.values()))
                    try:
                        manifest, indexed = self.cases.adverse_treatments(case_ids, collection.judgment_case_ids())
                    except IndexUnavailable:
                        indexed = {}
                    later_rows = {}
                    for label, facts in targets.items():
                        records = indexed.get(facts["case_id"])
                        if records is None:
                            continue
                        sources = [self._treatment_source(collection, later_rows, facts, *record) for record in records]
                        resolved[label] = [source for source in sources if source is not None], len(records)
            except SearchUnavailable as exc:
                if not self._reachable(JUDGMENT):
                    raise LawUnavailable("The held judgments could not be read", stores=(STORE[JUDGMENT],)) from exc
                manifest, resolved = None, {}
        shown, notes = [], list(result.notes)
        for item in result.shown:
            if item.label not in targets:
                shown.append(item)
                continue
            sources, expected = resolved.get(item.label, ((), None))
            checked = len(sources) == expected
            if not checked:
                notes.append(Note("treatment_unchecked", {"label": item.label}))
            treatments = self._show_treatments(collection, sources, revision)
            shown.append(replace(item, treatment_checked=checked, adverse_treatments=treatments))
        return replace(result, shown=tuple(shown), notes=tuple(notes), treatment_index=manifest)

    def _show_treatments(self, collection, sources, revision):
        return tuple(Treatment(verb, self._show_judgment(collection, source_id, passages[0][1],
                                     [_passage(at, row) for at, row in passages], revision=revision))
                     for source_id, verb, passages in sources)

    def _treatment_source(self, collection, later_rows, target, source_id, verb, span):
        if (source_id == target["case_id"]
                or not all(isinstance(value, str) and value.strip() for value in (source_id, verb, span))):
            return None
        excerpt = " ".join(span.split())
        if not re.search(rf"(?<!\w){re.escape(verb)}(?!\w)", excerpt, re.IGNORECASE):
            return None
        if source_id not in later_rows:
            try:
                later_rows[source_id] = collection.judgment_paragraphs(source_id)
            except SearchUnavailable:
                if not self._reachable(JUDGMENT):
                    raise
                later_rows[source_id] = []
        passages = _treatment_passages(later_rows[source_id], excerpt)
        if passages:
            year, later_year = target["year"], str(passages[0][1].get("year") or "")
            if year.isdecimal() and later_year.isdecimal() and int(later_year) < int(year):
                return None
            return source_id, verb, passages
        return None

    def _citing_judgments(self, label, count, skip):
        tool = "citing_judgments"
        target = self._unit(label, JUDGMENT)
        if target is None:
            return Result(tool, notes=(Note("not_given", {"label": label}),))
        collection = self._collection(JUDGMENT)
        with self._snapshot(collection):
            revision = collection.revision()
            if not revision or revision != target.facts["corpus_revision"]:
                raise LawUnavailable("The judgment store changed during the request", stores=(STORE[JUDGMENT],))
            held_case_ids = collection.judgment_case_ids()
            try:
                if self.citing_index is None:
                    raise CitingIndexUnavailable("The citing index is absent")
                page = self.citing_index.page(target.facts["case_id"], revision, count=count, skip=skip)
            except CitingIndexUnavailable:
                return Result(tool, notes=(Note("citing_unchecked", {"label": target.label}),))
            matched = self._checked_citing_rows(collection, page.links, target.facts["case_id"], held_case_ids)
            fingerprint, treatments = self._citing_treatments(collection, matched, target.facts, held_case_ids)

        notes, shown = [], []
        if page.ambiguous:
            notes.append(Note("citing_ambiguous", {"label": target.label, "count": page.ambiguous}))
        if len(matched) != len(page.links):
            notes.append(Note("citing_passages_unread", {"label": target.label, "count": len(page.links) - len(matched)}))
        if not page.links and not page.ambiguous:
            notes.append(Note("nothing_found", {"kind": tool, "label": target.label, "skip": skip}))
        for link, row in matched:
            item = self._show_judgment(collection, link.case_id, row, [_passage(link.position, row)], revision=revision)
            records = treatments.get(link.case_id)
            checked = records is not None and all(record is not None for record in records)
            if not checked:
                notes.append(Note("citing_treatment_unchecked", {"label": item.label, "target": target.label}))
            sources = self._show_treatments(collection, (record for record in records or () if record is not None), revision)
            shown.append(replace(item, citing=CitingEvidence(link.decided_on, checked, sources)))
        return Result(tool, tuple(shown), tuple(notes), more=(JUDGMENT,) if page.more else (),
                      citing_index=page.fingerprint, citing_treatment_index=fingerprint)

    @staticmethod
    def _checked_citing_rows(collection, links, target_id, held_case_ids):
        rows = collection.read([link.position for link in links])
        checked = []
        for link in links:
            row = rows.get(link.position)
            if not row or row["case_id"] != link.case_id or row["chunk_id"] != link.chunk_id:
                continue
            try:
                exact, _ = citation_targets(row, held_case_ids)
            except CitingIndexUnavailable:
                continue
            if target_id in exact:
                checked.append((link, row))
        return checked

    def _citing_treatments(self, collection, matched, target, held_case_ids):
        if not matched or self.cases is None:
            return None, {}
        try:
            fingerprint, records = self.cases.recorded_treatments((target["case_id"],), held_case_ids)
        except IndexUnavailable:
            return None, {}
        sources = {link.case_id: [] for link, _ in matched}
        later_rows = {}
        for source_id, verb, excerpt in records[target["case_id"]]:
            if source_id in sources:
                sources[source_id].append(self._treatment_source(collection, later_rows, target, source_id, verb, excerpt))
        return fingerprint, sources

    def _find(self, asked):
        what = next(iter(asked))
        value = asked[what]
        if self.cases is None:
            return Result("find_judgment", notes=(Note("cases_unchecked", dict(asked)),))
        try:
            if what == "citation":
                recognised = find_reporter_citations(value)
                if not recognised:
                    return Result("find_judgment", notes=(Note("citation_not_read", {"citation": value}),))
                keys = tuple(dict.fromkeys(key for citation in recognised for key in citation.keys))
                cases = [judgment["case_id"] for judgment in held_judgments(keys, self.cases)]
            else:
                cases = self._named(_name_key(value))
        except IndexUnavailable:
            return Result("find_judgment", notes=(Note("cases_unchecked", dict(asked)),))
        if not cases:
            return Result("find_judgment", notes=(Note("case_not_held", dict(asked)),))
        collection = self._collection(JUDGMENT)
        shown, notes = [], []
        with self._snapshot(collection):
            for case_id in cases:
                try:
                    paragraphs = self._read_whole(collection, case_id)
                except SearchUnavailable:
                    if not self._reachable(JUDGMENT):
                        raise
                    notes.append(Note("case_unreadable", {"case": case_id}))
                    continue
                shown.append(self._show_judgment(collection, case_id, paragraphs[0][0][1], [], len(paragraphs)))
        return Result("find_judgment", tuple(shown), tuple(notes))

    def _named(self, key):
        """The held judgments whose recorded name, or recorded parties as "A v B", is exactly this key (the case index's own
        records); worked out once for the library's index."""
        if not key:
            return []
        if self._names is None:
            con = self.cases._connect()  # the index's own checked opening (citations.CaseIdentityIndex)
            try:
                names = {}
                for case_id, title, petitioner, respondent in con.execute(
                        "select case_id, title, petitioner, respondent from cases order by case_id"):
                    for name in (title, f"{petitioner} v {respondent}" if petitioner and respondent else ""):
                        found = _name_key(name or "")
                        if found and case_id not in names.setdefault(found, []):
                            names[found].append(case_id)
            except sqlite3.Error as exc:
                raise IndexUnavailable("the case names could not be read") from exc
            finally:
                con.close()
            self._names = names
        return list(self._names.get(key, ()))

    def _case_manifest(self):
        if self.cases is None:
            return None
        try:
            con = self.cases._connect()
        except IndexUnavailable:
            return None
        try:
            identity = dict(con.execute("select key, value from identity"))
        except sqlite3.Error:
            return None
        finally:
            con.close()
        return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
