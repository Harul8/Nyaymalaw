"""Authenticated HTTP edge for the checked core engine.

Account boundaries are retained from the previous active API. Retired legal
engine routes are deliberately absent; their saved files are not modified.
"""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
import re
import threading
import time
import traceback
import unicodedata
from collections import OrderedDict
from contextlib import contextmanager
from copy import deepcopy
from datetime import date, datetime
from math import ceil
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote, unquote

from fastapi import (
    BackgroundTasks,
    Cookie,
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, field_validator
from starlette.concurrency import run_in_threadpool

from nm.app import held_pages
from nm.app.admin_api import admin_router
from nm.app.documents import papers_named
from nm.app.static_assets import browser_assets_router
from nm.app.turn_progress import STAGES as TURN_STAGES
from nm.arrive import attempts_contracts as attempts
from nm.arrive.advocate_contracts import (
    PASSWORD_RESET_MINUTES,
    SESSION_IDLE_MINUTES,
    csrf_token,
    token_fingerprint,
    utcnow,
)
from nm.arrive.directory_port import AccountBusy, AuthenticationUnavailable
from nm.arrive.mail_port import MailNotConfirmed
from nm.arrive.professional_access import read_professional_status
from nm.core_engine import (
    answer_sections,
    checklist,
    drafting,
    research,
    research_note,
    response_writer,
    search_said,
    shown_words,
    voice,
)
from nm.core_engine import documents as document_rules
from nm.core_engine import steps as stepwise
from nm.core_engine.conversation import CONTRACT as CONVERSATION_CONTRACT
from nm.core_engine.conversation import said as said_with
from nm.core_engine.conversation import (
    HEADER,
    SHOWN,
    ConversationRefused,
    TurnContext,
    admitted_particulars,
    asking_of,
    chat_matter_id,
    checked_rows,
    name_of,
    named,
    particulars_of,
    queued_of,
    save_name,
    save_particulars,
    shown_of,
    shown_title,
    stored_chat,
    title_of,
    with_steered,
)
from nm.core_engine.matter_board import board as matter_board
from nm.core_engine.reasoning import CHOICE_WORDS as EFFORT_WORDS
from nm.core_engine.reasoning import CHOICES as EFFORT_CHOICES
from nm.core_engine.reasoning import DEFAULT_CHOICE as DEFAULT_EFFORT
from nm.core_engine.response_rendering import unit_index
from nm.core_engine.retrieval import SearchUnavailable
from nm.core_engine.turn import AUTHORITY_CONTRACT as AUTHORITY_CORE_TURN
from nm.core_engine.turn import CALCULATION_CONTRACT as CALCULATION_CORE_TURN
from nm.core_engine.turn import LEGACY_CONTRACT as LEGACY_CORE_TURN
from nm.core_engine.turn import RECORDS_CONTRACT as RECORDS_CORE_TURN
from nm.core_engine.turn import RELEASE_CONTRACT as RELEASE_CORE_TURN
from nm.core_engine.turn import SECTIONED as SECTIONED_CORE_TURNS
from nm.core_engine.turn import NO_CONTINUE, STOP_NEEDS, STOPS, activity_of, saved_rows
from nm.shared.citation_contracts import judgment_place, provision_label, statute_title
from nm.shared.clock_contracts import FORUM
from nm.shared.clock_contracts import today as forum_today
from nm.shared.egress_contracts import EgressRefused
from nm.shared.external_ai_contracts import ModelPermissionRefused
from nm.shared.identity_contracts import source_fingerprint
from nm.shared.model_config import DEFAULT_TURN_MODEL, TURN_CHOICES
from nm.shared.model_port import (
    REQUEST_REJECTED_MESSAGE,
    USAGE_LIMIT_MESSAGE,
    ModelError,
    RequestRejected,
    UsageLimitReached,
)
from nm.shared.storage_errors_port import StoredObjectUnreadable
from nm.shared.store_port import StaleWrite
from nm.shared.traceability_contracts import implements

ROOT = Path(__file__).resolve().parents[2]
# Plan AN.53 (53a, D216; the review's F-22): the framework's three documentation addresses listed every route, the Admin ones
# among them, to anyone not signed in (D117: the Admin area tells no advocate it exists). They are switched off here.
app = FastAPI(title='Nyaymalaw', version='0.2.0', docs_url=None, redoc_url=None, openapi_url=None)

#: What every page may load: its own files only. The pages load nothing from elsewhere and carry no inline script.
CONTENT_POLICY = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
                  "font-src 'self'; connect-src 'self'; worker-src 'self'; frame-src 'self'; frame-ancestors 'self'; "
                  "object-src 'none'; base-uri 'none'; form-action 'self'")
#: The headers every answer carries (53a). The content policy is sent REPORT-ONLY for now: a browser then says in its console
#: what the policy would have refused and refuses nothing, because no browser has yet been driven over the pages with it (the
#: research note's print frame and the dictation socket are the places to look). It is enforced by renaming this one header,
#: after that check. The page may be framed only by NM itself (it frames its own print view).
SECURITY_HEADERS = ((b'x-content-type-options', b'nosniff'), (b'x-frame-options', b'SAMEORIGIN'),
                    (b'referrer-policy', b'same-origin'),
                    (b'content-security-policy-report-only', CONTENT_POLICY.encode('ascii')))
#: Sent only on an answer to a request that came over HTTPS (as the proxy says, which NM is started to trust): a year.
HTTPS_ONLY = (b'strict-transport-security', b'max-age=31536000')


class SecurityHeaders:
    """One layer that adds NM's security headers to every HTTP answer - a page, a file, an API answer, an error - without
    reading or holding any of it, so a stream stays a stream. A header the answer already carries is left as it is."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.inner(scope, receive, send)
        wanted = SECURITY_HEADERS + ((HTTPS_ONLY,) if scope.get('scheme') == 'https' else ())

        async def sending(message):
            if message['type'] == 'http.response.start':
                headers = list(message.get('headers') or ())
                has = {name.lower() for name, _ in headers}
                message = {**message, 'headers': headers + [pair for pair in wanted if pair[0] not in has]}
            await send(message)
        await self.inner(scope, receive, sending)


# PLAN AN.53 (53d1; D219 with the numbers of D235; the review's F-29): EVERY ROUTE HAS A SIZE. Only the two routes that take a
# file looked at a request's size; every other read whatever body it was sent, whole, before anything looked at it - sign-in
# among them, which anyone can reach.
#: The most a request's body may be. Above what the fields the routes admit can come to (what waits to be sent: twenty messages
#: of 20,000 characters, 1.2 MB in an Indian script), so that this never refuses what another rule allows.
BODY_LIMIT = 2 * 1024 * 1024
#: The two routes that take a paper or a recording, and their size: the larger of the two maxima they state themselves, which
#: each then holds its own kind to (a document 16 MB, a recording 25 MB).
FILE_BODY_LIMIT = document_rules.MAX_AUDIO_BYTES
FILE_ROUTES = frozenset({('POST', '/api/documents'), ('POST', '/api/dictation')})


class _BodyTooLarge(Exception):
    """A body that did not say its size, or said less than it sent, passed the size while it was being read."""


class BodyLimit:
    """One layer that holds every HTTP request to a size. A request that says it is larger is refused without a byte of it being
    read; one that does not say - or says less than it sends - is read only until it has passed the size. Nothing is held here:
    the body goes on to the route as it arrives."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.inner(scope, receive, send)
        limit = FILE_BODY_LIMIT if (scope.get('method'), scope.get('path')) in FILE_ROUTES else BODY_LIMIT
        declared = next((value for name, value in scope.get('headers') or () if name == b'content-length'), None)
        if declared is not None and not declared.isdigit():
            return await self._refuse(send, 400, 'The size this request states is not a number.', 'request_size_unreadable')
        if declared is not None and int(declared) > limit:
            return await self._refuse(send, 413, self._why(limit), 'request_too_large')
        seen, begun, over = 0, False, False

        async def receiving():
            nonlocal seen, over
            message = await receive()
            if message.get('type') == 'http.request':
                seen += len(message.get('body') or b'')
                if seen > limit:
                    over = True
                    raise _BodyTooLarge
            return message

        async def sending(message):
            nonlocal begun
            if over:
                return  # what the route makes of a reading that was stopped is not the answer; the size's refusal is
            begun = begun or message['type'] == 'http.response.start'
            await send(message)
        try:
            await self.inner(scope, receiving, sending)
        except _BodyTooLarge:
            pass
        if over and not begun:  # an answer already begun cannot be taken back; the reading has stopped either way
            await self._refuse(send, 413, self._why(limit), 'request_too_large')

    @staticmethod
    def _why(limit):
        return f'This request is larger than NM accepts ({limit // (1024 * 1024)} MB at most).'

    @staticmethod
    async def _refuse(send, status, why, code):
        body = json.dumps({'detail': {'why': why, 'code': code}}).encode('utf-8')
        await send({'type': 'http.response.start', 'status': status,
                    'headers': [(b'content-type', b'application/json'), (b'content-length', str(len(body)).encode('ascii')),
                                (b'cache-control', b'no-store'), (b'connection', b'close')]})
        await send({'type': 'http.response.body', 'body': body})


# The size is held inside the security headers, so that its refusal carries them as every answer does (53a).
app.add_middleware(BodyLimit)
app.add_middleware(SecurityHeaders)
_application = None
_TRUSTED_ORIGINS = 'NM_TRUSTED_ORIGINS'
_CSRF_REFUSED = 'This request could not be verified as coming from the Nyaymalaw page in this browser. Reload the page and try again.'
_NEW_PASSWORD_MAX = 1024
_REFUSED_DEFAULT = (
    'Those credentials were not accepted. Check the email and password, or '
    'use Forgot password. If the problem continues, contact support.')
_REGISTRATION_REFUSED = (
    'Registration could not be completed. Try signing in or use Forgot '
    'password; otherwise contact support.')
_REGISTRATION_UNAVAILABLE = (
    'Registration is temporarily unavailable. Try again later; if it '
    'continues, contact support. Your existing account can still sign in.')
_CONFIRMATION_REQUESTED = (
    'If this address is eligible, a confirmation code has been requested. '
    'Enter the six-digit code within 15 minutes. You have five attempts. '
    'Already registered? Return to Sign in or Forgot password.')
_RESET_REQUESTED = (
    'If an account exists for that email, a link to set a new password is on '
    f'its way. The link works once and expires in {PASSWORD_RESET_MINUTES} minutes.')
_RESET_REFUSED = (
    'That reset link is not valid or has expired. Nothing was changed. Ask for '
    'a new link from Forgot password.')
_mail_log = logging.getLogger('nm.account_mail')
#: What a send of account mail that did not go raises, said by every caller as a delivery failure and never as a programming error
#: (plan AN.48, D168): the outbox could not write, the outbound policy refused the route, or the channel did not confirm it took
#: the message (Gmail refused or unreachable, its sign-in refused, delivery disabled).
_MAIL_NOT_SENT = (OSError, EgressRefused, MailNotConfirmed)
try:
    SERVING = source_fingerprint()
except Exception as exc:
    SERVING = f'unknown: {type(exc).__name__}'

#: Documents one message may carry (owner decisions, 15 Oct 2026). The page holds the same number (DOCUMENTS_PER_MESSAGE in
#: nm/app/app.js, kept equal by a test) so that it never sends what is refused here.
TURN_DOCUMENT_LIMIT = 10
#: Plan AN.53 (53d1, D235): the most characters a message that opens a turn may be. Five times what its follow-up fields hold,
#: because a first message may carry a pasted brief; a count of characters must not refuse what an advocate legitimately sends.
OPENING_MESSAGE_LIMIT = 100_000


def _turn_not_accepted(problems):
    """A turn that fails validation is refused before any work begins, so nothing was saved: said in the app's own refusal form
    (as _conversation_error says the others), with a why in plain words and never the submitted material. The page then says
    "not saved" and offers no resend that cannot succeed, where a bare list of problems left it saying "could not tell whether
    your brief was saved" (plan AN.26)."""
    loc, kind = (problems[0]["loc"], problems[0]["type"]) if problems else ([], "")
    field = loc[1] if len(loc) > 1 else ""
    if field == "document_refs" and len(loc) == 2 and kind == "too_long":
        why = f"A message can carry at most {TURN_DOCUMENT_LIMIT} documents. Send the rest in a second message."
    elif field == "message" and kind in ("missing", "string_too_short", "value_error"):
        why = "The message is empty."
    else:
        why = "This message could not be accepted as it was sent."
    return {"why": why, "code": "turn_not_accepted", "committed": "not_committed", "retryable": False,
            "problems": problems}


async def invalid_request(request: Request, exc: RequestValidationError):
    """Validation describes the rejected shape, never echoes submitted material.

    Pydantic's default `input`/`ctx` may contain credentials or legal content.
    Even an unexpected field NAME is caller-controlled. Known schema fields
    and numeric positions are useful; arbitrary extra keys are not disclosed.
    """
    known = {"body", "path", "query", "header", "cookie"}
    for model in tuple(globals().values()):
        if isinstance(model, type) and issubclass(model, BaseModel):
            known.update(model.model_fields)
    route = request.scope.get("route")
    known.update(getattr(route, "param_convertors", {}))
    details = []
    for error in exc.errors():
        kind = error["type"]
        reason = {
            "missing": "This field is required.",
            "extra_forbidden": "This field is not accepted.",
            "string_too_long": "The value exceeds the supported length.",
        }.get(kind, "The supplied value is not valid for this field.")
        details.append({
            "loc": [part if type(part) is int or part in known else "unrecognised_field"
                    for part in error.get("loc", ())],
            "type": kind, "msg": reason,
        })
    if getattr(route, "name", None) == "turn":
        return JSONResponse(status_code=422, content={"detail": _turn_not_accepted(details)})
    return JSONResponse(status_code=422, content={"detail": details})


async def unavailable_authentication(_request: Request, _exc: AuthenticationUnavailable):
    return JSONResponse(status_code=503, headers={'Retry-After': '60'}, content={
        'detail': 'Account access is temporarily unavailable. Try again later.'})


def application():
    """The wired application, INJECTED by the composition root.

    The edge deliberately does not build it. Which adapter is live is the
    composition root's business, and letting the serving path choose would put
    provider knowledge exactly where it must never be.
    """
    if _application is None:
        raise RuntimeError(
            "no application wired. The composition root must call "
            "set_application() before serving -- see nm.app.composition.")
    return _application


def set_application(app_) -> None:
    global _application
    _application = app_
    with _KEPT_LOCK:  # what was read from another application's store is not this one's
        _READ.clear()
        _LISTED.clear()


class _Released(BaseModel):
    turn_id: str
    matter_id: str | None
    chat_id: str | None = None
    route: str
    mode: str
    mode_statement: str
    blocked: bool
    blocked_reason: str | None
    elements: list[dict]
    material: list[dict] = []
    material_coverage: dict = {}
    metrics: dict
    replayed: bool
    # A receipt establishes a saved released response. `input_admitted`
    # separately says whether the narrative passed admission: a safely saved
    # blocking question must not claim the unadmitted brief was retained.
    # Non-matter replies have no matter commitment to assert.
    committed: str
    input_admitted: bool
    matter_version: int | None
    # P24. INTAKE READINESS, distinct from the turn completing. The web reads
    # this to show whether the file is ready for the task, which a finished turn
    # does not by itself establish (C1 NEVER[4]).
    briefing: dict = {}
    # LB-90. What this message changed on the board, and what waits for the
    # advocate -- the same note the saved receipt carries.
    board_changes: list[dict] = []
    # LB-83. When the answer was saved: the quiet as-at line under each reply.
    at: str | None = None
    # LB-76. The reply as the advocate reads it, told from `elements` and
    # checked on its own words. Empty: the checked findings are shown as they are.
    composed: list[dict] = []
    continuation: dict = {}
    service_status: str | None = None
    # Plan AN.37: what NM asked while it worked on this message, and how each answer came to stand.
    questions_asked: dict | None = None


def _release(output) -> _Released:
    """Validate the checked core's response at the HTTP byte boundary."""
    return _Released.model_validate(output)


def _not_blank(value: str) -> str:
    """`min_length` counts CHARACTERS, and "   " is three of them.

    A whitespace advocate id passed the wire and opened a matter, which is
    an anonymous session on an unattributable file. `Matter.create` now
    refuses it too -- this is here so the caller gets a 422 naming the
    field rather than a 500 from the core.
    """
    if not (value or "").strip():
        raise ValueError("must not be blank")
    return value.strip()


NonBlank = Annotated[str, AfterValidator(_not_blank)]

def _device(device_cookie: str | None, user_agent: str | None) -> str:
    import hashlib
    return hashlib.sha256(
        f"{device_cookie or ''}|{user_agent or ''}".encode("utf8")).hexdigest()


def _client_label(user_agent: str | None) -> str:
    """Coarse client-reported description for recognition, never access authority.

    Do not retain the full header or infer location from it.
    """
    agent = (user_agent or '')[:1024]
    browser = next((name for marker, name in (
        ('Edg/', 'Edge'), ('Firefox/', 'Firefox'), ('Chrome/', 'Chrome'),
        ('Safari/', 'Safari')) if marker in agent), 'Other browser or client')
    platform = next((name for marker, name in (
        ('Android', 'Android'), ('iPhone', 'iPhone'), ('iPad', 'iPad'),
        ('Windows', 'Windows'), ('Macintosh', 'macOS'), ('Linux', 'Linux'))
        if marker in agent), '')
    return f'{browser} on {platform}' if platform else browser


def signed_in(request: Request, nm_session: str | None = Cookie(default=None),
              nm_device: str | None = Cookie(default=None),
              user_agent: str | None = Header(default=None)) -> str:
    """The advocate id, or 401. NEVER a default and never a fallback.

    ONE FAILURE, in the same words, for no cookie / unknown token / expired /
    ended / wrong device. A1's second NEVER is that a failed or expired
    credential discloses nothing about what exists, and a message that
    distinguishes "expired" from "no such session" discloses that a session
    existed. The reason is written to the directory's audit instead.
    """
    session = application().directory.session(
        nm_session or "", _device(nm_device, user_agent), utcnow())
    if session is None or application().directory.identity(session.advocate_id) is None:
        raise HTTPException(status_code=401, detail="not signed in")
    request.state.account_session = session
    # Plan AN.52 (52c2, D209): a signed-in advocate acted - the sign of life a hosted server's idle timer runs from. A request no
    # one is signed in for is not one (an outside monitor asks the health address every minute).
    application().activity.signed_in_action()
    return session.advocate_id


Advocate = Annotated[str, Depends(signed_in)]

# WHAT READING A SAVED CONVERSATION RAISES WHEN IT CANNOT BE READ (plan AN.53, 53j2): the disk; a record that opens and does not
# read as one; and the store's own word for a file that will not open, which these addresses did not catch - so an advocate's own
# damaged conversation was a server error at every one of them. Another kind of failure is not caught here and stays loud.
_UNREADABLE = (OSError, ValueError, StoredObjectUnreadable)

def _trusted_origins(own: str) -> set[str]:
    """THE ORIGINS THAT MAY MAKE A CREDENTIALLED REQUEST, WRITTEN ONCE (plan AN.53, 53j3; D225): those the server's settings name,
    or, where they name none, the server's own - which an HTTP request and the dictation socket each know in their own way."""
    configured = (os.environ.get(_TRUSTED_ORIGINS) or "").strip()
    if configured:
        return {o.strip().rstrip("/") for o in configured.split(",") if o.strip()}
    return {own.rstrip("/")}


def _origins(request: Request) -> set[str]:
    return _trusted_origins(str(request.base_url))


def _require_origin(request: Request, *, allow_absent: bool = False) -> None:
    """One exact origin policy for credentialled writes and public signup."""
    origin = (request.headers.get("origin") or "").rstrip("/")
    referer = request.headers.get("referer") or ""
    trusted = _origins(request)
    if origin:
        accepted = origin in trusted
    elif referer:
        accepted = any(referer.startswith(o + "/") or referer.rstrip("/") == o
                       for o in trusted)
    else:
        accepted = allow_absent
    if not accepted:
        raise HTTPException(status_code=403, detail=_CSRF_REFUSED)


def csrf_protected(request: Request,
                   nm_session: str | None = Cookie(default=None),
                   x_nm_csrf: str | None = Header(default=None)) -> None:
    """Refuse an unsafe cookie-authenticated request the page did not make.

    BK-31-AC20. Until this existed the only thing between a signed-in advocate
    and a cross-site write was `samesite=lax` on the session cookie -- one
    control, owned by the browser rather than by us, absent in older clients
    and no help at all against a same-site origin.

    TWO CHECKS, BECAUSE EITHER ALONE FAILS OPEN SOMEWHERE.

    The origin check is exact and same-origin by default. It refuses a request
    that declares NO origin and no referer, which is the fail-closed choice: a
    browser sends `Origin` on every cross-origin unsafe request, so an absent
    one is either a same-origin request (which will also carry the header
    below) or a client this endpoint has no reason to serve. An absent input
    reading as permission is §9, and it is how most hand-written origin checks
    are bypassed.

    The token check is a double submit BOUND TO THE SESSION: the readable
    cookie carries `sha256("nm-csrf:" + session token)`, page script echoes it
    as a header, and the server recomputes it from the httponly session cookie
    it received. A cross-site page can read neither cookie nor set the header,
    and a token minted for one session cannot authorise a request carrying
    another -- which a random per-user token would allow.
    """
    # NO SESSION COOKIE, NOTHING TO PROTECT, AND THE 401 IS THE HONEST ANSWER.
    #
    # A route-level dependency runs BEFORE the handler's own, so without this a
    # caller with no session at all got 403 from here instead of 401 from
    # `signed_in`. That is not a harmless swap: `nm/app/app.js` keys its
    # sign-out-and-restore behaviour on 401, and the contract test for the turn
    # route asserts it.
    #
    # It is not a weakening either. CSRF is the risk that a browser ATTACHES
    # CREDENTIALS the caller could not otherwise supply; with no session cookie
    # there is no credential to ride and no privileged operation to reach --
    # every route carrying this dependency also requires `Advocate`, which
    # `tests/test_every_unsafe_route_is_csrf_protected` enforces so this
    # sentence cannot quietly stop being true.
    if not nm_session:
        return

    _require_origin(request)

    expected = csrf_token(nm_session or "")
    if not x_nm_csrf or not hmac.compare_digest(x_nm_csrf, expected):
        raise HTTPException(status_code=403, detail=_CSRF_REFUSED)


CsrfProtected = Depends(csrf_protected)

class TurnRequest(BaseModel):
    # NO `advocate_id`. It came from the body, which means the caller asserted
    # who they were and the product recorded that assertion on the file. It now
    # comes from the session, and there is no field here to override it with.
    # Plan AN.53 (53d1, D235): a message that opens a turn may carry a pasted brief, and is not without end.
    message: str = Field(min_length=1, max_length=OPENING_MESSAGE_LIMIT)

    @field_validator("message")
    @classmethod
    def preserve_original_message(cls, value: str) -> str:
        """Reject blank input without normalising the advocate's source words."""
        _not_blank(value)
        return value

    matter_id: str | None = Field(default=None, max_length=200)
    chat_id: str | None = Field(default=None, max_length=200)
    thread_id: str | None = Field(default=None, max_length=200)
    turn_id: str | None = Field(default=None, max_length=200)
    #: The model and the effort the advocate chose for this message (plan AN.33, D23; AN.58, D288), from the server's own lists
    #: (/api/turn-choices); 6 Luna and medium (Standard) unless chosen. A new message may name only a model offered now.
    model: str = DEFAULT_TURN_MODEL
    effort: str = DEFAULT_EFFORT

    @field_validator("model")
    @classmethod
    def offered_model(cls, value: str) -> str:
        if value not in {model for model, _, _ in TURN_CHOICES}:
            raise ValueError("Choose a model from the list NM offers.")
        return value

    @field_validator("effort")
    @classmethod
    def offered_effort(cls, value: str) -> str:
        if value not in EFFORT_CHOICES:
            raise ValueError("Choose how thorough NM is from the list it offers.")
        return value
    #: Documents sent with this message, by their exact references (owner decisions,
    #: 15 Oct 2026); each is read from the signed-in advocate's own space only.
    document_refs: list[Annotated[str, Field(max_length=120)]] = Field(default_factory=list, max_length=TURN_DOCUMENT_LIMIT)
    #: Plan AN.48 (48a; D134-D135): "interactive" - the message is worked step by step, stopping for the advocate's go-ahead after
    #: each step (the page asks for it unless the advocate chose end to end); absent or "end_to_end" - end to end, as before.
    steps: Literal['interactive', 'end_to_end'] | None = None
    today: date | None = None
    jurisdiction: str = FORUM
    work_product: str = ""
    """An explicit protective_triage request is not permission without a live declaration."""
    # BK-36. THE VERSION THE CALLER BELIEVES IT IS WRITING ON TOP OF.
    #
    # The per-matter lock and the exact version check already stop two writers
    # silently winning INSIDE the store. What was missing is the browser's
    # half: a second tab that loaded the matter, sat for ten minutes and then
    # sent a brief was writing on top of a file it had never seen, and the
    # first it heard of it was a turn derived from facts it did not know
    # about.
    #
    # `None` MEANS THE CALLER DID NOT CHECK, and it is accepted rather than
    # refused: the API is used by tools and tests that legitimately do not
    # hold a version. What it must never do is read as "I checked and it
    # matched", so the two are different values and the mismatch is a 409 with
    # both numbers in it.
    expected_version: int | None = None

    parties: dict[str, str] = Field(default_factory=dict)
    """BK-34. Who is involved, given at intake: name -> side."""

    release: dict[str, str] = Field(default_factory=dict)
    """BK-34. Screens this advocate releases with this brief: kind -> why.

    The signed-in advocate is the named releaser -- the identity comes from
    the session, never from the body, so a caller cannot release a screen in
    somebody else's name.
    """

    capacity: dict[str, str] | None = None
    """Explicit capacity state/basis; authenticated actor and time are server-owned."""

    keep_in_matter: bool = False
    """F-C-04. The advocate chose to keep a message NM asked about in this matter."""


