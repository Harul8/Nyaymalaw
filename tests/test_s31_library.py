"""S31 · library controls rechecked (register "Library controls"; R12): restoring the previous edition separately cannot let a
historical view change a current inquiry. The seven caveat probes AA1-AA7 are rerun from their owning tests
(tests/authority_sources/test_library.py test_aa1..test_aa7 and tests/test_s10_research.py test_ft10_t14) on the final
candidate; this file adds the edition-restore combination. Synthetic library stand-in; no real held library (P-LIB).
"""
from __future__ import annotations

from nm.shared import identifiers
from standins.gateway import Scripted, hand_in, in_order
from standins.library import LibraryStandIn, PASSAGES
from tests.engine.test_lead import Turn
from tests.test_s11_review import OPEN, SEARCH, decision
from tests.test_s44_standing import BEFORE, E1, E2, EXACT, ISSUE, NEW, OLD, engine

CURRENT = "On the current edition the Invented Notice Act permits electronic notice [P1]."


def test_s31_restoring_the_previous_edition_cannot_change_a_current_inquiry():
    old = Turn(in_order(SEARCH, OPEN, hand_in(BEFORE, form="short answer")), words=OLD)
    library = LibraryStandIn(old.store, edition=E1)
    old_scope = dict(account=old.account, matter=old.matter)
    reader = Scripted(in_order(SEARCH, OPEN, decision("full")), identity="stand-in-review")
    assert engine(old.store, old.model, reader, library).run_turn(**old_scope, turn=old.turn, hold=old.hold)["saved"] == "yes"
    earlier_old = old.store.conversation(**old_scope)

    # The library moves to E2; a current inquiry in another matter of the same account is answered on E2.
    library.edition, library._passages = E2, PASSAGES + (NEW,)
    sent = old.store.send(account=old.account, matter="new", expected_revision=0, words="CEDAR-9. Can notice be sent electronically?",
                          request=identifiers.new("request"))
    current_scope = dict(account=old.account, matter=sent["matter"])
    hold = old.store.claim(account=old.account, turn=sent["turn"], worker=identifiers.new("job"), seconds=120)["hold"]
    lead = Scripted(in_order(ISSUE, EXACT, hand_in(CURRENT, form="short answer")))
    reader = Scripted(in_order(ISSUE, EXACT, decision("full")), identity="stand-in-review")
    assert engine(old.store, lead, reader, library).run_turn(**current_scope, turn=sent["turn"], hold=hold)["saved"] == "yes"
    current = old.store.conversation(**current_scope)
    assert CURRENT in current["entries"][-1]["words"]
    settled = old.store.open(**current_scope)

    # The previous edition is restored separately and the older matter's historical view is opened on it.
    library.edition, library._passages = E1, PASSAGES
    historical = old.store.plan_standing(**old_scope, edition=E1)["standing"]
    assert historical == {"state": "current", "edition": E1}

    # The current inquiry is unchanged: same words, same edition, no new work queued for it, and its standing on E1 is
    # reported as not current rather than rewritten.
    assert old.store.conversation(**current_scope) == current
    assert old.store.conversation(**old_scope) == earlier_old
    untouched = old.store.open(**current_scope)
    assert (untouched["turn"], untouched["turn_id"], untouched["revision"]) == (settled["turn"], settled["turn_id"], settled["revision"])
    restored_view = old.store.plan_standing(**current_scope, edition=E1)["standing"]
    # Planning the current matter on the restored edition makes its E2 reply historical and queues a minimum-change
    # comparison; it never rewrites the reply.
    assert (restored_view["state"], restored_view["edition"], restored_view["prior"], restored_view["scope"]) == ("pending", E1, E2, ["M2"])
    assert "Earlier work remains historical" in restored_view["notice"]
    assert old.store.conversation(**current_scope) == current
