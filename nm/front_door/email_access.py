"""Email sign-in, joining and recovery (part 2, sections 3.4, 3.7 and 5)."""
from __future__ import annotations

import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta

from nm.front_door import passwords
from nm.front_door.accounts import new_secret, open_session, write_account
from nm.shared import clock
from nm.shared.database import Database
from nm.shared.failures import Failure
from nm.shared.locking import Key

CODE_LIFE = timedelta(minutes=15)
DEVICE_LIFE = timedelta(days=30)
PAUSE = timedelta(minutes=15)
_UNVERIFIED = "unverified_email"
_IMPORTED = "imported_password"
_EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


@dataclass(frozen=True)
class Delivery:
    address: str = field(repr=False)
    purpose: str
    code: str = field(default="", repr=False)
    ways: tuple[str, ...] = ()


@dataclass(frozen=True)
class SignedIn:
    session: str = field(repr=False)
    device: str = field(default="", repr=False)
    changed: str | None = None


def address_of(value: str) -> str:
    email = value.strip().casefold()
    if len(email) > 254 or not _EMAIL.fullmatch(email) or len(email.partition("@")[0]) > 64:
        raise Failure("handover.refused", kind="Email")
    return email


class EmailAccess:
    def __init__(self, db: Database, key: Key, send: Callable[[Delivery], None] | None,
                 joining_open: Callable[[], bool]):
        self._db, self._key, self.send = db, key, send
        self.joining_open = joining_open

    def _require_joining(self) -> None:
        if not self.joining_open():
            raise Failure("access.joining_full")

    @property
    def email_codes(self) -> bool:
        return self.send is not None

    def register(self, value: str, password: str, repeated: str, network: str) -> None:
        """For the scripted pilot, create a private account with an unverified address."""
        if self.email_codes:
            raise Failure("access.not_yours")
        self._require_joining()
        email, now = address_of(value), clock.now()
        address = self._mark(email)
        if password != repeated:
            raise Failure("access.password_weak", kind="Mismatch")
        passwords.check(password, email)
        with self._db.writing() as db:
            self._require_joining()
            self._reserve_password(db, "registration", address, self._network(network), now)
        kept = passwords.make(password)
        with self._db.writing() as db:
            # Check under the same writer lock as insertion. The advertised private sign-in
            # address can never take over an account or consume a reserved address.
            if self._has_account(db, address) or db.execute("SELECT 1 FROM let_in WHERE email_fingerprint = ?", (address,)).fetchone():
                raise Failure("access.signin_failed", kind="RegistrationUnavailable")
            account = self._join(db, email, address, kept, now)
            self._mark_way(db, account, _UNVERIFIED)

    def request_code(self, purpose: str, value: str, network: str) -> Delivery | None:
        if not self.email_codes:
            raise Failure("access.not_yours")
        email = address_of(value)
        address = self._mark(email)
        with self._db.writing() as db:
            if purpose == "join":
                self._require_joining()
            exists = self._has_account(db, address)
            row = self._password(db, address) if purpose == "reset" else None
            resettable = purpose == "reset" and exists and (row is None or not self._unverified(db, row["account"]))
            self._reserve_code(db, purpose, address, network, mailing=purpose != "reset" or resettable)
            if purpose == "reset" and not resettable:
                return None
            ways = self._ways(db, address)
            if (purpose == "join" and exists) or (purpose == "reset" and exists and "email" not in ways):
                return Delivery(email, "existing", ways=ways)
            return self._new_code(db, email, address, purpose)

    def sign_in(self, value: str, password: str, device: str, network: str, browser: str) -> SignedIn | Delivery:
        email = address_of(value)
        address, now = self._mark(email), clock.now()
        with self._db.writing() as db:
            row = self._password(db, address)
            known = self.email_codes and row and self._known(db, row["account"], device, now)
            scope = self._key.fingerprint("known device attempt", device) if known else self._network(network)
            lane = "device" if known else "password"
            attempt = self._reserve_password(db, lane, address, scope, now)
        account = row["account"] if row else None
        saved = row["credential"] if row else None
        credential = self._key.unlock(saved, f"accounts/{account}/password") if saved else None
        if not passwords.matches(password, credential):
            raise Failure("access.signin_failed", kind="EmailOrPassword")
        with self._db.writing() as db:
            db.execute("DELETE FROM access_attempt WHERE rowid = ?", (attempt,))
            row = self._password(db, address)
            if row is None or row["credential"] != saved:
                raise Failure("access.signin_failed", kind="EmailOrPassword")
            self._refresh_legacy(db, row, password)
            if not self.email_codes:
                # A password-only session must not seed a trusted device for the later mail-backed mode.
                return SignedIn(open_session(db, self._key, account, now))
            if self._known(db, account, device, now):
                return self._signed_in(db, account, now, device=device, password=row)
            self._reserve_code(db, "device", address, network)
            return self._new_code(db, email, address, "device", browser)

    def confirm(self, purpose: str, value: str, code: str, password: str = "", *, browser: str = "") -> SignedIn | Delivery:
        if not self.email_codes:
            raise Failure("access.not_yours")
        email = address_of(value)
        address, now = self._mark(email), clock.now()
        with self._db.writing() as db:
            if purpose == "join":
                self._require_joining()
            if self._code_matches(db, address, purpose, code, now, browser if purpose == "device" else ""):
                done = self._finish(db, purpose, email, address, password, now)
                db.execute("DELETE FROM email_code WHERE address = ? AND purpose = ?", (address, purpose))
                return done
        # A wrong try must survive the refusal.
        raise Failure("access.code_refused")

    def _finish(self, db, purpose: str, email: str, address: str, password: str, now) -> SignedIn | Delivery:
        row = self._password(db, address)
        if purpose == "device" and row:
            return self._signed_in(db, row["account"], now, password=row)
        if purpose == "reset" and row and not self._unverified(db, row["account"]):
            account = row["account"]
            name = self._key.unlock(row["name"], f"accounts/{account}/name") if row["name"] else ""
            passwords.check(password, email, name)
            kept = self._key.lock(passwords.make(password), f"accounts/{account}/password")
            db.execute("UPDATE password SET credential = ?, changed = ?, change_notice = 1 WHERE account = ?", (kept, clock.written(now), account))
            db.execute("DELETE FROM session WHERE account = ?", (account,))
            db.execute("DELETE FROM device WHERE account = ?", (account,))
            db.execute("DELETE FROM email_code WHERE address = ?", (address,))
            return Delivery(email, "changed")
        if purpose != "join" or self._has_account(db, address):
            raise Failure("access.code_refused")
        passwords.check(password, email)
        account = self._join(db, email, address, passwords.make(password), now)
        return self._signed_in(db, account, now)

    def _join(self, db, email: str, address: str, credential: str, now) -> str:
        self._require_joining()
        count = db.execute("SELECT count(*) FROM email_join WHERE made >= ?", (now.date().isoformat(),)).fetchone()[0]
        if count >= 20:
            raise Failure("access.joining_full")
        account = self._add_password(db, email, address, now, credential)
        db.execute("INSERT INTO email_join VALUES (?, ?)", (account, clock.written(now)))
        return account

    def owner_imported(self) -> bool:
        with self._db.reading() as db:
            return self._owner_imported(db)

    def import_legacy(self, email: str, credential: str, name: str = "") -> bool:
        """Carry one credential in offline. An existing account is never linked or overwritten."""
        email = address_of(email)
        address = self._mark(email)
        with self._db.writing() as db:
            if self._owner_imported(db):
                return False
            row = self._password(db, address)
            if row is not None:
                account = row["account"]
                # Recognize an earlier import of the identical hash without accepting a public signup.
                if not self._unverified(db, account) and self._key.unlock(row["credential"], f"accounts/{account}/password") == credential:
                    self._mark_way(db, account, _IMPORTED)
                    return False
            if self._has_account(db, address):
                raise Failure("access.signin_failed", kind="ImportConflict")
            account = self._add_password(db, email, address, clock.now(), credential, name)
            self._mark_way(db, account, _IMPORTED)
            return True

    def _add_password(self, db, email: str, address: str, now, credential: str, name: str = "") -> str:
        account = write_account(db, self._key, email, address, clock.written(now))
        db.execute("INSERT INTO password (address, account, credential, name) VALUES (?, ?, ?, ?)", (
            address, account, self._key.lock(credential, f"accounts/{account}/password"),
            self._key.lock(name, f"accounts/{account}/name") if name else None))
        return account

    def _refresh_legacy(self, db, row, password: str) -> None:
        account = row["account"]
        field = f"accounts/{account}/password"
        if passwords.old(self._key.unlock(row["credential"], field)):
            db.execute("UPDATE password SET credential = ? WHERE account = ?", (self._key.lock(passwords.make(password), field), account))

    def _signed_in(self, db, account: str, now, *, device: str = "", password=None) -> SignedIn:
        device = device or new_secret()
        changed = None
        if password is not None and password["change_notice"]:
            changed = password["changed"]
            db.execute("UPDATE password SET change_notice = 0 WHERE account = ?", (account,))
        db.execute("INSERT INTO device VALUES (?, ?, ?) ON CONFLICT(fingerprint) DO UPDATE SET used = excluded.used",
                   (self._key.fingerprint("device", device), account, clock.written(now)))
        return SignedIn(open_session(db, self._key, account, now), device, changed)

    def _known(self, db, account: str, device: str, now) -> bool:
        return bool(device and db.execute("SELECT 1 FROM device WHERE fingerprint = ? AND account = ? AND used > ?",
                                         (self._key.fingerprint("device", device), account, clock.written(now - DEVICE_LIFE))).fetchone())

    def _ways(self, db, address: str) -> tuple[str, ...]:
        rows = db.execute("SELECT DISTINCT provider FROM way_in JOIN account ON account.id = way_in.account "
                          "WHERE email_fingerprint = ? ORDER BY provider", (address,))
        ways = tuple(row["provider"] for row in rows if row["provider"] in {"google", "microsoft"})
        return ("email", *ways) if self._password(db, address) else ways

    def _password(self, db, address: str):
        return db.execute("SELECT * FROM password WHERE address = ?", (address,)).fetchone()

    def _has_account(self, db, address: str) -> bool:
        return db.execute("SELECT 1 FROM account WHERE email_fingerprint = ?", (address,)).fetchone() is not None

    def _unverified(self, db, account: str) -> bool:
        number = self._key.fingerprint("way in", _UNVERIFIED, account)
        return db.execute("SELECT 1 FROM way_in WHERE number_fingerprint = ?", (number,)).fetchone() is not None

    def _owner_imported(self, db) -> bool:
        return db.execute("SELECT 1 FROM way_in WHERE provider = ?", (_IMPORTED,)).fetchone() is not None

    def _mark_way(self, db, account: str, provider: str) -> None:
        number = self._key.fingerprint("way in", provider, account)
        db.execute("INSERT INTO way_in VALUES (?, ?, ?)", (number, account, provider))

    def _mark(self, email: str) -> str:
        return self._key.fingerprint("email", email)

    def _network(self, network: str) -> str:
        return self._key.fingerprint("email access network", network)

    def _new_code(self, db, email: str, address: str, purpose: str, browser: str = "") -> Delivery:
        code = f"{secrets.randbelow(1_000_000):06d}"
        mark = self._key.fingerprint("email code", address, purpose, browser, code)
        db.execute("INSERT OR REPLACE INTO email_code VALUES (?, ?, ?, ?, 0)", (address, purpose, mark, clock.written(clock.now())))
        return Delivery(email, purpose, code)

    def _code_matches(self, db, address: str, purpose: str, code: str, now, browser: str) -> bool:
        row = db.execute("SELECT * FROM email_code WHERE address = ? AND purpose = ?", (address, purpose)).fetchone()
        if row is None or row["attempts"] >= 5 or clock.read(row["issued"]) + CODE_LIFE <= now:
            return False
        mark = self._key.fingerprint("email code", address, purpose, browser, code)
        matched = re.fullmatch(r"[0-9]{6}", code) and secrets.compare_digest(mark, row["fingerprint"])
        if not matched:
            db.execute("UPDATE email_code SET attempts = attempts + 1 WHERE address = ? AND purpose = ?", (address, purpose))
        return bool(matched)

    def _reserve_code(self, db, purpose: str, address: str, network: str, *, mailing: bool = True) -> None:
        now, network = clock.now(), self._network(network)
        day = now.date().isoformat()
        recent = clock.written(now - timedelta(minutes=1))
        db.execute("DELETE FROM access_attempt WHERE at < ?", (clock.written(now - timedelta(days=1)),))
        db.execute("DELETE FROM email_code WHERE issued < ?", (clock.written(now - timedelta(days=1)),))
        their_day, their_minute, nearby = db.execute(
            "SELECT count(CASE WHEN address = ? AND at >= ? THEN 1 END), count(CASE WHEN address = ? AND at > ? THEN 1 END), "
            "count(CASE WHEN network = ? AND at >= ? THEN 1 END) FROM access_attempt WHERE kind = 'code' AND at >= ?",
            (address, day, address, recent, network, day, min(day, recent))).fetchone()
        joining, total = db.execute(
            "SELECT count(CASE WHEN kind = 'mail:join' THEN 1 END), count(*) FROM access_attempt WHERE kind LIKE 'mail:%' AND at >= ?",
            (day,)).fetchone()
        if their_minute or their_day >= 5 or nearby >= 20 or total >= 200 or (purpose == "join" and joining >= 100):
            raise Failure("access.codes_limit")
        rows = [("code", address, network, clock.written(now))]
        if mailing:
            rows.append((f"mail:{purpose}", "", "", clock.written(now)))
        db.executemany("INSERT INTO access_attempt (kind, address, network, at) VALUES (?, ?, ?, ?)", rows)

    def _reserve_password(self, db, lane: str, address: str, network: str, now) -> int:
        after = clock.written(now - PAUSE)
        db.execute("DELETE FROM access_attempt WHERE kind IN ('device', 'password', 'registration') AND at <= ?", (after,))
        theirs, nearby = db.execute(
            "SELECT count(CASE WHEN (kind != 'device' OR network = ?) AND address = ? THEN 1 END), "
            "count(CASE WHEN network = ? THEN 1 END) FROM access_attempt WHERE kind = ? AND at > ?",
            (network, address, network, lane, after)).fetchone()
        if theirs >= 5 or nearby >= 20:
            raise Failure("access.too_many_tries")
        return db.execute("INSERT INTO access_attempt (kind, address, network, at) VALUES (?, ?, ?, ?)",
                          (lane, address, network, clock.written(now))).lastrowid
