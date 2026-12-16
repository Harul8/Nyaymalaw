"""What NM's two programs share: how each starts and opens its book of records, how it is asked to stop, and how no error goes unseen."""
from __future__ import annotations

import signal
import sys
import threading
from collections.abc import Callable

from nm import records
from nm.records import record_failure, say
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.shared.place import folder_given

#: Given to a program that another starts: it then stops, in an orderly way, as soon as its input closes. Whatever ends the one that
#: started it, even a crash, the programs it started never stay behind.
STOP_WITH_INPUT = "--stop-when-input-closes"


def run(name: str, work: Callable[[threading.Event], object], *, closed: Callable[[threading.Event], object] | None = None) -> int:
    """Runs a program's work until it ends. The work is given the sign that it should stop. `closed` is what the program does instead when
    its store cannot be opened; without it, the program ends."""
    stopping = threading.Event()

    def ask_to_stop(*_) -> None:
        stopping.set()

    for sign in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, sign):
            signal.signal(getattr(signal, sign), ask_to_stop)
    if STOP_WITH_INPUT in sys.argv:
        threading.Thread(target=lambda: (sys.stdin.read(), ask_to_stop()), name="input", daemon=True).start()
    threading.excepthook = lambda failed: record_failure(failed.exc_value or failed.exc_type(), part=name)
    say(name, "started")
    try:
        records.open_book(name, folder_given(sys.argv))
    except Failure as error:
        record_failure(error, part=name)
        say(name, "there is no store it can use. A new one is made with: python -m nm.installation")
        if closed is None:
            return 1
        work = closed
    this_run = {"event": identifiers.new("event"), "belongs_to": records.run(), "step": "run", "part": name}
    records.event(edge="start", **this_run)
    try:
        work(stopping)
    except Exception as error:
        record_failure(error, part=name)
        return 1
    else:
        records.event(edge="end", outcome="done", **this_run)
    finally:
        records.close()
    say(name, "ended")
    return 0


def when_asked_to_stop(stopping: threading.Event, do: Callable[[], object]) -> None:
    """Does this as soon as the program is asked to stop, whatever else it is doing."""
    threading.Thread(target=lambda: (stopping.wait(), do()), name="stop", daemon=True).start()
