"""What NM's two programs share: how each starts and opens its book of records, how it is asked to stop, and how no error goes unseen."""
from __future__ import annotations

import os
import signal
import sys
import threading
from collections.abc import Callable

from nm import records
from nm.records import record_failure, say
from nm.shared import identifiers, rehearsal
from nm.shared.failures import Failure
from nm.shared.input_watch import watch_input
from nm.shared.place import folder_given

#: Given to a program that another starts: it then stops, in an orderly way, as soon as its input closes. Whatever ends the one that
#: started it, even a crash, the programs it started never stay behind.
STOP_WITH_INPUT = "--stop-when-input-closes"


def run(name: str, work: Callable[..., object], *, closed: Callable[[threading.Event], object] | None = None,
        module: str | None = None, programs: tuple[str, ...] | None = None) -> int:
    """Runs a program's work until it ends. The work is given the sign that it should stop. `closed` is what the program does instead when
    its store cannot be opened; without it, the program ends."""
    checked = None
    if "--rehearsal" in sys.argv:
        # Refusal belongs to the process log only; neither candidate store has been opened.
        from nm.installation import KEY, REHEARSAL_FILES, REHEARSAL_PROTECTED, REHEARSAL_SHAPES
        try:
            checked = rehearsal.verify(sys.argv, module, programs, REHEARSAL_SHAPES, REHEARSAL_FILES, KEY, REHEARSAL_PROTECTED)
        except Failure as refused:
            record_failure(refused, part=name)
            tell_recovery(refused, name)
            return 1
        rehearsal.settle(checked.build)
        launch_pid = str(os.getpid()) if programs else os.environ[rehearsal.LAUNCHED_PID]
        say(name, f"rehearsal {checked.mode} module={module} pid={os.getpid()} root={checked.folder} build={checked.build} launcher-pid={launch_pid}")
    elif (folder_given(sys.argv) / rehearsal.MANIFEST).exists():
        refused = Failure("handover.refused")
        record_failure(refused, part=name)
        tell_recovery(refused, name)
        return 1
    else:
        # Every record of this run names the release read now, at start; a file changed or lost later cannot change it or stop a write.
        try:
            rehearsal.release()
        except (Failure, OSError) as unreadable:
            record_failure(unreadable, part=name)
            tell_recovery(unreadable, name)
            return 1
    stopping = threading.Event()

    def ask_to_stop(*_) -> None:
        stopping.set()

    for sign in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, sign):
            signal.signal(getattr(signal, sign), ask_to_stop)
    if STOP_WITH_INPUT in sys.argv:
        threading.Thread(target=watch_input, args=(ask_to_stop,), name="input", daemon=True).start()
    threading.excepthook = lambda failed: record_failure(failed.exc_value or failed.exc_type(), part=name)
    say(name, "started")
    try:
        records.open_book(name, checked.folder if checked else folder_given(sys.argv))
    except Failure as error:
        record_failure(error, part=name)
        tell_recovery(error, name)
        say(name, "there is no store it can use. A new one is made with: python -m nm.installation")
        if closed is None:
            return 1
        if checked:
            return 1
        work = closed
    this_run = {"event": identifiers.new("event"), "belongs_to": records.run(), "step": "run", "part": name}
    try:
        started = records.start_run(this_run["event"], name, stopping)
    except Failure as error:
        # The book may be unable to record another diagnostic. Keep the
        # original journal and use the no-store failure logger.
        records.close()
        record_failure(error, part=name)
        say(name, "Keep the original emergency records. Restore primary access and reconcile any missing event before restarting.")
        return 1
    if not started:
        records.close()
        if stopping.is_set():
            say(name, "ended")
            return 0
        say(name, "startup held: records are not confirmed; nothing was taken. Preserve any emergency records and reconcile their original "
                  "receipts before starting NM again.")
        return 1
    try:
        if stopping.is_set():
            records.event(edge="end", outcome="stopped", **this_run)
            say(name, "ended")
            return 0
        if checked:
            work(stopping, rehearsal=checked)
        else:
            work(stopping)
    except Exception as error:
        record_failure(error, part=name)
        tell_recovery(error, name, before_writing=False)
        return 1
    else:
        # A long-lived program may genuinely stop after its start event's
        # original retention boundary. Keep the same run, not expired detail.
        this_run["event"] = records.ending_occurrence(this_run["event"])
        records.event(edge="end", outcome="done", **this_run)
    finally:
        records.close()
    say(name, "ended")
    return 0


def tell_recovery(error: BaseException, name: str, *, before_writing: bool = True) -> None:
    """Where the installation has a written step for a recorded refusal, says that step in the program's log, so a held start always
    tells the operator what to do (S17). Only a refusal before the program wrote anything says that nothing was written."""
    if isinstance(error, Failure):
        from nm.installation import recovery_for
        step = recovery_for(error)
        if step:
            say(name, f"recovery for {error.code}: {step}" + (" Nothing was written." if before_writing else ""))


def when_asked_to_stop(stopping: threading.Event, do: Callable[[], object]) -> None:
    """Does this as soon as the program is asked to stop, whatever else it is doing."""
    threading.Thread(target=lambda: (stopping.wait(), do()), name="stop", daemon=True).start()
