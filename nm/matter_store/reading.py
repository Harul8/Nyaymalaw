"""What is read of a matter: H44 for the parts that work on it, and H7 for the advocate's page (docs/03_design/part-05-matter-store.md,
section 2.2)."""
from __future__ import annotations

import sqlite3

from nm.matter_store.cards import H7, H44
from nm.matter_store.shared import Answer, Shared, moment_now
from nm.shared import clock

#: How much of a first message stands in for a matter's name until it has one.
OPENING_WORDS = 80


class Reading(Shared):
    def __init__(self, database, key):
        super().__init__(database, key)
        self.conversation = self._reads(H44, "conversation", self._conversation)
        self.disputes = self._reads(H44, "disputes", self._disputes)
        self.list = self._reads(H7, "list", self._list)
        self.open = self._provide(H7, "open", self._open, news=self._any_change)

    def _conversation(self, db: sqlite3.Connection, *, account: str, matter: str) -> Answer:
        self._owned(db, account, matter)
        return {"entries": [{
            "label": f"M{row['number']}", "whose": row["whose"], "at": clock.read(row["at"]),
            "words": self._unlock(row["words"], matter, "entry", row["number"], "words"),
            "answers": f"M{row['answers']}" if row["answers"] else None,
        } for row in db.execute("SELECT * FROM entry WHERE matter = ? ORDER BY number", (matter,))]}

    def _disputes(self, db: sqlite3.Connection, *, account: str, matter: str) -> Answer:
        self._owned(db, account, matter)
        rows = db.execute("SELECT * FROM dispute AS one WHERE matter = ? AND version = "
                          "(SELECT max(version) FROM dispute WHERE matter = one.matter AND number = one.number) ORDER BY number", (matter,))
        return {"disputes": [{
            "label": f"X{row['number']}", "state": row["state"], "reply": f"M{row['reply']}" if row["reply"] else None,
            "name": self._unlock(row["name"], matter, "dispute", row["number"], row["version"], "name"),
            "standing": self._unlock(row["standing"], matter, "dispute", row["number"], row["version"], "standing")
            if row["standing"] else None,
        } for row in rows]}

    # ---------------------------------------------------------------------------------------------- H7, matters and the board ---

    def _list(self, db: sqlite3.Connection, *, account: str) -> Answer:
        rows = db.execute(
            "SELECT matter.*, turn.state AS doing, "
            " EXISTS (SELECT 1 FROM entry AS reply WHERE reply.matter = matter.id AND reply.whose = 'reply' AND reply.change > matter.seen) AS new, "
            " EXISTS (SELECT 1 FROM entry AS asked WHERE asked.matter = matter.id AND asked.whose = 'question' AND NOT EXISTS "
            "  (SELECT 1 FROM entry AS given WHERE given.matter = matter.id AND given.answers = asked.number)) AS asked "
            "FROM matter LEFT JOIN turn ON turn.matter = matter.id AND turn.state <> 'done' "
            "WHERE matter.account = ? AND matter.state <> 'deleted' ORDER BY matter.last_message DESC, matter.rowid DESC", (account,)).fetchall()
        return {"matters": [{
            "matter": row["id"], "name": self._name(db, row), "state": row["state"], "last_message": clock.read(row["last_message"]),
            "doing": row["doing"] or "nothing", "new_reply": bool(row["new"]), "question_waiting": bool(row["asked"]),
        } for row in rows]}

    def _name(self, db: sqlite3.Connection, matter: sqlite3.Row) -> str:
        if matter["title"]:
            return self._unlock(matter["title"], matter["id"], "title")
        first = db.execute("SELECT words FROM entry WHERE matter = ? AND number = 1", (matter["id"],)).fetchone()
        words = " ".join(self._unlock(first["words"], matter["id"], "entry", 1, "words").split())
        return words if len(words) <= OPENING_WORDS else words[:OPENING_WORDS].rsplit(" ", 1)[0].rstrip(".,;:") + "\u2026"

    @staticmethod
    def _any_change(found: Answer, *, after: int = 0, **_: object) -> bool:
        return found["last"] > after

    def _open(self, *, account: str, matter: str, after: int = 0, wait: int = 0) -> Answer:
        answer = self._wait_for(lambda db: self._since(db, account, matter, after), lambda found: self._any_change(found, after=after), wait)
        if self._any_change(answer, after=after):
            with self._database.writing() as db:
                db.execute("UPDATE matter SET last_opened = ?, seen = max(seen, ?) WHERE id = ?", (moment_now(), answer["last"], matter))
        return answer

    def _since(self, db: sqlite3.Connection, account: str, matter: str, after: int) -> Answer:
        row = self._owned(db, account, matter)
        entries = db.execute("SELECT * FROM entry WHERE matter = ? AND change > ? ORDER BY number", (matter, after)).fetchall()
        turn = db.execute("SELECT * FROM turn WHERE matter = ? ORDER BY in_line DESC LIMIT 1", (matter,)).fetchone()
        lines = db.execute("SELECT * FROM progress WHERE matter = ? AND turn = ? AND change > ? ORDER BY change",
                           (matter, turn["id"], after)).fetchall()
        return {
            "name": self._name(db, row), "last": row["changes"],
            "entries": [{"label": f"M{one['number']}", "whose": one["whose"], "at": clock.read(one["at"]),
                         "words": self._unlock(one["words"], matter, "entry", one["number"], "words"),
                         "answers": f"M{one['answers']}" if one["answers"] else None} for one in entries],
            "progress": [self._unlock(one["words"], matter, "progress", one["change"], "words") for one in lines],
            "turn": turn["state"], "code": turn["code"], "ahead": self._ahead(db, turn["id"]) if turn["state"] == "waiting" else 0,
        }
