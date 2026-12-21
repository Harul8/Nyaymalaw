"""Email sign-in, joining and recovery (part 2, sections 3.4, 3.7 and 5)."""
from __future__ import annotations

import re
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import timedelta
from typing import TYPE_CHECKING

from nm.front_door import passwords, security
from nm.front_door.accounts import note_password_owner, open_session, write_account
from nm.shared import clock
from nm.shared.database import Database
from nm.shared.failures import Failure
from nm.shared.locking import Key

if TYPE_CHECKING:
    from nm.shared.postgres import Postgres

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
    def __init__(self, db: Database | Postgres, key: Key, send: Callable[[Delivery], None] | None,
                 joining_open: Callable[..., bool], account_security: security.Security | None = None,
                 recover_allowance: Callable[[str], None] | None = None, admission_exclusion=nullcontext):
        self._db, self._key = db, key
        self._security = account_security
        self._recover_allowance = recover_allowance
        self.joining_open = joining_open
        self._admission_exclusion=admission_exclusion
        # The optional historical mail callback is never retained or invoked in v1.

    def _require_joining(self, db=None) -> None:
        if not self.joining_open(db):
            raise Failure("access.joining_full")

    @property
    def email_codes(self) -> bool:
        return False  # DR-032. A configured mail route cannot activate version 2.

    def register(self, value: str, password: str, repeated: str, network: str) -> None:
        """For the scripted pilot, create a private account with an unverified address."""
        self._require_joining()
        email, now = address_of(value), clock.now()
        address = self._mark(email)
        if password != repeated:
            raise Failure("access.password_weak", kind="Mismatch")
        passwords.check(password, email)

        def reserve(db):
            self._require_joining(db)
            self._reserve_password(db, "registration", address, self._network(network), now)
        self._db.write(reserve)
        kept = passwords.make(password)

        def create(db):
            # Check under the same writer lock as insertion. The advertised private sign-in
            # address can never take over an account or consume a reserved address. An account
            # another way in made with the same address is a separate account (S24): it is
            # neither refused nor joined, and its holder is told so before registering.
            if self._password(db, address) or db.execute("SELECT 1 FROM let_in WHERE email_fingerprint = ?", (address,)).fetchone():
                raise Failure("access.signin_failed", kind="RegistrationUnavailable")
            account = self._join(db, email, address, kept, now)
            self._mark_way(db, account, _UNVERIFIED)
        with self._admission_exclusion():
            self._db.write(create)

    def request_code(self, purpose: str, value: str, network: str) -> Delivery | None:
        """Refuse an old caller without reading an identity or creating a code."""
        raise Failure("access.not_yours")

    def sign_in(self, value: str, password: str, device: str, network: str, browser: str) -> SignedIn:
        email = address_of(value)
        address, now = self._mark(email), clock.now()

        def reserve(db):
            row = self._password(db, address)
            attempt = self._reserve_password(db, "password", address, self._network(network), now)
            return row, attempt
        row, attempt = self._db.write(reserve)
        account = row["account"] if row else None
        saved = row["credential"] if row else None
        credential = self._key.unlock(saved, f"accounts/{account}/password") if saved else None
        if not passwords.matches(password, credential):
            raise Failure("access.signin_failed", kind="EmailOrPassword")
        if self._recover_allowance:
            self._recover_allowance(account)
        current_revision = self._security.authenticate(account) if self._security is not None else 0

        def authenticate(db):
            db.execute("DELETE FROM access_attempt WHERE id = ?", (attempt,))
            row = self._password(db, address)
            if row is None or row["credential"] != saved:
                raise Failure("access.signin_failed", kind="EmailOrPassword")
            if self._security and (self._security.held(db, account) or security.state(db, account)["revision"] != current_revision):
                raise Failure("access.signin_failed", kind="StaleAccount")
            self._refresh_legacy(db, row, password)
            secret = open_session(db, self._key, account, now)
            note_password_owner(db, self._key, account, secret, now)
            return SignedIn(secret)
        return self._db.write(authenticate)

    def check_password(self, account: str, password: str, network: str) -> None:
        """The owner's password, entered again before a console change (DR-044). It counts towards the same limits as a sign-in."""
        now = clock.now()

        def reserve(db):
            row = db.execute("SELECT * FROM password WHERE account = ?", (account,)).fetchone()
            if row is None:
                raise Failure("access.signin_failed", kind="EmailOrPassword")
            return row, self._reserve_password(db, "password", row["address"], self._network(network), now)
        row, attempt = self._db.write(reserve)
        if not passwords.matches(password, self._key.unlock(row["credential"], f"accounts/{account}/password")):
            raise Failure("access.signin_failed", kind="EmailOrPassword")
        self._db.write(lambda db: db.execute("DELETE FROM access_attempt WHERE id = ?", (attempt,)))

    def confirm(self, purpose: str, value: str, code: str, password: str = "", *, browser: str = "") -> SignedIn:
        """Version 1 cannot consume even a previously issued code."""
        raise Failure("access.not_yours")

    def _join(self, db, email: str, address: str, credential: str, now) -> str:
        # The day's allowance is one count across every way in, taken when an account becomes active (S24). A password account is
        # made registering, and counts only then. The per-address and per-network limits on attempts still apply.
        self._require_joining(db)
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

        def carry_over(db):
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
            # An existing account carried over is active, with nothing accepted or declared: it reads, and gives nothing new until then.
            account = self._add_password(db, email, address, clock.now(), credential, name, state="active")
            self._mark_way(db, account, _IMPORTED)
            return True
        return self._db.write(carry_over)

    def _add_password(self, db, email: str, address: str, now, credential: str, name: str = "", state: str = "registering") -> str:
        account = write_account(db, self._key, email, address, clock.written(now), state)
        db.execute("INSERT INTO password (address, account, credential, name) VALUES (?, ?, ?, ?)", (
            address, account, self._key.lock(credential, f"accounts/{account}/password"),
            self._key.lock(name, f"accounts/{account}/name") if name else None))
        return account

    def _refresh_legacy(self, db, row, password: str) -> None:
        account = row["account"]
        field = f"accounts/{account}/password"
        if passwords.old(self._key.unlock(row["credential"], field)):
            db.execute("UPDATE password SET credential = ? WHERE account = ?", (self._key.lock(passwords.make(password), field), account))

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

    def _reserve_password(self, db, lane: str, address: str, network: str, now) -> int:
        after = clock.written(now - PAUSE)
        db.execute("DELETE FROM access_attempt WHERE kind IN ('device', 'password', 'registration') AND at <= ?", (after,))
        theirs, nearby = db.execute(
            "SELECT count(CASE WHEN (kind != 'device' OR network = ?) AND address = ? THEN 1 END), "
            "count(CASE WHEN network = ? THEN 1 END) FROM access_attempt WHERE kind = ? AND at > ?",
            (network, address, network, lane, after)).fetchone()
        if theirs >= 5 or nearby >= 20:
            raise Failure("access.too_many_tries")
        return db.execute("INSERT INTO access_attempt (kind, address, network, at) VALUES (?, ?, ?, ?) RETURNING id",
                          (lane, address, network, clock.written(now))).fetchone()[0]
