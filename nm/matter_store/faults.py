"""P5 recipient-scoped H66/H67/H88/H89 product-fault impact and receipts."""
from __future__ import annotations

import json

from nm.matter_store.cards import H66,H67,H88,H89
from nm.matter_store.shared import stamp
from nm.records import contributor_matches,current_register
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.shared.locking import issue_exclusion


def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":"))


class FaultImpact:
    def _fault_commands(self):
        self._fault_cache={}
        self._fault_scans={}
        self.fault_entry=self._provide(H88,"fault_entry",self._fault_entry)
        self.fault_present=self._provide(H88,"fault_present",self._fault_present)
        self.fault_ack=self._provide(H67,"fault_ack",self._fault_ack)
        self.fault_correct=self._provide(H66,"fault_correct",self._fault_correct)
        self.fault_owner_status=self._provide(H89,"fault_owner_status",self._fault_owner_status)
        self.fault_contacts=self._provide(H66,"fault_contacts",self._fault_contacts)
        self.fault_work_guard=self._reads(H66,"fault_work_guard",self._fault_work_guard)
        self.fault_material_guard=self._reads(H66,"fault_material_guard",self._fault_material_guard)
        self.fault_contributor_guard=self._reads(H66,"fault_contributor_guard",self._fault_contributor_guard)

    def _registry(self):
        return current_register(self._positions)

    def _scope_lock(self,account):
        return issue_exclusion(self._key,account)

    def _fault_affected(self,db,matter,fault):
        selector=fault["selector"]
        affected={}
        for row in self._work_rows(db,matter):
            label=f"M{row['number']}"
            stored=db.execute("SELECT contributors,proof FROM work_provenance WHERE matter=? AND entry=?",(matter,row["number"])).fetchone()
            if not stored:
                affected[label]="possible"
                continue
            raw=self._unlock(stored["contributors"],matter,row["number"],"contributors")
            if stored["proof"]!=self._key.fingerprint("work contributors",matter,str(row["number"]),raw):
                affected[label]="possible"
                continue
            packet=json.loads(raw)
            if contributor_matches(packet,selector):
                affected[label]="confirmed"
            else:
                parents=set(packet.get("parents",[]))
                direct=set(packet.get("explicit_parents",[]))
                inherited=[affected[parent] for parent in parents & affected.keys()]
                if inherited:
                    affected[label]="confirmed" if any(affected[parent]=="confirmed" for parent in direct & affected.keys()) else "possible"
        for row in db.execute("SELECT entry,renderer,digest,inspection AS review FROM rendition WHERE matter=?",(matter,)):
            if contributor_matches(dict(row),selector):
                if row["entry"].startswith("M"):
                    affected[row["entry"]]="confirmed"
                else:
                    scope=db.execute("SELECT scope FROM standing_work WHERE turn=? AND matter=?",(row["entry"],matter)).fetchone()
                    if scope:
                        affected.update({label:"confirmed" for label in json.loads(scope["scope"])})
        # A comparison is work delivered in its own right. Its actual reader
        # and intermediate contributor steps may themselves be withdrawn.
        for work in db.execute("SELECT turn,scope,review,target FROM standing_work WHERE matter=? AND state='complete'",(matter,)):
            comparison={"edition":work["target"]}
            if work["review"]:
                proof=db.execute("SELECT reader,setting FROM review_assessment WHERE receipt=?",(work["review"],)).fetchone()
                if proof:
                    comparison.update(dict(proof))
            steps=[dict(one) for one in db.execute("SELECT model,instructions,stamp AS release FROM step WHERE turn=? AND state='done'",(work["turn"],))]
            if contributor_matches([comparison,*steps],selector):
                for label in json.loads(work["scope"]):
                    affected[label]="confirmed"
        return affected

    def _fault_copies(self,db,account,matter,affected,issues,fault,candidate=None):
        numbers={int(label[1:]) for label in affected}
        copies={}
        def include(delivery,manifest,state,at=None):
            if delivery==candidate or manifest.get("fault_checked_epoch",0)>=fault["epoch"]:
                return
            # Owner feedback is separately protected by its own assessment.
            if manifest.get("channel","").startswith(("/api/owner/","/api/faults/")):
                return
            standing=manifest.get("standing") or {}
            work=(numbers & set(manifest.get("entries",[]))) | (numbers & set(standing.get("entries",[])))
            if manifest.get("entry") in numbers:
                work.add(manifest["entry"])
            referred=bool(work)
            if manifest.get("rendition"):
                saved=db.execute("SELECT entry,renderer FROM rendition WHERE id=? AND matter=?",(manifest["rendition"],matter)).fetchone()
                if saved:
                    if saved["entry"].startswith("M") and int(saved["entry"][1:]) in numbers:
                        work.add(int(saved["entry"][1:]))
                    elif saved["entry"].startswith("turn-"):
                        scope=db.execute("SELECT scope FROM standing_work WHERE turn=? AND matter=?",(saved["entry"],matter)).fetchone()
                        work.update(numbers & {int(label[1:]) for label in json.loads(scope["scope"])} if scope else numbers)
                    referred=bool(work)
            # Older or incomplete manifests cannot prove a precise exclusion.
            if referred or (not manifest.get("entries") and not manifest.get("entry") and not manifest.get("rendition") and not standing):
                copies[delivery]={"reference":delivery,"format":manifest.get("format","page"),"certainty":state,
                                  "work":[f"M{entry}" for entry in sorted(work)],
                                  "at":at or copies.get(delivery,{}).get("at")}
        for row in db.execute("SELECT id,rendition,state,at FROM private_delivery WHERE account=? AND matter=? ORDER BY id",(account,matter)):
            include(row["id"],json.loads(self._key.unlock(row["rendition"],f"delivery/{row['id']}/rendition")),
                    "excluded" if row["state"]=="unsent" else "confirmed" if row["state"]=="confirmed" else "possible",row["at"])
        for issue in issues:
            if issue.payload.get("matter")!=matter:
                continue
            delivery=issue.scope.removeprefix("private-issue/")
            outcome=self._positions.read("private-issue-outcome/"+delivery)
            state="possible"
            if outcome and outcome.payload.get("guard")==issue.payload.get("guard") and outcome.payload.get("digest")==issue.payload.get("digest"):
                state="confirmed" if outcome.payload.get("state")=="confirmed" else "excluded" if outcome.payload.get("state")=="unsent" else "possible"
            include(delivery,issue.payload.get("rendition") or {},state,
                    issue.payload.get("issued_at") or (outcome.payload.get("issued_at") if outcome and outcome.payload.get("guard")==issue.payload.get("guard") and outcome.payload.get("digest")==issue.payload.get("digest") else None))
        return sorted(copies.values(),key=lambda one:one["reference"])

    def _fault_notice(self,account,matter,fault,affected,copies,priority):
        scope="fault-notice/"+account+"/"+fault["fault"]+"/"+matter
        old=self._positions.read(scope)
        body={"fault":fault["fault"],"matter":matter,"account":account,"affected":affected,"copies":copies,
              "harm":fault["harm"],"reason":fault["reason"],"effect":fault["effect"],"priority":priority}
        digest=self._key.fingerprint("fault copy set",canonical(body))
        if old and old.payload.get("digest")==digest:
            notice=old.payload
        else:
            notice_id=old.payload["notice"] if old else identifiers.new("request")
            revision=old.sequence+1 if old else 1
            challenge=self._key.fingerprint("fault challenge",account,notice_id,str(revision),digest)
            notice=body | {"notice":notice_id,"revision":revision,"digest":digest,"challenge":challenge}
            self._positions.commit(scope,revision-1,"fault-notice/"+notice_id+"/"+str(revision),notice)
        seen=self._positions.read("fault-ack/"+account+"/"+notice["notice"]+"/"+str(notice["revision"]))
        return notice | {"seen":bool(seen and seen.payload.get("digest")==notice["digest"])}

    def _recipient_assessment(self,db,account,register,candidate=None):
        self._account_available(db,account)
        if not register["faults"]:
            return [],False
        if self._positions is None:
            raise Failure("store.busy",kind="FaultPosition")
        issues=self._positions.recipient_issues(account)
        matters=[row["id"] for row in db.execute("SELECT id FROM matter WHERE account=? AND state<>'deleted' ORDER BY id",(account,))
                 if not self._prepared(db,row["id"])]
        waiting=False; notices=[]
        for matter in matters:
            for fault in register["faults"]:
                affected=self._fault_affected(db,matter,fault)
                if not affected:
                    continue
                if fault["effect"]=="unclassified":
                    waiting=True
                    continue
                if fault["effect"]=="harmless":
                    continue
                copies=self._fault_copies(db,account,matter,affected,issues,fault,candidate)
                priority=db.execute("SELECT min(priority) FROM dispute WHERE matter=? AND priority IS NOT NULL",(matter,)).fetchone()[0]
                notices.append(self._fault_notice(account,matter,fault,affected,copies,priority or 1000))
        notices.sort(key=lambda one:(one["harm"]!="urgent",one["priority"],one["notice"]))
        return notices,waiting

    def _fault_position(self,account,register,notices,waiting):
        return self._key.fingerprint("recipient fault assessment",account,str(register["epoch"]),str(waiting),
            canonical([(one["notice"],one["revision"],one["digest"],one["seen"]) for one in notices]))

    @staticmethod
    def _public_notice(one):
        return {name:one[name] for name in ("notice","revision","digest","challenge","harm","reason","effect","affected","copies","seen","matter")}

    def _recipient_watermark(self,db,account,register):
        matters=[(row["id"],row["state"],row["changes"],self._prepared(db,row["id"]))
                 for row in db.execute("SELECT id,state,changes FROM matter WHERE account=? AND state<>'deleted' ORDER BY id",(account,))]
        copies,protected_count=self._positions.recipient_position(account)
        local_count=db.execute("SELECT count(*) FROM private_delivery WHERE account=?",(account,)).fetchone()[0]
        rendered=[tuple(row) for row in db.execute("SELECT id,digest FROM rendition WHERE account=? ORDER BY id",(account,))]
        mark=self._key.fingerprint("recipient fault inputs",account,str(register["epoch"]),canonical(matters),str(copies),canonical(rendered),
                                   str(protected_count-local_count))
        return mark, protected_count!=local_count

    def _assess_faults(self,account,member,candidate=None):
        register=self._registry()
        if candidate and self._positions:
            receipt=self._positions.read("private-issue/"+candidate)
            if receipt:
                bound=receipt.payload.get("member") or {}
                if (receipt.payload.get("account")!=account or not bound or member!=self._key.fingerprint("fault recipient view",
                        bound["context"],bound["document"],str(bound["generation"]),account)
                        or receipt.payload.get("rendition",{}).get("fault_checked_epoch",0)<register["epoch"]):
                    raise Failure("access.not_yours",kind="FaultChanged")
            # A current guarded presentation has no earlier unsafe copy to
            # exclude. The full account cache and assessment remain exact.
            candidate=None
        with self._database.reading() as db:
            if not register["faults"]:
                notices,waiting=[],False
            else:
                mark,unreconciled=self._recipient_watermark(db,account,register)
                cached=self._fault_cache.get(account)
                if cached and cached[0]==mark and not unreconciled:
                    notices,waiting=cached[1:]
                else:
                    notices,waiting=self._recipient_assessment(db,account,register,candidate)
                    if not unreconciled:
                        self._fault_cache[account]=(mark,notices,waiting)
                # Persist the current scoped assessment lower bound. A
                # restarted store reconstructs from the protected notices.
                scope="fault-entry/"+account
                prior=self._positions.read(scope)
                payload={"account":account,"mark":mark,"epoch":register["epoch"],"waiting":waiting,
                         "notices":[[one["notice"],one["revision"],one["digest"]] for one in notices]}
                if not prior or prior.payload!=payload:
                    self._positions.commit(scope,prior.sequence if prior else 0,"fault-entry/"+identifiers.new("request"),payload)
        notices=[one|{"seen":bool((seen:=self._positions.read("fault-ack/"+account+"/"+one["notice"]+"/"+str(one["revision"])))
                                  and seen.payload.get("digest")==one["digest"])} for one in notices]
        position=self._fault_position(account,register,notices,waiting)
        shown=self._positions.read("fault-presentation/"+account+"/"+member) if self._positions and notices else None
        # H67 alters seen state only; the ordered exact copy-set position is
        # the presentation prerequisite, separate from explicit acknowledgment.
        presentation=self._key.fingerprint("fault notice set",account,str(register["epoch"]),canonical([(n["notice"],n["revision"],n["digest"]) for n in notices]))
        allowed=not waiting and (not notices or bool(shown and shown.payload.get("position")==presentation))
        return {"epoch":register["epoch"],"position":position,"presentation":presentation,
                "waiting":waiting,"allowed":allowed,"notices":notices}

    def _fault_entry(self,*,account,member,candidate=None):
        with self._scope_lock(account):
            found=self._assess_faults(account,member,candidate)
        return {key:found[key] for key in ("epoch","position","presentation","waiting","allowed")} | {
            "notices":canonical([self._public_notice(one) for one in found["notices"]])}

    def _fault_present(self,*,account,member,presentation,delivery):
        with self._scope_lock(account):
            found=self._assess_faults(account,member)
            if found["presentation"]!=presentation:
                raise Failure("handover.refused",kind="FaultChanged")
            issued=self._positions.read("private-issue/"+delivery)
            outcome=self._positions.read("private-issue-outcome/"+delivery)
            if (not issued or not outcome or issued.payload.get("account")!=account or outcome.payload.get("account")!=account
                    or outcome.payload.get("state")!="confirmed" or outcome.payload.get("guard")!=issued.payload.get("guard")
                    or outcome.payload.get("digest")!=issued.payload.get("digest")):
                raise Failure("access.not_yours")
            manifest=issued.payload.get("rendition") or {}
            bound=issued.payload.get("member") or {}
            if (manifest.get("channel")!="/api/faults/notices" or
                    (manifest.get("fault_presentation"),manifest.get("fault_member"))!=(presentation,member)
                    or member!=self._key.fingerprint("fault recipient view",bound["context"],bound["document"],str(bound["generation"]),account)):
                raise Failure("access.not_yours")
            scope="fault-presentation/"+account+"/"+member
            old=self._positions.read(scope)
            if not old or old.payload.get("position")!=presentation:
                self._positions.commit(scope,old.sequence if old else 0,"fault-presented/"+delivery,
                                       {"account":account,"position":presentation})
        return {}

    def _fault_ack(self,*,account,member,notice,revision,digest,challenge,operation):
        with self._scope_lock(account):
            found=self._assess_faults(account,member)
            selected=next((one for one in found["notices"] if one["notice"]==notice),None)
            if (not selected or (selected["revision"],selected["digest"],selected["challenge"])!=(revision,digest,challenge)
                    or not self._positions.read("fault-presentation/"+account+"/"+member)
                    or self._positions.read("fault-presentation/"+account+"/"+member).payload.get("position")!=found["presentation"]):
                raise Failure("access.not_yours",kind="FaultChanged")
            scope="fault-ack/"+account+"/"+notice+"/"+str(revision)
            prior=self._positions.read(scope)
            payload={"account":account,"matter":selected["matter"],"notice":notice,"revision":revision,"digest":digest}
            if prior:
                if prior.operation!="fault-seen/"+operation or prior.payload!=payload:
                    raise Failure("handover.refused",kind="RequestConflict")
            else:
                self._positions.commit(scope,0,"fault-seen/"+operation,payload)
        return {"seen":True}

    def _fault_correct(self,*,account,member,notice,revision,digest,edition):
        with self._scope_lock(account):
            found=self._assess_faults(account,member)
            selected=next((one for one in found["notices"] if one["notice"]==notice),None)
            if not selected or not selected["seen"] or (selected["revision"],selected["digest"])!=(revision,digest):
                raise Failure("access.not_yours")
            return self._database.write(lambda db:self._plan_standing(db,account=account,matter=selected["matter"],edition=edition,
                     epoch=found["epoch"],fault_entries=set(selected["affected"])))

    def _fault_work_guard(self,db,*,account,turn,hold):
        row=self._owned_turn(db,account,turn)
        if not self._holds(row,hold):
            raise Failure("access.not_yours")
        registry=self._registry()
        if not registry["faults"]:
            return {}
        if row["purpose"]=="standing" and not self._later_of(db,turn):
            work=db.execute("SELECT epoch FROM standing_work WHERE turn=?",(turn,)).fetchone()
            if not work or work["epoch"]!=registry["epoch"]:
                raise Failure("handover.refused",kind="StandingChanged")
        else:
            for fault in registry["faults"]:
                affected=self._fault_affected(db,row["matter"],fault)
                if affected and not self._fault_rechecked(db,row["matter"],affected,registry["epoch"]):
                    raise Failure("handover.refused",kind="ContributorWithdrawn")
        steps=[]
        for one in db.execute("SELECT name,model,instructions,stamp AS release FROM step WHERE turn=? AND state='done'",(turn,)):
            step=dict(one)
            if "/review/" in step["name"] and step["model"]:
                step.update(reader=step["model"],setting=step["instructions"])
            steps.append(step)
        steps.extend(dict(one) for one in db.execute("SELECT reader,setting FROM review_assessment WHERE turn=?",(turn,)))
        if any(contributor_matches(steps,fault["selector"]) for fault in registry["faults"]):
            raise Failure("handover.refused",kind="ContributorWithdrawn")
        return {}

    def _fault_rechecked(self,db,matter,affected,epoch):
        for row in db.execute("SELECT * FROM standing_work WHERE matter=? AND epoch=? AND state='complete'",(matter,epoch)):
            result=self._standing_result(db,row)
            points=result.get("points",[])
            checked={one["entry"] for one in points if one["state"]!="unexamined"}-{one["entry"] for one in points if one["state"]=="unexamined"}
            if set(affected)<=checked and self._standing_witness(db,account=row["account"],turn=row["turn"]).get("receipt"):
                return True
        return False

    def _fault_assessor_guard(self,assessor):
        if assessor is None:
            return
        registry=self._registry()["faults"]
        if not registry:
            return
        self._fault_check_values({"policy":assessor.policy})
        binding=getattr(assessor,"contributors",None)
        if binding:
            self._fault_check_values(binding)
        elif any(one["selector"]["field"] in ("reader","model","setting","instructions","version") for one in registry):
            raise Failure("handover.refused",kind="ContributorWithdrawn")

    def _fault_check_values(self,values):
        if any(contributor_matches(values,fault["selector"]) for fault in self._registry()["faults"]):
            raise Failure("handover.refused",kind="ContributorWithdrawn")

    def _fault_contributor_guard(self,db,*,account,matter,contributors):
        self._owned(db,account,matter)
        values=json.loads(contributors)
        if values.get("scope")=="library index" and any(
                fault["selector"]["field"]=="document" or
                fault["reason"]=="source error" and fault["selector"]["field"] in ("version","digest")
                for fault in self._registry()["faults"]):
            # The current index cannot yet prove independence from a withdrawn input.
            raise Failure("handover.refused",kind="ContributorWithdrawn")
        self._fault_check_values(values)
        return {}

    def _fault_standing(self,db,matter,entry):
        register=self._registry()
        affected=any(entry in self._fault_affected(db,matter,fault) for fault in register["faults"])
        if not affected:
            return False,None
        for row in db.execute("SELECT * FROM standing_work WHERE matter=? AND epoch=? AND state='complete' ORDER BY made DESC",
                              (matter,register["epoch"])):
            points=[one for one in self._standing_result(db,row).get("points",[]) if one["entry"]==entry]
            if points and all(one["state"]=="unchanged" for one in points):
                receipt=self._standing_witness(db,account=row["account"],turn=row["turn"]).get("receipt")
                if receipt:
                    return False,receipt
        return True,None

    def _fault_material_guard(self,db,*,account,matter,entry):
        self._owned(db,account,matter)
        held,proof=self._fault_standing(db,matter,entry)
        if held:
            raise Failure("handover.refused",kind="ContributorWithdrawn")
        return {"proof":proof} if proof else {}

    def _owner_fault_snapshot(self,register):
        with self._database.reading() as db:
            metadata=[(r["id"],r["account"],r["changes"],r["state"],self._prepared(db,r["id"])) for r in db.execute(
                "SELECT id,account,changes,state FROM matter WHERE state<>'deleted' ORDER BY account,id")]
        change=self._positions.read("fault-impact-position")
        return self._key.fingerprint("owner fault snapshot",str(register["epoch"]),str(change.sequence if change else 0),canonical(metadata))

    def _owner_fault_page(self,proof,owner_view,fault,cursor,limit,kind):
        authority=self._owner_feedback(proof,owner_view)
        register=self._registry()
        if self._positions is None or fault not in {one["fault"] for one in register["faults"]} or not 1<=limit<=100:
            raise Failure("access.not_yours")
        snapshot=self._owner_fault_snapshot(register)
        confirmed=possible=0; pending=False; after=("","")
        binding=(authority,owner_view,fault,snapshot,kind)
        if cursor:
            state=self._fault_scans.get(cursor)
            if not state or state["binding"]!=binding:
                raise Failure("handover.refused",kind="FaultChanged")
            after=state["after"]; confirmed=state["confirmed"]; possible=state["possible"]; pending=state["pending"]
        with self._database.reading() as db:
            targets=[tuple(row) for row in db.execute("SELECT account,id FROM matter WHERE state<>'deleted' "
                         "AND (account>? OR (account=? AND id>?)) ORDER BY account,id LIMIT ?",(after[0],after[0],after[1],limit+1))]
        rows=[]; urgent=set()
        from itertools import groupby
        selected_register={"epoch":register["epoch"],"faults":[one for one in register["faults"] if one["fault"]==fault]}
        for account,batch in groupby(targets[:limit],key=lambda row:row[0]):
            selected={row[1] for row in batch}
            with self._scope_lock(account),self._database.reading() as db:
                notices,waiting=self._recipient_assessment(db,account,selected_register)
            pending |= waiting
            for one in notices:
                if one["fault"]!=fault or one["matter"] not in selected:
                    continue
                certain="confirmed" in one["affected"].values() and one["effect"]=="confirmed"
                confirmed+=int(certain); possible+=int(not certain)
                rows.append({"notice":one["notice"],"revision":one["revision"],"seen":one["seen"]})
                if one["harm"]=="urgent" and not one["seen"]:
                    urgent.add(account)
        if authority!=self._owner_feedback(proof,owner_view) or register!=self._registry() or snapshot!=self._owner_fault_snapshot(register):
            raise Failure("handover.refused",kind="FaultChanged")
        result={"confirmed":confirmed,"possible":possible,"complete":len(targets)<=limit and not pending,"rows":rows}
        if len(targets)>limit:
            token=self._key.fingerprint("fault audit page",*binding,*targets[limit-1],str(confirmed),str(possible),str(pending))
            self._fault_scans[token]={"binding":binding,"after":targets[limit-1],"confirmed":confirmed,"possible":possible,"pending":pending}
            if len(self._fault_scans)>32:
                self._fault_scans.pop(next(iter(self._fault_scans)))
            result["cursor"]=token
        return result,sorted(urgent)

    def _fault_owner_status(self,*,proof,owner_view,fault,cursor=None,limit=100):
        summary,_=self._owner_fault_page(proof,owner_view,fault,cursor,limit,"status")
        return {"summary":canonical(summary)}

    def _fault_contacts(self,*,proof,owner_view,fault,cursor=None,limit=100):
        summary,urgent=self._owner_fault_page(proof,owner_view,fault,cursor,limit,"contacts")
        return {"accounts":urgent,**({"cursor":summary["cursor"]} if summary.get("cursor") else {})}