def serving_state() -> dict:
    """WHAT THIS PROCESS IS RUNNING, AND WHETHER THE TREE HAS MOVED PAST IT.

    `SERVING` is frozen at import and describes what is RUNNING. Recomputing
    the fingerprint now describes what is ON DISK. The comparison is the whole
    point, and the server is the only party that has both numbers -- the
    browser cannot see the tree and the tree cannot see the process.

    WHY THIS IS HERE RATHER THAN IN A TOOL. It happened three times on
    6 September 2026, in one session, and each time it looked like a product
    defect and cost a round trip:

        the browser held a cached app.js and Register did nothing;
        :8071 had no /api/register at all, three commits behind;
        :8078 served the 12-character password rule after it became 8.

    The last one was reported with a screenshot of the OLD refusal message,
    against a fix that was already committed and green. The code was right,
    the running thing was old, and nothing anywhere said so. A tool would
    have caught it and nobody would have run it -- R-6's failure, which this
    plan already names.

    THREE STATES, and the third is why `stale` is not a bool. A fingerprint
    that could not be computed must not read as "nothing has changed": that is
    S1 on the check built to catch S1, and it has happened here before.
    """
    if SERVING.startswith("unknown:"):
        return {"serving": SERVING, "tree": "not assessed",
                "code_state": "not_assessed",
                "why": "the fingerprint of the running code could not be "
                       "computed, so nothing can be said about whether the "
                       "tree has moved past it"}
    try:
        tree = source_fingerprint()
    except Exception as exc:  # noqa: BLE001 -- NOT ASSESSED, said as a value
        return {"serving": SERVING, "tree": f"unknown: {type(exc).__name__}",
                "code_state": "not_assessed",
                "why": "the working tree could not be fingerprinted"}

    if tree == SERVING:
        return {"serving": SERVING, "tree": tree, "code_state": "current"}
    return {
        "serving": SERVING, "tree": tree, "code_state": "stale",
        "why": f"this process loaded {SERVING} and the working tree is now "
               f"{tree}. Everything it serves -- pages, refusals, gate "
               f"decisions -- is the older code. Restart it.",
    }


#: Plan AN.52 (52a3): the words readiness uses for a capability's state. They are the composition root's (READY, NOT_READY in
#: nm/app/composition.py), which this edge does not import; a test holds the two to each other.
_READY, _NOT_READY = 'ready', 'not ready'
_LAW = ('the held law: provision', 'the held law: judgment')


def _measured_readiness(wired) -> dict:
    """What readiness last measured, measuring nothing now; {} for an application that has no such owner."""
    readiness = getattr(wired, 'readiness', None)
    return readiness(measure=False) if callable(readiness) else {}


@app.get("/api/health")
def health(response: Response) -> dict:
    """UP OR DOWN, AND NOTHING ELSE (plan AN.52, 52a3, D207; the review's F-11). This address answers anyone, signed in or not.
    It said the provider's and the model's names, the fingerprints of the running code and of the code on disk, where the steps
    are worked and how many wait - and 'ready' whatever was true. It is 'down' where readiness last measured a capability as
    not ready, where the steps are a separate worker's and it is not heard from, or where the application cannot be asked at
    all; which, and why, is not said here. What the page
    needs is at /api/health/detail, for a signed-in advocate."""
    try:
        wired = application()
        steps = wired.health().get('steps') or {}
        # An outside monitor read the steps line here to say when the step worker had stopped (D167). It is told the same thing
        # in the one word it is now given: where the steps are another process's and that process is not heard from, down.
        down = (any(entry.get('state') == _NOT_READY for entry in _measured_readiness(wired).values())
                or (steps.get('mode') == 'separate' and steps.get('worker') != 'alive'))
    except Exception:  # noqa: BLE001 -- whatever stops the application being asked, this address still answers: down
        logging.getLogger('nm.health').warning('The health answer could not ask the application; answered down.', exc_info=True)
        down = True
    response.headers['Cache-Control'] = 'no-store'
    if down:
        response.status_code = 503
    return {'status': 'down' if down else 'up'}


@app.get("/api/health/detail")
def health_detail(advocate_id: Advocate, request: Request, response: Response) -> dict:
    """What the page shows of the server's state, for a signed-in advocate (plan AN.52, 52a3, D207): whether the library can be
    read, as readiness measured it; how the steps stand (D167); whether the running code is the code on disk; whether the model
    is a stand-in; and each capability's state. No provider, no model, no fingerprint, and no reason for a state - a reason is
    the search's or the store's own words and can hold a path; those are the operator's (the check command) and the Admin
    area's."""
    wired = application()
    said, measured, build = wired.health(), _measured_readiness(wired), serving_state()
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    law = [measured.get(name, {}).get('state') for name in _LAW]
    corpus = ('not_connected' if getattr(wired, 'legal_search', None) is None else
              'NOT READABLE' if _NOT_READY in law else
              'readable' if law == [_READY, _READY] else 'configured_unverified')
    detail = {'runtime': said.get('runtime'), 'corpus': corpus, 'steps': said.get('steps'),
              'rehearsal': said.get('provider') == 'scripted', 'code_state': build['code_state'],
              'readiness': {name: entry.get('state') for name, entry in measured.items()}}
    if build['code_state'] == 'stale':
        detail['why'] = ('This server is running code that is no longer on disk. Everything it serves is the older code. '
                         'Restart it.')
    elif 'why' in build:
        detail['why'] = build['why']  # 'could not be computed': a sentence, never a fingerprint
    response.headers['Cache-Control'] = 'no-store'
    return detail


def failure_reference() -> str:
    """A short reference for one failure, which the advocate can quote and the operator find in the log."""
    return 'NM-' + os.urandom(4).hex().upper()


async def unexpected_failure(request: Request, exc: Exception):
    """A failure nobody caught, answered by code's one sentence (plan AN.56, piece 56d; D261): what happened, what to do, and a
    reference. The log has the reference with the route, the kind of failure and where in the code it arose - never its message or
    any value, which can hold an advocate's words; the server still records the failure as its own (the error is raised on)."""
    reference = failure_reference()
    route = getattr(request.scope.get('route'), 'path', None) or 'an unknown address'
    frames = traceback.extract_tb(exc.__traceback__)[-6:]
    logging.getLogger('nm.failure').error('Failure %s on %s %s: %s, at %s', reference, request.method, route,
                                          type(exc).__name__, ' < '.join(f'{Path(frame.filename).name}:{frame.lineno} {frame.name}'
                                                                         for frame in reversed(frames)))
    return JSONResponse(status_code=500, headers={'Cache-Control': 'no-store'}, content={
        'detail': (f'NM met a fault of its own and could not finish this. Try again in a moment; if it happens again, quote '
                   f'reference {reference} when you report it.'), 'reference': reference})


app.add_exception_handler(RequestValidationError, invalid_request)
app.add_exception_handler(AuthenticationUnavailable, unavailable_authentication)
app.add_exception_handler(Exception, unexpected_failure)

class Credentials(BaseModel):
    # Plan AN.53 (53d1, D235): the name is at most what an email address can be. THE PASSWORD HAS NO LENGTH OF ITS OWN HERE, on
    # purpose: an account made before new passwords were bounded may hold a longer one and must still sign in
    # (tests/test_public_email_registration.py); what bounds it is the size of the request (BODY_LIMIT).
    advocate_id: NonBlank = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1)


class ModelPermissionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accepted: StrictBool
    notice_version: str = Field(min_length=1, max_length=64)
    expected_version: int = Field(strict=True, ge=0)


@app.get("/api/account/model-permission")
def model_permission(advocate_id: Advocate) -> dict:
    from nm.shared.external_ai_contracts import NOTICE_VERSION

    try:
        record = application().directory.model_permission(advocate_id)
    except AuthenticationUnavailable as exc:
        raise HTTPException(503, "AI permission is unavailable. Nothing has been enabled.") from exc
    return {"notice_version": NOTICE_VERSION, "version": record.version if record else 0,
            "accepted": bool(record and record.permits(advocate_id, utcnow())),
            "recorded_at": record.recorded_at.isoformat() if record else None}


@app.post("/api/account/model-permission", dependencies=[CsrfProtected])
def set_model_permission(req: ModelPermissionRequest, advocate_id: Advocate) -> dict:
    from nm.shared.external_ai_contracts import NOTICE_VERSION, ModelPermission

    if req.notice_version != NOTICE_VERSION:
        raise HTTPException(422, "The AI sharing notice changed. Reload and read it again.")
    record = ModelPermission(advocate_id, req.notice_version, req.accepted,
                             utcnow(), req.expected_version + 1)
    try:
        application().directory.record_model_permission(
            record, expected_version=req.expected_version)
    except (ValueError, AccountBusy) as exc:
        raise HTTPException(409, str(exc)) from exc
    except AuthenticationUnavailable as exc:
        raise HTTPException(
            503, "AI permission could not be recorded. Nothing has been enabled.") from exc
    return model_permission(advocate_id)


class DictationSettingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    live: StrictBool
    expected_version: int = Field(strict=True, ge=0)


def _dictation_view(setting: dict) -> dict:
    from nm.shared.model_config import AUDIO_PRICE_PER_MINUTE

    standard, live = application().transcription_model, application().live_transcription_model
    return {**setting, "model": live if setting["live"] else standard,
            "per_minute": {"standard": AUDIO_PRICE_PER_MINUTE.get(standard),
                           "live": AUDIO_PRICE_PER_MINUTE.get(live)}}


@app.get("/api/account/dictation")
def dictation_setting(advocate_id: Advocate) -> dict:
    """Which speech model dictation uses: gpt-transcribe unless the advocate turned on
    live words (owner decision, 15 Oct 2026)."""
    try:
        return _dictation_view(application().directory.dictation_setting(advocate_id))
    except AuthenticationUnavailable as exc:
        raise HTTPException(503, "The dictation setting could not be read.") from exc


@app.post("/api/account/dictation", dependencies=[CsrfProtected])
def set_dictation_setting(req: DictationSettingRequest, advocate_id: Advocate) -> dict:
    try:
        setting = application().directory.record_dictation_setting(
            advocate_id, live=req.live, expected_version=req.expected_version, now=utcnow())
    except (ValueError, AccountBusy) as exc:
        raise HTTPException(409, str(exc)) from exc
    except AuthenticationUnavailable as exc:
        raise HTTPException(503, "The dictation setting was not saved.") from exc
    return _dictation_view(setting)


class UsageNotice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step: int = Field(strict=True, ge=1, le=50)


def _usage_view(standing: dict) -> dict:
    """What an advocate is shown of their allowance (owner decision O21): the percentage left, never an
    amount, and the notice due now, if any (P53), with how long it stays by itself."""
    from nm.arrive.usage_port import SELF_CLOSING_SECONDS, SELF_CLOSING_STEPS, due_notice

    step = due_notice(standing["left"], standing["noticed"])
    # There are no plans yet (payment comes later, by UPI): every allowance is the trial's. At nothing
    # left the page says the owner's words of P51, from their one owner, in place of a notice.
    return {"plan": "Trial", "left": standing["left"], "notice": None if step is None else {
        "step": step, "closes_after_seconds": SELF_CLOSING_SECONDS if step in SELF_CLOSING_STEPS else None},
        "limit": USAGE_LIMIT_MESSAGE if standing["left"] <= 0 else None}


@app.get("/api/turn-choices")
def turn_choices(advocate_id: Advocate) -> dict:
    """The models and the efforts an advocate may choose for a message, the server's own lists (plan AN.33, D23; AN.58, D288): each
    model with what it is for and what it costs beside 6 Luna, each effort as how thorough NM is in plain words, and the defaults
    each conversation opens with."""
    return {"models": [{"id": model, "label": label, "cost": cost} for model, label, cost in TURN_CHOICES],
            "efforts": [{"id": effort, "label": EFFORT_WORDS[effort]} for effort in EFFORT_CHOICES],
            "default": {"model": DEFAULT_TURN_MODEL, "effort": DEFAULT_EFFORT}}


@app.get("/api/usage")
def usage(advocate_id: Advocate) -> dict:
    """The signed-in advocate's allowance, as a percentage left (owner decisions O21-O24; plan AN.17).
    The first read of an account gives it its trial."""
    from nm.arrive.usage_port import UsageRefused

    try:
        return _usage_view(application().usage.standing(advocate_id))
    except UsageRefused as exc:
        raise HTTPException(503, "Your usage could not be read just now.") from exc


@app.post("/api/usage/notice", dependencies=[CsrfProtected])
def usage_notice(req: UsageNotice, advocate_id: Advocate) -> dict:
    """The advocate has been shown this usage notice, wherever they sign in next (P53)."""
    from nm.arrive.usage_port import NOTICE_STEPS, UsageRefused

    if req.step not in NOTICE_STEPS:
        raise HTTPException(422, "That is not one of the usage notices.")
    try:
        application().usage.noticed(advocate_id, req.step)
        return _usage_view(application().usage.standing(advocate_id))
    except UsageRefused as exc:
        raise HTTPException(503, "The notice could not be recorded, so it may show again.") from exc


class RegistrationConsent(BaseModel):
    """Two required acknowledgements and a separate optional OpenAI choice.

    Implementation Plan F-A-09. STRICT booleans: `"true"` or `1` is not a person
    ticking a box, and a lax model would turn either into one.
    """

    model_config = ConfigDict(extra="forbid")

    notice_version: str = Field(min_length=1, max_length=64)
    agreed: StrictBool
    adult: StrictBool
    external_ai: StrictBool = False
    external_ai_notice_version: str | None = Field(default=None, max_length=64)


class Registration(BaseModel):
    """Public account creation, or password-only acceptance of an invitation.

    Public email is an unverified sign-in handle, not a qualification or a
    shared-firm assignment. The optional invitation header selects the older
    bound-identity lane; that lane cannot accept a caller-supplied email.

    `consent` is REQUIRED on the public lane, whose page shows the privacy
    notice; on the invitation lane it is recorded when given.
    """

    model_config = ConfigDict(extra="forbid")

    email: str | None = Field(default=None, max_length=320)
    password: str = Field(min_length=1, max_length=_NEW_PASSWORD_MAX)
    password_again: str = Field(min_length=1, max_length=_NEW_PASSWORD_MAX)
    consent: RegistrationConsent | None = None


def _consent(given: RegistrationConsent | None, now):
    """The consent record a registration carries, or 422 saying what is missing."""
    from nm.arrive.advocate_contracts import CONSENT_REQUIRED, registration_consent

    if given is None:
        raise HTTPException(422, CONSENT_REQUIRED)
    try:
        return registration_consent(given.notice_version, given.agreed, given.adult, now,
                                    external_ai=given.external_ai,
                                    external_ai_notice_version=given.external_ai_notice_version)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


class ForgotPassword(BaseModel):
    """Ask for a reset link. Implementation Plan F-A-03."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=320)


class PasswordResetRequest(BaseModel):
    """Spend one emailed reset link on a new password."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1, max_length=512)
    password: str = Field(min_length=1, max_length=_NEW_PASSWORD_MAX)
    password_again: str = Field(min_length=1, max_length=_NEW_PASSWORD_MAX)


def _workspace(identity) -> dict:
    """The one server-owned context in which this advocate's files are held."""
    workspace_id = (identity.firm_id or "").strip()
    return {
        "id": workspace_id or f"advocate:{identity.id}",
        "label": workspace_id or f"{identity.name}'s private workspace",
        "scope": "the matters held for this advocate",
    }


def _professional_status(directory, identity, now) -> dict:
    """Expose only derived approval; unavailable approval never blocks sign-in."""
    return read_professional_status(directory.professional_approval, identity.id, now)


def registration_origin(request: Request,
                        x_enrolment_invitation: str | None = Header(default=None)) -> None:
    """Public signup needs the page origin; invitation API clients need their token.

    A supplied foreign origin is refused on either lane. Header presence,
    including an empty/invalid token, selects the invited lane and never falls
    back to public signup. Its ordinary token controls still decide admission.
    """
    _require_origin(request, allow_absent=x_enrolment_invitation is not None)


def _admit_auth_attempt(directory, advocate_id, source, now, *, action: str) -> None:
    """One admission boundary for every failure-counted authentication door.

    Counters and thresholds remain owned by the directory and attempts policy.
    An unreadable counter cannot enforce guessing limits and refuses admission.
    No refused retry is itself a failure, so knocking cannot extend a pause.
    """
    counts = directory.failures_since(advocate_id, source, now - attempts.WINDOW)
    if counts is None or not directory.limiter_available():
        raise HTTPException(503, 'Account access is temporarily unavailable. Try again later.',
                            headers={'Retry-After': '60'})
    seen = attempts.verdict(counts[0], counts[1], now)
    if not seen.allowed:
        retry_after = max(1, ceil(seen.retry_after.total_seconds()))
        raise HTTPException(status_code=429, detail=seen.said_for(action),
                            headers={"Retry-After": str(retry_after)})


