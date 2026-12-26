"""What is shown before its independent reading, and that reading when it comes: H93 (docs/01_requirements.md, Appendix C, CR-17).

The reading is a turn of its own. So it waits in line, is stopped and taken up again, and comes through a crash as other work does, and nothing
that the advocate writes meanwhile waits for it."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from typing import Any

from nm.matter_store.cards import H93, SHOWN_FIRST
from nm.matter_store.shared import Answer, Shared
from nm.shared import identifiers, labels
from nm.shared.failures import Failure
from nm.shared.projection import part_taken, projection_text

#: What a reply says of the matter as a whole. The board takes all of it from the latest reply that gives any.
SITUATION = ("stage", "urgent", "next", "missing")


class Later(Shared):
    def _later_commands(self) -> None:
        self.show_first = self._writes(H93, "show_first", self._show_first)
        self.to_read = self._reads(H93, "to_read", self._to_read)

    # ------------------------------------------------------------------------------------------------------ what is shown first ---

    def _show_first(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, step: str, expected_revision: int, words: str, form: str,
                    questions: list[dict[str, str]] | None = None, lines: list[dict[str, str]] | None = None, reopens: str | None = None,
                    conflict: str | None = None, beside: str | None = None, projection: dict | None = None, **made: Any) -> Answer:
        row = self._owned_turn(db, account, turn)
        matter, own = row["matter"], self._later_of(db, turn)
        round_ = int(step.rsplit("/", 1)[1])
        if own and (had := next((one for one in own if one["round"] == round_), None)):
            return {"saved": "yes", "state": row["state"], "entry": f"M{had['entry']}"}
        if self._missing_revision(db, matter):
            raise Failure("handover.refused", kind="MissingRevision")
        if not self._holds(row, hold):
            return {"saved": "no", "state": row["state"]}
        if self._moved_on(db, row, expected_revision):
            return {"saved": "no", "state": "running", "stale": "yes"}
        if self._must_wait(db, matter, form, words, projection):
            return {"saved": "no", "state": "running", "waits": "yes"}
        self._validate_projection(db, row, expected_revision, words, form, projection)
        rehearsal = part_taken(projection)
        if form == "question" and not rehearsal and (before := self._asked_before(db, matter, words, expected_revision, reopens, conflict)):
            return {"saved": "no", "state": "running", "repeat": f"M{before}"}
        saved = self._save_reply(db, account=account, turn=turn, hold=hold, expected_revision=expected_revision, words=words, form=form,
                                 question=form == "question", projection=projection, own={"round": round_, "beside": beside} if own else None, **made)
        if saved["saved"] != "yes":
            return saved
        number = labels.read(saved["entry"]).number
        if form == "question" and not rehearsal:
            self._asks_again(db, matter, number, words)
        before = [] if own else self._unreviewed(db, matter, number)
        asked, _ = self._ask(db, matter, turn, questions or [], rehearsal, lines=lines, instructions=made["instructions"], models=made["models"])
        if not own:
            reading = identifiers.new("turn")
            self._start_turn(db, reading, matter, account, number, purpose="standing", effort=row["effort"])
            self._read_later(db, matter, number, reading, 1, expected_revision, beside=beside)
        db.execute("UPDATE later_reading SET together=? WHERE matter=? AND entry=?", (json.dumps([*before, *asked]), matter, number))
        return saved

    def _must_wait(self, db: sqlite3.Connection, matter: str, form: str, words: str, projection: dict | None) -> bool:
        """Whether code is certain that a reply has to be read before it is shown, whatever the lead says of it: it rests on more than the
        messages and papers, or it changes an issue, a last day or the urgent line on the board. So does what was looked for in the law and not
        found (CR-20)."""
        board = projection or {}
        if form not in SHOWN_FIRST or any(board.get(name) for name in ("issues", "comparison", "draft", "not_found")):
            return True
        if any(label[0] not in "DM" for point in labels.cited_in(words + "\n\n" + projection_text(projection)) for label in (*point.labels, *point.misread)):
            return True
        if board.get("last_days") is not None and board["last_days"] != self._days_on_board(db, matter):
            return True
        now = self._situation(db, matter, lambda _: False) or {}
        return any(board.get(name) is not None for name in SITUATION) and (board.get("urgent") or "") != (now.get("urgent") or "")

    def _days_on_board(self, db: sqlite3.Connection, matter: str) -> list[dict]:
        """The last days of the whole matter as the latest reply that gave them has them."""
        for one in db.execute("SELECT number,projection FROM reply WHERE matter=? AND projection IS NOT NULL ORDER BY number DESC", (matter,)):
            given = json.loads(self._unlock(one["projection"], matter, "reply", one["number"], "projection")).get("last_days")
            if given is not None:
                return given
        return []

    # ------------------------------------------------------------------------------------------------------- its later reading ---

    def _read_later(self, db: sqlite3.Connection, matter: str, number: int, turn: str, round_: int, revision: int, *, beside: str | None = None,
                    receipt: str | None = None) -> None:
        """Keeps that this turn reads an entry in this round, or that it was read before it was shown, where there is a receipt."""
        db.execute("INSERT INTO later_reading VALUES (?,?,?,?,?,?,?,?,?)",
                   (matter, number, turn, round_, revision, "[]", self._lock(beside or "", matter, "later reading", number), receipt,
                    self._next_change(db, matter)))

    @staticmethod
    def _later_of(db: sqlite3.Connection, turn: str) -> list[sqlite3.Row]:
        """What a later reading reads, in its order; nothing, for any other turn."""
        return db.execute("SELECT * FROM later_reading WHERE turn=? ORDER BY round", (turn,)).fetchall()

    def _to_read(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int) -> Answer:
        row = self._owned_turn(db, account, turn)
        matter, shown = row["matter"], self._later_of(db, turn)
        if not shown:
            return {}
        if not self._holds(row, hold):
            raise Failure("access.not_yours", kind="NotHeld")
        return {"revision": shown[0]["revision"], "held": len(self._held_rounds(db, matter, turn, upto=shown[-1]["round"] + 1)),
                "shown": [self._as_kept(db, matter, one) for one in shown]}

    def _as_kept(self, db: sqlite3.Connection, matter: str, row: sqlite3.Row) -> dict[str, Any]:
        number = row["entry"]
        entry = db.execute("SELECT e.words,e.turn,r.form,r.projection,r.models FROM entry e JOIN reply r ON r.matter=e.matter AND r.number=e.number "
                           "WHERE e.matter=? AND e.number=?", (matter, number)).fetchone()
        beside = self._unlock(row["given"], matter, "later reading", number)
        return {"entry": f"M{number}", "round": row["round"], "made_in": entry["turn"], "form": entry["form"], "models": json.loads(entry["models"]),
                "words": self._unlock(entry["words"], matter, "entry", number, "words"),
                "projection": json.loads(self._unlock(entry["projection"], matter, "reply", number, "projection")) if entry["projection"] else None,
                "together": [f"M{one}" for one in json.loads(row["together"])], "read": row["receipt"] is not None,
                **({"beside": beside} if beside else {}),
                **({"objections": self._reading_of(db, matter, number).get("objections") or []} if row["receipt"] else {})}

    def _shown_already(self, db: sqlite3.Connection, row: sqlite3.Row, round_: str, revision: int, words: str, form: str,
                       projection: dict | None) -> dict[str, Any] | None:
        """What the advocate has already that this round of a later reading reads, if it is exactly this. None, where what is read has not been shown."""
        shown = next((one for one in self._later_of(db, row["id"]) if one["round"] == int(round_)), None)
        if shown is None:
            return None
        kept = self._as_kept(db, row["matter"], shown)
        if (shown["revision"], kept["words"], kept["form"], kept["projection"]) != (revision, words, form, projection or None):
            raise Failure("handover.refused", kind="ReviewMissing")
        return {"row": shown, "made_in": kept["made_in"], "models": kept["models"]}

    def _was_read(self, db: sqlite3.Connection, matter: str, row: sqlite3.Row, receipt: str, *, held: bool, projection: dict | None) -> None:
        """A later reading is done: the mark goes from what it had before it, and what waited for a reading is settled with it."""
        db.execute("UPDATE later_reading SET receipt=?,change=? WHERE matter=? AND entry=?", (receipt, self._next_change(db, matter), matter, row["entry"]))
        self._add_reader(db, matter, row["entry"], receipt)
        name = (projection or {}).get("title")
        if name and not held:
            self._name_matter(db, matter, name, row["entry"], row["revision"], receipt)

    def _later_open(self, db: sqlite3.Connection, matter: str, *states: str) -> list[sqlite3.Row]:
        """The matter's later readings that stand so, the oldest first."""
        return [row for row in db.execute("SELECT * FROM turn WHERE matter=? AND id IN (SELECT turn FROM later_reading WHERE matter=?) ORDER BY in_line",
                                          (matter, matter)) if row["state"] in states]

    @staticmethod
    def _reads_for(db: sqlite3.Connection, turn: str) -> sqlite3.Row | None:
        """The turn whose reply a later reading reads. The two are one piece of work."""
        return db.execute("SELECT t.* FROM later_reading l JOIN entry e ON e.matter=l.matter AND e.number=l.entry JOIN turn t ON t.id=e.turn "
                          "WHERE l.turn=? AND t.id<>l.turn", (turn,)).fetchone()

    def _not_yet_read(self, db: sqlite3.Connection, matter: str) -> list[int]:
        """Everything of NM's that the advocate has and that no independent reading has had before it, by its place."""
        waiting = [number for one in db.execute("SELECT entry,together FROM later_reading WHERE matter=? AND receipt IS NULL", (matter,))
                   for number in (one["entry"], *json.loads(one["together"]))]
        return sorted({*waiting, *self._unreviewed(db, matter)})

    # ------------------------------------------------------------------------------------------------- the matter as it stood then ---

    def _stood(self, db: sqlite3.Connection, account: str, matter: str, turn: str | None, without: str | None = None) -> Callable[[int], bool]:
        """Which entries a later reading goes by: what the conversation had when the first of what it reads was shown, and what belongs to that or
        this turn has said since; but not `without`, which is itself being read. All of them, for the matter as it is now."""
        apart = labels.read(without).number if without else None
        if turn is None:
            return lambda number: number != apart
        shown = self._later_of(db, turn)
        if self._owned_turn(db, account, turn)["matter"] != matter or not shown:
            raise Failure("access.not_yours")
        belongs = {number for one in shown for number in (one["entry"], *json.loads(one["together"]))}
        return lambda number: number != apart and (number <= shown[0]["entry"] or number in belongs)

    def _moved_on(self, db: sqlite3.Connection, row: sqlite3.Row, revision: int) -> bool:
        """Whether the advocate has written anything since what this turn goes by. A later reading goes by the matter as it stood."""
        if shown := self._later_of(db, row["id"]):
            if revision != shown[0]["revision"]:
                raise Failure("handover.refused", kind="ReviewMissing")
            return False
        return self._unread(db, row["matter"], row["id"], revision)

    def _goes_by(self, db: sqlite3.Connection, row: sqlite3.Row) -> int:
        """The last message that a turn has to have read by now."""
        shown = self._later_of(db, row["id"])
        return shown[0]["revision"] if shown else self._inbox_revision(db, row["matter"])

    @staticmethod
    def _made_with(db: sqlite3.Connection, matter: str, number: int) -> int | None:
        """The last message that one of NM's entries was made with. What a later reading had NM say can stand after messages that it does not know."""
        return db.execute("SELECT coalesce((SELECT revision FROM later_reading WHERE matter=? AND entry=?),"
                          "(SELECT max(number) FROM entry WHERE matter=? AND number<? AND whose='message'))", (matter, number, matter, number)).fetchone()[0]
