"""Registration (S24; FR-53 and FR-70; docs/design_pass/4b/p02_front_door.md, "Account and access state"). A person is who the provider
that vouches for them says, by that provider's issuer and its own number for them: an address never joins two accounts. What a person tells
NM of themselves is taken as they state it. Each of three notices is accepted on its own, with its revision and the time, and a changed
notice stops new material and continuation, never reading. Only the front door writes these tables, inside the accounts file.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from nm.front_door.notice_text import INITIAL_NOTICES
from nm.front_door.allowance import read_settings
from nm import records
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key

#: The three notices of FR-70, each accepted on its own, with an immutable dated text.
NOTICES = {"terms": "Terms of use", "privacy": "Privacy notice", "sharing": "Sharing with the AI model provider"}
#: What a person may say of themselves (FR-53). Nothing asks for or checks an enrolment number.
DECLARATIONS = {"advocate": "I am enrolled as an advocate", "other": "I am not an advocate, and hold another legal qualification",
                "none": "I am not an advocate and hold no legal qualification"}
#: Shown at registration, and later at each delivery (S22), to anyone who has not declared enrolment (4G access, step 2).
CAUTION = "NM is built for lawyers. Do not act on its replies or drafts without a lawyer."
#: The owner's daily joining allowance, one count across every way in (3I, "Registration and administration").
JOINS_A_DAY = 20
LONGEST_NAME, LONGEST_QUALIFICATION, LONGEST_SUMMARY = 120, 200, 400
LONGEST_NOTICE = 32768
#: A sign-in that took longer than this to come back is refused (part 2, starting settings: 10 minute callback).
CALLBACK_SECONDS = 600

TABLES = (
    """CREATE TABLE identity (
       fingerprint TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES account, provider TEXT NOT NULL, issuer TEXT NOT NULL,
       confirmed INTEGER NOT NULL CHECK (confirmed IN (0, 1)), made TEXT NOT NULL) STRICT""",
    "CREATE INDEX identity_of ON identity (account)",
    """CREATE TABLE profile (
       account TEXT PRIMARY KEY REFERENCES account, state TEXT NOT NULL CHECK (state IN ('registering', 'active')),
       name BLOB, declaration TEXT CHECK (declaration IN ('advocate', 'other', 'none')), qualification BLOB,
       revision INTEGER NOT NULL, changed TEXT NOT NULL) STRICT""",
    """CREATE TABLE notice (
       name TEXT NOT NULL, revision INTEGER NOT NULL, published TEXT NOT NULL, summary TEXT NOT NULL,
       body TEXT NOT NULL,
       PRIMARY KEY (name, revision)) STRICT""",
    """CREATE TABLE acceptance (
       account TEXT NOT NULL REFERENCES account, notice TEXT NOT NULL, revision INTEGER NOT NULL, at TEXT NOT NULL,
       PRIMARY KEY (account, notice, revision)) STRICT""",
    "CREATE TABLE activation (account TEXT PRIMARY KEY REFERENCES account, made TEXT NOT NULL) STRICT",
    "CREATE INDEX activation_made ON activation (made)",
    """CREATE TABLE operation (
       id TEXT PRIMARY KEY, account TEXT NOT NULL, digest TEXT NOT NULL, result BLOB NOT NULL, at TEXT NOT NULL) STRICT""",
    "CREATE TABLE sign_in_check (fingerprint TEXT PRIMARY KEY, used TEXT NOT NULL) STRICT",
    "CREATE TABLE opened_by (session TEXT PRIMARY KEY, identity TEXT NOT NULL, at TEXT NOT NULL) STRICT",
    "CREATE TABLE owner (identity TEXT PRIMARY KEY REFERENCES identity, made TEXT NOT NULL) STRICT",
)
#: An account made before registration existed has accepted nothing and declared nothing: it may read, and takes nothing new, until its
#: holder gives their details and accepts each notice (FT-24k). No consent is implied.
UPGRADE = (*TABLES, "INSERT INTO profile (account, state, revision, changed) SELECT id, 'active', 0, made FROM account")


def make_profile(db, account: str, state: str, at: str) -> None:
    db.execute("INSERT INTO profile (account, state, revision, changed) VALUES (?, ?, 0, ?)", (account, state, at))


def seed_notices(db, at: str) -> None:
    for name in NOTICES:
        db.execute("INSERT INTO notice VALUES (?, 1, ?, ?, ?) ON CONFLICT DO NOTHING",
                   (name, at, "First published.", INITIAL_NOTICES[name]))


def current_notices(db) -> dict[str, Any]:
    rows = db.execute("SELECT name, revision, published, summary FROM notice ORDER BY name, revision").fetchall()
    latest = {}
    for row in rows:
        latest[row["name"]] = row
    return latest


def day_of(moment) -> str:
    """The Indian calendar day a moment falls on: the daily allowance turns over at Indian midnight."""
    return clock.written(moment)[:10]


class Registration:
    """H51 and the account standing that every request is checked against. `database` is the accounts file's."""

    def __init__(self, database, key: Key, grant: Callable[[Any, str, Any], bool] | None = None,
                 prepare_activation: Callable[..., Any] | None = None, apply_activation: Callable[..., Any] | None = None,
                 refresh_settings: Callable[..., Any] | None = None):
        # A supplied local-only eligibility fixture uses the earlier single-transaction callback.
        # Actual S26 registration stages a slot before independently protecting the original grant.
        self._database, self._key, self._grant = database, key, grant
        self._prepare_activation, self._apply_activation = prepare_activation, apply_activation
        self._refresh_settings = refresh_settings

    # ----------------------------------------------------------------------------------------------------------------- standing ---

    def standing(self, account: str) -> dict[str, Any]:
        with self._database.reading() as db:
            standing = self._standing(db, account)
            pending = self._pending(db, account) if self._prepare_activation else None
        if pending and standing["complete"] and not standing["needs"]:
            try:
                return self._finish_pending(account, pending)["standing"]
            except Failure as error:
                records.record_failure(error, part="front door", step="H51 settle", account=account)
        return standing

    @staticmethod
    def _pending(db, account):
        return db.execute("SELECT operation,digest,made,trial,registration FROM registration_pending WHERE account=?", (account,)).fetchone()

    @staticmethod
    def _pending_purpose(account, operation):
        return f"accounts/{account}/registration_pending/{operation}"

    def _standing(self, db, account: str) -> dict[str, Any]:
        profile = db.execute("SELECT * FROM profile WHERE account = ?", (account,)).fetchone()
        current = current_notices(db)
        versions = db.execute("SELECT name, revision, published FROM notice ORDER BY revision DESC").fetchall()
        accepted = {(row["notice"], row["revision"]): row["at"]
                    for row in db.execute("SELECT notice, revision, at FROM acceptance WHERE account = ?", (account,)).fetchall()}
        notices = []
        for name, title in NOTICES.items():
            row = current.get(name)
            if row is None:
                raise Failure("store.version_unknown")
            earlier = [revision for (notice, revision) in accepted if notice == name and revision < row["revision"]]
            notices.append({"name": name, "title": title, "revision": row["revision"], "published": row["published"],
                            "summary": row["summary"] if row["revision"] > 1 else "",
                            "previous": [{"revision": version["revision"], "published": version["published"]}
                                         for version in versions if version["name"] == name and version["revision"] < row["revision"]],
                            "accepted": accepted.get((name, row["revision"]), ""), "changed": bool(earlier)})
        state = profile["state"] if profile else "registering"
        name = self._key.unlock(bytes(profile["name"]), f"accounts/{account}/name") if profile and profile["name"] else ""
        qualification = (self._key.unlock(bytes(profile["qualification"]), f"accounts/{account}/qualification")
                         if profile and profile["qualification"] else "")
        declaration = profile["declaration"] if profile else None
        needs = [notice["name"] for notice in notices if not notice["accepted"]]
        return {"state": state, "revision": profile["revision"] if profile else 0, "name": name, "declaration": declaration or "",
                "qualification": qualification, "notices": notices, "needs": needs,
                "complete": bool(name and declaration), "caution": CAUTION if declaration != "advocate" else ""}

    def allows(self, account: str, need: str) -> None:
        """Whether this account may do what a request needs: `reading` its own work, or `new` material and continuation. A person still
        registering may do neither; a changed notice or missing details stop only new material (F33)."""
        from nm.front_door.accounts import suspended
        from nm.front_door.closure import denied
        with self._database.reading() as db:
            if denied(db, account):
                raise Failure("access.not_yours")
            if suspended(db, account):
                raise Failure("access.suspended")
            standing = self._standing(db, account)
            has_allowance = db.execute("SELECT 1 FROM allowance WHERE account=?", (account,)).fetchone() is not None
        if standing["state"] != "active":
            raise Failure("access.terms_changed", kind="Registering")
        if need == "new" and (standing["needs"] or not standing["complete"]):
            raise Failure("access.terms_changed", kind="NoticeChanged" if standing["needs"] else "DetailsMissing")
        if need == "new" and not has_allowance:
            raise Failure("access.keeping_failed", kind="AllowanceProtection")

    # ---------------------------------------------------------------------------------------------------------------------- H51 ---

    def settle(self, account: str, *, operation: str, action: str, fields: dict[str, Any]) -> dict[str, Any]:
        """Register, accept or edit, once for each operation. The same operation again gives the same result; a changed one is refused.
        Editing never accepts a notice, and acceptance is only ever of the revision now current."""
        if not identifiers.is_identifier(operation, "request") or action not in ("register", "accept", "edit"):
            raise Failure("handover.refused", field="operation", problem="is not a known operation")
        given = self._checked(action, fields)
        digest = self._key.fingerprint("registration operation", account, action, json.dumps(given, sort_keys=True))
        purpose = f"accounts/{account}/operation/{operation}"
        now = clock.now()
        if self._refresh_settings and action in ("register", "accept"):
            with self._database.reading() as db:
                profile = db.execute("SELECT state FROM profile WHERE account=?", (account,)).fetchone()
                needs_current_setting = profile and profile[0] == "registering" and self._pending(db, account) is None
            if needs_current_setting:
                self._refresh_settings()

        def apply(db):
            from nm.front_door.accounts import suspended
            from nm.front_door.closure import denied
            if denied(db, account):
                raise Failure("access.not_yours")
            if suspended(db, account) and action != "edit":
                raise Failure("access.suspended")
            done = db.execute("SELECT account, digest, result FROM operation WHERE id = ?", (operation,)).fetchone()
            if done:
                if done["account"] != account or done["digest"] != digest:
                    raise Failure("handover.refused", kind="RequestConflict")
                return json.loads(self._key.unlock(bytes(done["result"]), purpose)), None, False
            pending = self._pending(db, account) if self._prepare_activation else None
            if self._prepare_activation:
                other = db.execute("SELECT account,digest FROM registration_pending WHERE operation=?", (operation,)).fetchone()
                if other and (other["account"] != account or other["digest"] != digest):
                    raise Failure("handover.refused", kind="RequestConflict")
            if pending and pending["operation"] == operation:
                if pending["digest"] != digest:
                    raise Failure("handover.refused", kind="RequestConflict")
                return None, pending, True
            if pending and action != "accept":
                raise Failure("access.keeping_failed", kind="RegistrationPending")
            profile = db.execute("SELECT state, revision FROM profile WHERE account = ?", (account,)).fetchone()
            # Registering: register, or accept one notice at a time. Active: accept, or edit the profile.
            registering = profile is not None and profile["state"] == "registering"
            if profile is None or (action == "register" and not registering) or (action == "edit" and registering):
                raise Failure("handover.refused", kind="WrongState")
            if action in ("register", "edit"):
                if given["expected"] != profile["revision"]:
                    raise Failure("handover.refused", kind="ProfileChanged")
                self._write_profile(db, account, given, profile["revision"] + 1, now)
            if action in ("register", "accept"):
                self._accept(db, account, given["accepted"], now)
            if registering and not pending:
                pending = self._activate(db, account, now, operation, digest)
                if pending:
                    return None, pending, True
            if pending:
                # A notice published while activation was pending needs its own explicit acceptance.
                # The original daily slot and grant operation remain reserved.
                result = self._save_receipt(db, account, operation, digest, clock.written(now))
                return result, pending, False
            return self._save_receipt(db, account, operation, digest, clock.written(now)), None, False
        result, pending, original = self._database.write(apply)
        if pending:
            if original:
                return self._finish_pending(account, pending)
            # Preserve this additional consent's exact receipt. The next standing read can complete the original grant.
            self.standing(account)
        return result

    def _save_receipt(self, db, account, operation, digest, made):
        result = {"standing": self._standing(db, account)}
        purpose = f"accounts/{account}/operation/{operation}"
        receipt = self._key.lock(json.dumps(result), purpose)
        db.execute("INSERT INTO operation VALUES (?, ?, ?, ?, ?)", (operation, account, digest, receipt, made))
        return result

    def _finish_pending(self, account, pending):
        # No accounts transaction spans the independently durable activation write.
        operation, digest, made, trial = (pending[name] for name in ("operation", "digest", "made", "trial"))
        original = json.loads(self._key.unlock(bytes(pending["registration"]), self._pending_purpose(account, operation)))
        with self._database.reading() as db:
            standing = self._standing(db, account)
            complete = standing["complete"] and not standing["needs"]
            if not complete:
                return {"standing": standing}
        receipt = self._prepare_activation(account, operation, digest, made, trial, original)

        def finish(db):
            done = db.execute("SELECT account,digest,result FROM operation WHERE id=?", (operation,)).fetchone()
            if done:
                if done["account"] != account or done["digest"] != digest:
                    raise Failure("handover.refused", kind="RequestConflict")
                return json.loads(self._key.unlock(bytes(done["result"]), f"accounts/{account}/operation/{operation}"))
            current = self._pending(db, account)
            if current is None or tuple(current)[:4] != (operation, digest, made, trial) or bytes(current["registration"]) != bytes(pending["registration"]):
                raise Failure("access.keeping_failed", kind="RegistrationPending")
            standing = self._standing(db, account)
            if standing["needs"] or not standing["complete"]:
                return {"standing": standing}
            self._apply_activation(db, account, receipt)
            db.execute("INSERT INTO activation VALUES (?,?)", (account, made))
            db.execute("UPDATE profile SET state='active' WHERE account=?", (account,))
            result = self._save_receipt(db, account, operation, digest, made)
            db.execute("DELETE FROM registration_pending WHERE account=? AND operation=?", (account, operation))
            return result
        return self._database.write(finish)

    def restore_pending(self, account, receipt):
        """Recreate an original known pending registration from its authenticated independent receipt."""
        payload = receipt.payload
        operation = receipt.operation.removeprefix("activation/")
        if not receipt.operation.startswith("activation/") or not identifiers.is_identifier(operation, "request") or payload.get("account") != account:
            raise Failure("access.keeping_failed", kind="RegistrationPosition")
        original = payload.get("registration")
        if not isinstance(original, dict) or set(original) != {"name", "declaration", "qualification", "revision", "acceptances"}:
            raise Failure("access.keeping_failed", kind="RegistrationPosition")
        try:
            made = clock.read(payload["made"])
            acceptance = {row["notice"]: row for row in original["acceptances"]}
            if (type(original["revision"]) is not int or original["revision"] < 1 or set(acceptance) != set(NOTICES)
                    or len(original["acceptances"]) != len(NOTICES)
                    or any(type(row["revision"]) is not int or row["revision"] < 1 or clock.read(row["at"]) > made for row in acceptance.values())):
                raise ValueError
            given = self._checked("register", {"name": original["name"], "declaration": original["declaration"],
                                               "qualification": original["qualification"], "expected": 0,
                                               "accepted": {name: row["revision"] for name, row in acceptance.items()}})
        except (ValueError, KeyError, TypeError, Failure):
            raise Failure("access.keeping_failed", kind="RegistrationPosition") from None
        locked = self._key.lock(json.dumps(original, sort_keys=True), self._pending_purpose(account, operation))

        def restore(db):
            if self._pending(db, account) is not None:
                return
            current = self._standing(db, account)
            if current["state"] != "registering" or current["revision"] > original["revision"]:
                raise Failure("access.keeping_failed", kind="RegistrationPosition")
            if current["revision"] == original["revision"] and any(current[key] != original[key] for key in ("name", "declaration", "qualification")):
                raise Failure("access.keeping_failed", kind="RegistrationPosition")
            for name, row in acceptance.items():
                if not db.execute("SELECT 1 FROM notice WHERE name=? AND revision=?", (name, row["revision"])).fetchone():
                    raise Failure("access.keeping_failed", kind="NoticePosition")
                previous = db.execute("SELECT at FROM acceptance WHERE account=? AND notice=? AND revision=?",
                                      (account, name, row["revision"])).fetchone()
                if previous and previous[0] != row["at"]:
                    raise Failure("access.keeping_failed", kind="RegistrationPosition")
                db.execute("INSERT INTO acceptance VALUES (?,?,?,?) ON CONFLICT DO NOTHING",
                           (account, name, row["revision"], row["at"]))
            self._write_profile(db, account, given, original["revision"], made)
            db.execute("INSERT INTO registration_pending VALUES (?,?,?,?,?,?)",
                       (account, operation, payload["digest"], payload["made"], payload["trial"], locked))
        self._database.write(restore)
        return self.standing(account)

    def _checked(self, action: str, fields: dict[str, Any]) -> dict[str, Any]:
        def text(name: str, longest: int, needed: bool) -> str:
            value = fields.get(name, "")
            if not isinstance(value, str) or len(value) > longest or (needed and not value.strip()) or re.search(r"[\x00-\x1f\x7f]", value):
                raise Failure("handover.refused", field=name, problem="is missing, too long or not plain words")
            try:
                value.encode("utf-8")
            except UnicodeError:
                raise Failure("handover.refused", field=name, problem="is not plain words") from None
            return value.strip()

        allowed = {"register": {"name", "declaration", "qualification", "accepted", "expected"},
                   "edit": {"name", "declaration", "qualification", "expected"}, "accept": {"accepted"}}[action]
        if not isinstance(fields, dict) or set(fields) - allowed:
            raise Failure("handover.refused", field="fields", problem="holds something NM does not ask for")
        given: dict[str, Any] = {}
        if action in ("register", "edit"):
            given["name"] = text("name", LONGEST_NAME, True)
            if fields.get("declaration") not in DECLARATIONS:
                raise Failure("handover.refused", field="declaration", problem="is not one of the statements offered")
            given["declaration"] = fields["declaration"]
            # A qualification is asked of someone who is not an advocate, and is never checked (FR-53).
            given["qualification"] = text("qualification", LONGEST_QUALIFICATION, False) if given["declaration"] == "other" else ""
            if type(fields.get("expected")) is not int:
                raise Failure("handover.refused", field="expected", problem="is not the profile revision")
            given["expected"] = fields["expected"]
        if action in ("register", "accept"):
            accepted = fields.get("accepted")
            # Registering may leave a notice unaccepted: the account then stays registering. Accepting must name one.
            if (not isinstance(accepted, dict) or (action == "accept" and not accepted) or set(accepted) - set(NOTICES)
                    or any(type(revision) is not int for revision in accepted.values())):
                raise Failure("handover.refused", field="accepted", problem="names no notice revision")
            given["accepted"] = dict(sorted(accepted.items()))
        return given

    def _write_profile(self, db, account: str, given: dict[str, Any], revision: int, now) -> None:
        name = self._key.lock(given["name"], f"accounts/{account}/name")
        qualification = self._key.lock(given["qualification"], f"accounts/{account}/qualification") if given["qualification"] else None
        db.execute("UPDATE profile SET name = ?, declaration = ?, qualification = ?, revision = ?, changed = ? WHERE account = ?",
                   (name, given["declaration"], qualification, revision, clock.written(now), account))

    def _accept(self, db, account: str, accepted: dict[str, int], now) -> None:
        current = current_notices(db)
        for name, revision in accepted.items():
            if current[name]["revision"] != revision:
                # The notice changed while it was being read: the page shows the current one, to be read and accepted again.
                raise Failure("access.terms_changed", kind="StaleNotice")
            db.execute("INSERT INTO acceptance VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING", (account, name, revision, clock.written(now)))

    def _activate(self, db, account: str, now, operation: str, digest: str):
        """Current notices, daily admission and the original trial decision commit together."""
        standing = self._standing(db, account)
        if standing["needs"] or not standing["complete"]:
            return
        if not self._eligible(db, now):
            raise Failure("access.joining_full", kind="DailyAllowance")
        if self._grant is not None:
            # An explicitly injected eligibility fixture has no external protection effect.
            if not self._grant(db, account, now):
                raise Failure("access.joining_full", kind="NotEligible")
            db.execute("INSERT INTO activation VALUES (?, ?)", (account, clock.written(now)))
            db.execute("UPDATE profile SET state = 'active' WHERE account = ?", (account,))
            return None
        if self._prepare_activation is not None:
            if self._apply_activation is None:
                raise Failure("access.keeping_failed", kind="AllowanceProtection")
            trial = read_settings(db)["trial"]
            original = {key: standing[key] for key in ("name", "declaration", "qualification", "revision")}
            original["acceptances"] = [{"notice": row["name"], "revision": row["revision"], "at": row["accepted"]} for row in standing["notices"]]
            locked = self._key.lock(json.dumps(original, sort_keys=True), self._pending_purpose(account, operation))
            db.execute("INSERT INTO registration_pending VALUES (?,?,?,?,?,?)", (account, operation, digest, clock.written(now), trial, locked))
            return self._pending(db, account)
        raise Failure("access.keeping_failed", kind="AllowanceProtection")

    def _eligible(self, db, now) -> bool:
        """The day's shared allowance across every way in is not used up. Whether joining is open was decided when the account was
        made: a person the owner named on a closed copy still finishes registering."""
        day = day_of(now)
        end = day_of(now + timedelta(days=1))
        joined = db.execute("SELECT count(*) AS joined FROM activation WHERE made >= ? AND made < ?", (day, end)).fetchone()["joined"]
        if self._prepare_activation:
            joined += db.execute("SELECT count(*) FROM registration_pending WHERE made >= ? AND made < ?", (day, end)).fetchone()[0]
        setting = read_settings(db)
        return joined < (setting["daily"] if setting["revision"] > 0 else JOINS_A_DAY)

    # ------------------------------------------------------------------------------------------------------------------ notices ---

    def notice_index(self) -> list[tuple[str, str, int, str]]:
        """Only public names, titles, revisions and dates, for signed-out readers too."""
        with self._database.reading() as db:
            versions = db.execute("SELECT name, revision, published FROM notice ORDER BY name, revision DESC").fetchall()
        if {version["name"] for version in versions} != set(NOTICES):
            raise Failure("store.version_unknown")
        return [(version["name"], NOTICES[version["name"]], version["revision"], version["published"]) for version in versions]

    def notice(self, name: str, revision: int) -> str:
        """The exact public text which was given this revision, even after a later publication."""
        if name not in NOTICES or type(revision) is not int or revision < 1:
            raise Failure("access.not_yours")
        with self._database.reading() as db:
            row = db.execute("SELECT published, summary, body FROM notice WHERE name = ? AND revision = ?",
                             (name, revision)).fetchone()
        if row is None:
            raise Failure("access.not_yours")
        return (f"{NOTICES[name]}\nRevision {revision} · Published {row['published']}\n"
                f"What changed: {row['summary']}\n\n"
                "Draft for synthetic use, awaiting professional review and qualification.\n\n"
                f"{row['body']}\n")

    def publish(self, name: str, summary: str, body: str) -> int:
        """Add the actual revised text and its change summary. Past versions are never overwritten."""
        if name not in NOTICES or not isinstance(summary, str) or not summary.strip() or len(summary) > LONGEST_SUMMARY:
            raise Failure("handover.refused", field="notice", problem="is not a notice with a summary of its change")
        if (not isinstance(body, str) or not body.strip() or len(body) > LONGEST_NOTICE
                or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", body)):
            raise Failure("handover.refused", field="text", problem="is missing, too long or not plain words")
        body = body.strip().replace("\r\n", "\n").replace("\r", "\n")
        now = clock.written(clock.now())

        def add(db):
            current = db.execute("SELECT revision, body FROM notice WHERE name = ? ORDER BY revision DESC LIMIT 1",
                                 (name,)).fetchone()
            if current["body"] == body:
                raise Failure("handover.refused", field="text", problem="has not changed")
            revision = current["revision"] + 1
            db.execute("INSERT INTO notice VALUES (?, ?, ?, ?, ?)", (name, revision, now, summary.strip(), body))
            return revision
        return self._database.write(add)