@app.post("/api/register", dependencies=[Depends(registration_origin)])
@implements("A1")
def register(body: Registration, request: Request,
             x_enrolment_invitation: str | None = Header(default=None)) -> dict:
    """Enrol an advocate, and DO NOT sign them in.

    Registration and authentication are separate acts. Issuing a session here
    would mean a form post that creates an account also creates a logged-in
    session on whatever machine sent it -- and A1's first NEVER is that a
    session cannot be presented from a machine that never authenticated. They
    register, then they sign in, and the sign-in is where the device binding
    is minted.

    THE PASSWORD MINIMUM IS NOT RESTATED HERE. `advocate.enrol` raises on a
    short one, and it is reached by this route, the enrolment tool, a
    migration and every test fixture. Its own docstring says why: *"a rule
    that lives at one door is a rule with a back one."* This route catches
    that refusal and passes the reason through rather than inventing a second
    threshold that will drift from the first.
    """
    from nm.arrive.advocate_contracts import (
        AdvocateIdentity,
        Enrolment,
        enrol,
        registration_email,
        token_fingerprint,
    )
    from nm.arrive.directory_port import (
        AlreadyEnrolled,
        InvitationRefused,
        RegistrationUnavailable,
    )

    now = utcnow()
    source = request.client.host if request.client else "unknown-source"
    directory = application().directory
    invited = x_enrolment_invitation is not None
    if not invited and not _public_registration_available():
        raise HTTPException(503, 'Public registration is not available while email delivery '
                            'is disabled. Existing accounts can still sign in.')
    invitation = (x_enrolment_invitation or "").strip()
    rate_key = f"invitation:{token_fingerprint(invitation)}"
    if invited:
        if "email" in body.model_fields_set:
            raise HTTPException(422, "An invitation supplies its own account identity.")
        consent = _consent(body.consent, now) if body.consent is not None else None
        _admit_auth_attempt(directory, rate_key, source, now, action="enrolment")
    else:
        try:
            email = registration_email(body.email)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        # CONSENT BEFORE ADMISSION. Implementation Plan F-A-09: this is the door the
        # register card uses, and the card shows the privacy notice, so an
        # account made here without its consent is refused -- before the
        # attempt is counted and before a password is derived.
        consent = _consent(body.consent, now)
        try:
            admitted = directory.admit_registration(email, source, now)
        except RegistrationUnavailable as exc:
            raise HTTPException(503, _REGISTRATION_UNAVAILABLE,
                                headers={"Retry-After": "60"}) from exc
        if not admitted.allowed:
            retry_after = max(1, ceil(admitted.retry_after.total_seconds()))
            raise HTTPException(
                429, "Too many registration attempts. Wait and try again.",
                headers={"Retry-After": str(retry_after)})

    if body.password != body.password_again:
        # BEFORE the credential is derived, so a typo costs nothing and the
        # two strings never both reach the hash.
        raise HTTPException(
            status_code=400,
            detail="The two passwords do not match. Nothing was saved.")

    try:
        credential = enrol(body.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        if invited:
            identity = directory.accept_invitation(invitation, credential, now,
                                                   consent=consent)
        else:
            identity = AdvocateIdentity(id=email, name=email, email=email)
            pending = directory.begin_pending_registration(Enrolment(
                identity=identity, credential=credential, created_at=now,
                consent=consent), now)
            _send_confirmation(email, pending['code'])
            return JSONResponse(status_code=202, content={
                'state': 'confirmation_required', 'email': email,
                'flow': pending['flow'], 'detail': _CONFIRMATION_REQUESTED,
                'delivery': 'mailbox' if getattr(application().mail, 'delivers_to_mailbox', False)
                else 'local_outbox_only'})
    except InvitationRefused as exc:
        directory.note_failure(rate_key, source, now)
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except AlreadyEnrolled as exc:
        raise HTTPException(status_code=409, detail=(
            str(exc) if invited else _REGISTRATION_REFUSED)) from exc
    except (OSError, RegistrationUnavailable) as exc:
        raise HTTPException(503, _REGISTRATION_UNAVAILABLE,
                            headers={"Retry-After": "60"}) from exc

    # RETURNED BECAUSE IT IS WHAT THEY SIGN IN WITH. A registration that
    # succeeds and does not say what to type next has enrolled someone who
    # cannot get in.
    return {
        "advocate_id": identity.id,
        "name": identity.name,
    }


def _public_registration_available() -> bool:
    settings = application().environment
    mode = settings.get('NM_PUBLIC_REGISTRATION', 'disabled')
    if mode == 'local-test':
        return (settings.get('NM_MODEL_PROVIDER') == 'scripted'
                and getattr(application().mail, 'delivery_mode', '') == 'local_outbox_only')
    return (mode == 'enabled' and bool(getattr(application().mail, 'delivers_to_mailbox', False))
            and bool(settings.get('NM_PUBLIC_URL', '').startswith('https://')))


@app.get('/api/account-capabilities')
def account_capabilities() -> dict:
    from nm.arrive.account_confirmation_contracts import CODE_ATTEMPTS, CODE_MINUTES, RESEND_SECONDS
    return {'public_registration': _public_registration_available(),
            'mail_delivery': 'mailbox' if getattr(application().mail, 'delivers_to_mailbox', False)
            else getattr(application().mail, 'delivery_mode', 'disabled'), 'confirmation_digits': 6,
            'confirmation_minutes': CODE_MINUTES, 'confirmation_attempts': CODE_ATTEMPTS,
            'resend_seconds': RESEND_SECONDS}


def _send_confirmation(email: str, code: str | None) -> None:
    if code is None:
        return
    from nm.arrive.mail_contracts import confirmation_mail
    try:
        application().mail.send(confirmation_mail(email, code))
    except _MAIL_NOT_SENT as exc:
        _mail_log.error('confirmation not queued: %s', type(exc).__name__)
        raise HTTPException(503, 'Confirmation delivery could not be confirmed. '
                            'Wait before requesting another code.') from None


class ConfirmEmail(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: str = Field(min_length=1, max_length=320)
    code: str = Field(pattern=r'^[0-9]{6}$')
    flow: str = Field(default='', max_length=128)
    password: str | None = Field(default=None, max_length=_NEW_PASSWORD_MAX)
    password_again: str | None = Field(default=None, max_length=_NEW_PASSWORD_MAX)


class PendingCancellation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: str = Field(min_length=1, max_length=320)
    flow: str = Field(min_length=1, max_length=128)


@app.post('/api/register/cancel', dependencies=[Depends(registration_origin)])
def cancel_registration(body: PendingCancellation, request: Request) -> dict:
    from nm.arrive.advocate_contracts import registration_email
    from nm.arrive.directory_port import RegistrationUnavailable
    try:
        email = registration_email(body.email)
        directory = application().directory
        source = request.client.host if request.client else 'unknown-source'
        admitted = directory.admit_registration(email, source, utcnow())
        if not admitted.allowed:
            raise HTTPException(429, 'Too many requests. Wait before trying again.')
        return {'cancelled': application().directory.cancel_pending_registration(
            email, body.flow, utcnow())}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except (OSError, RegistrationUnavailable) as exc:
        raise HTTPException(503, 'The pending registration could not be changed.') from exc


@app.post('/api/register/confirm', dependencies=[Depends(registration_origin)])
def confirm_email(body: ConfirmEmail, request: Request) -> dict:
    from nm.arrive.account_confirmation_contracts import ConfirmationRefused
    from nm.arrive.advocate_contracts import enrol, registration_email
    from nm.arrive.directory_port import RegistrationUnavailable
    try:
        email = registration_email(body.email)
        directory = application().directory
        source = request.client.host if request.client else 'unknown-source'
        _admit_auth_attempt(directory, 'confirm:' + email, source, utcnow(), action='confirmation')
        credential = None
        if body.password is not None:
            if body.password != body.password_again:
                raise ValueError('The two passwords do not match. Nothing was changed.')
            credential = enrol(body.password)
        try:
            identity = directory.confirm_registration(
                email, body.code, body.flow, credential, utcnow())
        except ConfirmationRefused:
            directory.note_failure('confirm:' + email, source, utcnow())
            raise
    except (ValueError, ConfirmationRefused) as exc:
        raise HTTPException(400, str(exc)) from None
    except (OSError, RegistrationUnavailable) as exc:
        raise HTTPException(503, 'Confirmation is unavailable. Wait and try again.') from exc
    return {'state': 'confirmed', 'advocate_id': identity.id,
            'detail': 'Email confirmed. Sign in with your password.'}


@app.post('/api/register/resend', dependencies=[Depends(registration_origin)], status_code=202)
def resend_confirmation(body: ForgotPassword, request: Request) -> dict:
    from nm.arrive.advocate_contracts import registration_email
    from nm.arrive.directory_port import RegistrationUnavailable
    try:
        email = registration_email(body.email)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    directory = application().directory
    source = request.client.host if request.client else 'unknown-source'
    try:
        admitted = directory.admit_registration(email, source, utcnow())
        if not admitted.allowed:
            raise HTTPException(429, 'Too many requests. Wait before trying again.',
                                headers={'Retry-After': str(max(
                                    1, ceil(admitted.retry_after.total_seconds())))})
        _send_confirmation(email, directory.resend_registration(email, utcnow()))
    except (OSError, RegistrationUnavailable) as exc:
        raise HTTPException(503, 'Confirmation is unavailable. Wait and try again.') from exc
    return {'detail': _CONFIRMATION_REQUESTED}


def public_origin(request: Request) -> None:
    """A public account door the page itself submits. Its origin is required.

    No session exists yet, so there is no CSRF value to double-submit; an exact
    same-origin check is what stops another site from driving these forms --
    for instance, from flooding strangers' inboxes with reset links.
    """
    _require_origin(request)


def login_origin(request: Request) -> None:
    """Refuse browser cross-origin login; credential-bearing API clients still work."""
    _require_origin(request, allow_absent=True)


def _public_base(request: Request) -> tuple[str, str]:
    """(the configured public URL or "", this request's own base URL).

    A RESET LINK IS NEVER BUILT FROM A REQUEST HEADER ALONE when it can reach a
    real mailbox. The Host header is the caller's to choose, and a link built
    from it lets an attacker ask for a reset of someone else's account and
    receive a link pointing at their own server -- carrying the victim's token.
    `NM_PUBLIC_URL` is the operator's statement of where this product lives;
    `_send_reset_link` refuses to mail a link without it unless the channel is
    the local outbox, which no attacker's inbox can read.
    """
    configured = (application().environment.get("NM_PUBLIC_URL") or "").strip()
    return configured.rstrip("/"), str(request.base_url).rstrip("/")


def _send_reset_link(email: str, configured: str, fallback: str, now) -> None:
    """Issue and queue one reset link. Runs AFTER the neutral answer is sent.

    WHY AFTER. Issuing a link and writing a message takes time that looking up
    an unknown address does not; doing it inside the request would make the
    answer's timing say whether the account exists. As a background task the
    response is identical in content and in timing either way.

    NEVER SILENT, NEVER RAISED INTO THE SERVER. The person who asked cannot be
    told a delivery failed -- that would say the account exists -- so a failure
    is logged at ERROR with its cause and never the link, and `/api/health`
    states what the mail channel is. A programming error is logged with its
    traceback, separately, so it cannot pass for a delivery problem.
    """
    from nm.arrive.mail_contracts import password_reset_mail

    mail = application().mail
    base = configured or (
        "" if getattr(mail, "delivers_to_mailbox", True) else fallback)
    try:
        token = application().directory.issue_password_reset(email, now)
        if token is None:
            return
        if not base:
            _mail_log.error("password reset link not sent: NM_PUBLIC_URL is not "
                            "configured for a mailbox-delivering channel")
            return
        # The link opens the app, which lives at /app now that nyaymalaw.in opens the public
        # homepage (plan AN.16); the token stays in the fragment, never sent to the server.
        mail.send(password_reset_mail(email, f"{base}/app#reset={token}"))
    except _MAIL_NOT_SENT as exc:
        _mail_log.error("password reset link not delivered: %s", type(exc).__name__)
    except Exception:  # noqa: BLE001 -- a programming error, reported as one
        _mail_log.exception("password reset link failed with a programming error")


def _send_reset_link_for_an_admin(email: str, request: Request, now) -> str:
    """Issue and send one reset link for an admin who asked for it (plan AN.46), and say truthfully what became of it: "mailed" (to a
    mailbox), "local-outbox" (written to this installation's own outbox, from which no mail leaves), "no-address" (the account has no
    address to send to), "not-configured" (a mailbox-delivering channel with no NM_PUBLIC_URL, so no link is built) or "not-delivered"."""
    from nm.arrive.mail_contracts import password_reset_mail

    mail = application().mail
    delivers = bool(getattr(mail, "delivers_to_mailbox", True))
    configured, fallback = _public_base(request)
    base = configured or ("" if delivers else fallback)
    token = application().directory.issue_password_reset(email, now)
    if token is None:
        return "no-address"
    if not base:
        return "not-configured"
    try:
        mail.send(password_reset_mail(email, f"{base}/app#reset={token}"))
    except _MAIL_NOT_SENT as exc:
        _mail_log.error("password reset link not delivered: %s", type(exc).__name__)
        return "not-delivered"
    return "mailed" if delivers else "local-outbox"


@app.post("/api/password/forgot", dependencies=[Depends(public_origin)],
          status_code=202)
@implements("A1")
def forgot_password(body: ForgotPassword, request: Request,
                    background: BackgroundTasks) -> dict:
    """Send a reset link to an account's email. The same answer either way.

    EVERY REQUEST IS COUNTED, whether or not an account exists, against the
    address and against the source. A counter that moved only for real accounts
    would itself say which addresses are registered, and the limit is what
    stops this door being used to fill a stranger's inbox.
    """
    from nm.arrive.advocate_contracts import registration_email

    now = utcnow()
    source = request.client.host if request.client else "unknown-source"
    directory = application().directory
    try:
        email = registration_email(body.email)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    rate_key = f"password-reset:{email}"
    _admit_auth_attempt(directory, rate_key, source, now,
                        action="password reset request")
    directory.note_failure(rate_key, source, now)
    configured, fallback = _public_base(request)
    background.add_task(_send_reset_link, email, configured, fallback, now)
    return {"detail": _RESET_REQUESTED}


@app.post("/api/password/reset", dependencies=[Depends(public_origin)])
@implements("A1")
def reset_password(body: PasswordResetRequest, request: Request) -> dict:
    """Spend one reset link on a new password, and end every session.

    THE PASSWORDS ARE CHECKED BEFORE THE LINK IS TOUCHED. A mismatch or a
    password the rules refuse costs nothing and leaves the link usable; only a
    change that is about to happen spends it.
    """
    from nm.arrive.advocate_contracts import enrol

    now = utcnow()
    source = request.client.host if request.client else "unknown-source"
    directory = application().directory
    # PER SOURCE. A key shared by everyone would let one caller's failures pause
    # every advocate's reset; the token itself is 256 random bits, so there is
    # no account to aim a guess at.
    rate_key = f"password-reset-link:{source}"
    _admit_auth_attempt(directory, rate_key, source, now,
                        action="password reset link")
    if body.password != body.password_again:
        raise HTTPException(
            status_code=400,
            detail="The two passwords do not match. Nothing was changed.")
    try:
        credential = enrol(body.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        result = directory.reset_password(body.token, credential, now)
    except AccountBusy as exc:
        raise HTTPException(
            status_code=503,
            detail="Account access is changing. Try again in a moment.") from exc
    if not result.success:
        directory.note_failure(rate_key, source, now)
        raise HTTPException(status_code=400, detail=_RESET_REFUSED)
    return {"reset": True, "sessions_ended": result.sessions_ended}


@app.post("/api/login", dependencies=[Depends(login_origin)])
@implements("A1")
def login(body: Credentials, request: Request, response: Response,
          nm_device: str | None = Cookie(default=None),
          user_agent: str | None = Header(default=None)) -> dict:
    """Authenticate, and issue a session bound to this device.

    THE DEVICE COOKIE IS MINTED HERE when the browser has none. That is what
    makes A1's first NEVER enforceable: a session cannot be presented from a
    machine that never authenticated, because the device half of the binding
    was never set there.
    """
    # ---- THE RATE LIMIT, BEFORE ANYTHING EXPENSIVE (BK-20/BK-18) ----
    #
    # The product had none, and said so in a message the ADVOCATE reads:
    # *this is the only thing standing between one advocate's client file
    # and another's, and the product has no rate limit yet.* Naming which
    # of three things failed at sign-in made that gap worth more, so the
    # two land together.
    #
    # THE SOURCE IS THE CLIENT ADDRESS, not the device cookie. A cookie is
    # attacker-controlled -- dropping it makes every attempt a new device
    # and leaves the per-source counter counting nothing. An address is
    # shared by a chambers, which is why PER_SOURCE is twenty and not five.
    now = utcnow()
    source = (request.client.host if request.client else "unknown-source")
    _admit_auth_attempt(application().directory, body.advocate_id, source, now,
                        action="sign-in")

    import secrets

    device_id = nm_device or secrets.token_urlsafe(16)
    device = _device(device_id, user_agent)
    try:
        opened = application().directory.authenticate_and_open_session(
            body.advocate_id, body.password, device, now,
            client_label=_client_label(user_agent), source=source)
    except AccountBusy as exc:
        raise HTTPException(
            status_code=503,
            detail="Account access is changing. Try sign-in again in a moment.") from exc
    except OSError as exc:
        raise HTTPException(503, 'Sign-in could not be saved. Try again later.') from exc
    if opened is None:
        # 401 AND NOTHING ELSE. Not 404 for an unknown advocate and 401 for a
        # wrong password -- the status code is a message too.
        # THE FAILURE IS COUNTED (BK-20). Recorded after the attempt so a
        # successful sign-in never adds to the count, and before the
        # response so the next attempt sees it.
        application().directory.note_failure(body.advocate_id, source, now)
        raise HTTPException(
            status_code=401,
            detail=_REFUSED_DEFAULT)
    identity, token = opened

    # `secure` FROM THE CONNECTION, NOT FROM A FLAG (BK-18).
    #
    # The flags below reasoned carefully about `httponly` and `samesite`
    # and did not mention `secure` at all, which reads as overlooked
    # rather than decided -- so a session token for a product holding
    # privileged material travelled in clear over http or a downgrade.
    #
    # THE FIRST FIX DEFAULTED TO BROKEN: `secure=True` with an env-var
    # opt-out. A secure cookie on a plain connection is DROPPED by the
    # browser and never returned, so six served-path tests went 401 and
    # local development would have too. A default that needs a flag to
    # work is one somebody sets permanently, in the deployment where it
    # matters.
    #
    # `X-Forwarded-Proto` IS TRUSTED, AND ONLY UPWARDS. Forging it can
    # only make this MORE restrictive -- a secure cookie on a plain
    # connection is a broken login, not a leak -- and nothing here can be
    # talked OUT of securing a genuinely https request.
    forwarded = (request.headers.get("x-forwarded-proto") or "").split(",")[0]
    secure = request.url.scheme == "https" or forwarded.strip() == "https"
    for name, value in (("nm_session", token), ("nm_device", device_id)):
        # httponly: script cannot read it, so an XSS bug is not a stolen
        # session. samesite=lax: a cross-site POST cannot ride the cookie.
        # secure: it does not travel over an unencrypted hop at all.
        response.set_cookie(name, value, httponly=True, samesite="lax",
                            secure=secure,
                            # Device identity survives the draft lifetime; it
                            # grants no access without a separately live session.
                            max_age=60 * 60 * (24 * 30 if name == "nm_device" else 12),
                            path="/")
    # THE CSRF HALF, AND IT IS THE ONE COOKIE THAT MUST BE READABLE.
    #
    # `samesite=lax` already blocks a cross-site POST from carrying the session
    # cookie in a current browser, and it was the only thing standing between a
    # signed-in advocate and a cross-site request until now. It is one control,
    # it is the browser's rather than ours, and it does not cover a same-site
    # attacker or a client that predates it. `strict` here because this value
    # has no top-level-navigation use at all.
    response.set_cookie("nm_csrf", csrf_token(token), httponly=False,
                        samesite="strict", secure=secure,
                        max_age=60 * 60 * 12, path="/")
    # THE IDLE LIMIT TRAVELS WITH THE SESSION, so the page counts down the
    # server's number and does not keep a second copy of it (F-A-12).
    return {"advocate": identity.as_dict(), "workspace": _workspace(identity),
            "professional_approval": _professional_status(
                application().directory, identity, now),
            "session_idle_minutes": SESSION_IDLE_MINUTES,
            'access_window': _access_window(application().directory.session(
                token, _device(device_id, request.headers.get('user-agent')), now), now)}


@app.post("/api/logout", dependencies=[CsrfProtected])
def logout(response: Response,
           nm_session: str | None = Cookie(default=None)) -> dict:
    """Ends the session server-side, THEN clears the cookie, and SAYS WHICH.

    Clearing the cookie alone would leave a live session behind a token the
    browser merely forgot -- which is not a sign-out, it is a tidier screen.

    AND THE ANSWER USED TO BE `{"signed_out": true}` UNCONDITIONALLY, which
    is the same defect one layer up: `close_session` returned `None` whether
    it had ended a live session, found one already closed, or found nothing
    at all. The browser believed it, and BK-40's measured counterexample is
    an advocate being shown the sign-in screen after a logout the server
    never received.

    `outcome` carries which of the three it was. `signed_out` stays the
    caller's question -- can this token still authenticate -- and the answer
    is no in every branch, because the cookie is cleared and an `unknown`
    token was never usable. What `unknown` does NOT mean is that a session
    was ended, and a caller that needs that distinction now has it.
    """
    from nm.leave.sign_out import end_session

    outcome = end_session(application().directory, nm_session)
    response.delete_cookie("nm_session", path="/")
    # THE READABLE HALF GOES TOO (plan AN.22). `nm_csrf` is the one sign-in cookie a page can read, and the
    # website's pages read it to know, before any answer, that someone may be signed in. Left behind for the
    # rest of its twelve hours it would say so about a visitor who has signed out. Without the session it
    # opens nothing, so clearing it takes nothing away.
    response.delete_cookie("nm_csrf", path="/")
    return {"signed_out": True, "outcome": outcome}


@app.get("/api/sessions")
def sessions(advocate_id: Advocate,
             nm_session: str | None = Cookie(default=None)) -> dict:
    """WHERE THIS ADVOCATE IS SIGNED IN. BK-31.

    NO TOKENS AND NO FINGERPRINTS ON THE WIRE. The fingerprint is what the
    server matches a cookie against; handing it to a browser would put the
    one value that identifies a session into a place this product does not
    control. What the advocate needs is when it started, when it expires,
    which device it is, and whether it is this one.
    """
    from nm.arrive.advocate_contracts import token_fingerprint as _fp
    from nm.arrive.directory_port import SessionsUnavailable

    directory = application().directory
    if not hasattr(directory, "sessions_for"):
        # NOT AN EMPTY LIST. A directory that cannot answer is not a
        # directory with no sessions, and the difference is the whole point
        # of the route.
        raise HTTPException(
            status_code=501,
            detail="this deployment's directory cannot list sessions")

    mine = _fp(nm_session or "")
    rows = []
    now = utcnow()
    try:
        listed = directory.sessions_for(advocate_id)
    except (OSError, SessionsUnavailable) as exc:
        raise HTTPException(503, 'Your complete session list could not be read. '
                            'Try again; no sessions were changed.') from exc
    for session in listed:
        rows.append({
            'reference': session.reference,
            'client_label': session.client_label or 'Client details not recorded',
            'source': session.source or 'Not recorded',
            "device": session.device[:12],
            "issued_at": session.issued_at.isoformat(),
            "expires_at": session.expires_at.isoformat(),
            "ended_because": session.why_not(now),
            "live": session.live_at(now),
            'last_active_at': (session.last_active_at or session.issued_at).isoformat(),
            "this_one": session.token_fingerprint == mine,
        })
    return {"sessions": rows, "count": len(rows)}


@app.post("/api/sessions/revoke", dependencies=[CsrfProtected])
def revoke_sessions(advocate_id: Advocate,
                    nm_session: str | None = Cookie(default=None)) -> dict:
    """Sign out everywhere else. BK-31.

    THE ONE THIS REQUEST CAME FROM SURVIVES. An advocate securing a device
    they no longer control should not have to sign in again on the one they
    are holding -- and a control that logs you out to protect you is a
    control nobody uses twice.

    THE COUNT IS RETURNED because "signed out everywhere" is unverifiable
    otherwise, and the case this exists for is the case where it matters.
    """
    directory = application().directory
    if not hasattr(directory, "close_all_sessions"):
        raise HTTPException(
            status_code=501,
            detail="this deployment's directory cannot revoke sessions")
    from nm.arrive.directory_port import SessionsUnavailable
    try:
        ended = directory.close_all_sessions(
            advocate_id, "revoked by the advocate", except_token=nm_session or "")
    except (OSError, SessionsUnavailable) as exc:
        raise HTTPException(503, 'Revocation could not be confirmed. '
                            'Some sessions may still be signed in; retry is safe.') from exc
    return {"ended": ended}


class SelectedSession(BaseModel):
    model_config = ConfigDict(extra='forbid')
    reference: str = Field(pattern=r'^[0-9a-f]{64}$')


@app.post('/api/sessions/revoke-one', dependencies=[CsrfProtected])
def revoke_selected_session(body: SelectedSession, advocate_id: Advocate,
                            nm_session: str | None = Cookie(default=None)) -> dict:
    from nm.arrive.directory_port import SessionsUnavailable
    try:
        outcome = application().directory.close_selected_session(
            advocate_id, body.reference, 'revoked by the advocate',
            except_token=nm_session or '')
    except (OSError, SessionsUnavailable) as exc:
        raise HTTPException(503, 'Session closure could not be confirmed. '
                            'It may still be signed in; retry is safe.') from exc
    if outcome == 'unknown':
        raise HTTPException(404, 'That session is not available.')
    if outcome == 'current':
        raise HTTPException(409, 'Use Sign out to end your current session.')
    return {'outcome': outcome}


@app.get("/api/session")
def whoami(advocate_id: Advocate, request: Request) -> dict:
    """Who is signed in. 401 through the same dependency as everything else."""
    identity = application().directory.identity(advocate_id)
    if identity is None:
        # A LIVE SESSION FOR AN ADVOCATE WHO IS NOT THERE. The record was
        # deleted or will not open; either way this session must stop working
        # now rather than at expiry.
        raise HTTPException(status_code=401, detail="not signed in")
    directory = application().directory
    return {"advocate": identity.as_dict(), "workspace": _workspace(identity),
            "professional_approval": _professional_status(directory, identity, utcnow()),
            "session_idle_minutes": SESSION_IDLE_MINUTES,
            'access_window': _access_window(request.state.account_session, utcnow())}


def _access_window(session, now) -> dict:
    if session is None:
        raise HTTPException(401, 'not signed in')
    until = min(session.idle_expires_at, session.expires_at)
    return {'confirmed_at': now.isoformat(), 'valid_until': until.isoformat(),
            'remaining_seconds': max(0, (until - now).total_seconds()),
            'absolute_expires_at': session.expires_at.isoformat()}


@app.post('/api/session/activity', dependencies=[CsrfProtected])
def session_activity(advocate_id: Advocate, request: Request,
                     nm_session: str | None = Cookie(default=None),
                     nm_device: str | None = Cookie(default=None)) -> dict:
    now = utcnow()
    session = application().directory.touch_session(
        nm_session or '', _device(nm_device, request.headers.get('user-agent')), now)
    return {'access_window': _access_window(session, now)}


@app.get("/api/drafts/key")
def draft_key(advocate_id: Advocate, response: Response,
              nm_device: str | None = Cookie(default=None)) -> dict:
    """Unlock only this authenticated account's protected same-device drafts."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return application().directory.device_draft_key(advocate_id, nm_device or "")
    except (OSError, ValueError, AccountBusy) as exc:
        raise HTTPException(503, "Draft protection could not be opened. "
                            "Unsent changes may not survive closing this page.") from exc


def _session_current(request, advocate_id):
    directory = application().directory
    session = directory.session(request.cookies.get('nm_session', ''),
        _device(request.cookies.get('nm_device'), request.headers.get('user-agent')), utcnow())
    return bool(session and session.advocate_id == advocate_id
                and directory.identity(advocate_id) is not None)

#: How often the server counts the advocate active while NM works on their message (plan AN.41, D65), in seconds: well inside
#: the thirty idle minutes.
_ACTIVE_EVERY = 60


@contextmanager
def _active_while_working(request):
    """Plan AN.41 (D65; owner, 4 Nov 2026: idle is "where user didn't do anything and NM is also not doing thing"): from Send
    until the answer is saved or stops, the advocate counts as active on the server as on the page, so the idle sign-out's thirty
    minutes start once NM has finished. The twelve-hour limit of a sign-in is unchanged: a session past it is not touched."""
    token = request.cookies.get('nm_session', '')
    device = _device(request.cookies.get('nm_device'), request.headers.get('user-agent'))
    done = threading.Event()

    def keep():
        while not done.wait(_ACTIVE_EVERY):
            try:
                application().directory.touch_session(token, device, utcnow())
            except (AccountBusy, AuthenticationUnavailable, OSError, ValueError) as exc:
                logging.getLogger('nm.session').warning('A session could not be kept active while NM worked (%s).',
                                                        type(exc).__name__)
    keeper = threading.Thread(target=keep, name='turn-active', daemon=True)
    keeper.start()
    try:
        yield
    finally:
        done.set()


def _converted(run, req, *, signed_in, active):
    """One step run, its answer released or its refusal said in code's own words, as a turn's request has always said them.
    signed_in: whether the advocate's sign-in still holds; active: what counts the advocate active while the step works (D65)."""
    try:
        with active():
            output = run()
    except ConversationRefused as exc:
        raise HTTPException(exc.status, _conversation_error(exc, req)) from exc
    except document_rules.DocumentRefused as exc:
        raise HTTPException(422, {'why': str(exc), 'code': 'document_refused', 'committed': 'not_committed',
                                  'turn_id': req.turn_id, 'chat_id': req.chat_id, 'retryable': False}) from exc
    except ModelPermissionRefused as exc:
        if not signed_in():
            raise HTTPException(401, {'why': 'Sign in again before continuing.', 'code': 'signed_out',
                                      'committed': 'not_committed', 'turn_id': req.turn_id, 'chat_id': _stop_chat(exc, req),
                                      'retryable': True, **({'kept': True} if getattr(exc, 'kept', False) else {})}) from exc
        # No receipt lookup is implied by permission refusal: an earlier attempt
        # with this request identity may already be saved.
        raise HTTPException(403, {'why': str(exc), 'code': 'model_permission_required',
            'committed': 'unconfirmed', 'turn_id': req.turn_id, 'chat_id': _stop_chat(exc, req),
            'retryable': False, **({'kept': True} if getattr(exc, 'kept', False) else {})}) from exc
    if not signed_in():
        raise HTTPException(401, 'not signed in')
    return _release(output)


def _next_binding(choice, at):
    """The dated stop a relative go-ahead answers, for both the request and its recovered delivery."""
    if choice != 'next':
        return {}
    try:
        dated = isinstance(at, str) and 0 < len(at) <= 64 and datetime.fromisoformat(at).utcoffset() is not None
    except ValueError:
        dated = False
    if not dated:
        raise ConversationRefused('Open the current waiting choices before using Next.', status=422, code='stop_required')
    return {'stop_at': at}


def _run_of(app, advocate_id, spec, signed_in):
    """The run a step names (plan AN.48, 48f4): {"route": send | continue | go | answers | message, "given": what its request
    gave} - the same call in the web server's own process or in the step worker's."""
    route, given = spec['route'], spec['given']
    if route == 'send':
        return lambda: app.run_turn(advocate_id=advocate_id, message=given['message'], turn_id=given['turn_id'],
                                    chat_id=given['chat_id'], matter_id=given['matter_id'],
                                    expected_version=given['expected_version'], document_refs=given['document_refs'],
                                    model_choice=given['model'], effort=given['effort'], steps=given['steps'],
                                    session_current=signed_in)
    if route == 'continue':
        return lambda: app.continue_turn(advocate_id=advocate_id, chat_id=given['chat_id'], turn_id=given['turn_id'],
                                         session_current=signed_in)
    if route == 'go':
        return lambda: app.go_turn(advocate_id=advocate_id, chat_id=given['chat_id'], turn_id=given['turn_id'],
                                   choice=given['choice'], disputes=given['disputes'], session_current=signed_in,
                                   **_next_binding(given['choice'], given.get('stop_at')))
    if route == 'answers':
        return lambda: app.answer_turn(advocate_id=advocate_id, chat_id=given['chat_id'], turn_id=given['turn_id'],
                                       answers=given['answers'], session_current=signed_in)
    if route == 'message':
        return lambda: app.message_turn(advocate_id=advocate_id, chat_id=given['chat_id'], turn_id=given['turn_id'],
                                        message=given['message'], document_refs=tuple(given['document_refs']),
                                        session_current=signed_in)
    raise ValueError(f'not a step: {route}')


def _answered(spec, req, request, advocate_id, background, *, held=False):
    """One run of a turn - sent, or continued (plan AN.41) - and its answer released, or refused in code's own words; while it
    runs the advocate counts as active (D65). What NM finished and kept, where it stopped part-way, is said (kept).
    Plan AN.48 (48f1, D167): the run is a step worked on the server's own step threads. The request waits for it a short while and
    answers exactly as before where it is done by then; otherwise it answers that the step is working (202), the step goes on, and
    what it answers - this same answer or refusal - is read from /api/turn/outcome. 48f2: a step stopped while it waits for a free
    place is refused as such - held: the turn is already kept with its conversation (every route but a message sent). 48f3: the
    step's content-free record - route, conversation, a go-ahead's choice and disputes, the sign-in's fingerprint - for the next
    start, should the server stop first. 48f4: spec names the run (_run_of); a web server hands it to the step worker."""
    app = application()
    # Plan AN.53 (D241, 53h3a): a message to a conversation its advocate deleted, from a page left open, is refused here - before
    # NM does any work - since nothing may be saved to it until it is put back.
    if req.chat_id and any(said['matter_id'] == chat_matter_id(advocate_id, req.chat_id)
                           for said in app.store.deleted_for(advocate_id)):
        raise HTTPException(410, {'code': 'conversation_deleted',
                                  'why': 'This conversation was deleted. Put it back to go on with it.'})
    token = request.cookies.get('nm_session', '')
    given = spec['given']
    record = {'route': spec['route'], 'chat_id': req.chat_id, 'choice': given.get('choice'),
              'disputes': list(given['disputes']) if given.get('disputes') else None,
              'session': token_fingerprint(token) if token else None}
    if 'stop_at' in given:
        record['stop_at'] = given['stop_at']
    if app.steps_mode == 'web':
        return _handed(app, spec, req, advocate_id, held, record)
    run = _run_of(app, advocate_id, spec, lambda: _session_current(request, advocate_id))

    def step():
        return _converted(run, req, signed_in=lambda: _session_current(request, advocate_id),
                          active=lambda: _active_while_working(request))

    jobs = app.step_jobs
    future = jobs.start(advocate_id, req.turn_id, step, cancelled=lambda: _stopped_before_start(req, held), record=record)
    done, released = jobs.answered(future)
    if not done:
        future.add_done_callback(lambda finished: _after_step(finished, advocate_id))
        return JSONResponse(status_code=202, content=_working(advocate_id, req.turn_id, req.chat_id),
                            headers={'Cache-Control': 'no-store'})
    if released.chat_id:  # once the answer has gone, the history's line of this conversation is made ready (O29)
        background.add_task(_prepare_chat_line, advocate_id, released.chat_id)
    return released


_steps_log = logging.getLogger('nm.steps')


def _handed(app, spec, req, advocate_id, held, record):
    """A web server's step (plan AN.48, 48f4): handed to the step worker and waited for as 48f1 waits - its answer or refusal as
    its request's own, or 'working' while it goes on. A turn already at work is followed, not handed again."""
    if app.turn_running(advocate_id, req.turn_id):
        return JSONResponse(status_code=202, content=_working(advocate_id, req.turn_id, req.chat_id), headers={'Cache-Control': 'no-store'})
    app.turn_progress.taken(advocate_id, req.turn_id)
    handed = app.step_jobs.ask(advocate_id, req.turn_id, {'spec': spec, 'req': {'turn_id': req.turn_id, 'chat_id': req.chat_id},
                                                         'held': held, 'record': record})
    answered = app.step_jobs.wait_for(handed)
    if answered is None:
        return JSONResponse(status_code=202, content=_working(advocate_id, req.turn_id, req.chat_id), headers={'Cache-Control': 'no-store'})
    return _raised(answered)


def _raised(answered):
    """What a step the worker worked answered, as its request says it (48f4): the answer, or the refusal raised."""
    if answered.get('status') == 200:
        return _Released.model_validate(answered['body'])
    raise HTTPException(answered['status'], answered.get('detail'))


def _outcome_of(future):
    """What a step answered, for the web server (48f4): {"status": 200, "body"} or a refusal's {"status", "detail"}; an error nobody
    expected is the server error a request would have had."""
    try:
        released = future.result()
    except HTTPException as exc:
        return {'status': exc.status_code, 'detail': exc.detail}
    except BaseException:  # noqa: BLE001 - _after_step names it in the worker's log
        return {'status': 500, 'detail': 'The server could not complete this request.'}
    return {'status': 200, 'body': released.model_dump(mode='json')}


def work_handed_step(app, number, advocate_id, turn_id, asked):
    """The step worker's part of a step the web server handed it (48f4): worked as the web server's own process would have worked
    it - on the step threads, within the limits, with its record - under the sign-in it was asked under, by its fingerprint; what
    it answered told back."""
    from types import SimpleNamespace
    req, record = SimpleNamespace(**asked['req']), asked['record']
    fingerprint = record.get('session')

    def signed_in():
        return bool(fingerprint) and _still_signed_in(advocate_id, fingerprint, app)
    run = _run_of(app, advocate_id, asked['spec'], signed_in)
    future = app.step_jobs.start(
        advocate_id, turn_id,
        lambda: _converted(run, req, signed_in=signed_in, active=lambda: _kept_working(advocate_id, fingerprint, app)),
        cancelled=lambda: _stopped_before_start(req, asked['held']), record=record)

    def told(done):
        try:
            app.step_share.answer(number, _outcome_of(done))
        except Exception as exc:  # noqa: BLE001 - the web server then reads the conversation, as after a restart (D73)
            _steps_log.warning('What a step answered could not be told to the web server (%s).', type(exc).__name__)
        _after_step(done, advocate_id)
    future.add_done_callback(told)


def _stopped_before_start(req, held):
    """A step its advocate stopped while it waited for a free place (plan AN.48, 48f2): nothing of it ran and nothing was charged.
    A message sent was not saved; a turn already kept stays as it was, its red message or stop card read from the conversation."""
    return HTTPException(409, {'why': 'You stopped this before NM began on it: nothing of it ran and nothing was charged.'
                               + ('' if held else ' Sending it again is safe.'), 'code': 'stopped_before_start',
                               'committed': 'not_committed', 'turn_id': req.turn_id, 'chat_id': req.chat_id,
                               'retryable': True, **({'kept': True} if held else {})})


def _working(advocate_id, turn_id, chat_id):
    """What a request answers while its step goes on (plan AN.48, 48f1): that it is working, for which turn and conversation."""
    return {'working': True, 'turn_id': turn_id,
            'chat_id': chat_id or application().turn_progress.read(advocate_id, turn_id).get('chat_id')}


def _after_step(future, advocate_id):
    """A step that went on after its request answered, once it is done (plan AN.48, 48f1): the history's line of its conversation
    made ready (O29), as its request would have had it; an error nobody expected logged, as the server logs one a request raises.
    Its refusal, in code's words, is read from /api/turn/outcome."""
    try:
        released = future.result()
    except HTTPException:
        return
    except BaseException as exc:  # noqa: BLE001 - ahead of the page's reading it, the server's log names it
        _steps_log.error('A step ended in an error the server did not expect (%s).', type(exc).__name__, exc_info=exc)
        return
    if released.chat_id:
        try:
            _prepare_chat_line(advocate_id, released.chat_id)
        except Exception as exc:  # noqa: BLE001 - the line is made when the history is next opened
            _history_log.warning('A conversation line could not be prepared after its step (%s).', type(exc).__name__)


def _still_signed_in(advocate_id, fingerprint, app=None):
    """Whether the sign-in a step taken up again was asked under still holds (plan AN.48, 48f3): by its fingerprint, as every call
    of the step asks, exactly as a request's own sign-in is asked. app: the application whose directory asks (48f4's worker)."""
    try:
        return (app or application()).directory.working_session(advocate_id, fingerprint, utcnow()) is not None
    except (AccountBusy, AuthenticationUnavailable, OSError, ValueError):
        return False


@contextmanager
def _kept_working(advocate_id, fingerprint, app=None):
    """While a step taken up again works, NM working counts as the advocate's activity (D65), as it does for a step their own
    request began - by the sign-in's fingerprint, every _ACTIVE_EVERY seconds."""
    done = threading.Event()
    directory = (app or application()).directory

    def keep():
        while fingerprint and not done.wait(_ACTIVE_EVERY):
            try:
                directory.keep_working_session(advocate_id, fingerprint, utcnow())
            except (AccountBusy, AuthenticationUnavailable, OSError, ValueError) as exc:
                logging.getLogger('nm.session').warning('A session could not be kept active while NM worked (%s).',
                                                        type(exc).__name__)
    threading.Thread(target=keep, name='turn-active', daemon=True).start()
    try:
        yield
    finally:
        done.set()


def continue_interrupted_steps(app=None):
    """At the server's start (plan AN.48, 48f3; D167, D73): each step an earlier run of the server took and did not end is taken up
    again by the server itself, where that can be done from what was kept, without waiting for the advocate's page. A step that had
    begun, whose turn its conversation holds as stopped by the restart, is continued as Continue continues it (D70) - the rule the
    page's own continuing by itself follows; a go-ahead that had not begun is given again, as given. A message, answers or a message
    while a matter waited, not yet begun, were never kept here, and are said as they always were. Only while the advocate's sign-in
    still holds, by its fingerprint; otherwise the turn waits for them with its red message, and continues once they are back (D73).
    A record is let go only once its step is taken up, or can never be: a step taken up keeps a record of its own. Returns how many
    were taken up. Called once the earlier run's claims are released (composition.turns_of_an_earlier_run_released). app: the
    application that works the steps (48f4: the worker's).

    KEPT WHERE THE SIGN-IN HAS LAPSED (plan AN.52, 52c4, D209; the review's F-12). Each record was let go first and its sign-in
    checked after, so a go-ahead given before the restart by an advocate whose sign-in lapsed meanwhile was lost - and every step
    was, when the sign-ins could not be read at that start. Now a step that could be taken up - a go-ahead, or one that had begun -
    is let go only after its sign-in is checked, and is kept where it has lapsed or could not be checked: the next start checks it
    again. A message that never began kept no words and could never be taken up; it is let go, as is a record with no sign-in."""
    from types import SimpleNamespace
    app = app or application()
    taken = kept = 0
    for left in app.step_records.left():
        advocate_id, turn_id, fingerprint = left['advocate_id'], left['turn_id'], left['session']
        if not fingerprint or not (left['begun'] or left['route'] in ('continue', 'go')):
            app.step_records.ended(advocate_id, turn_id)
            continue
        if not _still_signed_in(advocate_id, fingerprint, app):
            kept += 1
            continue
        app.step_records.ended(advocate_id, turn_id)
        chat_id = left['chat_id'] or stored_chat(advocate_id, None, turn_id)
        signed_in = (lambda a=advocate_id, f=fingerprint: _still_signed_in(a, f, app))
        if left['begun'] or left['route'] == 'continue':
            stopped = _saved_state(advocate_id, chat_id, turn_id)
            if stopped.get('state') != 'stopped' or not (stopped.get('stopped') or {}).get('by_itself'):
                continue
            run = (lambda a=advocate_id, c=chat_id, t=turn_id, s=signed_in:
                   app.continue_turn(advocate_id=a, chat_id=c, turn_id=t, session_current=s))
            record = {'route': 'continue', 'chat_id': chat_id, 'session': fingerprint}
        elif left['route'] == 'go':
            record = {'route': 'go', 'chat_id': chat_id, 'choice': left['choice'], 'disputes': left['disputes'],
                      'session': fingerprint}
            try:
                binding = _next_binding(left['choice'], left.get('stop_at'))
            except ConversationRefused:
                # Older unbound Next records cannot authorise whichever step now happens to be next.
                continue
            record.update(binding)
            given = {'chat_id': chat_id, 'turn_id': turn_id, 'choice': left['choice'], 'disputes': left['disputes'], **binding}
            run = _run_of(app, advocate_id, {'route': 'go', 'given': given}, signed_in)
        else:
            continue
        req = SimpleNamespace(turn_id=turn_id, chat_id=chat_id)
        # Said at once, so that the advocate's page, back, finds the turn worked on and follows it instead of pressing Continue.
        app.turn_progress.report(advocate_id, turn_id, 'continuing')
        future = app.step_jobs.start(
            advocate_id, turn_id,
            lambda run=run, req=req, s=signed_in, a=advocate_id, f=fingerprint: _converted(
                run, req, signed_in=s, active=lambda: _kept_working(a, f, app)),
            cancelled=lambda req=req: _stopped_before_start(req, True), record=record)
        future.add_done_callback(lambda finished, a=advocate_id: _after_step(finished, a))
        taken += 1
    if kept:
        _steps_log.warning('%d step(s) an earlier run left are kept: the sign-in each was asked under has lapsed or could not be '
                           'checked. Each is checked again at the next start.', kept)
    return taken


@app.post('/api/turn', dependencies=[CsrfProtected])
def turn(req: TurnRequest, advocate_id: Advocate, request: Request, background: BackgroundTasks) -> _Released:
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    legacy = (req.thread_id, req.today, req.work_product, req.parties,
              req.release, req.capacity, req.keep_in_matter)
    if any(value not in (None, '', {}, False) for value in legacy) or req.jurisdiction != FORUM:
        raise HTTPException(422, {'why': 'These action settings are not available in this conversation. '
            'Describe the requested work in your message instead.', 'code': 'unsupported_action_settings',
            'committed': 'unconfirmed', 'turn_id': req.turn_id, 'chat_id': req.chat_id,
            'retryable': False})
    return _answered({'route': 'send', 'given': {
            'message': req.message, 'turn_id': req.turn_id, 'chat_id': req.chat_id,
            'matter_id': req.matter_id, 'expected_version': req.expected_version,
            'document_refs': req.document_refs, 'model': req.model, 'effort': req.effort, 'steps': req.steps}},
        req, request, advocate_id, background)


class TurnOf(BaseModel):
    """A turn of one of the advocate's own conversations (plan AN.41-AN.42)."""
    chat_id: str = Field(min_length=1, max_length=200)
    turn_id: str = Field(min_length=1, max_length=200)


@app.post('/api/turn/continue', dependencies=[CsrfProtected])
def continue_turn(req: TurnOf, advocate_id: Advocate, request: Request, background: BackgroundTasks) -> _Released:
    """Continue (plan AN.41, D70; and D73, pressed by the page itself after a restart): the answer that stopped picks up where it
    stopped - each step it finished kept where it still passes its check - and is saved once it is finished."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    return _answered({'route': 'continue', 'given': {'chat_id': req.chat_id, 'turn_id': req.turn_id}},
                     req, request, advocate_id, background, held=True)


class TurnGo(BaseModel):
    """The advocate's go-ahead at a stop of a matter worked step by step (plan AN.48, 48a3, 48b): the step, and for research or
    the analyses the disputes it is for (none: every dispute that step can now take); Search again (plan AN.52, D282) names the one
    dispute whose failed searches are made again (none: the answer written as a whole); Draft (plan AN.67, 23d2) names the one
    dispute whose draft the stop offers (none: the answer written as a whole). Next carries the time of the stop it answers."""
    model_config = ConfigDict(extra='forbid')
    chat_id: str = Field(min_length=1, max_length=200)
    turn_id: str = Field(min_length=1, max_length=200)
    choice: Literal['next', 'research', 'write', 'end_to_end', 'done', 'search_again', 'draft']
    disputes: list[Annotated[str, Field(min_length=1, max_length=200)]] | None = Field(default=None, min_length=1, max_length=50)
    at: str | None = Field(default=None, min_length=1, max_length=64)


@app.post('/api/turn/go', dependencies=[CsrfProtected])
def go_turn(req: TurnGo, advocate_id: Advocate, request: Request, background: BackgroundTasks) -> _Released:
    """Go ahead, End to end or Done at a stop (plan AN.48, 48a3, 48b; D134-D135, D144, D147, D163): the matter goes on from what it
    finished - research or the analyses for the disputes named, the next step, every remaining step, or the finish - and stops
    again, or is saved as one answer. Done before any analysis saves it as it stands."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    try:
        binding = _next_binding(req.choice, req.at)
    except ConversationRefused as exc:
        raise HTTPException(exc.status, _conversation_error(exc, req)) from exc
    return _answered({'route': 'go', 'given': {'chat_id': req.chat_id, 'turn_id': req.turn_id, 'choice': req.choice,
                                              'disputes': req.disputes, **binding}},
                     req, request, advocate_id, background, held=True)


class TurnGuide(BaseModel):
    """A go-ahead that settles a stop of guided intake (plan AN.62-AN.64; D310-D312): That is right, Propose the disputes or Confirm
    the disputes - bound to the stop answered (its 'at', as its card gave it) and, for a confirmation, to the disputes it showed."""
    model_config = ConfigDict(extra='forbid')
    chat_id: str = Field(min_length=1, max_length=200)
    turn_id: str = Field(min_length=1, max_length=200)
    choice: Literal['right', 'identify', 'confirm']
    at: str = Field(min_length=1, max_length=64)
    disputes: list[Annotated[str, Field(min_length=1, max_length=200)]] | None = Field(default=None, min_length=1, max_length=50)


@app.post('/api/turn/guide', dependencies=[CsrfProtected])
def guide_turn(req: TurnGuide, advocate_id: Advocate, request: Request, background: BackgroundTasks) -> _Released:
    """A guided stop settled (AN.62-AN.64). Propose runs on the existing dated Next job and its recovery boundary."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    if req.choice == 'identify':
        try:
            binding = _next_binding('next', req.at)
            state = _saved_state(advocate_id, req.chat_id, req.turn_id)
            card = (state.get('stopped') or {}).get('waiting') or {}
            if card.get('after') != stepwise.OFFER or card.get('at') != req.at:
                code = 'not_offered' if state.get('state') == 'stopped' else 'not_waiting'
                raise ConversationRefused('The matter is not waiting here for its disputes to be proposed.', code=code)
        except ConversationRefused as exc:
            raise HTTPException(exc.status, _conversation_error(exc, req)) from exc
        return _answered({'route': 'go', 'given': {'chat_id': req.chat_id, 'turn_id': req.turn_id, 'choice': 'next',
                                                  'disputes': req.disputes, **binding}},
                         req, request, advocate_id, background, held=True)
    served = application()
    signed_in = lambda: _session_current(request, advocate_id)  # noqa: E731
    return _converted(lambda: served.guide_turn(advocate_id=advocate_id, chat_id=req.chat_id, turn_id=req.turn_id,
                                                choice=req.choice, at=req.at, disputes=req.disputes, session_current=signed_in),
                      req, signed_in=signed_in, active=lambda: _active_while_working(request))


class TurnAnswers(BaseModel):
    """Answers to NM's questions given while a matter waits (plan AN.48, 48d): by question ID, {"chosen": [labels], "other": "own
    words"}."""
    model_config = ConfigDict(extra='forbid')
    chat_id: str = Field(min_length=1, max_length=200)
    turn_id: str = Field(min_length=1, max_length=200)
    answers: dict[str, dict] = Field(min_length=1, max_length=10)


@app.post('/api/turn/answers', dependencies=[CsrfProtected])
def answer_turn(req: TurnAnswers, advocate_id: Advocate, request: Request, background: BackgroundTasks) -> _Released:
    """Answers given at a stop (plan AN.48, 48d; D142, D154): kept with NM's questions; a step that stopped for them resumes by
    itself once every question is answered."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    return _answered({'route': 'answers', 'given': {'chat_id': req.chat_id, 'turn_id': req.turn_id, 'answers': req.answers}},
                     req, request, advocate_id, background, held=True)


class TurnMessage(BaseModel):
    """A message sent while a matter waits for the advocate (plan AN.48, 48c)."""
    model_config = ConfigDict(extra='forbid')
    chat_id: str = Field(min_length=1, max_length=200)
    turn_id: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=20000)
    document_refs: list[Annotated[str, Field(max_length=120)]] = Field(default_factory=list, max_length=TURN_DOCUMENT_LIMIT)

    @field_validator("message")
    @classmethod
    def preserve_original_message(cls, value: str) -> str:
        _not_blank(value)
        return value


@app.post('/api/turn/message', dependencies=[CsrfProtected])
def message_turn(req: TurnMessage, advocate_id: Advocate, request: Request, background: BackgroundTasks) -> _Released:
    """A message while a matter waits (plan AN.48, 48c; D146, D158): NM takes it as part of the matter in hand - a go-ahead, added
    information, a correction, a rethink - or as a new question that waits, or asks how it was meant; and says how it took it."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    return _answered({'route': 'message', 'given': {'chat_id': req.chat_id, 'turn_id': req.turn_id, 'message': req.message,
                                                   'document_refs': list(req.document_refs)}},
                     req, request, advocate_id, background, held=True)


