"""P12 H87 product exclusions, separate from recipient impact.

The isolated protected witness is the authoritative durable register. A
withdrawal is a permanent exclusion; classification and repair advance it.
"""
from __future__ import annotations

import re

from nm.shared import identifiers
from nm.shared.cards import Card, Task, fingerprint, group, identifier, many, one_of, optional, required, whole_number, words, yes_or_no
from nm.shared.failures import Failure
from nm.shared.locking import issue_exclusion

FIELDS=("model","reader","instructions","setting","edition","version","document","digest","method","renderer","release","policy","review","step")
SELECTOR=group(field=required(one_of(*FIELDS),"immutable contributor kind"),value=required(words(),"exact immutable identifier"))
FAULT=group(fault=required(identifier("request"),"opaque fault reference"),selector=required(SELECTOR,"withdrawn contributor"),
            reason=required(one_of("model error","source error","reader error","checking error","rendering error","product error"),"coded reason"),
            harm=required(one_of("urgent","ordinary"),"highest plausible harm"),
            effect=required(one_of("unclassified","confirmed","possible","harmless"),"current classification"),
            epoch=required(whole_number(1),"original withdrawal epoch"),
            successor=optional(words(),"new independently verified contributor"),proof=optional(fingerprint(),"repair evidence"))
REGISTER={"epoch":required(whole_number(1),"current withdrawal epoch"),"faults":required(many(FAULT),"permanent exclusions")}
OWNER={"proof":required(fingerprint(),"current designated provider proof"),"owner_view":required(fingerprint(),"current protected owner view")}
H87=Card("H87","Withdraw faulty contributor","records","owner console",
    "Commit an exact permanent exclusion before recipient classification.",
    {"read":Task("Read local current exclusion registry.",{},REGISTER),
     "withdraw":Task("Commit one exact stop before assessment.",
       {**OWNER,"expected":required(whole_number(1),"current epoch"),"operation":required(identifier("request"),"exact operation"),
        "selector":required(SELECTOR,"exact contributor"),"reason":required(one_of("model error","source error","reader error","checking error","rendering error","product error"),"coded reason"),
        "harm":required(one_of("urgent","ordinary"),"harm order")},REGISTER),
     "classify":Task("Record assessed product effect without restoring withdrawn contributor.",
       {**OWNER,"expected":required(whole_number(1),"current epoch"),"operation":required(identifier("request"),"exact operation"),
        "fault":required(identifier("request"),"existing exclusion"),"effect":required(one_of("confirmed","possible","harmless"),"assessed effect"),
        "successor":optional(words(),"new exact fixed identity"),"repair_proof":optional(fingerprint(),"independent repair evidence")},REGISTER)},
    failures=("handover.refused","store.busy","access.not_yours"),side_effects="Protected permanent register advance",bound=5)


def contributor_matches(value, selector):
    """Exact field identity in typed contributor records, including nested receipts."""
    if isinstance(value,dict):
        for field,part in value.items():
            if field==selector["field"] and (part==selector["value"] or isinstance(part,list) and selector["value"] in part):
                return True
            if contributor_matches(part,selector):
                return True
    elif isinstance(value,list):
        return any(contributor_matches(part,selector) for part in value)
    return False


def current_register(positions):
    if positions is None:
        # Historical in-memory exercises have no actual exclusion authority.
        return {"epoch":1,"faults":[]}
    head=positions.read("private-fault-gate")
    if head is None or head.payload.get("state") not in ("clear","active"):
        raise Failure("store.busy",kind="FaultPosition")
    if head.payload["state"]=="active" and not isinstance(head.payload.get("faults"),list):
        raise Failure("store.busy",kind="FaultPosition")
    return {"epoch":head.sequence,"faults":head.payload.get("faults",[])}


class FaultRegister:
    def __init__(self,positions,key,lock,verify_repair=None,authorize=None):
        self.positions,self.key,self.lock,self.verify_repair=positions,key,lock,verify_repair
        self.authorize=authorize
        self.read=H87.provides("read",self._read)
        self.withdraw=H87.provides("withdraw",self._withdraw)
        self.classify=H87.provides("classify",self._classify)

    def exclusion(self):
        return issue_exclusion(self.key,"product exclusion registry")

    def _read(self):
        if self.positions is None:
            raise Failure("store.busy",kind="FaultPosition")
        return current_register(self.positions)

    def assess(self):
        return self._read()["epoch"]

    def check(self,contributor):
        if any(contributor_matches(contributor,one["selector"]) for one in self._read()["faults"]):
            raise Failure("handover.refused",kind="ContributorWithdrawn")

    def set(self,expected,state):
        """Legacy isolated continuity fixture only. Never erase actual exclusions."""
        if self.positions is None or state not in ("clear","unknown","withdrawn"):
            raise Failure("handover.refused")
        with self.exclusion(),self.lock:
            head=self.positions.read("private-fault-gate")
            if head and head.payload.get("state")=="active":
                raise Failure("handover.refused")
            return self.positions.commit("private-fault-gate",expected,"fault/"+identifiers.new("request"),{"state":state}).sequence

    def _change(self, expected, operation, action, fields, proof, owner_view):
        if self.positions is None or self.authorize is None:
            raise Failure("store.busy")
        with self.exclusion(),self.lock:
            authority=self.authorize(proof,owner_view)
            recorded=self.positions.replay("product-fault/"+operation)
            if recorded:
                if recorded.payload.get("owner")!=authority or recorded.payload.get("action")!=action or recorded.payload.get("fields")!=fields or recorded.sequence!=expected+1:
                    raise Failure("handover.refused",kind="RequestConflict")
                return {"epoch":recorded.sequence,"faults":recorded.payload["faults"]}
            current=self._read()
            if current["epoch"]!=expected:
                raise Failure("handover.refused",kind="FaultChanged")
            faults=[dict(one) for one in current["faults"]]
            if action=="withdraw":
                value=fields["selector"]["value"]
                if not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,200}",value) or any(one["selector"]==fields["selector"] for one in faults):
                    raise Failure("handover.refused")
                faults.append({"fault":operation,**fields,"effect":"unclassified","epoch":expected+1})
            else:
                record=next((one for one in faults if one["fault"]==fields["fault"]),None)
                if record is None:
                    raise Failure("access.not_yours")
                successor,proof=fields.get("successor"),fields.get("proof")
                if fields["effect"]=="harmless" or successor or proof:
                    if (not successor or successor==record["selector"]["value"] or not proof or self.verify_repair is None
                            or not self.verify_repair(record,successor,proof)):
                        raise Failure("handover.refused",kind="RepairUnverified")
                    record.update(successor=successor,proof=proof)
                record["effect"]=fields["effect"]
            # Protected durable stop is the first effect; no impact computation runs inside this gate.
            saved=self.positions.commit("private-fault-gate",expected,"product-fault/"+operation,
                {"state":"active","faults":faults,"action":action,"fields":fields,"owner":authority})
            return {"epoch":saved.sequence,"faults":faults}

    def _withdraw(self,*,expected,operation,selector,reason,harm,proof,owner_view):
        return self._change(expected,operation,"withdraw",{"selector":selector,"reason":reason,"harm":harm},proof,owner_view)

    def _classify(self,*,expected,operation,fault,effect,proof,owner_view,successor=None,repair_proof=None):
        fields={"fault":fault,"effect":effect,"successor":successor,"proof":repair_proof}
        return self._change(expected,operation,"classify",fields,proof,owner_view)
