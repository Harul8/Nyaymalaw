"""The account that NM keeps of each issue, from one message to the next: H92 (docs/01_requirements.md, Appendix C, CR-12)."""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from nm.matter_store.cards import H92, PAPER_FAILURES, STAYS_OPEN
from nm.matter_store.shared import Answer, Shared, moment_now, stamp
from nm.shared import labels
from nm.shared.failures import Failure


class Issues(Shared):
    def _issue_commands(self) -> None:
        self.keep_account = self._writes(H92, "keep_account", self._keep_account)
        self.account_of_issues = self._reads(H92, "account_of_issues", self._account_of_issues)

    def _keep_account(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, step: str, expected_revision: int,
                      entries: list[dict[str, Any]]) -> Answer:
        """Each entry is added or corrected by itself, and nothing is refused for its form: what cannot be kept as it was given is left out,
        and the lead is told. With what each one rests on goes how that stood when it was written, which shows later that it has changed."""
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]

        def keep() -> Answer:
            if not self._holds(row, hold):
                return {"saved": "no"}
            if row["purpose"] != "ordinary":
                raise Failure("handover.refused", kind="StandingScope")
            before, left_out, kept, given = self._entries(db, matter), [], [], {}
            says = {self._says(db, matter, entry): number for number, entry in before.items() if not entry["dropped"]}
            last = max(before, default=0)
            for one in entries:
                if not one["words"].strip():
                    left_out.append("One entry had no words, so it was not kept.")
                    continue
                # The same words on the same issue are that entry again, though the lead did not give its number.
                named, says_this = one.get("entry"), self._says(db, matter, one)
                same = says.get(says_this)
                number = named if named in before else same or (last := last + 1)
                if named and number not in (named, same):
                    left_out.append(f"There is no entry {named}, so what you gave for it is entry {number}.")
                kept.append(number)
                if number == same and number != named and self._adds_nothing(one, given.get(number) or before[number]):
                    continue
                given[number], says[says_this] = one, number
            versions = {number: entry["version"] for number, entry in before.items()}
            versions |= {number: versions.get(number, 0) + 1 for number in given}
            now = _Now(self, db, account, matter, turn)
            for number, one in given.items():
                its_law = _law_of(one)
                sources = {label: now.mark(label) for label in (*one["sources"], *(part["source"] for part in its_law))}
                rests_on = [other for other in one.get("rests_on") or [] if other != number]
                left_out += [f"{label} stands for nothing in this matter, so entry {number} does not name it." for label, mark in sources.items() if mark is None]
                # CR-23: words that do not stand where they are said to are not kept, and neither is the line on them.
                named = [part for part in its_law if sources[part["source"]] is not None]
                law = [part for part in named if self._written_in(db, matter, part["source"], part["exact"])]
                left_out += [f"NM did not find in {part['source']} the words that you gave as its own, so entry {number} was kept without them. Copy them exactly."
                             for part in named if part not in law]
                left_out += [f"There is no entry {other}, so entry {number} does not rest on it." for other in rests_on if other not in versions]
                item = {name: one[name].strip() for name in ("issue", "kind", "words", "stands") if one.get(name)} | {
                    "revision": expected_revision, "dropped": bool(one.get("dropped")),
                    "sources": {label: mark for label, mark in sources.items() if mark is not None},
                    "rests_on": {str(other): versions[other] for other in rests_on if other in versions}, **({"law": law} if law else {})}
                db.execute("INSERT INTO issue_account VALUES (?,?,?,?,?,?,?)",
                           (matter, number, versions[number], turn, self._lock(json.dumps(item, ensure_ascii=False), matter, "issue", number, versions[number]),
                            moment_now(), stamp()))
            again = now.look_again(self._entries(db, matter))
            return {"saved": "yes", "kept": kept, "left_out": left_out, "look_again": [{"entry": number, "why": why} for number, why in again.items() if why]}
        return self._once(db, matter, turn, step, "account", keep)

    def _account_of_issues(self, db: sqlite3.Connection, *, account: str, turn: str, library: str | None = None) -> Answer:
        matter = self._owned_turn(db, account, turn)["matter"]
        entries, now = self._entries(db, matter, before=turn), _Now(self, db, account, matter, turn, library)
        again, found = now.look_again(entries), []
        for number, entry in entries.items():
            if entry["dropped"]:
                continue
            own, rehearsed = ([label for label in entry["sources"] if of(label)] for of in (now.is_own, now.is_rehearsed))
            found.append({"entry": number, "issue": self._issue_as_known(db, matter, entry["issue"]), "sources": list(entry["sources"]),
                          "rests_on": [int(other) for other in entry["rests_on"]],
                          **{name: entry[name] for name in ("kind", "words", "stands", "law") if name in entry},
                          **({"own": own} if own else {}), **({"rehearsed": rehearsed} if rehearsed else {}),
                          **({"look_again": again[number]} if again[number] else {})})
        missed = self._missed_before(db, matter, turn)
        return {"entries": found, "next": max(entries, default=0) + 1, **({"not_found": missed} if missed else {})}

    def _entries(self, db: sqlite3.Connection, matter: str, before: str = "") -> dict[int, dict[str, Any]]:
        """The latest version of each entry, by its number; of those that an earlier turn left, where one is named."""
        return {row["number"]: {**json.loads(self._unlock(row["item"], matter, "issue", row["number"], row["version"])), "version": row["version"]}
                for row in db.execute("SELECT number,version,item FROM issue_account WHERE matter=? AND turn<>? ORDER BY number,version", (matter, before))}

    def _says(self, db: sqlite3.Connection, matter: str, entry: dict[str, Any]) -> tuple[str, str]:
        return tuple(" ".join(one.split()).casefold() for one in (self._issue_as_known(db, matter, entry["issue"]), entry["words"]))

    @staticmethod
    def _adds_nothing(one: dict[str, Any], kept: dict[str, Any]) -> bool:
        """Whether an entry given again says no more of itself than the one that is kept: the same standing, resting on the same."""
        return (one["kind"].strip(), (one.get("stands") or "").strip(), bool(one.get("dropped"))) == (
            kept["kind"].strip(), (kept.get("stands") or "").strip(), bool(kept.get("dropped"))) and set(one["sources"]) <= set(kept["sources"]) and (
            {str(other) for other in one.get("rests_on") or []} <= {str(other) for other in kept.get("rests_on") or []}) and (
            all(any(part.items() <= other.items() for other in _law_of(kept)) for part in _law_of(one)))

    def _issue_as_known(self, db: sqlite3.Connection, matter: str, issue: str) -> str:
        """The issue by its label and its present name, where the board has it, and otherwise as the lead named it."""
        named = labels.read(issue)
        row = {"number": named.number} if named and named.kind == "X" else db.execute(
            "SELECT number FROM dispute WHERE matter=? AND named=?", (matter, self._key.fingerprint(matter, "X", " ".join(issue.split())))).fetchone()
        found = self._a_dispute(db, matter, labels.Label("X", row["number"])) if row else None
        return f"[X{row['number']}] {found['words']}" if found else issue