@app.post('/api/turn/discard', dependencies=[CsrfProtected])
def discard_turn(req: TurnOf, advocate_id: Advocate, request: Request, background: BackgroundTasks) -> _Released:
    """Discard (plan AN.41, D71): the red message and its Continue and Discard go; the answer that stopped is saved as it stopped,
    the parts it finished below code's words on why."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    try:
        output = application().discard_turn(advocate_id=advocate_id, chat_id=req.chat_id, turn_id=req.turn_id,
                                            session_current=lambda: _session_current(request, advocate_id))
    except ConversationRefused as exc:
        raise HTTPException(exc.status, _conversation_error(exc, req)) from exc
    except _UNREADABLE as exc:
        raise HTTPException(503, 'This conversation could not be read reliably.') from exc
    if output is None:
        raise HTTPException(409, {'code': 'nothing_to_discard', 'why': 'There is no answer that stopped part-way here.',
                                  'turn_id': req.turn_id, 'chat_id': req.chat_id})
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    released = _release(output)
    background.add_task(_prepare_chat_line, advocate_id, req.chat_id)
    return released


class TurnStop(BaseModel):
    turn_id: str = Field(min_length=1, max_length=200)


@app.post('/api/turn/stop', dependencies=[CsrfProtected])
def stop_turn(req: TurnStop, advocate_id: Advocate, request: Request):
    """Stop (plan AN.42, D78): the answer stops after the step in progress; every piece finished is kept, and the red message
    with Continue and Discard follows when the turn has stopped."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    if not application().stop_turn(advocate_id, req.turn_id):
        raise HTTPException(409, {'code': 'not_working', 'why': 'NM is not working on this message now.'})
    return {'state': 'stopping'}


class TurnSteer(BaseModel):
    turn_id: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=20000)
    document_refs: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("message")
    @classmethod
    def preserve_original_message(cls, value: str) -> str:
        _not_blank(value)
        return value


