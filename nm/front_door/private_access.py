"""S43. Private document continuity and one-use presentation authority (P2).

Independent positions are explicitly supplied by the synthetic installation.
No active session or reusable release secret is stored in a protected receipt.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from collections import OrderedDict
from contextlib import ExitStack, contextmanager, nullcontext
from dataclasses import dataclass, replace
from typing import Any

from nm.front_door.registration import CAUTION
from nm.records import FaultRegister
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import issue_exclusion, issue_exclusion_for_ref

TABLES = (
    """CREATE TABLE private_member (
       context TEXT PRIMARY KEY, generation INTEGER NOT NULL, document TEXT NOT NULL, clearance TEXT NOT NULL,
       account TEXT, session TEXT, state TEXT NOT NULL CHECK(state IN ('active','retired')),
       mode TEXT NOT NULL CHECK(mode IN ('workspace','profile')), position INTEGER NOT NULL) STRICT""",
    """CREATE TABLE private_retirement (
       context TEXT NOT NULL, generation INTEGER NOT NULL, document TEXT NOT NULL, clearance TEXT NOT NULL UNIQUE,
       at TEXT NOT NULL, PRIMARY KEY(context,generation)) STRICT""",
    """CREATE TABLE private_issue (
       id TEXT PRIMARY KEY, context TEXT NOT NULL, generation INTEGER NOT NULL, document TEXT NOT NULL,
       account TEXT NOT NULL, matter TEXT, digest BLOB NOT NULL, guard TEXT NOT NULL, matter_issue INTEGER NOT NULL CHECK(matter_issue IN (0,1)),
       at TEXT NOT NULL, consumed INTEGER NOT NULL CHECK(consumed IN (0,1)),
       revealed INTEGER NOT NULL CHECK(revealed IN (0,1)), confirmed INTEGER NOT NULL CHECK(confirmed IN (0,1))) STRICT""",
    """CREATE TABLE declaration_pending (
       account TEXT PRIMARY KEY, operation TEXT NOT NULL, declaration TEXT NOT NULL, expected INTEGER NOT NULL) STRICT""",
)
_TOKEN = re.compile(r"[A-Za-z0-9_-]{32,96}")


def _token(value: object) -> str:
    if not isinstance(value, str) or not _TOKEN.fullmatch(value):
        raise Failure("access.not_yours")
    return value


@dataclass(frozen=True)
class Member:
    context: str
    document: str
    generation: int
    account: str
    session: str
    mode: str
    confirmation: bool


@dataclass(frozen=True)
class Guard:
    member: Member
    declaration: str
    revision: int
    fault: int
    matter: str | None
    view: str | None
    position: str | None
    declaration_required: bool
    owner_kind: str | None = None
    owner_authority: str | None = None
    folder_issue: bool = False
    export_issue: bool = False
    feedback: str | None = None
    feedback_parent: str | None = None
    feedback_account: str | None = None
    owner_view: str | None = None
    owner_panel: str | None = None
    fault_member: str | None = None
    fault_position: str | None = None
    fault_presentation: str | None = None
    fault_notice: bool = False
    fault_active: bool = False
    def same_authority(self, other: Guard) -> bool:
        return replace(self, position=None, view=None if self.matter is None else self.view) == replace(other, position=None, view=None if other.matter is None else other.view)

    def differs_only_in_mode(self, other: Guard) -> bool:
        return (self.member.mode != other.member.mode
                and replace(self, member=replace(self.member, mode=other.member.mode)) == other)

    @property
    def caution(self) -> str:
        return CAUTION if self.declaration_required and self.declaration != "advocate" else ""

    @property
    def digest(self) -> str:
        fields = [self.member.context, self.member.document, self.member.generation,
                           self.member.account, self.member.session, self.member.mode, self.member.confirmation,
                           self.declaration, self.revision, self.fault, self.matter, self.view, self.position, self.declaration_required, self.owner_kind, self.owner_authority]
        if self.folder_issue:
            fields.append(True)
        if self.export_issue:
            fields.append('export')
        if self.feedback or self.owner_view:
            fields.extend([self.feedback,self.feedback_parent,self.feedback_account,self.owner_view,self.owner_panel])
        if self.fault_member:
            fields.extend([self.fault_member,self.fault_position,self.fault_presentation,self.fault_notice])
        text = json.dumps(fields, ensure_ascii=True, separators=(",", ":"))
        return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class MetadataGrant:
    """Volatile H62 grant. Losing it denies reveal and grants no clearance."""
    guard: Guard
    digest: str
    matter_issue: bool
    consumed: bool = False
    revealed: bool = False
    confirmed: bool = False

    def matches(self, member: Member) -> bool:
        return replace(self.guard.member, mode=member.mode) == member


class PrivateAccess:
    def __init__(self, accounts):
        self.accounts = accounts
        self.db, self.key, self.positions = accounts._database, accounts._key, accounts.positions
        self.lock = threading.RLock()
        self.faults = FaultRegister(self.positions,self.key,self.lock,authorize=self.owner_view_authority)
        self.metadata: OrderedDict[str, MetadataGrant] = OrderedDict()

    def exclusion(self, account: str):
        return issue_exclusion(self.key, account)

    def owner_exclusion(self):
        return issue_exclusion(self.key, "owner designation")

    def owner_grant(self, delivery: str) -> bool:
        with self.lock:
            grant = self.metadata.get(delivery)
            if grant:
                return bool(grant.guard.owner_kind)
            receipt = self.positions.read("private-issue/"+delivery) if self.positions else None
            return bool(receipt and receipt.payload.get("owner_kind"))

    @contextmanager
    def feedback_exclusion(self, account, parent=None):
        with ExitStack() as stack:
            for current in sorted({one for one in (account,parent) if one}):
                stack.enter_context(self.exclusion(current))
            yield

    def feedback_parent_open(self, account):
        """The contributor's reversible closure preparation also denies new feedback reads."""
        if self.positions is None or self.positions.read("account-denial/"+account) is not None:
            return False
        with self.db.reading() as db:
            return db.execute("SELECT 1 FROM account_closure WHERE account=? AND (phase IN ('frozen','accepted') "
                              "OR (phase='prepared' AND expires>?))",(account,clock.written(clock.now()))).fetchone() is None

    def fault_member(self,member):
        return self.key.fingerprint("fault recipient view",member.context,member.document,str(member.generation),member.account)

    def owner_view(self, member):
        if member.mode != "profile" or member.confirmation:
            raise Failure("access.not_yours")
        return self.key.fingerprint("owner view",member.context,member.document,str(member.generation),member.account,member.session)

    def owner_view_authority(self, proof, owner_view, *, expected_account=None, fresh=True):
        self.accounts.owner_authority(proof,fresh=fresh)
        with self.db.reading() as db:
            return self.owner_view_authority_in(db,proof,owner_view,expected_account=expected_account,fresh=fresh)

    def owner_view_authority_in(self, db, proof, owner_view, *, expected_account=None, fresh=True):
        authority = self.accounts.owner_authority_in(db,proof,fresh=fresh)
        rows = db.execute("SELECT * FROM private_member WHERE session=? AND state='active' AND mode='profile'",(proof,)).fetchall()
        for row in rows:
            member = Member(row["context"],row["document"],row["generation"],row["account"],proof,"profile",False)
            head = self.positions.read(self._scope(member.context)) if self.positions else None
            if ((expected_account is None or row["account"] == expected_account)
                    and head and head.sequence == row["position"] and head.payload.get("state") == "active"
                    and head.payload.get("document") == member.document and head.payload.get("generation") == member.generation
                    and head.payload.get("confirmation") is False and self.owner_view(member) == owner_view):
                self._ensure_open(member.account)
                return authority
        raise Failure("access.not_yours",kind="OwnerViewChanged")

    def _context(self, context: str) -> str:
        return self.key.fingerprint("private context", _token(context))

    def _document(self, document: str) -> str:
        return self.key.fingerprint("private document", _token(document))

    def _clearance(self, context: str, document: str, generation: int) -> str:
        return self.key.fingerprint("private clearance", context, document, str(generation))

    def _scope(self, context: str) -> str:
        return "private-membership/" + context

    def _binding(self, context: str, document: str, account: str, session: str) -> str:
        return self.key.fingerprint("private session membership", context, document, account, session)

    def account_reference(self, account: str) -> str:
        """Exact opaque reference for the same cross-process account mutex."""
        return self.key.fingerprint("issue exclusion", account)

    def _ensure_open(self, account: str) -> None:
        if self.positions is None:
            raise Failure("store.busy", kind="ProtectionUnavailable")
        if self.positions.read("account-denial/" + account) is not None:
            raise Failure("access.not_yours", kind="AccountClosed")

    def _active_payload(self, context, document, generation, account, session, confirmation):
        return {"state": "active", "document": document, "generation": generation,
                "binding": self._binding(context, document, account, session),
                "account_ref": self.account_reference(account), "confirmation": confirmation}

    def register(self, context: str, document: str, session: str | None, *, confirmation: bool = False) -> dict[str, Any]:
        account = self.accounts.who(session)
        if account is None:
            return {"signed_in": False}
        if self.positions is None or type(confirmation) is not bool:
            raise Failure("store.busy", kind="ProtectionUnavailable")
        context, document = self._context(context), self._document(document)
        session_mark = self.accounts._mark(session)
        with self.exclusion(account), self.lock:
            if self.accounts.who(session) != account:
                raise Failure("access.not_signed_in")
            self._ensure_open(account)
            head = self.positions.read(self._scope(context))
            with self.db.reading() as db:
                local = db.execute("SELECT * FROM private_member WHERE context=?", (context,)).fetchone()
            if head and head.payload["state"] == "active":
                generation = head.payload["generation"]
                if head.payload != self._active_payload(context, document, generation, account, session, confirmation):
                    raise Failure("store.busy", kind="PriorPrivateView")
                # Recovery of the exact register request after a lost response or local commit.
                if local and local["state"] == "active" and (local["document"], local["session"], local["position"]) != (
                        document, session_mark, head.sequence):
                    raise Failure("store.busy", kind="PositionChanged")
            else:
                if local and local["state"] == "active":
                    # Independent retirement with a missing local receipt is
                    # reconciled by the exact old retirement, not a new grant.
                    raise Failure("store.busy", kind="PositionChanged")
                if head:
                    if head.payload["state"] != "retired":
                        raise Failure("store.busy", kind="PositionChanged")
                    with self.db.reading() as db:
                        done = db.execute("SELECT 1 FROM private_retirement WHERE context=? AND generation=? AND document=?", (context, head.payload["generation"], head.payload["document"])).fetchone()
                    if done is None:
                        raise Failure("store.busy", kind="PositionChanged")
                generation = (head.payload["generation"] if head else 0) + 1
                payload = self._active_payload(context, document, generation, account, session, confirmation)
                head = self.positions.commit(self._scope(context), head.sequence if head else 0,
                                             f"register/{context}/{generation}/{document}", payload)
            clearance = self._clearance(context, document, generation)
            mark = self.key.fingerprint("retire", clearance)
            mode = "profile" if confirmation else "workspace"
            def keep(db):
                db.execute("INSERT INTO private_member VALUES (?,?,?,?,?,?,'active',?,?) "
                           "ON CONFLICT(context) DO UPDATE SET generation=excluded.generation,document=excluded.document,"
                           "clearance=excluded.clearance,account=excluded.account,session=excluded.session,"
                           "state='active',mode=CASE WHEN private_member.position=excluded.position THEN private_member.mode ELSE excluded.mode END,"
                           "position=excluded.position", (context, generation, document, mark, account, session_mark, mode, head.sequence))
            self.db.write(keep)
            return {"signed_in": True, "generation": generation, "clearance": clearance}

    def member(self, context: str, document: str, session: str | None) -> Member:
        if self.positions is None:
            raise Failure("store.busy", kind="ProtectionUnavailable")
        account = self.accounts.who(session)
        if account is None:
            raise Failure("access.not_signed_in")
        self._ensure_open(account)
        context, document = self._context(context), self._document(document)
        session_mark = self.accounts._mark(session)
        with self.db.reading() as db:
            row = db.execute("SELECT * FROM private_member WHERE context=?", (context,)).fetchone()
        head = self.positions.read(self._scope(context))
        if (row is None or row["state"] != "active" or row["document"] != document
                or row["session"] != session_mark or row["account"] != account or head is None
                or head.sequence != row["position"] or type(head.payload.get("confirmation")) is not bool
                or head.payload != self._active_payload(context, document, row["generation"], account, session, head.payload["confirmation"])):
            raise Failure("store.busy", kind="PriorPrivateView")
        return Member(context, document, row["generation"], account, session_mark, row["mode"], head.payload["confirmation"])

    def retire(self, context: str, document: str, generation: int, clearance: str) -> dict[str, Any]:
        """A clearing document needs no ordinary session; its exact receipt cannot clear a successor."""
        if self.positions is None or type(generation) is not int or generation < 1:
            raise Failure("access.not_yours")
        context, document = self._context(context), self._document(document)
        if _token(clearance) != self._clearance(context, document, generation):
            raise Failure("access.not_yours")
        mark = self.key.fingerprint("retire", clearance)
        head = self.positions.read(self._scope(context))
        reference = None
        if head and (head.payload["state"], head.payload["document"], head.payload["generation"]) == ("active", document, generation):
            reference = head.payload.get("account_ref")
            if reference is None and not head.payload.get("terminal"):
                raise Failure("store.busy", kind="PositionChanged")
        mutex = issue_exclusion_for_ref(reference) if reference else nullcontext()
        with mutex, self.lock:
            with self.db.reading() as db:
                prior = db.execute("SELECT * FROM private_retirement WHERE clearance=?", (mark,)).fetchone()
                row = db.execute("SELECT * FROM private_member WHERE context=?", (context,)).fetchone()
            if prior:
                if (prior["context"], prior["document"], prior["generation"]) != (context, document, generation):
                    raise Failure("access.not_yours")
                receipt = self.positions.replay(f"retire/{context}/{generation}/{document}")
                if receipt is None or receipt.scope != self._scope(context) or receipt.payload != {"state": "retired", "document": document, "generation": generation}:
                    raise Failure("store.busy", kind="PositionChanged")
                return {"retired": True, "generation": generation}
            head = self.positions.read(self._scope(context))
            if (head is None or head.payload["document"] != document or head.payload["generation"] != generation
                    or row and (row["document"], row["generation"]) != (document, generation)):
                raise Failure("access.not_yours")
            if head.payload["state"] == "active":
                if head.payload.get("account_ref") != reference and not head.payload.get("terminal"):
                    raise Failure("store.busy", kind="PositionChanged")
                head = self.positions.commit(self._scope(context), head.sequence,
                                             f"retire/{context}/{generation}/{document}",
                                             {"state": "retired", "document": document, "generation": generation})
            if head.payload["state"] != "retired":
                raise Failure("store.busy")
            def confirm(db):
                db.execute("UPDATE private_member SET account=NULL,session=NULL,state='retired',position=? "
                           "WHERE context=? AND generation=? AND document=?", (head.sequence, context, generation, document))
                db.execute("INSERT INTO private_retirement VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING",
                           (context, generation, document, mark, clock.written(clock.now())))
            self.db.write(confirm)
            for delivery, grant in tuple(self.metadata.items()):
                if (grant.guard.member.context, grant.guard.member.generation) == (context, generation):
                    self.metadata.pop(delivery)
            return {"retired": True, "generation": generation}

    def reconciled(self, context: str, document: str, generation: int) -> dict[str, Any]:
        """A surviving worker may recognise only a previously committed exact retirement."""
        if self.positions is None or type(generation) is not int or generation < 1:
            raise Failure("access.not_yours")
        context, document = self._context(context), self._document(document)
        with self.lock:
            with self.db.reading() as db:
                local = db.execute("SELECT 1 FROM private_retirement WHERE context=? AND generation=? AND document=?",
                                   (context, generation, document)).fetchone()
            receipt = self.positions.replay(f"retire/{context}/{generation}/{document}")
            if (local is None or receipt is None or receipt.scope != self._scope(context)
                    or receipt.payload != {"state": "retired", "document": document, "generation": generation}):
                return {"retired": False}
        return {"retired": True, "generation": generation}

    def mode(self, context: str, document: str, session: str, mode: str) -> None:
        if mode not in ("workspace", "profile"):
            raise Failure("handover.refused")
        member = self.member(context, document, session)
        with self.exclusion(member.account), self.lock:
            member = self.member(context, document, session)
            if mode == "workspace":
                if member.confirmation:
                    raise Failure("access.not_yours")
                self.faults.assess()
            self.db.write(lambda db: db.execute("UPDATE private_member SET mode=? WHERE context=? AND generation=? AND document=?",
                                                (mode, member.context, member.generation, member.document)))

    def require_feedback_drained(self, account, matter=None):
        if self.positions is None:
            raise Failure("store.busy",kind="ProtectionUnavailable")
        for issue in self.positions.heads("private-issue/"):
            payload = issue.payload
            if payload.get("feedback_account") != account or (matter and payload.get("matter") != matter):
                continue
            outcome = self.positions.read("private-issue-outcome/"+issue.scope.removeprefix("private-issue/"))
            if outcome and outcome.payload.get("state") == "unsent":
                continue
            member = payload["member"]
            with self.db.reading() as db:
                retired = db.execute("SELECT 1 FROM private_retirement WHERE context=? AND generation=? AND document=?",
                                     (member["context"],member["generation"],member["document"])).fetchone()
            head = self.positions.read(self._scope(member["context"]))
            if not retired or head is None or (head.payload.get("state") == "active" and
                    head.payload.get("generation") == member["generation"] and head.payload.get("document") == member["document"]):
                raise Failure("store.busy",kind="PrivateDrainPending")

    def require_drained(self, account: str, permitted: Member | None = None) -> None:
        """Caller retains the account exclusion through the later freeze.

        Conservatively drain every account context, including list and profile
        projections. Only an exact new confirmation-only document can remain.
        """
        with self.exclusion(account), self.lock:
            self._ensure_open(account)
            reference = self.account_reference(account)
            expected = None
            if permitted:
                if permitted.account != account or not permitted.confirmation or permitted.mode != "profile":
                    raise Failure("store.busy", kind="PrivateDrainPending")
                expected = {"context": permitted.context, "document": permitted.document, "generation": permitted.generation}
                for issue in self.positions.heads("private-issue/"):
                    if issue.payload.get("account") == account and (issue.payload.get("member") == expected or "member" not in issue.payload):
                        raise Failure("store.busy", kind="PrivateDrainPending")
                for grant in self.metadata.values():
                    if grant.matches(permitted) and grant.matter_issue:
                        raise Failure("store.busy", kind="PrivateDrainPending")
            with self.db.reading() as db:
                local = {row["context"]: dict(row) for row in db.execute(
                    "SELECT * FROM private_member WHERE account=? AND state='active'", (account,))}
            for head in self.positions.heads("private-membership/"):
                payload = head.payload
                if payload.get("state") == "retired":
                    # The prior account-bearing record is protected history;
                    # the current head and local acknowledgement are anonymous.
                    prior = next((item for item in reversed(self.positions.history(head.scope))
                                  if item.payload.get("state") == "active" and item.payload.get("generation") == payload.get("generation")
                                  and item.payload.get("document") == payload.get("document")), None)
                    if prior and prior.payload.get("account_ref") == reference:
                        context = head.scope.removeprefix("private-membership/")
                        with self.db.reading() as db:
                            cleared = db.execute("SELECT 1 FROM private_retirement WHERE context=? AND generation=? AND document=?",
                                                 (context, payload["generation"], payload["document"])).fetchone()
                        if cleared is None:
                            raise Failure("store.busy", kind="PrivateDrainPending")
                    continue
                if payload.get("state") != "active":
                    raise Failure("store.busy", kind="PrivateDrainPending")
                if payload.get("terminal") is True and "account_ref" not in payload:
                    continue
                found = payload.get("account_ref")
                if not isinstance(found, str):
                    raise Failure("store.busy", kind="PrivateDrainPending")
                if found != reference:
                    continue
                context = head.scope.removeprefix("private-membership/")
                row = local.pop(context, None)
                if (not permitted or expected != {"context": context, "document": payload.get("document"), "generation": payload.get("generation")}
                        or payload.get("confirmation") is not True or row is None
                        or (row["document"], row["generation"], row["session"], row["mode"], row["position"]) != (
                            permitted.document, permitted.generation, permitted.session, "profile", head.sequence)):
                    raise Failure("store.busy", kind="PrivateDrainPending")
                expected = None
            if expected is not None or local:
                raise Failure("store.busy", kind="PrivateDrainPending")

    def dispose_terminal(self, receipt) -> None:
        """Apply a verified S18 denial. The caller retains its account exclusion."""
        payload = receipt.payload
        if payload.get("kind") == "matter":
            account, matter = payload["account"], payload["matter"]
        elif payload.get("kind") == "account_close":
            account, matter = payload["access"]["account"], None
        else:
            raise Failure("handover.refused")
        with self.exclusion(account), self.lock:
            if self.positions is None:
                raise Failure("store.busy", kind="ProtectionUnavailable")
            feedback_issues = [one.scope.removeprefix("private-issue/") for one in self.positions.heads("private-issue/")
                               if one.payload.get("feedback_account") == account and (matter is None or one.payload.get("matter") == matter)]
            self.positions.dispose_private(receipt, self.account_reference(account))
            if feedback_issues:
                self.db.write(lambda db: db.executemany("DELETE FROM private_issue WHERE id=?",((one,) for one in feedback_issues)))
            for delivery, grant in tuple(self.metadata.items()):
                if grant.guard.member.account == account:
                    self.metadata.pop(delivery)
            if matter:
                self.db.write(lambda db: db.execute("DELETE FROM private_issue WHERE matter=?", (matter,)))
                return
            with self.db.reading() as db:
                active = db.execute("SELECT * FROM private_member WHERE account=? AND state='active'", (account,)).fetchall()
            anonymous = []
            for row in active:
                head = self.positions.read(self._scope(row["context"]))
                exact = {"state": "active", "terminal": True, "document": row["document"], "generation": row["generation"]}
                retired = {"state": "retired", "document": row["document"], "generation": row["generation"]}
                if head is not None and head.payload in (exact, retired):
                    anonymous.append((head.payload["state"], head.sequence, row))
                    continue
                # A restored account row may predate another account's now
                # active successor in the same context. Reconcile only the
                # exact older anonymous receipt, never the successor's head.
                earlier = self.positions.replay(f"retire/{row['context']}/{row['generation']}/{row['document']}")
                if (earlier is None or earlier.scope != self._scope(row["context"]) or earlier.payload != retired):
                    raise Failure("store.busy", kind="PrivateDrainPending")
                anonymous.append(("retired", earlier.sequence, row))
            def remove(db):
                db.execute("DELETE FROM private_issue WHERE account=?", (account,))
                db.execute("DELETE FROM declaration_pending WHERE account=?", (account,))
                for state, sequence, row in anonymous:
                    db.execute("UPDATE private_member SET account=NULL,session=NULL,state=?,position=? WHERE context=? AND generation=?",
                               (state, sequence, row["context"], row["generation"]))
                    if state == "retired":
                        db.execute("INSERT INTO private_retirement VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING",
                                   (row["context"], row["generation"], row["document"], row["clearance"], clock.written(clock.now())))
            self.db.write(remove)

    def _pending_matter_issues(self):
        with self.db.reading() as db:
            pending = {(row["account"], row["matter"]) for row in db.execute(
                "SELECT DISTINCT account,matter FROM private_issue WHERE matter IS NOT NULL")}
        for prefix in ("private-issue/", "private-issue-outcome/"):
            for item in self.positions.heads(prefix):
                if item.payload.get("matter") is not None:
                    pending.add((item.payload.get("feedback_account") or item.payload.get("account"), item.payload["matter"]))
        return pending

    def reconcile_matter(self, receipt) -> None:
        account, matter = receipt.payload["account"], receipt.payload["matter"]
        if (account, matter) in self._pending_matter_issues():
            self.dispose_terminal(receipt)

    def reconcile_matter_terminals(self) -> None:
        if self.positions is None:
            return
        pending = self._pending_matter_issues()
        if not pending:
            return
        for receipt in self.positions.heads("matter-denial/"):
            if (receipt.payload["account"], receipt.payload["matter"]) in pending:
                self.dispose_terminal(receipt)

    def guard(self, context: str, document: str, session: str, *, matter: str | None = None,
              view: str | None = None, position: str | None = None, matter_issue: bool = False,
              declaration_required: bool = False, owner_kind: str | None = None, owner_authority: str | None = None,
              folder_issue: bool = False, export_issue: bool = False) -> Guard:
        member = self.member(context, document, session)
        standing = self.accounts.registration.standing(member.account)
        declaration = standing["declaration"]
        fault = 0
        fault_active = False
        if matter_issue:
            if member.mode != "workspace":
                raise Failure("store.busy", kind="PrivateModeChanged")
            if declaration_required and declaration not in ("advocate", "other", "none"):
                raise Failure("store.busy", kind="DeclarationUnavailable")
            with self.db.reading() as db:
                pending = db.execute("SELECT 1 FROM declaration_pending WHERE account=?", (member.account,)).fetchone()
            if pending:
                raise Failure("store.busy", kind="DeclarationUnavailable")
            if declaration_required:
                try:
                    position_of_declaration = self.positions.read("effective-declaration/" + member.account)
                except Failure as error:
                    raise Failure("store.busy", kind="DeclarationUnavailable") from error
                if position_of_declaration and (position_of_declaration.payload["declaration"] != declaration
                        or standing["revision"] <= position_of_declaration.payload["expected"]):
                    raise Failure("store.busy", kind="DeclarationUnavailable")
            register = self.faults.read()
            fault = register["epoch"]
            fault_active = bool(register["faults"])
        return Guard(member, declaration, standing["revision"], fault, matter, view, position, declaration_required,
                     owner_kind, owner_authority, folder_issue, export_issue, fault_active=fault_active)

    def prepare_declaration(self, account: str, operation: str, fields: dict[str, Any]) -> None:
        """An edit cannot cross an outstanding workspace view; other devices must retire first."""
        if not identifiers.is_identifier(operation, "request"):
            raise Failure("handover.refused", field="operation", problem="is not a known operation")
        given = self.accounts.registration._checked("edit", fields)
        declaration, expected = given["declaration"], given["expected"]
        with self.db.reading() as db:
            previous = db.execute("SELECT 1 FROM operation WHERE id=?", (operation,)).fetchone()
        if previous:
            # Only the registration owner validates and returns its exact
            # previous operation. A replay never prepares a new declaration.
            return
        standing = self.accounts.registration.standing(account)
        if standing["state"] != "active":
            raise Failure("handover.refused", kind="WrongState")
        if expected != standing["revision"]:
            raise Failure("handover.refused", kind="ProfileChanged")
        if declaration == standing["declaration"]:
            return
        if self.positions is None:
            raise Failure("store.busy", kind="DeclarationUnavailable")
        def pending(db):
            old = db.execute("SELECT * FROM declaration_pending WHERE account=?", (account,)).fetchone()
            if old and (old["operation"], old["declaration"], old["expected"]) != (operation, declaration, expected):
                raise Failure("store.busy", kind="DeclarationUnavailable")
            db.execute("INSERT INTO declaration_pending VALUES (?,?,?,?) ON CONFLICT DO NOTHING",
                       (account, operation, declaration, expected))
            return db.execute("SELECT 1 FROM private_member WHERE account=? AND state='active' AND mode='workspace'", (account,)).fetchone()
        if self.db.write(pending):
            raise Failure("store.busy", kind="DeclarationUnavailable")
        scope = "effective-declaration/" + account
        prior = self.positions.replay("declaration/" + operation)
        payload = {"declaration": declaration, "expected": expected}
        if prior:
            if (prior.scope, prior.payload) != (scope, payload):
                raise Failure("handover.refused")
        else:
            head = self.positions.read(scope)
            self.positions.commit(scope, head.sequence if head else 0, "declaration/" + operation, payload)

    def finish_declaration(self, account: str, operation: str) -> None:
        self.db.write(lambda db: db.execute("DELETE FROM declaration_pending WHERE account=? AND operation=?", (account, operation)))

    def prepare_issue(self, guard: Guard, payload: bytes, matter_issue: bool, delivery: str,
                      manifest: dict[str, Any], content_issue: bool) -> str:
        """H73 substitute first, then a local H63 witness. The P5 owner receives the matter payload separately."""
        if guard.member.confirmation and (matter_issue or content_issue):
            raise Failure("access.not_yours")
        digest = hashlib.sha256(payload).hexdigest()
        if not content_issue:
            with self.exclusion(guard.member.account), self.lock:
                self._ensure_open(guard.member.account)
                self.metadata[delivery] = MetadataGrant(guard, digest, matter_issue)
                if len(self.metadata) > 1024:
                    self.metadata.popitem(last=False)
            return ""
        evidence = {"guard": guard.digest, "digest": self.key.fingerprint("exact delivery", delivery, digest), "caution": guard.caution if matter_issue else "",
                    "matter": guard.feedback_parent or guard.matter, "view": guard.view, "position": guard.position, "account": guard.member.account,
                    "rendition": manifest, "requires_declaration": guard.declaration_required, "owner_kind": guard.owner_kind,
                    "member": {"context": guard.member.context, "document": guard.member.document, "generation": guard.member.generation},
                    "issued_at":clock.written(clock.now())}
        if guard.feedback:
            evidence.update(feedback=guard.feedback,feedback_account=guard.feedback_account,owner_view=guard.owner_view)
        if guard.fault_notice:
            evidence.update(fault_notice=True,fault_member=guard.fault_member,fault_presentation=guard.fault_presentation)
        if guard.folder_issue:
            evidence["folder_issue"] = True
        if guard.export_issue:
            evidence["export_issue"] = True
        receipt = self.positions.commit("private-issue/" + delivery, 0, "issue/" + delivery, evidence)
        if receipt.payload != evidence:
            raise Failure("store.busy")
        with self.feedback_exclusion(guard.member.account,guard.feedback_account), self.lock:
            self._ensure_open(guard.member.account)
            if (parent := guard.feedback_parent or guard.matter) and self.positions.read("matter-denial/" + parent) is not None:
                raise Failure("access.not_yours")
            if self.positions.replay("issue/" + delivery) != receipt:
                raise Failure("store.busy")
            member = guard.member
            self.db.write(lambda db: db.execute(
                "INSERT INTO private_issue VALUES (?,?,?,?,?,?,?,?,?,?,0,0,0)",
                (delivery, member.context, member.generation, member.document, member.account, guard.feedback_parent or guard.matter,
                 self.key.lock(digest, f"private issue/{delivery}/digest"), guard.digest,
                 int(matter_issue), clock.written(clock.now()))))
        return receipt.payload["digest"]

    def consume(self, delivery: str, guard: Guard) -> None:
        grant = self.metadata.get(delivery)
        if grant:
            if grant.guard.digest != guard.digest or grant.consumed:
                raise Failure("access.not_yours")
            grant.consumed = True
            return
        if self.positions.read("private-issue-outcome/" + delivery) is not None:
            raise Failure("access.not_yours")
        def consume(db):
            row = db.execute("SELECT * FROM private_issue WHERE id=?", (delivery,)).fetchone()
            if row is None or row["guard"] != guard.digest or row["consumed"]:
                raise Failure("access.not_yours")
            db.execute("UPDATE private_issue SET consumed=1 WHERE id=?", (delivery,))
        self.db.write(consume)

    def mark_unsent(self, delivery: str, guard: Guard) -> None:
        row, protected = self.issue(delivery, guard.member)
        if not row["content_issue"] or row["guard"] != guard.digest or row["consumed"] or row["revealed"]:
            raise Failure("access.not_yours")
        self.positions.commit("private-issue-outcome/" + delivery, 0, "unsent/" + delivery,
                              {"state": "unsent", "guard": row["guard"], "digest": protected["digest"],
                               "account": guard.member.account, "matter": protected["matter"], "issued_at": row["at"],
                               **({"feedback_account":protected["feedback_account"]} if protected.get("feedback_account") else {})})

    def reveal(self, delivery: str, guard: Guard) -> str:
        grant = self.metadata.get(delivery)
        if grant:
            if grant.guard.digest != guard.digest or not grant.consumed:
                raise Failure("access.not_yours")
            grant.revealed = True
            return grant.digest
        def reveal(db):
            row = db.execute("SELECT * FROM private_issue WHERE id=?", (delivery,)).fetchone()
            if row is None or row["guard"] != guard.digest or not row["consumed"]:
                raise Failure("access.not_yours")
            db.execute("UPDATE private_issue SET revealed=1 WHERE id=?", (delivery,))
            return self.key.unlock(row["digest"], f"private issue/{delivery}/digest")
        return self.db.write(reveal)

    def acknowledge(self, delivery: str, member: Member, protected: dict[str, Any]) -> None:
        grant = self.metadata.get(delivery)
        if grant:
            if not grant.matches(member) or not grant.revealed:
                raise Failure("access.not_yours")
            grant.confirmed = True
            return
        with self.db.reading() as db:
            row = db.execute("SELECT * FROM private_issue WHERE id=?", (delivery,)).fetchone()
        if row is None or (row["context"], row["generation"], row["document"], row["account"]) != (
                member.context, member.generation, member.document, member.account) or not row["revealed"]:
            raise Failure("access.not_yours")
        self.positions.commit("private-issue-outcome/" + delivery, 0, "confirm/" + delivery,
                              {"state": "confirmed", "guard": row["guard"], "digest": protected["digest"],
                               "account": member.account, "matter": protected["matter"], "issued_at": row["at"],
                               **({"feedback_account":protected["feedback_account"]} if protected.get("feedback_account") else {})})
        self.db.write(lambda db: db.execute("UPDATE private_issue SET confirmed=1 WHERE id=?", (delivery,)))

    def issue(self, delivery: str, member: Member):
        grant = self.metadata.get(delivery)
        if grant:
            if not grant.matches(member):
                raise Failure("access.not_yours")
            return ({"matter_issue": grant.matter_issue, "content_issue": False, "guard": grant.guard.digest},
                    {"matter": grant.guard.matter, "view": grant.guard.view, "requires_declaration": grant.guard.declaration_required,
                     "owner_kind": grant.guard.owner_kind, "folder_issue": grant.guard.folder_issue,
                     "owner_panel":grant.guard.owner_panel,"fault_notice":grant.guard.fault_notice})
        with self.db.reading() as db:
            row = db.execute("SELECT * FROM private_issue WHERE id=?", (delivery,)).fetchone()
        if row is None or (row["context"], row["generation"], row["document"], row["account"]) != (
                member.context, member.generation, member.document, member.account):
            raise Failure("access.not_yours")
        receipt = self.positions.replay("issue/" + delivery)
        if (receipt is None or receipt.payload["guard"] != row["guard"] or receipt.payload["matter"] != row["matter"]
                or receipt.payload.get("member") != {"context": row["context"], "document": row["document"], "generation": row["generation"]}
                or receipt.payload["digest"] != self.key.fingerprint("exact delivery", delivery, self.key.unlock(row["digest"], f"private issue/{delivery}/digest"))):
            raise Failure("store.busy")
        return dict(row) | {"content_issue": True}, receipt.payload
