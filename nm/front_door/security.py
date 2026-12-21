"""H56 sensitive account operations. Proof is scoped to the live session, action and revision."""
from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from nm import records
from nm.front_door import passwords
from nm.shared import clock, identifiers
from nm.shared.failures import Failure

TABLES = (
    """CREATE TABLE account_security (
        account TEXT PRIMARY KEY REFERENCES account, revision INTEGER NOT NULL, changed_sequence INTEGER NOT NULL,
        original_address TEXT NOT NULL, contact_confirmed INTEGER NOT NULL CHECK (contact_confirmed IN (0,1))) STRICT""",
    "CREATE TABLE security_sequence (singleton INTEGER PRIMARY KEY CHECK (singleton=1), sequence INTEGER NOT NULL) STRICT",
    """CREATE TABLE identity_address (
        identity TEXT PRIMARY KEY REFERENCES identity, address TEXT NOT NULL) STRICT""",
    """CREATE TABLE retired_identity (
        identity TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES account, changed_sequence INTEGER NOT NULL) STRICT""",
    """CREATE TABLE security_challenge (
        check_mark TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES account, session TEXT NOT NULL, operation TEXT NOT NULL,
        provider TEXT NOT NULL, stage TEXT NOT NULL, expected INTEGER NOT NULL, digest TEXT NOT NULL,
        payload BLOB NOT NULL, made TEXT NOT NULL) STRICT""",
    """CREATE TABLE security_receipt (
        operation TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES account, session TEXT NOT NULL, digest TEXT NOT NULL,
        result BLOB NOT NULL, made TEXT NOT NULL, used INTEGER NOT NULL CHECK(used IN (0,1))) STRICT""",
    """CREATE TABLE security_pending (
        account TEXT PRIMARY KEY REFERENCES account, operation TEXT NOT NULL UNIQUE, session TEXT NOT NULL,
        expected INTEGER NOT NULL, digest TEXT NOT NULL, payload BLOB NOT NULL) STRICT""",
)
UPGRADE = (
    *TABLES,
    "INSERT INTO security_sequence VALUES (1,0)",
    """INSERT INTO account_security
        SELECT a.id, 0, 0, a.email_fingerprint,
        CASE WHEN EXISTS (SELECT 1 FROM password p WHERE p.account=a.id) THEN 0
             WHEN EXISTS (SELECT 1 FROM identity i WHERE i.account=a.id AND i.confirmed=1) THEN 1 ELSE 0 END
        FROM account a""",
    """INSERT INTO identity_address
        SELECT i.fingerprint, a.email_fingerprint FROM identity i JOIN account a ON a.id=i.account WHERE i.confirmed=1""",
)
PROVIDERS = ("google", "microsoft")
ACTIONS = ("contact", "password", "add_password", "link", "remove", "revoke", "close_proof", "delete_proof")
PROOF_SECONDS = 600


def seed(db):
    db.execute("INSERT INTO security_sequence VALUES (1,0) ON CONFLICT DO NOTHING")


def new_account(db, account, address, confirmed=False):
    db.execute("INSERT INTO account_security VALUES (?,0,0,?,?)", (account, address, int(confirmed)))


def sequence(db):
    return db.execute("SELECT sequence FROM security_sequence WHERE singleton=1").fetchone()[0]


def state(db, account):
    row = db.execute("SELECT * FROM account_security WHERE account=?", (account,)).fetchone()
    if row is None:
        raise Failure("access.not_signed_in")
    return row


def advance(db, account):
    db.execute("UPDATE security_sequence SET sequence=sequence+1 WHERE singleton=1")
    serial = sequence(db)
    db.execute("UPDATE account_security SET revision=revision+1,changed_sequence=? WHERE account=?", (serial, account))
    return serial