@app.post('/api/turn/steer', dependencies=[CsrfProtected])
def steer_turn(req: TurnSteer, advocate_id: Advocate, request: Request):
    """Steer (plan AN.42, D79): the message goes into the answer being worked on, which stops after the step in progress and goes
    on with it - NM decides what it changes. Once the answer has finished it goes as the next message: the page sends it so."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    try:
        taken = application().steer_turn(advocate_id=advocate_id, turn_id=req.turn_id, text=req.message,
                                         document_refs=tuple(req.document_refs))
    except document_rules.DocumentRefused as exc:
        raise HTTPException(422, {'why': str(exc), 'code': 'document_refused'}) from exc
    if not taken:
        if application().step_jobs.waiting(advocate_id, req.turn_id):  # plan AN.48 (48f2): Steer reaches only a step at work
            raise HTTPException(409, {'code': 'not_begun', 'why': 'NM has not begun on this message yet, so yours goes as the '
                                      'next one.'})
        raise HTTPException(409, {'code': 'finished', 'why': 'NM had already finished this answer, so your message goes as the '
                                  'next one.'})
    return {'state': 'taken'}


class QueuedDocument(BaseModel):
    model_config = ConfigDict(extra='forbid')
    document_ref: str = Field(min_length=1, max_length=200)
    name: str = Field(max_length=300)


class QueuedMessage(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(min_length=1, max_length=20000)
    documents: list[QueuedDocument] = Field(default_factory=list, max_length=20)


class Queued(BaseModel):
    queued: list[QueuedMessage] = Field(default_factory=list, max_length=20)


@app.put('/api/chats/{chat_id}/queued', dependencies=[CsrfProtected])
def save_queued(chat_id: str, req: Queued, advocate_id: Advocate, request: Request):
    """What waits to be sent as the conversation's next message (plan AN.42, D77), kept with it so that a reload keeps it."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    try:
        application().save_queued(advocate_id=advocate_id, chat_id=chat_id,
                                  queued=[item.model_dump() for item in req.queued if item.text.strip()])
    except LookupError as exc:
        raise HTTPException(404, 'Conversation not available.') from exc
    except _UNREADABLE as exc:
        raise HTTPException(503, {'code': 'queue_not_saved', 'why': 'What waits could not be saved with the conversation.'}) from exc
    return {'state': 'saved'}


@app.get('/api/turn-progress')
def turn_progress(turn_id: str, advocate_id: Advocate, request: Request, chat_id: str | None = None):
    """What the advocate's own turn in progress is doing: stage names, counts and
    times only (owner decision, 14 Oct 2026). Unknown is never a failure claim. From plan
    AN.37, that it has a window of questions open, where it has: never what it asks.
    From plan AN.41 (D73): where this process does not know the turn - the server was restarted - the saved conversation says
    whether it was saved (finished) or stopped part-way (stopped, with whether NM continues it by itself). chat_id: the
    conversation, where the page knows it; a first message's is found from the turn."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    if not turn_id or len(turn_id) > 200 or chat_id is not None and not 0 < len(chat_id) <= 200:
        raise HTTPException(422, 'A turn identity is required.')
    return _progress_seen(advocate_id, turn_id, chat_id)


def _progress_seen(advocate_id, turn_id, chat_id):
    """What the advocate's own turn in progress is doing - what /api/turn-progress answers and /api/turn-events tells (48f5)."""
    seen = application().turn_progress.read(advocate_id, turn_id)
    if seen.get('state') == 'unknown':
        seen = {**seen, **_saved_state(advocate_id, chat_id or stored_chat(advocate_id, None, turn_id), turn_id)}
    window = application().questions.window(advocate_id, turn_id)
    if window is None:
        return seen
    view = window.view()
    # D87: how many questions the window asks, so that the page opens it again when code adds one while the turn works; the window
    # stays open for a later or changed answer (D44) after NM has stopped waiting.
    told = {**seen, 'asking': True, 'asked': len(view['questions'])}
    # While NM waits for the advocate's answer, that is what it is doing, whatever its research reports beside it meanwhile - and
    # only while it waits (plan AN.80, D350): once each question has an answer or its default stands, the turn's own stage.
    settled = {answer['id'] for answer in view['answers']}
    if all(question['id'] in settled for question in view['questions']):
        return told
    return {**told, 'stage': 'waiting_for_answer', 'label': TURN_STAGES['waiting_for_answer']}


#: Plan AN.48 (48f5, D167): how often the stream looks at the turn; how often it says the time so far (which also keeps a hosting
#: proxy from closing a quiet stream); how long a turn not yet known may stay unknown; how long one stream lasts before the page asks
#: again. In seconds.
_EVENTS_EVERY, _EVENTS_TICK, _EVENTS_UNKNOWN, _EVENTS_LAST = 0.5, 2.0, 60.0, 1800.0


@app.get('/api/turn-events')
async def turn_events(turn_id: str, advocate_id: Advocate, request: Request, chat_id: str | None = None):
    """What the advocate's own turn in progress is doing, told to the page as it changes (plan AN.48, 48f5; D167): the words
    /api/turn-progress gives, as server-sent events - each change at once, and the time so far every _EVENTS_TICK seconds. It ends
    once the turn has finished or stopped (its last word said), when the sign-in no longer holds, when a turn not yet known stays
    unknown, or after half an hour; the page then asks again. Where a network blocks the stream, the page asks /api/turn-progress
    every 2 seconds, as before."""
    if not await run_in_threadpool(_session_current, request, advocate_id):
        raise HTTPException(401, 'not signed in')
    if not turn_id or len(turn_id) > 200 or chat_id is not None and not 0 < len(chat_id) <= 200:
        raise HTTPException(422, 'A turn identity is required.')

    async def told():
        said, began = None, time.monotonic()
        sent = checked = began
        yield 'retry: 2000\n\n'
        while not await request.is_disconnected():
            seen = await run_in_threadpool(_progress_seen, advocate_id, turn_id, chat_id)
            now = time.monotonic()
            changed = {key: value for key, value in seen.items() if key not in ('elapsed_seconds', 'steps')}
            if changed != said or now - sent >= _EVENTS_TICK:
                said, sent = changed, now
                yield f'data: {json.dumps(seen)}\n\n'
                if seen.get('state') in ('finished', 'stopped'):
                    return
            if seen.get('state') == 'unknown' and now - began >= _EVENTS_UNKNOWN or now - began >= _EVENTS_LAST:
                return
            if now - checked >= 30:
                checked = now
                if not await run_in_threadpool(_session_current, request, advocate_id):
                    return
            await asyncio.sleep(_EVENTS_EVERY)
    return StreamingResponse(told(), media_type='text/event-stream',
                             headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})


@app.get('/api/turn/outcome')
def turn_outcome(turn_id: str, advocate_id: Advocate, request: Request) -> _Released:
    """What a step that went on after its request answered has answered (plan AN.48, 48f1; D167): its answer, or its refusal with
    the status and words its request would have had; while it works, that it is working (202). The advocate reads only their own.
    404 where this server holds no step of that turn - it was restarted: the conversation says where the turn stands (D73)."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    if not turn_id or len(turn_id) > 200:
        raise HTTPException(422, 'A turn identity is required.')
    if application().steps_mode == 'web':  # 48f4: the step worker's word on it, kept in the shared store
        handed = application().step_jobs.latest(advocate_id, turn_id)
        if handed is None:
            raise HTTPException(404, {'code': 'no_step', 'why': 'NM holds no step of this message now.'})
        answered = handed.answered()
        if answered is None:
            return JSONResponse(status_code=202, content=_working(advocate_id, turn_id, None), headers={'Cache-Control': 'no-store'})
        return _raised(answered)
    future = application().step_jobs.of(advocate_id, turn_id)
    if future is None:
        raise HTTPException(404, {'code': 'no_step', 'why': 'NM holds no step of this message now.'})
    if not future.done():
        return JSONResponse(status_code=202, content=_working(advocate_id, turn_id, None), headers={'Cache-Control': 'no-store'})
    return future.result()


def _saved_state(advocate_id, chat_id, turn_id):
    """Where a turn this process does not know stands in its saved conversation (D73): {} where it is not there."""
    try:
        matter = application().store.load_for(chat_matter_id(advocate_id, chat_id), advocate_id)
    except _UNREADABLE:
        return {}
    if matter is None:
        return {}
    if any(row.get('turn_id') == turn_id for row in matter.brain_chat):
        return {'state': 'finished', 'chat_id': chat_id}
    held = _held(matter)
    if held is None or held['turn_id'] != turn_id:
        return {}
    return {'state': 'stopped', 'chat_id': chat_id, 'stopped': _stopped_of(held, _asked(matter, held), matter)}


class QuestionAnswers(BaseModel):
    turn_id: str = Field(min_length=1, max_length=200)
    #: By question ID: {"chosen": [labels], "other": "own words"}.
    answers: dict[str, dict]


@app.get('/api/turn-question')
def turn_question(turn_id: str, advocate_id: Advocate, request: Request, response: Response):
    """What the advocate's own turn asks them now (plan AN.37, D37): its questions, the answers taken and whether the defaults
    stand. Only while its window is open; the advocate reads only their own."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    if not turn_id or len(turn_id) > 200:
        raise HTTPException(422, 'A turn identity is required.')
    window = application().questions.window(advocate_id, turn_id)
    if window is None:
        raise HTTPException(404, {'code': 'no_question', 'why': 'NM is not asking anything about this message now.'})
    response.headers['Cache-Control'] = 'no-store'
    return window.view()


@app.post('/api/turn-question', dependencies=[CsrfProtected])
def turn_question_answers(req: QuestionAnswers, advocate_id: Advocate, request: Request):
    """The advocate's answers to what their turn asks (plan AN.37, D37-D39, D44), checked against its choices. Once the turn
    has finished, the window is closed and the page sends them as the next message."""
    from nm.core_engine.questions import Refused

    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    try:
        state = application().questions.answer(advocate_id, req.turn_id, req.answers)
    except Refused as exc:
        raise HTTPException(422, {'code': 'answer_refused', 'why': str(exc)}) from exc
    if state == 'closed':
        raise HTTPException(409, {'code': 'window_closed',
                                  'why': 'NM has finished working on this message. Your answers can go as your next message.'})
    return {'state': state}


def _conversation_error(exc, req=None):
    """Owned service facts only; no rejected drafts or internal model feedback. A withheld
    answer's why may say what the independent check found (17 Oct 2026), in code's words
    or, for something missing, the check's own explanation; never the words withheld."""
    detail = {'why': exc.why, 'code': exc.code, 'committed': exc.committed,
              'retryable': exc.retryable}
    if getattr(exc, 'kept', False):
        # Plan AN.41 (D69): the answer stopped part-way and what NM finished is kept with the conversation.
        detail['kept'] = True
    if isinstance(getattr(exc, 'heard', None), dict):
        # Plan AN.48 (48c): how NM took a message sent while the matter waited, where no step ran.
        detail['heard'] = exc.heard
    if req is not None:
        detail.update(turn_id=req.turn_id, chat_id=_stop_chat(exc, req))
    return detail


def _stop_chat(exc, req):
    """The conversation a refusal concerns: the one its request named, or - where it kept what was finished, in a conversation
    the request could not name because it was new - the one it was kept in, so the page can read its stop card (found mending
    the browser journeys, 15 Nov 2026). A refusal that kept nothing names no conversation of its own."""
    return req.chat_id or (getattr(exc, 'chat_id', None) if getattr(exc, 'kept', False) else None)


#: The conversations this process has read and checked, each kept until its saved file changes
#: (P35, 21 Oct 2026): reopening a conversation, its board, its files and each source opened in
#: the reading pane read and checked the whole conversation again, seconds each for a long one.
#: What is kept is only read; a conversation with a turn still being worked on is never kept.
_READ: OrderedDict = OrderedDict()
_READ_KEPT = 8
#: Each saved file's line in the conversation history, kept until that file changes (P35).
_LISTED: dict = {}
_KEPT_LOCK = threading.Lock()
#: What a line kept on disk was derived under (O29): its shape, and the conversation contract whose receipt
#: checks it rests on. A line kept under anything else is derived again from its file.
#: history-line-2 (plan AN.43, D81): a line carries the conversation's title.
#: history-line-3 (plan AN.55, 55c2; D255): the title is the advocate's own name where they gave one, and the line says so.
#: history-line-4 (plan AN.55, 55d2; D256): a line carries the conversation's particulars, where it has any.
#: history-line-5 (plan AN.55, 55a; D254): a line carries what the history's search reads of its conversation.
#: history-line-6 (plan AN.55, 55e1; D257): a line carries the time limits its conversation's latest answer worked out.
_LINE_VERSION = f'history-line-6/{CONVERSATION_CONTRACT}'
#: The most a page of the history may ask for; the page asks for ten (O29, 26 Oct 2026).
_HISTORY_PAGE_MAX = 100
_history_log = logging.getLogger('nm.history')


def _read_chat(chat_id, advocate_id, request):
    """One account-derived lookup and the record's checks for both chat and sources (P46: what
    is saved is shown, never rebuilt). A turn that stopped after showing part of its answer is
    saved first, with what it showed (owner decision P27, 19 Oct 2026), unless it is still being
    worked on. A conversation read and checked before is read again only when its saved file
    has changed (P35)."""
    store, matter_id = application().store, chat_matter_id(advocate_id, chat_id)
    try:
        signature = store.signature(matter_id)
        with _KEPT_LOCK:
            kept = _READ.get(matter_id)
            if kept is not None and kept[0] != signature:
                kept = None
            if kept is not None:
                _READ.move_to_end(matter_id)
        if kept is not None:
            if not _session_current(request, advocate_id):
                raise HTTPException(401, 'not signed in')
            return kept[1], kept[2]
        matter = store.load_for(matter_id, advocate_id)
    except _UNREADABLE as exc:
        raise HTTPException(503, 'This conversation could not be read reliably.') from exc
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    if matter is None:
        raise HTTPException(404, 'Conversation not available.')
    try:
        # Plan AN.41 (D69-D71): an answer that stopped part-way is no longer saved by reading the conversation; it waits, with
        # what it finished, for Continue, Discard or the next message.
        rows = saved_rows(matter, advocate_id)
    except ConversationRefused as exc:
        raise HTTPException(exc.status, _conversation_error(exc)) from exc
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    # Kept only as read from a file that did not change while it was read and checked.
    if SHOWN not in matter.intake_answers and signature is not None and store.signature(matter_id) == signature:
        with _KEPT_LOCK:
            _READ[matter_id] = (signature, matter, rows)
            _READ.move_to_end(matter_id)
            while len(_READ) > _READ_KEPT:
                _READ.popitem(last=False)
    return matter, rows

def _derived_line(store, matter_id):
    """One saved file's line, derived by opening it: whose it is, and its conversation's first
    message and turn count after the receipt checks, or its title as a historical matter. None when
    there is no such file. Opening a conversation checks its record and shows its saved answers
    (P46); the history checks the receipts of what it lists. A file that cannot be read says so."""
    try:
        matter = store.load(matter_id)
        if matter is None:
            return None
        if matter.id != matter_id:
            raise ValueError("the saved matter identity conflicts with its storage name")
    except Exception as exc:  # noqa: BLE001 -- named, never swallowed: listed as unreadable
        # Said to its owner by the history where the store has its owner's record, and here to the operator in any case.
        _history_log.warning('A saved file could not be read for the history (%s).', type(exc).__name__)
        return {'v': _LINE_VERSION, 'owner': None}
    line = {'v': _LINE_VERSION, 'owner': matter.advocate_id}
    if HEADER in matter.intake_answers:
        try:
            rows = checked_rows(matter, matter.advocate_id, copied=False)
        except ConversationRefused:
            line['unavailable'] = True
        else:
            line['chat'] = {'chat_id': rows[0]['chat_id'], 'preview': rows[0]['message'],
                            'turn_count': len(rows)} if rows else _first_message(matter)
            if line['chat'] is not None:
                # Plan AN.43 (D81): the line is shown under its title; until there is one, the page shows the message's first words.
                line['chat']['title'] = _title_text(matter)
                # Plan AN.55 (55c2, D255): where that title is the advocate's own name for the conversation.
                if _named_by_advocate(matter):
                    line['chat']['named'] = True
                # Plan AN.55 (55d2, D256): its particulars, shown on the history row; none where they cannot be read reliably.
                try:
                    particulars = particulars_of(matter)
                except ValueError:
                    particulars = {}
                if particulars:
                    line['chat']['particulars'] = particulars
                # Plan AN.48 (D164): where the conversation waits for the advocate, and for what.
                waiting = stepwise.waiting_said(_held(matter))
                if waiting:
                    line['chat']['waiting'] = waiting
                # Plan AN.55 (55a, D254): what the history's search reads - never sent with the list.
                line['find'] = _searched(matter, rows, particulars)
                # Plan AN.55 (55e1, D257): the time limits its latest answer worked out, for the diary.
                worked = _worked_limits(rows)
                if worked is not None:
                    line['limits'] = worked
    else:
        # Old records remain history; reading never upgrades their contracts.
        line['matter'] = {'matter_id': matter.id, 'matter': matter.title, 'state': 'historical'}
    return line


def _plain(text):
    """Words as the history's search compares them (D254, D355(e)): one form of each character, without regard to case, the
    spaces evened."""
    return ' '.join(unicodedata.normalize('NFKC', text).casefold().split()) if isinstance(text, str) else ''


def _searched(matter, rows, particulars):
    """Plan AN.55 (55a; D254, D355(e)): what the history's search reads of a conversation, by where it is - its titles (the
    advocate's name for it and NM's own title, each where there is one), its particulars and the advocate's own messages (each
    saved message, and the one NM is working on or stopped on). Kept in the line, which is sealed under the conversation's own
    key like the conversation itself; never sent with the history's list. The words of answers and papers are not searched."""
    titles = []
    for read in (name_of, title_of):
        try:
            held = read(matter)
        except ValueError:
            continue
        titles.append(held['text'] if isinstance(held, dict) else held)
    messages = [row.get('message') for row in rows]
    held = _held(matter)
    if held is not None:
        messages.append(held.get('message'))
    return {'titles': '\n'.join(_plain(text) for text in titles if text),
            'particulars': '\n'.join(_plain(value) for value in particulars.values()),
            'messages': '\n'.join(_plain(text) for text in messages if isinstance(text, str) and text.strip())}


#: Where the search found the words, as the history's rows say it (D355(e)).
_FOUND_IN = {'titles': 'title', 'particulars': 'particulars', 'messages': 'your messages'}


def _found_in(find, words):
    """Where a conversation holds the words searched for, or None where it does not hold every one of them."""
    if not isinstance(find, dict):
        return None
    places = {place: find.get(place) if isinstance(find.get(place), str) else '' for place in _FOUND_IN}
    if not all(any(word in text for text in places.values()) for word in words):
        return None
    return [said for place, said in _FOUND_IN.items() if any(word in places[place] for word in words)]


def _title_text(matter):
    """The conversation's title as the history shows it (D81), or None where it has none yet or it cannot be read reliably. Plan
    AN.55 (55c2, D255): the advocate's own name for it where they gave one, in place of NM's title - here, so that the history,
    the conversation's heading and Recently deleted all show it."""
    try:
        title = shown_title(matter)
    except ValueError:
        return None
    return title['text'] if title else None


def _named_by_advocate(matter):
    """Whether the title shown is the advocate's own name for the conversation (D255)."""
    try:
        title = shown_title(matter)
    except ValueError:
        return False
    return bool(title) and title['by'] == 'advocate'


def _first_message(matter):
    """A conversation whose first message is being worked on, or stopped before it was answered (plan AN.41, D66): it is in the
    history from Send, under that message. None where there is none."""
    held = _held(matter)
    if held is None:
        return None
    # Its one message counts, though no answer to it is saved yet.
    return {'chat_id': matter.intake_answers[HEADER]['chat_id'], 'preview': held['message'], 'turn_count': 1}


def _keepable(line):
    """Only a line that was read, checked and shows something is kept on disk: one that names its
    owner and carries a conversation or a matter. A file that could not be read (no owner), a
    conversation whose receipts did not hold (neither) and one with no turns (no conversation) may
    each be so for a reason that is mended without the file changing, and a kept line would go on
    saying it was. A line read back from disk is held to the same shape."""
    return (isinstance(line, dict) and line.get('v') == _LINE_VERSION and isinstance(line.get('owner'), str)
            and (isinstance(line.get('matter'), dict) or isinstance(line.get('chat'), dict)))


def _listed(store, matter_id, signature):
    """One saved file's line in the conversation history, kept until the file changes (P35): in
    this process, and - for a line that was read and checked - on disk beside the file (O29), so a
    first call after a start, or after an answer was prepared for, opens no large file. A line is
    derived from its file only when none is kept for the file as it is now."""
    with _KEPT_LOCK:
        kept = _LISTED.get(matter_id)
    if kept is not None and kept[0] == signature:
        return kept[1]
    line = store.kept_line(matter_id, signature)
    derived = not _keepable(line)
    if derived:
        line = _derived_line(store, matter_id)
        if line is None:
            return None
    if store.signature(matter_id) == signature:
        with _KEPT_LOCK:
            _LISTED[matter_id] = (signature, line)
        if derived and _keepable(line):
            try:
                store.keep_line(matter_id, signature, line)
            except OSError as exc:
                # A line that could not be kept is derived again next time; the request goes on.
                _history_log.warning('A history line could not be kept (%s).', type(exc).__name__)
    return line


def _prepare_line(store, matter_id):
    """One file's line, ready before it is asked for. Only ever ahead-of-time work: whatever goes wrong
    here the history meets again, and says, when it derives the line itself."""
    try:
        signature = store.signature(matter_id)
        if signature is not None:
            _listed(store, matter_id, signature)
    except Exception as exc:  # noqa: BLE001 -- ahead-of-time work; named in the log, never in a response
        _history_log.warning('A history line could not be prepared ahead of time (%s).', type(exc).__name__)


def _prepare_chat_line(advocate_id, chat_id):
    """The line of the conversation an answer has just changed, prepared once the answer has gone, so
    the next opening of the history does not open the whole conversation for it (O29)."""
    _prepare_line(application().store, chat_matter_id(advocate_id, chat_id))


def prepare_history():
    """Every saved file's line, newest first, ready before the history is asked for (O29). Started in
    the background when the server starts; a line already kept is only read."""
    try:
        store = application().store
        saved = sorted(store.saved_files(), key=lambda entry: entry[2], reverse=True)
    except Exception as exc:  # noqa: BLE001 -- ahead-of-time work; named in the log
        _history_log.warning('The history could not be prepared ahead of time (%s).', type(exc).__name__)
        return
    for matter_id, _signature, _saved_at in saved:
        _prepare_line(store, matter_id)


def _own_lines(advocate_id):
    """The advocate's conversations' lines, newest saved first, each with when it was saved; and the files of theirs that
    could not be read. One reading for the history, its search and the diary of time limits (plan AN.55, 55e1)."""
    store = application().store
    lines, unavailable = [], []
    # Plan AN.53 (53b, D217): the store's listing for this advocate - no file recorded as another's is in it, so none of
    # another's is opened and no line of another's is read. `owned` is True where the store's record says the file is this
    # advocate's, and None where no owner is recorded and the file itself says whose it is.
    saved = store.saved_files_for(advocate_id)
    with _KEPT_LOCK:  # a file of this advocate's no longer saved leaves the history
        listed = {matter_id for matter_id, _, _, _ in saved}
        for gone in [matter_id for matter_id, kept in _LISTED.items()
                     if kept[1].get('owner') == advocate_id and matter_id not in listed]:
            del _LISTED[gone]
    for matter_id, signature, saved_at, owned in sorted(saved, key=lambda entry: entry[2], reverse=True):
        line = _listed(store, matter_id, signature)
        if line is None:
            continue
        if line['owner'] is None:
            # A file that could not be read is said to the advocate it is recorded as belonging to, and to no other: one
            # nobody is recorded as owning is in the server's log (`_derived_line`) and the store's own list of them.
            if owned:
                unavailable.append(matter_id)
        elif line['owner'] != advocate_id:
            continue
        elif line.get('unavailable'):
            unavailable.append(matter_id)
        elif line.get('chat'):
            lines.append((line, saved_at))
    return lines, unavailable


