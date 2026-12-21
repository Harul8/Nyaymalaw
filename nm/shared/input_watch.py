"""How a program that another started learns that it should stop: its input closes."""
from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable

from nm.shared.locking import bytes_in_pipe

#: How often the input is looked at, on Windows.
LOOK_EVERY_SECONDS = 0.5


def watch_input(stop: Callable[[], object]) -> None:
    """Calls `stop` once the program's input closes. On Windows a read left waiting on a piped input holds up a library that sets up
    its own C runtime as it loads, and numpy is one: the load, and with it every thread the program then starts, waited for ever (the
    live site's worker, 21 December 2026). There the pipe is looked at, and never read while it is empty. Input that is not a pipe is
    read as before."""
    fileno = sys.stdin.fileno()
    if sys.platform == "win32" and bytes_in_pipe(fileno) is not None:
        while (waiting := bytes_in_pipe(fileno)) is not None:
            if waiting:
                os.read(fileno, waiting)  # what is there is read at once: nothing is left waiting
            else:
                time.sleep(LOOK_EVERY_SECONDS)
    else:
        sys.stdin.read()
    stop()
