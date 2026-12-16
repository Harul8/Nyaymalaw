"""The accounts file (docs/03_design/data.md, section 5.2): who has an account, and who is signed in. Only the front door writes these. The
rest of its tables come with the slices that need them.
"""
from __future__ import annotations

import secrets
from datetime import timedelta
from pathlib import Path

from nm.shared import clock, identifiers
from nm.shared.database import Database, Shape
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.stamps import Stamp

NAME = "accounts.db"

SHAPE = Shape("accounts", 1, """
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

#: Starting values, from part 2, section 5.
LONGEST_SESSION = timedelta(hours=12)
LONGEST_WITHOUT_USE = timedelta(hours=2)
#: A session's last use is written at most this often, so that reading a page is not a write each time.
USE_NOTED_EVERY = timedelta(minutes=1)


def new_secret() -> str:
    return secrets.token_urlsafe(32)


class Accounts:
    """Until joining is built (S24), an account is started only for someone whose address was named on the computer itself. `anyone` lets
    everyone in: it is for the pretend sign-in alone."""

    def __init__(self, database: Database, key: Key, *, anyone: bool = False):
        self._database, self._key, self._anyone = database, key, anyone

    @classmethod
    def in_folder(cls, folder: Path, key: Key, *, anyone: bool = False) -> Accounts:
        return cls(Database(folder / NAME, SHAPE, key=key), key, anyone=anyone)

    def close(self) -> None:
        self._database.close()

    def let_in(self, email: str) -> None:
        """From now on, whoever the provider confirms has this address may start an account. Only its keyed fingerprint is kept."""
        with self._database.writing() as db:
            db.execute("INSERT OR IGNORE INTO let_in VALUES (?, ?)", (self._address(email), clock.written(clock.now())))

    def _address(self, email: str) -> str:
        return self._key.fingerprint("email", email.strip().casefold())

    def enter(self, provider: str, number: str, email: str, *, confirmed: bool) -> str:
        """Opens a session for the person the provider says this is, and gives its secret. Their account is found by the provider's own
        number for them, never by their address: an address can change hands, and two accounts are never joined because theirs match."""
        way, secret = self._key.fingerprint("way in", provider, number), new_secret()
        now = clock.now()
        with self._database.writing() as db:
            found = db.execute("SELECT account FROM way_in WHERE number_fingerprint = ?", (way,)).fetchone()
            if found:
                account = found["account"]
                db.execute("UPDATE account SET last_signed_in = ? WHERE id = ?", (clock.written(now), account))
            else:
                named = confirmed and db.execute("SELECT 1 FROM let_in WHERE email_fingerprint = ?", (self._address(email),)).fetchone()
                if not named and not self._anyone:
                    raise Failure("access.joining_full", kind="NotLetIn")
                account = identifiers.new("user")
                locked = self._key.lock(email, f"accounts/{account}/email")
                db.execute("INSERT INTO account VALUES (?, ?, ?, ?, ?, ?)",
                           (account, locked, self._address(email), clock.written(now), clock.written(now),
                            Stamp(format=1).text()))
                db.execute("INSERT INTO way_in VALUES (?, ?, ?)", (way, account, provider))
            db.execute("INSERT INTO session VALUES (?, ?, ?, ?, ?)",
                       (self._mark(secret), account, clock.written(now), clock.written(now), clock.written(now + LONGEST_SESSION)))
        return secret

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
            with self._database.writing() as db:
                db.execute("UPDATE session SET last_used = ? WHERE secret_fingerprint = ?", (clock.written(now), mark))
        return row["account"]

    def leave(self, secret: str) -> None:
        with self._database.writing() as db:
            db.execute("DELETE FROM session WHERE secret_fingerprint = ?", (self._mark(secret),))

    def page_value(self, secret: str) -> str:
        """What NM's own page must send with every change (part-02, section 3.3). Another website cannot read it, and it opens nothing by
        itself."""
        return self._key.fingerprint("page value", secret)

    def person(self, account: str) -> str:
        """The same for the same person, and it names nobody."""
        return self._key.fingerprint("person", account)

    def _mark(self, secret: str) -> str:
        """Only this is kept, so a stolen store is not a set of keys."""
        return self._key.fingerprint("session", secret)