@app.get('/api/work')
def work(advocate_id: Advocate, request: Request,
         limit: Annotated[int | None, Query(ge=1, le=_HISTORY_PAGE_MAX)] = None,
         offset: Annotated[int, Query(ge=0)] = 0,
         q: Annotated[str | None, Query(max_length=200)] = None):
    """The advocate's history: their conversations, newest first. With a limit, one page of it (owner decision O29, 26 Oct 2026:
    ten at a time): the count is of the whole history, and has_more and next_offset say whether, and where, the next page begins.
    Without one, all of it.

    PLAN AN.48 (D307; the owner, 18 Nov 2026): CONVERSATIONS ONLY. A matter saved before conversations was listed after them for
    screens that opened it; those screens were deleted (AN.57, D292), so it is no longer listed. Its file stays stored, untouched,
    and its line is still kept beside it (`_listed`), so that the history never opens such a file again to find it is not a
    conversation.

    PLAN AN.55 (55a; D254, D355(e)): q, the words searched for - the conversations holding every one of them, in the titles,
    the particulars or the advocate's own messages, without regard to case, each saying where; paged and counted the same way.
    Read from each conversation's line, never by opening it. A conversation that could not be read could not be searched, and
    is said as before."""
    chats = []
    words = _plain(q).split() if q else []
    lines, unavailable = _own_lines(advocate_id)
    for line, saved_at in lines:
        if not words:
            chats.append({**line['chat'], 'last_updated': saved_at})
            continue
        found = _found_in(line.get('find'), words)
        if found:
            chats.append({**line['chat'], 'last_updated': saved_at, 'found_in': found})
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    total = len(chats)
    start, end = (offset, offset + limit) if limit is not None else (0, total)
    more = end < total
    return {'state': 'partial' if unavailable else 'ok', 'chats': chats[start:end],
            'chat_count': total, 'unreadable': unavailable, 'unavailable': unavailable, 'total': total, 'offset': start,
            'has_more': more, 'next_offset': end if more else None, **({'searched': ' '.join(words)} if words else {})}

@app.get('/api/chats')
def chats(advocate_id: Advocate, request: Request,
          limit: Annotated[int | None, Query(ge=1, le=_HISTORY_PAGE_MAX)] = None,
          offset: Annotated[int, Query(ge=0)] = 0):
    return work(advocate_id, request, limit, offset)


# ------------------------------------------------------------------ the diary of time limits across matters ---
#
# PLAN AN.55 (55e1; D257, D332, D355(f)). One view of the time limits code worked out across the advocate's conversations: for
# each, those of its latest answer that worked any out - each last day with its conversation, those still to come soonest
# first and those passed after them, the days from today counted by code, and how each stood on the day it was worked out.
# Those not worked out are said, with why. Read from each conversation's line (history-line-6), never by opening it. Never a
# model's dates: the last days are code's arithmetic on the dates given in the conversation (calculation.py, limitation.py).

#: Code's own words over the diary (D257): what it is and what it is not.
DIARY_SAID = ("These are the last days NM worked out in each conversation's latest answer that worked any out, from the dates "
              "given in that conversation. It is not a court diary: court closures are not counted (Limitation Act s.4), and "
              "NM does not know of anything done since that answer.")
#: How a time limit stood on the day it was worked out, as code worked it out (limitation.standing; calculation._compute).
_STOOD = {'open', 'expired', 'in_time', 'late', 'early', 'taken'}
_NOT_WORKED_SAID = 'NM could not work this time limit out.'


def _shown_name(text, otherwise):
    """A model's short words outside an answer, through the door for names (51b): one line, no link, no request for a secret."""
    line = ' '.join(text.split()) if isinstance(text, str) else ''
    return line if line and not shown_words.unsafe(line) else otherwise


def _worked_limits(rows):
    """Plan AN.55 (55e1): the time limits of the conversation's latest answer that worked any out, as code saved them -
    {"turn_id", "worked_on", "limits", "not_assessed"} - or, where no answer worked any out and the latest that tried could
    not, {"turn_id", "unavailable": why}; None where none tried. Read as saved; an entry that does not read as one is said
    not worked out."""
    tried = None
    for row in reversed(rows):
        activities = row.get('activities') if isinstance(row, dict) else None
        record = activities.get('calculation') if isinstance(activities, dict) else None
        if not isinstance(record, dict):
            continue
        if record.get('state') == 'unavailable' and tried is None:
            tried = {'turn_id': row.get('turn_id'), 'unavailable': _shown_name(record.get('why'), _NOT_WORKED_SAID)}
        if record.get('state') != 'worked':
            continue
        limits, not_assessed = [], []
        for entry in record.get('calculations') or ():
            try:
                last_day = date.fromisoformat(entry['working']['last_day']).isoformat()
                stood = entry['standing']['state']
                if stood == 'conditional':
                    condition = _shown_name(entry['standing'].get('condition'), 'The other period remains unassessed.')
                    not_assessed.append({'what': _shown_name(entry.get('what'), 'A time limit'),
                                         'why': f'Calculated last day {last_day}. The deadline is conditional. {condition}'})
                    continue
                if stood not in _STOOD:
                    raise ValueError(stood)
            except (KeyError, TypeError, ValueError):
                not_assessed.append({'what': _shown_name((entry or {}).get('what') if isinstance(entry, dict) else None,
                                                         'A time limit'),
                                     'why': "This time limit's record could not be read."})
                continue
            limits.append({'what': _shown_name(entry.get('what'), 'A time limit'),
                           'provision': _shown_name(entry.get('provision_name'), ''),
                           'act': _shown_name((entry.get('provision') or {}).get('act'), ''), 'last_day': last_day,
                           'stood': stood, 'taken': bool(entry.get('done'))})
        for item in record.get('not_assessed') or ():
            if isinstance(item, dict):
                not_assessed.append({'what': _shown_name(item.get('what'), 'A time limit'),
                                     'why': shown_words.reading(item.get('why')) or _NOT_WORKED_SAID})
        return {'turn_id': row.get('turn_id'), 'worked_on': record.get('today'), 'limits': limits,
                'not_assessed': not_assessed}
    return tried


@app.get('/api/time-limits')
def time_limits(advocate_id: Advocate, request: Request, response: Response):
    """The diary of time limits across the advocate's conversations (D257): those still to come, soonest first; those whose last
    day has passed, latest first; those not worked out; and the conversations that could not be read, as the history says them."""
    today = forum_today()
    coming, passed, not_worked = [], [], []
    lines, unavailable = _own_lines(advocate_id)
    for line, _saved_at in lines:
        worked = line.get('limits')
        if not isinstance(worked, dict):
            continue
        chat = line['chat']
        about = {'chat_id': chat.get('chat_id'), 'title': chat.get('title'), 'preview': chat.get('preview')}
        if 'unavailable' in worked:
            not_worked.append({**about, 'what': None, 'why': worked['unavailable']})
            continue
        for entry in worked['limits']:
            days = (date.fromisoformat(entry['last_day']) - today).days
            (coming if days >= 0 else passed).append({**about, **entry, 'worked_on': worked['worked_on'],
                                                      'days_from_today': days})
        not_worked.extend({**about, **item} for item in worked['not_assessed'])
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    coming.sort(key=lambda entry: entry['last_day'])
    passed.sort(key=lambda entry: entry['last_day'], reverse=True)
    response.headers['Cache-Control'] = 'no-store'
    return {'state': 'partial' if unavailable else 'ok', 'today': today.isoformat(), 'said': DIARY_SAID, 'coming': coming,
            'passed': passed, 'not_worked': not_worked, 'unavailable': unavailable}

@app.get('/api/chats/{chat_id}')
def chat(chat_id: str, advocate_id: Advocate, request: Request, response: Response):
    matter, rows = _read_chat(chat_id, advocate_id, request)
    # The existing UI expects a boolean release projection. Do not change the
    # canonical saved receipt's string commitment or its original snapshot.
    # Plan AN.51 (51e, D199, D253): with each answer, code's account of the limits of its search, read from the research it
    # saved - not part of what is saved, so an answer saved before this piece carries it too.
    turns = [{**row['response'], 'message': row['message'], 'message_source': 'held',
              'committed': True, 'release_state': 'released',
              'documents': [_sent_document(document) for document in row.get('documents', ())],
              'search_said': search_said.said(row.get('activities')),
              # Plan AN.67 (23d3, D331): the drafts saved with the answer, shown beneath it; 23d5: with code's words on a draft
              # the message asked for that was not written, where there are any.
              'drafts': _drafts_view(row.get('activities')), **_drafts_said(row.get('activities'))}
             for row in rows]
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    response.headers['Cache-Control'] = 'no-store'
    # What the turn being worked on has shown so far (owner decisions P26-P27), saved with
    # the conversation as each part passed; the committed answer replaces it. From plan AN.41: from Send, with the work it has
    # finished and, where it stopped, why.
    held = _held(matter)
    try:
        queued = queued_of(matter)
    except ValueError:
        queued = []
    return {'state': 'ok', 'chat_id': chat_id, 'matter_id': None,
            'matter_version': matter.version, 'turns': turns,
            # Plan AN.43 (D84): the title the conversation shows at its beginning; None until NM names it.
            'title': _title_text(matter),
            **({'pending': _pending(advocate_id, held, _asked(matter, held), matter)} if held else {}),
            **({'queued': queued} if queued else {})}


@app.get('/api/chats/{chat_id}/title')
def chat_title(chat_id: str, advocate_id: Advocate, request: Request, response: Response):
    """The conversation's title (plan AN.43, D84), for the page to show at its beginning once NM has named it: read from the saved
    file alone, which reading the whole conversation for it would not need. None until NM names it."""
    try:
        matter = application().store.load_for(chat_matter_id(advocate_id, chat_id), advocate_id)
    except _UNREADABLE as exc:
        raise HTTPException(503, 'This conversation could not be read reliably.') from exc
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    if matter is None:
        raise HTTPException(404, 'Conversation not available.')
    response.headers['Cache-Control'] = 'no-store'
    return {'chat_id': chat_id, 'title': _title_text(matter)}


# ------------------------------------------------------------------ the advocate's own name and particulars ---
#
# PLAN AN.55 (55c2, D255, D355). The advocate renames their own conversation; the name stands in place of NM's title wherever
# the title is shown, and NM's title is never written over it. The write is the advocate's own, made only while NM is not
# working on the conversation (D355(a)): a write made meanwhile, beside a turn at work, would make that turn's own save be
# refused. The store decides whose a conversation is; another's is not there for them.

def _at_work(matter, advocate_id):
    """Whether NM is working on this conversation now - a turn of it in progress (D241, D355(a))."""
    held = _held(matter) if matter is not None else None
    return held is not None and application().turn_running(advocate_id, held['turn_id'])


def _write_own(chat_id, advocate_id, request, write, what):
    """One of the advocate's own writes to their conversation (D355(a)), confirmed by the store: write(store, matter) returns the
    conversation as written. Refused while NM works on it; where the conversation moved between reading and writing, it is read
    again once and the write made on it as it then stands. what: the change, as the refusal names it ("Rename it")."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    store, matter_id = application().store, chat_matter_id(advocate_id, chat_id)
    for attempt in range(2):
        try:
            matter = store.load_for(matter_id, advocate_id)
        except _UNREADABLE as exc:
            raise HTTPException(503, 'This conversation could not be read reliably.') from exc
        if matter is None or HEADER not in (matter.intake_answers or {}):
            raise HTTPException(404, 'Conversation not available.')
        if _at_work(matter, advocate_id):
            raise HTTPException(409, {'code': 'conversation_at_work',
                                      'why': f'NM is working on this conversation. {what} once NM has finished or stopped.'})
        try:
            written = write(store, matter)
        except StaleWrite as exc:
            if attempt:
                raise HTTPException(409, {'code': 'changed_meanwhile', 'why': 'The conversation changed while this was being '
                                          'saved, so nothing was saved. Try again.'}) from exc
            continue
        except OSError as exc:
            raise HTTPException(503, {'code': 'not_saved', 'why': 'It could not be saved just now. Nothing was changed.'}) from exc
        _let_go(matter_id)
        return written
    raise AssertionError('unreachable')  # pragma: no cover - the loop returns or raises


class ChatName(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str | None = Field(default=None, max_length=2000)


@app.put('/api/chats/{chat_id}/name', dependencies=[CsrfProtected])
def name_chat(chat_id: str, req: ChatName, advocate_id: Advocate, request: Request, background: BackgroundTasks):
    """The advocate's own name for their conversation (D255): it stands in place of NM's title; an empty one gives NM's title
    back. Refused, with why, where it cannot be kept (one line, at most 120 characters, no link or request for a secret)."""
    name, why = named(req.name)
    if why:
        raise HTTPException(422, {'code': 'name_not_kept', 'why': why[0].upper() + why[1:] + '.'})
    written = _write_own(chat_id, advocate_id, request, lambda store, matter: save_name(store, matter, name), 'Rename it')
    # The history's line is derived again ahead of the next opening of the history (O29).
    background.add_task(_prepare_chat_line, advocate_id, chat_id)
    return {'state': 'saved', 'chat_id': chat_id, 'title': _title_text(written), 'named': _named_by_advocate(written)}


# PLAN AN.55 (55d2; D256, D332, D355). The conversation's particulars - the client, the court, the case number, the next date -
# are the advocate's, written by their hand. NM proposes some of them only from what its last understanding of the matter
# already holds: no model call is made for them, and a proposal is filled in only when the advocate presses it. The next date
# is the advocate's alone; the court is not proposed.

#: Code's own words for where each proposal came from (D355(d)).
_PROPOSED_SAID = {'client': 'NM took this party as your client', 'party': "A party in NM's understanding of the matter",
                  'proceeding': 'A proceeding the papers name'}


def _last_understanding(rows):
    """NM's last understanding of the matter that names any party: the latest saved answer's research plan holding one, or
    None. Read as saved; a record that does not hold one is passed over."""
    for row in reversed(rows):
        try:
            understanding = row['activities']['research']['plan']['proposal']['understanding']
        except (KeyError, TypeError):
            continue
        if isinstance(understanding, dict) and isinstance(understanding.get('parties'), list) and understanding['parties']:
            return understanding
    return None


def _proposed_particulars(rows, kept):
    """What NM proposes for the particulars (D355(d)): for the client, the parties of its last understanding, the one it took as
    the client first; for the case number, each proceeding that understanding names with a number in it. Each passes the same
    check the advocate's own words do, is not one already kept, and comes with code's words for where it came from."""
    understanding = _last_understanding(rows) or {}
    found = {'client': [], 'case_number': []}

    def offer(field, value, said):
        held, why = admitted_particulars({field: value if isinstance(value, str) else ''})
        if why or field not in held or held[field] == kept.get(field):
            return
        if all(entry['value'] != held[field] for entry in found[field]):
            found[field].append({'value': held[field], 'said': _PROPOSED_SAID[said]})

    parties = [party for party in understanding.get('parties') or () if isinstance(party, dict)]
    for party in sorted(parties, key=lambda party: party.get('client') is not True):
        offer('client', party.get('who'), 'client' if party.get('client') is True else 'party')
    for party in parties:
        for part in party.get('parts') or ():
            proceeding = part.get('proceeding') if isinstance(part, dict) else None
            if isinstance(proceeding, str) and any(character.isdigit() for character in proceeding):
                offer('case_number', proceeding, 'proceeding')
    return found


@app.get('/api/chats/{chat_id}/particulars')
def chat_particulars(chat_id: str, advocate_id: Advocate, request: Request, response: Response):
    """The conversation's particulars as kept, and what NM proposes for them from its last understanding of the matter."""
    matter, rows = _read_chat(chat_id, advocate_id, request)
    try:
        kept = particulars_of(matter)
    except ValueError as exc:
        raise HTTPException(503, "This conversation's particulars could not be read reliably.") from exc
    response.headers['Cache-Control'] = 'no-store'
    return {'chat_id': chat_id, 'particulars': kept, 'proposed': _proposed_particulars(rows, kept)}


class ChatParticulars(BaseModel):
    model_config = ConfigDict(extra='forbid')
    client: str | None = Field(default=None, max_length=2000)
    court: str | None = Field(default=None, max_length=2000)
    case_number: str | None = Field(default=None, max_length=2000)
    next_date: str | None = Field(default=None, max_length=40)


@app.put('/api/chats/{chat_id}/particulars', dependencies=[CsrfProtected])
def write_particulars(chat_id: str, req: ChatParticulars, advocate_id: Advocate, request: Request,
                      background: BackgroundTasks):
    """The advocate's particulars for their conversation (D256), replacing those it had; a field left empty is not kept.
    Refused, with why, where one cannot be kept."""
    given = req.model_dump()
    _, why = admitted_particulars(given)
    if why:
        raise HTTPException(422, {'code': 'particulars_not_kept', 'why': why[0].upper() + why[1:] + '.'})
    written = _write_own(chat_id, advocate_id, request, lambda store, matter: save_particulars(store, matter, given),
                         'Change its particulars')
    background.add_task(_prepare_chat_line, advocate_id, chat_id)
    return {'state': 'saved', 'chat_id': chat_id, 'particulars': particulars_of(written)}


# ------------------------------------------------------------------ deleted, put back, erased ---
#
# AN ADVOCATE DELETES A CONVERSATION (plan AN.53, D241's third piece, its routes - 53h3a). The store marks a conversation
# deleted, puts it back for thirty days and erases it, its own key first (53h1, 53h2); these are the advocate's four ways in.
# A deleted conversation is gone from the history and every address of it at once - this server lets go of what it kept of it
# - and a message sent to it from a page left open is refused before NM does any work (_answered). Only the advocate's own:
# the store decides whose a conversation is, and another's is not there for them. A conversation NM is working on is not
# deleted, since its answer could then not be saved; once NM has finished or stopped, it can be.

def _let_go(matter_id):
    """What this process kept of a conversation - its reading and its history line - let go of (P35, O29)."""
    with _KEPT_LOCK:
        _READ.pop(matter_id, None)
        _LISTED.pop(matter_id, None)


def _kept_chat(store, matter_id):
    """The history's line of a conversation as it was last kept, read without opening the conversation: {chat_id, preview,
    title, turn_count}, or {} where none was kept (a deleted conversation is read by nothing - D241)."""
    try:
        signature = store.signature(matter_id)
        line = store.kept_line(matter_id, signature) if signature is not None else None
    except _UNREADABLE:
        return {}
    chat = line.get('chat') if isinstance(line, dict) else None
    return chat if isinstance(chat, dict) else {}


@app.delete('/api/chats/{chat_id}', dependencies=[CsrfProtected])
def delete_chat(chat_id: str, advocate_id: Advocate, request: Request):
    """Delete the advocate's own conversation (D241): it leaves the history at once and can be put back for thirty days; its
    reference names it in the list of what was deleted."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    store, matter_id = application().store, chat_matter_id(advocate_id, chat_id)
    try:
        matter = store.load_for(matter_id, advocate_id)
    except _UNREADABLE:
        matter = None  # the advocate's own conversation that will not open may be deleted all the same; nothing works on it
    if _at_work(matter, advocate_id):
        raise HTTPException(409, {'code': 'conversation_at_work',
                                  'why': 'NM is working on this conversation. Stop it, or let it finish, and then delete it.'})
    try:
        marked = store.mark_deleted(matter_id, advocate_id, utcnow())
    except ValueError as exc:  # one nobody is recorded as owning and that will not open: never another advocate's to delete
        raise HTTPException(404, 'Conversation not available.') from exc
    except OSError as exc:
        raise HTTPException(503, {'code': 'not_deleted', 'why': 'The conversation could not be deleted. Nothing was changed.'}) from exc
    if marked is None:
        raise HTTPException(404, 'Conversation not available.')
    _let_go(matter_id)
    return {'state': 'deleted', 'chat_id': chat_id, 'ref': matter_id, 'deleted_at': marked['deleted_at'],
            'erased_after': marked['erased_after']}


@app.get('/api/deleted-chats')
def deleted_chats(advocate_id: Advocate, request: Request, response: Response):
    """What the advocate deleted and can still put back (D241), oldest first: each by its reference, with the name the history
    showed for it where one was kept, when it was deleted and when it will be erased."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    store = application().store
    try:
        deleted = store.deleted_for(advocate_id)
    except OSError as exc:
        raise HTTPException(503, 'What was deleted could not be read just now.') from exc
    rows = []
    for said in deleted:
        chat = _kept_chat(store, said['matter_id'])
        rows.append({'ref': said['matter_id'], 'chat_id': chat.get('chat_id'), 'title': chat.get('title'),
                     'preview': chat.get('preview'), 'deleted_at': said['deleted_at'], 'erased_after': said['erased_after']})
    response.headers['Cache-Control'] = 'no-store'
    return {'deleted': rows}


@app.post('/api/deleted-chats/{ref}/put-back', dependencies=[CsrfProtected])
def put_back_chat(ref: str, advocate_id: Advocate, request: Request):
    """Put back a conversation the advocate deleted, as it was (D241)."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    store = application().store
    try:
        put_back = store.put_back(ref, advocate_id)
    except ValueError as exc:  # a reference that names no conversation of theirs
        raise HTTPException(404, 'Nothing to put back.') from exc
    except OSError as exc:
        raise HTTPException(503, {'code': 'not_put_back', 'why': 'The conversation could not be put back. Nothing was changed.'}) from exc
    if not put_back:
        raise HTTPException(404, 'Nothing to put back.')
    _let_go(ref)
    return {'state': 'put_back', 'chat_id': _kept_chat(store, ref).get('chat_id')}


@app.post('/api/deleted-chats/{ref}/erase', dependencies=[CsrfProtected])
def erase_chat(ref: str, advocate_id: Advocate, request: Request):
    """Erase now a conversation the advocate deleted, its own key first (D241): it cannot be undone. Only one they deleted - the
    page asks them to say so first. Then its papers, unless another conversation of theirs still names them (D244)."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    store, named = application().store, []
    try:
        if not any(said['matter_id'] == ref for said in store.deleted_for(advocate_id)):
            raise HTTPException(404, 'Nothing to erase.')
        chat_id = _kept_chat(store, ref).get('chat_id')
        receipt = store.erase(ref, advocate_id, look=lambda owner, record: named.append(papers_named(record or b'')))
    except ValueError as exc:
        raise HTTPException(404, 'Nothing to erase.') from exc
    except OSError as exc:
        raise HTTPException(503, {'code': 'not_erased', 'why': 'The conversation could not be erased. It stays deleted, and can '
                                  'be erased again.'}) from exc
    if receipt is None:
        raise HTTPException(404, 'Nothing to erase.')
    _let_go(ref)
    return {'state': 'erased', 'chat_id': chat_id, 'left': len(receipt['left']),
            'papers': erase_papers(application(), advocate_id, frozenset().union(*named))}


_papers_log = logging.getLogger('nm.papers')


def erase_papers(app, advocate_id, named):
    """What an erased conversation named, erased in its turn (plan AN.53, D244): each paper no other conversation of the
    advocate's still names, from their own space only. The conversation is erased whatever becomes of its papers: one that
    could not be erased now is kept, and found again by the sweep of papers nothing names. Returns how many papers were erased,
    were kept because another conversation names them or one could not be read, and were left part-way."""
    if not named or app.documents is None:
        return {'erased': 0, 'kept': len(named), 'left': 0}
    try:
        said = app.documents.erase(advocate_id, named, app.store.naming)
    except OSError as exc:
        _papers_log.warning('The papers of an erased conversation could not be erased now (%s); they are kept.',
                            type(exc).__name__)
        return {'erased': 0, 'kept': len(named), 'left': 0}
    if said['unread']:
        _papers_log.warning('The papers of an erased conversation are kept: %d conversation(s) of the advocate could not be read.',
                            said['unread'])
    if said['left']:
        _papers_log.warning('%d paper(s) of an erased conversation could not all be removed; each is tried again.',
                            len(said['left']))
    return {'erased': len(said['erased']), 'kept': len(said['kept']), 'left': len(said['left'])}


def _asked(matter, held):
    """Plan AN.48 (48d): what a waiting matter asked, as its window sealed it - its questions and the answers given - or None."""
    try:
        asked = asking_of(matter, held['turn_id'])
    except ValueError:
        return None
    return asked['state'] if asked else None


def _pending(advocate_id, held, asked=None, matter=None):
    """A turn being worked on, as the page reads it (plan AN.41, D66-D69): its message and files, what its answer has shown, the
    work it has finished (D68), whether NM is working on it now and, where it is not, why it stopped (D69) and whether NM goes on
    by itself (D73); what steered it (AN.42, D79)."""
    working = application().turn_running(advocate_id, held['turn_id'])
    pending = {'turn_id': held['turn_id'], 'message': held['message'], 'elements': held['elements'], 'at': held['at'],
               'documents': [_sent_document(document) for document in held['documents']],
               'state': 'working' if working else 'stopped'}
    if 'steps' in held:
        pending['work'] = _work_of(held)
        pending['steers'] = [steer['text'] for steer in held['steers']]
        # Plan AN.58 (D287): a message worked straight through as it asked - code's words, said as the work began.
        if stepwise.way_said(held):
            pending['way'] = stepwise.way_said(held)
    if not working:
        pending['stopped'] = _stopped_of(held, asked, matter)
    return pending


