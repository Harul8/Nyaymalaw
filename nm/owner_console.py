"""P3's narrow S26 account administration. Matter content has no route here."""
from __future__ import annotations

from nm import records
from nm.front_door import H11
from nm.records.cards import H54, H74
from nm.shared.cards import Card, Task, fingerprint, required
from nm.shared.failures import Failure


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
    def __init__(self, accounts):
        self._accounts = accounts
        self._adjust = H11.uses("adjust", H11.provides("adjust", self._apply))
        self._settings = H11.uses("change_settings", H11.provides("change_settings", self._apply_settings))
        self.adjust = H59.provides("adjust", self._reviewed_adjustment)
        self.change_settings = H59.provides("settings", self._reviewed_settings)

    def overview(self, proof):
        self._accounts.owner_authority(proof)
        overview = self._accounts.owner_overview(proof)
        actual = H54.uses("status", records.actual_totals_status)()
        self._accounts.owner_authority(proof)
        return overview | {"settings": self._accounts.allowance.settings(), "actual_reconciled": actual["reconciled"]}

    def operations(self, proof):
        # Read current owner authorisation on both sides of the sensitive P12 read.
        self._accounts.owner_authority(proof, fresh=True)
        observed = H74.uses("inspect", records.operational_snapshot)()
        self._accounts.owner_authority(proof, fresh=True)
        return observed

    def _reviewed_adjustment(self, *, proof, target, **fields):
        self._accounts.owner_authority(proof, fresh=True)
        account = self._accounts.owner_target(proof, target)
        return self._adjust(proof=proof, account=account, **fields)

    def _apply(self, *, account, proof, **fields):
        # P2 independently checks current fresh owner authority in the write that applies the effect.
        if self._accounts.positions is None:
            raise Failure("access.keeping_failed", kind="AllowanceProtection")
        return self._accounts.allowance.adjust(account, authorize=lambda db: self._accounts.owner_authority_in(db, proof, fresh=True),
                                               invalidate=self._accounts.security.invalidate_all, **fields)

    def _reviewed_settings(self, *, proof, **fields):
        self._accounts.owner_authority(proof, fresh=True)
        return self._settings(proof=proof, **fields)

    def _apply_settings(self, *, proof, **fields):
        if self._accounts.positions is None:
            raise Failure("access.keeping_failed", kind="AllowanceProtection")
        return self._accounts.allowance.change_settings(authorize=lambda db: self._accounts.owner_authority_in(db, proof, fresh=True), **fields)
