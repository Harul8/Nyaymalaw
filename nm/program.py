"""What NM's two programs share: how each starts, how it is asked to stop, and how no error goes unseen."""
from __future__ import annotations

import signal
import sys
import threading
from collections.abc import Callable

from nm.records import record_failure, say

#: Given to a program that another starts: it then stops, in an orderly way, as soon as its input closes. Whatever ends the one that
#: started it, even a crash, the programs it started never stay behind.
STOP_WITH_INPUT = "--stop-when-input-closes"


def run(name: str, work: Callable[[threading.Event], object]) -> int:
    """Runs a program's work until it ends. The work is given the sign that it should stop."""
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
        work(stopping)
    except Exception as error:
        record_failure(error, part=name)
        return 1
    say(name, "ended")
    return 0