def _read_back(matter, held):
    """Plan AN.62 (D310, D327): what NM understood of a matter in guided intake, for its stop - the board's own reading of the
    understanding (matter_board), shown in the stop while the board is not: the matter in short, its parties, each fact with where
    its words are found, the subjects, and each paper with what NM could not read of it. A new matter's: the turn alone, with what
    the advocate sent while it waited (AN.64, D380)."""
    later = (*held.get('steers', ()), *held.get('added', ()))
    try:
        row = _held_row(matter, [], held)
        board = matter_board([{**row, 'message': said_with(row['message'], later),
                               'documents': with_steered(row['documents'], later)}])
    except (KeyError, TypeError, ValueError) as exc:
        logging.getLogger('nm.steps').warning('A guided stop\'s read-back could not be made (%s).', type(exc).__name__)
        return {'state': 'unreadable'}
    if board.get('state') != 'ready':
        return {'state': 'empty'}
    timeline = board.get('timeline') or {}
    # Plan AN.62, step 2 (D372): the assertions each party's description and each line of the summary show, by their ids, so that the
    # card shows each in every view as the facts do. A read-back saved before has none, and is shown as it was.
    understanding = held['steps']['understood']['plan']['proposal']['understanding']
    parties = [{**party, **({'facts': read['role_facts']} if 'role_facts' in read else {})}
               for party, read in zip(board['parties'], understanding['parties'], strict=True)]
    # D384: and what the advocate told NM not to do, which they verify with the rest (stepwise.account_items).
    return {'state': 'ready', 'summary': board['summary'], 'asked': board['asked'], 'ruled_out': board['instructions'], 'parties': parties,
            'facts': board['facts'], 'subjects': board['subjects'],
            **({'summary_lines': understanding['summary_lines']} if 'summary_lines' in understanding else {}),
            # D369: what NM's own check left out of it, in code's words - the advocate's own words and where, never what failed.
            'withheld': research.withheld_said(held['steps']['understood']['plan']),
            # D391: the advocate's own words that can be read more than one way, as they wrote them, neither way taken.
            'either': research.either_way(held['steps']['understood']['plan']),
            # D374: where in the message and the papers nothing in it rests on, for the advocate to see what was not used.
            'unquoted': held['steps']['understood']['plan']['proposal'].get('unquoted', []),
            'papers': timeline['documents'] if timeline.get('state') == 'ready' else []}


def _stopped_of(held, asked=None, matter=None):
    """Why a turn stopped part-way, in code's words (D69): what was finished and what was not, what must be put right before
    Continue works, and whether NM continues it by itself (D73) - only after a restart, the message having been sent already."""
    stopped = held.get('stopped') or {}
    code = stopped.get('code') or 'interrupted'
    work = _work_of(held) if 'steps' in held else None
    return {'code': code, 'why': STOPS.get(code, STOPS['failed']), 'needs': STOP_NEEDS.get(code),
            'by_itself': 'steps' in held and not stopped, 'at': stopped.get('at'),
            # Plan AN.62 (D370): whether working on the same message again can clear it, so that Continue is offered.
            'can_continue': code not in NO_CONTINUE,
            'finished': _finished_said(work) if work is not None else [],
            'unfinished': _unfinished_said(work) if work is not None else [],
            # Plan AN.48 (48a4): a matter waiting for the advocate's go-ahead - what was done, what comes next, the go-aheads its
            # stop offers and what NM noticed that was not asked; None for any other stop. AN.62 (D310): before the disputes are
            # proposed, with what NM read.
            'waiting': _waiting_of(held, asked, matter)}


def _waiting_of(held, asked, matter):
    card = stepwise.card(held, asked)
    if card is not None and card['after'] in stepwise.BEFORE_PROPOSED and matter is not None:
        card = {**card, 'read_back': _read_back(matter, held)}
    # Plan AN.67 (23d3, D331): the disputes this stop has drafted, with how many versions of each - for the page to ask for the
    # drafts (turn_drafts), which are checked again as they are read; nothing of a draft itself.
    drafted = (held.get('steps') or {}).get('drafts') if card is not None else None
    if drafted:
        card = {**card, 'drafted': {name: len(versions) for name, versions in drafted.items()}}
    return card


def _work_of(held):
    """The work a turn being worked on has finished (plan AN.41, D68), from its saved steps: the disputes and legal questions it
    found, each dispute's law as its research chose it, the case set out, and each section of the answer - done or not yet."""
    steps = held['steps']
    understood = steps['understood']
    if understood is None:
        return {'understood': False, 'disputes': [], 'sections': [], 'checked_across': False, 'overview': False,
                'limits': False}
    plan = understood['plan']
    disputes = ((plan.get('proposal') or {}).get('understanding') or {}).get('disputes') or []
    layout = response_writer.parts({'contract': research.CONTRACT, 'plan': plan})
    indices = list(range(1, len(layout))) if len(layout) > 1 else [0]
    answered = steps['answered'] or {'sections': [], 'cross_check': None, 'overview': None}
    done = {saved['part'] for saved in answered['sections']}
    names = {dispute['id']: dispute['name'] for dispute in disputes}
    researched = steps['parts']
    return {'understood': True,
            'disputes': [{'id': dispute['id'], 'name': dispute['name'],
                          'questions': [question['question'] for question in dispute.get('legal_questions', ())],
                          'researched': dispute['id'] in researched,
                          'law': _law_found(researched[dispute['id']]) if dispute['id'] in researched else []}
                         for dispute in disputes],
            'sections': [{'part': f's{index}', 'dispute_id': layout[index]['dispute_id'],
                          'name': names.get(layout[index]['dispute_id']), 'done': index in done,
                          'case': str(index) in steps['cases']} for index in indices],
            'checked_across': answered['cross_check'] is not None, 'overview': answered['overview'] is not None,
            'limits': steps['limits'] is not None}


def _law_found(part):
    """The sections of the Acts and the judgments one dispute's research chose (D68), by name, from its saved research: what the
    page lists as that dispute's research finishes. Never their text."""
    found, seen = [], set()
    for candidate in research.chosen_candidates(part):
        row = candidate.get('source') or {}
        if candidate['kind'] == 'provision':
            item = {'kind': 'provision', 'act': row.get('act_name') or row.get('act_id') or '',
                    'section': str(row.get('section_number') or '')}
        else:
            item = {'kind': 'judgment', 'title': row.get('case_name') or row.get('case_id') or ''}
        key = tuple(sorted(item.items()))
        if key not in seen:
            seen.add(key)
            # The passage it opens in the reading pane, as the board's law opens (the candidate is the passage's own id).
            found.append({**item, 'tag': candidate['id']})
    return found


def _finished_said(work):
    """What a stopped answer had finished, in code's words (D69)."""
    if not work['understood']:
        return []
    said = ['the disputes and legal questions']
    researched = sum(dispute['researched'] for dispute in work['disputes'])
    if researched:
        said.append(f"the research for {researched} of {len(work['disputes'])} dispute{'s' if len(work['disputes']) != 1 else ''}")
    if work['limits']:
        said.append('the time limits')
    written = sum(section['done'] for section in work['sections'])
    if written:
        said.append(f"{written} of {len(work['sections'])} section{'s' if len(work['sections']) != 1 else ''} of the answer")
    if work['checked_across']:
        said.append('the check across the sections')
    return said


def _unfinished_said(work):
    """What a stopped answer had not finished, in code's words (D69)."""
    if not work['understood']:
        return ['the whole answer']
    said = []
    left = [dispute['name'] for dispute in work['disputes'] if not dispute['researched']]
    if left:
        said.append('the research for ' + '; '.join(left))
    unwritten = [section['name'] or 'the answer' for section in work['sections'] if not section['done']]
    if unwritten:
        said.append('the section' + ('s' if len(unwritten) != 1 else '') + ' on ' + '; '.join(unwritten))
    if len(work['sections']) > 1 and not work['overview']:
        said.append('the overview')
    return said


def _held(matter):
    """What a turn still being worked on has shown, as saved; None where there is none."""
    try:
        return shown_of(matter)
    except ValueError:
        return None


def _sent_document(document):
    """What a message shows about a document sent with it, without page text."""
    return {'document_ref': document['document_ref'], 'name': document['name'],
            'recording': bool(document.get('recording')), 'pages_read': len(document['pages']),
            'pages_read_by_ai': sum(page['read_by'] == 'ai' for page in document['pages']),
            'pages_unread': len(document['unread'])}


@app.get('/api/chats/{chat_id}/documents')
def chat_documents(chat_id: str, advocate_id: Advocate, request: Request, response: Response):
    """The conversation's Documents view (owner decisions, 15 Oct 2026): every document
    sent in it, with each page exactly as it was read and why any page was not."""
    _, rows = _read_chat(chat_id, advocate_id, request)
    sent = [{'turn_id': row['turn_id'], 'message': row['message'],
             'documents': [{**deepcopy(document), 'file': _file_facts(advocate_id, document['document_ref'])}
                           for document in row['documents']]} for row in rows if row.get('documents')]
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    response.headers['Cache-Control'] = 'no-store'
    return {'chat_id': chat_id, 'sent': sent}


def _file_facts(advocate_id, document_ref):
    """What the files list shows of a sent document (owner decision 4, 17 Oct 2026): its
    type, size and when it arrived, from its own record. None when that record cannot be
    read now, or documents are not kept on this installation: the list still shows what
    the conversation saved."""
    desk = application().documents
    if desk is None:
        return None
    try:
        record = desk.load(advocate_id, document_ref)
    except document_rules.DocumentRefused:
        return None
    return {'format': record['format'], 'size': record['size'], 'received_at': record['received_at'],
            'pages_total': record['observed_pages'], 'cleared': record['check']['state'] == 'clear'}


@app.get('/api/documents/{document_ref}/original')
def document_original(document_ref: str, advocate_id: Advocate, request: Request):
    """A document exactly as the advocate sent it, for them to open (owner decision 4,
    17 Oct 2026). A PDF, photograph, recording or text shows in the browser; a Word file
    downloads, to open in Word. Only its own advocate gets it, and nothing in it runs here."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    try:
        data, media_type, name, shown = _document_desk().original(advocate_id, document_ref)
    except document_rules.DocumentRefused as exc:
        raise HTTPException(404, {'why': str(exc), 'code': 'document_unavailable'}) from exc
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    headers = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
               'Content-Disposition': f"{'inline' if shown else 'attachment'}; filename*=UTF-8''{quote(name, safe='')}"}
    if media_type != 'application/pdf':
        # The browser's own PDF viewer needs what a sandbox removes; nothing else does.
        headers['Content-Security-Policy'] = 'sandbox'
    return Response(content=data, media_type=media_type, headers=headers)


def _research_note(chat_id, turn_id, advocate_id, request):
    """One saved answer as a research note, after the checks of the conversation's record."""
    _, rows = _read_chat(chat_id, advocate_id, request)
    row = next((item for item in rows if item['turn_id'] == turn_id), None)
    if row is None:
        raise HTTPException(404, 'Saved answer not available.')
    identity = application().directory.identity(advocate_id)
    try:
        made = research_note.note(row, prepared_for=identity.name if identity else advocate_id)
    except research_note.NoteUnavailable as exc:
        raise HTTPException(404, {'why': str(exc), 'code': 'note_unavailable'}) from exc
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    return row, made


@app.get('/api/chats/{chat_id}/turns/{turn_id}/search-said')
def search_said_view(chat_id: str, turn_id: str, advocate_id: Advocate, request: Request, response: Response):
    """Code's account of the limits of one saved answer's search (plan AN.51, 51e): what the page asks for an answer it has
    just been given, since a conversation opened from the history carries it with each turn. Nothing where the turn searched
    nothing."""
    _, rows = _read_chat(chat_id, advocate_id, request)
    row = next((item for item in rows if item['turn_id'] == turn_id), None)
    if row is None:
        raise HTTPException(404, 'Saved answer not available.')
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    response.headers['Cache-Control'] = 'no-store'
    return {'search_said': search_said.said(row.get('activities'))}


@app.get('/api/chats/{chat_id}/turns/{turn_id}/note')
def research_note_view(chat_id: str, turn_id: str, advocate_id: Advocate, request: Request,
                       response: Response):
    """The research note of one answer (owner decisions, 15 Oct 2026); the browser prints
    it as PDF."""
    _, made = _research_note(chat_id, turn_id, advocate_id, request)
    response.headers['Cache-Control'] = 'no-store'
    return made


@app.get('/api/chats/{chat_id}/turns/{turn_id}/note.docx')
def research_note_word(chat_id: str, turn_id: str, advocate_id: Advocate, request: Request):
    """The research note of one answer as a Word file (the default format)."""
    row, made = _research_note(chat_id, turn_id, advocate_id, request)
    name = made['file_name'] + '.docx'
    plain = re.sub(r'[^A-Za-z0-9 ._-]', '_', name)
    return Response(content=research_note.docx(made, row['response']['at']),
                    media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                    headers={'Cache-Control': 'no-store',
                             'Content-Disposition': f'attachment; filename="{plain}"; '
                                                    f"filename*=UTF-8''{quote(name)}"})


# ------------------------------------------------------------------ a turn's drafts ---
#
# PLAN AN.67 (23d3, D331): A DRAFT THE ADVOCATE ASKED FOR IS SHOWN IN THE CONVERSATION, beneath the answer it was saved with or
# the stop that drafted it - never on the board or in the reading pane (D60) - and each version of it is a Word file to download.
# Only drafts checked again as they are read: a saved answer's as the conversation's record is checked (saved_rows), a waiting
# turn's as its saved steps are read for the board (activity_of). Code's view of the saved draft alone; no model is asked.

def _drafts_view(activity):
    """A turn's drafts as the page shows them: for each dispute drafted, in the matter's order, its latest version as
    drafting.shown gives it, the dispute's name where the answer is written dispute by dispute (None: written as a whole) and
    how many versions it has, each one its own Word file, and what the Word file says at its foot. [] where the turn has none."""
    drafts = (activity or {}).get('drafts') if isinstance(activity, dict) else None
    if not drafts:
        return []
    state = stepwise.state_of({'understood': {'plan': activity['research']['plan']}})
    # Plan AN.67 (23d4): a version that changes the one before says which parts differ from it.
    return [{'dispute': name, 'name': None if state['whole'] else state['names'][name], 'versions': len(drafts[name]),
             **drafting.shown(drafts[name][-1], drafts[name][-2] if len(drafts[name]) > 1 else None), 'said': drafting.DRAFTED}
            for name in state['order'] if name in drafts]


def _drafts_said(activity, key='drafts_said'):
    """Plan AN.67 (23d5): code's words, saved with an answer, on a draft the advocate's message asked for that was not written -
    {key: [its lines]} where there are any, {} otherwise."""
    said = (activity or {}).get('drafts_said') if isinstance(activity, dict) else None
    return {key: list(said)} if said else {}


def _turn_drafts(chat_id, turn_id, advocate_id, request):
    """One turn's drafts, checked, and when they were saved: a saved answer's, or those of the turn waiting at a stop."""
    matter, rows = _read_chat(chat_id, advocate_id, request)
    row = next((item for item in rows if item['turn_id'] == turn_id), None)
    if row is None:
        held = _held(matter)
        if held is None or held['turn_id'] != turn_id or 'steps' not in held:
            raise HTTPException(404, 'Saved answer not available.')
        row = _held_row(matter, rows, held)
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    return row['activities'], row['response']['at']


@app.get('/api/chats/{chat_id}/turns/{turn_id}/drafts')
def turn_drafts(chat_id: str, turn_id: str, advocate_id: Advocate, request: Request, response: Response):
    """The drafts of one turn (plan AN.67, 23d3): what the page asks for an answer it has just been given, and for a stop that
    has drafted, since a conversation opened from the history carries each saved answer's drafts with it."""
    activity, _ = _turn_drafts(chat_id, turn_id, advocate_id, request)
    response.headers['Cache-Control'] = 'no-store'
    return {'drafts': _drafts_view(activity), **_drafts_said(activity, 'said')}


@app.get('/api/chats/{chat_id}/turns/{turn_id}/drafts/{dispute}/{version}.docx')
def turn_draft_word(chat_id: str, turn_id: str, dispute: str, version: int,
                    advocate_id: Advocate, request: Request):
    """One version of one dispute's draft as a Word file (plan AN.67, 23c and 23d3): drafting.word, from the draft as saved;
    the same draft always the same bytes."""
    activity, at = _turn_drafts(chat_id, turn_id, advocate_id, request)
    versions = ((activity or {}).get('drafts') or {}).get(dispute) or []
    if not 1 <= version <= len(versions):
        raise HTTPException(404, 'Draft not available.')
    stem, data = drafting.word(versions[version - 1], at)
    name = stem + (f' (version {version})' if len(versions) > 1 else '') + '.docx'
    plain = re.sub(r'[^A-Za-z0-9 ._()-]', '_', name)
    return Response(content=data, media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                    headers={'Cache-Control': 'no-store',
                             'Content-Disposition': f'attachment; filename="{plain}"; '
                                                    f"filename*=UTF-8''{quote(name)}"})


@app.get('/api/chats/{chat_id}/board')
def chat_board(chat_id: str, advocate_id: Advocate, request: Request, response: Response):
    """The matter board from the conversation's saved understanding (15 Oct 2026). While a
    turn is worked on, each dispute's section shown so far updates it (owner decision P26)."""
    matter, rows = _read_chat(chat_id, advocate_id, request)
    held = _held(matter)
    # Plan AN.62 (D327): a matter in guided intake shows no board until NM proposes its disputes; what NM read is in the stop.
    if (held is not None and ('steps' not in held or held['steps']['understood'] is not None)
            and not stepwise.board_withheld(held)):
        rows = [*rows, _held_row(matter, rows, held)]
    board = _corrected(matter_board(rows), rows, held)
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    response.headers['Cache-Control'] = 'no-store'
    return {'chat_id': chat_id, **board}


def _corrected(board, rows, held):
    """Plan AN.48 (48g, D148; its register of exceptions, item 3): the corrected value on the board item each correction of the
    advocate's changes - a fact or an event of the papers' timeline - marked as theirs, the latest correction of an item standing.
    No message number: the page numbers none (the M-numbers are what the models are shown, and in a later turn they count NM's own
    notes too). The board otherwise as matter_board makes it; nothing marked where nothing was corrected."""
    corrections = {}
    for added in [*(row.get('added', ()) for row in rows if 'added' in row), (held or {}).get('added', ())]:
        for entry in added:
            if isinstance(entry.get('corrects'), dict):
                corrections[entry['corrects']['item']] = {'value': entry['corrects']['value']}
    if not corrections or board.get('state') != 'ready':
        return board
    facts = [{**fact, 'corrected': corrections[fact['id']]} if fact.get('id') in corrections else fact
             for fact in board.get('facts', ())]
    timeline = board.get('timeline') or {}
    if timeline.get('state') == 'ready':
        timeline = {**timeline, 'events': [{**event, 'corrected': corrections[event['id']]} if event.get('id') in corrections
                                           else event for event in timeline['events']]}
    return {**board, 'facts': facts, 'timeline': timeline}


def _held_row(matter, rows, held):
    """A turn still being worked on, as the board reads a saved turn: its understanding and
    research, and the checklist of each dispute's section shown so far."""
    context = TurnContext(matter, held['request']['chat_id'], held['turn_id'], held['message'], tuple(rows),
                          documents=tuple(held['documents']), steers=tuple(held.get('steers', ())),
                          added=tuple(held.get('added', ()))).payload()
    # Plan AN.41 (D67): derived from the steps it saved; nothing to show before the matter is understood.
    activity = {key: value for key, value in (activity_of(held, context) or {}).items() if key != 'waiting'}
    return {'turn_id': held['turn_id'], 'message': held['message'], 'documents': held['documents'],
            'activities': activity, 'records': checklist.records(context, activity),
            'response': {'at': held['at']}}


def _document_desk():
    desk = application().documents
    if desk is None:
        raise HTTPException(503, {'why': 'Documents cannot be received on this installation.',
                                  'code': 'documents_unavailable'})
    return desk


_TOO_LARGE = {'why': 'A document can be at most 16 MB, and a recording 25 MB.', 'code': 'document_too_large'}


@app.post('/api/documents', dependencies=[CsrfProtected], status_code=201)
async def receive_document(advocate_id: Advocate, request: Request):
    """One document as the request body, its file name in X-NM-Document-Name (owner
    decisions, 15 Oct 2026): checked for malware, read where it can be, and sealed in
    the advocate's own space. The body is read only up to the size limit."""
    declared = request.headers.get('content-length')
    if declared is not None and (not declared.isdigit() or int(declared) > document_rules.MAX_AUDIO_BYTES):
        raise HTTPException(413, _TOO_LARGE)
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > document_rules.MAX_AUDIO_BYTES:
            raise HTTPException(413, _TOO_LARGE)
    name = unquote(request.headers.get('x-nm-document-name') or '')
    return await run_in_threadpool(_receive_document, advocate_id, request, name, bytes(data))


def _receive_document(advocate_id, request, name, data):
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    try:
        record = _document_desk().receive(advocate_id, name, data)
    except document_rules.DocumentRefused as exc:
        raise HTTPException(422, {'why': str(exc), 'code': 'document_refused'}) from exc
    except OSError as exc:
        raise HTTPException(503, {'why': 'This document could not be kept safely. Try again.',
                                  'code': 'document_storage'}) from exc
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    shown = document_rules.summary(record)
    # Plan AN.53 (53h5b, D241): from nine in ten of the papers one advocate keeps, each paper sent says how many are kept and what
    # frees room, so that the refusal of the last is never the first an advocate hears of the count. Counted from names only.
    from nm.app.documents import PAPERS_KEPT_MOST, PAPERS_KEPT_TOLD
    try:
        kept = _document_desk().papers_kept(advocate_id)
    except OSError:
        kept = None  # the paper is kept; only what would be said of the count is not known now
    if kept is not None and kept >= PAPERS_KEPT_TOLD:
        shown['kept'] = {'papers': kept, 'most': PAPERS_KEPT_MOST,
                         'said': f'NM keeps {kept:,} of your papers; it keeps at most {PAPERS_KEPT_MOST:,} for one advocate. '
                                 'Deleting a conversation you no longer need deletes its papers with it.'}
    return shown


_READING_FAILURES = (ModelPermissionRefused, UsageLimitReached, ModelError, document_rules.DocumentRefused, OSError)
#: Plan AN.52 (52i3, D215): where the AI service rejected NM's own request outside a turn, the provider's words - the operator's,
#: and never the advocate's - are written here, as an error, since someone must act on them.
_rejected_log = logging.getLogger('nm.rejected')


def _reading_error(exc):
    """What a failed reading of scanned pages says, as the advocate is told it: {'status', 'why', 'code'}; None for a failure this
    does not know, which is a defect to log and never an expected outcome (plan AN.25, P4)."""
    if isinstance(exc, ModelPermissionRefused):
        return {'status': 403, 'why': str(exc), 'code': 'model_permission_required'}
    if isinstance(exc, UsageLimitReached):
        return {'status': 402, 'why': USAGE_LIMIT_MESSAGE, 'code': 'usage_limit'}
    if isinstance(exc, RequestRejected):
        # Plan AN.52 (52i3, D215): the AI service rejected NM's own request - the installation's fault, never "try again".
        _rejected_log.error('A reading ended on a rejected request: %s', exc)
        return {'status': 503, 'why': REQUEST_REJECTED_MESSAGE, 'code': 'request_rejected'}
    if isinstance(exc, ModelError):
        return {'status': 503, 'why': 'The pages could not be read just now. Try again.', 'code': 'document_reading_unavailable'}
    if isinstance(exc, document_rules.DocumentRefused):
        return {'status': 404, 'why': str(exc), 'code': 'document_unavailable'}
    if isinstance(exc, OSError):
        return {'status': 503, 'why': 'The pages that were read could not be kept safely. Try again.', 'code': 'document_storage'}
    return None


@app.post('/api/documents/{document_ref}/reading', dependencies=[CsrfProtected], status_code=202)
def start_reading_document(document_ref: str, advocate_id: Advocate, request: Request):
    """The AI does what waits (owner decisions, 15 Oct 2026): reads scanned pages or transcribes a recording, under the advocate's
    AI data-sharing permission, which is checked before anything begins; a new record. It is a background job the page asks after
    with page-by-page progress (plan AN.25, P4), in place of the one request that held the browser for the whole of a long scan.
    Asking again while it runs says where it stands."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    desk = _document_desk()
    try:
        record = desk.load(advocate_id, document_ref)
        waiting = document_rules.needs_transcription(record)
        model = (application().document_reader(advocate_id, session_current=lambda: _session_current(request, advocate_id))
                 if waiting else None)
    except _READING_FAILURES as exc:
        if isinstance(exc, ModelPermissionRefused) and not _session_current(request, advocate_id):
            raise HTTPException(401, 'not signed in') from exc
        error = _reading_error(exc)
        raise HTTPException(error['status'], {'why': error['why'], 'code': error['code']}) from exc
    if not waiting:
        return {'state': 'done', 'done': 0, 'total': 0, 'document': document_rules.summary(record)}

    def work(progress):
        renewed, _ = desk.read_waiting(advocate_id, document_ref, model, progress=progress)
        return document_rules.summary(renewed)
    return desk.jobs.start(advocate_id, document_ref, len(waiting), work, _reading_error)


class RelookRequest(BaseModel):
    refs: list[Annotated[str, Field(max_length=120)]] = Field(max_length=TURN_DOCUMENT_LIMIT)


@app.post('/api/documents/relook', dependencies=[CsrfProtected])
def relook_documents(req: RelookRequest, advocate_id: Advocate, request: Request):
    """Before a message goes with its documents (plan AN.28, piece 4c): figures two copies of one page read differently are looked
    at again on both images under the advocate's AI data-sharing permission, and each document comes back as it now is - a new
    record where a page the AI read was corrected. The page sends the message with whatever comes back, or with the documents as
    they were if this cannot be done."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    try:
        records, _ = _document_desk().relook(advocate_id, list(req.refs), lambda: application().document_reader(
            advocate_id, session_current=lambda: _session_current(request, advocate_id)))
    except _READING_FAILURES as exc:
        if isinstance(exc, ModelPermissionRefused) and not _session_current(request, advocate_id):
            raise HTTPException(401, 'not signed in') from exc
        error = _reading_error(exc)
        raise HTTPException(error['status'], {'why': error['why'], 'code': error['code']}) from exc
    return JSONResponse({'documents': [document_rules.summary(record) for record in records]},
                        headers={'Cache-Control': 'no-store'})


