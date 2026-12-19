"""P12's durable, synthetic-only approval, reservation and billing positions."""
from __future__ import annotations

import json
import hashlib
from datetime import timedelta
from typing import Any

from nm.front_door import H72
from nm.shared.rehearsal import release
from nm.records.book import Book
from nm.records.journal import Gap, deadline
from nm.records.privacy import scope_closed
from nm.shared import clock, identifiers
from nm.shared.failures import Failure


class EvaluationLedger:
    def __init__(self, book: Book, apply_actual=None):
        self._book = book
        self._apply_actual = apply_actual

    def _db(self):
        if (self._book._database is None or self._book._emergency is None or self._book.gap
                or self._book.unavailable or self._book.recovering):
            raise Failure("records.unwritable")
        return self._book._database

    def _write(self, work):
        with self._book._lock:
            db = self._db()
            def one(tx):
                self._book._check_clock(tx)
                latest = tx.execute("SELECT coalesce(max(at),'') FROM (SELECT max(at) AS at FROM evaluation_setting "
                                    "UNION ALL SELECT max(at) FROM evaluation_charge "
                                    "UNION ALL SELECT max(at) FROM evaluation_retry) AS evidence").fetchone()[0]
                if latest > clock.written(clock.now()):
                    raise Gap
                return work(tx)
            try:
                return db.write(one)
            except Gap:
                self._book._alert_gap()
                raise Failure("records.unwritable") from None

    @staticmethod
    def _setting(db, trial, role):
        if db.execute("SELECT 1 FROM evaluation_retired WHERE trial=?", (trial,)).fetchone():
            raise Failure("gateway.not_allowed", kind="RetiredTrial")
        row = db.execute("SELECT * FROM evaluation_setting WHERE trial=? AND role=? ORDER BY revision DESC LIMIT 1",
                         (trial, role)).fetchone()
        if row and (row["manifest"] == "{}" or clock.written(clock.now()) >= deadline(row["at"])):
            raise Failure("gateway.not_allowed")
        return dict(row) if row else None

    def setting(self, trial: str, role: str) -> dict[str, Any] | None:
        with self._db().reading() as db:
            return self._setting(db, trial, role)

    def decide(self, *, trial: str, role: str, expected: int, digest: str,
               manifest: str, action: str, owner_proof: str) -> dict[str, Any]:
        def change(db):
            current = self._setting(db, trial, role)
            try:
                wanted = json.loads(manifest)
                account, matter = wanted["account"], wanted["matter"]
                if not identifiers.is_identifier(account, "user") or not identifiers.is_identifier(matter, "matter"):
                    raise ValueError
            except (TypeError, ValueError, KeyError):
                raise Failure("gateway.not_allowed") from None
            if scope_closed(db, account, matter):
                raise Failure("gateway.not_allowed", kind="ClosedScope")
            prior_owner = db.execute("SELECT proof FROM evaluation_setting WHERE trial=? LIMIT 1", (trial,)).fetchone()
            if (current["revision"] if current else 0) != expected or (prior_owner and prior_owner[0] != owner_proof):
                raise Failure("gateway.not_allowed")
            if action == "propose":
                state = "proposed"
            elif action == "approve" and current and current["state"] == "proposed" and current["digest"] == digest:
                state = "approved"
            elif action == "withdraw" and current and current["state"] == "approved" and current["digest"] == digest:
                state = "withdrawn"
            else:
                raise Failure("gateway.not_allowed")
            db.execute("INSERT INTO evaluation_setting VALUES (?,?,?,?,?,?,?,?)",
                       (trial, role, expected+1, digest, manifest, state, owner_proof, clock.written(clock.now())))
            return self._setting(db, trial, role)
        return self._write(change)

    @staticmethod
    def _used(db, trial: str) -> int:
        # PostgreSQL's SUM(bigint) is numeric. Every input is an exact
        # non-negative integer amount, so returning an integer loses no precision.
        live = db.execute("""SELECT coalesce(sum(CASE WHEN c.final=1 AND a.billing_state<>'disputed'
                                    THEN c.amount ELSE a.maximum END),0)
                           FROM evaluation_attempt a LEFT JOIN evaluation_charge c
                             ON c.attempt=a.id AND c.revision=(SELECT max(revision) FROM evaluation_charge WHERE attempt=a.id)
                           WHERE a.trial=?""", (trial,)).fetchone()[0]
        historical = db.execute("SELECT exposure FROM evaluation_retired WHERE trial=?", (trial,)).fetchone()
        return int(live) + (int(historical[0]) if historical else 0)

    def reserve(self, *, trial: str, role: str, revision: int, digest: str, attempt: str,
                account: str, matter: str, turn: str, step: str, fingerprint: str,
                input_fingerprint: str, processor: str) -> None:
        """Persist an H35 intent and its entire maximum exposure in one P12 write."""
        def start(db):
            if db.execute("SELECT 1 FROM actual_reconciliation_hold").fetchone():
                raise Failure("gateway.not_allowed", kind="ActualReconciliationHeld")
            if scope_closed(db, account, matter):
                raise Failure("gateway.not_allowed", kind="ClosedScope")
            current = self._setting(db, trial, role)
            if not current or current["state"] != "approved" or current["revision"] != revision or current["digest"] != digest:
                raise Failure("gateway.not_allowed")
            setting = json.loads(current["manifest"])
            if (setting["account"], setting["matter"], setting["turn"], setting["processor"]) != (account, matter, turn, processor):
                raise Failure("gateway.not_allowed")
            now = clock.written(clock.now())
            if db.execute("SELECT 1 FROM evaluation_attempt WHERE trial=? AND (billing_state='disputed' OR "
                          "(billing_state='pending' AND final_by<=?))", (trial, now)).fetchone():
                raise Failure("gateway.not_allowed")
            previous = db.execute("""SELECT a.id,a.digest,a.role,a.input_fingerprint FROM evaluation_attempt a
                                    WHERE a.trial=? AND a.turn=? AND a.step=? AND NOT EXISTS (
                                      SELECT 1 FROM evaluation_attempt WHERE previous=a.id)""",
                                  (trial, turn, step)).fetchone()
            if previous and (previous["digest"] != digest or previous["role"] != role
                    or previous["input_fingerprint"] != input_fingerprint or not db.execute(
                    "SELECT 1 FROM evaluation_retry WHERE previous=? AND revision=?", (previous["id"], revision)).fetchone()):
                raise Failure("gateway.not_allowed")
            maximum = setting["maximum"]
            if self._used(db, trial) + maximum > setting["total"]:
                raise Failure("access.allowance_used")
            final_by = clock.written(clock.now() + timedelta(seconds=setting["finality_seconds"]))
            if final_by >= deadline(now):
                raise Failure("gateway.not_allowed")
            db.execute("""INSERT INTO outgoing(number,at,belongs_to,step,processor,material,size,instructions,outcome,code_version)
                         VALUES (?,?,?,?,?,?,0,?,'paused',?)""",
                       (attempt, now, turn, step, processor, "matter text", fingerprint, release()))
            db.execute("""INSERT INTO evaluation_attempt(id,trial,role,revision,digest,account,matter,turn,step,input_fingerprint,
                                                        price,unit_rate,maximum,at,final_by,previous)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (attempt, trial, role, revision, digest, account, matter, turn, step, input_fingerprint, setting["price"],
                        setting["unit_rate"], maximum, now, final_by, previous["id"] if previous else None))
        self._write(start)

    def allow_retry(self, *, trial: str, attempt: str, revision: int, digest: str, owner_proof: str) -> None:
        """Record one explicit grant after the prior attempt has a terminal safe disposition."""
        def grant(db):
            prior = db.execute("""SELECT a.*,o.outcome FROM evaluation_attempt a JOIN outgoing o ON o.number=a.id
                                  WHERE a.trial=? AND a.id=?""", (trial, attempt)).fetchone()
            if (not prior or prior["digest"] != digest or clock.written(clock.now()) >= deadline(prior["at"])
                    or prior["billing_state"] != "final" or prior["outcome"] not in ("paused", "failed", "refused")
                    or prior["dispatch_state"] not in ("started", "prevented")
                    or db.execute("SELECT 1 FROM evaluation_attempt WHERE previous=?", (attempt,)).fetchone()):
                raise Failure("gateway.not_allowed")
            current = self._setting(db, trial, prior["role"])
            if (not current or current["state"] != "approved"
                    or (current["revision"], current["digest"], current["proof"]) != (revision, digest, owner_proof)):
                raise Failure("gateway.not_allowed")
            bill = db.execute("""SELECT final,amount FROM evaluation_charge WHERE attempt=? ORDER BY revision DESC LIMIT 1""",
                              (attempt,)).fetchone()
            if not bill or not bill["final"] or (prior["dispatch_state"] == "prevented" and bill["amount"] != 0):
                raise Failure("gateway.not_allowed")
            db.execute("INSERT INTO evaluation_retry VALUES (?,?,?) ON CONFLICT DO NOTHING",
                       (attempt, revision, clock.written(clock.now())))
        self._write(grant)

    def start(self, trial: str, attempt: str) -> None:
        """Linearize the physical start against a current approved setting."""
        def allow(db):
            if db.execute("SELECT 1 FROM actual_reconciliation_hold").fetchone():
                raise Failure("gateway.not_allowed", kind="ActualReconciliationHeld")
            row = db.execute("SELECT * FROM evaluation_attempt WHERE trial=? AND id=?", (trial, attempt)).fetchone()
            if row is None or not row["account"] or row["dispatch_state"] != "reserved" or row["final_by"] <= clock.written(clock.now()):
                raise Failure("gateway.not_allowed")
            setting = self._setting(db, trial, row["role"])
            if not setting or setting["state"] != "approved" or (setting["revision"], setting["digest"]) != (row["revision"], row["digest"]):
                raise Failure("gateway.not_allowed")
            db.execute("UPDATE evaluation_attempt SET dispatch_state='started' WHERE id=?", (attempt,))
        self._write(allow)

    def prevent(self, trial: str, attempt: str) -> None:
        """Only an unopened reservation can be released as a proven no-send."""
        def close(db):
            row = db.execute("SELECT * FROM evaluation_attempt WHERE trial=? AND id=?", (trial, attempt)).fetchone()
            if row is None or row["dispatch_state"] != "reserved":
                raise Failure("gateway.not_allowed")
            db.execute("UPDATE evaluation_attempt SET dispatch_state='prevented',billing_state='final',projected=0 WHERE id=?", (attempt,))
            db.execute("UPDATE outgoing SET outcome='refused',code='gateway.not_allowed' WHERE number=?", (attempt,))
            db.execute("INSERT INTO evaluation_charge VALUES (?,1,?,0,0,1,?)",
                       (attempt, "prevented-" + attempt, clock.written(clock.now())))
        self._write(close)
        if self._apply_actual:
            self._project(trial, attempt)

    def attempt(self, trial: str, attempt: str) -> dict[str, Any]:
        with self._db().reading() as db:
            row = db.execute("SELECT * FROM evaluation_attempt WHERE trial=? AND id=?", (trial, attempt)).fetchone()
            if row is None or clock.written(clock.now()) >= deadline(row["at"]):
                raise Failure("gateway.not_allowed")
            return dict(row)

    def completed_position(self, *, trial: str, account: str, matter: str, turn: str, step: str, role: str) -> dict[str, Any]:
        """Return only current authority for one completed model operation."""
        with self._db().reading() as db:
            if db.execute("SELECT 1 FROM evaluation_retired WHERE trial=?", (trial,)).fetchone():
                raise Failure("gateway.not_allowed", kind="RetiredTrial")
            row = db.execute("""SELECT a.at,a.final_by,a.billing_state,s.at AS approved_at,s.digest,s.proof,s.manifest
                                FROM evaluation_attempt a JOIN evaluation_setting s
                                  ON (s.trial,s.role,s.revision,s.digest)=(a.trial,a.role,a.revision,a.digest)
                                JOIN outgoing o ON o.number=a.id
                                WHERE a.trial=? AND a.account=? AND a.matter=? AND a.turn=? AND a.step=?
                                  AND a.role=? AND a.dispatch_state='started' AND o.outcome='done'
                                  AND s.state='approved' AND s.revision=(
                                    SELECT max(revision) FROM evaluation_setting WHERE trial=a.trial AND role=a.role)""",
                             (trial, account, matter, turn, step, role)).fetchone()
            now = clock.written(clock.now())
            if (not row or not row["approved_at"] <= row["at"] <= now < deadline(row["at"])
                    or now >= deadline(row["approved_at"]) or row["billing_state"] == "disputed"
                    or (row["billing_state"] == "pending" and now >= row["final_by"])):
                raise Failure("gateway.not_allowed")
            return {field: row[field] for field in ("digest", "manifest", "proof")}

    def outcome(self, **fields: Any) -> None:
        self._book.finish_outgoing(**fields)

    def complete(self, *, trial: str, attempt: str, size: int) -> bool:
        """Linearize an eligible result and its H35 outcome against withdrawal."""
        def finish(db):
            row = db.execute("""SELECT a.*,o.outcome FROM evaluation_attempt a JOIN outgoing o ON o.number=a.id
                                WHERE a.trial=? AND a.id=?""", (trial, attempt)).fetchone()
            now = clock.written(clock.now())
            if not row or row["dispatch_state"] != "started" or row["outcome"] != "paused" or now >= deadline(row["at"]):
                raise Failure("records.unwritable")
            current = db.execute("""SELECT * FROM evaluation_setting WHERE trial=? AND role=?
                                    ORDER BY revision DESC LIMIT 1""", (trial, row["role"])).fetchone()
            retired = db.execute("SELECT 1 FROM evaluation_retired WHERE trial=?", (trial,)).fetchone()
            accepted = bool(row["account"] and not retired and current and current["state"] == "approved"
                            and current["at"] <= now < deadline(current["at"])
                            and (current["revision"], current["digest"]) == (row["revision"], row["digest"])
                            and row["billing_state"] != "disputed"
                            and (row["billing_state"] != "pending" or now < row["final_by"]))
            db.execute("UPDATE outgoing SET size=?,outcome=?,code=? WHERE number=?",
                       (size, "done" if accepted else "failed", None if accepted else "gateway.not_allowed", attempt))
            return accepted
        return self._write(finish)

    def reconcile(self, *, trial: str, attempt: str, revision: int, receipt: str,
                  price: str, currency: str, units: int, amount: int, final: bool) -> dict[str, Any]:
        def apply(db):
            current = db.execute("SELECT * FROM evaluation_attempt WHERE trial=? AND id=?", (trial, attempt)).fetchone()
            if current is None or current["dispatch_state"] != "started" or clock.written(clock.now()) >= deadline(current["at"]):
                raise Failure("gateway.not_allowed")
            previous = db.execute("SELECT * FROM evaluation_charge WHERE attempt=? AND revision=?", (attempt, revision)).fetchone()
            latest_bill = db.execute("SELECT * FROM evaluation_charge WHERE attempt=? ORDER BY revision DESC LIMIT 1", (attempt,)).fetchone()
            latest = latest_bill["revision"] if latest_bill else None
            duplicate_receipt = db.execute("SELECT revision FROM evaluation_charge WHERE attempt=? AND receipt=?", (attempt, receipt)).fetchone()
            invalid = (price != current["price"] or currency != "USD" or type(amount) is not int
                       or type(units) is not int or units < 0 or units * current["unit_rate"] != amount
                       or not 0 <= amount <= current["maximum"] or type(revision) is not int or revision < 1
                       or type(final) is not bool or (duplicate_receipt and duplicate_receipt[0] != revision))
            if previous:
                invalid = invalid or (receipt, units, amount, int(final)) != (
                    previous["receipt"], previous["units"], previous["amount"], previous["final"])
            reopening = (not invalid and latest_bill and latest_bill["final"] and revision > latest
                         and (not final or amount > latest_bill["amount"]))
            if invalid or reopening or (current["billing_state"] == "pending" and clock.written(clock.now()) >= current["final_by"]):
                state = "disputed"
                # Preserve the competing numerical claim without logging a
                # provider exception or body. A prior final downward correction
                # can free funds. Increasing or reopening it contradicts the
                # finality proof used to free that exposure and holds the trial.
                conflict = json.dumps(dict(revision=revision if type(revision) is int else None,
                    receipt=receipt, units=units if type(units) is int else None,
                    amount=amount if type(amount) is int else None, final=final if type(final) is bool else None,
                    reason="reopened-final" if reopening else "invalid-or-late"))
                db.execute("UPDATE evaluation_attempt SET billing_state=?,conflict=coalesce(conflict,?),projected=0 WHERE id=?",
                           (state, conflict, attempt))
            elif current["billing_state"] == "disputed":
                state = "disputed"
            elif previous:
                state = "unchanged"
            elif latest is not None and revision < latest:
                state = "older"
            else:
                db.execute("INSERT INTO evaluation_charge VALUES (?,?,?,?,?,?,?)",
                           (attempt, revision, receipt, units, amount, int(final), clock.written(clock.now())))
                db.execute("UPDATE evaluation_attempt SET billing_state=?,projected=0 WHERE id=?", ("final" if final else "pending", attempt))
                state = "accepted"
            return {"state": state, "used": self._used(db, trial)}
        result = self._write(apply)
        if self._apply_actual:
            self._project(trial, attempt)
        return result

    @staticmethod
    def _position(db, trial: str, attempt: str) -> dict[str, Any]:
        row = db.execute("""SELECT a.account,a.at,a.billing_state,c.revision,c.amount,c.receipt,c.units,c.final
                         FROM evaluation_attempt a LEFT JOIN evaluation_charge c ON c.attempt=a.id AND
                         c.revision=(SELECT max(revision) FROM evaluation_charge WHERE attempt=a.id)
                         WHERE a.trial=? AND a.id=?""", (trial, attempt)).fetchone()
        if not row or not row["at"] <= clock.written(clock.now()) < deadline(row["at"]):
            raise Failure("gateway.not_allowed")
        digest = hashlib.sha256(json.dumps([attempt, row["revision"], row["receipt"], row["units"], row["amount"], row["final"]],
                                            separators=(",", ":")).encode()).hexdigest()
        return {"account": row["account"], "attempt": attempt, "revision": row["revision"] or 0, "amount": row["amount"] or 0,
                "finality": row["billing_state"], "fingerprint": digest, "at": row["at"]}

    def actual_position(self, trial: str, attempt: str) -> dict[str, Any]:
        """Read only the latest independently verified cumulative position, with the original occurrence clock."""
        with self._db().reading() as db:
            return self._position(db, trial, attempt)

    def _project(self, trial: str, attempt: str) -> None:
        position = self.actual_position(trial, attempt)
        if not position["account"]:
            # A retained anonymous revision never recreates P2 totals or an identity.
            return
        receipt = H72.uses("apply", self._apply_actual)(**position)
        if receipt["applied"] != position:
            raise Failure("records.balance_differs", kind="ActualProjection")
        # A concurrent later revision must remain pending. No transaction spans P2.
        def confirm(db):
            if self._position(db, trial, attempt) == position:
                db.execute("UPDATE evaluation_attempt SET projected=1 WHERE id=?", (attempt,))
        self._write(confirm)

    def project_pending(self) -> None:
        """Repair an interrupted H72 receipt before the original expiry, without new dispatch."""
        if self._apply_actual is None:
            return
        now = clock.written(clock.now())
        with self._db().reading() as db:
            overdue = db.execute("SELECT 1 FROM evaluation_attempt WHERE billing_state='pending' AND final_by<=? LIMIT 1",
                                 (now,)).fetchone()
        if overdue:
            self._write(lambda db: db.execute("""UPDATE evaluation_attempt SET billing_state='disputed',projected=0
                                              WHERE billing_state='pending' AND final_by<=?""", (now,)))
        with self._db().reading() as db:
            pending = [dict(row) for row in db.execute("SELECT trial,id,at FROM evaluation_attempt WHERE projected=0 AND account<>'' ORDER BY at")
                       if row["at"] <= now < deadline(row["at"])]
        for row in pending:
            try:
                self._project(row["trial"], row["id"])
            except Failure as error:
                self._book.record_failure(error, part="records", step="H72 apply")

    def used(self, trial: str) -> int:
        with self._db().reading() as db:
            return self._used(db, trial)

    def pending(self, trial: str, attempt: str) -> dict[str, Any]:
        def inspect(db):
            row = db.execute("SELECT * FROM evaluation_attempt WHERE trial=? AND id=?", (trial, attempt)).fetchone()
            if row is None or clock.written(clock.now()) >= deadline(row["at"]):
                raise Failure("gateway.not_allowed")
            state = "pending"
            if row["billing_state"] == "disputed" or (
                    row["billing_state"] == "pending" and clock.written(clock.now()) >= row["final_by"]):
                state = "disputed"
                db.execute("UPDATE evaluation_attempt SET billing_state=?,projected=0 WHERE id=? AND billing_state<>'disputed'", (state, attempt))
            return {"state": state, "used": self._used(db, trial)}
        return self._write(inspect)
