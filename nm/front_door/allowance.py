"""P2's synthetic allowance arithmetic. All amounts are whole invented allowance units.

An original work unit owns its cap, earning rule and settlement. Actual provider expense
belongs to the separate records ledger and cannot determine the amount earned here.
"""
from __future__ import annotations

from calendar import monthrange
from contextlib import nullcontext
from datetime import date, timedelta
import json
from typing import Any

from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import issue_exclusion
from nm.front_door.allowance_cards import H52, H70, H72

TRIAL = 100
RULE = "synthetic-1"
CAP = 30
EARNING = 9
MAXIMUM = 10**12

TABLES = (
    """CREATE TABLE allowance_settings (
       singleton INTEGER PRIMARY KEY CHECK (singleton=1), trial INTEGER NOT NULL CHECK (trial>=0),
       daily INTEGER NOT NULL CHECK (daily>=0), revision INTEGER NOT NULL) STRICT""",
    """CREATE TABLE registration_pending (
       account TEXT PRIMARY KEY REFERENCES account, operation TEXT NOT NULL UNIQUE,
       digest TEXT NOT NULL, made TEXT NOT NULL, trial INTEGER NOT NULL, registration BLOB NOT NULL) STRICT""",
    """CREATE TABLE allowance (
       account TEXT PRIMARY KEY REFERENCES account, settled INTEGER NOT NULL CHECK (settled >= 0),
       revision INTEGER NOT NULL, plan INTEGER NOT NULL CHECK (plan >= 0),
       plan_begins TEXT, plan_ends TEXT, suspended INTEGER NOT NULL CHECK (suspended IN (0, 1)),
       protected_sequence INTEGER NOT NULL DEFAULT 0, funded INTEGER NOT NULL DEFAULT 0 CHECK (funded >= 0)) STRICT""",
    """CREATE TABLE trial_mark (
       mark TEXT PRIMARY KEY, version INTEGER NOT NULL, grant_id TEXT NOT NULL UNIQUE,
       account TEXT REFERENCES account, expires TEXT, made TEXT NOT NULL) STRICT""",
    """CREATE TABLE monthly_adjustment (
       account TEXT NOT NULL REFERENCES account, month TEXT NOT NULL, plan INTEGER NOT NULL,
       amount INTEGER NOT NULL CHECK (amount >= 0), made TEXT NOT NULL,
       PRIMARY KEY (account, month)) STRICT""",
    """CREATE TABLE allowance_work (
       unit TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES account, rule TEXT NOT NULL,
       class TEXT NOT NULL CHECK (class IN ('new', 'covered')),
       original TEXT REFERENCES allowance_work, cap INTEGER NOT NULL CHECK (cap >= 0),
       agreed INTEGER NOT NULL CHECK (agreed >= 0 AND agreed <= cap),
       earned INTEGER NOT NULL DEFAULT 0 CHECK (earned >= 0 AND earned <= cap),
       state TEXT NOT NULL CHECK (state IN ('held','earned','cancelled')),
       evidence TEXT, made TEXT NOT NULL) STRICT""",
    "CREATE INDEX allowance_work_account ON allowance_work (account, state)",
    """CREATE TABLE allowance_adjustment (
       operation TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES account, actor TEXT NOT NULL,
       action TEXT NOT NULL, reason BLOB NOT NULL, digest TEXT NOT NULL, receipt TEXT NOT NULL, made TEXT NOT NULL) STRICT""",
    """CREATE TABLE allowance_credit (
       unit TEXT PRIMARY KEY REFERENCES allowance_work, operation TEXT NOT NULL UNIQUE REFERENCES allowance_adjustment,
       amount INTEGER NOT NULL CHECK (amount >= 0)) STRICT""",
    """CREATE TABLE actual_expense (
       attempt TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES account, revision INTEGER NOT NULL,
       amount INTEGER NOT NULL CHECK (amount >= 0), finality TEXT NOT NULL CHECK (finality IN ('pending','final','disputed')),
       fingerprint TEXT NOT NULL, at TEXT NOT NULL) STRICT""",
)


ACTUAL_TOTAL_TABLE = """CREATE TABLE actual_expense_total (
    account TEXT PRIMARY KEY REFERENCES account, known INTEGER NOT NULL CHECK (known>=0),
    unresolved INTEGER NOT NULL CHECK (unresolved>=0)) STRICT"""

ACTUAL_EXPIRY_INDEX = "CREATE INDEX actual_expense_expiry ON actual_expense (at)"


