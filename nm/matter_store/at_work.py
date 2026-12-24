"""What the advocate is shown while the lead still works: H91 (docs/01_requirements.md, Appendix C, CR-07 and CR-08)."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from typing import Any

from nm.matter_store.cards import ASKED_AT_WORK, H91, UNDERSTANDING
from nm.matter_store.shared import Answer, Shared, refused
from nm.shared import identifiers, labels
from nm.shared.failures import Failure


class AtWork(Shared):
    def _at_work_commands(self) -> None:
        self.show_understanding = self._writes(H91, "show_understanding", self._shown_now)
        self.ask_while_working = self._writes(H91, "ask_while_working", self._shown_now)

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
                   models: list[str], words: str | None = None, questions: list[dict[str, str]] | None = None) -> Answer:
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
            made = {"instructions": instructions, "models": models}
            shown, repeats, asked = [], [], self._asked_already(db, matter)
            if words is not None:
                shown.append(self._add_reply(db, matter, turn, whose="reply", words=words, form=UNDERSTANDING, **made))
            for one in questions or []:
                question = " ".join(one["question"].split())
                same = self._same_question(question)
                if same in asked:
                    repeats.append(asked[same])
                    continue
                asked[same] = self._add_reply(db, matter, turn, whose="question", words=f"{question}\n\n{one['why'].strip()}", form=ASKED_AT_WORK, **made)
                shown.append(asked[same])
            return {"saved": "yes", "shown": [f"M{one}" for one in shown], "repeats": [f"M{one}" for one in dict.fromkeys(repeats)]}
        return self._once(db, matter, turn, step, "shown", show)
