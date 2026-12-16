"""The web server program: the front door, the owner's console and export (docs/02_architecture.md, AD-7). It does no model work.

    python -m nm.web_server [--port 8080] [--data FOLDER]
"""
from __future__ import annotations

import sys
import threading
from collections.abc import Callable, Mapping
from typing import Any

import uvicorn
from fastapi import FastAPI

from nm import matter_store, program
from nm.front_door import server as front_door
from nm.front_door.accounts import Accounts
from nm.front_door.door import Parts
from nm.gateway import Gateway
from nm.installation import KEY
from nm.records import record_failure
from nm.shared import locking
from nm.shared.failures import Failure
from nm.shared.place import folder_given

NAME = "web server"
PORT = 8080
#: How long a planned stop waits for answers being sent.
FINISH_ANSWERS_SECONDS = 10


def port() -> int:
    return int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else PORT


def work(stopping: threading.Event, gateway: Any = None, sign_in_pages: Mapping[str, Callable[[str], str]] | None = None,
         add: Callable[[FastAPI], None] = lambda app: None) -> None:
    """Signing in with Google comes with S17 (docs/04_build_plan.md), so by itself this offers no way in yet."""
    folder = folder_given(sys.argv)
    try:
        key = locking.find(folder / KEY)
        store, accounts = matter_store.open_store(folder, key), Accounts.in_folder(folder, key)
    except Failure as error:
        record_failure(error, part=NAME)
        return closed(stopping)
    app = front_door.build(Parts(store=matter_store.asked_by_card(store), accounts=accounts, who_is=(gateway or Gateway(folder)).who_is,
                             sign_in_pages=sign_in_pages or {},
                             own_addresses=frozenset(f"http://{host}:{port()}" for host in ("127.0.0.1", "localhost"))), stopping)
    add(app)
    program.when_asked_to_stop(stopping, store.stop_waiting)
    _serve(app, stopping)
    store.close()
    accounts.close()


def closed(stopping: threading.Event) -> None:
    """NM cannot open its store: it says so, and takes nothing."""
    _serve(front_door.closed(), stopping)


def serving(app: FastAPI, on_port: int) -> uvicorn.Server:
    """Only this computer can reach it. The tunnel, which runs here too, brings everyone else (02, section 9)."""
    return uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=on_port, log_level="warning", server_header=False,
                                         timeout_graceful_shutdown=FINISH_ANSWERS_SECONDS))


def _serve(app: FastAPI, stopping: threading.Event) -> None:
    server = serving(app, port())
    program.when_asked_to_stop(stopping, lambda: setattr(server, "should_exit", True))
    try:
        server.run()
    except SystemExit as error:
        # How uvicorn says that it could not start, for example because another program holds the port.
        raise RuntimeError("the web server could not start") from error


if __name__ == "__main__":
    sys.exit(program.run(NAME, work, closed=closed))
