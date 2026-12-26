"""What is added to a matter's conversation, and the steps of NM's work that lead there: H3, H16, H26 and H28
(docs/03_design/part-05-matter-store.md, section 2.2)."""
from __future__ import annotations

import json
import re
import secrets
import sqlite3
from typing import Any

from nm.matter_store.cards import ANSWERED, ASKED_AT_WORK, CERTAIN, CONVERSATION, H3, H16, H26, H27, H28, H68
from nm.matter_store.other_side import THEIR_MESSAGE, THEIRS_IN_REHEARSAL
from nm.matter_store.shared import FIRST_ANSWER, Answer, moment_now, refused, stamp
from nm.matter_store.turns import Turns
from nm.shared import clock, identifiers, labels
from nm.shared.failures import Failure
from nm.shared.projection import (READINGS, SAID_IN_REHEARSAL, candidate_fingerprint, draft_matches, held_law, holds, open_objections, opened_in_place,
                                  part_taken, reading_lacks, reads_the_whole, supplied_law, supplied_opened)
from nm.shared.outward import OMISSION_MARK, clear_projection, safe_title


def _projection_refused(field: str, problem: str) -> Failure:
    """A proposed board, draft or outward copy that code refuses, with the reason the lead needs to put it right, named by place and never
    in the matter's words."""
    return Failure("handover.refused", kind="ProjectionInvalid", field=field, problem=f"In {field}, {problem}.")


def _draft_refused(problem: str) -> Failure:
    """A draft that code refuses, with the reason the lead needs to put it right, named by place and never in the matter's words."""
    return Failure("handover.refused", kind="ProjectionInvalid", field="draft", problem=f"In the draft, {problem}.")


#: Kept beside a question that ended NM's work: what the advocate writes next goes on with that work. A question from before CR-13 has none.
GOES_ON = "goes on"

#: What a reply can change on the matter board.
ON_THE_BOARD = ("issues", "resolutions", "open_questions", "last_days", "stage", "urgent", "next", "missing", "comparison")
#: Steps that only the store itself saves, each with the change that it stands for: a reading assigned, what the advocate was shown, and what
#: was noted in the account of the issues, or in the list of the papers.
STORES_OWN = ("review-assignment", "shown", "account", "papers")