def _amount(value: int) -> None:
    if type(value) is not int or not 0 <= value <= MAXIMUM:
        raise Failure("handover.refused", kind="Amount")


def _position(db, account: str):
    row = db.execute("SELECT * FROM allowance WHERE account = ?", (account,)).fetchone()
    if row is None:
        raise Failure("access.keeping_failed", kind="AllowanceMissing")
    return row


def _held(db, account: str) -> int:
    value = db.execute("SELECT coalesce(sum(cap), 0) AS held FROM allowance_work WHERE account = ? AND state = 'held'",
                       (account,)).fetchone()["held"]
    return int(value)


def _month(now) -> str:
    return clock.written(now)[:7]


def _adjust(db, account: str, now) -> None:
    row = _position(db, account)
    today, month = clock.written(now)[:10], _month(now)
    if row["suspended"] or not row["plan_begins"] or not row["plan_begins"] <= today <= row["plan_ends"]:
        return
    if db.execute("SELECT 1 FROM monthly_adjustment WHERE account = ? AND month = ?", (account, month)).fetchone():
        return
    amount = max(0, row["plan"] - row["settled"])
    db.execute("INSERT INTO monthly_adjustment VALUES (?, ?, ?, ?, ?)", (account, month, row["plan"], amount, clock.written(now)))
    db.execute("UPDATE allowance SET funded = CASE WHEN ? > 0 THEN settled + ? ELSE funded END, settled = settled + ?, revision = revision + 1 WHERE account = ?",
               (amount, amount, amount, account))


def _balance(db, account: str) -> dict[str, Any]:
    row, held = _position(db, account), _held(db, account)
    if held > row["settled"]:
        raise Failure("records.balance_differs")
    return {"settled": row["settled"], "held": held, "available": row["settled"] - held,
            "revision": row["revision"], "suspended": bool(row["suspended"]), "funded": row["funded"]}


def grant_trial(db, account: str, now, original_address: str, positions=None) -> bool:
    """Called in the registration transaction. A previously used address receives no new trial."""
    if db.execute("SELECT 1 FROM allowance WHERE account = ?", (account,)).fetchone():
        return True
    existing = db.execute("SELECT account, expires FROM trial_mark WHERE mark = ?", (original_address,)).fetchone()
    if existing and existing["expires"] and clock.read(existing["expires"]) <= now:
        db.execute("DELETE FROM trial_mark WHERE mark = ?", (original_address,))
        existing = None
    amount = 0 if existing else TRIAL
    scope = f"trial/{original_address}"
    if positions is not None:
        position = positions.read(scope)
        if position and not position.payload.get("expired") and not (position.payload.get("expires") and clock.read(position.payload["expires"]) <= now):
            grant = position.payload
            amount = grant["amount"] if grant.get("account") == account else 0
        elif existing:
            raise Failure("access.keeping_failed", kind="GrantPosition")
        else:
            grant = {"account": account, "grant": identifiers.new("request"), "amount": TRIAL, "made": clock.written(now)}
            positions.commit(scope, position.sequence if position else 0, f"grant/{grant['grant']}", grant)
    else:
        grant = {"account": account, "grant": identifiers.new("request"), "amount": amount, "made": clock.written(now)}
    if not existing and amount:
        db.execute("INSERT INTO trial_mark VALUES (?, 1, ?, ?, NULL, ?)",
                   (original_address, grant["grant"], account, grant["made"]))
    db.execute("INSERT INTO allowance (account, settled, revision, plan, plan_begins, plan_ends, suspended, funded) VALUES (?, ?, 0, 0, NULL, NULL, 0, ?)",
               (account, amount, amount))
    return True


def prepare_activation(positions, *, account: str, mark: str, operation: str, digest: str, made: str, trial: int, registration: dict | None = None):
    """One recoverable admission receipt. A pending local registration reserves the original day first."""
    if positions is None:
        raise Failure("access.keeping_failed", kind="AllowanceProtection")
    _amount(trial)
    identity = f"activation/{operation}"
    binding = {"account": account, "mark": mark, "digest": digest, "made": made, "trial": trial, "registration": registration}
    def matches(receipt):
        if any(receipt.payload.get(name) != value for name, value in binding.items()):
            raise Failure("handover.refused", kind="RequestConflict")
        return receipt

    for _ in range(3):
        prior = positions.replay(identity)
        if prior:
            return matches(prior)
        trial_scope = f"trial/{mark}"
        head = positions.read(trial_scope)
        expired = bool(head and head.payload.get("expires") and clock.read(head.payload["expires"]) <= clock.read(made))
        if head is None or expired:
            scope, sequence = trial_scope, head.sequence if head else 0
            payload = binding | {"grant": identifiers.new("request"), "amount": trial, "eligible": True}
        else:
            scope, sequence = f"activation/{account}", 0
            payload = binding | {"grant": None, "amount": 0, "eligible": False}
        try:
            return matches(positions.commit(scope, sequence, identity, payload))
        except Failure as error:
            if error.kind != "PositionChanged":
                raise
    raise Failure("store.busy", kind="TrialPosition")


