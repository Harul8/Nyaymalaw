"""Starts NM's two programs together, and stops them together, while NM is being built. NM as installed is started by Windows (S17 of
docs/04_build_plan.md).

    python -m nm.start [--port 8080] [--data FOLDER]
"""
from __future__ import annotations

import subprocess
import sys
import threading

from nm import program
from nm.records import say

NAME = "start"
PROGRAMS = ("nm.worker", "nm.web_server")


def work(stopping: threading.Event, programs: tuple[str, ...] = PROGRAMS) -> None:
    given = [word for word in sys.argv[1:] if word != program.STOP_WITH_INPUT]
    running = {name: subprocess.Popen([sys.executable, "-m", name, program.STOP_WITH_INPUT, *given], stdin=subprocess.PIPE)
               for name in programs}
    try:
        while not stopping.wait(0.5):
            ended = [name for name, one in running.items() if one.poll() is not None]
            if ended:
                say(NAME, f"{ended[0]} ended by itself, so NM stops")
                break
    finally:
        for one in running.values():
            one.stdin.close()
        for name, one in running.items():
            say(NAME, f"{name} ended ({one.wait()})")


if __name__ == "__main__":
    sys.exit(program.run(NAME, work))
