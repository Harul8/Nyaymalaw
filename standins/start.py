"""Starts NM with its stand-ins: a pretend sign-in, and a scripted model in the AI provider's place. Nothing is paid for, and nothing leaves
this computer. An installed copy of NM holds none of this (S17 of docs/04_build_plan.md).

    python -m standins.start [--port 8080] [--data FOLDER]
"""
from __future__ import annotations

import sys
from functools import partial

from nm import program, start

if __name__ == "__main__":
    sys.exit(program.run(start.NAME, partial(start.work, programs=("standins.worker", "standins.web_server"))))
