"""The front door's addresses: what the page asks for, and how it is answered. No address ever carries anything of a matter but its number
(docs/03_design/part-02-front-door.md, section 3.3)."""
from __future__ import annotations

import json
import threading
from collections.abc import AsyncIterator, Callable
from datetime import datetime
from typing import Any

import anyio
from anyio.to_thread import run_sync
from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response, StreamingResponse
from starlette.background import BackgroundTask

from nm import records
from nm.front_door.accounts import LONGEST_SESSION, new_secret
from nm.front_door.cards import H1, H2, H5
from nm.front_door.door import Door
from nm.front_door.email_access import DEVICE_LIFE, Delivery, SignedIn
from nm.front_door.words import told
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.web_page import WORKSPACE

#: A browser takes a cookie with this name only over a secure connection, from this address alone.
SESSION, CHECK = "__Host-nm", "__Host-nm-sign-in"
BROWSER, DEVICE = "__Host-nm-email", "__Host-nm-device"
PAGE_VALUE = "x-nm-page"
#: Starting values, from part 2, section 5.
SIGN_IN_SECONDS = 10 * 60
STILL_THERE_SECONDS = 15
ONE_STREAM_SECONDS = 30 * 60
#: Each open stream waits for news in a thread of its own, apart from those that answer everything else.
STREAMS_AT_ONCE = 200

_STATUS = {"access.not_signed_in": 401, "access.not_yours": 404, "access.other_site": 403, "access.signin_failed": 403, "handover.refused": 400,
           "store.busy": 503, "access.code_refused": 400, "access.password_weak": 400, "access.too_many_tries": 429,
           "access.codes_limit": 429, "access.joining_full": 429, "records.unwritable": 503}
_CODE_ACTIONS = {"join", "reset", "confirm-join", "confirm-reset", "confirm-device"}
_EMAIL_SENT = "If this address can be used here, a message is on its way."


