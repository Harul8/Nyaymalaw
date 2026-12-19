"""Disposable independent position witness for offline rehearsal.

The caller explicitly supplies a separate store and key. The interface makes
no actual H73 destination or live protection claim.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nm.shared import clock
from nm.shared.database import Database, Shape, create
from nm.shared.failures import Failure
from nm.shared.locking import Key

SHAPE = Shape("protected_positions", 1, """
CREATE TABLE position (
  scope TEXT NOT NULL, sequence INTEGER NOT NULL, operation TEXT NOT NULL UNIQUE,
  digest TEXT NOT NULL, payload BLOB NOT NULL, PRIMARY KEY(scope,sequence)) STRICT;
""")


@dataclass(frozen=True)
class Position:
    scope: str
    sequence: int
    operation: str
    payload: dict[str, Any]


class Positions:
    """A keyed, independently durable sequence per opaque named scope, with operation replay."""

    def __init__(self, file: Path, key: Key):
        self._db = Database(file, SHAPE, key=key)
        self._key = key

    @classmethod
    def make(cls, file: Path, key: Key) -> Positions:
        create(file, SHAPE, key)
        return cls(file, key)

    def close(self) -> None:
        self._db.close()

    def _purpose(self, scope: str, sequence: int, operation: str) -> str:
        return f"positions/{scope}/{sequence}/{operation}"

    def _position(self, row) -> Position | None:
        if row is None:
            return None
        scope, sequence, operation = (row[name] for name in ("scope", "sequence", "operation"))
        plain = self._key.unlock(bytes(row["payload"]), self._purpose(scope, sequence, operation))
        digest = self._key.fingerprint("protected position", scope, str(sequence), operation, plain)
        if row["digest"] != digest:
            raise Failure("store.file_damaged")
        return Position(scope, sequence, operation, json.loads(plain))

    def read(self, scope: str) -> Position | None:
        with self._db.reading() as db:
            return self._position(db.execute("SELECT * FROM position WHERE scope=? ORDER BY sequence DESC LIMIT 1", (scope,)).fetchone())

    def replay(self, operation: str) -> Position | None:
        with self._db.reading() as db:
            return self._position(db.execute("SELECT * FROM position WHERE operation=?", (operation,)).fetchone())

    def history(self, scope: str, after: int = 0) -> tuple[Position, ...]:
        with self._db.reading() as db:
            return tuple(self._position(row) for row in
                         db.execute("SELECT * FROM position WHERE scope=? AND sequence>? ORDER BY sequence", (scope, after)))

    def heads(self, prefix: str) -> tuple[Position, ...]:
        with self._db.reading() as db:
            return tuple(self._position(row) for row in db.execute(
                "SELECT p.* FROM position p WHERE substr(p.scope,1,?)=? AND p.sequence=(SELECT MAX(q.sequence) FROM position q WHERE q.scope=p.scope) ORDER BY p.scope", (len(prefix), prefix)))

    def _index_issue(self,db,issue):
        account=issue.payload.get("account")
        if not isinstance(account,str):
            raise Failure("store.file_damaged")
        delivery=issue.scope.removeprefix("private-issue/")
        scope="private-recipient/"+account+"/"+delivery
        if db.execute("SELECT 1 FROM position WHERE scope=?",(scope,)).fetchone():
            return
        operation=self._key.fingerprint("recipient issue index",scope)
        plain=json.dumps({"delivery":delivery},sort_keys=True,separators=(",",":"))
        digest=self._key.fingerprint("protected position",scope,"1",operation,plain)
        db.execute("INSERT INTO position VALUES (?,?,?,?,?)",(scope,1,operation,digest,self._key.lock(plain,self._purpose(scope,1,operation))))

    def _ensure_recipient_index(self):
        if self.read("private-recipient-index") is None:
            def backfill(db):
                if db.execute("SELECT 1 FROM position WHERE scope='private-recipient-index'").fetchone():
                    return
                for row in db.execute("SELECT * FROM position WHERE substr(scope,1,14)='private-issue/'").fetchall():
                    self._index_issue(db,self._position(row))
                scope="private-recipient-index"; operation="recipient-index-v1"; plain='{"complete":true}'
                digest=self._key.fingerprint("protected position",scope,"1",operation,plain)
                db.execute("INSERT INTO position VALUES (?,?,?,?,?)",(scope,1,operation,digest,self._key.lock(plain,self._purpose(scope,1,operation))))
            self._db.write(backfill)

    def recipient_position(self,account):
        self._ensure_recipient_index()
        prefix="private-recipient/"+account+"/"
        with self._db.reading() as db:
            count=db.execute("SELECT count(*) FROM position WHERE scope>=? AND scope<?",(prefix,prefix+"~")).fetchone()[0]
        mark=self.read("private-copy-position/"+account)
        return (mark.sequence if mark else 0,count)

    def _advance_copy_position(self,db,scope,payload):
        account=payload.get("account")
        delivery=scope.split("/",1)[1]
        issue=self._position(db.execute("SELECT * FROM position WHERE scope=?",("private-issue/"+delivery,)).fetchone())
        gate=self._position(db.execute("SELECT * FROM position WHERE scope='private-fault-gate' ORDER BY sequence DESC LIMIT 1").fetchone())
        if issue and gate and gate.payload.get("state")=="active" and issue.payload.get("rendition",{}).get("fault_checked_epoch",0)>=gate.sequence:
            return
        self._advance_fault_mark(db,"private-copy-position/"+account)
        self._advance_fault_mark(db,"fault-impact-position")

    def _advance_fault_mark(self,db,scope):
        previous=self._position(db.execute("SELECT * FROM position WHERE scope=? ORDER BY sequence DESC LIMIT 1",(scope,)).fetchone())
        sequence=previous.sequence+1 if previous else 1
        operation=self._key.fingerprint("copy change",scope,str(sequence))
        plain=json.dumps({"position":sequence},separators=(",",":"))
        digest=self._key.fingerprint("protected position",scope,str(sequence),operation,plain)
        db.execute("INSERT INTO position VALUES (?,?,?,?,?)",(scope,sequence,operation,digest,self._key.lock(plain,self._purpose(scope,sequence,operation))))
        db.execute("DELETE FROM position WHERE scope=? AND sequence<?",(scope,sequence))

    def recipient_issues(self,account):
        """One-time protected legacy backfill, then indexed exact account reads."""
        self._ensure_recipient_index()
        results=[]
        prefix="private-recipient/"+account+"/"
        with self._db.reading() as db:
            items=[self._position(row) for row in db.execute("SELECT * FROM position WHERE scope>=? AND scope<? ORDER BY scope",(prefix,prefix+"~"))]
        for item in items:
            issue=self.read("private-issue/"+item.payload["delivery"])
            if issue is None or issue.payload.get("account")!=account:
                raise Failure("store.file_damaged")
            results.append(issue)
        return tuple(results)

    def retire_closed_account(self, receipt: Position) -> bool:
        """Only a verified combined receipt permits replacement with an anonymous expiring mark."""
        def retire(db):
            stored = self._position(db.execute("SELECT * FROM position WHERE scope=? AND sequence=?", (receipt.scope,receipt.sequence)).fetchone())
            if stored != receipt or not receipt.scope.startswith("account-denial/") or receipt.payload.get("kind") != "account_close":
                raise Failure("store.file_damaged")
            access = receipt.payload["access"]
            account, mark = access["account"], access["trial"]
            current_mark = False
            if mark:
                scope = "trial/" + mark["mark"]
                head = self._position(db.execute("SELECT * FROM position WHERE scope=? ORDER BY sequence DESC LIMIT 1", (scope,)).fetchone())
                anonymous = {"version": mark["version"], "expires": mark["expires"]}
                if head and head.payload == anonymous:
                    current_mark = clock.read(mark["expires"]) > clock.now()
                elif head and (head.payload.get("account"), head.payload.get("grant")) == (account, mark["grant"]):
                    sequence = head.sequence + 1
                    operation = self._key.fingerprint("anonymous trial closure", mark["mark"], mark["expires"])
                    plain = json.dumps(anonymous, sort_keys=True, separators=(",", ":"))
                    digest = self._key.fingerprint("protected position", scope, str(sequence), operation, plain)
                    locked = self._key.lock(plain, self._purpose(scope, sequence, operation))
                    db.execute("INSERT INTO position VALUES (?,?,?,?,?)", (scope, sequence, operation, digest, locked))
                    db.execute("DELETE FROM position WHERE scope=? AND sequence<?", (scope, sequence))
                    current_mark = clock.read(mark["expires"]) > clock.now()
                elif clock.read(mark["expires"]) > clock.now():
                    raise Failure("store.file_damaged")
            for scope in ("account-security/"+account, "allowance/"+account, "activation/"+account):
                db.execute("DELETE FROM position WHERE scope=?", (scope,))
            return current_mark
        return self._db.write(retire)

    def dispose_private(self, receipt: Position, account_ref: str) -> None:
        """Verified terminal deletion removes private issues and account linkage.

        Preserve exact anonymous retirements and any still unresolved document
        barrier. The supplied keyed account reference comes from P2's owning
        key and uses the same account exclusion as admission and first write.
        """
        if len(account_ref) != 64 or any(one not in "0123456789abcdef" for one in account_ref):
            raise Failure("handover.refused")
        payload = receipt.payload
        if payload.get("kind") == "matter":
            account, matter = payload["account"], payload["matter"]
            expected_scope = "matter-denial/" + matter
        elif payload.get("kind") == "account_close":
            account, matter = payload["access"]["account"], None
            expected_scope = "account-denial/" + account
        else:
            raise Failure("handover.refused")
        if receipt.scope != expected_scope:
            raise Failure("handover.refused")

        def remove(db):
            stored = self._position(db.execute("SELECT * FROM position WHERE scope=? AND sequence=?",
                                               (receipt.scope, receipt.sequence)).fetchone())
            if stored != receipt:
                raise Failure("store.file_damaged")
            for prefix in ("private-issue/", "private-issue-outcome/"):
                for raw in db.execute("SELECT * FROM position WHERE substr(scope,1,?)=?", (len(prefix), prefix)).fetchall():
                    item = self._position(raw)
                    if ((item.payload.get("account") == account or item.payload.get("feedback_account") == account)
                            and (matter is None or item.payload.get("matter") == matter)):
                        if prefix=="private-issue/":
                            delivery=item.scope.removeprefix(prefix)
                            db.execute("DELETE FROM position WHERE scope=?",("private-recipient/"+item.payload["account"]+"/"+delivery,))
                        db.execute("DELETE FROM position WHERE scope=? AND sequence=?", (item.scope, item.sequence))
            for prefix in ("fault-notice/"+account+"/","fault-ack/"+account+"/","fault-presentation/"+account+"/","fault-entry/"+account):
                for raw in db.execute("SELECT * FROM position WHERE substr(scope,1,?)=?",(len(prefix),prefix)).fetchall():
                    item=self._position(raw)
                    if matter is None or item.payload.get("matter")==matter or prefix.startswith(("fault-entry/","fault-presentation/")):
                        db.execute("DELETE FROM position WHERE scope=? AND sequence=?",(item.scope,item.sequence))
            if matter is not None:
                return
            db.execute("DELETE FROM position WHERE scope=?",("private-copy-position/"+account,))
            prefix = "private-membership/"
            scopes = {}
            for raw in db.execute("SELECT * FROM position WHERE substr(scope,1,?)=? ORDER BY scope,sequence", (len(prefix), prefix)).fetchall():
                item = self._position(raw)
                scopes.setdefault(item.scope, []).append(item)
            for scope, history in scopes.items():
                head = history[-1]
                if head.payload.get("account_ref") == account_ref:
                    if head.payload.get("state") != "active":
                        raise Failure("store.file_damaged")
                    # Closing never pretends that the old surface was
                    # cleared. Keep the exact anonymous pending challenge.
                    anonymous = {"state": "active", "terminal": True, "document": head.payload["document"],
                                 "generation": head.payload["generation"]}
                    sequence = head.sequence + 1
                    operation = self._key.fingerprint("anonymous private closure", receipt.operation, scope, str(sequence))
                    plain = json.dumps(anonymous, sort_keys=True, separators=(",", ":"))
                    digest = self._key.fingerprint("protected position", scope, str(sequence), operation, plain)
                    locked = self._key.lock(plain, self._purpose(scope, sequence, operation))
                    db.execute("INSERT INTO position VALUES (?,?,?,?,?)", (scope, sequence, operation, digest, locked))
                for item in history:
                    if item.payload.get("account_ref") == account_ref:
                        db.execute("DELETE FROM position WHERE scope=? AND sequence=?", (scope, item.sequence))
            db.execute("DELETE FROM position WHERE scope=?", ("effective-declaration/" + account,))
        self._db.write(remove)

    def expire_trial_marks(self) -> int:
        """Dispose only authenticated anonymous trial marks whose original anniversary is due."""
        now = clock.now()

        def expire(db):
            count = 0
            for raw in db.execute("SELECT * FROM position WHERE substr(scope,1,6)='trial/'").fetchall():
                position = self._position(raw)
                payload = position.payload
                if set(payload) != {"version", "expires"}:
                    continue
                if type(payload["version"]) is not int or payload["version"] < 1:
                    raise Failure("store.file_damaged")
                if clock.read(payload["expires"]) <= now:
                    db.execute("DELETE FROM position WHERE scope=? AND sequence=?", (position.scope, position.sequence))
                    count += 1
            return count
        return self._db.write(expire)

    def expire_diagnostics(self) -> None:
        """The coded R3 witness has exactly the original H34/H35 event lifetime."""
        now = clock.written(clock.now())
        def expire(db):
            rows = db.execute("SELECT p.* FROM position p WHERE substr(p.scope,1,11)='diagnostic/' AND "
                              "p.sequence=(SELECT MAX(q.sequence) FROM position q WHERE q.scope=p.scope)").fetchall()
            for raw in rows:
                position = self._position(raw)
                if clock.year_deadline(position.payload["row"]["at"]) <= now:
                    db.execute("DELETE FROM position WHERE scope=?", (position.scope,))
        self._db.write(expire)

    def retire_work(self, receipt: Position) -> None:
        """Terminal denial dominates and removes its superseded work recovery metadata."""
        def retire(db):
            verified = self._position(db.execute("SELECT * FROM position WHERE scope=? AND sequence=?", (receipt.scope,receipt.sequence)).fetchone())
            if verified != receipt:
                raise Failure("store.file_damaged")
            payload = receipt.payload
            if payload.get("kind") == "matter" and receipt.scope == "matter-denial/" + payload["matter"]:
                db.execute("DELETE FROM position WHERE scope=?", ("work-position/"+payload["matter"],))
            elif payload.get("kind") == "account_close" and receipt.scope == "account-denial/"+payload["matter_store"]["account"]:
                account = payload["matter_store"]["account"]
                for row in db.execute("SELECT p.* FROM position p WHERE substr(p.scope,1,14)='work-position/' AND "
                                      "p.sequence=(SELECT MAX(q.sequence) FROM position q WHERE q.scope=p.scope)").fetchall():
                    head = self._position(row)
                    if head.payload.get("account") == account:
                        db.execute("DELETE FROM position WHERE scope=?", (head.scope,))
            else:
                raise Failure("store.file_damaged")
        self._db.write(retire)

    def commit(self, scope: str, expected: int, operation: str, payload: dict[str, Any]) -> Position:
        """Compare against the current sequence; return an identical earlier receipt on an authorised exact replay."""
        if not scope or not operation or type(expected) is not int or expected < 0 or not isinstance(payload, dict):
            raise Failure("handover.refused")
        next_sequence = expected + 1
        plain = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        digest = self._key.fingerprint("protected position", scope, str(next_sequence), operation, plain)

        def save(db):
            # The same independent writer that accepts a combined terminal
            # closure refuses any new account-bearing protection afterward.
            account = payload.get("account")
            if scope.startswith(("allowance/", "account-security/", "activation/")):
                account = scope.split("/", 1)[1]
            if isinstance(account, str) and not scope.startswith("account-denial/"):
                if db.execute("SELECT 1 FROM position WHERE scope=?", ("account-denial/" + account,)).fetchone():
                    raise Failure("access.not_yours", kind="AccountClosed")
            if scope.startswith("work-position/") and db.execute("SELECT 1 FROM position WHERE scope=?", ("matter-denial/" + payload["matter"],)).fetchone():
                raise Failure("access.not_yours")
            matter = payload.get("matter")
            if isinstance(matter, str) and scope.startswith(("private-issue/", "private-issue-outcome/")):
                if db.execute("SELECT 1 FROM position WHERE scope=?", ("matter-denial/" + matter,)).fetchone():
                    raise Failure("access.not_yours", kind="MatterDeleted")
            prior = db.execute("SELECT * FROM position WHERE operation=?", (operation,)).fetchone()
            if prior:
                recorded = self._position(prior)
                if (recorded.scope, recorded.sequence, prior["digest"]) != (scope, next_sequence, digest):
                    raise Failure("handover.refused", kind="RequestConflict")
                return recorded
            head = self._position(db.execute("SELECT * FROM position WHERE scope=? ORDER BY sequence DESC LIMIT 1", (scope,)).fetchone())
            if (head.sequence if head else 0) != expected:
                raise Failure("handover.refused", kind="PositionChanged")
            locked = self._key.lock(plain, self._purpose(scope, next_sequence, operation))
            db.execute("INSERT INTO position VALUES (?,?,?,?,?)", (scope, next_sequence, operation, digest, locked))
            result=Position(scope,next_sequence,operation,payload)
            if scope.startswith("private-issue/"):
                self._index_issue(db,result)
            if scope.startswith(("private-issue/","private-issue-outcome/")):
                self._advance_copy_position(db,scope,payload)
            elif scope.startswith("fault-ack/"):
                self._advance_fault_mark(db,"fault-impact-position")
            return result
        return self._db.write(save)
