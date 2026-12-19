"""The accounts file (docs/03_design/data.md, section 5.2): who has an account, and who is signed in. Only the front door writes these. The
rest of its tables come with the slices that need them.
"""
from __future__ import annotations

import re
import secrets
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from nm import web_page
from nm.front_door import registration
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
SECOND_SHAPE = Shape("accounts", 2, FIRST_SHAPE.tables + ";\n".join(_EMAIL_TABLES) + ";\n")
#: S24: identities by issuer and subject, profiles, notices and each acceptance, the day's activations, H51 operations, one-use sign-in
#: checks, which identity opened a session, and the owner's designated identity.
SHAPE = Shape("accounts", 3, SECOND_SHAPE.tables + ";\n".join(registration.TABLES) + ";\n")

#: Starting values, from part 2, section 5.
LONGEST_SESSION = timedelta(hours=12)
LONGEST_WITHOUT_USE = timedelta(hours=2)
#: A session's last use is written at most this often, so that reading a page is not a write each time.
USE_NOTED_EVERY = timedelta(minutes=1)


def new_secret() -> str:
    return secrets.token_urlsafe(32)


def write_account(db, key: Key, email: str, address: str, now: str, state: str = "registering") -> str:
    """A new account starts registering: it reaches no matter until its holder has registered (S24). Only an imported existing account
    starts active, and then with nothing accepted or declared."""
    account = identifiers.new("user")
    locked = key.lock(email, f"accounts/{account}/email")
    db.execute("INSERT INTO account VALUES (?, ?, ?, ?, ?, ?)", (account, locked, address, now, now, Stamp(format=1).text()))
    registration.make_profile(db, account, state, now)
    return account


def open_session(db, key: Key, account: str, now) -> str:
    secret = new_secret()
    at = clock.written(now)
    db.execute("UPDATE account SET last_signed_in = ? WHERE id = ?", (at, account))
    db.execute("INSERT INTO session VALUES (?, ?, ?, ?, ?)",
               (key.fingerprint("session", secret), account, at, at, clock.written(now + LONGEST_SESSION)))
    return secret


def upgrade(folder: Path, key: Key) -> bool:
    """Apply each known update in turn, each as a single SQLite transaction. An unknown file or wrong key is refused."""
    try:
        changed = Database.upgrade(folder / NAME, FIRST_SHAPE, SECOND_SHAPE, _EMAIL_TABLES, key=key)
    except Failure as later:
        # Already past the first update: the second says whether it knows the file.
        if later.code != "store.version_unknown":
            raise
        changed = False
    return Database.upgrade(folder / NAME, SECOND_SHAPE, SHAPE, registration.UPGRADE, key=key) or changed


