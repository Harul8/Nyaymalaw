"""The worker program: turns, papers and NM's own jobs (docs/02_architecture.md, AD-7). It answers no web request.

    python -m nm.worker [--data FOLDER]
"""
from __future__ import annotations

import sys
import threading

from nm import program
from nm.records import say
from nm.turn_runner.loop import Loop, Work

NAME = "worker"


def next_work() -> Work | None:
    """Nothing to do yet: the store, where turns wait, comes with S2 and S3 of docs/04_build_plan.md."""
    return None


def work(stopping: threading.Event) -> None:
    loop = Loop(next_work, say=lambda words: say(NAME, words))
    loop.run(stopping)


if __name__ == "__main__":
    sys.exit(program.run(NAME, work))