@app.get('/api/documents/{document_ref}/reading')
def reading_document_status(document_ref: str, advocate_id: Advocate, request: Request):
    """Where this advocate's reading of the document stands: reading (pages done of pages to read), done (with the document as it
    now is) or failed (with why)."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    shown = _document_desk().jobs.status(advocate_id, document_ref)
    if shown is None:
        raise HTTPException(404, {'why': 'No reading of this document is running.', 'code': 'reading_not_found'})
    return JSONResponse(shown, headers={'Cache-Control': 'no-store'})


@app.post('/api/documents/{document_ref}/check', dependencies=[CsrfProtected])
def check_document_again(document_ref: str, advocate_id: Advocate, request: Request):
    """A paper kept because no malware check could be made of it, checked again (plan AN.60, D280): what the advocate is shown of it
    now - read, where the check clears it (its new record); held, where it does not; or as it was, where the check still cannot be
    made. The page asks this when the advocate sends the paper or presses Check again."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    try:
        record = _document_desk().checked_again(advocate_id, document_ref)
    except document_rules.DocumentRefused as exc:
        raise HTTPException(404, {'why': str(exc), 'code': 'document_unavailable'}) from exc
    except OSError as exc:
        raise HTTPException(503, {'why': 'The paper could not be checked just now. Try again.', 'code': 'document_storage'}) from exc
    return JSONResponse(document_rules.summary(record), headers={'Cache-Control': 'no-store'})


@app.get('/api/documents/{document_ref}/recording')
def document_recording(document_ref: str, advocate_id: Advocate, request: Request):
    """A voice note's original, for the advocate who sent it to play back."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    try:
        data, media_type = _document_desk().recording(advocate_id, document_ref)
    except document_rules.DocumentRefused as exc:
        raise HTTPException(404, {'why': str(exc), 'code': 'document_unavailable'}) from exc
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    return Response(content=data, media_type=media_type, headers={'Cache-Control': 'no-store'})


@app.post('/api/dictation', dependencies=[CsrfProtected])
async def dictation(advocate_id: Advocate, request: Request):
    """Dictated words for the message box (owner decisions, 15 Oct 2026): transcribed by
    the speech model under the advocate's AI permission; the recording is not kept."""
    declared = request.headers.get('content-length')
    if declared is not None and (not declared.isdigit() or int(declared) > document_rules.MAX_AUDIO_BYTES):
        raise HTTPException(413, {'why': 'A dictation can be at most 25 MB.', 'code': 'dictation_too_large'})
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > document_rules.MAX_AUDIO_BYTES:
            raise HTTPException(413, {'why': 'A dictation can be at most 25 MB.', 'code': 'dictation_too_large'})
    name = unquote(request.headers.get('x-nm-document-name') or '')
    return await run_in_threadpool(_dictate, advocate_id, request, name, bytes(data))


def _dictate(advocate_id, request, name, data):
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    fmt = document_rules.document_format(name, data) if data else None
    if fmt not in document_rules.AUDIO:
        raise HTTPException(422, {'why': 'The dictation was not a recording that can be transcribed.',
                                  'code': 'dictation_refused'})
    try:
        model = application().dictation_reader(
            advocate_id, session_current=lambda: _session_current(request, advocate_id))
        with application().activity.held('dictation'):  # 52c2: held in the ledger while it is transcribed
            text, _ = voice.dictate(model, data, fmt)
    except ModelPermissionRefused as exc:
        if not _session_current(request, advocate_id):
            raise HTTPException(401, 'not signed in') from exc
        raise HTTPException(403, {'why': str(exc), 'code': 'model_permission_required'}) from exc
    except UsageLimitReached as exc:
        raise HTTPException(402, {'why': USAGE_LIMIT_MESSAGE, 'code': 'usage_limit'}) from exc
    except RequestRejected as exc:
        # Plan AN.52 (52i3, D215): not "just now": the same request is rejected until the installation is put right.
        _rejected_log.error('A dictation ended on a rejected request: %s', exc)
        raise HTTPException(503, {'why': REQUEST_REJECTED_MESSAGE, 'code': 'request_rejected'}) from exc
    except ModelError as exc:
        raise HTTPException(503, {'why': 'The dictation could not be transcribed just now. Try again.',
                                  'code': 'dictation_unavailable'}) from exc
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    return {'text': text}


#: The longest live dictation the ledger reserves for; the page stops at five minutes.
LIVE_MINUTES = 6
#: How long the page's 'done' waits for the last live words before the page falls back.
LIVE_FINAL_WAIT = 20.0
_live_log = logging.getLogger('nm.dictation')


def _socket_advocate(websocket: WebSocket):
    """The signed-in advocate on a socket this page opened, or None: the same exact
    origin policy and session as every other credentialled route."""
    origin = (websocket.headers.get('origin') or '').rstrip('/')
    page = f"{'https' if websocket.url.scheme == 'wss' else 'http'}://{websocket.url.netloc}"
    if not origin or origin not in _trusted_origins(page):
        return None
    directory = application().directory
    session = directory.session(websocket.cookies.get('nm_session', ''),
        _device(websocket.cookies.get('nm_device'), websocket.headers.get('user-agent')), utcnow())
    if session is None or directory.identity(session.advocate_id) is None:
        return None
    return session.advocate_id


@app.websocket('/ws/dictation')
async def live_dictation(websocket: WebSocket):
    """Live words while dictating, for an advocate who turned them on (owner decision,
    15 Oct 2026). The page sends 24 kHz 16-bit mono frames and 'done' when the advocate
    stops; it receives {'words'} as they are heard and {'final'} at the end, or
    {'live': false, 'why'} when live words cannot run, and then transcribes its own
    recording as usual. Nothing is kept here."""
    advocate_id = await run_in_threadpool(_socket_advocate, websocket)
    if advocate_id is None:
        await websocket.close(code=1008)
        return
    await websocket.accept()

    async def refuse(why):
        await websocket.send_json({'live': False, 'why': why})
        await websocket.close()

    try:
        setting = await run_in_threadpool(application().directory.dictation_setting, advocate_id)
    except AuthenticationUnavailable:
        return await refuse('Your dictation setting could not be read.')
    if not setting['live']:
        return await refuse('Live words are off in your dictation settings.')
    current = lambda: _socket_advocate(websocket) == advocate_id  # noqa: E731
    try:
        model = await run_in_threadpool(application().live_dictation_reader, advocate_id, session_current=current)
        session = await model.live_transcription(prompt=voice.DICTATION_PROMPT, minutes=LIVE_MINUTES)
    except ModelPermissionRefused as exc:
        return await refuse(str(exc))
    except UsageLimitReached:
        return await refuse(USAGE_LIMIT_MESSAGE)
    except RequestRejected as exc:
        _rejected_log.error('Live words ended on a rejected request: %s', exc)  # plan AN.52 (52i3, D215)
        return await refuse(REQUEST_REJECTED_MESSAGE)
    except ModelError:
        return await refuse('Live words are not available just now.')

    async def to_page():
        async for kind, words in session.updates():
            if kind == 'error':
                await websocket.send_json({'live': False, 'why': 'Live words stopped.'})
                return
            await websocket.send_json({kind: words})
            if kind == 'final':
                return

    pump = asyncio.create_task(to_page())
    ledger = application().activity
    try:
        # Plan AN.52 (52c2, D209): live words are held in the ledger for the life of their session, from the provider's session
        # being open until it is closed below.
        ledger.move('dictation', 1)
        while not pump.done():
            message = await websocket.receive()
            if message['type'] == 'websocket.disconnect':
                break
            if message.get('bytes'):
                try:
                    await session.send(message['bytes'])
                except ValueError:
                    continue  # past the time limit: the page stops itself at five minutes
                except ModelError:
                    break  # the provider went away; the page transcribes its recording
            elif message.get('text') == 'done':
                try:
                    committed = await session.commit()
                except ModelError:
                    break
                if not committed:
                    await websocket.send_json({'final': ''})
                    break
                try:
                    await asyncio.wait_for(asyncio.shield(pump), LIVE_FINAL_WAIT)
                except asyncio.TimeoutError:
                    await websocket.send_json({'final': None, 'why': 'The live words did not finish in time.'})
                break
    except WebSocketDisconnect:
        pass
    finally:
        pump.cancel()
        try:
            await session.close()
        except ModelError as exc:
            _live_log.warning('Live dictation ledger not settled: %s', type(exc).__name__)
        ledger.move('dictation', -1)
        try:
            await websocket.close()
        except (RuntimeError, WebSocketDisconnect):
            pass  # already closed by the page


@app.get('/api/documents/{document_ref}')
def document_summary(document_ref: str, advocate_id: Advocate, request: Request, response: Response):
    """What the advocate is shown about one of their own documents, without its text."""
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    try:
        record = _document_desk().load(advocate_id, document_ref)
    except document_rules.DocumentRefused as exc:
        raise HTTPException(404, {'why': str(exc), 'code': 'document_unavailable'}) from exc
    response.headers['Cache-Control'] = 'no-store'
    return document_rules.summary(record)


def _shown_unit(activity, elements, element):
    """The saved paragraph a rendered element shows, and the authority checks bound to its
    draft. From turn v6 (answered dispute by dispute, 19 Oct 2026) each paragraph names its
    section, whose shown piece holds both."""
    position = unit_index(elements, element)
    if activity['contract'] not in SECTIONED_CORE_TURNS:
        return activity['draft']['units'][position], activity.get('authority_evidence')
    piece = answer_sections.piece_of(activity, elements[element].get('section'))
    if piece is None:
        raise IndexError('This rendered element shows no saved paragraph')
    return piece['draft']['units'][position], piece['authority_evidence']


def _source_authority_inspection(row, element, selected):
    """Presentation of this saved unit's checks, read from the saved record (P46)."""
    activity = row['activities']
    unit, evidence = _shown_unit(activity, row['response']['elements'], element)
    unit_id = unit['id']
    view = {'contract': 'core_source_authority_view_v1',
            'activity_contract': activity['contract'], 'unit_id': unit_id,
            'source_id': selected['id'], 'state': 'not_assessed', 'reason': None,
            'case_checks': [], 'provision_checks': [], 'provision_mentions': [], 'limits': []}
    if activity['contract'] == LEGACY_CORE_TURN:
        view['reason'] = 'Authority checks were not recorded for this earlier response.'
        return view
    if activity['contract'] not in (AUTHORITY_CORE_TURN, CALCULATION_CORE_TURN, RELEASE_CORE_TURN,
                                    RECORDS_CORE_TURN, *SECTIONED_CORE_TURNS):
        raise ValueError('Unknown saved source authority contract')
    if selected['kind'] == 'document':
        view['reason'] = ('A page of a document the advocate sent, shown exactly as it was read; '
                          'citation identity checks apply to held law.')
        return view
    checked = next(unit for unit in evidence['units']
                   if unit['unit_id'] == unit_id)
    view['limits'] = deepcopy(checked['limits'])
    view['provision_checks'] = deepcopy([check for check in checked['selected_provisions']
                                        if check['source_id'] == selected['id']])
    if selected['kind'] == 'provision':
        view['provision_mentions'] = deepcopy([mention for mention in checked['prose_provisions']
            if not mention['candidate_source_ids'] or selected['id'] in mention['candidate_source_ids']])
    citations = {check['id']: check for check in checked['case_lookup']['citations']}
    for association in checked['case_associations']:
        mentions = [mention for mention in association['selected_support_mentions']
                    if mention['source_id'] == selected['id']]
        if selected['id'] not in association['used_judgment_source_ids'] and not mentions:
            continue
        citation = citations[association['citation_id']]
        view['case_checks'].append({
            **{key: deepcopy(citation[key]) for key in (
                'text', 'lookup', 'name_given', 'name_check', 'legal_validity')},
            'citation_id': citation['id'],
            'judgments': [{key: deepcopy(judgment[key]) for key in (
                'case_id', 'title', 'court', 'decided_on')} for judgment in citation['judgments']],
            'quotes': [{key: deepcopy(value) for key, value in quote.items() if key != 'excerpt'}
                       for quote in citation['quotes']],
            'association': association['association'],
            'matching_source_ids': deepcopy(association['matching_source_ids']),
            'selected_support_mentions': deepcopy(mentions),
            'association_scope': association['association_scope']})
    if view['case_checks'] or view['provision_checks']:
        view['state'] = 'recorded'
    else:
        view['reason'] = 'No recognised citation identity check was recorded for this passage in this response.'
    return view


@app.get('/api/chats/{chat_id}/turns/{turn_id}/brain-sources/{element}/{source}')
def chat_source(chat_id: str, turn_id: str, element: int, source: int,
                advocate_id: Advocate, request: Request, response: Response):
    _, rows = _read_chat(chat_id, advocate_id, request)
    row = next((item for item in rows if item['turn_id'] == turn_id), None)
    if row is None or element < 0 or source < 0:
        raise HTTPException(404, 'Saved passage not available.')
    elements = row['response']['elements']
    if element >= len(elements) or source >= len(elements[element]['sources']):
        raise HTTPException(404, 'Saved passage not available.')
    selected = elements[element]['sources'][source]
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    response.headers['Cache-Control'] = 'no-store'
    # Keep display enrichment outside canonical saved source rows and their seals.
    shown = {**deepcopy(selected), 'authority_inspection': _source_authority_inspection(row, element, selected)}
    if selected['kind'] == 'document':
        shown['qualification'] = f"{selected['qualification']} {_how_read(rows, selected['id'])}".strip()
        # The same, for the reading pane's kind line and its badge (the design, 18 Oct 2026).
        shown['reading'] = _page_reading(rows, selected['id'])
    return shown


_passage_log = logging.getLogger('nm.passages')
#: What a passage opened by its tag may be (plan AN.39): held law, or a page of a paper the advocate sent.
_PASSAGE_KINDS = ('provision', 'judgment', 'document')


def _saved_passage(chat_id, turn_id, tag, advocate_id, request):
    """One passage a saved answer read, from that answer's own record (P46), and every saved turn of the conversation. From plan
    AN.41 (D68), also one the answer being worked on has read so far, from what it has saved."""
    matter, rows = _read_chat(chat_id, advocate_id, request)
    row = next((item for item in rows if item['turn_id'] == turn_id), None)
    catalogue = (row or {}).get('activities', {}).get('sources') if isinstance((row or {}).get('activities'), dict) else None
    if row is None:
        catalogue = _held_sources(matter, rows, turn_id)
    passage = catalogue.get(tag) if isinstance(catalogue, dict) else None
    if not isinstance(passage, dict) or passage.get('id') != tag or passage.get('kind') not in _PASSAGE_KINDS:
        raise HTTPException(404, 'Saved passage not available.')
    if not _session_current(request, advocate_id):
        raise HTTPException(401, 'not signed in')
    return passage, rows


def _held_sources(matter, rows, turn_id):
    """The sources the turn being worked on has read so far, derived from the steps it saved (D68); None where that turn is not
    being worked on here, or has read nothing yet."""
    held = _held(matter)
    if held is None or held['turn_id'] != turn_id:
        return None
    try:
        context = TurnContext(matter, held['request']['chat_id'], turn_id, held['message'], tuple(rows),
                              documents=tuple(held['documents']), steers=tuple(held.get('steers', ())),
                          added=tuple(held.get('added', ()))).payload()
        activity = activity_of(held, context)
    except (KeyError, TypeError, ValueError):
        return None
    return activity.get('sources') if isinstance(activity, dict) else None


def _passage_title(passage):
    if passage['kind'] == 'provision':
        return statute_title(passage['title'], passage['source_identity'].get('act_id', ''))
    return passage['title']


@app.get('/api/chats/{chat_id}/turns/{turn_id}/passages/{tag}')
def chat_passage(chat_id: str, turn_id: str, tag: str, advocate_id: Advocate, request: Request, response: Response):
    """ANY PASSAGE A SAVED ANSWER READ (plan AN.39, D52-D55): a law that a point of the board rests on, or a page a point stands on,
    opened in the reading pane as a passage the answer cites is - though no paragraph of the answer cites it - from the answer's own
    saved record. It carries no check of a paragraph's use: no paragraph used it."""
    passage, rows = _saved_passage(chat_id, turn_id, tag, advocate_id, request)
    response.headers['Cache-Control'] = 'no-store'
    title = _passage_title(passage)
    shown = {'brain': True, 'id': tag, 'digest': passage['digest'], 'kind': passage['kind'], 'label': title, 'title': title,
             'locator': passage['locator'] or 'Saved passage', 'text': passage['text'],
             # Whether the whole Act or judgment it is part of can be asked for (D53).
             'whole': passage['kind'] != 'document'}
    if 'in_force' in passage:
        shown['in_force'] = passage['in_force']
    if passage['kind'] == 'document':
        shown['qualification'] = _how_read(rows, tag)
        shown['reading'] = _page_reading(rows, tag)
    return shown


#: The run of words that makes a place and not a phrase.
_SAME_PLACE = 12


def _words_stand_together(held, saved):
    """Whether a passage held now is where the passage an answer read stands (plan AN.45, D100): the same words, the shorter inside
    the longer, or - the passage cut since from other bounds - a run of twelve words they share. Words only, so a judgment cut
    again is marked where the answer read it whatever the passages' identities are now."""
    a, b = str(held or '').split(), str(saved or '').split()
    if a == b:
        return bool(a)
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    if len(short) < 3:
        return False
    if len(short) < _SAME_PLACE:
        return any(long[at:at + len(short)] == short for at in range(len(long) - len(short) + 1))
    runs = {tuple(b[at:at + _SAME_PLACE]) for at in range(len(b) - _SAME_PLACE + 1)}
    return any(tuple(a[at:at + _SAME_PLACE]) in runs for at in range(len(a) - _SAME_PLACE + 1))


@app.get('/api/chats/{chat_id}/turns/{turn_id}/passages/{tag}/whole')
def chat_passage_whole(chat_id: str, turn_id: str, tag: str, advocate_id: Advocate, request: Request, response: Response):
    """THE WHOLE ACT OR JUDGMENT A PASSAGE IS PART OF (plan AN.39, D53; owner, 4 Nov 2026: "only the paragraph with reading the whole
    doc act or judgement as optional"), read from the held law by the saved passage's own identity - never by a name or a search -
    each part in stored order with the passage's own marked. Whether the held law has changed since the answer read it is said;
    held law that cannot be read now is said to be unavailable, never replaced by something else."""
    passage, _ = _saved_passage(chat_id, turn_id, tag, advocate_id, request)
    if passage['kind'] == 'document':
        raise HTTPException(404, 'A paper you sent opens whole from its own page.')
    response.headers['Cache-Control'] = 'no-store'
    identity, judgment = passage['source_identity'], passage['kind'] == 'judgment'
    search = application().legal_search
    what = 'judgment' if judgment else 'Act'
    try:
        if search is None:
            raise SearchUnavailable('The held law is not available here')
        read = search.read_judgment(identity['case_id']) if judgment else search.read_act(identity['act_id'])
    except (SearchUnavailable, ValueError) as exc:
        _passage_log.warning('The whole %s of a saved passage could not be read: %s', what, type(exc).__name__)
        raise HTTPException(503, f'The whole {what} could not be read now. The passage itself is as the answer saved it.') from exc
    parts = []
    for _, held in read['paragraphs' if judgment else 'parts']:
        if judgment:
            where = judgment_place(held.get('locator') or held.get('paragraph_num') or held.get('para_no'), held.get('part') or 1)
        else:
            where = provision_label('', str(held.get('section_number') or ''))
        # Plan AN.32 (5 Nov 2026): the passage is marked only where its own words are still held under its identity - an Act
        # corrected since may hold other words under it (a section renumbered), which are never marked as the passage read.
        # Plan AN.45: a judgment cut again since holds the words an answer read in a passage of its own cut, whatever its identity.
        same = (_words_stand_together(held['full_text'], passage.get('text')) if judgment
                else held.get('chunk_id') == identity.get('chunk_id') and held['full_text'] == passage.get('text'))
        parts.append({'locator': where, 'heading': '' if judgment else (held.get('section_title') or ''),
                      'text': held['full_text'], 'here': same})
    return {'kind': passage['kind'], 'title': _passage_title(passage), 'parts': parts,
            'changed': read['corpus_revision'] != identity.get('corpus_revision'),
            'found': any(part['here'] for part in parts)}


def _page_reading(rows, source_id):
    """How a cited page of a document the advocate sent was read, from the saved
    documents: by the AI from a scan or photo (perhaps only partly legible), transcribed
    from a recording, or from the file's own text. None when the page is not found."""
    for row in rows:
        for index, document in enumerate(row.get('documents', ()), 1):
            for page in document['pages']:
                if f"{row['turn_id']}:d{index}p{page['number']}" == source_id:
                    return {'by': 'transcribed' if document.get('recording')
                            else 'ai' if page['read_by'] == 'ai' else 'file',
                            'legible': 'part' if page.get('legible') == 'part' else 'whole'}
    return None


def _how_read(rows, source_id):
    """How a cited page of a document the advocate sent was read, from the saved
    documents (open items round, 15 Oct 2026): what the AI read is marked for checking."""
    reading = _page_reading(rows, source_id)
    if reading is None:
        return ''
    if reading['by'] == 'transcribed':
        return 'Transcribed by AI: check it against the recording.'
    if reading['by'] == 'ai':
        partly = ', partly legible' if reading['legible'] == 'part' else ''
        return f'Read by AI from a scan or photo{partly}: check it against your original.'
    return "Read from the file's own text on this computer."

# PLAN AN.48 (D307; the owner, 18 Nov 2026): the address that answered a request to open a matter saved before conversations, and
# its transcript, is removed. Only the screens deleted under D292 (AN.57) called it, and it only ever said that such a matter could
# not be opened. Those matters' files stay stored, untouched; no address of this server opens one.

def _may_see_the_admin_area(request: Request) -> bool | str:
    """True for an account the server's settings name as an admin (plan AN.46, D117). Nobody signed in is sent to the one sign-in
    ("sign-in"), which brings an admin back here. A signed-in advocate is given the 404 of a name that is not there, so the Admin
    page and its files tell no advocate they exist."""
    try:
        advocate_id = signed_in(request, request.cookies.get("nm_session"), request.cookies.get("nm_device"),
                                request.headers.get("user-agent"))
    except HTTPException:
        return "sign-in"
    return application().admin_level_of(advocate_id) is not None


def _held_page(written: str) -> tuple[str, float | None]:
    """A public page with what NM holds filled in from the library's own records (plan AN.56, piece 56a; D258); as written - saying the
    figures are not available - where the application reads no library or its records cannot be read; and when the records
    that filled it were last written."""
    reader = getattr(application(), "held_law", None)
    held = reader() if reader is not None else None
    return held_pages.filled(written, held), (held or {}).get("changed")


app.include_router(browser_assets_router(
    asset_paths=lambda: application().browser_asset_paths(), root=ROOT,
    gated={name: _may_see_the_admin_area for name in ("admin.html", "admin.css", "admin.js")},
    filled={name: _held_page for name in ("home.html", "what-it-holds.html")}))

# The Admin area (plan AN.46, piece 46g): its routes are given the edge's own sign-in, CSRF and failed-attempt pieces, so there is
# no door in them the rest of the edge does not use. A signed-in advocate who is not named in the settings gets a 404.
app.include_router(admin_router(application=application, signed_in=signed_in, csrf=CsrfProtected,
                                admit_attempt=_admit_auth_attempt, serving=serving_state,
                                send_reset=_send_reset_link_for_an_admin, let_go=_let_go))
