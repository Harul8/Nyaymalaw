"""The worker program: turns, papers and NM's own jobs (docs/02_architecture.md, AD-7). It answers no web request.

    python -m nm.worker [--data FOLDER]
"""
from __future__ import annotations

import sys
import threading
from typing import Any

from nm import matter_store, program
from nm.engine import Engine
from nm.gateway import Gateway
from nm.installation import KEY
from nm.records import say
from nm.shared import locking
from nm.shared.place import folder_given
from nm.turn_runner.loop import Loop
from nm.turn_runner.runner import Runner

NAME = "worker"


def work(stopping: threading.Event, gateway: Any = None) -> None:
    folder = folder_given(sys.argv)
    kept = matter_store.open_store(folder, locking.find(folder / KEY))
    store = matter_store.asked_by_card(kept)
    program.when_asked_to_stop(stopping, kept.stop_waiting)
    Loop(Runner(store, Engine(store, gateway or Gateway(folder))).next_work, say=lambda words: say(NAME, words)).run(stopping)
    kept.close()


if __name__ == "__main__":
    sys.exit(program.run(NAME, work))
