"""P5 owner of quarantined bytes, their one-time submission and local disposal."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import sqlite3
from datetime import timedelta
from functools import partial

from nm.matter_store.cards import H3, H7, PAPER_COMMANDS
from nm.matter_store.shared import Answer, Shared, moment_now
from nm.paper_reader import PART, Reader
from nm.shared import clock, identifiers
from nm.shared.cards import Card
from nm.shared.failures import Failure


class Papers(Shared):
    def _paper_commands(self, reader: Reader | None) -> None:
        self._reader = reader
        for task in PAPER_COMMANDS:
            setattr(self, task, self._writes(H3, task, partial(self._stage, task)))
        self.paper_pages = self._reads(H7, "paper_pages", self._paper_pages)

    def _answered(self, db: sqlite3.Connection, given: Answer, request: str, card: Card, task: str) -> Answer | None:
        answer = super()._answered(db, given, request, card, task)
        if answer and task in PAPER_COMMANDS and answer["state"] in ("started", "received", "cleared"):
            # A historical part receipt confers no authority after disposal or expiry.
            row = db.execute("SELECT state,expires FROM paper_intake WHERE id=? AND account=? AND matter=?",
                             (answer["paper"], given["account"], given["matter"])).fetchone()
            if not row or row["expires"] <= moment_now() or row["state"] not in ("started", "received", "cleared"):
                raise Failure("access.not_yours")
        return answer

    def _stage(self, task: str, db: sqlite3.Connection, *, account: str, matter: str, binding: str,
               expected_revision: int, length: int, digest: str, paper: str | None = None,
               position: int | None = None, chunk: str | None = None, words: str | None = None) -> Answer:
        if self._reader is None:
            raise Failure("access.not_yours")
        scope = [account, matter, binding, expected_revision, length, digest]
        if task != "paper_cancel" and expected_revision != (0 if matter == "new" else self._inbox_revision(db, matter)):
            raise Failure("handover.refused", kind="InboxChanged")
        # A staging lifetime cannot be extended by retries. Unsubmitted bytes
        # are never served. Remove abandoned material on the next staging write.
        db.execute("DELETE FROM paper_intake WHERE state <> 'submitted' AND expires <= ?", (moment_now(),))
        if task == "paper_start":
            paper = identifiers.new("paper")
            expires = clock.written(clock.now() + timedelta(minutes=15))
            packet = self._lock(json.dumps({"scope": scope, "data": ""}), account, paper, "quarantine")
            db.execute("INSERT INTO paper_intake VALUES (?, ?, ?, 'started', ?, ?)", (paper, account, matter, expires, packet))
            return {"paper": paper, "state": "started"}

        row = db.execute("SELECT * FROM paper_intake WHERE id=? AND account=? AND matter=?", (paper, account, matter)).fetchone()
        if not row or row["state"] == "submitted" or row["packet"] is None:
            raise Failure("access.not_yours")
        payload = json.loads(self._unlock(row["packet"], account, paper, "quarantine"))
        if payload["scope"] != scope:
            raise Failure("access.not_yours")
        if task == "paper_cancel":
            return self._dispose(db, account, paper, "cancelled")
        data = base64.b64decode(payload["data"], validate=True)
        if task == "paper_part":
            if row["state"] not in ("started", "received") or len(data) != position * PART:
                raise Failure("handover.refused")
            try:
                piece = base64.b64decode(chunk, validate=True)
            except (binascii.Error, ValueError):
                raise Failure("handover.refused") from None
            if not piece or len(piece) != min(PART, length - len(data)):
                raise Failure("handover.refused")
            payload["data"] = base64.b64encode(data + piece).decode("ascii")
            state = "received"
        else:
            if len(data) != length or hashlib.sha256(data).hexdigest() != digest:
                raise Failure("handover.refused")
            if task == "paper_finalise" and row["state"] == "received":
                try:
                    payload["clearance"] = self._reader.check(data, digest)
                except Failure as fault:
                    if fault.code == "upload.malware":
                        return self._dispose(db, account, paper, "infected")
                    raise
                state = "cleared"
            elif task == "paper_submit" and row["state"] == "cleared":
                # The local evaluator reader is bounded, deterministic and has no
                # network, external writes or model call. Never inject a live service.
                try:
                    pages = self._reader.read(data, payload["clearance"])
                except Failure as fault:
                    if fault.code == "upload.malware":
                        return self._dispose(db, account, paper, "infected")
                    raise
                result = self._send(db, account=account, matter=matter, words=words, expected_revision=expected_revision)
                matter = result["matter"]
                count = db.execute("SELECT count(*) AS n FROM paper_intake WHERE matter=? AND state='submitted'", (matter,)).fetchone()
                for index, page in enumerate(pages, 1):
                    page["anchor"] = "D" + str(count["n"] + 1) + "." + str(index)
                saved = {"data": payload["data"], "clearance": payload["clearance"], "pages": pages}
                locked = self._lock(json.dumps(saved), account, matter, paper, "evidence")
                db.execute("UPDATE paper_intake SET state='submitted',matter=?,packet=? WHERE id=?", (matter, locked, paper))
                return {"paper": paper, "state": "submitted", "entry": result["entry"], "matter": matter, "turn": result["turn"]}
            else:
                raise Failure("handover.refused")
        packet = self._lock(json.dumps(payload), account, paper, "quarantine")
        db.execute("UPDATE paper_intake SET state=?,packet=? WHERE id=?", (state, packet, paper))
        return {"paper": paper, "state": state}

    @staticmethod
    def _dispose(db: sqlite3.Connection, account: str, paper: str, state: str) -> Answer:
        db.execute("UPDATE paper_intake SET state=?,packet=NULL WHERE id=? AND account=?", (state, paper, account))
        return {"paper": paper, "state": state}

    def _paper_pages(self, db: sqlite3.Connection, *, account: str, matter: str) -> Answer:
        self._owned(db, account, matter)
        if self._reader is None:
            raise Failure("access.not_yours")
        papers = []
        for row in db.execute("SELECT id,packet FROM paper_intake WHERE account=? AND matter=? AND state='submitted' ORDER BY id",
                              (account, matter)):
            paper = row["id"]
            saved = json.loads(self._unlock(row["packet"], account, matter, paper, "evidence"))
            data = base64.b64decode(saved["data"], validate=True)
            proof = saved["clearance"]
            if self._reader.check(data, proof["digest"]) != proof:
                raise Failure("upload.unchecked")
            papers.append({"paper": paper, "pages": saved["pages"]})
        return {"papers": papers}
