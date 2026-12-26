"""P3's narrow S26 account administration. Matter content has no route here."""
from __future__ import annotations

import json

from nm import records
from nm.front_door import H11
from nm.records.cards import H54, H74
from nm.matter_store.cards import H13,H66,H89,H94
from nm.shared.cards import Card, Task, fingerprint, one_of, required, words
from nm.shared.failures import Failure


PANELS = ("today","turns","accounts","settings","feedback","checks")
H58 = Card("H58","Owner panel","owner console","front door","Open one safe scoped owner panel.",
           {"panel": Task("Open the exact typed panel.",{"proof":required(fingerprint(),"current owner proof"),
                          "panel":required(one_of(*PANELS),"selected panel"), "owner_view":required(fingerprint(),"current protected owner view")},
                         {"panel":required(one_of(*PANELS),"selected panel"),"payload":required(words(),"safe panel projection")})},
           failures=("access.not_yours","access.signin_failed","records.unwritable"),side_effects="None",bound=10,version=2)

H59 = Card("H59", "Owner console account action", "owner console", "front door",
           "An explicit reviewed account change with live owner proof.",
           {"adjust": Task("Apply an authorised adjustment.",
                           takes={**{name: spec for name, spec in H11.tasks["adjust"].takes.items() if name != "account"},
                                  "target": required(fingerprint(), "opaque account reference")},
                           gives=H11.tasks["adjust"].gives),
            "settings": Task("Apply an explicit global allowance setting.", takes=H11.tasks["change_settings"].takes,
                             gives=H11.tasks["change_settings"].gives)},
           failures=("access.not_yours", "access.not_signed_in", "access.signin_failed", "access.keeping_failed",
                     "records.balance_differs", "handover.refused"),
           side_effects="One reviewed synthetic allowance adjustment", bound=10)