def routes(door: Door, stopping: threading.Event) -> APIRouter:
    router = APIRouter(include_in_schema=False)
    streams = anyio.CapacityLimiter(STREAMS_AT_ONCE)

    def answer(request: Request, name: str, bound: float, work: Callable[..., Any], *, signed_in: bool = True, change: bool = False,
               otherwise: Callable[[str], Response] | None = None) -> Response:
        """Does one thing for the page: records its start and its end, looks at who is asking, and turns a failure into plain words."""
        with records.step(name, part="front door", bound=round(bound), belongs_to=identifiers.new("request")) as one:
            try:
                given = ()
                if signed_in:
                    session = request.cookies.get(SESSION)
                    account = door.who(session)
                    one.ends(account=account)
                    if change:
                        door.from_our_page(session, request.headers.get("origin"), request.headers.get(PAGE_VALUE))
                    given = (account,)
                done = work(*given)
                return done if isinstance(done, Response) else JSONResponse(_plain(done))
            except Exception as error:
                code = one.fails(error).code
                return otherwise(code) if otherwise else JSONResponse({"told": told(code)}, status_code=_STATUS.get(code, 500))

    # -------------------------------------------------------------------------------------------------------------- signing in ---

    def not_signed_in(code: str) -> Response:
        # The page says which of the two it was, and offers the buttons again.
        what = "not-open" if code == "access.joining_full" else "did-not-finish"
        return _without(RedirectResponse(f"{WORKSPACE}?sign-in={what}", status_code=303), CHECK)

    @router.get("/sign-in/return")
    def came_back(request: Request, code: str = "", check: str = "") -> Response:
        provider, _, kept = request.cookies.get(CHECK, "").partition(".")

        def enter() -> Response:
            session = door.return_(provider=provider, code=code, check=check, kept=kept)["session"]
            return _with(_without(RedirectResponse(WORKSPACE, status_code=303), CHECK), SESSION, session, round(LONGEST_SESSION.total_seconds()))
        return answer(request, "H1 return", H1.bound, enter, signed_in=False, otherwise=not_signed_in)

    @router.get("/sign-in/{provider}")
    def start(request: Request, provider: str) -> Response:
        def send_there() -> Response:
            begun = door.start(provider=provider)
            return _with(RedirectResponse(begun["page"], status_code=303), CHECK, f"{provider}.{begun['check']}", SIGN_IN_SECONDS)
        return answer(request, "H1 start", H1.bound, send_there, signed_in=False, otherwise=not_signed_in)

    @router.post("/api/sign-out")
    def sign_out(request: Request) -> Response:
        def leave(_: str) -> Response:
            door.sign_out(session=request.cookies[SESSION])
            return _without(JSONResponse({}), SESSION)
        return answer(request, "H1 sign_out", H1.bound, leave, change=True)

    @router.get("/api/me")
    def me(request: Request) -> Response:
        """Whether anyone is signed in here, and how to sign in if not. The page asks this first."""
        session = request.cookies.get(SESSION)

        def look() -> dict[str, Any]:
            access = door.email_access()
            try:
                account = door.who(session)
            except Failure as refused:
                if refused.code != "access.not_signed_in":
                    raise
                methods = {"signed_in": False, "ways_in": door.ways_in()}
                if access is None:
                    return methods
                browser = request.cookies.get(BROWSER) or new_secret()
                prepared = JSONResponse(methods | {"email_sign_in": door.sign_in_value(browser), "email_codes": access.email_codes, "joining_open": access.joining_open()})
                return _with(prepared, BROWSER, browser, 60 * 60)
            mode = {"email_enabled": True} if access is not None else {}
            return {"signed_in": True, **door.for_the_page(session, account), **mode}
        return answer(request, "H1 session", H1.bound, look, signed_in=False)

    @router.post("/api/email-access/{action}")
    async def email_access(request: Request, action: str) -> Response:
        access = door.email_access()
        if access is None or (action != "sign-in" and action not in (_CODE_ACTIONS if access.email_codes else {"register"})):
            return JSONResponse({"told": told("access.not_yours")}, status_code=404)
        with records.step("H1 email_access", part="front door", bound=30, belongs_to=identifiers.new("request")) as one:
            try:
                browser = request.cookies.get(BROWSER, "")
                if not browser:
                    raise Failure("access.other_site")
                door.from_our_page(browser, request.headers.get("origin"), request.headers.get(PAGE_VALUE))
                given = await _email_fields(request)
                address, password, code = (given.get(name, "") for name in ("email", "password", "code"))
                network = request.client.host if request.client else ""
                if action == "register":
                    await run_sync(access.register, address, password, given.get("password_again", ""), network)
                    return JSONResponse({"told": "Your account is ready. Sign in with your email address and password."}, status_code=201)
                if action in {"join", "reset"}:
                    send = await run_sync(access.request_code, action, address, network)
                    return _email_answer(access.send, send, _EMAIL_SENT)
                if action == "sign-in":
                    done = await run_sync(access.sign_in, address, password, request.cookies.get(DEVICE, ""), network, browser)
                    return _email_signed_in(done) if isinstance(done, SignedIn) else _email_answer(access.send, done, _EMAIL_SENT, next_step="device")
                purpose = action.removeprefix("confirm-")
                done = await run_sync(lambda: access.confirm(purpose, address, code, password, browser=browser))
                if isinstance(done, SignedIn):
                    return _email_signed_in(done)
                response = _email_answer(access.send, done, "Your password was changed. Sign in with your new password.")
                return _without(_without(response, SESSION), DEVICE)
            except Exception as error:
                failure = one.fails(error)
                words = told(failure.code)
                if failure.kind == "RegistrationUnavailable":
                    words = "This account could not be created. If you already have an account, sign in."
                elif failure.code == "access.signin_failed":
                    words = "The email address or password is incorrect."
                elif failure.kind == "Mismatch":
                    words = "The passwords do not match."
                elif failure.code == "access.password_weak" and failure.kind == "Length":
                    words = "Use between 6 and 12 characters for your password."
                elif failure.code == "access.too_many_tries" and action == "register":
                    words = "Too many registration attempts. Please try again in 15 minutes."
                return JSONResponse({"told": words}, status_code=_STATUS.get(failure.code, 500))

    # --------------------------------------------------------------------------------------------------------------- the work ---

    @router.post("/api/messages")
    def send(request: Request, message: Any = Body(None)) -> Response:
        given = message if isinstance(message, dict) else {}
        return answer(request, "H2 send", H2.bound, lambda account: door.send(**{**given, "account": account}), change=True)

    @router.get("/api/matters")
    def matters(request: Request) -> Response:
        return answer(request, "H7 list", H5.bound, door.matters)

    @router.get("/api/matters/{matter}")
    def open_one(request: Request, matter: str) -> Response:
        return answer(request, "H5 follow", H5.bound, lambda account: door.follow(account=account, matter=matter))

    @router.get("/api/matters/{matter}/entries/{number}/sources/{source}")
    def passage(request: Request, matter: str, number: int, source: int) -> Response:
        return answer(request, "H7 passage", H5.bound, lambda account: door.passage(account, matter, number, source))

    @router.get("/api/matters/{matter}/progress")
    async def progress(request: Request, matter: str, after: int = 0) -> Response:
        """A stream of what changes in the matter. A browser that lost it says where it was, and goes on from there."""
        last = request.headers.get("last-event-id", "")
        after = int(last) if last.isdecimal() else after
        session = request.cookies.get(SESSION)

        def look(since: int, wait: int) -> dict[str, Any]:
            return door.follow(account=door.who(session), matter=matter, after=since, wait=wait)

        def first() -> Response:
            look(after, 0)
            return Response()
        # Whoever may not see it is told so in the usual way, before any stream begins.
        refused = await run_sync(lambda: answer(request, "H5 follow", H5.bound, first, signed_in=False))
        if refused.status_code != 200:
            return refused

        async def news() -> AsyncIterator[str]:
            since, until = after, clock.running_seconds() + ONE_STREAM_SECONDS
            yield "retry: 1000\n\n"
            while not stopping.is_set() and clock.running_seconds() < until:
                found = await run_sync(_or_none, look, since, limiter=streams, abandon_on_cancel=True)
                if found is None:
                    return  # the session has ended, or the store could not be read: the page asks again, and is told in the usual way
                yield f"id: {found['last']}\ndata: {json.dumps(_plain(found), ensure_ascii=False)}\n\n" if found["last"] > since else ": still here\n\n"
                since = found["last"]
        return StreamingResponse(news(), media_type="text/event-stream")

    return router


