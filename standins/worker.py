"""NM's worker, with the scripted model in the AI provider's place, and a few invented passages in the library's.

    python -m standins.worker [--data FOLDER]
"""
from __future__ import annotations

import sys
import json
from functools import partial

from nm import program, worker
from standins.gateway import Scripted, asks
from standins.folder import POLICY
from standins.library import LibraryStandIn

#: Long enough to watch NM at work on the page.
ONE_CALL_TAKES_SECONDS = 4.0


def independent(call):
    if not call["rounds"]:
        return asks(("search_the_library", {"looking_for": "notice ending lease in writing"}))
    if len(call["rounds"]) == 1:
        return asks(("read_exactly", {"act": "The Leases Act", "provision": "section 12"}))
    return json.dumps({"mode": "full", "outcome": "pass", "findings": "Scripted synthetic review only; not legal evaluation.", "objections": []})

if __name__ == "__main__":
    sys.exit(program.run(worker.NAME, partial(worker.work, gateway=Scripted(takes=ONE_CALL_TAKES_SECONDS), library=LibraryStandIn,
                                            reviewer=Scripted(independent, identity="stand-in-review"), folder_policy=POLICY),
                         module=__spec__.name))
