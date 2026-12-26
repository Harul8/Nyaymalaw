"""The list of the papers: H97 (docs/step-4/cr_build_brief_step4.md, CR-28).

It goes by paper and not by file, because one file often holds several. Code knows what a file is called, when it came and how many pages it has. What stands
in it the lead says while it works, and the advocate can put that right. NM finds its way by the list and rests no point on it: no entry has a label.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from itertools import groupby
from typing import Any

from nm.matter_store.cards import H97, PUT_RIGHT
from nm.matter_store.shared import Answer, Shared, moment_now, refused, stamp
from nm.paper_reader import without_hidden
from nm.shared import labels
from nm.shared.failures import Failure

_SAID = (*PUT_RIGHT, "missing")
Entry = dict[str, Any]


class PaperList(Shared):
    def _paper_list_commands(self) -> None:
        self.list_papers = self._writes(H97, "list_papers", self._list_papers)
        self.correct_paper = self._writes(H97, "correct_paper", self._correct_paper)

    def _list_papers(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, step: str, expected_revision: int, papers: list[Entry]) -> Answer:
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]

        def keep() -> Answer:
            if not self._holds(row, hold):
                return {"saved": "no"}
            if row["purpose"] != "ordinary":
                raise Failure("handover.refused", kind="StandingScope")
            before = self._paper_entries(db, matter)
            listing = _Listing(before, {one.get("entry") for one in papers}, _Pages(self, db, account, matter))
            for one in papers:
                (listing.drop if one.get("dropped") else listing.take)(one)
            changed = [number for number, entry in listing.now.items() if entry != before.get(number)]
            for number in changed:
                self._write_down(db, matter, number, before.get(number), listing.now[number] | {"revision": expected_revision}, turn)
            if changed:
                self._next_change(db, matter)
            return {"saved": "yes", "kept": listing.kept, "gone": listing.gone, "left_out": listing.told}
        return self._once(db, matter, turn, step, "papers", keep)

    def _correct_paper(self, db: sqlite3.Connection, *, account: str, matter: str, entry: int, **given: str | None) -> Answer:
        """What the advocate puts right is theirs from then on. The answer names none of it, because receipts are not locked."""
        self._owned(db, account, matter)
        before = self._paper_entries(db, matter).get(entry)
        if before is None:
            raise Failure("access.not_yours", kind="NotFound")
        written = {name: _on_one_line(words) for name, words in given.items() if words is not None}
        if not written or written.get("what") == "":
            raise refused("H97 correct_paper", "what", "nothing is put right, or the paper is left without a word of what it is",
                          "Give the words that should stand there.")
        now = {name: words for name, words in (before | written).items() if name not in written or words}
        self._write_down(db, matter, entry, before, now | {"corrected": [name for name in PUT_RIGHT if name in written or name in before.get("corrected", ())],
                                                           "dropped": False, "revision": self._inbox_revision(db, matter)}, None)
        self._next_change(db, matter)
        return {"corrected": "yes"}

    def _write_down(self, db: sqlite3.Connection, matter: str, number: int, before: Entry | None, entry: Entry, turn: str | None) -> None:
        """A new version of an entry. The earlier one stays."""
        version = before["version"] + 1 if before else 1
        item = json.dumps({name: value for name, value in entry.items() if name != "version"}, ensure_ascii=False)
        db.execute("INSERT INTO paper_list VALUES (?,?,?,?,?,?,?)",
                   (matter, number, version, turn, self._lock(item, matter, "listed", number, version), moment_now(), stamp()))

    def _paper_entries(self, db: sqlite3.Connection, matter: str, belongs: Callable[[int], bool] = lambda number: True) -> dict[int, Entry]:
        """The latest version of each entry, by its number; for a later reading, of those that were there by then."""
        found = {}
        for row in db.execute("SELECT number,version,item FROM paper_list WHERE matter=? ORDER BY number,version", (matter,)):
            entry = json.loads(self._unlock(row["item"], matter, "listed", row["number"], row["version"]))
            if belongs(entry["revision"]):
                found[row["number"]] = entry | {"version": row["version"]}
        return found

    def _listed(self, db: sqlite3.Connection, matter: str, papers: list[dict[str, Any]], belongs: Callable[[int], bool]) -> Answer | None:
        """The list as it stands. None, where nothing is known that the pages do not show: a matter from before there was a list looks as it did until the
        lead has made one."""
        entries = {number: entry for number, entry in self._paper_entries(db, matter, belongs).items() if not entry["dropped"]}
        if not entries and not any("name" in one or "again" in one for one in papers):
            return None
        newest = self._newest_messages(db, matter, belongs)
        files = [_a_file(one, newest, belongs) for one in papers]
        length, new = {one["file"]: one["pages"] for one in files}, {one["file"] for one in files if "new" in one}
        rows = [{"entry": number, "places": places, **{name: entry[name] for name in (*_SAID, "corrected") if name in entry}}
                for number, entry in entries.items() if (places := _places(entry, length))]
        covered = {(part["file"], page) for one in rows for part in one["places"] for page in range(part["first"], part["last"] + 1)}
        for file, pages in length.items():
            for taken, run in groupby(range(1, pages + 1), lambda page, file=file: (file, page) in covered):
                if not taken:
                    left = list(run)
                    rows.append({"places": [{"file": file, "first": left[0], "last": left[-1]}]})
        rows.sort(key=lambda one: (one["places"][0]["file"], one["places"][0]["first"], one.get("entry", 0)))
        return {"files": files, "papers": [one | ({"new": True} if any(part["file"] in new for part in one["places"]) else {}) for one in rows]}

    @staticmethod
    def _newest_messages(db: sqlite3.Connection, matter: str, belongs: Callable[[int], bool]) -> set[int]:
        """The advocate's newest message, with those of the same piece of work: a word that joins it does not make its papers older."""
        said = [(row["number"], row["turn"]) for row in db.execute("SELECT number,turn FROM entry WHERE matter=? AND whose='message' ORDER BY number", (matter,))
                if belongs(row["number"])]
        return {number for number, turn in said if turn == said[-1][1]}


