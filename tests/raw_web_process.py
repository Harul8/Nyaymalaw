"""Explicit synthetic S17 raw-process fixture with real web program entry."""
from __future__ import annotations

import sys
from contextlib import closing

from nm import program, web_server
from nm.installation import open_rehearsal_positions
from nm.shared.place import folder_given


def work(stopping):
    # The caller creates an explicit independent witness in its new invented
    # directory. Never create or infer protection during a web launch.
    with closing(open_rehearsal_positions(folder_given(sys.argv))) as positions:
        web_server.work(stopping, positions=positions)


if __name__ == "__main__":
    sys.exit(program.run(web_server.NAME, work, closed=web_server.closed))
