"""P5 durable joined changed-law work, side notices and exact delivery lineage."""
from __future__ import annotations

import json
import re

from nm.matter_store.cards import CONVERSATION, H82, UNDERSTANDING
from nm.matter_store.shared import Shared, moment_now, stamp
from nm.shared import identifiers, labels
from nm.shared.failures import Failure
from nm.shared.projection import FULL_READING, candidate_fingerprint, counts_as


def _first_things_first(point):
    return point["priority"],point["entry"]


class Standing(Shared):
    def _standing_commands(self):
        self.plan_standing=self._writes(H82,"plan_standing",self._plan_standing)
        self.standing_status=self._reads(H82,"standing_status",self._standing_status)
        self.standing_position=self._reads(H82,"standing_position",self._standing_position)
        self.standing_context=self._reads(H82,"standing_context",self._standing_context)
        self.save_standing=self._writes(H82,"save_standing",self._save_standing)
        self.standing_witness=self._reads(H82,"standing_witness",self._standing_witness)

    def _work_rows(self,db,matter):
        return db.execute("SELECT e.number,e.id,e.turn,r.library,r.stamp,r.form FROM entry e JOIN reply r "
                          "ON e.matter=r.matter AND e.number=r.number WHERE e.matter=? AND e.whose='reply' AND r.form NOT IN ('read-back',?,?) ORDER BY e.number",
                          (matter,CONVERSATION,UNDERSTANDING)).fetchall()

    def _standing_result(self,db,row):
        if row is None:
            return {"state":"none"}
        result={"state":row["state"] if row["state"]!="stale" else "held","edition":row["target"],"prior":row["prior"],"work":row["turn"],"scope":json.loads(row["scope"])}
        if row["result"]:
            saved=json.loads(self._unlock(row["result"],row["matter"],row["turn"],"standing result"))
            result |= {field:saved[field] for field in ("notice","points")}
            if ((saved.get("projection") or {}).get("outward") or {}).get("mode") in ("same","separate"):
                try:
                    self._standing_export_source(db,account=row["account"],matter=row["matter"],entry=row["turn"])
                    result["export_ready"]=True
                except Failure as failure:
                    if failure.code!="handover.refused":
                        raise
                    result["export_ready"]=False
        elif row["state"]=="pending":
            turn=db.execute("SELECT state FROM turn WHERE id=?",(row["turn"],)).fetchone()
            if turn and turn["state"] in ("paused","stopped"):
                result["state"]="held"
                result["notice"]=("Comparison stopped. Earlier work remains historical. Select Continue to resume." if turn["state"]=="stopped" else "The current comparison could not be completed. Earlier work remains historical. Reopen to resume the same comparison.")
            else:
                result["notice"]="The minimum change comparison is waiting or being checked. Earlier work remains historical."
        return result

    def _standing_status(self,db,*,account,matter):
        self._owned(db,account,matter)
        row=db.execute("SELECT w.*,t.change AS position FROM standing_work w JOIN turn t ON t.id=w.turn WHERE w.account=? AND w.matter=? AND w.state<>'stale' ORDER BY t.change DESC LIMIT 1",(account,matter)).fetchone()
        ordinary=db.execute("""SELECT w.checked_by,max(t.change) AS position FROM work_change w JOIN turn t ON t.id=w.checked_by
                              WHERE w.matter=? AND t.purpose='ordinary' GROUP BY w.checked_by ORDER BY position DESC LIMIT 1""",(matter,)).fetchone()
        if ordinary and (not row or ordinary["position"]>row["position"]):
            current=self._made_by(db,matter,ordinary["checked_by"])
            if current and max(current)>self._matter_revision(db,matter):
                points=self._found_by_work(db,matter,ordinary["checked_by"])
                return {"standing":{"state":"complete","notice":"The latest checked input changes earlier work. Earlier wording remains saved.",
                                    "work":ordinary["checked_by"],"scope":sorted({point["entry"] for point in points}),"points":points}}
        if row and self._matter_revision(db,matter) > row["revision"]:
            return {"standing":{"state":"held","notice":"A later input requires checking before earlier work can be treated as current."}}
        result=self._standing_result(db,row)
        if row and (taken_back:=self._taken_back(db,matter)):
            own=[point for work in set(taken_back.values()) for point in self._found_by_work(db,matter,work)
                 if point["state"]!="unchanged" and taken_back.get(labels.read(point["entry"]).number)==work]
            result["points"]=sorted([*result.get("points",[]),*own],key=_first_things_first)
        return {"standing":result}

    def _made_by(self,db,matter,turn):
        """The replies of one turn. It can show its work in parts (CR-09), each of them made with the same latest input."""
        return {row["number"] for row in self._work_rows(db,matter) if row["turn"]==turn}

    def _found_by_work(self,db,matter,checked_by):
        """What one piece of NM's own work found in what it had said before, each point with its sources and the copies that it reaches."""
        found=[]
        for item in db.execute("SELECT entry,finding FROM work_change WHERE matter=? AND checked_by=?",(matter,checked_by)):
            found.extend(json.loads(self._unlock(item["finding"],matter,item["entry"],checked_by,"change")))
        changed={point["entry"] for point in found if point["state"]!="unchanged"}
        clear=({point["entry"] for point in found if point["state"]=="unchanged"}-changed)|{f"M{number}" for number in self._made_by(db,matter,checked_by)}
        return sorted((point|self._standing_sources(db,matter,point)|
                       {"copies":self._affected_copies(db,matter,point["entry"],clear,checked_by) if point["state"]!="unchanged" else []}
                       for point in found),key=_first_things_first)

    def _taken_back(self,db,matter):
        """The earlier replies that no longer stand as they were by the newest of NM's own work that speaks of them, each with that work. A comparison
        with a changed library speaks of the law alone, so it brings none of them back."""
        newest={row["entry"]:row for row in db.execute("SELECT w.entry,w.state,w.checked_by FROM work_change w JOIN turn t ON t.id=w.checked_by "
                                                       "WHERE w.matter=? AND t.purpose='ordinary' ORDER BY t.change",(matter,))}
        return {entry:row["checked_by"] for entry,row in newest.items() if row["state"]!="unchanged"}

    def _plan_standing(self,db,*,account,matter,edition,epoch=None,fault_entries=None):
        self._owned(db,account,matter)
        if not edition.strip():
            raise Failure("library.unavailable")
        # Work still in hand is not compared: the advocate has it only in part (CR-09), nothing has been charged for it yet, and it goes on with the
        # library as it is then.
        done={one["id"] for one in db.execute("SELECT id FROM turn WHERE matter=? AND state='done'",(matter,))}
        rows=[row for row in self._work_rows(db,matter) if row["turn"] in done]
        if not rows:
            return {"standing":{"state":"none"}}
        revision=self._inbox_revision(db,matter)
        stale_labels={f"M{row['number']}" for row in rows if row["library"]!=edition} | set(fault_entries or [])
        for row in db.execute("SELECT entry,edition,contributors FROM work_provenance WHERE matter=? ORDER BY entry",(matter,)):
            packet=json.loads(self._unlock(row["contributors"],matter,row["entry"],"contributors"))
            parents=set(packet.get("parents",[]))
            if row["edition"]==edition:
                parents-=set(packet.get("addressed",[]))
            if parents & stale_labels:
                stale_labels.add(f"M{row['entry']}")
        stale=[row for row in rows if f"M{row['number']}" in stale_labels]
        if not stale:
            return {"standing":{"state":"current","edition":edition}}
        scope=[f"M{row['number']}" for row in stale]
        prior=", ".join(sorted({row["library"] or "unestablished" for row in stale}))
        key=self._key.fingerprint("standing comparison",account,matter,str(self._matter_revision(db,matter)),prior,edition,
                                  str(epoch),stamp(),json.dumps(scope))
        current=db.execute("SELECT * FROM standing_work WHERE key=?",(key,)).fetchone()
        if current:
            turn=self._owned_turn(db,account,current["turn"])
            if current["state"]=="pending" and turn["state"]=="paused":
                db.execute("UPDATE standing_work SET attempt=attempt+1 WHERE turn=?",(turn["id"],))
                self._back_in_line(db,turn)
            return {"standing":self._standing_result(db,current)}
        for older in db.execute("SELECT turn FROM standing_work WHERE account=? AND matter=? AND state='pending'",(account,matter)).fetchall():
            previous=self._owned_turn(db,account,older["turn"])
            if previous["state"]!="running":
                self._change_turn(db,previous,state="done",worker=None,held_until=None,ended=moment_now())
            db.execute("UPDATE standing_work SET state='stale' WHERE turn=?",(older["turn"],))
        source=self._earning_origin(db,account=account,turn=stale[-1]["turn"])["unit"]
        turn=identifiers.new("turn")
        proof=self._key.fingerprint("NM funded standing source",account,matter,turn,source,stale[-1]["id"],key)
        self._start_turn(db,turn,matter,account,revision,purpose="standing")
        db.execute("INSERT INTO standing_work(turn,account,matter,key,revision,prior,target,scope,source,proof,epoch,state,made) VALUES (?,?,?,?,?,?,?,?,?,?,?,'pending',?)",
                   (turn,account,matter,key,revision,prior,edition,json.dumps(scope),source,proof,epoch or 0,moment_now()))
        return {"standing":self._standing_result(db,db.execute("SELECT * FROM standing_work WHERE turn=?",(turn,)).fetchone())}

    def _standing_job(self,db,*,account,turn,hold):
        row=self._owned_turn(db,account,turn)
        if row["purpose"]!="standing" or self._later_of(db,turn):
            return None
        work=db.execute("SELECT * FROM standing_work WHERE turn=? AND account=?",(turn,account)).fetchone()
        if (not work or work["state"]!="pending" or not self._holds(row,hold)
                or work["revision"]!=self._inbox_revision(db,row["matter"])):
            raise Failure("handover.refused",kind="StandingChanged")
        matter=row["matter"]
        source_entry=labels.read(json.loads(work["scope"])[-1]).number
        witness=db.execute("SELECT id,turn FROM entry WHERE matter=? AND number=? AND whose='reply'",(matter,source_entry)).fetchone()
        if not witness or self._earning_origin(db,account=account,turn=witness["turn"])["unit"]!=work["source"]:
            raise Failure("handover.refused",kind="StandingSource")
        if self._key.fingerprint("NM funded standing source",account,matter,turn,work["source"],witness["id"],work["key"])!=work["proof"]:
            raise Failure("handover.refused",kind="StandingSource")
        legacy=not db.execute("SELECT 1 FROM work_provenance WHERE matter=? AND entry=?",(matter,source_entry)).fetchone()
        return work,bool(legacy)

    def _standing_position(self,db,*,account,turn,hold):
        found=self._standing_job(db,account=account,turn=turn,hold=hold)
        if not found:
            return {}
        work,legacy=found
        return {"context":{name:work[name] for name in ("source","proof","epoch","target")}|{"legacy":legacy}}

    def _standing_context(self,db,*,account,turn,hold):
        found=self._standing_job(db,account=account,turn=turn,hold=hold)
        if not found:
            return {}
        work,legacy=found
        matter=work["matter"]
        material=[]
        start=1
        models,versions=set(),set()
        for step in db.execute("SELECT name,state,produced,model,instructions FROM step WHERE turn=? AND state='done'",(turn,)):
            if step["name"].startswith(turn+"/lead/"):
                if step["model"]:
                    models.add(step["model"])
                if step["instructions"]:
                    versions.add(step["instructions"])
                if work["attempt"]>1:
                    start=max(start,int(step["name"].rsplit("/",1)[1])+1)
            elif step["produced"] and work["attempt"]>1:
                raw=self._unlock(step["produced"],matter,"step",step["name"],"produced")
                if raw.startswith("{"):
                    value=json.loads(raw)
                    if value.get("answer",{}).get("complete") and value["answer"].get("edition")==work["target"]:
                        material.append("Earlier completed source inspection for this same comparison: "+value["answer"]["words"])
        if self._registry()["faults"]:
            material.append("A product contributor has been withdrawn. Recheck earlier affected work from fresh eligible originals and independent checks; explain corrections and mark any unexamined portions. Never rely on the withdrawn contributor.")
        return {"context":{name:work[name] for name in ("matter","revision","prior","target","source","proof","epoch","attempt")}
                | {"scope":json.loads(work["scope"]),"start":start,"material":material,"models":sorted(models),"versions":sorted(versions),"legacy":bool(legacy)}}

    def _comparison_coverage(self,db,turn,matter,target,allows_missing):
        latest={}
        rows=db.execute("SELECT name,produced FROM step WHERE turn=? AND state='done' AND produced IS NOT NULL",(turn,)).fetchall()
        sources=[row for row in rows if "/library/" in row["name"] or "/review-source/" in row["name"]]
        for row in sorted(sources,key=lambda row:tuple(int(part) for part in row["name"].split("/")[2:])):
            value=json.loads(self._unlock(row["produced"],matter,"step",row["name"],"produced"))
            if value.get("tool") in ("search_the_library","read_exactly"):
                role="review" if "/review-source/" in row["name"] else "lead"
                # Of several things that one search looked for, each is covered or not by itself (CR-20).
                latest|={(role,value["tool"],thing):its for thing,its in value["answer"].get("things") or [(value["given"],value["answer"])]}
        for role in ("lead","review"):
            answers=[(tool,answer) for (owner,tool,_),answer in latest.items() if owner==role]
            if not {"search_the_library","read_exactly"}<={tool for tool,answer in answers if answer.get("complete") and answer.get("edition")==target}:
                return False
            if any(answer.get("edition")!=target or (not answer.get("complete") and not (allows_missing and answer.get("status")=="missing")) for _,answer in answers):
                return False
        return True

    def _affected_copies(self,db,matter,entry,excluded=(),checking=None):
        copies=[]
        related={entry}
        for work in db.execute("SELECT entry,contributors FROM work_provenance WHERE matter=? ORDER BY entry",(matter,)):
            packet=json.loads(self._unlock(work["contributors"],matter,work["entry"],"contributors"))
            if f"M{work['entry']}" not in excluded and set(packet.get("parents",[])) & related:
                related.add(f"M{work['entry']}")
        numbers={labels.read(label).number for label in related}
        for row in db.execute("SELECT id,rendition,state,at FROM private_delivery WHERE matter=? AND state<>'unsent' ORDER BY at,id",(matter,)):
            evidence=json.loads(self._key.unlock(row["rendition"],f"delivery/{row['id']}/rendition"))
            standing=evidence.get("standing") or {}
            if checking and standing.get("work")==checking:
                continue
            notice=bool(numbers & set(standing.get("entries",[])))
            referenced=bool(numbers & set(evidence.get("entries",[]))) or evidence.get("entry") in numbers or notice
            if evidence.get("rendition"):
                file=db.execute("SELECT entry FROM rendition WHERE id=? AND matter=?",(evidence["rendition"],matter)).fetchone()
                referenced=referenced or bool(file and file["entry"] in related)
                if file and file["entry"].startswith("turn-"):
                    scope=db.execute("SELECT scope FROM standing_work WHERE turn=? AND matter=?",(file["entry"],matter)).fetchone()
                    referenced=referenced or bool(scope and related & set(json.loads(scope["scope"])))
            if referenced:
                copies.append({"delivery":row["id"],"certainty":"confirmed" if row["state"]=="confirmed" else "possible",
                               "format":evidence.get("format","comparison notice" if notice else "page"),"at":row["at"]})
        return copies

    def _standing_sources(self,db,matter,point,*,read_by=None):
        """The law that a point names, with its words. A comparison that is being saved may name only what it has read itself (`read_by`). What is saved
        already is given with as much of its law as the matter has: a name that nothing stands behind never keeps the advocate out of their matter."""
        cited={name for found in labels.cited_in(point["reason"]+" "+point["action"]) for name in found.cites if name[0] in ("P","J","S")}
        sources=[]
        for name in sorted(cited):
            source=self._stands_for(db,matter,name)
            if read_by and not (source and db.execute("SELECT 1 FROM shown WHERE matter=? AND turn=? AND label=?",(matter,read_by,name)).fetchone()):
                raise Failure("handover.refused",kind="StandingSource")
            if source:
                sources.append({"label":name,"name":source["points_to"],"words":source["words"]})
        return {"sources":sources} if sources else {}

    def _save_standing(self,db,*,account,turn,hold,target,revision,words,projection,review,figures=None):
        row=self._owned_turn(db,account,turn)
        self._fault_work_guard(db,account=account,turn=turn,hold=hold)
        context=self._standing_context(db,account=account,turn=turn,hold=hold).get("context")
        if not context or (target,revision)!=(context["target"],context["revision"]):
            raise Failure("handover.refused",kind="StandingChanged")
        matter=row["matter"]
        proposed=(projection or {}).get("comparison") or []
        if sorted({point["entry"] for point in proposed})!=sorted(context["scope"]):
            raise Failure("handover.refused",kind="StandingScope")
        candidate=candidate_fingerprint(self._key,matter,turn,revision,"short answer",words,projection)
        proof=db.execute("SELECT * FROM review_assessment WHERE receipt=? AND matter=? AND turn=?",(review,matter,turn)).fetchone()
        if not proof or proof["candidate"]!=candidate:
            raise Failure("handover.refused",kind="ReviewMissing")
        evidence=self._unlock(proof["evidence"],matter,turn,review)
        if (self._key.fingerprint("review",candidate,proof["reader"],proof["setting"],evidence)!=review
                or json.loads(evidence)["mode"]!="full" or json.loads(evidence)["hold"]!=hold):
            raise Failure("handover.refused",kind="ReviewMissing")
        if not self._comparison_coverage(db,turn,matter,target,any(point["state"]=="unexamined" for point in proposed)):
            raise Failure("library.unavailable",kind="IncompleteComparison")
        changed={point["entry"] for point in proposed if point["state"]!="unchanged"}
        clear={point["entry"] for point in proposed if point["state"]=="unchanged"}-changed
        points=[point | self._standing_sources(db,matter,point,read_by=turn) | {"copies":self._affected_copies(db,matter,point["entry"],clear,turn) if point["state"]!="unchanged" else []}
                for point in sorted(proposed,key=_first_things_first)]
        self._validate_outward(db,matter,words,"short answer",projection)
        result={"notice":words,"points":points}
        if projection.get("outward"):
            result["projection"]=projection
        receipt=self._key.fingerprint("checked standing",turn,review,target,json.dumps(result,sort_keys=True,ensure_ascii=False))
        db.execute("UPDATE standing_work SET state='complete',result=?,receipt=?,review=? WHERE turn=?",
                   (self._lock(json.dumps(result,ensure_ascii=False),matter,turn,"standing result"),receipt,review,turn))
        self._record_changes(db,matter,turn,proposed)
        self._count_checks(db,figures)
        self._change_turn(db,row,state="done",worker=None,held_until=None,ended=moment_now())
        return {"saved":"yes","receipt":receipt}

    def _standing_export_source(self,db,*,account,matter,entry):
        row=db.execute("SELECT * FROM standing_work WHERE turn=? AND account=? AND matter=? AND state='complete'",(entry,account,matter)).fetchone()
        if (not row or self._matter_revision(db,matter)>row["revision"] or self._missing_revision(db,matter)
                or row["epoch"]!=self._registry()["epoch"]):
            raise Failure("handover.refused",kind="StandingChanged")
        receipt=self._standing_witness(db,account=account,turn=entry).get("receipt")
        if not receipt:
            raise Failure("handover.refused",kind="StandingReceipt")
        result=json.loads(self._unlock(row["result"],matter,entry,"standing result"))
        projection=result.get("projection") or {}
        outward=projection.get("outward") or {}
        if outward.get("mode") not in ("same","separate") or any(point["state"]=="unexamined" for point in result["points"]):
            raise Failure("handover.refused",kind="ExportChanged")
        words=result["notice"]
        candidate=candidate_fingerprint(self._key,matter,entry,row["revision"],"short answer",words,projection)
        proof=db.execute("SELECT * FROM review_assessment WHERE receipt=? AND matter=? AND turn=? AND candidate=?",(row["review"],matter,entry,candidate)).fetchone()
        if not proof or self._key.fingerprint("review",candidate,proof["reader"],proof["setting"],
                self._unlock(proof["evidence"],matter,entry,row["review"]))!=row["review"]:
            raise Failure("handover.refused",kind="ReviewMissing")
        self._fault_check_values({"reader":proof["reader"],"setting":proof["setting"],"edition":row["target"],
            "steps":[dict(step) for step in db.execute("SELECT model,instructions,stamp AS release FROM step WHERE turn=?",(entry,))]})
        self._validate_outward(db,matter,words,"short answer",projection)
        text=outward["rendered"]
        return {"key":self._key.fingerprint("standing export",receipt,text),"review":receipt,
                "text":text,"draft":False,"comparison_scope":json.loads(row["scope"]),
                **({"protection":projection["protection"]} if projection.get("protection") else {})}

    def _protect_standing_export(self,db,matter,entry):
        # A later part of the same work can take back an earlier one (CR-09).
        if labels.read(entry).number in self._taken_back(db,matter):
            raise Failure("handover.refused",kind="StandingChanged")
        for work in db.execute("SELECT * FROM standing_work WHERE matter=? AND state<>'stale' ORDER BY made DESC,turn DESC",(matter,)):
            if entry not in json.loads(work["scope"]):
                continue
            if work["state"]!="complete":
                raise Failure("handover.refused",kind="StandingChanged")
            result=self._standing_result(db,work)
            points=[point for point in result.get("points",[]) if point["entry"]==entry]
            if not points or any(point["state"]!="unchanged" for point in points):
                raise Failure("handover.refused",kind="StandingChanged")
            return

    def _standing_witness(self,db,*,account,turn):
        row=self._owned_turn(db,account,turn)
        found=db.execute("SELECT * FROM standing_work WHERE turn=? AND account=?",(turn,account)).fetchone()
        if not found:
            return {"receipt":None}
        if found["state"]=="stale" and row["state"]=="done":
            return {"receipt":None,"cancelled":self._key.fingerprint("cancelled standing",account,turn,found["proof"])}
        if found["state"]!="complete":
            return {"receipt":None}
        result=json.loads(self._unlock(found["result"],found["matter"],turn,"standing result"))
        expected=self._key.fingerprint("checked standing",turn,found["review"],found["target"],json.dumps(result,sort_keys=True,ensure_ascii=False))
        if expected!=found["receipt"] or row["state"]!="done":
            raise Failure("handover.refused",kind="StandingReceipt")
        return {"receipt":expected}

    def _record_changes(self,db,matter,checked_by,points):
        per_entry={}
        seen=set()
        for point in points or []:
            number=labels.read(point["entry"]).number
            topic=point.get("topic") or ""
            if (number,topic) in seen or not db.execute("SELECT 1 FROM entry WHERE matter=? AND number=? AND whose='reply'",(matter,number)).fetchone():
                raise Failure("handover.refused",kind="StandingScope")
            seen.add((number,topic))
            per_entry.setdefault(number,[]).append(point)
        for number,findings in per_entry.items():
            before=db.execute("SELECT finding FROM work_change WHERE matter=? AND entry=? AND checked_by=?",(matter,number,checked_by)).fetchone()
            if before:
                # A later part of the same work (CR-09) adds to what an earlier one found, and settles again what both speak of.
                topics={point.get("topic") or "" for point in findings}
                findings=[point for point in json.loads(self._unlock(before["finding"],matter,number,checked_by,"change")) if (point.get("topic") or "") not in topics]+findings
            states={point["state"] for point in findings}
            state="changed" if "changed" in states else "unexamined" if "unexamined" in states else "unchanged"
            db.execute("INSERT INTO work_change VALUES (?,?,?,?,?) ON CONFLICT(matter,entry,checked_by) DO UPDATE SET state=excluded.state,finding=excluded.finding",
                       (matter,number,checked_by,state,self._lock(json.dumps(findings,ensure_ascii=False),matter,number,checked_by,"change")))

    def _actual_work_edition(self,db,matter,turn):
        editions=set()
        for row in db.execute("SELECT name,produced FROM step WHERE turn=? AND state='done' AND produced IS NOT NULL",(turn,)):
            if "/library/" in row["name"] or "/review-source/" in row["name"]:
                raw=self._unlock(row["produced"],matter,"step",row["name"],"produced")
                if raw.startswith('{"receipt":'):
                    value=json.loads(raw)
                    answer=value["answer"]
                    if counts_as(value["tool"]) in FULL_READING and answer.get("complete") and answer.get("edition"):
                        editions.add(answer["edition"])
        return next(iter(editions)) if len(editions)==1 else None

    def _record_work_provenance(self,db,matter,entry,turn,edition,review,projection,words):
        contributors=[]
        for row in db.execute("SELECT name,model,instructions,stamp,produced FROM step WHERE turn=? AND state='done' ORDER BY name",(turn,)):
            item={"step":row["name"],"model":row["model"],"instructions":row["instructions"],"release":row["stamp"]}
            if row["produced"]:
                raw=self._unlock(row["produced"],matter,"step",row["name"],"produced")
                if raw.startswith("{"):
                    value=json.loads(raw)
                    if isinstance(value,dict) and isinstance(value.get("answer"),dict):
                        item["source"]={key:value["answer"].get(key) for key in ("edition","labels","coverage","complete")}
            contributors.append(item)
        for row in db.execute("SELECT label,step FROM shown WHERE matter=? AND turn=?",(matter,turn)):
            source=self._stands_for(db,matter,row["label"])
            if source:
                contributors.append({"label":row["label"],"step":row["step"],"edition":source.get("library"),
                                     "identity":source.get("points_to"),"document":source.get("document"),"place":source.get("place"),"version":source.get("version_digest") or source.get("version")})
        for row in db.execute("SELECT id,account,packet FROM paper_intake WHERE matter=? AND state='submitted' ORDER BY order_no",(matter,)):
            packet=json.loads(self._unlock(row["packet"],row["account"],matter,row["id"],"evidence"))
            contributors.append({"paper":row["id"],"digest":packet["clearance"]["digest"],"submitted_revision":packet["submitted_revision"],
                                 "reader":packet["clearance"]["reading"],"method":[packet["clearance"]["reading"],packet["clearance"]["scanner"]],
                                 "policy":packet["clearance"]["policy"],
                                 "pages":[{"anchor":page["anchor"],"translation":page.get("translation",{}).get("version"),
                                           "revision":page.get("translation",{}).get("revision")} for page in packet["pages"]]})
        owner=db.execute("SELECT account FROM matter WHERE id=?",(matter,)).fetchone()[0]
        for use in (projection or {}).get("folder_uses") or []:
            row=db.execute("SELECT projection,revision FROM folder_item WHERE account=? AND item=? AND revision=?",
                           (owner,use["item"],use["revision"])).fetchone()
            if row:
                approved=json.loads(self._unlock(row["projection"],owner,use["item"],row["revision"],"folder projection"))
                contributors.append({"folder":use["item"],"revision":row["revision"],"model":approved["proposer"],
                                     "reader":approved["reviewer"],"policy":approved["policy"]})
        if review:
            proof=db.execute("SELECT reader,setting FROM review_assessment WHERE receipt=?",(review,)).fetchone()
            if proof:contributors.append({"review":review,"reader":proof["reader"],"setting":proof["setting"]})
        prior=set(re.findall(r"(?<![A-Za-z0-9])M[1-9][0-9]*(?![A-Za-z0-9])",words))
        prior.update(point["entry"] for point in (projection or {}).get("comparison") or [])
        previous=((projection or {}).get("draft") or {}).get("previous")
        if previous:
            prior.add(previous)
        actual={f"M{row['number']}" for row in self._work_rows(db,matter) if row["number"]<entry}
        addressed={point["entry"] for point in (projection or {}).get("comparison") or [] if point["state"]!="unexamined"} if review else set()
        packet={"release":stamp(library=edition),"contributors":contributors,"parents":sorted(actual),
                "explicit_parents":sorted(actual & prior),"addressed":sorted(addressed & actual)}
        raw=json.dumps(packet,sort_keys=True,ensure_ascii=False)
        proof=self._key.fingerprint("work contributors",matter,str(entry),raw)
        db.execute("INSERT INTO work_provenance VALUES (?,?,?,?,?)",(matter,entry,edition or "unestablished",proof,self._lock(raw,matter,entry,"contributors")))

    def _add_reader(self,db,matter,entry,review):
        """An independent reading that came after a reply was shown (CR-17) is one of its makers as well."""
        row=db.execute("SELECT contributors FROM work_provenance WHERE matter=? AND entry=?",(matter,entry)).fetchone()
        proof=db.execute("SELECT reader,setting FROM review_assessment WHERE receipt=?",(review,)).fetchone()
        packet=json.loads(self._unlock(row["contributors"],matter,entry,"contributors"))
        packet["contributors"].append({"review":review,"reader":proof["reader"],"setting":proof["setting"]})
        raw=json.dumps(packet,sort_keys=True,ensure_ascii=False)
        db.execute("UPDATE work_provenance SET proof=?,contributors=? WHERE matter=? AND entry=?",
                   (self._key.fingerprint("work contributors",matter,str(entry),raw),self._lock(raw,matter,entry,"contributors"),matter,entry))
