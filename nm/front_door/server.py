"""The web server's answers: open, with everything behind it, or closed, when NM cannot open its store
(docs/03_design/part-02-front-door.md, section 3.8)."""
from __future__ import annotations

import threading

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.requests import ClientDisconnect

from nm import records, web_page
from nm.shared.failures import Failure
from nm.front_door import addresses, files
from nm.front_door.door import Door, Parts
from nm.front_door.headers import Headers
from nm.front_door.presentation import PrivateBoundary
from nm.front_door.public_state import H75
from nm.front_door.words import told


def build(parts: Parts, stopping: threading.Event) -> FastAPI:
    app = _bare(headers=False)
    door = Door(parts)
    app.add_middleware(PrivateBoundary, door=door)
    app.add_middleware(Headers)
    parts.accounts.public_edition=parts.standing_edition
    parts.accounts.public_processor=parts.public_processor
    app.include_router(files.routes(public_claims=H75.uses("read",parts.accounts.public_claims)))
    app.include_router(addresses.routes(door, stopping))

    @app.get("/are-you-there")
    def are_you_there() -> Response:
        """H37, for the check outside the computer: whether NM is working, and nothing else."""
        healthy = records.healthy()
        return JSONResponse({"working": healthy}, status_code=200 if healthy else 503)

    @app.exception_handler(Failure)
    def evidence_hold(_: Request, failure: Failure) -> Response:
        # The failure can precede entry into the request step, or follow an uncertain commit.
        if failure.code != "records.unwritable":
            raise failure
        return JSONResponse({"told": told(failure.code)}, status_code=503)

    @app.exception_handler(RequestValidationError)
    def not_understood(_: Request, __: RequestValidationError) -> Response:
        # The framework's own answer would repeat what was sent.
        return JSONResponse({"told": told("access.other_site")}, status_code=400)

    @app.exception_handler(ClientDisconnect)
    def incomplete_body(_: Request, __: ClientDisconnect) -> Response:
        # Body readers run before any command. Record a neutral refusal
        # and leave the already closed transport untouched.
        with records.look("exception", part="front door") as one:
            one.fails(Failure("handover.refused"))
        return addresses.DisconnectedResponse()

    return app


def closed() -> FastAPI:
    """Every address gives one plain page, which needs nothing from the store. No message, no file and no sign-in is taken."""
    app = _bare()
    app.include_router(files.routes(pages={}))

    @app.get("/are-you-there")
    def are_you_there() -> Response:
        return JSONResponse({"working": False}, status_code=503)

    @app.api_route("/{anything:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
    def unavailable(anything: str) -> Response:
        page = web_page.FILES[web_page.UNAVAILABLE]
        return Response(page.read_bytes(), status_code=503, media_type=web_page.KINDS[page.suffix], headers={"retry-after": "300"})

    return app


def _bare(*, headers=True) -> FastAPI:
    # The framework's own pages, which would list every address to anyone, are off.
    app = FastAPI(title="NM", docs_url=None, redoc_url=None, openapi_url=None)
    if headers:
        app.add_middleware(Headers)
    return app