class Conversation(Turns):
    def __init__(self, database, key):
        super().__init__(database, key)
        self.send = self._writes(H3, "send", self._send)
        self.send_in_view = self._writes(H3, "send_in_view", self._send)
        self.read_inbox = self._writes(H16, "read_inbox", self._read_inbox)
        self.protected_text_revision = self._reads(H16, "protected_text_revision", self._protected_text_revision)
        self.restore_text_revision = self._writes(H16, "restore_text_revision", self._restore_text_revision)
        self.save_reply = self._writes(H26, "save_reply", self._save_reply)
        self.issue_checked = self._writes(H26, "issue_checked", self._issue_checked)
        self.earning_witness = self._reads(H26, "earning_witness", self._earning_witness)
        self.earning_origin = self._reads(H26, "earning_origin", self._earning_origin)
        self.ask_question = self._writes(H27, "ask_question", self._ask_question)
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
                   answers: int | None = None, entry_id: str | None = None, accepted_at: str | None = None) -> None:
        db.execute("INSERT INTO entry (matter, number, id, whose, words, at, turn, answers, change, stamp) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (matter, number, entry_id or identifiers.new("entry"), whose, self._lock(words, matter, "entry", number, "words"), accepted_at or moment_now(), turn,
                    answers, self._next_change(db, matter), stamp()))

    def _add_reply(self, db: sqlite3.Connection, matter: str, turn: str, *, whose: str, words: str, form: str, instructions: list[str],
                   models: list[str], library: str | None = None, projection: dict | None = None, rehearsal: str | None = None,
                   lines: list[dict[str, str]] | None = None) -> int:
        """Something NM says to the advocate, with how it came about. Its place in the conversation. `lines` where no reading has had it before."""
        number = self._next_number(db, matter)
        self._add_entry(db, matter, number, whose, words, turn)
        kept = self._lock(json.dumps(projection, sort_keys=True, ensure_ascii=False), matter, "reply", number, "projection") if projection else None
        db.execute("INSERT INTO reply VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (matter, number, form, json.dumps(instructions), json.dumps(models), library, stamp(library=library), kept))
        if form == "question":
            db.execute("INSERT INTO beside_entry VALUES (?,?,?,?)", (matter, number, GOES_ON, self._lock("", matter, "beside entry", number, GOES_ON)))
        if part := rehearsal or part_taken(projection):
            self._takes_a_part(db, matter, number, whose, part)
        if lines:
            self._keep_its_lines(db, matter, number, words, lines)
        return number

    def _done_step(self, db: sqlite3.Connection, matter: str, turn: str, name: str, produced: str) -> None:
        """A step that the store itself did, saved with what it came to."""
        now = moment_now()
        db.execute("INSERT INTO step (turn,name,matter,attempt,state,produced,began,ended,stamp) VALUES (?,?,?,?,?,?,?,?,?)",
                   (turn, name, matter, 1, "done", self._lock(produced, matter, "step", name, "produced"), now, now, stamp()))

    def _unread(self, db: sqlite3.Connection, matter: str, turn: str, expected_revision: int) -> bool:
        """Whether the advocate has written anything since what the lead has read."""
        return (expected_revision != self._inbox_revision(db, matter)
                or db.execute("SELECT 1 FROM inbox WHERE turn = ? AND step IS NULL", (turn,)).fetchone() is not None)

    @staticmethod
    def _question_alone(form: str | None, words: str) -> str:
        """What a question of NM's asks. One asked while it worked has why it matters below it (CR-08)."""
        return words.partition("\n\n")[0] if form == ASKED_AT_WORK else words

    @staticmethod
    def _same_question(words: str) -> str:
        """A question as it is compared with another."""
        return " ".join(words.casefold().split())

    # ------------------------------------------------------------------------------------------ H3, add to the conversation ---

    def _send(self, db: sqlite3.Connection, *, account: str, matter: str, words: str, expected_revision: int,
              answers: str | None = None, with_papers: bool = False, new_matter: str | None = None, effort: str = "medium") -> Answer:
        if not words.strip():
            raise refused("H3 send", "words", "there is nothing in the message", "Send some words.")
        current = 0 if matter == "new" else self._inbox_revision(db, matter)
        if expected_revision != current:
            raise Failure("handover.refused", kind="InboxChanged")
        now = moment_now()
        if matter == "new":
            matter = new_matter or identifiers.new("matter")
            db.execute("INSERT INTO matter (id, account, began, last_message, state, stamp) VALUES (?, ?, ?, ?, 'current', ?)",
                       (matter, account, now, now, stamp()))
        else:
            self._owned(db, account, matter)
            # A new message brings an archived matter back (FR-59).
            db.execute("UPDATE matter SET last_message = ?, state = 'current' WHERE id = ?", (now, matter))
        missing = self._missing_revision(db, matter)
        if missing:
            digest = self._text_digest(account, matter, missing["revision"], missing["entry_id"], words, answers)
            if with_papers or not secrets.compare_digest(digest, missing["digest"]):
                raise refused("H3 send", "words", "a previously accepted input is missing after recovery",
                              "Resupply its original text and linked answer before continuing.")
        waiting=self._read_waiting(db,account,matter) if not missing else []
        question = labels.read(answers).number if answers else None
        if question is not None and not db.execute("SELECT 1 FROM entry WHERE matter = ? AND number = ? AND whose = 'question'",
                                                   (matter, question)).fetchone():
            raise refused("H3 send", "answers", "this is not a question NM asked in this matter", "Name the question by its label.")
        if question is not None and not self._is_open(db, matter, question):
            raise refused("H3 send", "answers", "this question has already been answered",
                          "Send any correction as a new message.")

        number = self._next_number(db, matter)
        if missing and number != missing["revision"]:
            raise Failure("handover.refused", kind="MissingRevision")
        open_turn = db.execute("SELECT * FROM turn WHERE matter = ? AND state <> 'done' AND purpose='ordinary'", (matter,)).fetchone()
        turn = open_turn["id"] if open_turn else identifiers.new("turn")
        self._add_entry(db, matter, number, "message", words, turn, answers=question,
                        entry_id=missing["entry_id"] if missing else None, accepted_at=missing["accepted_at"] if missing else None)
        if question is not None:
            self._now_stands(db, matter, question, number, ANSWERED, number)
        if missing:
            db.execute("UPDATE recovery_revision SET state='resupplied',resupplied_at=? WHERE matter=? AND revision=?",
                       (now, matter, missing["revision"]))
        if open_turn is None:
            self._start_turn(db, turn, matter, account, number, effort=effort)
        elif open_turn["state"] in ("waiting", "paused"):
            # Work not yet under way takes the effort chosen with the latest message.
            db.execute("UPDATE turn SET effort=? WHERE id=?", (effort, turn))
        if open_turn is not None and open_turn["state"] == "paused":
            self._back_in_line(db, open_turn)
        for reading in self._later_open(db, matter, "paused"):
            self._back_in_line(db, reading)
        db.execute("INSERT INTO inbox (matter, entry, turn) VALUES (?, ?, ?)", (matter, number, turn))
        if waiting:
            self._attach_read_papers(db,account,matter,number,waiting)
        # New input fences any older comparison. Let the original lease
        # stop naturally at its next gate; do not create another paid call.
        for work in db.execute("SELECT turn FROM standing_work WHERE matter=? AND state='pending'",(matter,)).fetchall():
            db.execute("UPDATE standing_work SET state='stale' WHERE turn=?",(work["turn"],))
            prior=self._owned_turn(db,account,work["turn"])
            if prior["state"]!="running":
                self._change_turn(db,prior,state="done",worker=None,held_until=None,ended=moment_now())

        state = db.execute("SELECT state FROM turn WHERE id = ?", (turn,)).fetchone()["state"]
        return {"matter": matter, "entry": f"M{number}", "turn": turn, "joined": "open turn" if open_turn else "new turn",
                "state": state, "ahead": self._ahead(db, turn) if state == "waiting" else 0}

    # ------------------------------------------------------------------------------------------------------- H16, the inbox ---

    def _read_inbox(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, step: str) -> Answer:
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]
        if not self._holds(row, hold):
            raise Failure("handover.refused", kind="InboxWorkerChanged")
        if self._missing_revision(db, matter):
            raise Failure("handover.refused", kind="MissingRevision")
        if (not step.startswith(turn + "/lead/") or len(step.split("/")) != 3
                or not step.rsplit("/", 1)[1].isdecimal()):
            raise refused("H16 read_inbox", "step", "this is not a lead step of the current turn",
                          "Use the current turn's own lead step.")
        # A step that is done reads nothing new when the turn is run again: what came since would then never reach the lead.
        db.execute("UPDATE inbox SET step = ? WHERE turn = ? AND step IS NULL "
                   "AND NOT EXISTS (SELECT 1 FROM step WHERE turn = ? AND name = ? AND state = 'done')", (step, turn, turn, step))
        rows = db.execute("SELECT entry.* FROM inbox JOIN entry ON entry.matter = inbox.matter AND entry.number = inbox.entry "
                          "WHERE inbox.turn = ? AND inbox.step = ? ORDER BY entry.number", (turn, step)).fetchall()
        rehearsed = self._rehearsed(db, matter)
        return {"entries": [{"label": f"M{row['number']}", "answers": f"M{row['answers']}" if row["answers"] else None,
                             "words": self._unlock(row["words"], matter, "entry", row["number"], "words"),
                             **({"rehearsed": rehearsed[row["number"]]} if row["number"] in rehearsed else {})} for row in rows]}

    # The independently retained position contains only keyed identity and
    # receipt metadata. The synthetic recovery exercise retains no input text.
    def _text_digest(self, account: str, matter: str, revision: int, entry_id: str, words: str, answers: str | None) -> str:
        return self._key.fingerprint("accepted text input", account, matter, str(revision), entry_id, words, answers or "")

    def _position_proof(self, account: str, matter: str, *, revision: int, entry_id: str, original_request: str,
                        accepted_at: str, answers: str | None, digest: str) -> str:
        return self._key.fingerprint("protected text position", account, matter, str(revision), entry_id, original_request,
                                     accepted_at, answers or "", digest)

    def _protected_text_revision(self, db: sqlite3.Connection, *, account: str, matter: str) -> Answer:
        self._owned(db, account, matter)
        revision = self._inbox_revision(db, matter)
        row = db.execute("SELECT * FROM entry WHERE matter=? AND number=? AND whose='message'", (matter, revision)).fetchone()
        if not row or self._missing_revision(db, matter):
            raise Failure("handover.refused", kind="MissingRevision")
        words = self._unlock(row["words"], matter, "entry", revision, "words")
        answers = f"M{row['answers']}" if row["answers"] else None
        digest = self._text_digest(account, matter, revision, row["id"], words, answers)
        recovered = db.execute("SELECT * FROM recovery_revision WHERE matter=? AND revision=? AND state='resupplied'", (matter, revision)).fetchone()
        if recovered:
            if (recovered["entry_id"], recovered["accepted_at"], recovered["answers"], recovered["digest"]) != (
                    row["id"], row["at"], answers, digest):
                raise Failure("store.file_damaged", kind="RecoveryProof")
            return {name: recovered[name] for name in ("revision", "entry_id", "original_request", "answers", "digest", "proof")} | {
                "accepted_at": clock.read(recovered["accepted_at"])}
        operation = None
        for receipt in db.execute("SELECT number,answer FROM request WHERE account=? AND card='H3 send' ORDER BY at DESC", (account,)):
            try:
                saved = json.loads(receipt["answer"])
                result = saved["result"]
                if (result.get("matter"), result.get("entry"), result.get("turn")) != (matter, f"M{revision}", row["turn"]):
                    continue
                expected = self._result_digest(account, receipt["number"], H3, "send", saved["payload"], result, saved["revision"])
                if not secrets.compare_digest(expected, saved["digest"]):
                    raise Failure("store.file_damaged", kind="ReceiptUnverified")
                operation = receipt["number"]
                break
            except (ValueError, TypeError, KeyError, AttributeError):
                raise Failure("store.file_damaged", kind="ReceiptUnverified") from None
        if operation is None:
            # A paper submission needs its own protected range manifest. Do
            # not infer that a text-only proof represents that submission.
            raise Failure("handover.refused", kind="UnprotectedInput")
        position = {"revision": revision, "entry_id": row["id"], "original_request": operation,
                    "accepted_at": row["at"], "answers": answers, "digest": digest}
        proof = self._position_proof(account, matter, **position)
        return {**position, "accepted_at": clock.read(position["accepted_at"]), "proof": proof}

    def _restore_text_revision(self, db: sqlite3.Connection, *, account: str, matter: str, proof: str,
                               accepted_at, **position: Any) -> Answer:
        self._owned(db, account, matter)
        position = {**position, "answers": position.get("answers"), "accepted_at": clock.written(accepted_at)}
        if not secrets.compare_digest(self._position_proof(account, matter, **position), proof):
            raise Failure("handover.refused", kind="RecoveryProof")
        revision = position["revision"]
        if revision < self._inbox_revision(db, matter):
            raise Failure("handover.refused", kind="RecoveryProof")
        prior = db.execute("SELECT * FROM recovery_revision WHERE matter=? ORDER BY revision DESC LIMIT 1", (matter,)).fetchone()
        if prior and (prior["revision"] > revision or (prior["revision"] == revision and prior["proof"] != proof)):
            raise Failure("handover.refused", kind="RecoveryProof")
        if prior and prior["state"] == "missing" and prior["revision"] != revision:
            raise Failure("handover.refused", kind="MissingRevision")
        local = db.execute("SELECT id,at,words,answers FROM entry WHERE matter=? AND number=? AND whose='message'",
                           (matter, revision)).fetchone()
        if local:
            words = self._unlock(local["words"], matter, "entry", revision, "words")
            answer = f"M{local['answers']}" if local["answers"] else None
            actual = self._text_digest(account, matter, revision, local["id"], words, answer)
            if (local["id"], local["at"], answer, actual) == (
                    position["entry_id"], position["accepted_at"], position["answers"], position["digest"]):
                if prior and prior["state"] == "missing":
                    db.execute("UPDATE recovery_revision SET state='resupplied',resupplied_at=? WHERE matter=? AND revision=?",
                               (moment_now(), matter, revision))
                    self._next_change(db, matter)
                return {"state": "current"}
        if prior and prior["proof"] == proof and prior["state"] == "missing":
            return {"state": "missing"}
        db.execute("""INSERT INTO recovery_revision VALUES (?,?,?,?,?,?,?,?,'missing',?,NULL)
                      ON CONFLICT(matter,revision) DO UPDATE SET entry_id=excluded.entry_id,
                      original_request=excluded.original_request,accepted_at=excluded.accepted_at,answers=excluded.answers,
                      digest=excluded.digest,proof=excluded.proof,state='missing',observed_at=excluded.observed_at,resupplied_at=NULL""",
                   (matter, revision, position["entry_id"], position["original_request"], position["accepted_at"],
                    position["answers"], position["digest"], proof, moment_now()))
        active = db.execute("SELECT * FROM turn WHERE matter=? AND state IN ('waiting','running') ORDER BY purpose", (matter,)).fetchone()
        if active:
            self._change_turn(db, active, state="paused", code="handover.refused", worker=None, held_until=None)
        else:
            self._next_change(db, matter)
        return {"state": "missing"}

    # ------------------------------------------------------------------------------------------------------ H28, save a step ---

    def _save_step(self, db: sqlite3.Connection, *, account: str, turn: str, step: str, state: str, code: str | None = None,
                   produced: str | None = None, working: str | None = None, instructions: str | None = None, model: str | None = None,
                   tokens_in: int = 0, tokens_out: int = 0, cost: int = 0, line: str | None = None, event: str | None = None,
                   hold: int | None = None) -> Answer:
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]
        if not step.startswith(turn + "/"):
            raise refused("H28 save_step", "step", "this step is not one of the turn's", "Build the step's name from its turn.")
        if step.split("/")[1] in STORES_OWN:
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
            # A paper's pages read by a model (DR-046), or looked at again (CR-05), count in the cost, and not towards the calls a turn may
            # make while it reasons.
            calls = 0 if step.split("/")[1] in ("reading", "look") else 1
            db.execute("UPDATE turn SET calls = calls + ?, cost = cost + ?, total_cost = total_cost + ? WHERE id = ?", (calls, cost, cost, turn))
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

    def _projection_issues(self, db: sqlite3.Connection, matter: str, projection: dict) -> list[tuple[dict, Any]]:
        updates, named = [], set()
        for issue in projection.get("issues") or []:
            existing, name = issue.get("label"), issue.get("name")
            # With its label an issue keeps the name that the board has for it, whether or not the name is given too.
            if not (existing or name) or not issue["standing"].strip():
                raise _projection_refused("issues", "each issue gives its existing X label, or a name where it is new, and says where it stands")
            if existing:
                row = db.execute("SELECT * FROM dispute WHERE matter=? AND number=? ORDER BY version DESC LIMIT 1",
                                 (matter, labels.read(existing).number)).fetchone()
                if not row or (issue["state"] == "removed" and row["state"] == "proposed"):
                    raise _projection_refused("issues", "an existing issue's X label names an issue already on the board, and an issue only proposed cannot be marked removed")
                identity = row["named"]
            else:
                if not name.strip() or issue["state"] != "current":
                    raise _projection_refused("issues", "a new issue has a name and is current")
                identity = self._key.fingerprint(matter, "X", " ".join(name.split()))
                row = db.execute("SELECT * FROM dispute WHERE matter=? AND named=? ORDER BY version DESC LIMIT 1",
                                 (matter, identity)).fetchone()
            if identity in named:
                raise _projection_refused("issues", "the same issue is listed twice")
            named.add(identity)
            updates.append((issue, row))
        return updates

    def _validate_projection(self, db: sqlite3.Connection, turn: sqlite3.Row, revision: int, words: str, form: str, projection: dict | None) -> None:
        """What the store holds to for the matter's own sake: whose draft, copy, issue and answer each is. Whether a source is there, and whether a
        last day comes out, is for code's checks and the independent reader (H24, CR-06)."""
        matter = turn["matter"]
        self._validate_folder_use(db, turn["account"], words, projection)
        if any((projection or {}).get(name) is not None for name in ON_THE_BOARD) and self._later_of(db, turn["id"]) and revision != self._inbox_revision(db, matter):
            raise _projection_refused("projection", "nothing changes the matter board, because the advocate has written since what this message is about")
        draft = (projection or {}).get("draft")
        if bool(draft) != (form == "draft"):
            raise _projection_refused("form", "only a draft carries a draft in the projection, and a draft always does")
        if draft:
            self._validate_draft(db, matter, revision, words, draft)
        self._validate_outward(db, matter, words, form, projection)
        supplied = {label for point in labels.cited_in(words) for label in point.cites if label.startswith("S")}
        if supplied:
            answers = self._last_answers(db, matter)
            for link in (projection or {}).get("resolutions") or []:
                question, answer = labels.read(link["question"]).number, labels.read(link["answer"]).number
                answers[question] = max(answer, answers.get(question, 0))
            for label in supplied:
                source = self._stands_for(db, matter, label)
                if source and source.get("warning_question") and answers.get(labels.read(source["warning_question"]).number) != labels.read(
                        source["assurance_message"]).number:
                    raise _projection_refused("projection", "a paper carrying a warning is relied on only after the advocate has answered NM's warning question about it")
        if not projection:
            return
        for point in projection.get("comparison") or []:
            number=labels.read(point["entry"]).number
            if not point["reason"].strip() or not db.execute("SELECT 1 FROM entry WHERE matter=? AND number=? AND whose='reply'",(matter,number)).fetchone():
                # Told to the lead like every other board refusal, so a slip is put right rather than ending the turn (live run, 22 December 2026).
                raise _projection_refused("comparison", "each point names an earlier saved reply of NM's by its label and gives its reason; "
                                                        "leave comparison empty when no earlier reply of NM's is affected")
        self._projection_issues(db, matter, projection)
        for link in projection.get("resolutions") or []:
            question, answer = self._asked_last(db, matter, link["question"]), labels.read(link["answer"]).number
            if not question < answer <= revision:
                raise _projection_refused("resolutions", "a resolution links an earlier unanswered question that NM asked to a later message of the advocate's; leave resolutions out when NM asked no question")
            asked = db.execute("SELECT whose FROM entry WHERE matter=? AND number=?", (matter, question)).fetchone()
            given = db.execute("SELECT whose FROM entry WHERE matter=? AND number=?", (matter, answer)).fetchone()
            if not asked or asked["whose"] != "question" or not given or given["whose"] != "message":
                raise _projection_refused("resolutions", "a resolution's question must be a question NM asked and its answer a later message of the advocate's; leave resolutions out when NM asked no question")
            if wrong := self._settles_nothing(db, matter, question, answer):
                raise _projection_refused("resolutions", wrong)
        if wrong := self._wrong_with_open(db, matter, revision, projection):
            raise _projection_refused("open_questions", wrong)

    def _validate_draft(self, db, matter, revision, words, draft):
        if not all(draft[field].strip() for field in ("document", "audience", "instrument", "blanks", "conflicts")):
            raise _draft_refused("give its document, audience, instrument, blanks and conflicts, none of them empty")
        if not draft_matches(draft, words):
            raise _draft_refused("the response does not hold the instrument exactly as handed in")
        previous = draft.get("previous")
        if previous:
            number = labels.read(previous).number
            if number >= revision:
                raise _draft_refused("previous names a label that is not an earlier message in this conversation; for a first draft leave previous, changes and checks out")
            if not all((draft.get(field) or "").strip() for field in ("changes", "checks")):
                raise _draft_refused("a redraft of an earlier reviewed draft gives both its changes and its checks")
            try:
                self._draft_record(db, matter, number)
            except Failure as failure:
                raise _draft_refused("previous does not name an earlier reviewed draft of NM's; for a first draft leave previous, changes and checks out") from failure
        elif draft.get("changes") or draft.get("checks"):
            raise _draft_refused("only a redraft of an earlier reviewed draft gives changes and checks; leave them out of a first draft")
        if draft.get("omissions") and not draft["instrument"].startswith(OMISSION_MARK + "\n"):
            raise _draft_refused("a draft that leaves out an instructed item begins its instrument with the omission mark")
        for at, omission in enumerate(draft.get("omissions") or [], 1):
            if said := next((label for label in (omission["source"], omission["instruction"]) if self._in_rehearsal(db, matter, label) == CERTAIN), None):
                raise _draft_refused(f"omission {at} names {said}, which {SAID_IN_REHEARSAL}")
            instruction = labels.read(omission["instruction"]).number
            source = labels.read(omission["source"])
            prior = self._stands_for(db, matter, omission["source"])
            message = self._stands_for(db, matter, omission["instruction"])
            if (not omission["item"].strip() or not omission["risk"].strip() or not prior or not message
                    or prior.get("unavailable") or prior.get("historical")
                    or (source.kind == "M" and prior["points_to"] not in (THEIR_MESSAGE, THEIRS_IN_REHEARSAL))
                    or message["points_to"] not in (THEIR_MESSAGE, THEIRS_IN_REHEARSAL) or instruction > revision
                    or (source.kind == "M" and instruction < source.number)
                    or (source.kind == "D" and instruction < prior.get("submitted_revision",instruction))):
                raise _draft_refused(f"omission {at} needs the item and its risk, the advocate's own instruction to leave it out, and a current "
                                     "paper or message of the advocate's that the instruction came after")
        for at, conflict in enumerate(draft.get("sworn_conflicts") or [], 1):
            fact, wording = conflict["fact"].strip(), conflict["wording"].strip()
            prior = self._stands_for(db, matter, conflict["prior"])
            if (not fact or not wording or wording not in draft["instrument"] or not prior
                    or prior["points_to"] in ("NM's question", "NM's reply")):
                raise _draft_refused(f"sworn conflict {at} needs the fact, wording that appears in the instrument as written, and a paper or "
                                     "message of the advocate's as its prior source")
            if confirmation := conflict.get("confirmation"):
                if self._in_rehearsal(db, matter, confirmation) == CERTAIN:
                    raise _draft_refused(f"sworn conflict {at} is confirmed by {confirmation}, which {SAID_IN_REHEARSAL}")
                confirmed = labels.read(confirmation).number
                source = labels.read(conflict["prior"])
                # Older stored papers lack their submitting message identity.
                # Require a fresh confirmation at the current input revision.
                prior_revision = source.number if source.kind == "M" else prior.get("submitted_revision", revision - 1)
                message = self._stands_for(db, matter, confirmation)
                if (confirmed > revision or confirmed <= prior_revision
                        or not message or message["points_to"] not in (THEIR_MESSAGE, THEIRS_IN_REHEARSAL)):
                    raise _draft_refused(f"sworn conflict {at} is confirmed only by a later message of the advocate's, after its prior source")
            elif not (wording.startswith("[") and wording.endswith("]")):
                raise _draft_refused(f"sworn conflict {at} is unconfirmed, so its wording stays a bracketed placeholder in the instrument")

    def _validate_outward(self, db, matter, words, form, projection):
        projection = projection or {}
        title, draft, outward = (projection.get(field) for field in ("title", "draft", "outward"))
        protection = projection.get("protection") or []
        if title is not None and not safe_title(title):
            raise _projection_refused("title", "the matter name is plain text of 1 to 100 characters")
        for one in protection:
            original = self._stands_for(db, matter, one["source"])
            if (not one["reason"].strip() or not original or original.get("unavailable") or original.get("historical")
                    or original["points_to"] in ("NM's question", "NM's reply")
                    or not one["hints"] or any(not hint.strip() for hint in one["hints"])):
                raise _projection_refused("protection", "each protection names a current paper or message, the reason, and every identifying hint")
        if form in ("draft", "question") and outward:
            raise _projection_refused("outward", "a draft or a question carries no separate outward copy; leave outward out")
        if draft:
            visible = [title, draft["document"], draft["audience"], draft["instrument"]]
        elif outward and outward["mode"] != "held":
            copy = outward.get("words")
            if (outward["mode"] == "same") != (copy is None):
                raise _projection_refused("outward", "an outward copy in mode same gives no words of its own, and in any other shown mode it gives them")
            text = words if copy is None else copy
            private = {label for point in labels.cited_in(words) for label in point.labels}
            if not {label for point in labels.cited_in(text) for label in point.labels} <= private:
                raise _projection_refused("outward", "the outward copy cites only sources that the response cites")
            if self._outward_text(db, matter, text, outward.get("source_names")) != outward.get("rendered"):
                raise _projection_refused("outward", "the outward copy's rendered text is not what NM renders from its words and source names")
            visible = [title, outward["rendered"]]
        else:
            if outward and any(outward.get(field) for field in ("words", "rendered", "source_names")):
                raise _projection_refused("outward", "a held outward copy gives no words, rendered text or source names")
            visible = [title]
        if not clear_projection(protection, *visible):
            raise _projection_refused("protection", "the matter name, draft or outward copy still shows every hint of a protected identity")

    def _commit_projection(self, db: sqlite3.Connection, account: str, matter: str, number: int, projection: dict) -> None:
        for issue, row in self._projection_issues(db, matter, projection):
            if row is None:
                label = self._name_dispute(db, account=account, matter=matter, name=issue["name"])["label"]
                row = db.execute("SELECT * FROM dispute WHERE matter=? AND number=? ORDER BY version DESC LIMIT 1",
                                 (matter, labels.read(label).number)).fetchone()
            version = row["version"] + 1
            identity = row["number"]
            name = self._unlock(row["name"], matter, "dispute", identity, row["version"], "name")
            db.execute("INSERT INTO dispute (matter,number,version,name,named,standing,reply,state,at,stamp,priority) "
                       "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (matter, identity, version, self._lock(name, matter, "dispute", identity, version, "name"),
                        row["named"], self._lock(issue["standing"], matter, "dispute", identity, version, "standing"),
                        number, issue["state"], moment_now(), stamp(), issue["priority"]))
        self._say_how_they_stand(db, matter, number, projection)

    def _assign_review(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, expected_revision: int,
                       words: str, form: str, setting: str, step: str, projection: dict | None = None) -> Answer:
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]
        if not self._holds(row, hold):
            return {"assigned": "stopped"}
        try:
            belongs, role, lead_round, reading_round = step.split("/")
            if (belongs, role, reading_round) != (turn, "review", "1") or not lead_round.isdecimal():
                raise ValueError
        except ValueError:
            raise Failure("handover.refused", kind="ReviewMissing") from None
        name = identifiers.step_name(turn, "review-assignment", lead_round)
        done = db.execute("SELECT 1 FROM step WHERE turn=? AND name=? AND state='done'", (turn, name)).fetchone()
        # An assignment already made was made at its own revision: a turn run again replays it as it was, though messages came since.
        # Those are read at the turn's first lead step not yet done. A new assignment needs the current revision.
        if not done and self._goes_by(db, row) != expected_revision:
            return {"assigned": "stale"}
        kept = self._shown_already(db, row, lead_round, expected_revision, words, form, projection)
        if not kept:
            self._validate_projection(db, row, expected_revision, words, form, projection)
        candidate = candidate_fingerprint(self._key, matter, kept["made_in"] if kept else turn, expected_revision, form, words, projection)
        assignment = self._key.fingerprint("independent reading", candidate, setting, name)
        prior = db.execute("SELECT state,produced FROM step WHERE turn=? AND name=?", (turn, name)).fetchone()
        if prior:
            if prior["state"] != "done" or self._unlock(prior["produced"], matter, "step", name, "produced") != assignment:
                raise Failure("handover.refused", kind="ReviewMissing")
        else:
            if not self._legal_work(db, matter):
                self._next_change(db, matter)  # The page is told at once that legal work has begun here.
            self._done_step(db, matter, turn, name, assignment)
        return {"assigned": "yes"}

    def _record_review(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, expected_revision: int,
                       words: str, form: str, lead_models: list[str], reader: str, setting: str,
                       step: str, mode: str, inspections: list[str], findings: str, supplied: list[str] | None = None,
                       projection: dict | None = None, outcome: str = "pass", objections: list[dict] | None = None,
                       checks: list[dict] | None = None, more: bool = False, after: list[int] | None = None) -> Answer:
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]
        if self._holds(row,hold) and self._registry()["faults"]:
            self._fault_work_guard(db,account=account,turn=turn,hold=hold)
            self._fault_check_values({"reader":reader,"setting":setting,"model":lead_models})
        kept = self._shown_already(db, row, step.split("/")[2], expected_revision, words, form, projection)
        made_in = kept["made_in"] if kept else turn
        actual_leads = set(kept["models"]) if kept else {one[0] for one in db.execute(
            "SELECT DISTINCT model FROM step WHERE turn=? AND name LIKE ? AND state='done' AND model IS NOT NULL", (turn, turn + "/lead/%"))}
        if (not self._holds(row, hold) or self._goes_by(db, row) != expected_revision
                or actual_leads != set(lead_models) or not actual_leads or (form == "draft" and reader in actual_leads)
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
            candidate = candidate_fingerprint(self._key, matter, made_in, expected_revision, form, words, projection)
            name = identifiers.step_name(turn, "review-assignment", lead_round)
            assignment = db.execute("SELECT state,produced FROM step WHERE turn=? AND name=?", (turn, name)).fetchone()
            expected = self._key.fingerprint("independent reading", candidate, setting, name)
            if (not assignment or assignment["state"] != "done"
                    or self._unlock(assignment["produced"], matter, "step", name, "produced") != expected):
                raise ValueError
            raw = json.loads(self._unlock(review["produced"], matter, "step", step, "produced"))
            decision = json.loads(raw["output"])
            expected_decision = {"mode": mode, "outcome": outcome, "findings": findings, "objections": objections or []}
            if "supplied" in decision:
                expected_decision["supplied"] = supplied
            # CR-24: what a reader decides before it has the response is no decision on it.
            if raw["asks"] or raw.get("seen") is False or decision != expected_decision:
                raise ValueError
            # DR-047: a reading that still holds the candidate back is recorded only as the turn's last, after the earlier ones held it. What the
            # advocate has already (CR-17) cannot be held back, and whatever its reading finds is shown with it.
            released = holds(decision)
            if released and not kept and self._held_readings(db, matter, turn, lead_round) < READINGS - 1:
                raise ValueError
            kinds = set()
            exact_supplied = set()
            actual = {}
            in_place = {opened_in_place(label) for label in held_law(words, projection)}
            # CR-24: a reading can go on from those of the turn's earlier candidates, by the same reader.
            if sorted({*(after or ()), int(lead_round)}) != [*(after or ()), int(lead_round)]:
                raise ValueError
            for candidate_round in (*(after or ()), int(lead_round)):
                this_one = candidate_round == int(lead_round)
                for round_no in range(1, number if this_one else self._last_round(db, turn, candidate_round) + 1):
                    prior_name = identifiers.step_name(turn, "review", candidate_round, round_no)
                    prior = db.execute("SELECT state,produced,model,instructions FROM step WHERE turn=? AND name=?", (turn, prior_name)).fetchone()
                    if not prior or prior["state"] != "done" or prior["model"] != reader or prior["instructions"] != setting:
                        raise ValueError
                    earlier = json.loads(self._unlock(prior["produced"], matter, "step", prior_name, "produced"))
                    for ordinal, ask in enumerate(earlier["asks"], 1):
                        actual[identifiers.step_name(turn, "review-source", candidate_round, round_no, ordinal)] = ask
                # What code opened for the reader itself, straight from the library, because the response rests on it. An earlier candidate may have rested on
                # other law than this one does.
                for one in db.execute("SELECT name,produced FROM step WHERE turn=? AND name LIKE ? AND state='done'",
                                      (turn, f"{turn}/review-source/{candidate_round}/0/%")).fetchall():
                    opened = json.loads(self._unlock(one["produced"], matter, "step", one["name"], "produced"))
                    if this_one and (opened["tool"], opened["given"]) not in in_place:
                        raise ValueError
                    actual[one["name"]] = opened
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
                    exact_supplied |= supplied_opened(ask["tool"], ask["given"], answer["labels"])
            cited_supplied = supplied_law(words, projection)
            eligible = supplied or []
            if set(eligible) != cited_supplied or len(eligible) != len(cited_supplied) or (eligible and "supplied" not in decision):
                raise ValueError
            if any((found := self._stands_for(db, matter, label)) is None or found["historical"] for label in cited_supplied):
                raise ValueError
            # CR-18: what ends work that was shown in parts is read in full with them, however short it is.
            if not kept and reading_lacks(mode, kinds, exact_supplied, form, words, projection,
                                          whole=reads_the_whole(form, more, self._parts_shown(db, matter, turn))):
                raise ValueError
        except (ValueError, TypeError, KeyError, IndexError):
            raise Failure("handover.refused", kind="ReviewMissing") from None
        shown = open_objections(decision)
        # The lead waits for the reading, so the entries on the board that it had before it are those that wait for one now.
        evidence = json.dumps({"step": step, "inspections": inspections, "findings": findings, "lead_models": sorted(actual_leads),
                               "mode": mode, "hold": hold, "supplied": sorted(eligible), "notes": self._notes_to_read(db, matter, made_in),
                               **({"objections": shown} if shown else {}), **({"released": True} if released else {}),
                               **({"checks": checks} if checks else {}), **({"more": True} if more else {})})
        receipt = self._key.fingerprint("review", candidate, reader, setting, evidence)
        db.execute("INSERT INTO review_assessment VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                   (receipt, matter, made_in, expected_revision, candidate, reader, setting,
                    self._lock(evidence, matter, made_in, receipt), moment_now()))
        if kept:
            self._was_read(db, matter, kept["row"], receipt, held=released, projection=projection)
        return {"receipt": receipt}

    @staticmethod
    def _last_round(db: sqlite3.Connection, turn: str, lead_round: int) -> int:
        """How many rounds the independent reader made on what one round of the lead handed in."""
        return max((int(one["name"].rpartition("/")[2]) for one in db.execute(
            "SELECT name FROM step WHERE turn=? AND name LIKE ? AND state='done'", (turn, f"{turn}/review/{lead_round}/%"))), default=0)

    def _held_readings(self, db: sqlite3.Connection, matter: str, turn: str, lead_round: str) -> int:
        """How many of the turn's candidates before this round the independent reading held back, since the last part of the work that went out: each
        part has its own readings (CR-18)."""
        parts = [one["name"].split("/")[2:] for one in db.execute("SELECT name FROM step WHERE turn=? AND name LIKE ? AND state='done'", (turn, turn + "/shown/%"))]
        since = max((int(one[0]) for one in parts if len(one) == 1 and int(one[0]) < int(lead_round)), default=0)
        return len(self._held_rounds(db, matter, turn, since, int(lead_round)))

    def _held_rounds(self, db: sqlite3.Connection, matter: str, turn: str, since: int = 0, upto: float = float("inf")) -> dict[int, list[str]]:
        """The turn's lead rounds, between two of them, whose candidate the independent reading's decision held back: each with the parts of the work
        that this reading had before it once more."""
        last: dict[str, tuple[int, str, bytes]] = {}
        for one in db.execute("SELECT name, produced FROM step WHERE turn=? AND name LIKE ? AND state='done'", (turn, turn + "/review/%")):
            _, role, round_name, number = one["name"].rsplit("/", 3)
            if role == "review" and since < int(round_name) < upto and number.isdecimal() and int(number) >= last.get(round_name, (0,))[0]:
                last[round_name] = (int(number), one["name"], one["produced"])
        held = {}
        for round_name, (_, name, produced) in last.items():
            # A round's last reading either asked for more or decided; a decision saved that cannot be read could never have let the
            # round end, so it is not passed over here.
            raw = json.loads(self._unlock(produced, matter, "step", name, "produced"))
            decision = json.loads(raw["output"]) if not raw.get("asks") and raw.get("seen") is not False else None
            if isinstance(decision, dict) and decision.get("outcome") in ("pass", "hold") and holds(decision):
                held[int(round_name)] = raw.get("parts", [])
        return held

    def _issue_checked(self, db: sqlite3.Connection, *, review: str, question: bool = False,
                       projection: dict | None = None, more: bool = False, **fields: Any) -> Answer:
        if (fields["form"] == "question") != question or question and more:
            raise Failure("handover.refused", kind="QuestionReceiptMissing")
        row = self._owned_turn(db, fields["account"], fields["turn"])
        if self._missing_revision(db, row["matter"]):
            raise Failure("handover.refused", kind="MissingRevision")
        if not self._holds(row, fields["hold"]):
            return {"saved": "no", "state": row["state"]}
        if self._goes_by(db, row) != fields["expected_revision"]:
            return {"saved": "no", "state": "running", "stale": "yes"}
        candidate = candidate_fingerprint(self._key, row["matter"], fields["turn"], fields["expected_revision"], fields["form"], fields["words"], projection)
        proof = db.execute("SELECT * FROM review_assessment WHERE receipt=? AND matter=? AND turn=?", (review, row["matter"], fields["turn"])).fetchone()
        # DR-045: only a draft must be read by a model other than the lead's.
        if (not proof or proof["candidate"] != candidate or (fields["form"] == "draft" and proof["reader"] in fields["models"])
                or proof["setting"] not in fields["instructions"]):
            raise Failure("handover.refused", kind="ReviewMissing")
        evidence = self._unlock(proof["evidence"], row["matter"], fields["turn"], review)
        actual = json.loads(evidence)
        if (self._key.fingerprint("review", candidate, proof["reader"], proof["setting"], evidence) != review
                or actual.get("hold") != fields["hold"] or actual.get("lead_models") != sorted(fields["models"]) or actual.get("more", False) != more):
            raise Failure("handover.refused", kind="ReviewMissing")
        cited_supplied = supplied_law(fields["words"], projection)
        if (set(actual.get("supplied", [])) != cited_supplied
                or any((found := self._stands_for(db, row["matter"], label)) is None or found["historical"] for label in cited_supplied)):
            raise Failure("handover.refused", kind="ReviewMissing")
        self._validate_projection(db, row, fields["expected_revision"], fields["words"], fields["form"], projection)
        if (fields.get("name") or None) != ((projection or {}).get("title") or None):
            raise Failure("handover.refused", kind="ProjectionInvalid")
        lead_round = actual["step"].split("/")[2]
        part = {"step": identifiers.step_name(fields["turn"], "shown", lead_round), "open": actual.get("objections", []) if actual.get("released") else [],
                "readings": self._held_readings(db, row["matter"], fields["turn"], lead_round) + 1} if more else None
        saved = self._save_reply(db, question=question, checked_supplied=True, projection=projection, title_receipt=review, part=part,
                                 own={"round": int(lead_round)} if self._later_of(db, row["id"]) else None,
                                 **{**fields, "models": sorted({*fields["models"], proof["reader"]})})
        if saved["saved"] == "yes":
            for label in cited_supplied:
                one = labels.read(label)
                db.execute("UPDATE passage SET qualified_review=? WHERE matter=? AND kind='S' AND number=? AND place=?",
                           (review, row["matter"], one.number, one.place))
        return saved

    # A question that ended its turn (the form 'question') carries its unit on into the turn of the advocate's next message, also where they simply
    # typed it (CR-13); one from before that, into the turn of its first answer. One asked while NM worked (CR-08) does not: its answer joins the
    # work in hand, or is a message like any other once that work is done. So is a later answer to a question whose work has gone on already.

    #: Each turn of a matter that goes on with the unit of an earlier one.
    _GOES_ON = """WITH RECURSIVE goes_on(turn,unit) AS (
                             SELECT a.turn,q.turn FROM entry q JOIN reply f ON f.matter=q.matter AND f.number=q.number AND f.form='question'
                             JOIN entry a ON a.matter=q.matter AND a.number=(
                              SELECT min(n.number) FROM entry n WHERE n.matter=q.matter AND n.whose='message' AND (n.answers=q.number OR n.number>q.number
                               AND EXISTS (SELECT 1 FROM beside_entry b WHERE b.matter=q.matter AND b.entry=q.number AND b.kind='""" + GOES_ON + """')))
                             WHERE q.matter=? AND q.whose='question')"""

    def _earning_witness(self, db: sqlite3.Connection, *, account: str, turn: str) -> Answer:
        """The reply that settles a unit: NM's last word in a turn that is done. What it showed before that settles nothing (CR-07, CR-09)."""
        row = self._owned_turn(db, account, turn)
        if row["state"] != "done":
            return {"entry": None}
        reply = db.execute(self._GOES_ON + """, related(unit) AS (SELECT ? UNION SELECT g.turn FROM related t JOIN goes_on g ON g.unit=t.unit)
                            SELECT e.number FROM entry e JOIN reply r ON r.matter=e.matter AND r.number=e.number
                            JOIN related t ON t.unit=e.turn JOIN turn w ON w.id=e.turn AND w.state='done'
                            WHERE e.matter=? AND e.whose='reply' AND NOT EXISTS (
                             SELECT 1 FROM entry later JOIN reply l ON l.matter=later.matter AND l.number=later.number AND l.form<>?
                             WHERE later.matter=e.matter AND later.turn=e.turn AND later.number>e.number)
                            ORDER BY e.number DESC LIMIT 1""",
                           (row["matter"], turn, row["matter"], ASKED_AT_WORK)).fetchone()
        return {"entry": f"M{reply['number']}" if reply else None}

    #: A turn, and those whose work it goes on with: each ended with a question of NM's that a message of a later one answers.
    _WENT_BEFORE = """WITH RECURSIVE related(unit) AS (
                             SELECT ? UNION SELECT q.turn FROM related t JOIN entry a ON a.turn=t.unit
                             JOIN entry q ON q.matter=a.matter AND q.number=a.answers
                             JOIN reply f ON f.matter=q.matter AND f.number=q.number AND f.form='question'
                             WHERE a.matter=? AND a.whose='message' AND q.whose='question' AND """ + FIRST_ANSWER + ")"

    def _went_before(self, db: sqlite3.Connection, matter: str, turn: str) -> list[str]:
        return [one["unit"] for one in db.execute(self._WENT_BEFORE + " SELECT unit FROM related", (turn, matter))]

    def _earning_origin(self, db: sqlite3.Connection, *, account: str, turn: str) -> Answer:
        row = self._owned_turn(db, account, turn)
        # CR-17: what is shown and its later reading are one piece of work.
        turn = made["id"] if (made := self._reads_for(db, turn)) else turn
        # A message can follow a question of now and be the first answer to one from before that. It ends both, and is counted with the later work.
        root = db.execute(self._GOES_ON + """, related(unit) AS (SELECT ? UNION SELECT g.unit FROM related t JOIN goes_on g ON g.turn=t.unit)
                           SELECT r.unit FROM related r JOIN turn w ON w.id=r.unit WHERE NOT EXISTS (SELECT 1 FROM goes_on g WHERE g.turn=r.unit)
                           ORDER BY w.in_line DESC LIMIT 1""", (row["matter"], turn)).fetchone()
        if root is None:
            raise Failure("records.balance_differs", kind="OriginalUnits")
        return {"unit": root["unit"]}

    def _ask_question(self, db: sqlite3.Connection, *, review: str, reopens: str | None = None,
                      conflict: str | None = None, **fields: Any) -> Answer:
        row = self._owned_turn(db, fields["account"], fields["turn"])
        matter = row["matter"]
        if self._missing_revision(db, matter):
            raise Failure("handover.refused", kind="MissingRevision")
        if not self._holds(row, fields["hold"]):
            return {"saved": "no", "state": row["state"]}
        if self._goes_by(db, row) != fields["expected_revision"]:
            return {"saved": "no", "state": "running", "stale": "yes"}
        rehearsed = part_taken(fields.get("projection"))
        before = None if rehearsed else self._asked_before(db, matter, fields["words"], fields["expected_revision"], reopens, conflict)
        if before is not None:
            return {"saved": "no", "state": "running", "repeat": f"M{before}"}
        saved = self._issue_checked(db, review=review, question=True, **fields)
        if saved["saved"] == "yes" and not rehearsed:
            self._asks_again(db, matter, labels.read(saved["entry"]).number, fields["words"])
        return saved

    def _asked_before(self, db: sqlite3.Connection, matter: str, words: str, revision: int, reopens: str | None, conflict: str | None) -> int | None:
        """The place of the same question, where NM has asked it. An answered one is asked again only where a later message conflicts with its answer."""
        if (reopens is None) != (conflict is None):
            raise refused("H27 ask_question", "conflict", "a renewed question needs both its earlier question and new conflicting input",
                          "Name the earlier question and the actual later message.")
        if reopens:
            previous = labels.read(reopens).number
            later = labels.read(conflict).number
            answer = self._last_answers(db, matter).get(previous)
            evidence = db.execute("SELECT 1 FROM entry WHERE matter=? AND number=? AND whose='message'", (matter, later)).fetchone()
            cited = {label for group in labels.cited_in(words) for label in group.labels}
            if not answer or not evidence or not answer < later <= revision or not {reopens, conflict} <= cited:
                raise refused("H27 ask_question", "conflict", "no later cited advocate message reopens an answered question",
                              "Use the existing answer or identify the new conflicting input in the question.")
        return self._asked_already(db, matter).get(self._asks(words))

    def _save_reply(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, expected_revision: int, words: str, form: str, instructions: list[str],
                    models: list[str], library: str | None = None, name: str | None = None, question: bool = False,
                    checked_supplied: bool = False, projection: dict | None = None, title_receipt: str | None = None, part: dict | None = None,
                    own: dict | None = None, law: list[dict] | None = None, figures: list[dict] | None = None,
                    courts: list[str] | None = None) -> Answer:
        if (form == "question") != question:
            raise Failure("handover.refused", kind="QuestionReceiptMissing")
        if not checked_supplied and (form == "draft" or any(label.startswith("S") for point in labels.cited_in(words) for label in point.cites)):
            raise Failure("handover.refused", kind="ReviewMissing")
        row = self._owned_turn(db, account, turn)
        matter = row["matter"]
        # CR-02: an answer that no independent reading has read rests on nothing: it cites no source and comes from no research.
        if form == CONVERSATION and (projection or name or title_receipt or any(point.cites or point.misread for point in labels.cited_in(words))
                                     or db.execute("SELECT 1 FROM step WHERE turn=? AND name LIKE ?", (turn, turn + "/library/%")).fetchone()):
            raise Failure("handover.refused", kind="ReviewMissing")
        if self._missing_revision(db, matter):
            raise Failure("handover.refused", kind="MissingRevision")
        if not words.strip():
            raise refused("H26 save_reply", "words", "there is nothing in the reply", "Give the reply's words.")
        if not self._holds(row, hold):
            # Stopped, deleted, or claimed by another since. The hand-in is kept as a step, and nothing is shown.
            return {"saved": "no", "state": row["state"]}
        self._fault_work_guard(db,account=account,turn=turn,hold=hold)
        self._fault_check_values({"model":models,"instructions":instructions,"edition":library})
        if self._moved_on(db, row, expected_revision):
            return {"saved": "no", "state": "running", "stale": "yes"}
        if row["purpose"]!="ordinary" and not own:
            raise Failure("handover.refused",kind="StandingScope")
        library=self._actual_work_edition(db,matter,turn)
        number = self._add_reply(db, matter, turn, whose="question" if question else "reply", words=words, form=form, instructions=instructions,
                                 models=models, library=library, projection=projection)
        if projection:
            self._commit_projection(db, account, matter, number, projection)
            self._record_changes(db,matter,turn,projection.get("comparison"))
        if form != CONVERSATION:
            self._record_work_provenance(db,matter,number,turn,library,title_receipt,projection,words)
            self._count_days_left(db, account, matter, number, words)
            self._date_the_law(db, matter, number, law)
            self._name_courts(db, matter, number, courts)
            self._name_what_was_missed(db, matter, number, projection)
        self._count_checks(db, figures)
        if title_receipt and name:
            self._name_matter(db, matter, name, number, expected_revision, title_receipt)
        if part:
            # CR-09: the advocate has this part of the work, and the lead goes on with the rest. What it is told of this part is kept with it.
            issues = [{"label": one["label"], "name": one["name"]} for one in self._disputes(db, account=account, matter=matter)["disputes"]
                      if one["reply"] == f"M{number}"]
            self._done_step(db, matter, turn, part["step"], json.dumps({"entry": f"M{number}", "issues": issues, "open": part["open"],
                                                                        "readings": part["readings"]}, ensure_ascii=False))
            return {"saved": "yes", "state": row["state"], "entry": f"M{number}"}
        if own:
            # CR-17: what NM says of its own after a later reading belongs to that reading, which goes on until this has been read as well.
            self._read_later(db, matter, number, turn, own["round"], expected_revision, beside=own.get("beside"), receipt=title_receipt)
            return {"saved": "yes", "state": row["state"], "entry": f"M{number}"}
        self._change_turn(db, row, state="done", code=None, held_until=None, worker=None, ended=moment_now())
        return {"saved": "yes", "state": "done", "entry": f"M{number}"}

    def _name_matter(self, db: sqlite3.Connection, matter: str, name: str, number: int, revision: int, receipt: str) -> None:
        """The name that an independent reading has read with this entry. A later one stays."""
        kept = self._title_record(db, db.execute("SELECT * FROM matter WHERE id=?", (matter,)).fetchone())
        if kept and kept["revision"] > revision:
            return
        title = {"name": name, "revision": revision, "entry": number, "review": receipt,
                 "proof": self._key.fingerprint("checked title", matter, name, str(revision), str(number), receipt)}
        db.execute("UPDATE matter SET title = ? WHERE id = ?", (self._lock(json.dumps(title), matter, "title"), matter))
