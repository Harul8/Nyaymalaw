"""What belongs to a rehearsal of the questions that the other side or the court would put (docs/01_requirements.md, Appendix C, CR-16).

NM takes the other side's part in it, and what the advocate writes there is no fact of the matter until NM has asked outside it and they have agreed.
So each entry of NM's that belongs to one is marked when it is saved, and everything that reads the advocate's words is told which of them answer
such an entry. Which those are follows from the marks and from the order of the conversation, which never change."""
from __future__ import annotations

import json
import sqlite3

from nm.matter_store.cards import AT_WORK, CERTAIN, IN_DOUBT, IN_REHEARSAL
from nm.matter_store.shared import Shared
from nm.shared import labels
from nm.shared.projection import SAID_IN_REHEARSAL

#: Kept beside an entry of NM's that belongs to a rehearsal: whose part NM takes in it.
REHEARSAL = "rehearsal"
#: What a message of the advocate's is, as it is named to a reader.
THEIR_MESSAGE, THEIRS_IN_REHEARSAL = "the advocate's message", "the advocate's words in a rehearsal"


class OtherSide(Shared):
    def _takes_a_part(self, db: sqlite3.Connection, matter: str, number: int, whose: str, part: str) -> None:
        """Marks an entry of NM's as part of a rehearsal. Its question is taken up there, and is none of those that await an answer."""
        self._keep_beside(db, matter, number, REHEARSAL, labels.left_out(part).strip() or part)
        if whose == "question":
            self._now_stands(db, matter, number, number, IN_REHEARSAL)

    def _parts_taken(self, db: sqlite3.Connection, matter: str) -> dict[int, str]:
        """Whose part NM takes in each entry that belongs to a rehearsal, by its place."""
        return {one["entry"]: json.loads(self._unlock(one["item"], matter, "beside entry", one["entry"], REHEARSAL))
                for one in db.execute("SELECT entry,item FROM beside_entry WHERE matter=? AND kind=?", (matter, REHEARSAL))}

    def _rehearsed(self, db: sqlite3.Connection, matter: str) -> dict[int, str]:
        """The advocate's messages that answer NM in a rehearsal, by their place, and whether code is certain of it. It is where NM goes on with the
        rehearsal after one: that message was taken up there. The message that ends it may be a plain one, and one that NM has asked about since,
        outside the rehearsal, may have been agreed to: whether it was is not for code to say."""
        marked = {one["entry"] for one in db.execute("SELECT entry FROM beside_entry WHERE matter=? AND kind=?", (matter, REHEARSAL))}
        if not marked:
            return {}
        rows = db.execute("SELECT e.number,e.whose,e.answers,r.form,t.purpose FROM entry e LEFT JOIN reply r ON r.matter=e.matter AND r.number=e.number "
                          "LEFT JOIN turn t ON t.id=e.turn WHERE e.matter=? AND e.number>=? ORDER BY e.number", (matter, min(marked))).fetchall()
        said: dict[int, str] = {}
        follows, taken_up = None, []
        for one in rows:
            number = one["number"]
            if one["whose"] == "message":
                if (one["answers"] or follows) in marked:
                    said[number] = IN_DOUBT
                    taken_up.append(number)
            elif number in marked:
                said |= dict.fromkeys(taken_up, CERTAIN)
                follows, taken_up = number, []
            elif one["purpose"] == "ordinary":  # What a later reading had NM say of its own (CR-17) ends nothing.
                follows = number
                if one["form"] not in AT_WORK:
                    taken_up = []
        for number in self._asked_outside(db, matter, rows, marked, said):
            said[number] = IN_DOUBT
        return said

    def _asked_outside(self, db: sqlite3.Connection, matter: str, rows: list[sqlite3.Row], marked: set[int], said: dict[int, str]) -> set[int]:
        """What was said in a rehearsal and named in a question of NM's outside it, where the advocate has written since, outside it too."""
        since = max((one["number"] for one in rows if one["whose"] == "message" and one["number"] not in said), default=0)
        named = set()
        for one in rows:
            if one["whose"] == "question" and one["number"] not in marked and one["number"] < since:
                words = db.execute("SELECT words FROM entry WHERE matter=? AND number=?", (matter, one["number"])).fetchone()["words"]
                named |= {number for point in labels.cited_in(self._unlock(words, matter, "entry", one["number"], "words")) for label in point.labels
                          if label[0] == "M" and (number := labels.read(label).number) < one["number"] and number in said}
        return named

    def _in_rehearsal(self, db: sqlite3.Connection, matter: str, label: str) -> str | None:
        """Whether a label stands for what the advocate said in a rehearsal, and how certain that is."""
        one = labels.read(label)
        return self._rehearsed(db, matter).get(one.number) if one and one.kind == "M" else None

    def _settles_nothing(self, db: sqlite3.Connection, matter: str, question: int, answer: int) -> str | None:
        """Why what was said in a rehearsal says nothing of a question that NM asked outside it, where that is certain."""
        if self._rehearsed(db, matter).get(answer) == CERTAIN and question not in self._parts_taken(db, matter):
            return f"the answer given for M{question} is M{answer}, which {SAID_IN_REHEARSAL}"
        return None