class Accounts:
    """Until joining is built (S24), an account is started only for someone whose address was named on the computer itself. `anyone` waives the address list for the pretend sign-in alone; it never opens joining."""

    def __init__(self, database: Database | Postgres, key: Key, *, anyone: bool = False,
                 claims: Callable[[], web_page.Claims | None] | None = None, grant: Callable[..., bool] | None = None):
        self._database, self._key, self._anyone = database, key, anyone
        self.public_claims = claims or (lambda: web_page.CLOSED)
        self.registration = registration.Registration(database, key, grant)
        self._database.write(lambda db: registration.seed_notices(db, clock.written(clock.now())))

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

    def enter(self, provider: str, number: str, email: str, *, confirmed: bool, issuer: str, check: str | None = None) -> str:
        """Opens a session for the person the provider says this is, and gives its secret. Their account is found by the issuer that vouches
        for them and its own number for them, never by their address: an address can change hands, and two accounts are never joined
        because theirs match. `check` is the sign-in's one-use value: a second use of it is refused, as an old one is."""
        identity = self._key.fingerprint("identity", issuer, number)
        legacy = self._key.fingerprint("way in", provider, number)
        now = clock.now()

        def authenticate(db):
            if check is not None:
                self._use_check(db, check, now)
            found = db.execute("SELECT account FROM identity WHERE fingerprint = ?", (identity,)).fetchone()
            if found:
                account = found["account"]
            else:
                # Before S24 an identity was kept by provider and number. It is found once more that way, and kept from then on by issuer.
                earlier = db.execute("SELECT account FROM way_in WHERE number_fingerprint = ? AND provider = ?", (legacy, provider)).fetchone()
                if earlier:
                    account = earlier["account"]
                    db.execute("DELETE FROM way_in WHERE number_fingerprint = ? AND provider = ?", (legacy, provider))
                else:
                    named = confirmed and db.execute("SELECT 1 FROM let_in WHERE email_fingerprint = ?", (self._address(email),)).fetchone()
                    if not self.joining_open() or (not named and not self._anyone):
                        raise Failure("access.joining_full", kind="NotLetIn")
                    account = write_account(db, self._key, email, self._address(email), clock.written(now))
                db.execute("INSERT INTO identity VALUES (?, ?, ?, ?, ?, ?)",
                           (identity, account, provider, issuer, int(confirmed), clock.written(now)))
            session = open_session(db, self._key, account, now)
            db.execute("INSERT INTO opened_by VALUES (?, ?, ?)", (self._mark(session), identity, clock.written(now)))
            return session
        return self._database.write(authenticate)

    # ------------------------------------------------------------------------------------------------------ one-use sign-in checks ---

    def new_check(self) -> str:
        """The value a sign-in carries to the provider and back: when it began, a random part, and a seal only this key can make. The
        server keeps nothing until it comes back."""
        issued, secret = str(int(clock.now().timestamp())), secrets.token_urlsafe(32)
        return f"{issued}-{secret}-{self._key.fingerprint('sign-in check', issued, secret)[:32]}"

    def _use_check(self, db, check: str, now) -> None:
        found = re.fullmatch(r"([0-9]{1,12})-([A-Za-z0-9_-]{43})-([0-9a-f]{32})", check)
        if not found or not secrets.compare_digest(found[3], self._key.fingerprint("sign-in check", found[1], found[2])[:32]):
            raise Failure("access.signin_failed", kind="CheckValue")
        age = now.timestamp() - int(found[1])
        if not 0 <= age <= registration.CALLBACK_SECONDS:
            raise Failure("access.signin_failed", kind="Expired")
        mark = self._key.fingerprint("sign-in check used", check)
        if db.execute("SELECT 1 FROM sign_in_check WHERE fingerprint = ?", (mark,)).fetchone():
            raise Failure("access.signin_failed", kind="Replayed")
        db.execute("DELETE FROM sign_in_check WHERE used < ?", (clock.written(now - timedelta(seconds=2 * registration.CALLBACK_SECONDS)),))
        db.execute("INSERT INTO sign_in_check VALUES (?, ?)", (mark, clock.written(now)))

    def claim_check(self, check: str) -> None:
        """Consume the local callback challenge before any provider exchange."""
        self._database.write(lambda db: self._use_check(db, check, clock.now()))

    # ----------------------------------------------------------------------------------------------------------- owner identity ---

    def designate_owner(self, email: str, provider: str) -> str:
        """Run on the computer itself: the identity by which `provider` vouched for this address, and which has signed in, becomes the
        owner's. Only that identity's live provider session gives owner proof; a password, or the same address from another issuer, never."""
        address = self._address(email)

        def designate(db):
            found = db.execute("SELECT i.fingerprint FROM identity i JOIN account a ON a.id = i.account "
                               "WHERE a.email_fingerprint = ? AND i.provider = ? AND i.confirmed = 1", (address, provider)).fetchall()
            if len(found) != 1:
                raise Failure("access.not_yours", kind="NoSingleIdentity")
            db.execute("DELETE FROM owner")
            db.execute("INSERT INTO owner VALUES (?, ?)", (found[0]["fingerprint"], clock.written(clock.now())))
            return found[0]["fingerprint"]
        designated = self._database.write(designate)
        return self._owner_proof_of(designated)

    def owner_proof(self, secret: str | None) -> str:
        """Owner proof for this request: only while this live session was opened by the designated identity. Checked on every use."""
        if self.who(secret) is None:
            raise Failure("access.not_signed_in")
        mark = self._mark(secret)
        self.owner_authority(mark)
        return mark

    def owner_authority(self, proof: str) -> str:
        """Resolve a session-bound proof to the durable owner identity without exposing a session secret to another part."""
        with self._database.reading() as db:
            row = db.execute("SELECT o.identity, s.last_used, s.ends FROM opened_by b JOIN owner o ON o.identity = b.identity "
                             "JOIN session s ON s.secret_fingerprint = b.session WHERE b.session = ?", (proof,)).fetchone()
        if row is None:
            raise Failure("access.not_yours", kind="NotOwner")
        now = clock.now()
        if clock.read(row["ends"]) <= now or clock.read(row["last_used"]) + LONGEST_WITHOUT_USE <= now:
            raise Failure("access.not_signed_in")
        return self._owner_proof_of(row["identity"])

    def designated_proof(self) -> str | None:
        with self._database.reading() as db:
            row = db.execute("SELECT identity FROM owner").fetchone()
        return self._owner_proof_of(row["identity"]) if row else None

    def _owner_proof_of(self, identity: str) -> str:
        return self._key.fingerprint("owner proof", identity)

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
            db.execute("DELETE FROM opened_by WHERE session = ?", (self._mark(secret),))
        self._database.write(remove)

    def contact_unconfirmed(self, account: str) -> bool:
        """A password address, including an imported one, has no mailbox proof in version 1, and NM never confirms an address that the
        provider has not itself confirmed (FR-70.2)."""
        with self._database.reading() as db:
            return (db.execute("SELECT 1 FROM password WHERE account = ?", (account,)).fetchone() is not None
                    or db.execute("SELECT 1 FROM identity WHERE account = ? AND confirmed = 0", (account,)).fetchone() is not None)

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
