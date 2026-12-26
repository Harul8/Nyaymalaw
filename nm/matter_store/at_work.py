"""What the advocate is shown while the lead still works: H91 (docs/01_requirements.md, Appendix C, CR-07 and CR-08)."""
from __future__ import annotations

import json
import sqlite3
from collections import Counter
from collections.abc import Callable
from typing import Any

from nm.matter_store.cards import ASKED_AT_WORK, AT_WORK, CONVERSATION, H91, UNDERSTANDING
from nm.matter_store.shared import Answer, Shared, refused
from nm.shared import identifiers, labels
from nm.shared.failures import Failure


class AtWork(Shared):
    def _at_work_commands(self) -> None:
        self.show_understanding = self._writes(H91, "show_understanding", self._shown_now)
        self.ask_while_working = self._writes(H91, "ask_while_working", self._shown_now)
        self.already_shown = self._reads(H91, "already_shown", self._already_shown)

    def _once(self, db: sqlite3.Connection, matter: str, turn: str, step: str, stage: str, do: Callable[[], Answer]) -> Answer:
        """What one use of a tool comes to, done once: its own step is saved with it, so a turn run again after a crash is given the same."""
        belongs, stage_of_use, *place = step.split("/")
        if (belongs, stage_of_use, len(place)) != (turn, "library", 2):
            raise refused("H91", "step", "this is not one use of a tool in the current turn", "Give the step of that use.")
        name = identifiers.step_name(turn, stage, *place)
        saved = db.execute("SELECT produced FROM step WHERE turn=? AND name=? AND state='done'", (turn, name)).fetchone()
        if saved:
            return json.loads(self._unlock(saved["produced"], matter, "step", name, "produced"))
        answer = do()
        if answer["saved"] == "yes":
            self._done_step(db, matter, turn, name, json.dumps(answer, ensure_ascii=False))
        return answer

    def _shown_now(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, step: str, expected_revision: int, instructions: list[str],
                   models: list[str], words: str | None = None, questions: list[dict[str, str]] | None = None, lines: list[dict[str, str]] | None = None,
                   rehearsal: str | None = None) -> Answer:
        """What NM has understood, then each question as an entry of its own, so that each can be answered by itself. They rest on the messages
        and papers alone: law, a calculation and the board's issues wait for the independent reading. The turn goes on."""
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]

        def show() -> Answer:
            if self._missing_revision(db, matter):
                raise Failure("handover.refused", kind="MissingRevision")
            if not self._holds(row, hold):
                return {"saved": "no"}
            if row["purpose"] != "ordinary":
                raise Failure("handover.refused", kind="StandingScope")
            said = [*([words] if words is not None else []), *(one[part] for one in questions or [] for part in ("question", "why"))]
            if not said or any(not one.strip() for one in said):
                raise refused("H91", "words", "there is nothing in it", "Give the words that the advocate is to read.")
            if any(label[0] not in "DM" for one in said for point in labels.cited_in(one) for label in (*point.labels, *point.misread)):
                raise Failure("handover.refused", kind="ReviewMissing")
            self._fault_work_guard(db, account=account, turn=turn, hold=hold)
            self._fault_check_values({"model": models, "instructions": instructions})
            if self._unread(db, matter, turn, expected_revision):
                return {"saved": "no", "stale": "yes"}
            if words is not None and (had := self._understood(db, matter)):
                raise refused("H91", "words", f"the advocate already has what you have understood, as M{had}, and has not written since",
                              "Go on with the work. Put whatever has changed in it, or was missing from it, in your reply.")
            made = {"instructions": instructions, "models": models}
            shown = [self._add_reply(db, matter, turn, whose="reply", words=words, form=UNDERSTANDING, lines=lines, **made)] if words is not None else []
            asked, repeats = self._ask(db, matter, turn, questions or [], rehearsal, lines=lines, **made)
            return {"saved": "yes", "shown": [f"M{one}" for one in (*shown, *asked)], "repeats": [f"M{one}" for one in repeats]}
        return self._once(db, matter, turn, step, "shown", show)

    def _ask(self, db: sqlite3.Connection, matter: str, turn: str, questions: list[dict[str, str]], rehearsal: str | None = None,
             **made: Any) -> tuple[list[int], list[int]]:
        """Puts each question as an entry of its own, with why it matters below it and the lines that it rests on beside it. Where these now stand, and
        those that NM had already asked. The other side can put in a rehearsal what NM has asked before."""
        shown, repeats, asked = [], [], {} if rehearsal else self._asked_already(db, matter)
        for one in questions:
            question = " ".join(one["question"].split())
            same = self._same_question(question)
            if same in asked:
                repeats.append(asked[same])
                continue
            asked[same] = self._add_reply(db, matter, turn, whose="question", words=f"{question}\n\n{one['why'].strip()}", form=ASKED_AT_WORK,
                                          rehearsal=rehearsal, **made)
            if not rehearsal:
                self._asks_again(db, matter, asked[same], question)
            shown.append(asked[same])
        return shown, list(dict.fromkeys(repeats))

    @staticmethod
    def _understood(db: sqlite3.Connection, matter: str) -> int | None:
        """The place of what NM showed that it has understood, where the advocate has not written since."""
        return db.execute("SELECT max(number) FROM reply WHERE matter=? AND form=? AND number>(SELECT coalesce(max(number),0) FROM entry WHERE matter=? "
                          "AND whose='message')", (matter, UNDERSTANDING, matter)).fetchone()[0]

    @staticmethod
    def _unreviewed(db: sqlite3.Connection, matter: str, before: int | None = None) -> list[int]:
        """What NM showed or asked while it worked that no reviewed reply has followed yet, whichever turn it belongs to; or as that stood
        before one place in the conversation. What a later reading (CR-17) has to read with a reply is left to it, and what that reading had NM say
        meanwhile followed on nothing else."""
        upto = " AND number<?" if before else ""
        left = {number for one in db.execute("SELECT together FROM later_reading WHERE matter=?", (matter,)) for number in json.loads(one["together"])}
        return [one["number"] for one in db.execute(
            f"SELECT number FROM reply WHERE matter=? AND form IN (?,?){upto} AND number>(SELECT coalesce(max(number),0) FROM reply WHERE matter=? "
            f"AND form NOT IN (?,?,?) AND number NOT IN (SELECT entry FROM later_reading WHERE matter=? AND round>1){upto}) ORDER BY number",
            (matter, *AT_WORK, *([before] if before else []), matter, CONVERSATION, *AT_WORK, matter, *([before] if before else [])))
            if one["number"] not in left]

    def _parts_shown(self, db: sqlite3.Connection, matter: str, turn: str, upto: float = float("inf")) -> list[dict[str, Any]]:
        """The parts of the work that the advocate has, in their order, each with the lead's round that it comes from, and how often it has been read:
        before it was shown, and with an end of the work that was held back before a certain round of this turn. Work that ended with a question of
        NM's goes on in the turn of its answer, so its parts are parts of this work too."""
        parts, again = [], Counter()
        for unit in self._went_before(db, matter, turn):
            for read in self._held_rounds(db, matter, unit, upto=upto if unit == turn else float("inf")).values():
                again.update(read)
            for one in db.execute("SELECT name,produced FROM step WHERE turn=? AND name LIKE ? AND state='done'", (unit, unit + "/shown/%")):
                if len(place := one["name"].split("/")[2:]) == 1:
                    kept = json.loads(self._unlock(one["produced"], matter, "step", one["name"], "produced"))
                    parts.append({"round": int(place[0]) if unit == turn else 0, "part": {name: kept[name] for name in ("entry", "issues", "open", "readings")}})
        for one in parts:
            one["part"]["readings"] += again[one["part"]["entry"]]
        return sorted(parts, key=lambda one: labels.read(one["part"]["entry"]).number)

    def _already_shown(self, db: sqlite3.Connection, *, account: str, turn: str, by: int) -> Answer:
        matter = self._owned_turn(db, account, turn)["matter"]
        shown, later = [], []
        for one in db.execute("SELECT name,produced FROM step WHERE turn=? AND name LIKE ? AND state='done'", (turn, turn + "/shown/%")):
            kept, made_in = json.loads(self._unlock(one["produced"], matter, "step", one["name"], "produced")), int(one["name"].split("/")[2])
            (shown if made_in <= by else later).extend(labels.read(label).number for label in (kept["shown"] if "shown" in kept else [kept["entry"]]))
        return {"shown": [f"M{number}" for number in sorted(shown)],
                "unread": [f"M{number}" for number in self._unreviewed(db, matter, min(later, default=None))],
                "parts": [one["part"] for one in self._parts_shown(db, matter, turn, by) if one["round"] <= by]}
