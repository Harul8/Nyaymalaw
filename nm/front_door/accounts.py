"""The accounts file (docs/03_design/data.md, section 5.2): who has an account, and who is signed in. Only the front door writes these. The
rest of its tables come with the slices that need them.
"""
from __future__ import annotations

import secrets
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from nm import web_page
from nm.shared import clock, identifiers
from nm.shared.database import Database, Shape
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.stamps import Stamp

if TYPE_CHECKING:
    from collections.abc import Callable

    from nm.front_door.email_access import Delivery, EmailAccess
    from nm.shared.postgres import Postgres, Target

NAME = "accounts.db"

FIRST_SHAPE = Shape("accounts", 1, """
CREATE TABLE account (
  id TEXT NOT NULL PRIMARY KEY, email BLOB NOT NULL, email_fingerprint TEXT NOT NULL, made TEXT NOT NULL, last_signed_in TEXT NOT NULL,
  stamp TEXT NOT NULL) STRICT;
CREATE TABLE way_in (
  number_fingerprint TEXT NOT NULL PRIMARY KEY, account TEXT NOT NULL REFERENCES account, provider TEXT NOT NULL) STRICT;
CREATE TABLE session (
  secret_fingerprint TEXT NOT NULL PRIMARY KEY, account TEXT NOT NULL REFERENCES account, began TEXT NOT NULL,
  last_used TEXT NOT NULL, ends TEXT NOT NULL) STRICT;
CREATE INDEX session_of ON session (account);
CREATE TABLE let_in (email_fingerprint TEXT NOT NULL PRIMARY KEY, made TEXT NOT NULL) STRICT;
""")

_EMAIL_TABLES = (
    """CREATE TABLE password (
       address TEXT PRIMARY KEY, account TEXT NOT NULL UNIQUE REFERENCES account, credential BLOB NOT NULL,
       changed TEXT, name BLOB, change_notice INTEGER NOT NULL DEFAULT 0 CHECK (change_notice IN (0, 1))) STRICT""",
    """CREATE TABLE device (
       fingerprint TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES account, used TEXT NOT NULL) STRICT""",
    "CREATE INDEX device_of ON device (account)",
    """CREATE TABLE email_code (
       address TEXT NOT NULL, purpose TEXT NOT NULL, fingerprint TEXT NOT NULL, issued TEXT NOT NULL,
       attempts INTEGER NOT NULL, PRIMARY KEY (address, purpose)) STRICT""",
    """CREATE TABLE access_attempt (
       id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, address TEXT NOT NULL, network TEXT NOT NULL, at TEXT NOT NULL) STRICT""",
    "CREATE INDEX access_attempt_at ON access_attempt (at)",
    """CREATE TABLE email_join (
       account TEXT PRIMARY KEY REFERENCES account, made TEXT NOT NULL) STRICT""",
)
SHAPE = Shape("accounts", 2, FIRST_SHAPE.tables + ";\n".join(_EMAIL_TABLES) + ";\n")

#: Starting values, from part 2, section 5.
LONGEST_SESSION = timedelta(hours=12)
LONGEST_WITHOUT_USE = timedelta(hours=2)
#: A session's last use is written at most this often, so that reading a page is not a write each time.
USE_NOTED_EVERY = timedelta(minutes=1)


def new_secret() -> str:
    return secrets.token_urlsafe(32)


def write_account(db, key: Key, email: str, address: str, now: str) -> str:
    account = identifiers.new("user")
    locked = key.lock(email, f"accounts/{account}/email")
    db.execute("INSERT INTO account VALUES (?, ?, ?, ?, ?, ?)", (account, locked, address, now, now, Stamp(format=1).text()))
    return account


def open_session(db, key: Key, account: str, now) -> str:
    secret = new_secret()
    at = clock.written(now)
    db.execute("UPDATE account SET last_signed_in = ? WHERE id = ?", (at, account))
    db.execute("INSERT INTO session VALUES (?, ?, ?, ?, ?)",
               (key.fingerprint("session", secret), account, at, at, clock.written(now + LONGEST_SESSION)))
    return secret


def upgrade(folder: Path, key: Key) -> bool:
    """Apply the one known update as a single SQLite transaction. An unknown file or wrong key is refused."""
    return Database.upgrade(folder / NAME, FIRST_SHAPE, SHAPE, _EMAIL_TABLES, key=key)