def invalidate(db, account):
    """Advance a callback fence for a separately protected change (e.g. suspension, S26)."""
    db.execute("UPDATE security_sequence SET sequence=sequence+1 WHERE singleton=1")
    serial = sequence(db)
    db.execute("UPDATE account_security SET changed_sequence=? WHERE account=?", (serial, account))
    return serial


class Security:
    def __init__(self, accounts):
        self._accounts = accounts
        self._db, self._key = accounts._database, accounts._key
        self._positions = accounts.positions
        self._held = set()
        # Every active local position must be checked against the independently held latest witness before entry.
        with self._db.reading() as db:
            known = [(row["account"], row["revision"]) for row in db.execute("SELECT account,revision FROM account_security")]
        for account, revision in known:
            if not self._matches(account, revision):
                self._held.add(account)

    @staticmethod
    def scope(account):
        return f"account-security/{account}"

    def _matches(self, account, revision):
        if self._positions is None:
            matches = revision == 0
            if not matches:
                records.record_failure(Failure("store.busy", kind="ProtectionUnavailable"), part="front door", step="H56 overview", account=account)
            return matches
        try:
            position = self._positions.read(self.scope(account))
            matches = (position.sequence if position else 0) == revision
            if not matches:
                records.record_failure(Failure("store.busy", kind="PositionChanged"), part="front door", step="H56 overview", account=account)
            return matches
        except Failure as error:
            records.record_failure(error, part="front door", step="H56 overview", account=account)
            return False

    def held(self, db, account):
        return account in self._held or db.execute("SELECT 1 FROM security_pending WHERE account=?", (account,)).fetchone() is not None

    def authenticate(self, account):
        """A sign-in must compare the current local identity revision with the protected witness."""
        with self._db.reading() as db:
            revision = state(db, account)["revision"]
            pending = db.execute("SELECT 1 FROM security_pending WHERE account=?", (account,)).fetchone()
        if pending or not self._matches(account, revision):
            self._held.add(account)
            raise Failure("access.signin_failed")
        self._held.discard(account)
        return revision

    def _active(self, db, account, session):
        from nm.front_door.accounts import LONGEST_WITHOUT_USE, restricted, suspended
        from nm.front_door.closure import denied
        if denied(db, account):
            raise Failure("access.not_yours")
        user = db.execute("SELECT * FROM session WHERE secret_fingerprint=? AND account=?", (session, account)).fetchone()
        now = clock.now()
        if not user or clock.read(user["ends"]) <= now or clock.read(user["last_used"]) + LONGEST_WITHOUT_USE <= now:
            raise Failure("access.not_signed_in")
        if db.execute("SELECT state FROM profile WHERE account=?", (account,)).fetchone()[0] != "active":
            raise Failure("access.not_yours")
        if suspended(db, account) != restricted(db, session):
            raise Failure("access.not_signed_in")

    @staticmethod
    def _allows(db, account, action):
        from nm.front_door.accounts import suspended
        if suspended(db, account) and action not in ("contact", "close_proof"):
            raise Failure("access.suspended")

    def _display_id(self, session):
        return self._key.fingerprint("account device reference", session)

    def _method_id(self, mark):
        return self._key.fingerprint("account method reference", mark)

    def _methods(self, db, account):
        # An owner's password identity (DR-044) is no way in: it is the password, listed below.
        methods = [(row["fingerprint"], row["provider"]) for row in db.execute(
            "SELECT fingerprint,provider FROM identity WHERE account=? AND provider<>'password-owner' ORDER BY made,fingerprint", (account,))]
        if db.execute("SELECT 1 FROM password WHERE account=?", (account,)).fetchone():
            methods.append(("password", "password"))
        return methods

    def overview(self, account, secret):
        from nm.front_door.accounts import suspended
        session = self._accounts._mark(secret)
        with self._db.reading() as db:
            self._active(db, account, session)
            kept = state(db, account)
            row = db.execute("SELECT email FROM account WHERE id=?", (account,)).fetchone()
            if suspended(db, account):
                return {"email": self._key.unlock(bytes(row["email"]), f"accounts/{account}/email"),
                        "confirmed": bool(kept["contact_confirmed"]), "revision": kept["revision"],
                        "restricted": True, "proof_methods": sorted({kind for _, kind in self._methods(db, account)})}
            return {
                "email": self._key.unlock(bytes(row["email"]), f"accounts/{account}/email"),
                "confirmed": bool(kept["contact_confirmed"]),
                "revision": kept["revision"],
                "methods": [{"method": self._method_id(mark), "provider": provider} for mark, provider in self._methods(db, account)],
                "devices": [{"device": self._display_id(one["secret_fingerprint"]), "current": one["secret_fingerprint"] == session,
                             "began": one["began"], "last_used": one["last_used"], "provider": one["provider"] or "password"}
                            for one in db.execute(
                                "SELECT s.secret_fingerprint,s.began,s.last_used,s.ends,i.provider FROM session s "
                                "LEFT JOIN opened_by b ON b.session=s.secret_fingerprint LEFT JOIN identity i ON i.fingerprint=b.identity "
                                "WHERE s.account=? ORDER BY s.began", (account,))
                            if self._live(one)],
            }

    @staticmethod
    def _live(row):
        from nm.front_door.accounts import LONGEST_WITHOUT_USE
        now = clock.now()
        return clock.read(row["ends"]) > now and clock.read(row["last_used"]) + LONGEST_WITHOUT_USE > now

    def _fields(self, action, fields):
        from nm.front_door.email_access import address_of
        permitted = {
            "contact": {"email"}, "password": {"new_password", "password_again"}, "add_password": {"new_password", "password_again"},
            "link": {"provider"}, "remove": {"method"}, "revoke": {"device"}, "close_proof": set() if not fields else {"target", "challenge"}, "delete_proof": {"target", "challenge"},
        }[action]
        if not isinstance(fields, dict) or set(fields) != permitted or any(not isinstance(v, str) for v in fields.values()):
            raise Failure("handover.refused")
        try:
            for value in fields.values():
                value.encode("utf-8")
        except UnicodeError:
            raise Failure("handover.refused") from None
        if action in ("close_proof", "delete_proof") and fields:
            if not identifiers.is_identifier(fields["target"], "request") or len(fields["challenge"]) != 64 or any(c not in "0123456789abcdef" for c in fields["challenge"]):
                raise Failure("handover.refused")
        if action == "contact":
            return {"email": address_of(fields["email"])}
        if action in ("password", "add_password"):
            if fields["new_password"] != fields["password_again"]:
                raise Failure("access.password_weak")
        if action == "link" and fields["provider"] not in PROVIDERS:
            raise Failure("handover.refused")
        if action in ("remove", "revoke") and len(next(iter(fields.values()))) != 64:
            raise Failure("handover.refused")
        return fields

    def request(self, account, secret, *, operation, expected, action, fields, password="", proof_provider="", network="", available=()):
        """Complete a password-proved operation or return a one-use provider challenge. No network exchange inside a write."""
        if action not in ACTIONS or not identifiers.is_identifier(operation, "request") or type(expected) is not int:
            raise Failure("handover.refused")
        if action not in ("close_proof", "delete_proof") and self._positions is None:
            raise Failure("store.busy", kind="ProtectionUnavailable")
        if not isinstance(password, str) or len(password) > 256 or proof_provider not in ("", *PROVIDERS):
            raise Failure("handover.refused")
        try:
            password.encode("utf-8")
        except UnicodeError:
            raise Failure("handover.refused") from None
        fields = self._fields(action, fields)
        session = self._accounts._mark(secret)
        digest = self._key.fingerprint("account action", account, action, str(expected), json.dumps(fields, sort_keys=True))

        def inspect(db):
            self._active(db, account, session)
            self._allows(db, account, action)
            done = self._receipt(db, account, session, operation, digest)
            if done:
                return done, None, None, None
            if state(db, account)["revision"] != expected:
                raise Failure("handover.refused", kind="ProfileChanged")
            row = db.execute("SELECT credential,address FROM password WHERE account=?", (account,)).fetchone()
            email = db.execute("SELECT email FROM account WHERE id=?", (account,)).fetchone()[0]
            return None, row, email, self._methods(db, account)
        with self._db.reading() as db:
            done, credential, email, methods = inspect(db)
        if done:
            return done
        if action == "remove":
            target = next((mark for mark, _ in methods if self._method_id(mark) == fields["method"]), None)
            if target is None or not any(mark != target and provider in available for mark, provider in methods):
                raise Failure("access.not_yours", kind="LastMethod")
        if action == "link" and fields["provider"] in {provider for _, provider in methods}:
            raise Failure("handover.refused", kind="AlreadyLinked")
        prepared = dict(fields)
        if action in ("password", "add_password"):
            email = self._key.unlock(bytes(email), f"accounts/{account}/email")
            name = self._accounts.registration.standing(account)["name"]
            passwords.check(fields["new_password"], email, name)
            prepared = {"credential": passwords.make(fields["new_password"])}

        # A live user can revoke one of their own sessions. All sensitive identity changes require fresh proof.
        if action == "revoke":
            return self._protected_apply(account, session, operation, expected, digest, action, prepared, available)
        if credential:
            access = self._accounts.email_access()
            attempt = self._db.write(lambda db: access._reserve_password(db, "password", credential["address"], access._network(network), clock.now()))
            kept = self._key.unlock(bytes(credential["credential"]), f"accounts/{account}/password")
            if not passwords.matches(password, kept):
                raise Failure("access.signin_failed")

            def verified(db):
                self._active(db, account, session)
                if state(db, account)["revision"] != expected:
                    raise Failure("handover.refused", kind="ProfileChanged")
                current = db.execute("SELECT credential FROM password WHERE account=?", (account,)).fetchone()
                if not current or current[0] != credential["credential"]:
                    raise Failure("access.signin_failed")
                db.execute("DELETE FROM access_attempt WHERE id=?", (attempt,))
                if action == "link":
                    return self._challenge(db, account, session, operation, expected, digest, action, prepared, fields["provider"], "link")
                return None
            proof = self._db.write(verified)
            if proof:
                return proof
            return self._protected_apply(account, session, operation, expected, digest, action, prepared, available)
        if proof_provider not in {provider for _, provider in methods}:
            raise Failure("access.signin_failed")
        return self._db.write(lambda db: self._challenge(db, account, session, operation, expected, digest,
                                                       action, prepared, proof_provider, "reauth"))

    def _purpose(self, account, operation):
        return f"accounts/{account}/security/{operation}"

    def _receipt(self, db, account, session, operation, digest):
        done = db.execute("SELECT * FROM security_receipt WHERE operation=?", (operation,)).fetchone()
        if done:
            if (done["account"], done["session"], done["digest"]) != (account, session, digest):
                raise Failure("handover.refused", kind="RequestConflict")
            return json.loads(self._key.unlock(bytes(done["result"]), self._purpose(account, operation)))
        return None

    def _challenge(self, db, account, session, operation, expected, digest, action, fields, provider, stage):
        self._active(db, account, session)
        if state(db, account)["revision"] != expected:
            raise Failure("handover.refused", kind="ProfileChanged")
        check = self._accounts._new_check(sequence(db), "account")
        purpose = self._purpose(account, operation)
        locked = self._key.lock(json.dumps({"action": action, "fields": fields}), purpose)
        db.execute("DELETE FROM security_challenge WHERE made<?", (clock.written(clock.now() - timedelta(seconds=PROOF_SECONDS)),))
        db.execute("INSERT INTO security_challenge VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (self._key.fingerprint("security check", check), account, session, operation, provider, stage,
                    expected, digest, locked, clock.written(clock.now())))
        return {"provider": provider, "check": check}

    def _pending(self, db, secret, provider, check):
        row = db.execute("SELECT * FROM security_challenge WHERE check_mark=?",
                         (self._key.fingerprint("security check", check),)).fetchone()
        if not row or not secret or row["session"] != self._accounts._mark(secret) or row["provider"] != provider:
            raise Failure("access.signin_failed")
        self._active(db, row["account"], row["session"])
        if self.held(db, row["account"]) or state(db, row["account"])["revision"] != row["expected"]:
            raise Failure("access.signin_failed")
        if clock.read(row["made"]) + timedelta(seconds=PROOF_SECONDS) < clock.now():
            raise Failure("access.signin_failed")
        return row

    def claim(self, secret, provider, check):
        def claim(db):
            self._pending(db, secret, provider, check)
            self._accounts._use_check(db, check, clock.now(), "account")
        self._db.write(claim)

    def finish(self, secret, provider, check, person, available):
        def finish(db):
            row = self._pending(db, secret, provider, check)
            account, session, operation, expected, digest = (row[key] for key in ("account", "session", "operation", "expected", "digest"))
            if not db.execute("SELECT 1 FROM sign_in_check WHERE fingerprint=?", (self._key.fingerprint("sign-in check used", check),)).fetchone():
                raise Failure("access.signin_failed")
            payload = json.loads(self._key.unlock(bytes(row["payload"]), self._purpose(account, operation)))
            action, fields = payload["action"], payload["fields"]
            mark = self._key.fingerprint("identity", person["issuer"], person["number"])
            identity = db.execute("SELECT account,provider FROM identity WHERE fingerprint=?", (mark,)).fetchone()
            if row["stage"] == "reauth":
                if identity is None or identity["account"] != account or identity["provider"] != provider:
                    raise Failure("access.signin_failed")
                # A second independently confirmed provider is required for linking.
                if action == "link":
                    db.execute("DELETE FROM security_challenge WHERE check_mark=?", (row["check_mark"],))
                    return self._challenge(db, account, session, operation, expected, digest, action, fields, fields["provider"], "link")
            else:
                # Never merge an existing identity or fall back by address or an unused legacy mapping.
                legacy = self._key.fingerprint("way in", provider, person["number"])
                if identity or db.execute("SELECT 1 FROM way_in WHERE number_fingerprint=?", (legacy,)).fetchone():
                    raise Failure("access.signin_failed")
                fields = {"identity": mark, "provider": provider, "issuer": person["issuer"], "confirmed": person["confirmed"],
                          "email": person["email"]}
            db.execute("DELETE FROM security_challenge WHERE check_mark=?", (row["check_mark"],))
            return (account, session, operation, expected, digest, action, fields)
        proof = self._db.write(finish)
        if isinstance(proof, dict):
            return proof
        return self._protected_apply(*proof, available)

    def _protected_apply(self, account, session, operation, expected, digest, action, fields, available):
        if action in ("close_proof", "delete_proof"):
            return self._db.write(lambda db: self._apply(db, account, session, operation, expected, digest, action, fields, available))
        if self._positions is None:
            raise Failure("store.busy", kind="ProtectionUnavailable")
        protected_operation = f"security/{operation}"
        payload = {"action": action, "expected": expected, "fields": fields, "digest": digest,
                   "at": clock.written(clock.now())}

        def stage(db):
            done = self._validate(db, account, session, operation, expected, digest, action, fields, available)
            if done:
                return done
            if self.held(db, account):
                raise Failure("store.busy", kind="ProtectionPending")
            payload["changed_sequence"] = state(db, account)["changed_sequence"]
            db.execute("INSERT INTO security_pending VALUES (?,?,?,?,?,?)",
                       (account, operation, session, expected, digest, self._key.lock(json.dumps(payload), self._purpose(account, operation))))
            return None
        done = self._db.write(stage)
        if done:
            return done
        # The local pending row denies ordinary access. No transaction spans the independent position write.
        try:
            self._positions.commit(self.scope(account), expected, protected_operation, payload)
        except Failure as error:
            records.record_failure(error, part="front door", step="H56 request", account=account)
            # An uncertain acknowledgement is compared against the original operation before deciding.
            recovered = self._positions.replay(protected_operation)
            if recovered is None or recovered.payload != payload or recovered.sequence != expected + 1:
                head = self._positions.read(self.scope(account))
                if recovered is None and (head.sequence if head else 0) == expected:
                    self._db.write(lambda db: db.execute("DELETE FROM security_pending WHERE account=? AND operation=?", (account, operation)))
                raise

        return self._finish_protected(account, operation, payload, available)

    def _finish_protected(self, account, operation, payload, available):
        def apply(db):
            pending = db.execute("SELECT * FROM security_pending WHERE account=?", (account,)).fetchone()
            if pending is None or pending["operation"] != operation:
                raise Failure("store.busy", kind="ProtectionPending")
            saved = json.loads(self._key.unlock(bytes(pending["payload"]), self._purpose(account, operation)))
            if saved != payload or state(db, account)["changed_sequence"] != payload["changed_sequence"]:
                raise Failure("store.busy", kind="ProtectionPending")
            result = self._apply(db, account, pending["session"], operation, pending["expected"], pending["digest"],
                                 payload["action"], payload["fields"], available, accepted=True, at=payload["at"])
            db.execute("DELETE FROM security_pending WHERE account=? AND operation=?", (account, operation))
            return result
        result = self._db.write(apply)
        self._held.discard(account)
        return result

    def reconcile_pending(self, available):
        """Recover a locally staged proof on restart only against the exact independent receipt."""
        if self._positions is None:
            return
        with self._db.reading() as db:
            pending = db.execute("SELECT * FROM security_pending").fetchall()
        for row in pending:
            account, operation = row["account"], row["operation"]
            try:
                receipt = self._positions.replay(f"security/{operation}")
                head = self._positions.read(self.scope(account))
                if receipt is None and (head.sequence if head else 0) == row["expected"]:
                    self._db.write(lambda db: db.execute("DELETE FROM security_pending WHERE account=? AND operation=?", (account, operation)))
                    self._held.discard(account)
                elif receipt and receipt == head and receipt.sequence == row["expected"] + 1:
                    self._finish_protected(account, operation, receipt.payload, available)
                else:
                    self._held.add(account)
                    records.record_failure(Failure("store.busy", kind="ProtectionPending"), part="front door", step="H56 overview", account=account)
            except Failure as error:
                # Uncertain proof or a conflicting authority stays held for reconciliation.
                self._held.add(account)
                records.record_failure(error, part="front door", step="H56 overview", account=account)

    def _validate(self, db, account, session, operation, expected, digest, action, fields, available, *, accepted=False):
        if not accepted:
            self._active(db, account, session)
        self._allows(db, account, action)
        done = self._receipt(db, account, session, operation, digest)
        if done:
            return done
        if state(db, account)["revision"] != expected:
            raise Failure("handover.refused", kind="ProfileChanged")
        if action == "contact":
            self._contact_address(db, account, fields["email"])
        elif action in ("password", "add_password"):
            self._password_state(db, account, action)
        elif action == "link":
            if any(provider == fields["provider"] for _, provider in self._methods(db, account)) or db.execute(
                    "SELECT 1 FROM identity WHERE fingerprint=?", (fields["identity"],)).fetchone():
                raise Failure("handover.refused", kind="AlreadyLinked")
        elif action == "remove":
            self._remove_target(db, account, fields["method"], available)
        elif action == "revoke":
            self._device_target(db, account, fields["device"])
        return None

    def _apply(self, db, account, session, operation, expected, digest, action, fields, available, *, accepted=False, at=None):
        done = self._validate(db, account, session, operation, expected, digest, action, fields, available, accepted=accepted)
        if done:
            return done
        now = at or clock.written(clock.now())
        if action == "revoke":
            target = self._device_target(db, account, fields["device"])
            advance(db, account)
            self._revoke(db, target)
        elif action in ("close_proof", "delete_proof"):
            # S18 consumes this target-specific, expiring receipt in its actual closure protocol.
            return self._save(db, account, session, operation, digest, {"closed": False, "proof": operation, "expected": expected,
                              "expires": clock.written(clock.now() + timedelta(seconds=PROOF_SECONDS)),
                              "binding": fields, "proof_kind": action, "generation": state(db, account)["changed_sequence"]})
        else:
            serial = advance(db, account)
            keep = session
            if action == "contact":
                self._contact(db, account, fields["email"])
            elif action in ("password", "add_password"):
                self._password(db, account, fields["credential"], action, now)
            elif action == "link":
                if any(provider == fields["provider"] for _, provider in self._methods(db, account)):
                    raise Failure("handover.refused", kind="AlreadyLinked")
                db.execute("INSERT INTO identity VALUES (?,?,?,?,?,?)",
                           (fields["identity"], account, fields["provider"], fields["issuer"], int(fields["confirmed"]), now))
                if fields["confirmed"]:
                    db.execute("INSERT INTO identity_address VALUES (?,?)", (fields["identity"], self._accounts._address(fields["email"])))
                db.execute("DELETE FROM retired_identity WHERE identity=?", (fields["identity"],))
            elif action == "remove":
                keep = self._remove(db, account, session, fields["method"], serial, available)
            for row in db.execute("SELECT secret_fingerprint FROM session WHERE account=?", (account,)).fetchall():
                if row[0] != keep:
                    self._revoke(db, row[0])
        return self._save(db, account, session, operation, digest, {"saved": True})

    def _save(self, db, account, session, operation, digest, result):
        locked = self._key.lock(json.dumps(result), self._purpose(account, operation))
        db.execute("INSERT INTO security_receipt VALUES (?,?,?,?,?,?,0)",
                   (operation, account, session, digest, locked, clock.written(clock.now())))
        return result

    def consume_close_proof(self, db, account, secret, operation, expected, *, binding=None, kind="close_proof"):
        """Called in S18's terminal freeze transaction, never from an ordinary browser request."""
        session = self._accounts._mark(secret)
        self._active(db, account, session)
        row = db.execute("SELECT * FROM security_receipt WHERE operation=? AND account=? AND session=?",
                         (operation, account, session)).fetchone()
        if row is None or row["used"] or state(db, account)["revision"] != expected:
            raise Failure("access.signin_failed")
        result = json.loads(self._key.unlock(bytes(row["result"]), self._purpose(account, operation)))
        if (result.get("proof") != operation or result.get("expected") != expected or clock.read(result["expires"]) <= clock.now()
                or result.get("binding", {}) != (binding or {}) or result.get("proof_kind", "close_proof") != kind
                or result.get("generation", state(db, account)["changed_sequence"]) != state(db, account)["changed_sequence"]):
            raise Failure("access.signin_failed")
        db.execute("UPDATE security_receipt SET used=1 WHERE operation=?", (operation,))

    def _contact(self, db, account, email):
        address = self._contact_address(db, account, email)
        db.execute("UPDATE account SET email=?,email_fingerprint=? WHERE id=?",
                   (self._key.lock(email, f"accounts/{account}/email"), address, account))
        db.execute("UPDATE password SET address=? WHERE account=?", (address, account))
        db.execute("UPDATE account_security SET contact_confirmed=0 WHERE account=?", (account,))

    def _contact_address(self, db, account, email):
        address = self._accounts._address(email)
        collision = db.execute("SELECT 1 FROM account WHERE email_fingerprint=? AND id<>?", (address, account)).fetchone()
        password_collision = db.execute("SELECT 1 FROM password WHERE address=? AND account<>?", (address, account)).fetchone()
        provider_collision = db.execute("SELECT 1 FROM identity_address a JOIN identity i ON a.identity=i.fingerprint "
                                        "WHERE a.address=? AND i.account<>?", (address, account)).fetchone()
        reserved = db.execute("SELECT 1 FROM let_in WHERE email_fingerprint=?", (address,)).fetchone()
        own_address = db.execute("SELECT email_fingerprint FROM account WHERE id=?", (account,)).fetchone()[0]
        if collision or password_collision or provider_collision or (reserved and address != own_address):
            raise Failure("access.signin_failed")
        return address

    def _password(self, db, account, credential, action, now):
        field = self._key.lock(credential, f"accounts/{account}/password")
        exists, address = self._password_state(db, account, action)
        if exists:
            db.execute("UPDATE password SET credential=?,changed=?,change_notice=1 WHERE account=?", (field, now, account))
        else:
            db.execute("INSERT INTO password(address,account,credential,changed) VALUES (?,?,?,?)", (address, account, field, now))

    def _password_state(self, db, account, action):
        exists = db.execute("SELECT 1 FROM password WHERE account=?", (account,)).fetchone()
        if bool(exists) != (action == "password"):
            raise Failure("handover.refused")
        address = db.execute("SELECT email_fingerprint FROM account WHERE id=?", (account,)).fetchone()[0]
        if not exists and db.execute("SELECT 1 FROM password WHERE address=?", (address,)).fetchone():
            raise Failure("access.signin_failed")
        return exists, address

    def _remove(self, db, account, session, method, serial, available):
        target = self._remove_target(db, account, method, available)
        opened = db.execute("SELECT identity FROM opened_by WHERE session=?", (session,)).fetchone()
        # A password owner's session is opened by an identity that is no provider's (DR-044): it was opened with the password.
        opened = opened[0] if opened and db.execute("SELECT 1 FROM identity WHERE fingerprint=? AND provider<>'password-owner'",
                                                     (opened[0],)).fetchone() else "password"
        if target == "password":
            db.execute("DELETE FROM password WHERE account=?", (account,))
        else:
            db.execute("DELETE FROM identity_address WHERE identity=?", (target,))
            db.execute("INSERT INTO retired_identity VALUES (?,?,?) ON CONFLICT(identity) DO UPDATE SET "
                       "account=excluded.account,changed_sequence=excluded.changed_sequence", (target, account, serial))
            db.execute("DELETE FROM identity WHERE fingerprint=?", (target,))
        return session if opened != target else None

    def _remove_target(self, db, account, method, available):
        methods = self._methods(db, account)
        target = next((mark for mark, _ in methods if self._method_id(mark) == method), None)
        if target is None or not any(mark != target and provider in available for mark, provider in methods):
            raise Failure("access.not_yours", kind="LastMethod")
        if target != "password" and db.execute("SELECT 1 FROM owner WHERE identity=?", (target,)).fetchone():
            raise Failure("access.not_yours")
        return target

    def _device_target(self, db, account, device):
        target = next((row[0] for row in db.execute("SELECT secret_fingerprint FROM session WHERE account=?", (account,))
                       if self._display_id(row[0]) == device), None)
        if target is None:
            raise Failure("access.not_yours")
        return target

    @staticmethod
    def invalidate_all(db, account):
        """Final local step of a separately protected suspension or lift (S26)."""
        serial = invalidate(db, account)
        for row in db.execute("SELECT secret_fingerprint FROM session WHERE account=?", (account,)).fetchall():
            Security._revoke(db, row[0])
        db.execute("DELETE FROM security_challenge WHERE account=?", (account,))
        return serial

    @staticmethod
    def _revoke(db, target):
        db.execute("DELETE FROM restricted_session WHERE session=?", (target,))
        db.execute("DELETE FROM opened_by WHERE session=?", (target,))
        db.execute("DELETE FROM security_challenge WHERE session=?", (target,))
        db.execute("DELETE FROM session WHERE secret_fingerprint=?", (target,))
