"""The worker program: turns, papers and NM's own jobs (docs/02_architecture.md, AD-7). It answers no web request.

    python -m nm.worker [--data FOLDER] [--library FOLDER]

`--library` is the folder that holds `legal_database`. Without it, that is the folder NM's own code is in.
"""
from __future__ import annotations

import sys
import threading
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from nm import matter_store, program
from nm.authority_sources import Library
from nm.checks import Checks
from nm.engine import Engine
from nm.gateway import Gateway
from nm.installation import KEY
from nm.records import say
from nm.shared import locking
from nm.shared.failures import ROOT
from nm.shared.place import folder_given
from nm.shared.rehearsal import Rehearsal
from nm.turn_runner import GoOn
from nm.turn_runner.loop import Loop
from nm.turn_runner.runner import Runner

NAME = "worker"


def library_place() -> Path:
    return Path(sys.argv[sys.argv.index("--library") + 1]) if "--library" in sys.argv else ROOT


def work(stopping: threading.Event, gateway: Any = None, library: Callable[[SimpleNamespace], Any] | None = None,
         *, rehearsal: Rehearsal | None = None) -> None:
    """`gateway`, and the `library` made with the store, are given where a stand-in takes the real one's place."""
    folder = rehearsal.folder if rehearsal else folder_given(sys.argv)
    kept = matter_store.open_store(folder, locking.find(folder / KEY))
    store = matter_store.asked_by_card(kept)
    program.when_asked_to_stop(stopping, kept.stop_waiting)
    chosen = gateway or Gateway(folder)
    engine = Engine(store, chosen, library(store) if library else Library(store, library_place()), Checks(store), GoOn(store),
                    reviewer=chosen if isinstance(chosen, Gateway) else None)
    Loop(Runner(store, engine).next_work, say=lambda words: say(NAME, words)).run(stopping)
    kept.close()


if __name__ == "__main__":
    sys.exit(program.run(NAME, work, module=__spec__.name))