def _or_none(look: Callable[[int, int], dict[str, Any]], since: int) -> dict[str, Any] | None:
    try:
        return look(since, STILL_THERE_SECONDS)
    except Exception as error:
        records.record_failure(error, part="front door")
        return None


def _plain(value: Any) -> Any:
    """As the page is sent it: a moment with its offset, and nothing that is empty because it does not apply."""
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    if isinstance(value, dict):
        return {name: _plain(one) for name, one in value.items() if one is not None}
    return [_plain(one) for one in value] if isinstance(value, (list, tuple)) else value


def _with(response: Response, name: str, value: str, seconds: int) -> Response:
    # `lax`: coming back from the provider is a step from another website, and the browser must still bring the cookie along.
    response.set_cookie(name, value, max_age=seconds, path="/", secure=True, httponly=True, samesite="lax")
    return response


def _without(response: Response, name: str) -> Response:
    response.delete_cookie(name, path="/", secure=True, httponly=True, samesite="lax")
    return response


async def _email_fields(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/json":
        raise Failure("handover.refused", kind="EmailAccessForm")
    body = bytearray()
    async for piece in request.stream():
        if len(body) + len(piece) > 8192:
            raise Failure("handover.refused", kind="EmailAccessForm")
        body.extend(piece)
    try:
        given = json.loads(body)
        if not isinstance(given, dict):
            raise ValueError
        lengths = {"email": 254, "code": 6, "password": 256, "password_again": 256}
        if any(name not in lengths or not isinstance(value, str) or len(value) > lengths[name] for name, value in given.items()):
            raise ValueError
        for value in given.values():
            value.encode()
    except (UnicodeError, ValueError, RecursionError):
        raise Failure("handover.refused", kind="EmailAccessForm") from None
    return given


def _email_answer(send, delivery: Delivery | None, words: str, *, next_step: str = "") -> Response:
    def deliver() -> None:
        try:
            send(delivery)
        except Exception as error:
            records.record_failure(error, part="gateway", step="H55 send_mail")

    return JSONResponse({"told": words, "next": next_step}, background=BackgroundTask(deliver) if delivery else None)


def _email_signed_in(done: SignedIn) -> Response:
    response = JSONResponse({"signed_in": True, "password_changed": done.changed})
    _with(response, SESSION, done.session, round(LONGEST_SESSION.total_seconds()))
    if done.device:
        _with(response, DEVICE, done.device, round(DEVICE_LIFE.total_seconds()))
    else:
        _without(response, DEVICE)
    return _without(response, BROWSER)
