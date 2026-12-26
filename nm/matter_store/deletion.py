"""S18 local matter restrictions and deletion on an explicitly supplied synthetic witness."""
from __future__ import annotations

import json
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from nm import records
from nm.matter_store.cards import H38, H86
from nm.matter_store.shared import Answer, Shared, moment_now
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import issue_exclusion

if TYPE_CHECKING:
    from nm.shared.protected_position import Position, Positions

PREPARATION = timedelta(minutes=5)
DISPOSAL = timedelta(days=30)


def _contains_identifier(value: Any, identifiers_of_parent: set[str]) -> bool:
    if isinstance(value, str):
        return value in identifiers_of_parent
    if isinstance(value, dict):
        return any(_contains_identifier(one, identifiers_of_parent) for one in value.values())
    if isinstance(value, list):
        return any(_contains_identifier(one, identifiers_of_parent) for one in value)
    return False


class Deletion(Shared):
    """Only P5 changes a matter's access state. Independent writes are outside local transactions."""

    def _deletion_commands(self, positions: Positions | None) -> None:
        self._positions = positions
        self.delete_prepare = self._provide(H86, "prepare", self._prepare)
        self.delete_confirm = self._provide(H86, "confirm", self._confirm)
        self.delete_cancel = self._provide(H86, "cancel", self._cancel)
        self.delete_status = self._provide(H86, "status", self._status)
        self.delete_pending = self._provide(H86, "pending", self._pending)
        self.freeze_account = self._provide(H86, "freeze_account", self._freeze_account)
        self.accept_account = self._provide(H86, "accept_account", self._accept_account)
        self.account_status = self._provide(H86, "account_status", self._account_status)
        self.archive_due = self._writes(H38, "archive_due", self._archive_due)
        self.maintain_deletions = self._provide(H38, "maintain_deletions", self._maintain_deletions)

    def _witness(self) -> Positions:
        if self._positions is None:
            raise Failure("store.write_failed", kind="ProtectionUnavailable")
        return self._positions

    @staticmethod
    def _scope(matter: str) -> str:
        return f"matter-denial/{matter}"

    @staticmethod
    def _intent(db, account: str, operation: str):
        Shared._account_available(db, account)
        row = db.execute("SELECT * FROM deletion_intent WHERE operation=?", (operation,)).fetchone()
        if row is None or row["account"] != account:
            raise Failure("access.not_yours")
        return row

    @staticmethod
    def _answer(row) -> Answer:
        answer = {"operation": row["operation"], "phase": row["phase"]}
        if row["phase"] == "prepared":
            answer |= {"challenge": row["challenge"], "expires": row["expires"]}
        if row["deadline"]:
            answer["deadline"] = row["deadline"]
        return answer

    @staticmethod
    def _receipt_visible(receipt) -> None:
        if receipt.get("deadline") and receipt["deadline"] <= moment_now():
            raise Failure("access.not_yours")

    @staticmethod
    def _same_preparation(row, browser: str, challenge: str) -> None:
        if row["browser"] != browser or row["challenge"] != challenge:
            raise Failure("access.not_yours")

    def _prepare(self, *, account: str, matter: str, operation: str, revision: int, browser: str, view: str) -> Answer:
        witness = self._witness()
        # A protected earlier terminal restriction must never be treated as a
        # new matter to prepare. This check is outside the local transaction.
        protected = witness.read(self._scope(matter))

        def prepare(db):
            self._account_available(db, account)
            existing = db.execute("SELECT * FROM deletion_intent WHERE operation=?", (operation,)).fetchone()
            if existing:
                if (existing["account"], existing["matter"], existing["browser"], existing["revision"]) != (
                        account, matter, browser, revision):
                    raise Failure("access.not_yours")
                self._receipt_visible(dict(existing))
                return self._answer(existing)
            if protected is not None:
                raise Failure("access.not_yours")
            self._owned(db, account, matter)
            self._check_view(db, {"account": account, "matter": matter, "browser": browser, "view": view})
            if self._inbox_revision(db, matter) != revision:
                raise Failure("handover.refused", kind="InboxChanged")
            now = clock.now()
            db.execute("UPDATE deletion_intent SET phase='cancelled' WHERE matter=? AND phase='prepared' AND expires<=?",
                       (matter, clock.written(now)))
            # Existing active lease cannot begin a new step. A cancellation
            # resumes the old queue position under a fresh lease.
            generation = self._next_change(db, matter)
            db.execute("UPDATE turn SET state='waiting', worker=NULL, held_until=NULL, hold=hold+1,change=? "
                       "WHERE matter=? AND state='running'", (generation, matter))
            db.execute("DELETE FROM browser_view WHERE matter=?", (matter,))
            expires = clock.written(now + PREPARATION)
            challenge = self._key.fingerprint("deletion preparation", account, matter, operation, browser, str(revision), expires)
            db.execute("INSERT INTO deletion_intent (operation,account,matter,browser,revision,generation,challenge,expires,phase) "
                       "VALUES (?,?,?,?,?,?,?,?,'prepared')",
                       (operation, account, matter, browser, revision, generation, challenge, expires))
            return self._answer(self._intent(db, account, operation))
        return self._database.write(prepare)

    def _cancel(self, *, account: str, operation: str, browser: str, challenge: str) -> Answer:
        def cancel(db):
            row = self._intent(db, account, operation)
            self._same_preparation(row, browser, challenge)
            self._receipt_visible(dict(row))
            if row["phase"] == "prepared":
                db.execute("UPDATE deletion_intent SET phase='cancelled' WHERE operation=?", (operation,))
                self._next_change(db, row["matter"])
            return self._answer(self._intent(db, account, operation))
        return self._database.write(cancel)

    def _confirm(self, *, account: str, operation: str, browser: str, challenge: str) -> Answer:
        self._witness()

        def freeze(db):
            row = self._intent(db, account, operation)
            self._same_preparation(row, browser, challenge)
            self._receipt_visible(dict(row))
            if row["phase"] != "prepared":
                return dict(row)
            if row["expires"] <= moment_now():
                db.execute("UPDATE deletion_intent SET phase='cancelled' WHERE operation=?", (operation,))
                return dict(self._intent(db, account, operation))
            if db.execute("SELECT 1 FROM browser_view WHERE browser=?", (browser,)).fetchone():
                raise Failure("access.not_yours", kind="ViewChanged")
            matter = db.execute("SELECT account,state,changes FROM matter WHERE id=?", (row["matter"],)).fetchone()
            if (matter is None or matter["account"] != account or matter["state"] == "deleted"
                    or matter["changes"] != row["generation"] or self._inbox_revision(db, row["matter"]) != row["revision"]):
                raise Failure("handover.refused", kind="InboxChanged")
            now = clock.now()
            db.execute("UPDATE matter SET state='deleted', changes=changes+1 WHERE id=?", (row["matter"],))
            db.execute("UPDATE turn SET state='stopped', code=NULL, worker=NULL, held_until=NULL, hold=hold+1 "
                       "WHERE matter=? AND state<>'done'", (row["matter"],))
            db.execute("DELETE FROM browser_view WHERE matter=?", (row["matter"],))
            marks = sorted(self._key.fingerprint("deleted request", account, number)
                           for number in self._request_ids(db, account, row["matter"]))
            db.execute("UPDATE deletion_intent SET phase='frozen',frozen_at=?,deadline=?,request_marks=? WHERE operation=?",
                       (clock.written(now), clock.written(now + DISPOSAL), json.dumps(marks), operation))
            self._deny_requests(db, marks, clock.written(now + DISPOSAL))
            return dict(self._intent(db, account, operation))
        row = self._database.write(freeze)
        result = self._settle(row) if row["phase"] == "frozen" else self._answer(row)
        self._receipt_visible(result)
        return result

    @staticmethod
    def _terminal(row) -> dict[str, Any]:
        return {"kind": "matter", "matter": row["matter"], "account": row["account"], "freeze": row["frozen_at"], "deadline": row["deadline"],
                "request_marks": json.loads(row["request_marks"])}

    def _settle(self, row) -> Answer:
        witness = self._witness()
        try:
            protected = witness.commit(self._scope(row["matter"]), 0, row["operation"], self._terminal(row))
        except Failure as error:
            # The independent outcome is unknown or withheld. Preserve local
            # denial and its original deadline; the same operation can retry.
            records.record_failure(error, part="matter store", step="H86 confirm")
            return self._answer(row)
        if (protected.scope, protected.sequence, protected.operation, protected.payload) != (
                self._scope(row["matter"]), 1, row["operation"], self._terminal(row)):
            raise Failure("store.file_damaged")
        with issue_exclusion(self._key, row["account"]):
            witness.retire_work(protected)
            witness.dispose_private(protected, self._key.fingerprint("issue exclusion", row["account"]))

        def apply(db):
            current = self._intent(db, row["account"], row["operation"])
            if current["phase"] == "frozen":
                if self._terminal(current) != protected.payload:
                    raise Failure("store.file_damaged")
                self._purge(db, current["account"], current["matter"], current["deadline"], protected.payload["request_marks"])
                db.execute("UPDATE deletion_intent SET phase='accepted',protected_sequence=? WHERE operation=?",
                           (protected.sequence, current["operation"]))
            return self._answer(self._intent(db, row["account"], row["operation"]))
        return self._database.write(apply)

    def _status(self, *, account: str, operation: str) -> Answer:
        self._witness()

        def read_or_expire(db):
            row = self._intent(db, account, operation)
            self._receipt_visible(dict(row))
            if row["phase"] == "prepared" and row["expires"] <= moment_now():
                db.execute("UPDATE deletion_intent SET phase='cancelled' WHERE operation=?", (operation,))
            return dict(self._intent(db, account, operation))
        row = self._database.write(read_or_expire)
        result = self._settle(row) if row["phase"] == "frozen" else self._answer(row)
        self._receipt_visible(result)
        return result

    def _pending(self, *, account: str, browser: str) -> Answer:
        self._witness()

        def read(db):
            self._account_available(db, account)
            now = moment_now()
            db.execute("UPDATE deletion_intent SET phase='cancelled' WHERE account=? AND phase='prepared' AND expires<=?",
                       (account, now))
            rows = db.execute("SELECT * FROM deletion_intent WHERE account=? AND "
                              "(phase='prepared' OR (phase IN ('frozen','accepted') AND deadline>?)) ORDER BY expires DESC",
                              (account, now)).fetchall()
            receipts = []
            for row in rows:
                receipt = self._answer(row)
                if row["browser"] != browser:
                    receipt.pop("challenge", None)
                receipts.append(receipt)
            return {"receipts": receipts}
        return self._database.write(read)

    @staticmethod
    def _request_ids(db, account: str, matter: str) -> set[str]:
        parent_ids = {matter}
        for table, field in (("turn", "id"), ("entry", "id"), ("paper_intake", "id"), ("browser_view", "view")):
            parent_ids.update(one[0] for one in db.execute(f"SELECT {field} FROM {table} WHERE matter=?", (matter,)))
        receipt_ids = {one["number"] for one in db.execute("SELECT number FROM request_scope WHERE account=? AND matter=?", (account, matter))}
        # Earlier receipts predate request_scope. Their safe result identifiers
        # are sufficient where present; new receipts carry the explicit parent.
        for receipt in db.execute("SELECT number,answer FROM request WHERE account=?", (account,)).fetchall():
            try:
                result = json.loads(receipt["answer"])["result"]
            except (ValueError, KeyError, TypeError):
                raise Failure("store.file_damaged") from None
            if _contains_identifier(result, parent_ids):
                receipt_ids.add(receipt["number"])
        return receipt_ids

    @staticmethod
    def _deny_requests(db, marks: list[str], deadline: str) -> None:
        for mark in marks:
            db.execute("INSERT INTO denied_request VALUES (?,?) ON CONFLICT(fingerprint) DO UPDATE SET deadline="
                       "CASE WHEN excluded.deadline<denied_request.deadline THEN excluded.deadline ELSE denied_request.deadline END",
                       (mark, deadline))

    def _purge(self, db, account: str, matter: str, deadline: str, marks: list[str]) -> None:
        """Remove only this frozen parent's rows; reject exact earlier operation replays."""
        self._deny_requests(db, marks, deadline)
        db.execute("DELETE FROM work_change WHERE matter=?", (matter,))
        db.execute("DELETE FROM work_provenance WHERE matter=?", (matter,))
        db.execute("DELETE FROM standing_work WHERE account=? AND matter=?", (account,matter))
        db.execute("DELETE FROM feedback WHERE account=? AND matter=?", (account, matter))
        db.execute("DELETE FROM rendition WHERE account=? AND matter=?", (account, matter))
        db.execute("DELETE FROM private_delivery WHERE matter=?", (matter,))
        row = db.execute("SELECT account,state FROM matter WHERE id=?", (matter,)).fetchone()
        if row is None:
            return
        if row["account"] != account or row["state"] != "deleted":
            raise Failure("access.not_yours")
        receipt_ids = self._request_ids(db, account, matter)
        self._deny_requests(db, [self._key.fingerprint("deleted request", account, number) for number in receipt_ids], deadline)
        for number in receipt_ids:
            db.execute("DELETE FROM request_scope WHERE account=? AND number=?", (account, number))
            db.execute("DELETE FROM request WHERE account=? AND number=?", (account, number))
        # Fixed table order respects the existing child foreign-key constraints
        # and the immutable-entry trigger (the parent is already deleted).
        for table in ("later_reading", "question_standing", "beside_entry",
                      "objections_acknowledged", "board_pending", "issue_account", "paper_list", "review_assessment", "browser_view", "paper_intake", "shown", "progress", "inbox", "checked_answer",
                      "reply", "step", "dispute", "passage", "recovery_revision", "entry", "turn"):
            db.execute(f"DELETE FROM {table} WHERE matter=?", (matter,))
        db.execute("DELETE FROM matter WHERE id=? AND account=? AND state='deleted'", (matter, account))

    def reconcile_restored_denials(self) -> None:
        """A restored copy has no authority until the surviving synthetic positions are applied."""
        witness = self._witness()
        for position in witness.heads("account-denial/"):
            self._restore_account(position)
            witness.retire_work(position)
        for position in witness.heads("matter-denial/"):
            self._apply_restored_denial(position)
            witness.retire_work(position)
            with issue_exclusion(self._key, position.payload["account"]):
                witness.dispose_private(position, self._key.fingerprint("issue exclusion", position.payload["account"]))
        for position in witness.heads("folder-denial/"):
            self._apply_folder_denial(position)

    def _apply_restored_denial(self, position: Position) -> None:
        payload = position.payload
        matter, account = payload.get("matter"), payload.get("account")
        if (not identifiers.is_identifier(matter, "matter") or not identifiers.is_identifier(account, "user")
                or position.scope != self._scope(matter) or position.sequence != 1 or not identifiers.is_identifier(position.operation, "request")
                or set(payload) != {"kind", "matter", "account", "freeze", "deadline", "request_marks"} or payload["kind"] != "matter"
                or not isinstance(payload["request_marks"], list)
                or any(not isinstance(mark, str) or len(mark) != 64 or any(ch not in "0123456789abcdef" for ch in mark)
                       for mark in payload["request_marks"])
                or clock.written(clock.read(payload["freeze"]) + DISPOSAL) != payload["deadline"]):
            raise Failure("store.file_damaged")

        def apply(db):
            if db.execute("SELECT 1 FROM account_denial WHERE account=?", (account,)).fetchone():
                # The earlier child's request marks keep their earlier
                # deadlines, but closure has already removed the child links.
                self._deny_requests(db, payload["request_marks"], payload["deadline"])
                return
            existing = db.execute("SELECT * FROM deletion_intent WHERE operation=?", (position.operation,)).fetchone()
            if existing and (existing["account"] != account or existing["matter"] != matter):
                raise Failure("store.file_damaged")
            db.execute("UPDATE deletion_intent SET phase='cancelled' WHERE matter=? AND operation<>? AND phase='prepared'",
                       (matter, position.operation))
            db.execute("UPDATE matter SET state='deleted' WHERE id=? AND account=?", (matter, account))
            self._purge(db, account, matter, payload["deadline"], payload["request_marks"])
            if existing:
                db.execute("UPDATE deletion_intent SET phase='accepted',frozen_at=?,deadline=?,protected_sequence=1,request_marks=? WHERE operation=?",
                           (payload["freeze"], payload["deadline"], json.dumps(payload["request_marks"]), position.operation))
            else:
                db.execute("INSERT INTO deletion_intent VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (position.operation, account, matter, "", 0, 0, "", payload["freeze"], "accepted",
                            payload["freeze"], payload["deadline"], 1, json.dumps(payload["request_marks"])))
        self._database.write(apply)

    @staticmethod
    def _account_scope(account: str) -> str:
        return f"account-denial/{account}"

    @staticmethod
    def _closure(db, account: str, operation: str):
        row = db.execute("SELECT * FROM account_denial WHERE operation=?", (operation,)).fetchone()
        if row is None or row["account"] != account:
            raise Failure("access.not_yours")
        return row

    @staticmethod
    def _closure_answer(row) -> Answer:
        return {"operation": row["operation"], "phase": row["phase"], "deadline": row["deadline"],
                "protection": row["protection"]}

    def _freeze_account(self, *, account: str, operation: str, generation: int, frozen_at=None) -> Answer:
        """P2 has frozen its account generation. Save the exact local intent before any independent effect."""
        self._witness()
        original = frozen_at

        def freeze(db):
            existing = db.execute("SELECT * FROM account_denial WHERE operation=? OR account=?", (operation, account)).fetchone()
            if existing:
                if (existing["account"], existing["operation"], existing["generation"]) != (account, operation, generation):
                    raise Failure("access.not_yours")
                if original is not None and existing["frozen_at"] != clock.written(original):
                    raise Failure("handover.refused")
                return self._closure_answer(existing)
            now = original if original is not None else clock.now()
            if now > clock.now():
                raise Failure("handover.refused")
            frozen_at, deadline = clock.written(now), clock.written(now + DISPOSAL)
            children = {}
            # Include earlier frozen or accepted children even after their
            # live rows were removed. Their original deadline remains binding.
            rows = db.execute("SELECT * FROM deletion_intent WHERE account=? AND phase IN ('frozen','accepted')", (account,))
            for row in rows:
                children[row["matter"]] = {"matter": row["matter"], "freeze": row["frozen_at"], "deadline": row["deadline"],
                                           "request_marks": json.loads(row["request_marks"])}
            for row in db.execute("SELECT id FROM matter WHERE account=?", (account,)).fetchall():
                matter = row["id"]
                child = children.setdefault(matter, {"matter": matter, "freeze": frozen_at, "deadline": deadline, "request_marks": []})
                if child["deadline"] > deadline:
                    child["freeze"], child["deadline"] = frozen_at, deadline
                marks = set(child["request_marks"])
                marks.update(self._key.fingerprint("deleted request", account, number)
                             for number in self._request_ids(db, account, matter))
                child["request_marks"] = sorted(marks)
            account_marks = sorted(self._key.fingerprint("deleted request", account, row["number"])
                                   for row in db.execute("SELECT number FROM request WHERE account=?", (account,)))
            payload = {"kind": "account", "account": account, "generation": generation, "freeze": frozen_at,
                       "deadline": deadline, "children": sorted(children.values(), key=lambda child: child["matter"]),
                       "request_marks": account_marks}
            protection = json.dumps(payload, sort_keys=True, separators=(",", ":"))
            db.execute("INSERT INTO account_denial VALUES (?,?,?,?,?,?,'frozen',NULL)",
                       (account, operation, generation, frozen_at, deadline, protection))
            self._deny_requests(db, account_marks, deadline)
            for child in children.values():
                self._deny_requests(db, child["request_marks"], child["deadline"])
            db.execute("UPDATE deletion_intent SET phase='cancelled' WHERE account=? AND phase='prepared'", (account,))
            self._restrict_account(db, account)
            return self._closure_answer(self._closure(db, account, operation))
        return self._database.write(freeze)

    @staticmethod
    def _restrict_account(db, account: str) -> None:
        db.execute("UPDATE matter SET state='deleted',changes=changes+1 WHERE account=? AND state<>'deleted'", (account,))
        db.execute("UPDATE turn SET state='stopped',code=NULL,worker=NULL,held_until=NULL,hold=hold+1 "
                   "WHERE account=? AND state<>'done' AND state<>'stopped'", (account,))
        db.execute("DELETE FROM browser_view WHERE account=?", (account,))

    def _accept_account(self, *, account: str, operation: str) -> Answer:
        """Only the single combined independently committed H41 position permits live removal."""
        witness = self._witness()
        with self._database.reading() as db:
            row = dict(self._closure(db, account, operation))
        if row["phase"] == "accepted":
            return self._closure_answer(row)
        try:
            receipt = witness.read(self._account_scope(account))
        except Failure as error:
            records.record_failure(error, part="matter store", step="H86 accept_account")
            return self._closure_answer(row)
        if receipt is None:
            return self._closure_answer(row)
        protected = self._closure_protection(receipt)
        if receipt.operation != operation or protected != json.loads(row["protection"]):
            raise Failure("store.file_damaged")
        witness.retire_work(receipt)

        def apply(db):
            current = self._closure(db, account, operation)
            if current["phase"] == "frozen":
                self._purge_account(db, protected)
                db.execute("UPDATE account_denial SET phase='accepted',protected_sequence=1 WHERE operation=?", (operation,))
            return self._closure_answer(self._closure(db, account, operation))
        return self._database.write(apply)

    def _account_status(self, *, account, operation) -> Answer:
        with self._database.reading() as db:
            self._receipt_visible(dict(self._closure(db, account, operation)))
        accepted = self._accept_account(account=account, operation=operation)
        self._receipt_visible(accepted)
        return accepted

    @staticmethod
    def _valid_marks(marks: Any) -> bool:
        return isinstance(marks, list) and all(isinstance(mark, str) and len(mark) == 64 and
                                               not any(ch not in "0123456789abcdef" for ch in mark) for mark in marks)

    def _closure_protection(self, receipt: Position) -> dict[str, Any]:
        """Verify the immutable P5 contract of an already authenticated combined P2/P5 position."""
        outer = receipt.payload
        if (set(outer) != {"kind", "matter_store", "access"} or outer["kind"] != "account_close"
                or not isinstance(outer["access"], dict) or not outer["access"]
                or not isinstance(outer["matter_store"], dict) or receipt.sequence != 1
                or not identifiers.is_identifier(receipt.operation, "request")):
            raise Failure("store.file_damaged")
        protected = outer["matter_store"]
        try:
            expected = {"kind", "account", "generation", "freeze", "deadline", "children", "request_marks"}
            if (set(protected) != expected or protected["kind"] != "account"
                    or not identifiers.is_identifier(protected["account"], "user")
                    or receipt.scope != self._account_scope(protected["account"])
                    or type(protected["generation"]) is not int or protected["generation"] < 0
                    or clock.written(clock.read(protected["freeze"]) + DISPOSAL) != protected["deadline"]
                    or not isinstance(protected["children"], list) or not self._valid_marks(protected["request_marks"])):
                raise ValueError()
            seen = set()
            for child in protected["children"]:
                if (not isinstance(child, dict) or set(child) != {"matter", "freeze", "deadline", "request_marks"}
                        or not identifiers.is_identifier(child["matter"], "matter") or child["matter"] in seen
                        or clock.written(clock.read(child["freeze"]) + DISPOSAL) != child["deadline"]
                        or child["deadline"] > protected["deadline"] or not self._valid_marks(child["request_marks"])):
                    raise ValueError()
                seen.add(child["matter"])
        except (TypeError, ValueError):
            raise Failure("store.file_damaged") from None
        return protected

    def _purge_account(self, db, protected: dict[str, Any]) -> None:
        account, deadline = protected["account"], protected["deadline"]
        self._restrict_account(db, account)
        db.execute("DELETE FROM standing_work WHERE account=?", (account,))
        db.execute("DELETE FROM private_delivery WHERE matter IN (SELECT matter FROM feedback WHERE account=?)", (account,))
        db.execute("DELETE FROM feedback WHERE account=?", (account,))
        db.execute("DELETE FROM rendition WHERE account=?", (account,))
        db.execute("DELETE FROM private_delivery WHERE account=?", (account,))
        self._deny_requests(db, protected["request_marks"], deadline)
        known = {child["matter"]: child for child in protected["children"]}
        for child in known.values():
            self._deny_requests(db, child["request_marks"], child["deadline"])
        for row in db.execute("SELECT id FROM matter WHERE account=?", (account,)).fetchall():
            child = known.get(row["id"], {"deadline": deadline, "request_marks": []})
            self._purge(db, account, row["id"], child["deadline"], child["request_marks"])
        marks = [self._key.fingerprint("deleted request", account, row["number"])
                 for row in db.execute("SELECT number FROM request WHERE account=?", (account,))]
        self._deny_requests(db, marks, deadline)
        db.execute("DELETE FROM request_scope WHERE account=?", (account,))
        db.execute("DELETE FROM request WHERE account=?", (account,))
        db.execute("DELETE FROM paper_intake WHERE account=?", (account,))
        db.execute("DELETE FROM folder_item WHERE account=?", (account,))
        db.execute("DELETE FROM account_dispatch WHERE account=?", (account,))
        db.execute("DELETE FROM deletion_intent WHERE account=?", (account,))

    def _restore_account(self, receipt: Position) -> None:
        protected = self._closure_protection(receipt)
        account = protected["account"]

        def restore(db):
            existing = db.execute("SELECT * FROM account_denial WHERE account=? OR operation=?",
                                  (account, receipt.operation)).fetchone()
            if existing:
                if (existing["account"] != account or existing["operation"] != receipt.operation
                        or json.loads(existing["protection"]) != protected):
                    raise Failure("store.file_damaged")
            else:
                db.execute("INSERT INTO account_denial VALUES (?,?,?,?,?,?,'frozen',NULL)",
                           (account, receipt.operation, protected["generation"], protected["freeze"], protected["deadline"],
                            json.dumps(protected, sort_keys=True, separators=(",", ":"))))
            self._purge_account(db, protected)
            db.execute("UPDATE account_denial SET phase='accepted',protected_sequence=1 WHERE operation=?", (receipt.operation,))
        self._database.write(restore)

    def _archive_due(self, db, *, due: str) -> Answer:
        now = moment_now()
        possible = clock.written(clock.read(now) - timedelta(days=365))
        rows = db.execute("SELECT id,last_message FROM matter WHERE state='current' AND last_message<=?", (possible,)).fetchall()
        count = 0
        for row in rows:
            if clock.year_deadline(row["last_message"]) <= now and not self._prepared(db, row["id"]):
                db.execute("UPDATE matter SET state='archived',changes=changes+1 WHERE id=? AND state='current'",
                           (row["id"],))
                count += 1
        return {"archived": count}

    def _maintain_deletions(self, *, due: str) -> Answer:
        """Expire reversible preparations, archive due matters and finish confirmed freezes."""
        def sweep(db):
            now = moment_now()
            expired = db.execute("DELETE FROM deletion_intent WHERE phase IN ('prepared','cancelled') AND expires<=?", (now,)).rowcount
            archive = self._archive_due(db, due=due)
            frozen = db.execute("SELECT * FROM deletion_intent WHERE phase='frozen' AND "
                                "account NOT IN (SELECT account FROM account_denial)").fetchall()
            return archive | {"expired": expired}, frozen
        counts, frozen = self._database.write(sweep)
        pending = len(frozen)
        if self._positions is not None:
            for row in frozen:
                try:
                    if self._settle(row)["phase"] == "accepted":
                        pending -= 1
                except Failure as error:
                    records.record_failure(error, part="matter store", step="H38 maintain_deletions")
        # Terminal IDs and protected denial marks remain until the operator has
        # established retirement of every older copy. H85 visibility expires
        # independently of the remaining denial controls.
        return counts | {"pending": pending}