class Console:
    def __init__(self, accounts, store=None):
        self._accounts, self._store = accounts, store
        self.panel = H58.provides("panel",self._panel)
        self._adjust = H11.uses("adjust", H11.provides("adjust", self._apply))
        self._settings = H11.uses("change_settings", H11.provides("change_settings", self._apply_settings))
        self.adjust = H59.provides("adjust", self._reviewed_adjustment)
        self.change_settings = H59.provides("settings", self._reviewed_settings)

    def _panel(self, *, proof, panel, owner_view):
        fresh=panel!="accounts"
        authority = self._accounts.private.owner_view_authority(proof,owner_view,fresh=fresh)
        if panel == "today":
            data = self.operations(proof,owner_view)
        elif panel == "accounts":
            data = self.overview(proof,owner_view)
        elif panel == "settings":
            activity = records.owner_coded_activity()
            data = {"settings":self._accounts.allowance.settings(),"approvals":activity["approvals"],
                    "faults":self._accounts.private.faults.read()}
        elif panel == "turns":
            activity = records.owner_coded_activity()
            data = {"events":activity["events"],"reconciled":H54.uses("status",records.actual_totals_status)()["reconciled"]}
        elif panel == "checks":
            data = H94.uses("check_figures", self._store.check_figures)(proof=proof,owner_view=owner_view)
        else:
            data = H13.uses("feedback_list", self._store.feedback_list)(proof=proof,owner_view=owner_view)
        if authority != self._accounts.private.owner_view_authority(proof,owner_view,fresh=fresh):
            raise Failure("access.not_yours")
        return {"panel":panel,"payload":json.dumps(data,ensure_ascii=False)}

    def fault_change(self,proof,owner_view,action,fields):
        with self._accounts.private.owner_exclusion():
            self._accounts.private.owner_view_authority(proof,owner_view)
            method=self._accounts.private.faults.withdraw if action=="withdraw" else self._accounts.private.faults.classify
            return records.H87.uses(action,method)(proof=proof,owner_view=owner_view,**fields)

    def fault_status(self,proof,owner_view,fault,contacts=False,cursor=None):
        authority=self._accounts.private.owner_view_authority(proof,owner_view)
        fields={"proof":proof,"owner_view":owner_view,"fault":fault,"cursor":cursor}
        if contacts:
            found=H66.uses("fault_contacts",self._store.fault_contacts)(**fields)
            result={"contacts":[self._accounts.urgent_contact(proof,owner_view,account) for account in found["accounts"]],
                    **({"cursor":found["cursor"]} if found.get("cursor") else {})}
        else:
            found=H89.uses("fault_owner_status",self._store.fault_owner_status)(**fields)
            result=json.loads(found["summary"])
        if authority!=self._accounts.private.owner_view_authority(proof,owner_view):
            raise Failure("access.not_yours")
        return result

    def feedback(self, proof, owner_view, feedback):
        authority = self._accounts.private.owner_view_authority(proof,owner_view)
        found = H13.uses("feedback_read",self._store.feedback_read)(proof=proof,owner_view=owner_view,feedback=feedback)
        if authority != self._accounts.private.owner_view_authority(proof,owner_view):
            raise Failure("access.not_yours")
        return found

    def overview(self, proof, owner_view):
        self._accounts.private.owner_view_authority(proof,owner_view,fresh=False)
        overview = self._accounts.owner_overview(proof)
        actual = H54.uses("status", records.actual_totals_status)()
        self._accounts.private.owner_view_authority(proof,owner_view,fresh=False)
        return overview | {"settings": self._accounts.allowance.settings(), "actual_reconciled": actual["reconciled"]}

    def operations(self, proof, owner_view):
        self._accounts.private.owner_view_authority(proof,owner_view)
        observed = H74.uses("inspect", records.operational_snapshot)()
        self._accounts.private.owner_view_authority(proof,owner_view)
        return observed

    def _reviewed_adjustment(self, *, proof, owner_view, target, **fields):
        with self._accounts.private.owner_exclusion():
            self._accounts.private.owner_view_authority(proof,owner_view)
            account = self._accounts.owner_target(proof,target)
            return self._adjust(proof=proof,owner_view=owner_view,account=account,**fields)

    def _apply(self, *, account, proof, owner_view, **fields):
        # P2 independently checks current fresh owner authority in the write that applies the effect.
        if self._accounts.positions is None:
            raise Failure("access.keeping_failed", kind="AllowanceProtection")
        return self._accounts.allowance.adjust(account, authorize=lambda db: self._accounts.private.owner_view_authority_in(db,proof,owner_view),
                                               invalidate=self._accounts.security.invalidate_all, **fields)

    def grant_dollars(self, *, proof, owner_view, target, dollars, reason):
        """DR-044: the retired Admin area's dollar allowance, given from the console under fresh owner proof."""
        with self._accounts.private.owner_exclusion():
            self._accounts.private.owner_view_authority(proof,owner_view)
            account = self._accounts.owner_target(proof,target)
            if self._accounts.positions is None:
                raise Failure("access.keeping_failed", kind="AllowanceProtection")
            try:
                return self._accounts.grant_dollars(account, dollars, reason,
                                                    authorize=lambda db: self._accounts.private.owner_view_authority_in(db,proof,owner_view))
            except ValueError as wrong:
                raise Failure("handover.refused", kind="DollarGrant") from wrong

    def _reviewed_settings(self, *, proof, owner_view, **fields):
        with self._accounts.private.owner_exclusion():
            self._accounts.private.owner_view_authority(proof,owner_view)
            return self._settings(proof=proof,owner_view=owner_view,**fields)

    def _apply_settings(self, *, proof, owner_view, **fields):
        if self._accounts.positions is None:
            raise Failure("access.keeping_failed", kind="AllowanceProtection")
        return self._accounts.allowance.change_settings(authorize=lambda db: self._accounts.private.owner_view_authority_in(db,proof,owner_view), **fields)
