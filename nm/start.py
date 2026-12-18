"""Starts NM's two programs together, and stops them together, while NM is being built. NM as installed is started by Windows (S17 of
docs/04_build_plan.md).

    python -m nm.start [--port 8080] [--data FOLDER]
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading

from nm import program
from nm.records import say
from nm.shared.rehearsal import LAUNCHED_BUILD, LAUNCHED_PID, MANIFEST, Rehearsal

NAME = "start"
PROGRAMS = ("nm.worker", "nm.web_server")


def work(stopping: threading.Event, programs: tuple[str, ...] = PROGRAMS, *, rehearsal: Rehearsal | None = None) -> None:
    given = [word for word in sys.argv[1:] if word != program.STOP_WITH_INPUT]
    env = None
    if rehearsal:
        given[given.index("--data") + 1] = str(rehearsal.folder)
        given[given.index("--rehearsal") + 1] = str(rehearsal.folder / MANIFEST)
        env = os.environ.copy()
        env[LAUNCHED_BUILD] = rehearsal.build
        env[LAUNCHED_PID] = str(os.getpid())
    running = {}
    failed = False
    try:
        for name in programs:
            running[name] = subprocess.Popen([sys.executable, "-m", name, program.STOP_WITH_INPUT, *given], stdin=subprocess.PIPE, env=env)
        while not stopping.wait(0.5):
            ended = [name for name, one in running.items() if one.poll() is not None]
            if ended:
                say(NAME, f"{ended[0]} ended by itself, so NM stops")
                failed = True
                break
    finally:
        for one in running.values():
            one.stdin.close()
        for name, one in running.items():
            status = one.wait()
            say(NAME, f"{name} ended ({status})")
            failed |= status != 0
    if failed:
        raise RuntimeError("one of NM's programs stopped unexpectedly")


if __name__ == "__main__":
    sys.exit(program.run(NAME, work, module=__spec__.name, programs=PROGRAMS))
