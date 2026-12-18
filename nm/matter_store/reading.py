"""What is read of a matter: H44 for the parts that work on it, and H7 for the advocate's page (docs/03_design/part-05-matter-store.md,
section 2.2)."""
from __future__ import annotations

import sqlite3

from nm.matter_store.cards import H7, H44
from nm.matter_store.labels import Labels
from nm.matter_store.shared import Answer, refused
from nm.shared import clock
from nm.shared.labels import cited_in
from nm.shared.labels import read as label_of

#: How much of a first message stands in for a matter's name until it has one.
OPENING_WORDS = 80


class Reading(Labels):
    def __init__(self, database, key):
        super().__init__(database, key)
        self.conversation = self._reads(H44, "conversation", self._conversation)
        self.disputes = self._reads(H44, "disputes", self._disputes)
        self.list = self._reads(H7, "list", self._list)
        self.open = self._provide(H7, "open", self._open, news=self._any_change)
        self.passage = self._reads(H7, "passage", self._passage)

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
        # Opening, following and reconnecting are observations, never an
        # acknowledgement of a reply or permission to resume work.
        return self._wait_for(lambda db: self._since(db, account, matter, after), lambda found: self._any_change(found, after=after), wait)

    def _since(self, db: sqlite3.Connection, account: str, matter: str, after: int) -> Answer:
        row = self._owned(db, account, matter)
        entries = db.execute("SELECT * FROM entry WHERE matter = ? AND change > ? ORDER BY number", (matter, after)).fetchall()
        turn = db.execute("SELECT * FROM turn WHERE matter = ? ORDER BY in_line DESC LIMIT 1", (matter,)).fetchone()
        lines = db.execute("SELECT * FROM progress WHERE matter = ? AND turn = ? AND change > ? ORDER BY change",
                           (matter, turn["id"], after)).fetchall()
        return {
            "name": self._name(db, row), "last": row["changes"], "revision": self._inbox_revision(db, matter), "entries": [self._as_shown(db, matter, one) for one in entries],
            "progress": [self._unlock(one["words"], matter, "progress", one["change"], "words") for one in lines],
            "turn": turn["state"], "code": turn["code"], "ahead": self._ahead(db, turn["id"]) if turn["state"] == "waiting" else 0,
            "turn_id": turn["id"], "turn_change": turn["change"],
        }

    def _as_shown(self, db: sqlite3.Connection, matter: str, one: sqlite3.Row) -> Answer:
        words = self._unlock(one["words"], matter, "entry", one["number"], "words")
        return {"label": f"M{one['number']}", "whose": one["whose"], "at": clock.read(one["at"]), "words": words,
                "answers": f"M{one['answers']}" if one["answers"] else None,
                "cites": [{"label": label, "called": found["points_to"]} for label, found in self._cited(db, matter, one["whose"], words)]}

    def _cited(self, db: sqlite3.Connection, matter: str, whose: str, words: str) -> list[tuple[str, Answer]]:
        """The sources that NM's words cite, each once, in the order it first cites them. What the advocate types is theirs, even where it looks
        like a label. Code's checks have seen that each label is real (H24); one that is not would stand for nothing here."""
        if whose == "message":
            return []
        given = dict.fromkeys(label for citing in cited_in(words) for label in citing.cites)
        return [(label, found) for label in given if (found := self._stands_for(db, matter, label))]

    def _passage(self, db: sqlite3.Connection, *, account: str, matter: str, entry: str, source: int) -> Answer:
        self._owned(db, account, matter)
        number = label_of(entry).number
        one = db.execute("SELECT whose, words FROM entry WHERE matter = ? AND number = ?", (matter, number)).fetchone()
        cited = self._cited(db, matter, one["whose"], self._unlock(one["words"], matter, "entry", number, "words")) if one else []
        if source > len(cited):
            raise refused("H7 passage", "source", "nothing is cited there", "Use a place that opening the matter gave.")
        label, found = cited[source - 1]
        result = {"called": found["points_to"], "words": found["words"]}
        if label.startswith(("P", "J")) and found.get("library"):
            result["edition"] = found["library"]
        return result
