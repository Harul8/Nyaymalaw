"""Where each question of NM's stands (docs/01_requirements.md, Appendix C, CR-13 to CR-15).

An entry never changes, so what becomes of a question is kept beside it. Each answer, and each reply of NM's that says something of the question,
adds a line, and the last one holds. That an answer was sent settles nothing: a reply of NM's says what it comes to."""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

from nm.matter_store.cards import ASKED_AGAIN, FINDING_OUT, GO_ON, IN_REHEARSAL, SETTLED
from nm.matter_store.other_side import REHEARSAL
from nm.matter_store.shared import Shared
from nm.shared import labels

#: What closes a question. Everything else that can be said of one leaves it open. One of a rehearsal is never among those that await an answer.
CLOSED = (SETTLED, ASKED_AGAIN, IN_REHEARSAL)


class Questions(Shared):
    def _stand(self, db: sqlite3.Connection, matter: str, belongs: Callable[[int], bool] = lambda number: True) -> dict[int, dict[str, Any]]:
        """Each question of NM's that something has been said of, by its place: where it `stands`, the `answer` that says so, if a message does, and
        since `when`, the entry with which it stands so. One from before CR-14 has no line of its own, and is settled by its answer."""
        said = [(one["at"], 0, one["question"], SETTLED, one["answer"]) for one in db.execute(
            "SELECT answers AS question,number AS answer,number AS at FROM entry WHERE matter=? AND whose='message' AND answers IS NOT NULL "
            "UNION ALL SELECT question,answer,reply FROM checked_answer WHERE matter=?", (matter, matter))]
        said += [(one["entry"], 1, one["question"], self._unlock(one["stands"], matter, "question standing", one["question"], one["entry"]), one["answer"])
                 for one in db.execute("SELECT * FROM question_standing WHERE matter=?", (matter,))]
        return {question: {"stands": stands, "answer": answer, "when": when} for when, _, question, stands, answer in sorted(said, key=lambda one: one[:3])
                if belongs(when)}

    def _now_stands(self, db: sqlite3.Connection, matter: str, question: int, entry: int, stands: str, answer: int | None = None) -> None:
        """Keeps what an entry says of a question. The list of matters goes by whether an answer to it is still awaited."""
        db.execute("INSERT INTO question_standing VALUES (?,?,?,?,?,?) ON CONFLICT (matter,question,entry) DO UPDATE SET "
                   "waits=excluded.waits,stands=excluded.stands,answer=excluded.answer",
                   (matter, question, entry, int(stands == FINDING_OUT), self._lock(stands, matter, "question standing", question, entry), answer))

    def _is_open(self, db: sqlite3.Connection, matter: str, question: int) -> bool:
        return self._stand(db, matter).get(question, {}).get("stands") not in CLOSED

    def _asked_last(self, db: sqlite3.Connection, matter: str, question: str) -> int:
        """The place at which NM asked a question last. What a reply says of one that NM has asked again since goes for that place."""
        stand, number = self._stand(db, matter), labels.read(question).number
        while stand.get(number, {}).get("stands") == ASKED_AGAIN:
            number = stand[number]["when"]
        return number

    # --------------------------------------------------------------------------------------------------- what a reply says of them ---

    def _wrong_with_open(self, db: sqlite3.Connection, matter: str, revision: int, projection: dict[str, Any]) -> str | None:
        """What is wrong with the questions that a reply says are still open. Each is one that NM asked, stands in one way, and goes with the later
        message that says so."""
        whose = {one["number"]: one["whose"] for one in db.execute("SELECT number,whose FROM entry WHERE matter=?", (matter,))}
        named = {self._asked_last(db, matter, link["question"]) for link in projection.get("resolutions") or []}
        for one in projection.get("open_questions") or []:
            question, answer = self._asked_last(db, matter, one["question"]), labels.read(one["answer"]).number
            if whose.get(question) != "question":
                return f"{one['question']} is not a question that NM asked"
            if whose.get(answer) != "message" or not question < answer <= revision:
                return f"the answer that goes with M{question} is a later message of the advocate's, the one that says so"
            if question in named:
                return f"this response names M{question} twice, and a question stands in one way"
            if wrong := self._settles_nothing(db, matter, question, answer):
                return wrong
            named.add(question)
        return None

    def _say_how_they_stand(self, db: sqlite3.Connection, matter: str, number: int, projection: dict[str, Any]) -> None:
        """Keeps what a saved reply says of NM's questions. That it links one that is settled already is no fault of it, and changes nothing (real run
        of 24 December 2026: sound advice was sent back three times for it)."""
        for link in projection.get("resolutions") or []:
            question, answer = self._asked_last(db, matter, link["question"]), labels.read(link["answer"]).number
            if self._is_open(db, matter, question):
                if db.execute("SELECT answers FROM entry WHERE matter=? AND number=?", (matter, answer)).fetchone()["answers"] != question:
                    db.execute("INSERT INTO checked_answer VALUES (?,?,?,?) ON CONFLICT (matter,question) DO UPDATE SET "
                               "answer=excluded.answer,reply=excluded.reply", (matter, question, answer, number))
                self._now_stands(db, matter, question, number, SETTLED, answer)
        rehearsed = self._parts_taken(db, matter)
        for one in projection.get("open_questions") or []:
            if (question := self._asked_last(db, matter, one["question"])) not in rehearsed:
                self._now_stands(db, matter, question, number, one["why"], labels.read(one["answer"]).number)

    @staticmethod
    def _last_answers(db: sqlite3.Connection, matter: str) -> dict[int, int]:
        """The last message that the advocate sent in answer to each question, or that a reply of NM's took for its answer, whatever became of it."""
        return {one["question"]: one["answer"] for one in db.execute(
            "SELECT question,max(answer) AS answer FROM (SELECT answers AS question,number AS answer FROM entry "
            "WHERE matter=? AND whose='message' AND answers IS NOT NULL UNION ALL SELECT question,answer FROM checked_answer WHERE matter=?) AS given "
            "GROUP BY question", (matter, matter))}

    # ------------------------------------------------------------------------------------------------------- the same question again ---

    def _asks(self, words: str) -> str:
        """What a question asks, as it is compared with another. Its reason stands on a line below it, and may be worded anew."""
        first = words.strip().partition("\n")[0]
        return self._same_question(first if "?" in first else words)

    def _wordings(self, db: sqlite3.Connection, matter: str) -> list[tuple[int, str]]:
        """What each question of NM's in this matter asks, in their order; but for those that it put in a rehearsal, as the other side would."""
        return [(one["number"], self._asks(self._question_alone(one["form"], self._unlock(one["words"], matter, "entry", one["number"], "words"))))
                for one in db.execute("SELECT e.number,e.words,r.form FROM entry e LEFT JOIN reply r ON r.matter=e.matter AND r.number=e.number "
                                      "WHERE e.matter=? AND e.whose='question' AND NOT EXISTS (SELECT 1 FROM beside_entry b WHERE b.matter=e.matter "
                                      "AND b.entry=e.number AND b.kind=?) ORDER BY e.number", (matter, REHEARSAL))]

    def _asked_already(self, db: sqlite3.Connection, matter: str) -> dict[str, int]:
        """Where NM last asked each question that it does not ask again now, by its wording. One that the advocate said to go on without can be
        asked again once they have written since: what they ask then can turn on it (CR-13)."""
        stand, revision = self._stand(db, matter), self._inbox_revision(db, matter)
        return {wording: number for wording, number in {wording: number for number, wording in self._wordings(db, matter)}.items()
                if not ((one := stand.get(number)) and one["stands"] == GO_ON and one["when"] < revision)}

    def _asks_again(self, db: sqlite3.Connection, matter: str, number: int, words: str) -> None:
        """What NM now asks takes the place of the same question before it, so the board has it once."""
        same = self._asks(words)
        for earlier in [one for one, wording in self._wordings(db, matter) if one < number and wording == same]:
            if self._is_open(db, matter, earlier):
                self._now_stands(db, matter, earlier, number, ASKED_AGAIN)