def apply_activation(db, account, receipt) -> None:
    """Project the known independent registration decision in the activation transaction."""
    payload = receipt.payload
    if payload["account"] != account:
        raise Failure("access.not_yours")
    mark, now = payload["mark"], clock.read(payload["made"])
    if payload["eligible"]:
        anonymous = db.execute("SELECT expires FROM closed_trial_mark WHERE mark=?", (mark,)).fetchone()
        if anonymous and clock.read(anonymous["expires"]) > now:
            raise Failure("records.balance_differs", kind="TrialPosition")
        db.execute("DELETE FROM closed_trial_mark WHERE mark=? AND expires<=?", (mark, clock.written(now)))
        previous = db.execute("SELECT * FROM trial_mark WHERE mark=?", (mark,)).fetchone()
        if previous and previous["expires"] and clock.read(previous["expires"]) <= now:
            db.execute("DELETE FROM trial_mark WHERE mark=?", (mark,))
            previous = None
        if previous and (previous["account"], previous["grant_id"]) != (account, payload["grant"]):
            raise Failure("records.balance_differs", kind="TrialPosition")
        if previous is None:
            db.execute("INSERT INTO trial_mark VALUES (?, 1, ?, ?, NULL, ?)",
                       (mark, payload["grant"], account, payload["made"]))
    amount = payload["amount"]
    existing = db.execute("SELECT settled,revision FROM allowance WHERE account=?", (account,)).fetchone()
    if existing and (existing["settled"], existing["revision"]) != (amount, 0):
        raise Failure("records.balance_differs", kind="ActivationPosition")
    db.execute("INSERT INTO allowance (account, settled, revision, plan, plan_begins, plan_ends, suspended, funded) "
               "VALUES (?, ?, 0, 0, NULL, NULL, 0, ?) ON CONFLICT DO NOTHING", (account, amount, amount))


def seed_settings(db):
    db.execute("INSERT INTO allowance_settings VALUES (1, ?, 20, 0) ON CONFLICT DO NOTHING", (TRIAL,))


def read_settings(db):
    row = db.execute("SELECT trial,daily,revision FROM allowance_settings WHERE singleton=1").fetchone()
    if row is None:
        raise Failure("store.version_unknown")
    return dict(row)


