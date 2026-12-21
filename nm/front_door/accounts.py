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
from nm.front_door import allowance, closure, registration, security, private_access, public_state
from nm import records
from nm.shared import clock, identifiers
from nm.shared.database import Database, Shape
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.stamps import Stamp

if TYPE_CHECKING:
    from collections.abc import Callable

    from nm.front_door.email_access import Delivery, EmailAccess
    from nm.shared.postgres import Postgres, Target
    from nm.shared.protected_position import Positions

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
THIRD_SHAPE = Shape("accounts", 3, SECOND_SHAPE.tables + ";\n".join(registration.TABLES) + ";\n")
FOURTH_SHAPE = Shape("accounts", 4, THIRD_SHAPE.tables + ";\n".join(security.TABLES) + ";\n")
_RESTRICTED_SESSIONS = """CREATE TABLE restricted_session (
  session TEXT PRIMARY KEY REFERENCES session, made TEXT NOT NULL) STRICT"""
_ALLOWANCE_TABLES = (*allowance.TABLES, _RESTRICTED_SESSIONS)
FIFTH_SHAPE = Shape("accounts", 5, FOURTH_SHAPE.tables + ";\n".join(_ALLOWANCE_TABLES) + ";\n")
_ACTUAL_UPGRADE = (allowance.ACTUAL_TOTAL_TABLE, allowance.ACTUAL_EXPIRY_INDEX)
SIXTH_SHAPE = Shape("accounts", 6, FIFTH_SHAPE.tables + ";\n".join(_ACTUAL_UPGRADE) + ";\n")
SEVENTH_SHAPE = Shape("accounts", 7, SIXTH_SHAPE.tables + ";\n".join(closure.TABLES) + ";\n")
SHAPE = Shape("accounts", 8, SEVENTH_SHAPE.tables + ";\n".join(private_access.TABLES) + ";\n")

#: Starting values, from part 2, section 5.
LONGEST_SESSION = timedelta(hours=12)
LONGEST_WITHOUT_USE = timedelta(hours=2)
RESTRICTED_LIFE = timedelta(minutes=10)
#: A session's last use is written at most this often, so that reading a page is not a write each time.
USE_NOTED_EVERY = timedelta(minutes=1)
#: How long an owner's password check before a console change holds (DR-044, from the retired Admin area's ten minutes).
OWNER_RECHECK = timedelta(minutes=10)
#: Units given with each dollar granted on the live route (DR-044). One piece of work reserves allowance.CAP of them.
UNITS_PER_DOLLAR = 100
#: The provider named on an owner's password identity (DR-044). It is no way in, and never shown as one.
PASSWORD_OWNER = "password-owner"


def new_secret() -> str:
    return secrets.token_urlsafe(32)


def password_identity(key: Key, account: str) -> str:
    """The identity an owner's email and password sessions are opened by (DR-044). It is in no provider's identity table."""
    return key.fingerprint("password owner", account)


def note_password_owner(db, key: Key, account: str, secret: str, now) -> None:
    """A session opened with the designated owner's password is opened by the owner's identity, as a provider's would be."""
    identity = password_identity(key, account)
    if db.execute("SELECT 1 FROM owner WHERE identity = ?", (identity,)).fetchone():
        db.execute("INSERT INTO opened_by VALUES (?, ?, ?)", (key.fingerprint("session", secret), identity, clock.written(now)))


def write_account(db, key: Key, email: str, address: str, now: str, state: str = "registering") -> str:
    """A new account starts registering: it reaches no matter until its holder has registered (S24). Only an imported existing account
    starts active, and then with nothing accepted or declared."""
    account = identifiers.new("user")
    locked = key.lock(email, f"accounts/{account}/email")
    db.execute("INSERT INTO account VALUES (?, ?, ?, ?, ?, ?)", (account, locked, address, now, now, Stamp(format=1).text()))
    registration.make_profile(db, account, state, now)
    security.new_account(db, account, address)
    if state == "active":
        # A carried-in account is not a new eligible registration. A discretionary grant is available to the owner.
        db.execute("INSERT INTO allowance(account,settled,revision,plan,plan_begins,plan_ends,suspended) VALUES (?,0,0,0,NULL,NULL,0)",
                   (account,))
    return account


