"""The worker program: turns, papers and NM's own jobs (docs/02_architecture.md, AD-7). It answers no web request.

    python -m nm.worker [--data FOLDER] [--library FOLDER]

`--library` is the folder that holds `legal_database`. Without it, that is the folder NM's own code is in.
"""
from __future__ import annotations

import sys
import threading
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from nm import matter_store, program
from nm.authority_sources import Library
from nm.authority_sources.library import SEALED, approved_edition
from nm.checks import Checks
from nm.engine import Engine
from nm.front_door.accounts import Accounts, upgrade
from nm.gateway import Gateway
from nm.installation import KEY, has_positions, open_rehearsal_positions
from nm.matter_store.cards import H26
from nm.paper_reader.live import live_reader
from nm.records import say, watch, reconcile_actual, record_failure, use_protected_positions
from nm.shared import identifiers, locking
from nm.shared.failures import ROOT, Failure
from nm.shared.place import folder_given
from nm.shared.rehearsal import Rehearsal
from nm.turn_runner import GoOn
from nm.turn_runner.loop import Loop
from nm.turn_runner.runner import Runner

NAME = "worker"


def library_place() -> Path:
    return Path(sys.argv[sys.argv.index("--library") + 1]) if "--library" in sys.argv else ROOT


def work(stopping: threading.Event, gateway: Any = None, library: Callable[[SimpleNamespace], Any] | None = None,
         *, rehearsal: Rehearsal | None = None, positions=None, folder_policy=None, reviewer=None) -> None:
    """`gateway`, and the `library` made with the store, are given where a stand-in takes the real one's place."""
    folder = rehearsal.folder if rehearsal else folder_given(sys.argv)
    key = locking.find(folder / KEY)
    own_positions = positions is None and (rehearsal is not None or has_positions(folder))
    if own_positions:
        positions = open_rehearsal_positions(folder)
    if positions is not None:
        use_protected_positions(positions)
    upgrade(folder, key)
    access = Accounts.in_folder(folder, key, positions=positions)
    kept = matter_store.open_store(folder, key, positions=positions, folder_policy=folder_policy if rehearsal and rehearsal.mode == "scripted" else None,
                                   reader=None if rehearsal else live_reader(folder))
    store = matter_store.asked_by_card(kept)
    program.when_asked_to_stop(stopping, kept.stop_waiting)
    allowance = access.allowance
    origin = H26.uses("earning_origin", store.earning_origin)

    if library:
        actual_library = library(store)
    else:
        # The sealed records in the data folder, where seal_library made them; without them the library's own, which carry no fingerprints.
        sealed = folder / SEALED if (folder / SEALED).is_dir() else None
        actual_library = Library(store, library_place(), lineage=sealed,
                                 expected_edition=approved_edition(sealed or library_place() / ".nm" / "retrieval"))
        threading.Thread(target=actual_library.verify_now, name="library check", daemon=True).start()

    allowance.bind_standing_verifier(store.standing_position,store.standing_witness)

    def guard(account, turn, hold):
        access.private.faults.assess()
        if hold is None or store.renew(account=account, turn=turn, hold=hold, seconds=120)["held"] != "yes":
            raise Failure("access.not_yours", kind="WorkerChanged")
        store.fault_work_guard(account=account,turn=turn,hold=hold)
        context=store.standing_position(account=account,turn=turn,hold=hold).get("context")
        if context:
            if (access.private.faults.assess()!=context["epoch"] or access.registration.standing(account)["needs"]
                    or actual_library.current_edition()!=context["target"]):
                raise Failure("handover.refused",kind="StandingChanged")
            allowance.guard_standing(account,turn,hold,context)
        else:
            allowance.guard(account, origin(account=account, turn=turn)["unit"], hold)

    def settle_checked(account, turn, entry):
        if store.standing_witness(account=account,turn=turn).get("receipt")==entry:
            allowance.complete_checked(account,turn,entry)
        else:
            allowance.complete_checked(account, origin(account=account, turn=turn)["unit"], entry)

    @contextmanager
    def exclusion(account):
        with access.private.faults.exclusion(),locking.issue_exclusion(key,account):
            yield

    chosen = gateway or Gateway(folder, before_model=guard, model_exclusion=exclusion,fault_guard=access.private.faults.check)
    engine = Engine(store, chosen, actual_library, Checks(store), GoOn(store),
                    reviewer=chosen if isinstance(chosen, Gateway) else (reviewer if rehearsal and rehearsal.mode == "scripted" else None),
                    before_model=guard if gateway is not None else None,
                    before_issue=guard, finish_work=settle_checked, issue_exclusion=exclusion)
    runner = Runner(store, engine, before_work=guard)
    try:
        Loop(runner.next_work, say=lambda words: say(NAME, words), watch=lambda: maintain(store, access)).run(stopping)
    finally:
        kept.close()
        access.close()
        if own_positions:
            positions.close()


def maintain(store, access) -> None:
    """Maintain current records and terminal positions independently of turn slots."""
    allowance = access.allowance
    earning = H26.uses("earning_witness", store.earning_witness)
    for work in (
        lambda: reconcile_actual(allowance.apply_actual),
        watch,
        allowance.retire_actual,
        lambda: allowance.reconcile_checked(earning,store.standing_witness),
        lambda: access.closure.maintain(store),
        lambda: store.maintain_deletions(due=identifiers.new("job")),
    ):
        try:
            work()
        except Failure as error:
            record_failure(error, part="worker")


if __name__ == "__main__":
    sys.exit(program.run(NAME, work, module=__spec__.name))
