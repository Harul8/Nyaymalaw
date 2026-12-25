"""Account-only originals, reviewed safe projections and terminal withdrawal."""
from __future__ import annotations

import base64
import json

from nm.matter_store.cards import H42, H43
from nm.matter_store.deletion import DISPOSAL
from nm.matter_store.shared import Shared, moment_now
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.shared.folder_style import safe_style
from nm.shared.locking import issue_exclusion
from nm.shared.projection import folder_use_text


class Folder(Shared):
    def _folder_commands(self, assessor, policy=None):
        self._folder_assessor = assessor
        self._folder_policy = assessor.policy if assessor is not None else policy
        self.folder_list = self._reads(H42, "folder_list", self._folder_list)
        self.folder_position = self._reads(H42, "folder_position", self._folder_position)
        self.folder_read = self._reads(H42, "folder_read", self._folder_read)
        self.folder_save = self._provide(H42, "folder_save", self._folder_save)
        self.folder_remove = self._provide(H42, "folder_remove", self._folder_remove)
        self.folder_snapshot = self._reads(H43, "folder_snapshot", self._folder_snapshot)
        self.folder_projection = self._reads(H43, "folder_projection", self._folder_projection)

    @staticmethod
    def _folder_scope(item):
        return "folder-denial/" + item

    def _folder_denied(self, item):
        return bool(self._witness().read(self._folder_scope(item)))

    def _active_folder(self, db, account, item, revision=None):
        self._account_available(db, account)
        row = db.execute("SELECT * FROM folder_item WHERE account=? AND item=?", (account, item)).fetchone()
        if not row or row["state"] != "active" or self._folder_denied(item):
            raise Failure("access.not_yours", kind="FolderRemoved")
        if revision is not None and row["revision"] != revision:
            raise Failure("handover.refused", kind="FolderChanged")
        return row

    def _folder_fields(self, row, *, current=False):
        account, item, version = row["account"], row["item"], row["revision"]
        plain = self._unlock(row["projection"], account, item, version, "folder projection")
        approval = self._key.fingerprint("folder approval", account, item, str(version), row["purpose"], plain)
        if row["approval"] != approval:
            raise Failure("handover.refused", kind="FolderProjection")
        assessed = json.loads(plain)
        if not safe_style(assessed["style"]) or assessed["proposer"] == assessed["reviewer"]:
            raise Failure("handover.refused", kind="FolderProjection")
        if current:
            try:
                self._fault_check_values({"model":assessed["proposer"],"reader":assessed["reviewer"],"policy":assessed.get("policy"),
                    "method":(assessed.get("clearance") or {}).get("reading")})
            except Failure as held:
                if held.kind!="ContributorWithdrawn":
                    raise
                raise Failure("handover.refused",kind="FolderAssessmentUnavailable") from held
        if current and (self._folder_policy is None or assessed.get("policy") != self._folder_policy):
            raise Failure("handover.refused", kind="FolderAssessmentUnavailable")
        if current and (clearance := assessed.get("clearance")):
            if self._reader is None or (self._reader.scanner, self._reader.policy) != (clearance["scanner"], clearance["policy"]):
                raise Failure("handover.refused", kind="FolderAssessmentUnavailable")
        return {"item": item, "revision": version, "purpose": row["purpose"], "style": assessed["style"]}

    def _folder_rows(self, db, account):
        self._account_available(db, account)
        return [row for row in db.execute("SELECT * FROM folder_item WHERE account=? AND state='active' ORDER BY item", (account,))
                if not self._folder_denied(row["item"])]

    def _folder_list(self, db, *, account):
        return {"items": [self._folder_fields(row) | {"name": self._unlock(row["name"], account, row["item"], row["revision"], "folder name")}
                          for row in self._folder_rows(db, account)]}

    def _folder_position(self, db, *, account):
        references = [(row["item"], row["revision"]) for row in self._folder_rows(db, account)]
        return {"position": self._key.fingerprint("folder access", account, json.dumps(references))}

    def _folder_read(self, db, *, account, item, expected):
        row = self._active_folder(db, account, item, expected)
        packet = json.loads(self._unlock(row["source"], account, item, expected, "folder source"))
        source = packet["text"]
        name = self._unlock(row["name"], account, item, expected, "folder name")
        plain = json.loads(self._unlock(row["projection"], account, item, expected, "folder projection"))
        file = packet.get("file")
        if file:
            if self._reader is None:
                raise Failure("upload.unchecked")
            data = base64.b64decode(file["data"], validate=True)
            check = self._reader.check_folder_word if plain["clearance"]["reading"] == "folder-word-text-1" else self._reader.check
            if check(data,file["digest"]) != plain["clearance"]:
                raise Failure("upload.unchecked")
        digest = self._key.fingerprint("folder original file", file["digest"]) if file else self._key.fingerprint("folder original", source)
        if plain["source_digest"] != digest:
            raise Failure("handover.refused", kind="FolderProjection")
        return self._folder_fields(row) | {"source": source, "name": name, "state": "active", **({"file_name": file["name"]} if file else {})}

    def _folder_set(self, db, account):
        items, unavailable = [], []
        for row in self._folder_rows(db, account):
            try:
                items.append(self._folder_fields(row, current=True))
            except Failure as failure:
                if failure.kind != "FolderAssessmentUnavailable":
                    raise
                unavailable.append(row["item"])
        return {"position": self._key.fingerprint("folder projection set", account, json.dumps([items, unavailable], sort_keys=True)),
                "items": items, **({"unavailable": unavailable} if unavailable else {})}

    def _folder_snapshot(self, db, *, account, matter):
        self._owned(db, account, matter)
        return self._folder_set(db, account)

    def _folder_projection(self, db, *, account, matter, item, revision):
        self._owned(db, account, matter)
        return {"projection": self._folder_fields(self._active_folder(db, account, item, revision), current=True)}

    def _validate_folder_use(self, db, account, words, projection, *, current_snapshot=True):
        position = (projection or {}).get("folder_position")
        uses = (projection or {}).get("folder_uses") or []
        if not uses and (not position or not current_snapshot):
            return
        current = self._folder_set(db, account)
        available = {(item["item"], item["revision"]): item for item in current["items"]}
        named = [(use["item"], use["revision"]) for use in uses]
        if ((current_snapshot and position != current["position"]) or not set(named) <= available.keys() or len(set(named)) != len(named)
                or any(not use["reason"].strip() for use in uses)
                or (uses and folder_use_text(uses) not in words)):
            raise Failure("handover.refused", kind="ProjectionInvalid")
        applied = []
        for use, key in zip(uses, named, strict=True):
            style = {field: value for field, value in (use.get("applied") or {}).items() if value is not None}
            approved = available[key]
            if any(approved["style"].get(field) != value for field, value in style.items()):
                raise Failure("handover.refused", kind="ProjectionInvalid")
            if style:
                applied.append(approved | {"style": style})
        return applied

    def _folder_template(self, db, account, styles):
        """The file whose look a draft takes: that of the first Word template whose presentation it uses, or else of the first other file."""
        files = []
        for style in styles:
            row = self._active_folder(db, account, style["item"], style["revision"])
            file = json.loads(self._unlock(row["source"], account, row["item"], row["revision"], "folder source")).get("file")
            assessed = json.loads(self._unlock(row["projection"], account, row["item"], row["revision"], "folder projection"))
            if file:
                if assessed["source_digest"] != self._key.fingerprint("folder original file", file["digest"]):
                    raise Failure("handover.refused", kind="FolderProjection")
                files.append(file["data"])
        return next((data for data in files if data.startswith("UEsDB")), next(iter(files), None))

    def _folder_save(self, *, account, request, expected, name, purpose, source=None, file=None, item=None):
        given = dict(account=account, expected=expected, name=name, source=source, purpose=purpose, item=item, file=file)
        if (bool(item) != bool(expected) or not 1 <= len(name.strip()) <= 100 or bool(source) == bool(file)
                or (source is not None and not 1 <= len(source.strip()) <= 16000)):
            raise Failure("handover.refused", kind="FolderInput")

        def preflight(db):
            self._account_available(db, account)
            replay = self._answered(db, given, request, H42, "folder_save")
            if replay is not None:
                self._active_folder(db, account, replay["item"], replay["revision"])
                return replay
            if item:
                self._active_folder(db, account, item, expected)
            return None

        with self._database.reading() as db:
            replay = preflight(db)
            if replay is not None:
                return replay
        self._witness()
        if self._folder_assessor is None:
            raise Failure("handover.refused", kind="FolderAssessmentUnavailable")
        clearance = None
        if file:
            if not 1 <= len(file["name"]) <= 180 or len(file["data"]) > 88000:
                raise Failure("handover.refused", kind="FolderInput")
            if self._reader is None:
                raise Failure("upload.unchecked")
            try:
                data = base64.b64decode(file["data"], validate=True)
            except ValueError:
                raise Failure("handover.refused", kind="FolderInput") from None
            if data.startswith(b"%PDF-"):
                clearance = self._reader.check(data, file["digest"])
                pages = self._reader.read(data, clearance)
                if any(page["status"] != "read" for page in pages):
                    raise Failure("paper.unreadable_now")
                source = "\n\n".join(page["text"] for page in pages)
            elif data.startswith(b"PK\x03\x04"):
                clearance = self._reader.check_folder_word(data,file["digest"])
                source = self._reader.read_folder_word(data,clearance)
            else:
                raise Failure("paper.kind_not_read")
            if not 1 <= len(source.strip()) <= 16000:
                raise Failure("paper.unreadable_now")
        source_digest = self._key.fingerprint("folder original file", file["digest"]) if file else self._key.fingerprint("folder original", source)
        packet = json.dumps({"text": source, "file": file}, ensure_ascii=False)
        assessed = None
        with self._database.reading() as db:
            replay = preflight(db)
            if replay is not None:
                return replay
            if item and self._folder_assessor is not None:
                row = self._active_folder(db, account, item, expected)
                self._folder_fields(row)
                earlier = json.loads(self._unlock(row["projection"], account, item, expected, "folder projection"))
                if (earlier["source_digest"], earlier.get("policy"), row["purpose"], earlier.get("clearance")) == (
                        source_digest, self._folder_assessor.policy, purpose, clearance):
                    assessed = earlier
        # Assessment precedes the short committing transaction. Its source is
        # account-only; no matter, history or research is supplied to this call.
        if assessed is None:
            self._fault_assessor_guard(self._folder_assessor)
            assessed = self._folder_assessor.assess(account=account, source=source, purpose=purpose)
            assessed["source_digest"] = source_digest
            assessed["policy"] = self._folder_assessor.policy
            assessed["clearance"] = clearance
        self._fault_check_values({"model":assessed["proposer"],"reader":assessed["reviewer"],"policy":assessed.get("policy")})
        if not safe_style(assessed["style"]) or assessed["proposer"] == assessed["reviewer"]:
            raise Failure("handover.refused", kind="FolderProjection")
        plain = json.dumps(assessed, sort_keys=True, ensure_ascii=False)
        identity = item or identifiers.new("folder")
        version = expected + 1

        def save(db):
            replay = preflight(db)
            if replay is not None:
                return replay
            if self._folder_denied(identity):
                raise Failure("access.not_yours", kind="FolderRemoved")
            values = (identity, account, version, "active",
                      self._lock(name, account, identity, version, "folder name"),
                      self._lock(packet, account, identity, version, "folder source"),
                      self._lock(plain, account, identity, version, "folder projection"),
                      self._key.fingerprint("folder approval", account, identity, str(version), purpose, plain), purpose, request)
            db.execute("INSERT INTO folder_item VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(item) DO UPDATE SET "
                       "revision=excluded.revision,name=excluded.name,source=excluded.source,projection=excluded.projection,"
                       "approval=excluded.approval,purpose=excluded.purpose,request=excluded.request", values)
            answer = {"item": identity, "revision": version, "state": "active"}
            body = self._payload_digest(given, request, H42, "folder_save")
            receipt = {"version": 1, "revision": H42.version, "result": answer, "payload": body,
                       "digest": self._result_digest(account, request, H42, "folder_save", body, answer)}
            db.execute("INSERT INTO request VALUES (?,?,?,?,?)", (account, request, "H42 folder_save", json.dumps(receipt), moment_now()))
            return answer

        with issue_exclusion(self._key, account):
            return self._database.write(save)

    def _folder_remove(self, *, account, item, request, expected):
        with issue_exclusion(self._key, account):
            witness = self._witness()
            prior = witness.replay(request)
            with self._database.reading() as db:
                self._account_available(db, account)
                if prior is not None:
                    if (prior.scope, prior.payload.get("account"), prior.payload.get("revision")) != (self._folder_scope(item), account, expected):
                        raise Failure("handover.refused", kind="RequestConflict")
                else:
                    self._active_folder(db, account, item, expected)
                    if db.execute("SELECT 1 FROM request WHERE account=? AND number=?", (account, request)).fetchone():
                        raise Failure("handover.refused", kind="RequestConflict")
                    marks = [self._key.fingerprint("deleted request", account, row["number"])
                             for row in db.execute("SELECT number,answer FROM request WHERE account=? AND card='H42 folder_save'", (account,))
                             if json.loads(row["answer"])["result"]["item"] == item]
            if prior is None:
                freeze = clock.now()
                payload = {"kind": "folder", "account": account, "item": item, "revision": expected,
                           "freeze": clock.written(freeze), "deadline": clock.written(freeze + DISPOSAL), "request_marks": marks}
                prior = witness.commit(self._folder_scope(item), 0, request, payload)
            self._apply_folder_denial(prior)
            return {"item": item, "revision": expected + 1, "state": "removed"}

    def _apply_folder_denial(self, position):
        payload = position.payload
        item, account, revision = payload.get("item"), payload.get("account"), payload.get("revision")
        if (not identifiers.is_identifier(item, "folder") or not identifiers.is_identifier(account, "user")
                or position.scope != self._folder_scope(item) or position.sequence != 1
                or payload.get("kind") != "folder" or type(revision) is not int or revision < 1):
            raise Failure("store.file_damaged")

        def remove(db):
            self._deny_requests(db, payload["request_marks"], payload["deadline"])
            row = db.execute("SELECT account,revision,state FROM folder_item WHERE item=?", (item,)).fetchone()
            if row is not None:
                if row["account"] != account or row["revision"] > revision + 1:
                    raise Failure("store.file_damaged")
                db.execute("UPDATE folder_item SET revision=?,state='removed',name=NULL,source=NULL,projection=NULL,"
                           "approval=NULL,purpose=NULL,request=? WHERE item=?", (revision + 1, position.operation, item))
        self._database.write(remove)