def open_session(db, key: Key, account: str, now) -> str:
    if closure.denied(db, account):
        raise Failure("access.not_yours")
    secret = new_secret()
    at = clock.written(now)
    db.execute("UPDATE account SET last_signed_in = ? WHERE id = ?", (at, account))
    mark = key.fingerprint("session", secret)
    limited = suspended(db, account)
    db.execute("INSERT INTO session VALUES (?, ?, ?, ?, ?)",
               (mark, account, at, at, clock.written(now + (RESTRICTED_LIFE if limited else LONGEST_SESSION))))
    if limited:
        db.execute("INSERT INTO restricted_session VALUES (?,?)", (mark, at))
    return secret


def suspended(db, account: str) -> bool:
    row = db.execute("SELECT suspended FROM allowance WHERE account=?", (account,)).fetchone()
    return bool(row and row[0])


def restricted(db, mark: str) -> bool:
    return db.execute("SELECT 1 FROM restricted_session WHERE session=?", (mark,)).fetchone() is not None


def upgrade(folder: Path, key: Key) -> bool:
    """Apply each known update in turn, each as a single SQLite transaction. An unknown file or wrong key is refused."""
    try:
        changed = Database.upgrade(folder / NAME, FIRST_SHAPE, SECOND_SHAPE, _EMAIL_TABLES, key=key)
    except Failure as later:
        # Already past the first update: the second says whether it knows the file.
        if later.code != "store.version_unknown":
            raise
        changed = False
    try:
        changed = Database.upgrade(folder / NAME, SECOND_SHAPE, THIRD_SHAPE, registration.UPGRADE, key=key) or changed
    except Failure as later:
        if later.code != "store.version_unknown":
            raise
    try:
        changed = Database.upgrade(folder / NAME, THIRD_SHAPE, FOURTH_SHAPE, security.UPGRADE, key=key) or changed
    except Failure as later:
        if later.code != "store.version_unknown":
            raise
    settings_seed = f"INSERT INTO allowance_settings VALUES (1, {allowance.TRIAL}, {registration.JOINS_A_DAY}, 0)"
    try:
        changed = Database.upgrade(folder / NAME, FOURTH_SHAPE, FIFTH_SHAPE, (*_ALLOWANCE_TABLES, settings_seed), key=key) or changed
    except Failure as later:
        if later.code != "store.version_unknown":
            raise
    try:
        changed = Database.upgrade(folder / NAME, FIFTH_SHAPE, SIXTH_SHAPE, _ACTUAL_UPGRADE, key=key) or changed
    except Failure as later:
        if later.code != "store.version_unknown":
            raise
    try:
        changed = Database.upgrade(folder / NAME, SIXTH_SHAPE, SEVENTH_SHAPE, closure.TABLES, key=key) or changed
    except Failure as later:
        if later.code != "store.version_unknown":
            raise
    return Database.upgrade(folder / NAME, SEVENTH_SHAPE, SHAPE, private_access.TABLES, key=key) or changed


