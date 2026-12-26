"""The web server program: the front door, the owner's console and export (docs/02_architecture.md, AD-7). It does no model work.

    python -m nm.web_server [--port 8080] [--data FOLDER] [--address https://ADDRESS]

`--address` is where people reach NM from outside this computer. Signing in with Google needs it, because Google sends people back only to an
address that the owner registered.
"""
from __future__ import annotations

import sys
import threading
from collections.abc import Callable, Mapping
from typing import Any

import uvicorn
from fastapi import FastAPI

from nm import matter_store, program, web_page
from nm.front_door import server as front_door
from nm.front_door import accounts as account_store
from nm.front_door.door import Parts
from nm.gateway import Gateway, RehearsalAccess, spending
from nm.installation import ADDRESS, KEY, has_positions, joining_opened, open_rehearsal_positions
from nm.paper_reader.live import live_reader
from nm.records import record_failure, use_protected_positions
from nm.shared import locking
from nm.shared.failures import Failure
from nm.shared.place import folder_given
from nm.shared.protected_position import Positions
from nm.shared.rehearsal import Rehearsal

NAME = "web server"
PORT = 8080
REAL_SIGN_IN = "--real-sign-in"
#: How long a planned stop waits for answers being sent.
FINISH_ANSWERS_SECONDS = 10


def port() -> int:
    return int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else PORT


def address() -> str | None:
    if "--address" not in sys.argv:
        return None
    given = sys.argv[sys.argv.index("--address") + 1]
    if not ADDRESS.fullmatch(given):
        raise ValueError("the address is written as https://nyaymalaw.in, with nothing after it")
    return given


def work(stopping: threading.Event, gateway: Any = None, sign_in_pages: Callable[[], Mapping[str, Callable[[str], str]]] | None = None,
         add: Callable[[FastAPI], None] = lambda app: None, *, anyone: bool = False, rehearsal: Rehearsal | None = None,
         positions: Positions | None = None, folder_assessor=None, standing_edition=None, feedback_assessor=None) -> None:
    """The last four are for the stand-ins. `anyone` lets in everyone who signs in."""
    folder, reached_at = (rehearsal.folder if rehearsal else folder_given(sys.argv)), address()
    claims = None
    owned_positions = None
    if rehearsal:
        # The actual stand-in web module is separately checked before entry.
        if rehearsal.mode == "password-only":
            gateway = RehearsalAccess()
            anyone = False
        claims = web_page.Claims(scripted_model=True, joining_open=rehearsal.joining_open, sign_in_mode=rehearsal.mode)
    try:
        if (rehearsal or has_positions(folder)) and positions is None:
            owned_positions = positions = open_rehearsal_positions(folder)
        if positions is not None:
            use_protected_positions(positions)
        key = locking.find(folder / KEY)
        account_store.upgrade(folder, key)
        # Real folder model routes require separate provider and cost approval.
        # Only the explicitly admitted stand-in can inject this local adapter.
        evaluator = folder_assessor if rehearsal and rehearsal.mode == "scripted" else None
        # An installed store's joining follows the owner's switch, read at every admission (--open-joining, --close-joining).
        installed = lambda: web_page.OWNER_OPENED if joining_opened(folder) else web_page.CLOSED
        accounts = account_store.Accounts.in_folder(folder, key, anyone=anyone, claims=(lambda: claims) if rehearsal else installed, positions=positions)
        # DR-044: with the live route on, each account's dollars are shown and given from the console.
        if not rehearsal and spending.limits(folder) is not None:
            accounts.dollars = spending.Dollars(folder)
        feedback = feedback_assessor if rehearsal and rehearsal.mode == "scripted" else None
        # With the owner's live switch allowing papers, every signed-in advocate may attach them (21 December 2026).
        reader = None if rehearsal else live_reader(folder)
        store = matter_store.open_store(folder,key,positions=positions,folder_assessor=evaluator,
                                        reader=reader,
                                        feedback_assessor=feedback,owner_authority=accounts.private.owner_view_authority,feedback_parent=accounts.private.feedback_parent_open)
    except Failure as error:
        if owned_positions:
            owned_positions.close()
        record_failure(error, part=NAME)
        # The run's own start is already recorded, and an accounts upgrade may have been applied.
        program.tell_recovery(error, NAME, before_writing=False)
        return closed(stopping)
    gateway = gateway or Gateway(folder, reached_at)
    password_access = accounts.email_access()

    def email_access():
        return password_access if not anyone else None

    here = {f"http://{host}:{port()}" for host in ("127.0.0.1", "localhost")}
    app = front_door.build(Parts(store=matter_store.asked_by_card(store), accounts=accounts, who_is=gateway.who_is,
                                 sign_in_pages=sign_in_pages or gateway.sign_in_pages,
                                 own_addresses=frozenset({reached_at} if reached_at else here), email_access=email_access,
                                 paper_evaluator=(lambda _: True) if reader is not None else (lambda _: False),
                                 papers_live=reader is not None, paper_limits=reader and reader.limits(),
                                 standing_edition=standing_edition if rehearsal and rehearsal.mode=="scripted" else None,
                                 public_processor=(lambda:"stand-in") if rehearsal else None), stopping)
    add(app)
    program.when_asked_to_stop(stopping, store.stop_waiting)
    _serve(app, stopping)
    store.close()
    if accounts.dollars is not None:
        accounts.dollars.close()
    accounts.close()
    if owned_positions:
        owned_positions.close()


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
    sys.exit(program.run(NAME, work, closed=closed, module=__spec__.name))