def _law_of(entry: dict[str, Any]) -> list[dict[str, str]]:
    """The law that an entry gives in its own words, each with its place, and with the line on what it decides where there is one."""
    return [{"source": part["source"].strip(), "exact": part["exact"].strip(), **({"own_reading": line} if (line := (part.get("own_reading") or "").strip()) else {})}
            for part in entry.get("law") or []]


class _Now:
    """What the entries rest on, as it stands now. Each source is looked up once, and each paper is opened once for all its pages."""

    def __init__(self, store: Any, db: sqlite3.Connection, account: str, matter: str, turn: str, library: str | None = None):
        self._store, self._db, self._account, self._matter, self._turn, self._library = store, db, account, matter, turn, library
        self._found: dict[str, Answer | None] = {}
        self._papers: dict[int, dict[str, Answer]] = {}
        self._questions = store._stand(db, matter)
        self._revision = store._inbox_revision(db, matter)

    def _source(self, label: str) -> Answer | None:
        """What a label stands for. Nothing, where it stands for nothing; no words, where it cannot be opened just now."""
        if label not in self._found:
            one = labels.read(label)
            try:
                self._found[label] = one and (self._pages(one.number).get(label) if one.kind == "D" else self._store._stands_for(self._db, self._matter, label))
            except Failure as failure:
                if failure.code not in PAPER_FAILURES:
                    raise
                self._found[label] = {"words": ""}
        return self._found[label]

    def _pages(self, number: int) -> dict[str, Answer]:
        """What each page of a paper says, by its label."""
        if number not in self._papers:
            row = self._db.execute("SELECT id,account,packet FROM paper_intake WHERE matter=? AND state='submitted' AND order_no=?",
                                   (self._matter, number)).fetchone()
            pages = self._store._current_paper(row, row["account"], self._matter)["pages"] if row else ()
            self._papers[number] = {page["anchor"]: self._store._page_words(page) for page in pages}
        return self._papers[number]

    def is_own(self, label: str) -> bool:
        return (self._source(label) or {}).get("points_to") in ("NM's reply", "NM's question")

    def is_rehearsed(self, label: str) -> bool:
        """Whether the advocate said it in a rehearsal (CR-16), as far as code can tell."""
        return "rehearsed" in (self._source(label) or {})

    def mark(self, label: str) -> str | None:
        """What a source says, as a fingerprint: another one later shows that it was read again and says something else."""
        found = self._source(label)
        return found and self._store._key.fingerprint(self._matter, "rests on", label, found["words"], (found.get("translation") or {}).get("english") or "")

    def look_again(self, entries: dict[int, dict[str, Any]]) -> dict[int, list[str]]:
        """CR-12: for each entry, what it rests on that has changed since it was written, by itself or through another entry. What that means for
        it is for the lead to say."""
        why: dict[int, list[str]] = {}

        def reasons(number: int) -> list[str]:
            if number not in why:
                why[number] = []  # Two that rest on each other end here.
                entry = entries[number]
                if not entry["dropped"]:
                    why[number] += [said for label, mark in entry["sources"].items() if (said := self._changed(label, mark, entry["revision"]))]
                    for other, version in entry["rests_on"].items():
                        its = entries.get(int(other))
                        if its and its["version"] != version:
                            why[number].append(f"entry {other} has been {'dropped' if its['dropped'] else 'corrected'} since")
                        elif its and reasons(int(other)):
                            why[number].append(f"entry {other}, on which it rests, needs another look")
            return why[number]
        return {number: reasons(number) for number in entries}

    def _changed(self, label: str, mark: str, revision: int) -> str | None:
        found = self._source(label)
        asked = self._questions.get(labels.read(label).number, {}) if label[0] == "M" else {}
        if self.mark(label) != mark:
            return f"[{label}] reads differently now" if found and found["words"] else f"[{label}] cannot be opened just now"
        if (answer := asked.get("answer") or 0) > revision:
            return (f"[{label}] is still open: {asked['stands']} [M{answer}]" if asked["stands"] in STAYS_OPEN
                    else f"[{label}] has been answered since, in [M{answer}]")
        if found.get("historical") or label[0] == "C" and not self._store._calculation_current(
                self._db, account=self._account, matter=self._matter, turn=self._turn, revision=self._revision, label=label)["current"]:
            return f"[{label}] is no longer current"
        return f"[{label}] is from an earlier edition of the library" if label[0] in "PJ" and self._library and found["library"] != self._library else None
