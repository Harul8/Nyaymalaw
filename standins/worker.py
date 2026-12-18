"""NM's worker, with the scripted model in the AI provider's place, and a few invented passages in the library's.

    python -m standins.worker [--data FOLDER]
"""
from __future__ import annotations

import sys
from functools import partial

from nm import program, worker
from standins.gateway import Scripted
from standins.library import LibraryStandIn

#: Long enough to watch NM at work on the page.
ONE_CALL_TAKES_SECONDS = 4.0

if __name__ == "__main__":
    sys.exit(program.run(worker.NAME, partial(worker.work, gateway=Scripted(takes=ONE_CALL_TAKES_SECONDS), library=LibraryStandIn), module=__spec__.name))