class Accounts:
    """Until joining is built (S24), an account is started only for someone whose address was named on the computer itself. `anyone` waives the address list for the pretend sign-in alone; it never opens joining."""

    def __init__(self, database: Database | Postgres, key: Key, *, anyone: bool = False,
                 claims: Callable[[], web_page.Claims | None] | None = None):
        self._database, self._key, self._anyone = database, key, anyone
        self.public_claims = claims or (lambda: web_page.CLOSED)

    @classmethod
    def in_folder(cls, folder: Path, key: Key, *, anyone: bool = False,
                  claims: Callable[[], web_page.Claims | None] | None = None) -> Accounts:
        return cls(Database(folder / NAME, SHAPE, key=key), key, anyone=anyone, claims=claims)

    @classmethod
    def on_target(cls, target: Target, key: Key, *, anyone: bool = False,
                  claims: Callable[[], web_page.Claims | None] | None = None) -> Accounts:
        from nm.shared.postgres import Postgres
        return cls(Postgres(target, SHAPE, key), key, anyone=anyone, claims=claims)

    def close(self) -> None:
        self._database.close()

    def email_access(self, send: Callable[[Delivery], None] | None = None) -> EmailAccess:
        from nm.front_door.email_access import EmailAccess

        return EmailAccess(self._database, self._key, send, self.joining_open)

    def joining_open(self) -> bool:
        return web_page.allows_joining(self.public_claims())

    def let_in(self, email: str) -> None:
        """From now on, whoever the provider confirms has this address may start an account. Only its keyed fingerprint is kept."""

        def allow(db):
            db.execute("INSERT INTO let_in VALUES (?, ?) ON CONFLICT DO NOTHING", (self._address(email), clock.written(clock.now())))
        self._database.write(allow)

    def _address(self, email: str) -> str:
        return self._key.fingerprint("email", email.strip().casefold())

    def enter(self, provider: str, number: str, email: str, *, confirmed: bool) -> str:
        """Opens a session for the person the provider says this is, and gives its secret. Their account is found by the provider's own
        number for them, never by their address: an address can change hands, and two accounts are never joined because theirs match."""
        way = self._key.fingerprint("way in", provider, number)
        now = clock.now()

        def authenticate(db):
            found = db.execute("SELECT account FROM way_in WHERE number_fingerprint = ?", (way,)).fetchone()
            if found:
                account = found["account"]
            else:
                named = confirmed and db.execute("SELECT 1 FROM let_in WHERE email_fingerprint = ?", (self._address(email),)).fetchone()
                if not self.joining_open() or (not named and not self._anyone):
                    raise Failure("access.joining_full", kind="NotLetIn")
                account = write_account(db, self._key, email, self._address(email), clock.written(now))
                db.execute("INSERT INTO way_in VALUES (?, ?, ?)", (way, account, provider))
            return open_session(db, self._key, account, now)
        return self._database.write(authenticate)

    def who(self, secret: str | None) -> str | None:
        """The account whose live session this is, or None. A session that has run out is removed when it is next used."""
        if not secret:
            return None
        mark, now = self._mark(secret), clock.now()
        with self._database.reading() as db:
            row = db.execute("SELECT * FROM session WHERE secret_fingerprint = ?", (mark,)).fetchone()
        if row is None:
            return None
        last_used = clock.read(row["last_used"])
        if clock.read(row["ends"]) <= now or last_used + LONGEST_WITHOUT_USE <= now:
            self.leave(secret)
            return None
        if last_used + USE_NOTED_EVERY <= now:

            def refresh(db):
                db.execute("UPDATE session SET last_used = ? WHERE secret_fingerprint = ?", (clock.written(now), mark))
            self._database.write(refresh)
        return row["account"]

    def leave(self, secret: str) -> None:

        def remove(db):
            db.execute("DELETE FROM session WHERE secret_fingerprint = ?", (self._mark(secret),))
        self._database.write(remove)

    def contact_unconfirmed(self, account: str) -> bool:
        """A password address, including an imported one, has no mailbox proof in version 1."""
        with self._database.reading() as db:
            return db.execute("SELECT 1 FROM password WHERE account = ?", (account,)).fetchone() is not None

    def page_value(self, secret: str) -> str:
        """What NM's own page must send with every change (part-02, section 3.3). Another website cannot read it, and it opens nothing by
        itself."""
        return self._key.fingerprint("page value", secret)

    def control_reference(self, account: str, matter: str, turn: str) -> str:
        return self._key.fingerprint("turn control", account, matter, turn)

    def person(self, account: str) -> str:
        """The same for the same person, and it names nobody."""
        return self._key.fingerprint("person", account)

    def _mark(self, secret: str) -> str:
        """Only this is kept, so a stolen store is not a set of keys."""
        return self._key.fingerprint("session", secret)