class _Listing:
    """The list while the lead adds to it, and what it is told of that. Each paper is taken by itself, and nothing is refused for its form: what cannot be
    listed as it was given is left out. What the advocate put right stays as they wrote it."""

    def __init__(self, entries: dict[int, Entry], named: set[int | None], pages: _Pages):
        self.now, self.kept, self.gone, self.told = dict(entries), [], [], []
        self._pages, self._last = pages, max(entries, default=0)
        #: Several papers can stand on the same pages, so an entry is the same for only one of those that are given together.
        self._spoken_for = named & entries.keys()

    def _there(self, one: Entry, ends: tuple[str, str] | None) -> int | None:
        """The entry that this is about: the one it names, or else the one that stands on the same pages."""
        if one.get("entry") in self.now:
            return one["entry"]
        return next((number for number, entry in self.now.items()
                     if number not in self._spoken_for and not entry["dropped"] and (entry["first"], entry["last"]) == ends), None)

    def _ends(self, one: Entry) -> tuple[tuple[str, str] | None, str]:
        """The first and the last page of a paper, whichever was given first; and the page that is not there, as it was given."""
        ends = []
        for given, which in ((one["first"], 0), (one.get("last") or one["first"], -1)):
            page, called = self._pages.named(given, which)
            if page is None:
                return None, called
            ends.append(page)
        ends.sort(key=lambda page: (page.number, int(page.place)))
        return (str(ends[0]), str(ends[1])), ""

    def drop(self, one: Entry) -> None:
        number = self._there(one, self._ends(one)[0])
        if number is None:
            self.told.append("What is to go was not found in the list, so nothing went.")
        elif self.now[number].get("corrected"):
            self.told.append(f"The advocate has corrected entry {number}, so it stays in the list.")
        else:
            self.gone.append(number)
            self.now[number] = self.now[number] | {"dropped": True}

    def take(self, one: Entry) -> None:
        ends, not_there = self._ends(one)
        if ends is None:
            self.told.append(f"{not_there} is no page of the advocate's papers, so what you gave for it is not in the list." if not_there else
                             "One paper came without the label of its first page, so it is not in the list.")
            return
        said = {name: words for name in _SAID if (words := _on_one_line(labels.left_out(one.get(name) or "")))}
        if "what" not in said:
            self.told.append(f"What you gave for {ends[0]} does not say what it is, so it is not in the list.")
            return
        number = self._there(one, ends)
        if number is None:
            number = self._last = self._last + 1
        if one.get("entry") and one["entry"] != number:
            self.told.append(f"There is no entry {one['entry']}, so what you gave for it is entry {number}.")
        self._spoken_for.add(number)
        self.kept.append(number)
        had = self.now.get(number, {})
        theirs = had.get("corrected", [])
        if stays := [PUT_RIGHT[name] for name in theirs if name in said and said[name] != had.get(name)]:
            self.told.append(f"In entry {number} the advocate put right {', '.join(stays)}. That stays as they wrote it.")
        self.now[number] = {name: words for name, words in said.items() if name not in theirs} | {
            "first": ends[0], "last": ends[1], "dropped": False, **{name: had[name] for name in (*theirs, "corrected", "version", "revision") if name in had}}


