"""Starts NM with its stand-ins. An installed copy of NM holds none of this (S17 of docs/04_build_plan.md).

    python -m standins.start [--port 8080] [--data FOLDER]
        a pretend sign-in, a scripted model and a few invented passages: nothing is paid for, and nothing leaves this computer
    python -m standins.start --paid [--port 8080] [--data FOLDER]
        a pretend sign-in, and everything else real: the library is searched, and each message is answered by the AI model and paid for
    python -m standins.start --real-sign-in [--port 8080] [--data FOLDER]
        existing email/password sign-in with the scripted model, with no mail
"""
from __future__ import annotations

import sys
from functools import partial

from nm import program, start

PAID = "--paid"
REAL_SIGN_IN = "--real-sign-in"

if __name__ == "__main__":
    worker = "nm.worker" if PAID in sys.argv else "standins.worker"
    server = "nm.web_server" if REAL_SIGN_IN in sys.argv else "standins.web_server"
    if REAL_SIGN_IN in sys.argv and PAID in sys.argv:
        sys.exit("Start NM without its stand-ins to use real sign-in and the real model together.")
    pair = (worker, server)
    sys.exit(program.run(start.NAME, partial(start.work, programs=pair), module=__spec__.name, programs=pair))
