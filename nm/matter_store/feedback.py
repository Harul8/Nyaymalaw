"""H8 and H13: advocate-selected disclosure, under its live matter parent."""
from __future__ import annotations

import json

from nm.matter_store.cards import H8, H13
from nm.matter_store.shared import moment_now
from nm.records import contributor_matches
from nm.shared import identifiers, labels
from nm.shared.failures import Failure
from nm.shared.locking import issue_exclusion
from nm.shared.outward import clear_projection


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


class Feedback:
    def _feedback_commands(self, assessor, owner_authority, feedback_parent):
        self._feedback_assessor = assessor
        self._feedback_owner = owner_authority
        self._feedback_parent = feedback_parent
        self.feedback_source = self._reads(H8,"feedback_source",self._feedback_source)
        self.feedback_preview = self._provide(H8, "feedback_preview", self._preview_feedback)
        self.feedback_commit = self._provide(H8,"feedback_commit",self._commit_feedback_command)
        self.feedback_list = self._provide(H13, "feedback_list", self._list_feedback)
        self.feedback_read = self._provide(H13, "feedback_read", self._read_feedback)
        self.feedback_guard = self._provide(H13, "feedback_guard", self._guard_feedback)

    def _feedback_available(self, db, account, matter):
        parent = self._owned(db, account, matter)
        if (self._missing_revision(db, matter) or self._positions is None
                or self._positions.read("matter-denial/" + matter) is not None
                or self._positions.read("account-denial/" + account) is not None
                or self._feedback_parent is None or not self._feedback_parent(account)):
            raise Failure("access.not_yours")
        return parent

    def _feedback_work(self, db, account, matter, browser, view, entry):
        self._feedback_available(db,account,matter)
        self._check_view(db,dict(account=account,matter=matter,browser=browser,view=view))
        number = labels.read(entry).number
        row = db.execute("SELECT e.words,r.form,r.projection FROM entry e JOIN reply r ON r.matter=e.matter AND r.number=e.number "
                         "WHERE e.matter=? AND e.number=? AND e.whose='reply'",(matter,number)).fetchone()
        if row is None:
            raise Failure("access.not_yours")
        return number,row,self._unlock(row["words"],matter,"entry",number,"words")

    def _feedback_source(self, db, *, account, matter, browser, view, entry):
        return {"words":self._feedback_work(db,account,matter,browser,view,entry)[2]}

    def _feedback_fault_free(self,db,row,proof):
        for fault in self._registry()["faults"]:
            if (contributor_matches({"policy":row["policy"],"model":proof["assessment"].get("proposer"),
                    "reader":proof["assessment"].get("reviewer")},fault["selector"])
                    or f"M{row['entry']}" in self._fault_affected(db,row["matter"],fault)):
                return False
        return True

    def _feedback_protection(self, db, matter):
        protection=[]
        for row in db.execute("SELECT number,projection FROM reply WHERE matter=? AND projection IS NOT NULL ORDER BY number",(matter,)):
            projection=json.loads(self._unlock(row["projection"],matter,"reply",row["number"],"projection")) or {}
            protection.extend(projection.get("protection") or [])
        return protection

    def _feedback_candidate(self, db, *, account, matter, browser, view, entry, selection, mark, note):
        number,row,original = self._feedback_work(db,account,matter,browser,view,entry)
        if len(selection) > 12000 or len(note) > 6000 or (not selection.strip() and not note.strip()) or selection not in original:
            raise Failure("handover.refused", kind="FeedbackSelection")
        projection = {"excerpt": selection, "mark": mark, "note": note, "kind": "draft" if row["form"] == "draft" else "reply"}
        protection = self._feedback_protection(db,matter)
        for fault in self._registry()["faults"]:
            if entry in self._fault_affected(db,matter,fault):
                raise Failure("handover.refused",kind="ContributorWithdrawn")
        if not clear_projection(protection, *projection.values()):
            raise Failure("handover.refused", kind="FeedbackProtection")
        # The reviewer needs the actual private context for combined clues.
        # Read the original matter messages, not another matter or an account profile.
        context = [self._unlock(one["words"],matter,"entry",one["number"],"words")
                   for one in db.execute("SELECT number,words FROM entry WHERE matter=? AND whose='message' ORDER BY number",(matter,))]
        context.append(original)
        relevant = {label for point in labels.cited_in(original) for label in point.cites}
        relevant.update(one["source"] for one in protection)
        for label in sorted(relevant):
            found = self._stands_for(db,matter,label)
            if found and found.get("words") and not found.get("unavailable"):
                context.append(f"Original {label}: {found['words']}")
        papers=self._paper_pages(db,account=account,matter=matter)
        if papers.get("waiting"):
            context.append("A later paper awaits reading. Its contents are unavailable.")
        for paper in papers["papers"]:
            for page in paper["pages"]:
                if page["anchor"] not in relevant:
                    context.append("Original "+page["anchor"]+": "+(page.get("text") or "[unavailable]"))
                if page.get("translation"):
                    context.append("NM translation "+page["anchor"]+": "+_canonical(page["translation"]))
        context.append(_canonical(protection))
        revision = self._inbox_revision(db,matter)
        policy = self._feedback_assessor.policy if self._feedback_assessor else ""
        context_mark = self._key.fingerprint("feedback context",_canonical(context))
        digest = self._key.fingerprint("owner feedback",account,matter,str(number),str(revision),policy,
                                       browser,view,context_mark,_canonical(projection))
        return number, revision, policy, digest, projection, context

    def _preview_feedback(self, **given):
        if self._feedback_assessor is None:
            raise Failure("handover.refused",kind="FeedbackUnavailable")
        with self._database.reading() as db:
            number,revision,policy,digest,projection,context = self._feedback_candidate(db,**given)
            previous = db.execute("SELECT * FROM feedback WHERE account=? AND matter=? AND digest=? ORDER BY created DESC",
                                  (given["account"],given["matter"],digest)).fetchone()
            if (previous and self._verified_feedback(previous)==projection
                    and self._feedback_fault_free(db,previous,json.loads(self._unlock(previous["proof"],previous["id"],"proof")))):
                return {"feedback":previous["id"],"digest":digest,"projection":projection}
        self._fault_assessor_guard(self._feedback_assessor)
        assessed = self._feedback_assessor.assess(account=given["account"],context=context,projection=projection)
        self._fault_check_values({"policy":policy,"model":assessed["proposer"],"reader":assessed["reviewer"]})
        # No model-selected additions or substitutions escape the requested selection.
        def save(db):
            current = self._feedback_candidate(db,**given)
            if current != (number,revision,policy,digest,projection,context):
                raise Failure("handover.refused",kind="FeedbackChanged")
            old = db.execute("SELECT * FROM feedback WHERE account=? AND matter=? AND digest=? ORDER BY created DESC",
                             (given["account"],given["matter"],digest)).fetchone()
            if (old and self._verified_feedback(old)==projection
                    and self._feedback_fault_free(db,old,json.loads(self._unlock(old["proof"],old["id"],"proof")))):
                return {"feedback":old["id"],"digest":digest,"projection":projection}
            feedback = identifiers.new("feedback")
            proof = {"assessment":assessed,"binding":self._key.fingerprint("feedback review",digest,_canonical(assessed)),
                     "scope":[given["browser"],given["view"]],"context":self._key.fingerprint("feedback context",_canonical(context))}
            db.execute("DELETE FROM feedback WHERE account=? AND matter=? AND entry=? AND state='preview'",
                       (given["account"],given["matter"],number))
            db.execute("INSERT INTO feedback VALUES (?,?,?,?,?,?,?,?,?,'preview',NULL,?)",
                       (feedback,given["account"],given["matter"],number,revision,policy,digest,
                        self._lock(_canonical(projection),feedback,"projection"),self._lock(_canonical(proof),feedback,"proof"),moment_now()))
            return {"feedback":feedback,"digest":digest,"projection":projection}
        with issue_exclusion(self._key,given["account"]):
            return self._database.write(save)

    def _verified_feedback(self, row):
        projection = json.loads(self._unlock(row["projection"],row["id"],"projection"))
        proof = json.loads(self._unlock(row["proof"],row["id"],"proof"))
        digest = self._key.fingerprint("owner feedback",row["account"],row["matter"],str(row["entry"]),
                                       str(row["revision"]),row["policy"],*proof["scope"],proof["context"],_canonical(projection))
        binding = self._key.fingerprint("feedback review",digest,_canonical(proof["assessment"]))
        if digest != row["digest"] or binding != proof["binding"]:
            raise Failure("store.file_damaged")
        return projection

    def _commit_feedback_command(self, **given):
        with issue_exclusion(self._key,given["account"]):
            return self._database.write(lambda db:self._commit_feedback(db,**given))

    def _commit_feedback(self, db, *, feedback, digest, operation, **given):
        _,_,_,current,projection,_ = self._feedback_candidate(db,**given)
        row = db.execute("SELECT * FROM feedback WHERE id=? AND account=? AND matter=?",
                         (feedback,given["account"],given["matter"])).fetchone()
        if (not row or row["digest"] != digest or current != digest or self._verified_feedback(row) != projection
                or not self._feedback_fault_free(db,row,json.loads(self._unlock(row["proof"],row["id"],"proof")))):
            raise Failure("handover.refused",kind="FeedbackChanged")
        if row["state"] == "submitted":
            if row["operation"] != operation:
                raise Failure("handover.refused",kind="RequestConflict")
        else:
            if db.execute("SELECT 1 FROM feedback WHERE account=? AND operation=?",(given["account"],operation)).fetchone():
                raise Failure("handover.refused",kind="RequestConflict")
            db.execute("UPDATE feedback SET state='submitted',operation=? WHERE id=?",(operation,feedback))
        return {"feedback":feedback,"submitted":True}

    def _owner_feedback(self, proof, owner_view, *, expected_account=None):
        if self._feedback_owner is None:
            raise Failure("access.not_yours")
        return self._feedback_owner(proof,owner_view,expected_account=expected_account)

    def _permitted_feedback(self, db, feedback):
        row = db.execute("SELECT * FROM feedback WHERE id=? AND state='submitted'",(feedback,)).fetchone()
        if row is None:
            raise Failure("access.not_yours")
        self._feedback_available(db,row["account"],row["matter"])
        if self._feedback_assessor is None or row["policy"] != self._feedback_assessor.policy:
            raise Failure("access.not_yours",kind="FeedbackChanged")
        projection = self._verified_feedback(row)
        if (not self._feedback_fault_free(db,row,json.loads(self._unlock(row["proof"],row["id"],"proof")))
                or not clear_projection(self._feedback_protection(db,row["matter"]),*projection.values())):
            raise Failure("access.not_yours",kind="FeedbackChanged")
        return row

    def _list_feedback(self, *, proof, owner_view):
        authority = self._owner_feedback(proof,owner_view)
        with self._database.reading() as db:
            rows = db.execute("SELECT f.* FROM feedback f JOIN matter m ON f.matter=m.id "
                              "WHERE f.state='submitted' AND m.state<>'deleted' ORDER BY f.created,f.id").fetchall()
            items = []
            for row in rows:
                if (self._prepared(db,row["matter"]) or self._missing_revision(db,row["matter"])
                        or self._positions is None or self._positions.read("matter-denial/"+row["matter"])
                        or self._positions.read("account-denial/"+row["account"])
                        or self._feedback_parent is None or not self._feedback_parent(row["account"])
                        or self._feedback_assessor is None or row["policy"] != self._feedback_assessor.policy):
                    continue
                projection = self._verified_feedback(row)
                if (not self._feedback_fault_free(db,row,json.loads(self._unlock(row["proof"],row["id"],"proof")))
                or not clear_projection(self._feedback_protection(db,row["matter"]),*projection.values())):
                    continue
                items.append({"feedback":row["id"],"mark":projection["mark"]})
        if authority != self._owner_feedback(proof,owner_view):
            raise Failure("access.not_yours")
        return {"items":items,"position":self._key.fingerprint("feedback index",authority,_canonical(items))}

    def _read_feedback(self, *, proof, owner_view, feedback):
        authority = self._owner_feedback(proof,owner_view)
        with self._database.reading() as db:
            row = self._permitted_feedback(db,feedback)
            response = {"feedback":feedback,"digest":row["digest"],"projection":self._verified_feedback(row)}
        if authority != self._owner_feedback(proof,owner_view):
            raise Failure("access.not_yours")
        return response

    def _guard_feedback(self, *, proof, owner_view, feedback):
        authority = self._owner_feedback(proof,owner_view)
        with self._database.reading() as db:
            row = self._permitted_feedback(db,feedback)
            position = self._key.fingerprint("feedback guard",authority,feedback,row["digest"],str(self._inbox_revision(db,row["matter"])))
            response = {"position":position,"parent":row["matter"],"recipient":row["account"]}
        if authority != self._owner_feedback(proof,owner_view):
            raise Failure("access.not_yours")
        return response
