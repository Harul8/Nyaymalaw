"""What is added to a matter's conversation, and the steps of NM's work that lead there: H3, H16, H26 and H28
(docs/03_design/part-05-matter-store.md, section 2.2)."""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from nm.matter_store.cards import H3, H16, H26, H28, H68
from nm.matter_store.shared import Answer, moment_now, refused, stamp
from nm.matter_store.turns import Turns
from nm.shared import identifiers, labels
from nm.shared.failures import Failure


class Conversation(Turns):
    def __init__(self, database, key):
        super().__init__(database, key)
        self.send = self._writes(H3, "send", self._send)
        self.send_in_view = self._writes(H3, "send_in_view", self._send)
        self.read_inbox = self._writes(H16, "read_inbox", self._read_inbox)
        self.save_reply = self._writes(H26, "save_reply", self._save_reply)
        self.issue_checked = self._writes(H26, "issue_checked", self._issue_checked)
        self.assign_review = self._writes(H68, "assign_review", self._assign_review)
        self.record_review = self._writes(H68, "record_review", self._record_review)
        self.save_step = self._writes(H28, "save_step", self._save_step)
        self.find_step = self._reads(H28, "find_step", self._find_step)

    @staticmethod
    def _next_number(db: sqlite3.Connection, matter: str) -> int:
        if hasattr(db, "allocate"):
            return db.allocate(matter, "M")
        return db.execute("SELECT coalesce(max(number), 0) + 1 FROM entry WHERE matter = ?", (matter,)).fetchone()[0]

    def _add_entry(self, db: sqlite3.Connection, matter: str, number: int, whose: str, words: str, turn: str, *,
                   answers: int | None = None) -> None:
        db.execute("INSERT INTO entry (matter, number, id, whose, words, at, turn, answers, change, stamp) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (matter, number, identifiers.new("entry"), whose, self._lock(words, matter, "entry", number, "words"), moment_now(), turn,
                    answers, self._next_change(db, matter), stamp()))

    # ------------------------------------------------------------------------------------------ H3, add to the conversation ---

    def _send(self, db: sqlite3.Connection, *, account: str, matter: str, words: str, expected_revision: int,
              answers: str | None = None) -> Answer:
        if not words.strip():
            raise refused("H3 send", "words", "there is nothing in the message", "Send some words.")
        current = 0 if matter == "new" else self._inbox_revision(db, matter)
        if expected_revision != current:
            raise Failure("handover.refused", kind="InboxChanged")
        now = moment_now()
        if matter == "new":
            matter = identifiers.new("matter")
            db.execute("INSERT INTO matter (id, account, began, last_message, state, stamp) VALUES (?, ?, ?, ?, 'current', ?)",
                       (matter, account, now, now, stamp()))
        else:
            self._owned(db, account, matter)
            # A new message brings an archived matter back (FR-59).
            db.execute("UPDATE matter SET last_message = ?, state = 'current' WHERE id = ?", (now, matter))
        question = labels.read(answers).number if answers else None
        if question is not None and not db.execute("SELECT 1 FROM entry WHERE matter = ? AND number = ? AND whose = 'question'",
                                                   (matter, question)).fetchone():
            raise refused("H3 send", "answers", "this is not a question NM asked in this matter", "Name the question by its label.")

        number = self._next_number(db, matter)
        open_turn = db.execute("SELECT * FROM turn WHERE matter = ? AND state <> 'done'", (matter,)).fetchone()
        turn = open_turn["id"] if open_turn else identifiers.new("turn")
        self._add_entry(db, matter, number, "message", words, turn, answers=question)
        if open_turn is None:
            self._start_turn(db, turn, matter, account, number)
        elif open_turn["state"] == "paused":
            self._back_in_line(db, open_turn)
        db.execute("INSERT INTO inbox (matter, entry, turn) VALUES (?, ?, ?)", (matter, number, turn))

        state = db.execute("SELECT state FROM turn WHERE id = ?", (turn,)).fetchone()["state"]
        return {"matter": matter, "entry": f"M{number}", "turn": turn, "joined": "open turn" if open_turn else "new turn",
                "state": state, "ahead": self._ahead(db, turn) if state == "waiting" else 0}

    # ------------------------------------------------------------------------------------------------------- H16, the inbox ---

    def _read_inbox(self, db: sqlite3.Connection, *, account: str, turn: str, step: str) -> Answer:
        matter = self._owned_turn(db, account, turn)["matter"]
        # A step that is done reads nothing new when the turn is run again: what came since would then never reach the lead.
        db.execute("UPDATE inbox SET step = ? WHERE turn = ? AND step IS NULL "
                   "AND NOT EXISTS (SELECT 1 FROM step WHERE turn = ? AND name = ? AND state = 'done')", (step, turn, turn, step))
        rows = db.execute("SELECT entry.* FROM inbox JOIN entry ON entry.matter = inbox.matter AND entry.number = inbox.entry "
                          "WHERE inbox.turn = ? AND inbox.step = ? ORDER BY entry.number", (turn, step)).fetchall()
        return {"entries": [{"label": f"M{row['number']}", "answers": f"M{row['answers']}" if row["answers"] else None,
                             "words": self._unlock(row["words"], matter, "entry", row["number"], "words")} for row in rows]}

    # ------------------------------------------------------------------------------------------------------ H28, save a step ---

    def _save_step(self, db: sqlite3.Connection, *, account: str, turn: str, step: str, state: str, code: str | None = None,
                   produced: str | None = None, working: str | None = None, instructions: str | None = None, model: str | None = None,
                   tokens_in: int = 0, tokens_out: int = 0, cost: int = 0, line: str | None = None, event: str | None = None,
                   hold: int | None = None) -> Answer:
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]
        if not step.startswith(turn + "/"):
            raise refused("H28 save_step", "step", "this step is not one of the turn's", "Build the step's name from its turn.")
        if step.startswith(turn + "/review-assignment/"):
            raise Failure("handover.refused", kind="ReviewMissing")
        if (state == "done") != (produced is not None) or (state == "failed") != (code is not None):
            raise refused("H28 save_step", "state", "a step that is done has what it produced, and one that failed has its code",
                          "Give what it produced with done, and the code with failed.")
        if db.execute("SELECT state FROM matter WHERE id = ?", (matter,)).fetchone()["state"] == "deleted":
            return {"saved": "deleted"}
        permitted_finish = row["state"] in ("stopped", "paused") and state != "started"
        if hold is not None and (row["hold"] != hold or not (self._holds(row, hold) or permitted_finish)):
            # A physical result may arrive after a replacement worker claimed
            # the turn. Record actual usage without overwriting its checkpoint.
            # The engine's distinct observation request deduplicates this write.
            if state != "started" and (tokens_in or tokens_out or cost):
                db.execute("UPDATE turn SET calls = calls + 1, cost = cost + ?, total_cost = total_cost + ? WHERE id = ?",
                           (cost, cost, turn))
            return {"saved": "stale"}
        before = db.execute("SELECT * FROM step WHERE turn = ? AND name = ?", (turn, step)).fetchone()
        if before is not None and before["state"] == "done":
            if hold is not None:
                # Fenced observations return a content-free receipt. Read the
                # authorised checkpoint separately through find_step.
                return {"saved": "already"}
            return {"saved": "already", "produced": self._unlock(before["produced"], matter, "step", step, "produced")}
        attempt = (before["attempt"] if before else 0) + (state == "started")
        if before is None:
            db.execute("INSERT INTO step (turn, name, matter, attempt, state, began, stamp) VALUES (?, ?, ?, 0, 'started', ?, ?)",
                       (turn, step, matter, moment_now(), stamp()))
        db.execute("UPDATE step SET attempt = ?, state = ?, code = ?, produced = ?, working = ?, instructions = ?, model = ?, "
                   "tokens_in = tokens_in + ?, tokens_out = tokens_out + ?, cost = cost + ?, ended = ?, stamp = ? WHERE turn = ? AND name = ?",
                   (max(attempt, 1), state, code, self._lock(produced, matter, "step", step, "produced") if produced is not None else None,
                    self._lock(working, matter, "step", step, "working") if working is not None else None, instructions, model,
                    tokens_in, tokens_out, cost, moment_now() if state != "started" else None,
                    stamp(instructions=instructions, model=model), turn, step))
        if tokens_in or tokens_out or cost:
            # What the safety stops are measured by, in the same transaction as the step that spent it (data.md, section 5.1).
            db.execute("UPDATE turn SET calls = calls + 1, cost = cost + ?, total_cost = total_cost + ? WHERE id = ?", (cost, cost, turn))
        if line is not None:
            change = self._next_change(db, matter)
            db.execute("INSERT INTO progress VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (matter, change, turn, event, self._lock(line, matter, "progress", change, "words"), moment_now(), stamp()))
        return {"saved": "saved"}

    def _find_step(self, db: sqlite3.Connection, *, account: str, turn: str, step: str) -> Answer:
        matter = self._owned_turn(db, account, turn)["matter"]
        row = db.execute("SELECT * FROM step WHERE turn = ? AND name = ?", (turn, step)).fetchone()
        if row is None:
            return {"state": "none", "attempt": 0}
        result = {"state": row["state"], "attempt": row["attempt"], "code": row["code"], "model": row["model"],
                  **{name: self._unlock(row[name], matter, "step", step, name) if row[name] else None for name in ("produced", "working")}}
        if row["instructions"] is not None:
            result["instructions"] = row["instructions"]
        return result

    # ---------------------------------------------------------------------------------------------------- H26, save the reply ---

    def _assign_review(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, expected_revision: int,
                       words: str, form: str, setting: str, step: str) -> Answer:
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]
        if not self._holds(row, hold):
            return {"assigned": "stopped"}
        if self._inbox_revision(db, matter) != expected_revision:
            return {"assigned": "stale"}
        try:
            belongs, role, lead_round, reading_round = step.split("/")
            if (belongs, role, reading_round) != (turn, "review", "1") or not lead_round.isdecimal():
                raise ValueError
        except ValueError:
            raise Failure("handover.refused", kind="ReviewMissing") from None
        name = identifiers.step_name(turn, "review-assignment", lead_round)
        candidate = self._key.fingerprint(matter, turn, str(expected_revision), form, "advocate", words)
        assignment = self._key.fingerprint("independent reading", candidate, setting, name)
        prior = db.execute("SELECT state,produced FROM step WHERE turn=? AND name=?", (turn, name)).fetchone()
        if prior:
            if prior["state"] != "done" or self._unlock(prior["produced"], matter, "step", name, "produced") != assignment:
                raise Failure("handover.refused", kind="ReviewMissing")
        else:
            now = moment_now()
            db.execute("INSERT INTO step (turn,name,matter,attempt,state,produced,began,ended,stamp) VALUES (?,?,?,?,?,?,?,?,?)",
                       (turn, name, matter, 1, "done", self._lock(assignment, matter, "step", name, "produced"), now, now, stamp()))
        return {"assigned": "yes"}

    def _record_review(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, expected_revision: int,
                       words: str, form: str, lead_models: list[str], reader: str, setting: str,
                       step: str, mode: str, inspections: list[str], findings: str) -> Answer:
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]
        actual_leads = {one[0] for one in db.execute("SELECT DISTINCT model FROM step WHERE turn=? AND name LIKE ? AND state='done' AND model IS NOT NULL",
                                                  (turn, turn + "/lead/%"))}
        if (not self._holds(row, hold) or self._inbox_revision(db, matter) != expected_revision
                or actual_leads != set(lead_models) or not actual_leads or reader in actual_leads
                or not step.startswith(turn + "/review/") or not findings.strip()):
            raise Failure("handover.refused", kind="ReviewMissing")
        review = db.execute("SELECT * FROM step WHERE turn=? AND name=?", (turn, step)).fetchone()
        if not review or review["state"] != "done" or review["model"] != reader or review["instructions"] != setting:
            raise Failure("handover.refused", kind="ReviewMissing")
        try:
            belongs, role, lead_round, reading_round = step.split("/")
            number = int(reading_round)
            if (belongs, role) != (turn, "review") or not lead_round.isdecimal() or not 1 <= number <= 300:
                raise ValueError
            candidate = self._key.fingerprint(matter, turn, str(expected_revision), form, "advocate", words)
            name = identifiers.step_name(turn, "review-assignment", lead_round)
            assignment = db.execute("SELECT state,produced FROM step WHERE turn=? AND name=?", (turn, name)).fetchone()
            expected = self._key.fingerprint("independent reading", candidate, setting, name)
            if (not assignment or assignment["state"] != "done"
                    or self._unlock(assignment["produced"], matter, "step", name, "produced") != expected):
                raise ValueError
            raw = json.loads(self._unlock(review["produced"], matter, "step", step, "produced"))
            decision = json.loads(raw["output"])
            if (raw["asks"] or decision != {"mode": mode, "outcome": "pass", "findings": findings}):
                raise ValueError
            kinds = set()
            actual = {}
            for round_no in range(1, number):
                prior_name = identifiers.step_name(turn, "review", lead_round, round_no)
                prior = db.execute("SELECT state,produced,model,instructions FROM step WHERE turn=? AND name=?", (turn, prior_name)).fetchone()
                if not prior or prior["state"] != "done" or prior["model"] != reader or prior["instructions"] != setting:
                    raise ValueError
                earlier = json.loads(self._unlock(prior["produced"], matter, "step", prior_name, "produced"))
                for ordinal, ask in enumerate(earlier["asks"], 1):
                    actual[identifiers.step_name(turn, "review-source", lead_round, round_no, ordinal)] = ask
            if len(inspections) != len(set(inspections)) or set(inspections) != set(actual):
                raise ValueError
            for inspected in inspections:
                proof = db.execute("SELECT state,produced FROM step WHERE turn=? AND name=?", (turn, inspected)).fetchone()
                if not proof or proof["state"] != "done":
                    raise ValueError
                seen = json.loads(self._unlock(proof["produced"], matter, "step", inspected, "produced"))
                ask = actual[inspected]
                answer = seen["answer"]
                if (seen["receipt"], seen["revision"], seen["tool"], seen["given"]) != (1, expected_revision, ask["tool"], ask["given"]) or not answer["words"]:
                    raise ValueError
                shown = db.execute("SELECT label FROM shown WHERE matter=? AND turn=? AND step=?", (matter, turn, inspected)).fetchall()
                if {one["label"] for one in shown} != set(answer["labels"]):
                    raise ValueError
                if answer.get("complete") is True:
                    kinds.add(ask["tool"])
            if mode == "full" and not {"search_the_library", "read_exactly"} <= kinds:
                raise ValueError
            if mode == "neutral" and (form in ("full advice", "chronology", "draft") or "[C" in words):
                raise ValueError
        except (ValueError, TypeError, KeyError, IndexError):
            raise Failure("handover.refused", kind="ReviewMissing") from None
        evidence = json.dumps({"step": step, "inspections": inspections, "findings": findings, "lead_models": sorted(actual_leads), "mode": mode, "hold": hold})
        receipt = self._key.fingerprint("review", candidate, reader, setting, evidence)
        db.execute("INSERT INTO review_assessment VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                   (receipt, matter, turn, expected_revision, candidate, reader, setting,
                    self._lock(evidence, matter, turn, receipt), moment_now()))
        return {"receipt": receipt}

    def _issue_checked(self, db: sqlite3.Connection, *, review: str, **fields: Any) -> Answer:
        row = self._owned_turn(db, fields["account"], fields["turn"])
        if not self._holds(row, fields["hold"]):
            return {"saved": "no", "state": row["state"]}
        if fields["expected_revision"] != self._inbox_revision(db, row["matter"]):
            return {"saved": "no", "state": "running", "stale": "yes"}
        candidate = self._key.fingerprint(row["matter"], fields["turn"], str(fields["expected_revision"]), fields["form"], "advocate", fields["words"])
        proof = db.execute("SELECT * FROM review_assessment WHERE receipt=? AND matter=? AND turn=?", (review, row["matter"], fields["turn"])).fetchone()
        if (not proof or proof["candidate"] != candidate or proof["reader"] in fields["models"]
                or proof["setting"] not in fields["instructions"]):
            raise Failure("handover.refused", kind="ReviewMissing")
        evidence = self._unlock(proof["evidence"], row["matter"], fields["turn"], review)
        actual = json.loads(evidence)
        if (self._key.fingerprint("review", candidate, proof["reader"], proof["setting"], evidence) != review
                or actual.get("hold") != fields["hold"] or actual.get("lead_models") != sorted(fields["models"])):
            raise Failure("handover.refused", kind="ReviewMissing")
        return self._save_reply(db, **{**fields, "models": sorted({*fields["models"], proof["reader"]})})

    def _save_reply(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, expected_revision: int, words: str, form: str, instructions: list[str],
                    models: list[str], library: str | None = None, name: str | None = None) -> Answer:
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]
        if not words.strip():
            raise refused("H26 save_reply", "words", "there is nothing in the reply", "Give the reply's words.")
        if not self._holds(row, hold):
            # Stopped, deleted, or claimed by another since. The hand-in is kept as a step, and nothing is shown.
            return {"saved": "no", "state": row["state"]}
        if (expected_revision != self._inbox_revision(db, matter)
                or db.execute("SELECT 1 FROM inbox WHERE turn = ? AND step IS NULL", (turn,)).fetchone()):
            return {"saved": "no", "state": "running", "stale": "yes"}
        number = self._next_number(db, matter)
        self._add_entry(db, matter, number, "reply", words, turn)
        db.execute("INSERT INTO reply VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (matter, number, form, json.dumps(instructions), json.dumps(models), library, stamp(library=library)))
        if name and name.strip():
            db.execute("UPDATE matter SET title = ? WHERE id = ? AND title IS NULL", (self._lock(name.strip(), matter, "title"), matter))
        self._change_turn(db, row, state="done", code=None, held_until=None, worker=None, ended=moment_now())
        return {"saved": "yes", "state": "done", "entry": f"M{number}"}