class _Pages:
    """The pages of the advocate's papers, by their labels. Each file is looked up once."""

    def __init__(self, store: Any, db: sqlite3.Connection, account: str, matter: str):
        self._store, self._db, self._account, self._matter = store, db, account, matter
        self._many: dict[int, int] = {}

    def _in(self, file: int) -> int:
        """How many pages a file has."""
        if file not in self._many:
            row = self._db.execute("SELECT id,packet FROM paper_intake WHERE account=? AND matter=? AND state='submitted' AND order_no=?",
                                   (self._account, self._matter, file)).fetchone()
            self._many[file] = len(json.loads(self._store._unlock(row["packet"], self._account, self._matter, row["id"], "evidence"))["pages"]) if row else 0
        return self._many[file]

    def named(self, given: str, which: int) -> tuple[labels.Label | None, str]:
        """The page that these words name by its label, the first or the last of them, if it is there; and what to call it to the lead."""
        found = [one for one in map(labels.read, labels.named_in(given)) if one.kind == "D"]
        if not found:
            return None, _on_one_line(given)[:80]
        page = found[which]
        return page if int(page.place) <= self._in(page.number) else None, str(page)


def _on_one_line(words: str) -> str:
    return " ".join(without_hidden(words).split())


def _places(entry: Entry, length: dict[int, int]) -> list[dict[str, int]]:
    """Where a paper stands, file by file. Nothing, where one of its ends is not there."""
    first, last = labels.read(entry["first"]), labels.read(entry["last"])
    return [{"file": file, "first": int(first.place) if file == first.number else 1, "last": int(last.place) if file == last.number else length[file]}
            for file in range(first.number, last.number + 1)] if {first.number, last.number} <= length.keys() else []


def _a_file(one: dict[str, Any], newest: set[int], belongs: Callable[[int], bool]) -> dict[str, Any]:
    """What code knows of a file."""
    came = one.get("submitted_revision")
    again = [{"came": time["revision"], **({"name": time["name"]} if "name" in time else {})} for time in one.get("again", ()) if belongs(time["revision"])]
    unread = [place for place, page in enumerate(one["pages"], 1) if page["status"] == "unread" and "waiting" not in page]
    return {"file": one["number"], **({"name": one["name"]} if "name" in one else {}), "pages": len(one["pages"]),
            **({"recording": True} if "start_frame" in one["pages"][0] else {}), **({"came": came} if came else {}),
            **({"again": again} if again else {}), **({"unread": unread} if unread else {}), **({"new": True} if came in newest else {})}