class Accounts:
    """Until joining is built (S24), an account is started only for someone whose address was named on the computer itself. `anyone` waives the address list for the pretend sign-in alone; it never opens joining."""

    def __init__(self, database: Database | Postgres, key: Key, *, anyone: bool = False,
                 claims: Callable[[], web_page.Claims | None] | None = None, grant: Callable[..., bool] | None = None,
                 positions: Positions | None = None):
        self._database, self._key, self._anyone = database, key, anyone
        self.positions = positions
        self._claims = claims or (lambda: web_page.CLOSED)
        self.public_edition = None
        self.public_processor = None
        self.public_claims = public_state.H75.provides("read", self._public_claims)
        self.registration = registration.Registration(
            database, key, grant,
            prepare_activation=self._prepare_activation if positions is not None and grant is None else None,
            apply_activation=allowance.apply_activation if positions is not None and grant is None else None,
            refresh_settings=lambda: self.allowance.settings() if positions is not None else None)
        self._database.write(lambda db: registration.seed_notices(db, clock.written(clock.now())))
        self._database.write(security.seed)
        self._database.write(allowance.seed_settings)
        self.security = security.Security(self)
        self.allowance = allowance.Allowance(database, key, positions)
        self._allowance_held: set[str] = set()
        self._registration_held: set[str] = set()
        #: Each owner session's last password check, kept only while this program runs (DR-044).
        self._owner_rechecked: dict[str, object] = {}
        #: The dollars each account may spend on the live route, where it is on (DR-044); set by the web server.
        self.dollars = None
        self.private = private_access.PrivateAccess(self)
        self.closure = closure.Closure(self)
        self.closure.restore()
        self.private.reconcile_matter_terminals()
        self._restore_registrations()
        self._recover_accounts()

    def _restore_registrations(self):
        if self.positions is None:
            return
        with self._database.reading() as db:
            candidates = db.execute("SELECT p.account,s.original_address FROM profile p JOIN account_security s ON s.account=p.account "
                                    "LEFT JOIN registration_pending r ON r.account=p.account WHERE p.state='registering' AND r.account IS NULL").fetchall()
        for row in candidates:
            account, mark = row["account"], row["original_address"]
            try:
                protected = self.positions.read(f"trial/{mark}")
                if protected is None or protected.payload.get("account") != account:
                    protected = self.positions.read(f"activation/{account}")
                if protected is None:
                    continue
                if protected.payload.get("account") != account or protected.payload.get("mark") != mark:
                    raise Failure("access.keeping_failed", kind="RegistrationPosition")
                self.registration.restore_pending(account, protected)
            except Failure as error:
                self._registration_held.add(account)
                records.record_failure(error, part="front door", step="H51 settle", account=account)

    def _grant_trial(self, db, account, now):
        if self.positions is None:
            raise Failure("access.keeping_failed", kind="AllowanceProtection")
        return allowance.grant_trial(db, account, now, security.state(db, account)["original_address"], self.positions)

    def _prepare_activation(self, account, operation, digest, made, trial, registration):
        with self._database.reading() as db:
            mark = security.state(db, account)["original_address"]
        return allowance.prepare_activation(self.positions, account=account, mark=mark, operation=operation,
                                            digest=digest, made=made, trial=trial, registration=registration)

    def _recover_accounts(self):
        with self._database.reading() as db:
            accounts = db.execute("SELECT p.account, a.account AS existing, g.made AS activated FROM profile p "
                                  "LEFT JOIN allowance a ON a.account=p.account LEFT JOIN activation g ON g.account=p.account "
                                  "WHERE p.state='active' ORDER BY g.made,p.account").fetchall()
        for row in accounts:
            account = row["account"]
            try:
                if row["existing"] is None:
                    if row["activated"]:
                        if self.positions is None:
                            # Existing S24 users retain reads while the original grant waits for protection.
                            continue
                        self._database.write(lambda db: self._grant_trial(db, account, clock.now()))
                    else:
                        self._database.write(lambda db: db.execute(
                            "INSERT INTO allowance(account,settled,revision,plan,plan_begins,plan_ends,suspended) VALUES (?,0,0,0,NULL,NULL,0) "
                            "ON CONFLICT DO NOTHING", (account,)))
                self.recover_allowance(account)
            except Failure as error:
                self._allowance_held.add(account)
                records.record_failure(error, part="front door", step="H52 balance", account=account)

    def recover_allowance(self, account):
        """Before fresh entry, reconcile any independently protected suspension or lift."""
        if account in self._registration_held:
            raise Failure("access.keeping_failed", kind="RegistrationPosition")
        def recover(db):
            if closure.denied(db, account):
                raise Failure("access.not_yours")
            row = db.execute("SELECT protected_sequence FROM allowance WHERE account=?", (account,)).fetchone()
            if row:
                if row[0] and self.positions is None:
                    raise Failure("access.keeping_failed", kind="AllowanceProtection")
                self.allowance.recover(db, account)
        try:
            self._database.write(recover)
        except Failure:
            self._allowance_held.add(account)
            raise
        self._allowance_held.discard(account)

    def _current_allowance_authority(self, account):
        """The offline witness is local and independent. A matching head is read-only."""
        with self._database.reading() as db:
            position = db.execute("SELECT protected_sequence FROM allowance WHERE account=?", (account,)).fetchone()
        if position is None:
            return
        if self.positions is None:
            if position[0]:
                raise Failure("access.keeping_failed", kind="AllowanceProtection")
            return
        head = self.positions.read(f"allowance/{account}")
        if position[0] != (head.sequence if head else 0) or account in self._allowance_held:
            self.recover_allowance(account)

    @classmethod
    def in_folder(cls, folder: Path, key: Key, *, anyone: bool = False,
                  claims: Callable[[], web_page.Claims | None] | None = None, positions: Positions | None = None) -> Accounts:
        return cls(Database(folder / NAME, SHAPE, key=key), key, anyone=anyone, claims=claims, positions=positions)

    @classmethod
    def on_target(cls, target: Target, key: Key, *, anyone: bool = False,
                  claims: Callable[[], web_page.Claims | None] | None = None, positions: Positions | None = None) -> Accounts:
        from nm.shared.postgres import Postgres
        return cls(Postgres(target, SHAPE, key), key, anyone=anyone, claims=claims, positions=positions)

    def close(self) -> None:
        self._database.close()

    def email_access(self, send: Callable[[Delivery], None] | None = None) -> EmailAccess:
        from nm.front_door.email_access import EmailAccess

        return EmailAccess(self._database, self._key, send, self.joining_open, self.security, self.recover_allowance,
                           admission_exclusion=self.private.faults.exclusion)

    def _public_state(self, db):
        now=clock.now()
        try:
            return public_state.observe(db,claims=self._claims(),positions=self.positions,edition=self.public_edition,processor=self.public_processor,
                                        activation_available=self.registration._eligible,now=now)
        except (Failure,OSError,ValueError,TypeError) as error:
            records.record_failure(error,part="front door",step="H75 state")
            return public_state.fallback(now)

    def _public_claims(self):
        try:
            with self._database.reading() as db:
                return self._public_state(db)
        except Failure as error:
            records.record_failure(error,part="front door",step="H75 state")
            return public_state.fallback(clock.now())

    def joining_open(self, db=None) -> bool:
        state=self._public_state(db) if db is not None else self.public_claims()
        return web_page.allows_joining(state)

    def let_in(self, email: str) -> None:
        """From now on, whoever the provider confirms has this address may start an account. Only its keyed fingerprint is kept."""

        def allow(db):
            db.execute("INSERT INTO let_in VALUES (?, ?) ON CONFLICT DO NOTHING", (self._address(email), clock.written(clock.now())))
        self._database.write(allow)

    def _address(self, email: str) -> str:
        return self._key.fingerprint("email", email.strip().casefold())

    def enter(self, provider: str, number: str, email: str, *, confirmed: bool, issuer: str, check: str | None = None,
              claimed: bool = False) -> str:
        """Opens a session for the person the provider says this is, and gives its secret. Their account is found by the issuer that vouches
        for them and its own number for them, never by their address: an address can change hands, and two accounts are never joined
        because theirs match. `check` is the sign-in's one-use value: a second use of it is refused, as an old one is."""
        identity = self._key.fingerprint("identity", issuer, number)
        legacy = self._key.fingerprint("way in", provider, number)
        now = clock.now()
        with self._database.reading() as db:
            known = db.execute("SELECT account FROM identity WHERE fingerprint=?", (identity,)).fetchone()
            if known is None:
                known = db.execute("SELECT account FROM way_in WHERE number_fingerprint=? AND provider=?", (legacy, provider)).fetchone()
        known_account = known[0] if known else None
        if known_account:
            self.recover_allowance(known_account)
        known_revision = self.security.authenticate(known_account) if known_account else 0

        def authenticate(db):
            issued_sequence = security.sequence(db)
            if check is not None:
                _, issued_sequence = self._checked_value(check, now)
                if db.execute("SELECT 1 FROM security_challenge WHERE check_mark=?",
                              (self._key.fingerprint("security check", check),)).fetchone():
                    raise Failure("access.signin_failed")
                if claimed:
                    if not db.execute("SELECT 1 FROM sign_in_check WHERE fingerprint=?",
                                      (self._key.fingerprint("sign-in check used", check),)).fetchone():
                        raise Failure("access.signin_failed")
                else:
                    self._use_check(db, check, now)
            if closure.stale_callback(db, identity, legacy, issued_sequence, now):
                raise Failure("access.signin_failed")
            retired = db.execute("SELECT changed_sequence FROM retired_identity WHERE identity=?", (identity,)).fetchone()
            if retired and issued_sequence < retired[0]:
                raise Failure("access.signin_failed")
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
                    if not self.joining_open(db) or (not named and not self._anyone):
                        raise Failure("access.joining_full", kind="NotLetIn")
                    account = write_account(db, self._key, email, self._address(email), clock.written(now))
                    db.execute("UPDATE account_security SET contact_confirmed=? WHERE account=?", (int(confirmed), account))
                db.execute("INSERT INTO identity VALUES (?, ?, ?, ?, ?, ?)",
                           (identity, account, provider, issuer, int(confirmed), clock.written(now)))
                if confirmed:
                    db.execute("INSERT INTO identity_address VALUES (?,?)", (identity, self._address(email)))
            current = security.state(db, account)
            if account in self._allowance_held or account in self._registration_held or self.security.held(db, account) or current["revision"] != known_revision or issued_sequence < current["changed_sequence"]:
                raise Failure("access.signin_failed", kind="StaleAccount")
            session = open_session(db, self._key, account, now)
            db.execute("INSERT INTO opened_by VALUES (?, ?, ?)", (self._mark(session), identity, clock.written(now)))
            return session
        with self.private.faults.exclusion():
            return self._database.write(authenticate)

    # ------------------------------------------------------------------------------------------------------ one-use sign-in checks ---

    def new_check(self) -> str:
        """The value a sign-in carries to the provider and back: when it began, a random part, and a seal only this key can make. The
        server keeps nothing until it comes back."""
        with self._database.reading() as db:
            return self._new_check(security.sequence(db))

    def _new_check(self, sequence: int, purpose: str = "signin") -> str:
        issued, serial, secret = str(int(clock.now().timestamp())), str(sequence), secrets.token_urlsafe(32)
        return f"{purpose}-{issued}-{serial}-{secret}-{self._key.fingerprint('sign-in check', purpose, issued, serial, secret)[:32]}"

    def _checked_value(self, check: str, now, purpose: str = "signin") -> tuple[str, int]:
        found = re.fullmatch(r"(signin|account)-([0-9]{1,12})-([0-9]{1,20})-([A-Za-z0-9_-]{43})-([0-9a-f]{32})", check)
        if not found or found[1] != purpose or not secrets.compare_digest(found[5], self._key.fingerprint("sign-in check", *found.groups()[:4])[:32]):
            raise Failure("access.signin_failed", kind="CheckValue")
        age = now.timestamp() - int(found[2])
        if not 0 <= age <= registration.CALLBACK_SECONDS:
            raise Failure("access.signin_failed", kind="Expired")
        return self._key.fingerprint("sign-in check used", check), int(found[3])

    def _use_check(self, db, check: str, now, purpose: str = "signin") -> None:
        mark, _ = self._checked_value(check, now, purpose)
        if db.execute("SELECT 1 FROM sign_in_check WHERE fingerprint = ?", (mark,)).fetchone():
            raise Failure("access.signin_failed", kind="Replayed")
        db.execute("DELETE FROM sign_in_check WHERE used < ?", (clock.written(now - timedelta(seconds=2 * registration.CALLBACK_SECONDS)),))
        db.execute("INSERT INTO sign_in_check VALUES (?, ?)", (mark, clock.written(now)))

    def claim_check(self, check: str) -> None:
        """Consume the local callback challenge before any provider exchange."""
        def claim(db):
            if db.execute("SELECT 1 FROM security_challenge WHERE check_mark=?",
                          (self._key.fingerprint("security check", check),)).fetchone():
                raise Failure("access.signin_failed")
            self._use_check(db, check, clock.now())
        self._database.write(claim)

    # ----------------------------------------------------------------------------------------------------------- owner identity ---

    def designate_owner(self, email: str, provider: str) -> str:
        """Run on the computer itself: the identity by which `provider` vouched for this address, and which has signed in, becomes the
        owner's. Only that identity's live provider session gives owner proof; a password, or the same address from another issuer, never."""
        address = self._address(email)

        def designate(db):
            found = db.execute("SELECT i.fingerprint FROM identity i JOIN identity_address a ON a.identity=i.fingerprint "
                               "WHERE a.address = ? AND i.provider = ? AND i.confirmed = 1", (address, provider)).fetchall()
            if len(found) != 1:
                raise Failure("access.not_yours", kind="NoSingleIdentity")
            db.execute("DELETE FROM owner")
            db.execute("INSERT INTO owner VALUES (?, ?)", (found[0]["fingerprint"], clock.written(clock.now())))
            return found[0]["fingerprint"]
        with self.private.owner_exclusion():
            designated = self._database.write(designate)
        return self._owner_proof_of(designated)

    def designate_password_owner(self, email: str) -> str:
        """DR-044: the account that signs in with this email address and its password becomes the owner's, in place of any earlier owner.
        Run on the computer itself. The console then opens from any browser where that account signs in, and asks for the password again
        before each change once ten minutes have passed."""
        from nm.front_door.email_access import address_of
        address = self._key.fingerprint("email", address_of(email))

        def designate(db):
            found = db.execute("SELECT account FROM password WHERE address = ?", (address,)).fetchone()
            if found is None:
                raise Failure("access.not_yours", kind="NoPasswordAccount")
            identity = password_identity(self._key, found["account"])
            # The owner is an identity (registration.TABLES). This one is NM's own, never a provider's: unconfirmed, and not a way in.
            if not db.execute("SELECT 1 FROM identity WHERE fingerprint = ?", (identity,)).fetchone():
                db.execute("INSERT INTO identity VALUES (?, ?, ?, ?, 0, ?)",
                           (identity, found["account"], PASSWORD_OWNER, "nm", clock.written(clock.now())))
            db.execute("DELETE FROM owner")
            db.execute("INSERT INTO owner VALUES (?, ?)", (identity, clock.written(clock.now())))
            return identity
        with self.private.owner_exclusion():
            designated = self._database.write(designate)
        return self._owner_proof_of(designated)

    def account_by_email(self, email: str) -> str | None:
        """The account that signs in with this email address and a password, or else the only account with that address."""
        address = self._key.fingerprint("email", email)
        with self._database.reading() as db:
            found = db.execute("SELECT account FROM password WHERE address = ?", (address,)).fetchone()
            if found:
                return found["account"]
            rows = db.execute("SELECT id FROM account WHERE email_fingerprint = ?", (address,)).fetchall()
        return rows[0]["id"] if len(rows) == 1 else None

    def grant_dollars(self, account: str, dollars: str, reason: str, *, authorize) -> dict:
        """DR-044: dollars on the live route, with the units NM's work reserves from (UNITS_PER_DOLLAR to a dollar), so that the units never
        stop work before the dollars do. `authorize` is the owner's proof, checked again in the write that gives the units."""
        if self.dollars is None:
            raise ValueError("live calls are not on for this data folder")
        micro = self.dollars.given(dollars)
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 400:
            raise ValueError("a grant says why, in at most 400 characters")
        units = -(-micro * UNITS_PER_DOLLAR // 1_000_000)
        self.allowance.adjust(account, operation=identifiers.new("request"), authorize=authorize,
                              expected=self.allowance.balance(account)["revision"], action="grant", reason=reason.strip(), amount=units)
        return self.dollars.grant(account, micro, reason)

    def recheck_owner_password(self, secret: str | None, password: str, network: str) -> str:
        """The retired Admin area's password check (DR-044): the designated password owner enters the password again, and console changes
        are allowed from this session for ten minutes."""
        account = self.who(secret)
        if account is None:
            raise Failure("access.not_signed_in")
        mark = self._mark(secret)
        identity = password_identity(self._key, account)
        with self._database.reading() as db:
            opened = db.execute("SELECT 1 FROM opened_by b JOIN owner o ON o.identity = b.identity WHERE b.session = ? AND b.identity = ?",
                                (mark, identity)).fetchone()
        if not opened:
            raise Failure("access.not_yours", kind="NotOwner")
        self.email_access().check_password(account, password, network)
        until = clock.now() + OWNER_RECHECK
        self._owner_rechecked[mark] = until
        return clock.written(until)

    def owner_proof(self, secret: str | None) -> str:
        """Owner proof for this request: only while this live session was opened by the designated identity. Checked on every use."""
        if self.who(secret) is None:
            raise Failure("access.not_signed_in")
        mark = self._mark(secret)
        self.owner_authority(mark)
        return mark

    def is_owner(self, secret: str) -> bool:
        """Offer the console control only to a current designated provider session."""
        if self.who(secret) is None:
            return False
        mark = self._mark(secret)
        with self._database.reading() as db:
            return not restricted(db, mark) and db.execute(
                "SELECT 1 FROM opened_by b JOIN owner o ON o.identity=b.identity WHERE b.session=?", (mark,)).fetchone() is not None

    def owner_authority(self, proof: str, *, fresh: bool = False) -> str:
        """Resolve a session-bound proof to the durable owner identity without exposing a session secret to another part."""
        with self._database.reading() as db:
            session = db.execute("SELECT account FROM session WHERE secret_fingerprint=?", (proof,)).fetchone()
        if session:
            self._current_allowance_authority(session[0])
        with self._database.reading() as db:
            return self.owner_authority_in(db, proof, fresh=fresh)

    def owner_authority_in(self, db, proof: str, *, fresh: bool = False) -> str:
        row = db.execute("SELECT o.identity, s.last_used, s.ends, s.began, s.account FROM opened_by b JOIN owner o ON o.identity = b.identity "
                         "JOIN session s ON s.secret_fingerprint = b.session WHERE b.session = ?", (proof,)).fetchone()
        if row and (row["account"] in self._allowance_held or row["account"] in self._registration_held or self.security.held(db, row["account"]) or suspended(db, row["account"]) or restricted(db, proof)):
            raise Failure("access.not_signed_in")
        if row is None:
            raise Failure("access.not_yours", kind="NotOwner")
        now = clock.now()
        if clock.read(row["ends"]) <= now or clock.read(row["last_used"]) + LONGEST_WITHOUT_USE <= now:
            raise Failure("access.not_signed_in")
        if fresh and clock.read(row["began"]) + RESTRICTED_LIFE <= now:
            # A password owner may instead have entered the password again within ten minutes (DR-044).
            rechecked = self._owner_rechecked.get(proof)
            if not (row["identity"] == password_identity(self._key, row["account"]) and rechecked and now < rechecked):
                raise Failure("access.signin_failed", kind="FreshOwnerProof")
        return self._owner_proof_of(row["identity"])

    def designated_proof(self) -> str | None:
        with self._database.reading() as db:
            row = db.execute("SELECT identity FROM owner").fetchone()
        return self._owner_proof_of(row["identity"]) if row else None

    def _owner_reference(self, account: str) -> str:
        return self._key.fingerprint("owner account reference", account)

    def urgent_contact(self,proof,owner_view,account):
        authority=self.private.owner_view_authority(proof,owner_view)
        reference=self._owner_reference(account)
        row=next((one for one in self.owner_overview(proof)["accounts"] if one["reference"]==reference),None)
        if authority!=self.private.owner_view_authority(proof,owner_view) or row is None:
            raise Failure("access.not_yours")
        return {"contact":row["email"],"message":"Please sign in to Nyaymalaw and check the current product notice."}

    def owner_target(self, proof: str, reference: str) -> str:
        with self._database.reading() as db:
            self.owner_authority_in(db, proof, fresh=True)
            for row in db.execute("SELECT account FROM allowance WHERE account NOT IN (SELECT account FROM account_closure WHERE phase IN ('frozen','accepted'))"):
                if secrets.compare_digest(self._owner_reference(row["account"]), reference):
                    return row["account"]
        raise Failure("access.not_yours")

    def owner_overview(self, proof: str) -> dict:
        """Only account identification, balance, plan and cost totals. No matter selector."""
        with self._database.reading() as db:
            self.owner_authority_in(db, proof)
            found = db.execute("SELECT a.id,a.email,a.made,a.last_signed_in FROM account a JOIN allowance x ON x.account=a.id WHERE a.id NOT IN "
                               "(SELECT account FROM account_closure WHERE phase IN ('frozen','accepted')) ORDER BY a.made,a.id").fetchall()
        result, now = [], clock.now()
        for row in found:
            account = row["id"]
            balance = self.allowance.balance(account)
            with self._database.reading() as db:
                self.owner_authority_in(db, proof)
                # The retired Users table's account facts (DR-044): when it joined, last signed in, and on how many devices now.
                devices = sum(1 for one in db.execute("SELECT ends,last_used FROM session WHERE account=?", (account,))
                              if clock.read(one["ends"]) > now and clock.read(one["last_used"]) + LONGEST_WITHOUT_USE > now)
                plan = db.execute("SELECT plan,plan_begins,plan_ends FROM allowance WHERE account=?", (account,)).fetchone()
                actual = self.allowance._expense_totals(db, account)
                credits = [{"unit": unit["unit"], "earned": unit["earned"]} for unit in db.execute(
                    "SELECT w.unit,w.earned FROM allowance_work w LEFT JOIN allowance_credit c ON c.unit=w.unit "
                    "WHERE w.account=? AND w.state='earned' AND w.earned>0 AND c.unit IS NULL ORDER BY w.made,w.unit", (account,))]
            email = self._key.unlock(bytes(row["email"]), f"accounts/{account}/email")
            result.append({"reference": self._owner_reference(account), "email": email, "balance": balance,
                           "plan": plan["plan"], "begins": plan["plan_begins"], "ends": plan["plan_ends"], "actual": actual,
                           "credits": credits, "joined": row["made"], "last_signed_in": row["last_signed_in"], "devices": devices,
                           **({"dollars": self.dollars.standing(account)} if self.dollars is not None else {})})
        return {"accounts": result}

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
        try:
            self._current_allowance_authority(row["account"])
        except Failure as error:
            self._allowance_held.add(row["account"])
            records.record_failure(error, part="front door", step="H52 balance", account=row["account"])
            return None
        with self._database.reading() as db:
            row = db.execute("SELECT * FROM session WHERE secret_fingerprint = ?", (mark,)).fetchone()
            if row and (closure.denied(db, row["account"]) or row["account"] in self._allowance_held or row["account"] in self._registration_held or self.security.held(db, row["account"]) or
                        suspended(db, row["account"]) != restricted(db, mark)):
                return None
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

    def restricted(self, secret: str) -> bool:
        with self._database.reading() as db:
            return restricted(db, self._mark(secret))

    def suspended(self, account: str) -> bool:
        with self._database.reading() as db:
            return suspended(db, account)

    def leave(self, secret: str) -> None:

        def remove(db):
            security.Security._revoke(db, self._mark(secret))
        self._database.write(remove)

    def contact_unconfirmed(self, account: str) -> bool:
        """A password address, including an imported one, has no mailbox proof in version 1, and NM never confirms an address that the
        provider has not itself confirmed (FR-70.2)."""
        with self._database.reading() as db:
            return not bool(security.state(db, account)["contact_confirmed"])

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
