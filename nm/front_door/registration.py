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

    def __init__(self, database, key: Key, grant: Callable[[Any, str, Any], bool] | None = None):
        # `grant` is where S26's eligibility and trial grant will be decided, inside the activation's own transaction. Until S26 there
        # is none, and an eligible account is granted nothing (pending integration at S26).
        self._database, self._key, self._grant = database, key, grant

    # ----------------------------------------------------------------------------------------------------------------- standing ---

    def standing(self, account: str) -> dict[str, Any]:
        with self._database.reading() as db:
            return self._standing(db, account)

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
        standing = self.standing(account)
        if standing["state"] != "active":
            raise Failure("access.terms_changed", kind="Registering")
        if need == "new" and (standing["needs"] or not standing["complete"]):
            raise Failure("access.terms_changed", kind="NoticeChanged" if standing["needs"] else "DetailsMissing")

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

        def apply(db):
            done = db.execute("SELECT account, digest, result FROM operation WHERE id = ?", (operation,)).fetchone()
            if done:
                if done["account"] != account or done["digest"] != digest:
                    raise Failure("handover.refused", kind="RequestConflict")
                return json.loads(self._key.unlock(bytes(done["result"]), purpose))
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
            if registering:
                self._activate(db, account, now)
            result = {"standing": self._standing(db, account)}
            receipt = self._key.lock(json.dumps(result), purpose)
            db.execute("INSERT INTO operation VALUES (?, ?, ?, ?, ?)", (operation, account, digest, receipt, clock.written(now)))
            return result
        return self._database.write(apply)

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

    def _activate(self, db, account: str, now) -> None:
        """Registering to active, in the one transaction that also counts the day's joins across every way in. The trial grant decided by
        S26 belongs in this same transaction; until then an eligible account is granted nothing here (pending integration at S26)."""
        standing = self._standing(db, account)
        if standing["needs"] or not standing["complete"]:
            return
        if not self._eligible(db, now):
            raise Failure("access.joining_full", kind="DailyAllowance")
        if self._grant is not None and not self._grant(db, account, now):
            # Held or refused by the eligibility decision: the account stays registering, and nothing of this activation is kept.
            raise Failure("access.joining_full", kind="NotEligible")
        db.execute("INSERT INTO activation VALUES (?, ?)", (account, clock.written(now)))
        db.execute("UPDATE profile SET state = 'active' WHERE account = ?", (account,))

    def _eligible(self, db, now) -> bool:
        """The day's shared allowance across every way in is not used up. Whether joining is open was decided when the account was
        made: a person the owner named on a closed copy still finishes registering."""
        day = day_of(now)
        joined = db.execute("SELECT count(*) AS joined FROM activation WHERE made >= ? AND made < ?",
                            (day, day_of(now + timedelta(days=1)))).fetchone()["joined"]
        return joined < JOINS_A_DAY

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
