"""Synthetic R3 receipts at the existing accepted text and control boundaries."""
from __future__ import annotations

import json

from nm.matter_store.shared import refused
from nm.shared import clock, identifiers, labels
from nm.shared.failures import Failure


class Recovery:
    """Only explicit independent rehearsal positions participate. No text is copied."""
    def __init__(self, store, witness):
        self.store, self.witness = store, witness

    @staticmethod
    def scope(matter):
        return "work-position/" + matter

    @staticmethod
    def protects(card, task):
        return (card.number == "H3" and task in ("send", "send_in_view")
                or card.number == "H48" and task in ("stop", "continue", "control", "control_in_view"))

    @staticmethod
    def _accepted(head):
        if head and head.payload.get("phase") == "accepted":
            return head.payload
        if head and head.payload.get("phase") == "refused":
            return head.payload.get("before")
        return None

    def execute(self, card, task, given, save):
        account, request, selected = (given[key] for key in ("account", "request", "matter"))
        digest = self.store._payload_digest(given, request, card, task)
        action = "text" if card.number == "H3" else given.get("action", task)
        intent_id, result_id = "work-intent/" + request, "work-result/" + request
        prior = self.witness.replay(intent_id)
        result = self.witness.replay(result_id)
        if prior:
            intended = prior.payload
            if (intended["account"], intended["selected"], intended["digest"], intended["action"]) != (account, selected, digest, action):
                raise Failure("handover.refused", kind="RequestConflict")
            matter = intended["matter"]
        else:
            matter = identifiers.new("matter") if selected == "new" else selected
        scope = self.scope(matter)
        accepted_text = None
        if result and result.payload.get("phase") == "accepted" and action == "text":
            accepted_text = self._original_text(prior, result, account, matter, selected, request, digest)
        head = self.witness.read(scope)
        with self.store._database.reading() as db:
            self.store._account_available(db, account)
            self.store._check_scope(db, given)
            self.store._check_view(db, given)
            local = self.store._answered(db, given, request, card, task)
            if local and local.get("matter"):
                matter = local["matter"]
                scope = self.scope(matter)
            if local is not None and accepted_text:
                self._check_original_entry(db, accepted_text, local)
                return accepted_text["receipt"]
            if local is None and result and result.payload["phase"] == "accepted" and action != "text":
                # A previously acknowledged control whose ordinary receipt was
                # lost at the cutoff is an authenticated replay, never another
                # Stop or Continue under a new lease.
                return result.payload["receipt"]
            if local is None:
                self._preflight(db, given, action)
                if accepted_text:
                    self._require_original_turn(db, accepted_text)
        if accepted_text:
            # The independently accepted receipt must be reconstructed in this
            # transaction or remain held. Never create a replacement work unit.
            return self.store._database.write(lambda db: self._resupply_accepted(db, card, task, given, save, accepted_text))
        if local is not None and (prior is None or result and result.payload["phase"] == "accepted"):
            return local
        if result and result.payload["phase"] == "refused":
            raise Failure("handover.refused", kind="RequestConflict")
        head = self.witness.read(scope)
        if prior is None:
            if head and head.payload["phase"] == "pending":
                if action != "continue" or head.payload["action"] != "stop":
                    raise Failure("store.busy", kind="WorkPositionPending")
            intended = {"phase": "pending", "account": account, "matter": matter, "selected": selected,
                        "digest": digest, "action": action, "request": request,
                        "before": self._accepted(head) or (head.payload.get("before") if head else None)}
            prior = self.witness.commit(scope, head.sequence if head else 0, intent_id, intended)
        elif head is None or (head.operation != intent_id and result is None):
            raise Failure("store.busy", kind="WorkPositionPending")
        try:
            answer = local if local is not None else self.store._database.write(lambda db: save(db, matter if selected == "new" else None))
        except Failure as error:
            if error.code in ("access.not_yours", "handover.refused"):
                # The rejected transaction produced no ordinary receipt.
                if result is None:
                    self.witness.commit(scope, prior.sequence, result_id, intended | {"phase": "refused"})
            raise
        if result:
            if result.payload["phase"] != "accepted":
                raise Failure("handover.refused", kind="RequestConflict")
            return answer
        accepted = self._finish(account, matter, action, answer, intended)
        self.witness.commit(scope, prior.sequence, result_id, accepted)
        return answer

    def _original_text(self, prior, result, account, matter, selected, request, digest):
        accepted = result.payload
        text, receipt = accepted.get("text"), accepted.get("receipt")
        if (prior is None or result.scope != self.scope(matter) or prior.scope != result.scope
                or result.sequence != prior.sequence + 1
                or any(accepted.get(name) != value for name, value in {
                    "account": account, "matter": matter, "selected": selected, "request": request,
                    "digest": digest, "action": "text"}.items())
                or not isinstance(text, dict) or not isinstance(receipt, dict)
                or set(text) != {"revision", "entry_id", "original_request", "accepted_at", "answers", "digest", "proof"}
                or text["original_request"] != request or text["revision"] != accepted.get("revision")
                or receipt.get("matter") != matter or receipt.get("turn") != accepted.get("turn")
                or receipt.get("entry") != f"M{text['revision']}"
                or not identifiers.is_identifier(receipt.get("turn"), "turn")
                or not identifiers.is_identifier(text["entry_id"], "entry")):
            raise Failure("handover.refused", kind="RecoveryReceipt")
        try:
            if (clock.written(clock.read(text["accepted_at"])) != text["accepted_at"]
                    or self.store._position_proof(account, matter, **{name: value for name, value in text.items() if name != "proof"}) != text["proof"]):
                raise ValueError
        except (TypeError, ValueError):
            raise Failure("handover.refused", kind="RecoveryReceipt") from None
        return accepted

    def _require_original_turn(self, db, accepted):
        text, matter = accepted["text"], accepted["matter"]
        missing = self.store._missing_revision(db, matter)
        row = db.execute("SELECT id,account FROM turn WHERE matter=? AND state<>'done' AND purpose='ordinary'", (matter,)).fetchone()
        if (accepted["selected"] == "new" or missing is None
                or any(missing[name] != value for name, value in text.items())
                or row is None or (row["id"], row["account"]) != (accepted["turn"], accepted["account"])):
            # The protected metadata alone does not supply a new parent or
            # turn's missing local state. Hold for exact restoration evidence.
            raise Failure("handover.refused", kind="RecoveryReceipt")

    def _check_original_entry(self, db, accepted, answer, *, resupply=False):
        expected = accepted["receipt"]
        if resupply:
            # The recovered queue may now be waiting where the original receipt
            # recorded running. Work identity and the original content must match.
            if any(answer.get(name) != expected.get(name) for name in ("matter", "entry", "turn", "joined")):
                raise Failure("handover.refused", kind="RecoveryReceipt")
        elif answer != expected:
            raise Failure("handover.refused", kind="RecoveryReceipt")
        text, account, matter = accepted["text"], accepted["account"], accepted["matter"]
        row = db.execute("SELECT id,at,words,answers,turn FROM entry WHERE matter=? AND number=? AND whose='message'",
                         (matter, text["revision"])).fetchone()
        if row is None:
            raise Failure("handover.refused", kind="RecoveryReceipt")
        answers = f"M{row['answers']}" if row["answers"] is not None else None
        words = self.store._unlock(row["words"], matter, "entry", text["revision"], "words")
        actual = self.store._text_digest(account, matter, text["revision"], row["id"], words, answers)
        if (row["id"], row["at"], answers, row["turn"], actual) != (
                text["entry_id"], text["accepted_at"], text["answers"], accepted["turn"], text["digest"]):
            raise Failure("handover.refused", kind="RecoveryReceipt")

    def _resupply_accepted(self, db, card, task, given, save, accepted):
        account, request = accepted["account"], accepted["request"]
        self.store._account_available(db, account)
        self.store._check_scope(db, given)
        self.store._check_view(db, given)
        local = self.store._answered(db, given, request, card, task)
        if local is not None:
            self._check_original_entry(db, accepted, local)
            return accepted["receipt"]
        self._require_original_turn(db, accepted)
        answer = save(db)
        self._check_original_entry(db, accepted, answer, resupply=True)
        # The existing ordinary receipt is written in this transaction. Its
        # HMAC must bind the exact previously acknowledged response, rather
        # than a new queue observation or a new acceptance timestamp.
        row = db.execute("SELECT answer FROM request WHERE account=? AND number=?", (account, request)).fetchone()
        receipt = json.loads(row["answer"])
        if receipt["payload"] != accepted["digest"]:
            raise Failure("handover.refused", kind="RecoveryReceipt")
        receipt["result"] = accepted["receipt"]
        receipt["digest"] = self.store._result_digest(account, request, card, task, receipt["payload"],
                                                      receipt["result"], receipt["revision"])
        db.execute("UPDATE request SET answer=?,at=? WHERE account=? AND number=?",
                   (json.dumps(receipt), accepted["text"]["accepted_at"], account, request))
        return accepted["receipt"]

    def _preflight(self, db, given, action):
        account, matter = given["account"], given["matter"]
        if action == "text":
            revision = 0 if matter == "new" else self.store._inbox_revision(db, matter)
            if not given["words"].strip():
                raise refused("H3 send", "words", "there is nothing in the message", "Send some words.")
            if revision != given["expected_revision"]:
                raise Failure("handover.refused", kind="InboxChanged")
            missing = self.store._missing_revision(db, matter) if matter != "new" else None
            if missing and self.store._text_digest(account, matter, missing["revision"], missing["entry_id"], given["words"], given.get("answers")) != missing["digest"]:
                raise Failure("handover.refused", kind="MissingRevision")
            if given.get("answers"):
                question = labels.read(given["answers"]).number
                if not db.execute("SELECT 1 FROM entry WHERE matter=? AND number=? AND whose='question'", (matter, question)).fetchone() or question in self.store._answer_links(db, matter):
                    raise Failure("handover.refused")
            return
        row = self.store._open_turn(db, "H48", account, matter, ("waiting","running","paused") if action == "stop" else ("paused","stopped"))
        if given.get("turn") and (row["id"], row["change"], self.store._inbox_revision(db, matter)) != (
                given["turn"], given["expected_change"], given["expected_revision"]):
            raise Failure("handover.refused", kind="InboxChanged")
        if action == "continue" and self.store._missing_revision(db, matter):
            raise Failure("handover.refused", kind="MissingRevision")

    def _finish(self, account, matter, action, answer, intended):
        with self.store._database.reading() as db:
            row = self.store._owned_turn(db, account, answer["turn"])
            revision = self.store._inbox_revision(db, matter)
            text = (intended["before"] or {}).get("text")
            if action == "text":
                text = self.store._protected_text_revision(db, account=account, matter=matter)
                text["accepted_at"] = clock.written(text["accepted_at"])
                if text["revision"] != int(answer["entry"][1:]):
                    raise Failure("store.busy", kind="WorkPositionPending")
            return {name: intended[name] for name in ("account","matter","selected","digest","action","request")} | {
                "phase": "accepted", "text": text, "revision": revision, "turn": row["id"],
                "change": row["change"], "hold": row["hold"], "state": row["state"], "receipt": answer}

    def blocked(self, matter):
        head = self.witness.read(self.scope(matter))
        return head is not None and head.payload.get("phase") == "pending"

    def pending_text(self, matter):
        head = self.witness.read(self.scope(matter))
        return bool(head and head.payload.get("phase") == "pending" and head.payload["action"] == "text")

    def restore(self):
        """Only an authenticated, matching current text/control position can permit continuity."""
        heads = {head.scope: head for head in self.witness.heads("work-position/")}
        with self.store._database.reading() as db:
            matters = [(row["id"], row["account"]) for row in db.execute("SELECT id,account FROM matter WHERE state<>'deleted'").fetchall()]
        for matter, account in matters:
            head = heads.get(self.scope(matter))
            accepted = self._accepted(head)
            if head and head.payload.get("account") != account:
                raise Failure("store.file_damaged")
            def restore(db):
                if db.execute("SELECT 1 FROM account_denial WHERE account=?", (account,)).fetchone():
                    return
                if self.store._prepared(db, matter):
                    return
                revision = self.store._inbox_revision(db, matter)
                text = accepted.get("text") if accepted else None
                if text and text["revision"] >= revision:
                    proof = text | {"accepted_at": clock.read(text["accepted_at"])}
                    self.store._restore_text_revision(db, account=account, matter=matter, **proof)
                row = db.execute("SELECT * FROM turn WHERE matter=? AND state<>'done' AND purpose='ordinary'", (matter,)).fetchone()
                if row is None:
                    return
                current = bool(accepted and text and text["revision"] == revision == accepted["revision"]
                               and row["id"] == accepted["turn"] and not self.store._missing_revision(db,matter))
                continuous = current and accepted["state"] in ("waiting","running") and (
                    row["state"] in ("waiting","running") or
                    accepted["action"] == "continue" and accepted["change"] > row["change"])
                # Preserve the original local counters, but no earlier lease can act.
                change = max(row["change"], accepted["change"] if accepted else row["change"])
                db.execute("UPDATE matter SET changes=CASE WHEN changes<? THEN ? ELSE changes END WHERE id=?", (change,change,matter))
                state = "waiting" if continuous else "stopped"
                if self.store._missing_revision(db,matter) or head and head.payload["phase"] == "pending" and head.payload["action"] == "text":
                    state = "paused"
                self.store._change_turn(db, row, state=state, code="handover.refused" if state=="paused" else None,
                    worker=None, held_until=None, hold=max(row["hold"], accepted["hold"] if current else row["hold"])+1)
            self.store._database.write(restore)
