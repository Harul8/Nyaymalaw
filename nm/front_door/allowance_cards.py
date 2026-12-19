"""P2 allowance contracts for synthetic Phase 4 work."""
from nm.shared.cards import Card, Task, either, fingerprint, group, identifier, one_of, optional, required, whole_number, words, yes_or_no

_account = required(identifier("user"), "authorised account")
_unit = either(identifier("request"), identifier("turn"))
_balance = dict(settled=required(whole_number(), "settled allowance"),
                held=required(whole_number(), "outstanding reservations"),
                available=required(whole_number(), "available allowance"),
                funded=required(whole_number(), "denominator from the last positive funding event"),
                revision=required(whole_number(), "current account allowance revision"),
                suspended=required(yes_or_no(), "whether normal work is suspended"))

H52 = Card("H52", "Read allowance", "front door", "web page",
           "Current allowance after the due Indian calendar adjustment.",
           {"balance": Task("Read current position.", takes={"account": _account}, gives=_balance)},
           failures=("access.keeping_failed", "records.balance_differs"), side_effects="At most one monthly adjustment", bound=10)

H70 = Card("H70", "Reserve and settle", "front door", "turn runner",
           "Keep original synthetic work entitlements across retry and settlement.",
           {"reserve": Task("Reserve original work once.", takes={"account": _account, "unit": required(_unit, "original work unit"),
                      "original": optional(_unit, "covered original work unit"),
                      "standing_proof": optional(fingerprint(), "exact P5 standing work entitlement"),
                      "hold":optional(whole_number(1),"current worker lease for standing work")},
                      gives={**_balance, "unit": required(_unit, "original unit"),
                             "state": required(one_of("held", "earned", "cancelled"), "current entitlement position"),
                             "earned": required(whole_number(), "amount already earned"),
                             "rule": required(words(), "original rule"), "cap": required(whole_number(), "original reserved maximum"),
                             "agreed": required(whole_number(), "original earning amount")}),
            "finish": Task("Settle only an evidenced original outcome.", takes={"account": _account, "unit": required(_unit, "original work unit"),
                       "outcome": required(one_of("earned", "cancelled", "uncertain"), "proved outcome or hold"),
                       "amount": required(whole_number(), "proved earning"), "rule": required(words(), "original rule"),
                       "evidence": required(fingerprint(), "checked outcome evidence")},
                       gives={**_balance, "unit": required(_unit, "original unit"),
                              "state": required(one_of("held", "earned", "cancelled"), "durable entitlement position"),
                              "earned": required(whole_number(), "amount earned")})},
           failures=("access.allowance_used", "access.suspended", "records.balance_differs", "access.not_yours"),
           side_effects="Original cap held and settled once, or retained when uncertain", bound=10)

H11 = Card("H11", "Owner allowance change", "front door", "owner's console",
           "Apply a current authorised synthetic change.",
           {"adjust": Task("Change grant, credit, plan or suspension once.", takes={
               "account": _account, "operation": required(identifier("request"), "original owner operation"),
               "proof": required(fingerprint(), "current designated owner session proof"),
               "owner_view": required(fingerprint(),"current protected owner view"),
               "expected": required(whole_number(), "observed allowance revision"),
               "action": required(one_of("grant", "credit", "plan", "suspend", "lift"), "approved action"),
               "reason": required(words(), "owner's reason"), "amount": required(whole_number(), "synthetic allowance units"),
               "begins": required(words(), "plan start date, or empty"), "ends": required(words(), "plan end date, or empty"),
               "unit": optional(_unit, "earning identity being credited")}, gives=_balance),
            "change_settings": Task("Change the synthetic trial allowance or daily joining limit once.", takes={
                "operation": required(identifier("request"), "original owner operation"),
                "proof": required(fingerprint(), "current designated owner session proof"),
               "owner_view": required(fingerprint(),"current protected owner view"),
                "expected": required(whole_number(), "observed settings revision"),
                "action": required(one_of("trial", "daily"), "which setting changes"),
                "reason": required(words(), "owner's reason"),
                "amount": required(whole_number(), "new synthetic amount or daily joining count")},
                gives={"trial": required(whole_number(), "trial units"), "daily": required(whole_number(), "daily joining count"),
                       "revision": required(whole_number(), "current settings revision")})},
           failures=("access.not_yours", "access.not_signed_in", "records.balance_differs", "handover.refused"),
           side_effects="Record owner identity, reason and applied revision", bound=10)

_actual_position = {"account": _account,
                    "attempt": required(identifier("sending"), "original outgoing attempt"),
                    "revision": required(whole_number(0), "verified receipt revision, or zero while awaiting first evidence"),
                    "amount": required(whole_number(), "cumulative actual cost in millionths of USD"),
                    "finality": required(one_of("pending", "final", "disputed"), "current billing state"),
                    "fingerprint": required(fingerprint(), "verified cost receipt identity"),
                    "at": required(words(), "original occurrence time")}

H72 = Card("H72", "Apply actual expense totals", "front door", "records",
           "Apply the independently verified latest cumulative provider position with no user debit.",
           {"apply": Task("Apply an expense revision once.", takes=_actual_position,
                    gives={"known": required(whole_number(), "confirmed subtotal"),
                           "pending": required(whole_number(), "pending attempts"),
                           "disputed": required(whole_number(), "disputed attempts"),
                           "state": required(one_of("accepted", "unchanged", "older", "disputed"), "projection result"),
                           "applied": required(group(**_actual_position), "the actual stored position, not an assumed acknowledgement")})},
           failures=("records.balance_differs", "access.not_yours"), side_effects="Actual expense projection only", bound=10, version=2)