class Allowance:
    def __init__(self, database, key, positions=None):
        self._database, self._key, self._positions = database, key, positions
        self._standing_verifier=None
        self._standing_witness=None
        self.read = H52.provides("balance", self.balance)
        self.reserve_work = H70.provides("reserve", self.reserve)
        self.finish_work = H70.provides("finish", self.finish)
        self.apply_actual = H72.provides("apply", self.apply_expense)

    def guard(self, account: str, turn: str, hold: int | None = None) -> None:
        """The synthetic protected route is required before a physical model call or issue."""
        if self._positions is None:
            raise Failure("access.keeping_failed", kind="AllowanceProtection")
        def existing(db):
            from nm.front_door.closure import denied
            if denied(db, account):
                raise Failure("access.not_yours")
            self._recover(db, account)
            return db.execute("SELECT original FROM allowance_work WHERE account=? AND unit=?", (account, turn)).fetchone()
        work = self._database.write(existing)
        receipt = H70.uses("reserve", self.reserve_work)(account=account, unit=turn, original=work["original"] if work else None)
        if receipt["state"] == "cancelled":
            raise Failure("access.allowance_used", kind="CancelledWork")

    def bind_standing_verifier(self, verify, witness=None):
        self._standing_verifier=verify
        self._standing_witness=witness

    def guard_standing(self, account, turn, hold, context):
        if self._positions is None:
            raise Failure("access.keeping_failed",kind="AllowanceProtection")
        receipt=H70.uses("reserve",self.reserve_work)(account=account,unit=turn,original=context["source"],standing_proof=context["proof"],hold=hold)
        if receipt["state"]!="held":
            raise Failure("access.allowance_used",kind="StandingSettled")

    def complete_checked(self, account: str, turn: str, entry: str) -> None:
        """A durable checked issue supplies the original settlement evidence."""
        with self._database.reading() as db:
            work = db.execute("SELECT rule, agreed FROM allowance_work WHERE account=? AND unit=?", (account, turn)).fetchone()
        if work is None:
            raise Failure("records.balance_differs", kind="UnreservedWork")
        evidence = self._key.fingerprint("checked earning", account, turn, entry)
        H70.uses("finish", self.finish_work)(account=account, unit=turn, outcome="earned", amount=work["agreed"],
                                              rule=work["rule"], evidence=evidence)

    def reconcile_checked(self, lookup, standing_lookup=None) -> None:
        """Recover a checked reply committed before a settlement receipt or a host failure."""
        from nm import records
        with self._database.reading() as db:
            pending = db.execute("SELECT account,unit,rule FROM allowance_work WHERE state='held' ORDER BY made").fetchall()
        for row in pending:
            if not identifiers.is_identifier(row["unit"], "turn"):
                continue
            try:
                if row["rule"].startswith("standing-v1/") and standing_lookup:
                    result=standing_lookup(account=row["account"],turn=row["unit"])
                    value=result.get("receipt")
                    if result.get("cancelled"):
                        witness=self._key.fingerprint("cancelled earning",row["account"],row["unit"],result["cancelled"])
                        H70.uses("finish",self.finish_work)(account=row["account"],unit=row["unit"],outcome="cancelled",
                                                           amount=0,rule=row["rule"],evidence=witness)
                else:
                    value=lookup(account=row["account"],turn=row["unit"])["entry"]
                if value:
                    self.complete_checked(row["account"],row["unit"],value)
            except Failure as error:
                records.record_failure(error, part="front door", step="H70 reconcile", account=row["account"], belongs_to=row["unit"])

    def apply_expense(self, account: str, *, attempt: str, revision: int, amount: int, finality: str,
                      fingerprint: str, at: str) -> dict[str, int | str]:
        """Apply P12's cumulative actual-cost position independently of the user's units."""
        _amount(amount)
        if type(revision) is not int or revision < 0 or finality not in ("pending", "final", "disputed"):
            raise Failure("handover.refused", kind="ActualCost")
        try:
            if clock.written(clock.read(at)) != at:
                raise ValueError
            cutoff = clock.year_deadline(at)
        except (TypeError, ValueError, OverflowError):
            raise Failure("handover.refused", kind="OriginalCostClock") from None

        def apply(db):
            now = clock.written(clock.now())
            if not at <= now < cutoff:
                raise Failure("handover.refused", kind="OriginalCostClock")
            from nm.front_door.closure import denied
            if denied(db, account) or db.execute("SELECT 1 FROM account WHERE id=?", (account,)).fetchone() is None:
                raise Failure("access.not_yours")
            previous = db.execute("SELECT * FROM actual_expense WHERE attempt=?", (attempt,)).fetchone()
            if previous and (previous["account"], previous["at"]) != (account, at):
                raise Failure("records.balance_differs")
            if previous and revision == previous["revision"]:
                if (previous["amount"], previous["finality"], previous["fingerprint"]) == (amount, finality, fingerprint):
                    state = "unchanged"
                else:
                    db.execute("UPDATE actual_expense SET finality='disputed' WHERE attempt=?", (attempt,))
                    state = "disputed"
            elif previous and (revision < previous["revision"] or previous["finality"] == "disputed"):
                state = "older" if revision < previous["revision"] else "disputed"
            else:
                db.execute("""INSERT INTO actual_expense VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(attempt) DO UPDATE SET
                           revision=excluded.revision, amount=excluded.amount, finality=excluded.finality, fingerprint=excluded.fingerprint""",
                           (attempt, account, revision, amount, finality, fingerprint, at))
                state = "accepted"
            applied = db.execute("SELECT attempt,account,revision,amount,finality,fingerprint,at FROM actual_expense WHERE attempt=?",
                                 (attempt,)).fetchone()
            return self._expense_totals(db, account) | {"state": state, "applied": dict(applied)}
        return self._database.write(apply)

    def retire_actual(self) -> int:
        """Retain only open-account cumulative totals after each detailed position's original year."""
        now = clock.now()
        written = clock.written(now)
        candidate = clock.written(now - timedelta(days=365))
        with self._database.reading() as db:
            possible = db.execute("SELECT at FROM actual_expense WHERE at<=?", (candidate,)).fetchall()
            if not any(written >= clock.year_deadline(row["at"]) for row in possible):
                return 0

        def retire(db):
            rows = [row for row in db.execute("SELECT attempt,account,amount,finality,at FROM actual_expense WHERE at<=?", (candidate,))
                    if written >= clock.year_deadline(row["at"])]
            totals = {}
            for row in rows:
                known, unresolved = totals.get(row["account"], (0, 0))
                final = row["finality"] == "final"
                totals[row["account"]] = known + (row["amount"] if final else 0), unresolved + int(not final)
            db.executemany("""INSERT INTO actual_expense_total VALUES (?,?,?) ON CONFLICT(account) DO UPDATE SET
                            known=actual_expense_total.known+excluded.known,
                            unresolved=actual_expense_total.unresolved+excluded.unresolved""",
                           [(account, known, unresolved) for account, (known, unresolved) in totals.items()])
            db.executemany("DELETE FROM actual_expense WHERE attempt=?", [(row["attempt"],) for row in rows])
            return len(rows)
        return self._database.write(retire)

    @staticmethod
    def _expense_totals(db, account):
        row = db.execute("""SELECT coalesce(sum(CASE WHEN finality='final' THEN amount ELSE 0 END),0) AS known,
                          coalesce(sum(CASE WHEN finality='pending' THEN 1 ELSE 0 END),0) AS pending,
                          coalesce(sum(CASE WHEN finality='disputed' THEN 1 ELSE 0 END),0) AS disputed
                          FROM actual_expense WHERE account=?""", (account,)).fetchone()
        totals = {name: int(row[name]) for name in ("known", "pending", "disputed")}
        historical = db.execute("SELECT known,unresolved FROM actual_expense_total WHERE account=?", (account,)).fetchone()
        if historical:
            totals["known"] += int(historical["known"])
            totals["disputed"] += int(historical["unresolved"])
        return totals

    def _scope(self, account):
        return f"allowance/{account}"

    def recover(self, db, account):
        """Compare an existing allowance position before opening fresh authority."""
        if db.execute("SELECT 1 FROM allowance WHERE account=?", (account,)).fetchone():
            self._recover(db, account)

    def settings(self):
        def read(db):
            self._recover_settings(db)
            return read_settings(db)
        return self._database.write(read)

    def _recover_settings(self, db):
        local = read_settings(db)
        if self._positions is None:
            if local["revision"]:
                raise Failure("access.keeping_failed", kind="AllowanceProtection")
            return
        head = self._positions.read("allowance-settings")
        if (head.sequence if head else 0) < local["revision"]:
            raise Failure("access.keeping_failed", kind="SettingsPosition")
        if head and head.sequence > local["revision"]:
            db.execute("UPDATE allowance_settings SET trial=?,daily=?,revision=? WHERE singleton=1",
                       (head.payload["trial"], head.payload["daily"], head.sequence))

    def change_settings(self, *, operation, authorize, expected, action, amount, reason):
        _amount(amount)
        if (action not in ("trial", "daily") or not identifiers.is_identifier(operation, "request")
                or not isinstance(reason, str) or not reason.strip() or len(reason) > 400 or type(expected) is not int or expected < 0):
            raise Failure("handover.refused")
        if self._positions is None:
            raise Failure("access.keeping_failed", kind="AllowanceProtection")

        def apply(db):
            actor = authorize(db)
            self._recover_settings(db)
            current = read_settings(db)
            identity = f"settings/{operation}"
            digest = self._key.fingerprint("settings change", actor, str(expected), action, str(amount), reason)
            prior = self._positions.replay(identity)
            if prior:
                if prior.payload["digest"] != digest:
                    raise Failure("handover.refused", kind="RequestConflict")
                return {name: prior.payload[name] for name in ("trial", "daily", "revision")}
            if current["revision"] != expected:
                raise Failure("handover.refused", kind="AllowanceChanged")
            result = current | {action: amount, "revision": expected + 1}
            self._positions.commit("allowance-settings", expected, identity,
                                   result | {"actor": actor, "digest": digest, "reason": reason, "at": clock.written(clock.now())})
            db.execute("UPDATE allowance_settings SET trial=?,daily=?,revision=? WHERE singleton=1",
                       (result["trial"], result["daily"], result["revision"]))
            return result
        return self._database.write(apply)

    def _recover(self, db, account):
        from nm.front_door.closure import denied
        if denied(db, account):
            raise Failure("access.not_yours")
        row = _position(db, account)
        if self._positions is None:
            return
        head = self._positions.read(self._scope(account))
        if (head.sequence if head else 0) < row["protected_sequence"]:
            raise Failure("access.keeping_failed", kind="AllowancePosition")
        for position in self._positions.history(self._scope(account), after=row["protected_sequence"]):
            delta = position.payload
            state = delta["state"]
            db.execute("UPDATE allowance SET settled=?, revision=?, plan=?, plan_begins=?, plan_ends=?, suspended=?, funded=?, protected_sequence=? WHERE account=?",
                       (*state, position.sequence, account))
            if delta["monthly"]:
                db.execute("INSERT INTO monthly_adjustment VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING", (account, *delta["monthly"]))
            if delta["work"]:
                work = delta["work"]
                db.execute("""INSERT INTO allowance_work VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                           ON CONFLICT(unit) DO UPDATE SET earned=excluded.earned, state=excluded.state, evidence=excluded.evidence""",
                           (work[0], account, *work[1:]))
            if delta["adjustment"]:
                adjust = delta["adjustment"]
                db.execute("INSERT INTO allowance_adjustment VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                           (adjust[0], account, *adjust[1:3], bytes.fromhex(adjust[3]), *adjust[4:]))
                if adjust[2] in ("suspend", "lift"):
                    from nm.front_door.security import Security
                    Security.invalidate_all(db, account)
            if delta["credit"]:
                db.execute("INSERT INTO allowance_credit VALUES (?, ?, ?) ON CONFLICT DO NOTHING", delta["credit"])

    def _protect(self, db, account, before, operation, now, *, unit=None, adjustment=None):
        if self._positions is None:
            return
        row = _position(db, account)
        if row["revision"] == before:
            return
        monthly = db.execute("SELECT month, plan, amount, made FROM monthly_adjustment WHERE account=? AND month=?",
                             (account, _month(now))).fetchone()
        work = (db.execute("SELECT unit, rule, class, original, cap, agreed, earned, state, evidence, made FROM allowance_work WHERE account=? AND unit=?",
                           (account, unit)).fetchone() if unit else None)
        changed = (db.execute("SELECT operation, actor, action, reason, digest, receipt, made FROM allowance_adjustment WHERE operation=?",
                              (adjustment,)).fetchone() if adjustment else None)
        credit = (db.execute("SELECT unit, operation, amount FROM allowance_credit WHERE operation=?", (adjustment,)).fetchone()
                  if adjustment else None)
        audit = list(changed) if changed else None
        if audit:
            audit[3] = bytes(audit[3]).hex()
        delta = {"state": [row[name] for name in ("settled", "revision", "plan", "plan_begins", "plan_ends", "suspended", "funded")],
                 "monthly": list(monthly) if monthly else None, "work": list(work) if work else None,
                 "adjustment": audit, "credit": list(credit) if credit else None}
        receipt = self._positions.commit(self._scope(account), row["protected_sequence"], operation, delta)
        db.execute("UPDATE allowance SET protected_sequence=? WHERE account=?", (receipt.sequence, account))

    def balance(self, account: str) -> dict[str, Any]:
        def read(db):
            self._recover(db, account)
            before = _position(db, account)["revision"]
            now = clock.now()
            _adjust(db, account, now)
            self._protect(db, account, before, f"month/{account}/{_month(now)}", now)
            return _balance(db, account)
        return self._database.write(read)

    @staticmethod
    def _validate_term(begins: str, ends: str) -> None:
        try:
            if date.fromisoformat(begins).isoformat() != begins or date.fromisoformat(ends).isoformat() != ends or begins > ends:
                raise ValueError
            today = clock.now().date()
            next_year = today.year + 1
            horizon = today.replace(year=next_year, day=min(today.day, monthrange(next_year, today.month)[1]))
            if date.fromisoformat(ends) > horizon:
                raise ValueError
        except (TypeError, ValueError):
            raise Failure("handover.refused", kind="PlanTerm") from None

    def adjust(self, account: str, *, operation: str, authorize, expected: int, action: str, reason: str,
               amount: int = 0, begins: str = "", ends: str = "", unit: str | None = None,
               invalidate=None) -> dict[str, Any]:
        """Run under the caller's current owner proof, and repeat only the same reviewed action."""
        _amount(amount)
        if action not in ("grant", "credit", "plan", "suspend", "lift") or not identifiers.is_identifier(operation, "request"):
            raise Failure("handover.refused", kind="Adjustment")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 400:
            raise Failure("handover.refused", kind="Reason")
        if action == "plan":
            self._validate_term(begins, ends)
        elif begins or ends:
            raise Failure("handover.refused", kind="PlanTerm")
        if action != "credit" and unit is not None or action in ("suspend", "lift") and amount:
            raise Failure("handover.refused", kind="Adjustment")
        def apply(db):
            actor = authorize(db)
            self._recover(db, account)
            digest = self._key.fingerprint("allowance adjustment", account, actor, str(expected), action,
                                           str(amount), begins, ends, unit or "", reason)
            earlier = db.execute("SELECT account, actor, digest, receipt FROM allowance_adjustment WHERE operation = ?", (operation,)).fetchone()
            if earlier:
                if (earlier["account"], earlier["actor"], earlier["digest"]) != (account, actor, digest):
                    raise Failure("handover.refused", kind="RequestConflict")
                return json.loads(earlier["receipt"])
            now = clock.now()
            before = _position(db, account)["revision"]
            _adjust(db, account, now)
            row = _position(db, account)
            if row["revision"] != expected:
                raise Failure("handover.refused", kind="AllowanceChanged")
            if action == "grant" or action == "credit":
                if row["settled"] + amount > MAXIMUM:
                    raise Failure("handover.refused", kind="Amount")
                if action == "credit":
                    earned = db.execute("SELECT earned FROM allowance_work WHERE unit = ? AND account = ? AND state = 'earned'", (unit, account)).fetchone()
                    if earned is None or earned["earned"] != amount or db.execute("SELECT 1 FROM allowance_credit WHERE unit = ?", (unit,)).fetchone():
                        raise Failure("records.balance_differs")
                db.execute("UPDATE allowance SET funded = CASE WHEN ? > 0 THEN settled + ? ELSE funded END, settled = settled + ?, revision = revision + 1 WHERE account = ?",
                           (amount, amount, amount, account))
            elif action == "plan":
                db.execute("UPDATE allowance SET plan = ?, plan_begins = ?, plan_ends = ?, revision = revision + 1 WHERE account = ?",
                           (amount, begins, ends, account))
                _adjust(db, account, now)
            else:
                if invalidate is None:
                    raise Failure("access.keeping_failed", kind="SessionInvalidation")
                db.execute("UPDATE allowance SET suspended = ?, revision = revision + 1 WHERE account = ?", (int(action == "suspend"), account))
                invalidate(db, account)
            result = _balance(db, account)
            locked_reason = self._key.lock(reason, f"accounts/{account}/allowance/{operation}/reason")
            db.execute("INSERT INTO allowance_adjustment VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (operation, account, actor, action, locked_reason, digest, json.dumps(result), clock.written(now)))
            if action == "credit":
                db.execute("INSERT INTO allowance_credit VALUES (?, ?, ?)", (unit, operation, amount))
            self._protect(db, account, before, f"adjustment/{operation}", now, adjustment=operation)
            return result
        with issue_exclusion(self._key, account) if action in ("suspend", "lift") else nullcontext():
            return self._database.write(apply)

    def reserve(self, account: str, unit: str, *, original: str | None = None, standing_proof: str | None = None, hold: int | None = None) -> dict[str, Any]:
        if not (identifiers.is_identifier(unit, "request") or identifiers.is_identifier(unit, "turn")):
            raise Failure("handover.refused", kind="WorkUnit")
        cap, earning, category = (0, 0, "covered") if original or standing_proof else (CAP, EARNING, "new")
        rule = "standing-v1/" + standing_proof if standing_proof else RULE
        if standing_proof and (not self._standing_verifier or hold is None or not original or not identifiers.is_identifier(original,"turn")):
            raise Failure("handover.refused", kind="StandingSource")

        def apply(db):
            self._recover(db, account)
            before = _position(db, account)["revision"]
            now = clock.now()
            _adjust(db, account, now)
            balance = _balance(db, account)
            if balance["suspended"]:
                raise Failure("access.suspended")
            source_unit=original
            if standing_proof:
                from nm.front_door.closure import denied
                if denied(db,account):
                    raise Failure("access.not_yours")
                context=self._standing_verifier(account=account,turn=unit,hold=hold).get("context")
                if not context or (context["source"],context["proof"])!=(original,standing_proof):
                    raise Failure("access.not_yours",kind="StandingSource")
                source=db.execute("SELECT account,state FROM allowance_work WHERE unit=?",(original,)).fetchone()
                if source and source["account"]!=account:
                    raise Failure("access.not_yours")
                # DR-041 also covers genuine retained pre-metering work. P5
                # supplies its authenticated source; do not invent a debit.
                if source and source["state"]!="earned":
                    raise Failure("records.balance_differs",kind="StandingSourceUnsettled")
                if not source:
                    if not context["legacy"]:
                        raise Failure("records.balance_differs",kind="StandingSourceMissing")
                    source_unit=None
            existing = db.execute("SELECT * FROM allowance_work WHERE unit = ?", (unit,)).fetchone()
            if existing:
                if ((existing["account"],existing["original"],existing["class"]) != (account,source_unit,category)
                        or (standing_proof is not None and existing["rule"]!=rule)
                        or (standing_proof is None and existing["rule"].startswith("standing-v1/"))):
                    raise Failure("records.balance_differs")
                self._protect(db, account, before, f"month/{account}/{_month(now)}", now)
                return balance | {"unit": unit, "state": existing["state"], "earned": existing["earned"],
                                  "rule": existing["rule"], "cap": existing["cap"], "agreed": existing["agreed"]}
            if original and not standing_proof:
                source = db.execute("SELECT account, state FROM allowance_work WHERE unit = ?", (original,)).fetchone()
                if source is None or source["account"] != account or source["state"] != "earned":
                    raise Failure("access.not_yours")
            if balance["available"] < cap:
                raise Failure("access.allowance_used")
            db.execute("INSERT INTO allowance_work (unit, account, rule, class, original, cap, agreed, state, made) VALUES (?, ?, ?, ?, ?, ?, ?, 'held', ?)",
                       (unit, account, rule, category, source_unit, cap, earning, clock.written(now)))
            db.execute("UPDATE allowance SET revision = revision + 1 WHERE account = ?", (account,))
            self._protect(db, account, before, f"reserve/{unit}", now, unit=unit)
            return _balance(db, account) | {"unit": unit, "state": "held", "earned": 0,
                                            "rule": rule, "cap": cap, "agreed": earning}
        return self._database.write(apply)

    def finish(self, account: str, unit: str, *, outcome: str, amount: int, rule: str, evidence: str) -> dict[str, Any]:
        _amount(amount)
        if outcome not in ("earned", "cancelled", "uncertain") or not evidence:
            raise Failure("handover.refused", kind="WorkOutcome")

        def apply(db):
            self._recover(db, account)
            before = _position(db, account)["revision"]
            now = clock.now()
            _adjust(db, account, now)
            row = db.execute("SELECT * FROM allowance_work WHERE unit = ? AND account = ?", (unit, account)).fetchone()
            if row is None:
                raise Failure("access.not_yours")
            expected = row["agreed"] if outcome == "earned" else 0
            if amount != expected or rule != row["rule"]:
                raise Failure("records.balance_differs")
            if rule.startswith("standing-v1/") and outcome!="uncertain":
                position=self._standing_witness(account=account,turn=unit) if self._standing_witness else {}
                value=position.get("receipt" if outcome=="earned" else "cancelled")
                identity="checked earning" if outcome=="earned" else "cancelled earning"
                if not value or self._key.fingerprint(identity,account,unit,value)!=evidence:
                    raise Failure("records.balance_differs",kind="StandingReceipt")
            if row["state"] != "held":
                if (row["state"], row["earned"], row["evidence"]) != (outcome, amount, evidence):
                    raise Failure("records.balance_differs")
            elif outcome != "uncertain":
                db.execute("UPDATE allowance_work SET state = ?, earned = ?, evidence = ? WHERE unit = ?",
                           (outcome, amount, evidence, unit))
                db.execute("UPDATE allowance SET settled = settled - ?, revision = revision + 1 WHERE account = ?", (amount, account))
            position = f"finish/{unit}" if row["state"] == "held" and outcome != "uncertain" else f"month/{account}/{_month(now)}"
            self._protect(db, account, before, position, now, unit=unit)
            return _balance(db, account) | {"unit": unit, "state": row["state"] if outcome == "uncertain" else outcome,
                                           "earned": amount}
        return self._database.write(apply)
