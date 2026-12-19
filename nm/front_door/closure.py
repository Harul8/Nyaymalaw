"""H41 local freeze, combined protection, terminal account removal and neutral status."""
from __future__ import annotations

import json
from datetime import timedelta

from nm import records
from nm.shared import clock, identifiers
from nm.shared.failures import Failure

TABLES = (
    """CREATE TABLE account_closure (
       operation TEXT PRIMARY KEY, account TEXT NOT NULL, session TEXT, expected INTEGER NOT NULL,
       challenge TEXT, expires TEXT, status_mark TEXT NOT NULL,
       phase TEXT NOT NULL CHECK (phase IN ('prepared','cancelled','frozen','accepted')),
       generation INTEGER, frozen_at TEXT, deadline TEXT, access BLOB) STRICT""",
    """CREATE UNIQUE INDEX current_account_closure ON account_closure(account)
       WHERE phase IN ('prepared','frozen','accepted')""",
    """CREATE TABLE closed_trial_mark (
       mark TEXT PRIMARY KEY, version INTEGER NOT NULL, expires TEXT NOT NULL) STRICT""",
    """CREATE TABLE closure_callback (
       fingerprint TEXT PRIMARY KEY, generation INTEGER NOT NULL, expires TEXT NOT NULL) STRICT""",
    """CREATE TABLE deletion_selection (
       operation TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES account, session TEXT NOT NULL,
       matter TEXT NOT NULL, revision INTEGER NOT NULL, view TEXT NOT NULL, challenge TEXT NOT NULL,
       expected INTEGER NOT NULL, expires TEXT NOT NULL, authorized_proof TEXT) STRICT""",
)
PREPARATION = timedelta(minutes=10)
DISPOSAL = timedelta(days=30)


def denied(db, account):
    return db.execute("SELECT 1 FROM account_closure WHERE account=? AND phase IN ('frozen','accepted')", (account,)).fetchone() is not None


def stale_callback(db, identity, legacy, sequence, now):
    row = db.execute("SELECT 1 FROM closure_callback WHERE fingerprint IN (?,?) AND generation>? AND expires>?",
                     (identity, legacy, sequence, clock.written(now))).fetchone()
    return row is not None


class Closure:
    def __init__(self, accounts):
        self._accounts = accounts
        self._db, self._key = accounts._database, accounts._key
        self._positions = accounts.positions

    @staticmethod
    def scope(account):
        return f"account-denial/{account}"

    def _witness(self):
        if self._positions is None:
            raise Failure("access.keeping_failed", kind="ClosureProtection")
        return self._positions

    def _token(self, account, operation, secret):
        return self._key.fingerprint("closure receipt", account, operation, secret)

    def _mark(self, operation, token):
        return self._key.fingerprint("closure status", operation, token)

    def _purpose(self, account, operation):
        return f"accounts/{account}/closure/{operation}"

    @staticmethod
    def _answer(row):
        result = {"operation": row["operation"], "phase": row["phase"]}
        if row["phase"] == "prepared":
            result |= {"challenge": row["challenge"], "expected": row["expected"], "expires": row["expires"]}
        if row["deadline"]:
            result["deadline"] = row["deadline"]
        return result

    def _intent(self, db, account, operation):
        row = db.execute("SELECT * FROM account_closure WHERE operation=? AND account=?", (operation, account)).fetchone()
        if row is None:
            raise Failure("access.not_yours")
        return row

    def prepare(self, account, secret, operation):
        from nm.front_door.security import state
        self._witness()
        if not identifiers.is_identifier(operation, "request"):
            raise Failure("handover.refused")
        session = self._accounts._mark(secret)
        token = self._token(account, operation, secret)
        def prepare(db):
            self._accounts.security._active(db, account, session)
            if denied(db, account):
                raise Failure("access.not_yours")
            now = clock.now()
            existing = db.execute("SELECT * FROM account_closure WHERE operation=?", (operation,)).fetchone()
            if existing:
                if existing["account"] != account or existing["session"] != session:
                    raise Failure("access.not_yours")
                if existing["expires"] is None or existing["expires"] <= clock.written(now):
                    raise Failure("access.not_yours")
                return self._answer(existing)
            db.execute("UPDATE account_closure SET phase='cancelled' WHERE account=? AND phase='prepared' AND expires<=?",
                       (account, clock.written(now)))
            if db.execute("SELECT 1 FROM account_closure WHERE account=? AND phase='prepared'", (account,)).fetchone():
                raise Failure("handover.refused", kind="ClosurePending")
            current = state(db, account)
            expires = clock.written(now + PREPARATION)
            challenge = self._key.fingerprint("closure preparation", account, session, operation, str(current["revision"]),
                                              str(current["changed_sequence"]), expires)
            db.execute("INSERT INTO account_closure VALUES (?,?,?,?,?,?,?,'prepared',?,NULL,NULL,NULL)",
                       (operation, account, session, current["revision"], challenge, expires, self._mark(operation, token),
                        current["changed_sequence"]))
            return self._answer(self._intent(db, account, operation))
        return self._db.write(prepare) | {"token": token}

    def cancel(self, account, secret, operation, challenge):
        session = self._accounts._mark(secret)
        def cancel(db):
            self._accounts.security._active(db, account, session)
            row = self._intent(db, account, operation)
            if row["session"] != session or row["challenge"] != challenge:
                raise Failure("access.not_yours")
            if row["phase"] == "prepared":
                db.execute("UPDATE account_closure SET phase='cancelled' WHERE operation=?", (operation,))
            return self._answer(self._intent(db, account, operation))
        return self._db.write(cancel)

    def freeze(self, account, secret, operation, challenge, proof):
        from nm.front_door.security import state
        self._witness()
        def freeze(db):
            row = self._intent(db, account, operation)
            current = state(db, account)
            if row["phase"] != "prepared" or row["session"] != self._accounts._mark(secret) or row["challenge"] != challenge:
                raise Failure("access.not_yours")
            now = clock.now()
            if clock.read(row["expires"]) <= now or (row["expected"], row["generation"]) != (current["revision"], current["changed_sequence"]):
                raise Failure("access.signin_failed")
            binding = {"target": operation, "challenge": challenge}
            self._accounts.security.consume_close_proof(db, account, secret, proof, row["expected"], binding=binding)
            # The original eligible mark belongs to this account only if it actually got a trial.
            trial = db.execute("SELECT mark,version,grant_id FROM trial_mark WHERE account=?", (account,)).fetchone()
            mark = ({"mark": trial["mark"], "version": trial["version"], "grant": trial["grant_id"],
                     "expires": clock.year_deadline(clock.written(now))} if trial else None)
            callbacks = sorted({one[0] for one in db.execute("SELECT fingerprint FROM identity WHERE account=?", (account,))}
                               | {one[0] for one in db.execute("SELECT number_fingerprint FROM way_in WHERE account=?", (account,))}
                               | {one[0] for one in db.execute("SELECT identity FROM retired_identity WHERE account=?", (account,))})
            generation = self._accounts.security.invalidate_all(db, account)
            frozen, deadline = clock.written(now), clock.written(now + DISPOSAL)
            payload = {"kind": "account", "account": account, "generation": generation, "freeze": frozen,
                       "deadline": deadline, "status_mark": row["status_mark"], "trial": mark, "callbacks": callbacks,
                       "callback_expiry": clock.written(now + PREPARATION)}
            db.execute("UPDATE account_closure SET phase='frozen',generation=?,frozen_at=?,deadline=?,access=? WHERE operation=?",
                       (generation, frozen, deadline, self._key.lock(json.dumps(payload, sort_keys=True), self._purpose(account, operation)), operation))
            self._callback_fences(db, payload)
            return self._answer(self._intent(db, account, operation))
        return self._db.write(freeze)

    def _callback_fences(self, db, access):
        if clock.read(access["callback_expiry"]) <= clock.now():
            return
        db.execute("DELETE FROM closure_callback WHERE expires<=?", (clock.written(clock.now()),))
        db.executemany("INSERT INTO closure_callback VALUES (?,?,?) ON CONFLICT(fingerprint) DO UPDATE SET "
                       "generation=excluded.generation,expires=excluded.expires",
                       [(mark, access["generation"], access["callback_expiry"]) for mark in access["callbacks"]])

    def lookup(self, operation, token):
        with self._db.reading() as db:
            row = db.execute("SELECT * FROM account_closure WHERE operation=? AND status_mark=?", (operation, self._mark(operation, token))).fetchone()
            if row is None:
                raise Failure("access.not_yours")
            cutoff = row["deadline"] if row["phase"] in ("frozen", "accepted") else row["expires"]
            if cutoff is None or clock.read(cutoff) <= clock.now():
                raise Failure("access.not_yours")
            return row["account"], self._answer(row)

    def access(self, account, operation):
        with self._db.reading() as db:
            row = self._intent(db, account, operation)
            if row["phase"] != "frozen" or row["access"] is None:
                raise Failure("access.not_yours")
            return json.loads(self._key.unlock(bytes(row["access"]), self._purpose(account, operation)))

    def combine(self, account, operation, protection):
        witness = self._witness()
        access = self.access(account, operation)
        protected = json.loads(protection)
        if (protected.get("account"), protected.get("generation"), protected.get("freeze"), protected.get("deadline")) != (
                account, access["generation"], access["freeze"], access["deadline"]):
            raise Failure("store.file_damaged")
        payload = {"kind": "account_close", "matter_store": protected, "access": access}
        return witness.commit(self.scope(account), 0, operation, payload)

    def settle(self, account, operation):
        """Apply the known combined receipt. All identifying associations are removed only after acceptance."""
        witness = self._witness()
        receipt = witness.read(self.scope(account))
        if receipt is None or receipt.operation != operation:
            raise Failure("access.keeping_failed", kind="ClosureProtection")
        access = self._validated(receipt)
        with self._accounts.private.exclusion(account):
            self._accounts.private.dispose_terminal(receipt)
            current_mark = witness.retire_closed_account(receipt)
            def apply(db):
                row = self._intent(db, account, operation)
                if row["phase"] != "accepted":
                    if row["phase"] != "frozen" or row["frozen_at"] != access["freeze"] or row["deadline"] != access["deadline"]:
                        raise Failure("store.file_damaged")
                    self._purge(db, account, access, current_mark)
                    db.execute("UPDATE account_closure SET phase='accepted',session=NULL,challenge=NULL,expires=NULL,access=NULL WHERE operation=?", (operation,))
                return self._answer(self._intent(db, account, operation))
            result = self._db.write(apply)
        # Complete authorised P2 removal even if the independent P12 path is
        # unavailable. Its own cleanup is retried with the same receipt.
        try:
            self._diagnostics(receipt)
        except Failure as error:
            records.record_failure(error, part="front door", step="H41 status")
        return result

    def _diagnostics(self, receipt):
        access = self._validated(receipt)
        anonymize = records.H40.uses("anonymize", records.anonymize_closed)
        return anonymize(account=access["account"], operation=receipt.operation, frozen_at=access["freeze"],
                         matters=[child["matter"] for child in receipt.payload["matter_store"]["children"]])

    def resume(self, account, operation, store):
        """Reconcile the same original freeze for the browser or the worker."""
        with self._db.reading() as db:
            status = self._answer(self._intent(db, account, operation))
        if status["phase"] != "frozen":
            return status
        try:
            access = self.access(account, operation)
            matter = store.freeze_account(account=account, operation=operation,
                generation=access["generation"], frozen_at=clock.read(access["freeze"]))
            self.combine(account, operation, matter["protection"])
            accepted = store.accept_account(account=account, operation=operation)
            if accepted["phase"] == "accepted":
                return self.settle(account, operation)
        except Failure as error:
            records.record_failure(error, part="front door", step="H41 status", account=account)
        return status

    def maintain(self, store):
        """Expire temporary receipt state and retry terminal work without moving its cutoff."""
        def local(db):
            now = clock.written(clock.now())
            db.execute("DELETE FROM account_closure WHERE phase IN ('prepared','cancelled') AND expires<=?", (now,))
            db.execute("DELETE FROM deletion_selection WHERE expires<=?", (now,))
            db.execute("DELETE FROM closure_callback WHERE expires<=?", (now,))
            db.execute("DELETE FROM closed_trial_mark WHERE expires<=?", (now,))
            return db.execute("SELECT account,operation FROM account_closure WHERE phase='frozen'").fetchall()
        pending = self._db.write(local)
        if self._positions is not None:
            for row in pending:
                self.resume(row["account"], row["operation"], store)
            self._accounts.private.reconcile_matter_terminals()
            # Also replay against an older P12 copy while local P2 already says accepted.
            for receipt in self._positions.heads("account-denial/"):
                try:
                    self._diagnostics(receipt)
                except Failure as error:
                    records.record_failure(error, part="front door", step="H41 status")
            self._positions.expire_trial_marks()

    def _validated(self, receipt):
        outer = receipt.payload
        if receipt.sequence != 1 or outer.get("kind") != "account_close" or set(outer) != {"kind", "matter_store", "access"}:
            raise Failure("store.file_damaged")
        access, protected = outer["access"], outer["matter_store"]
        if not isinstance(access, dict) or not isinstance(protected, dict):
            raise Failure("store.file_damaged")
        account = access.get("account")
        if (not identifiers.is_identifier(account, "user") or receipt.scope != self.scope(account)
                or access.get("kind") != "account" or any(access.get(key) != protected.get(key) for key in ("account", "generation", "freeze", "deadline"))
                or clock.written(clock.read(access["freeze"]) + DISPOSAL) != access["deadline"]):
            raise Failure("store.file_damaged")
        return access

    def restore(self):
        """Install every independently terminal account denial before any account restoration or authentication."""
        if self._positions is None:
            return
        for receipt in self._positions.heads("account-denial/"):
            access = self._validated(receipt)
            account, operation = access["account"], receipt.operation
            def install(db):
                matches = db.execute("SELECT * FROM account_closure WHERE operation=? OR (account=? AND phase IN ('frozen','accepted'))",
                                     (operation, account)).fetchall()
                for existing in matches:
                    if (existing["operation"], existing["account"]) != (operation, account):
                        raise Failure("store.file_damaged")
                    if existing["phase"] in ("frozen", "accepted"):
                        if (existing["frozen_at"], existing["deadline"], existing["generation"], existing["status_mark"]) != (
                                access["freeze"], access["deadline"], access["generation"], access["status_mark"]):
                            raise Failure("store.file_damaged")
                        return
                db.execute("UPDATE account_closure SET phase='cancelled' WHERE account=? AND phase='prepared'", (account,))
                db.execute("INSERT INTO account_closure VALUES (?,?,NULL,0,NULL,NULL,?,'frozen',?,?,?,?) ON CONFLICT(operation) DO UPDATE SET phase='frozen',session=NULL,challenge=NULL,expires=NULL,status_mark=excluded.status_mark,generation=excluded.generation,frozen_at=excluded.frozen_at,deadline=excluded.deadline,access=excluded.access",
                           (operation, account, access["status_mark"], access["generation"], access["freeze"], access["deadline"],
                            self._key.lock(json.dumps(access, sort_keys=True), self._purpose(account, operation))))
                db.execute("UPDATE security_sequence SET sequence=CASE WHEN sequence<? THEN ? ELSE sequence END WHERE singleton=1",
                           (access["generation"], access["generation"]))
                self._callback_fences(db, access)
            self._db.write(install)
            try:
                self.settle(account, operation)
            except Failure as error:
                # An independently terminal account is still denied. Its remaining removal waits for reconciliation.
                records.record_failure(error, part="front door", step="H41 status", account=account)

    def _purge(self, db, account, access, current_mark):
        from nm.front_door.security import Security
        # Old restores may carry either side of the local freeze. Remove all their valid identity and accounting associations.
        for row in db.execute("SELECT secret_fingerprint FROM session WHERE account=?", (account,)).fetchall():
            Security._revoke(db, row[0])
        addresses = {row[0] for row in db.execute("SELECT address FROM password WHERE account=?", (account,))}
        addresses.update(row[0] for row in db.execute("SELECT a.address FROM identity_address a JOIN identity i ON i.fingerprint=a.identity WHERE i.account=?", (account,)))
        addresses.update(row[0] for row in db.execute("SELECT email_fingerprint FROM account WHERE id=?", (account,)))
        db.execute("DELETE FROM owner WHERE identity IN (SELECT fingerprint FROM identity WHERE account=?)", (account,))
        db.execute("DELETE FROM opened_by WHERE identity IN (SELECT fingerprint FROM identity WHERE account=?)", (account,))
        db.execute("DELETE FROM identity_address WHERE identity IN (SELECT fingerprint FROM identity WHERE account=?)", (account,))
        db.execute("DELETE FROM allowance_credit WHERE unit IN (SELECT unit FROM allowance_work WHERE account=?)", (account,))
        # Covered children point to original units; all belong to the same account.
        db.execute("UPDATE allowance_work SET original=NULL WHERE account=?", (account,))
        for table in ("allowance_work", "allowance_adjustment", "actual_expense", "actual_expense_total", "monthly_adjustment", "allowance", "trial_mark",
                      "registration_pending", "deletion_selection", "security_pending", "security_receipt", "security_challenge",
                      "retired_identity", "account_security", "identity", "way_in", "password", "device", "email_join", "activation",
                      "operation", "acceptance", "profile"):
            db.execute(f"DELETE FROM {table} WHERE account=?", (account,))
        # Do not erase an independent user's access attempt or invitation just because its address collides.
        for address in addresses:
            used = db.execute("SELECT 1 FROM account WHERE email_fingerprint=? AND id<>? UNION "
                              "SELECT 1 FROM identity_address WHERE address=? UNION SELECT 1 FROM password WHERE address=?",
                              (address, account, address, address)).fetchone()
            if not used:
                db.execute("DELETE FROM email_code WHERE address=?", (address,))
                db.execute("DELETE FROM access_attempt WHERE address=?", (address,))
                db.execute("DELETE FROM let_in WHERE email_fingerprint=?", (address,))
        db.execute("DELETE FROM account WHERE id=?", (account,))
        db.execute("DELETE FROM account_closure WHERE account=? AND phase='cancelled'", (account,))
        mark = access["trial"]
        if mark and current_mark:
            db.execute("INSERT INTO closed_trial_mark VALUES (?,?,?) ON CONFLICT(mark) DO UPDATE SET "
                       "version=excluded.version,expires=excluded.expires", (mark["mark"], mark["version"], mark["expires"]))
