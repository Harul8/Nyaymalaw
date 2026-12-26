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
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response, StreamingResponse
from starlette.requests import ClientDisconnect

from nm import records
from nm.front_door.accounts import LONGEST_SESSION, new_secret
from nm.front_door.cards import H1, H2, H5, H41, H51, H56, H65
from nm.front_door.allowance_cards import H52
from nm.owner_console import H59
from nm.records.cards import H74
from nm.front_door.door import Door
from nm.front_door.presentation import CONTEXT, DOCUMENT
from nm.front_door.email_access import SignedIn
from nm.front_door.words import NOT_TAKEN, not_taken, papers_taken, told
from nm.matter_store.cards import PUT_RIGHT
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.web_page import WORKSPACE

#: A browser takes a cookie with this name only over a secure connection, from this address alone.
SESSION, CHECK = "__Host-nm", "__Host-nm-sign-in"
BROWSER, DEVICE = "__Host-nm-email", "__Host-nm-device"
CLOSURE = "__Host-nm-close"
PAGE_VALUE = "x-nm-page"
READ_VIEW = "x-nm-view"
#: Starting values, from part 2, section 5.
SIGN_IN_SECONDS = 10 * 60
STILL_THERE_SECONDS = 15
ONE_STREAM_SECONDS = 30 * 60
#: Each open stream waits for news in a thread of its own, apart from those that answer everything else.
STREAMS_AT_ONCE = 200

_STATUS = {"access.not_signed_in": 401, "access.not_yours": 404, "access.other_site": 403, "access.signin_failed": 403, "handover.refused": 400,
           "upload.unchecked": 423, "upload.malware": 422, "paper.kind_not_read": 422, "paper.unreadable_now": 422,
           "store.busy": 503, "access.code_refused": 400, "access.password_weak": 400, "access.too_many_tries": 429,
           "access.codes_limit": 429, "access.joining_full": 429, "records.unwritable": 503, "access.terms_changed": 403,
           "access.suspended": 403, "access.allowance_used": 403, "access.keeping_failed": 503}


class DisconnectedResponse(Response):
    """The input transport ended before the command. There is no client to answer."""

    async def __call__(self, scope, receive, send):
        return


def routes(door: Door, stopping: threading.Event) -> APIRouter:
    router = APIRouter(include_in_schema=False)
    streams = anyio.CapacityLimiter(STREAMS_AT_ONCE)

    def answer(request: Request, name: str, bound: float, work: Callable[..., Any], *, signed_in: bool = True, change: bool = False,
               otherwise: Callable[[str], Response] | None = None, need: str | None = "reading") -> Response:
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
                    # Where the account stands, checked again on every request (S24): registering reaches nothing of a matter, and a
                    # changed notice stops new material and continuation but never reading.
                    if need:
                        door.allows(account, need)
                    given = (account,)
                done = work(*given)
                return done if isinstance(done, Response) else JSONResponse(_plain(done))
            except Exception as error:
                code = one.fails(error).code
                if isinstance(error, Failure) and error.kind == "FreshOwnerProof":
                    # DR-044: a password owner enters the password again; a provider's owner signs in again.
                    what = "to inspect operations" if name == "H74 inspect" else "before changing an account"
                    return JSONResponse({"told": f"Sign in again through the designated provider, or enter your password again, {what}.",
                                         "recheck": True}, status_code=403)
                if name == "H2 send" and isinstance(error, Failure) and error.code == "handover.refused":
                    conflict = {
                        "RequestConflict": "This submission conflicts with one already recorded. Check the saved conversation and submit a correction intentionally.",
                        "InboxChanged": "The conversation has changed. Read the latest messages before submitting again.",
                        "ReceiptUnverified": "NM cannot verify this earlier submission. Check the saved conversation before sending more.",
                    }.get(error.kind)
                    if conflict:
                        return JSONResponse({"told": conflict}, status_code=409)
                if name.startswith(("H2 folder_", "H5 folder_")) and isinstance(error, Failure):
                    if error.kind in ("FolderChanged", "RequestConflict"):
                        return JSONResponse({"told": "This folder item has changed. Read the current version before trying again."}, status_code=409)
                    if error.kind == "FolderAssessmentUnavailable":
                        return JSONResponse({"told": "Template assessment is not currently available. Your original has not been saved; retry after clearance."}, status_code=503)
                    if error.kind == "FolderProjection":
                        return JSONResponse({"told": "NM could not approve a safe presentation projection. Separate the general instructions and try again."}, status_code=400)
                if name.startswith("H2 feedback_") and isinstance(error,Failure):
                    if error.kind in ("FeedbackChanged","RequestConflict"):
                        return JSONResponse({"told":"The feedback selection or note changed. Review a new preview before sending."},status_code=409)
                    if error.kind in ("FeedbackProtection","FeedbackSelection","FeedbackUnavailable"):
                        return JSONResponse({"told":"NM could not approve this owner disclosure. Choose a safe selection and note, then preview again."},status_code=400)
                words = told(code)
                if isinstance(error, Failure):
                    # CR-31: a paper that is not taken is told of by its own reason. Of one larger than its card lets in, the card says only
                    # which of its fields did not fit.
                    large = name in ("H2 paper_start", "H2 paper_set_start") and "length" in f"{error.field} {error.problem}"
                    if (why := "PaperLarge" if large else error.kind) in NOT_TAKEN:
                        words = not_taken(why, door.paper_limits, error.numbers)
                return otherwise(code) if otherwise else JSONResponse({"told": words}, status_code=_STATUS.get(code, 500))

    # -------------------------------------------------------------------------------------------------------------- signing in ---

    @router.get("/api/continuity")
    def neutral(request: Request) -> Response:
        response = JSONResponse({"required": door.protected_private})
        if door.protected_private and not request.cookies.get(CONTEXT):
            return _with(response, CONTEXT, new_secret(), 365 * 24 * 60 * 60)
        return response

    @router.post("/api/continuity/{action}")
    async def continuity(request: Request, action: str) -> Response:
        """H62 neutral controls never carry private content or grant a new issuer."""
        if not door.protected_private or request.headers.get("origin") not in door._parts.own_addresses:
            return JSONResponse({"told": told("access.other_site")}, status_code=403)
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return Response(status_code=415)
        if action not in ("register", "retire", "reconcile", "mode", "reveal", "confirm", "drain"):
            return Response(status_code=404)
        raw = await request.body()
        if len(raw) > 2048:
            return Response(status_code=413)

        def control() -> dict[str, Any]:
            try:
                fields = json.loads(raw, object_pairs_hook=_unique_fields)
                if not isinstance(fields, dict):
                    raise ValueError
            except (ValueError, RecursionError):
                raise Failure("handover.refused") from None
            context = request.cookies.get(CONTEXT, "")
            session = request.cookies.get(SESSION)
            required = {"register": {"document"}, "retire": {"document", "generation", "clearance"},
                        "reconcile": {"document", "generation"}, "mode": {"document", "mode"},
                        "reveal": {"document", "delivery"}, "confirm": {"document", "delivery"}, "drain": {"document"}}
            expected = required[action]
            if action == "register" and "confirmation" in fields:
                expected = expected | {"confirmation"}
                if type(fields["confirmation"]) is not bool:
                    raise Failure("handover.refused")
            if set(fields) != expected:
                raise Failure("handover.refused")
            document = fields["document"]
            if action == "register":
                return door.private.register(context, document, session, confirmation=fields.get("confirmation", False))
            if action == "retire":
                return door.private.retire(context, document, fields["generation"], fields["clearance"])
            if action == "reconcile":
                return door.private.reconciled(context, document, fields["generation"])
            if action == "drain":
                member = door.private.member(context, document, session)
                door.private.require_drained(member.account, member)
                return {"ready": True}
            if action == "mode":
                door.private.mode(context, document, session, fields["mode"])
                return {}
            return door.presentation(fields["delivery"], context, document, session, action == "confirm")
        return await run_sync(lambda: answer(request, "H62 " + action, 5, control, signed_in=False))

    def not_signed_in(code: str) -> Response:
        # The page says which of the two it was, and offers the buttons again.
        what = "not-open" if code == "access.joining_full" else "did-not-finish"
        return _without(RedirectResponse(f"{WORKSPACE}?sign-in={what}", status_code=303), CHECK)

    @router.get("/sign-in/return")
    def came_back(request: Request, code: str = "", check: str = "") -> Response:
        provider, _, kept = request.cookies.get(CHECK, "").partition(".")

        if provider.startswith("proof-"):
            def verified() -> Response:
                done = door.security_return(request.cookies.get(SESSION, ""), provider.removeprefix("proof-"), check, kept, code)
                if "page" in done:
                    return _with(RedirectResponse(done["page"], status_code=303), CHECK, f"proof-{done['provider']}.{done['check']}", SIGN_IN_SECONDS)
                if "closure" in done:
                    return _without(_without(RedirectResponse(f"{WORKSPACE}?closure=1", status_code=303), CHECK), SESSION)
                if "deletion" in done:
                    return _without(RedirectResponse(f"{WORKSPACE}?deletion=1", status_code=303), CHECK)
                return _without(RedirectResponse(f"{WORKSPACE}?security=saved", status_code=303), CHECK)
            return answer(request, "H56 return", H56.bound, verified, signed_in=False,
                          otherwise=lambda _: _without(RedirectResponse(f"{WORKSPACE}?security=refused", status_code=303), CHECK))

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
        return answer(request, "H1 sign_out", H1.bound, leave, change=True, need=None)

    @router.get("/legal/notices/{name}/{revision}")
    def notice(request: Request, name: str, revision: int) -> Response:
        def read() -> Response:
            return Response(door.notice(name, revision), media_type="text/plain")
        return answer(request, "H75 notice", H1.bound, read, signed_in=False)

    @router.post("/api/registration/{action}")
    async def registration(request: Request, action: str) -> Response:
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return Response(status_code=415)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 8192:
                return Response(status_code=413)
            raw.extend(chunk)

        def settle(account: str) -> dict[str, Any]:
            try:
                given = json.loads(raw, object_pairs_hook=_unique_fields)
                if not isinstance(given, dict) or set(given) != {"operation", "fields"}:
                    raise ValueError
            except (ValueError, RecursionError):
                raise Failure("handover.refused") from None
            with door.command(request.cookies[SESSION], account):
                restricted = door.restricted(request.cookies[SESSION])
                if restricted and action != "edit":
                    raise Failure("access.suspended")
                done = door.register(account=account, action=action, **given)
                return {"standing": door.restricted_profile(done["standing"])} if restricted else done
        if action not in ("register", "accept", "edit"):
            return Response(status_code=404)
        return await run_sync(lambda: answer(request, "H51 settle", H51.bound, settle, change=True, need=None))

    @router.post("/api/deletion/{action}")
    async def deletion(request: Request, action: str) -> Response:
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return Response(status_code=415)
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > 8192:
                return Response(status_code=413)
            data.extend(chunk)
        handlers = {"prepare": door.delete_prepare, "confirm": door.delete_confirm,
                    "cancel": door.delete_cancel, "status": door.delete_status, "pending": door.delete_pending}
        if action not in handlers:
            return Response(status_code=404)

        def enact(account: str) -> dict[str, Any]:
            try:
                fields = json.loads(data, object_pairs_hook=_unique_fields)
                if not isinstance(fields, dict) or set(fields) & {"account", "session", "browser"}:
                    raise ValueError()
            except (ValueError, RecursionError):
                raise Failure("handover.refused") from None
            session = request.cookies[SESSION]
            with door.command(session, account):
                if action == "confirm" and door.protected_private:
                    member = door.private.member(request.cookies.get(CONTEXT, ""), request.headers.get(DOCUMENT, ""), session)
                    return door.confirm_private_deletion(member, account=account, session=session, **fields)
                return handlers[action](account=account, session=session, **fields)
        return await run_sync(lambda: answer(request, "H85 " + action, 30, enact, change=True))

    @router.get("/api/closure/status")
    def closure_status(request: Request) -> Response:
        operation, _, token = request.cookies.get(CLOSURE, "").partition(".")
        return answer(request, "H41 status", H41.bound, lambda: door.closure_status(operation=operation, token=token), signed_in=False)

    @router.post("/api/closure/{action}")
    async def closure(request: Request, action: str) -> Response:
        if action not in ("prepare", "cancel"):
            return Response(status_code=404)
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return Response(status_code=415)
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > 8192:
                return Response(status_code=413)
            data.extend(chunk)

        def enact(account):
            try:
                fields = json.loads(data, object_pairs_hook=_unique_fields)
                expected = {"operation"} if action == "prepare" else {"operation","challenge"}
                if not isinstance(fields,dict) or set(fields) != expected:
                    raise ValueError()
            except (ValueError, RecursionError):
                raise Failure("handover.refused") from None
            session = request.cookies[SESSION]
            if action == "prepare":
                result = door.closure_prepare(account=account, session=session, **fields)
                token = result.pop("token")
                return _with(JSONResponse(result), CLOSURE, fields["operation"]+"."+token, 30*24*60*60)
            return _without(JSONResponse(door.closure_cancel(account=account, session=session, **fields)), CLOSURE)
        return await run_sync(lambda: answer(request, "H41 "+action, H41.bound, enact, change=True, need=None))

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
            if not door.restricted(session) and door.paper_evaluator(account):
                mode["paper_evaluation"] = papers_taken(door.paper_limits)
                if door.papers_live:
                    mode["papers_live"] = True
            return {"signed_in": True, **door.for_the_page(session, account), **mode}
        return answer(request, "H1 session", H1.bound, look, signed_in=False)

    @router.get("/api/allowance")
    def allowance_balance(request: Request) -> Response:
        return answer(request, "H52 balance", H52.bound, door.balance)

    @router.get("/api/faults/notices")
    def fault_notices(request: Request):
        return answer(request,"H88 fault_entry",10,lambda _:door.fault_notices(request.cookies[SESSION],request.cookies.get(CONTEXT,""),request.headers.get(DOCUMENT,"")))

    @router.post("/api/faults/{action}")
    async def fault_response(request:Request,action:str):
        if action not in ("ack","correct"):
            return Response(status_code=404)
        try:
            fields=await request.json()
        except ValueError as error:
            records.record_failure(error,part="front door",step="H67 fault_ack")
            return Response(status_code=400)
        expected={"notice","revision","digest"}|({"challenge","operation"} if action=="ack" else set())
        if not isinstance(fields,dict) or set(fields)!=expected:
            return Response(status_code=400)
        def apply(_):
            method=door.fault_acknowledge if action=="ack" else door.fault_correct
            return method(request.cookies[SESSION],request.cookies.get(CONTEXT,""),request.headers.get(DOCUMENT,""),fields)
        return await run_sync(lambda:answer(request,"H67 fault_ack" if action=="ack" else "H66 fault_correct",30,apply,change=True,need="reading"))

    @router.post("/api/owner/faults/{action}")
    async def fault_owner_change(request:Request,action:str):
        if action not in ("withdraw","classify"):
            return Response(status_code=404)
        try:
            fields=await request.json()
        except ValueError as error:
            records.record_failure(error,part="front door",step="H87 withdraw")
            return Response(status_code=400)
        expected={"expected","operation"}|({"selector","reason","harm"} if action=="withdraw" else {"fault","effect"})
        allowed=expected|({"successor","repair_proof"} if action=="classify" else set())
        if not isinstance(fields,dict) or not expected<=fields.keys() or set(fields)-allowed:
            return Response(status_code=400)
        return await run_sync(lambda:answer(request,"H87 "+action,10,
            lambda _:door.fault_owner_change(request.cookies[SESSION],request.cookies.get(CONTEXT,""),request.headers.get(DOCUMENT,""),action,fields),change=True))

    @router.get("/api/owner/faults/{fault}/{purpose}")
    def fault_owner_status(request:Request,fault:str,purpose:str,cursor:str|None=None):
        if purpose not in ("status","contacts"):
            return Response(status_code=404)
        return answer(request,"H89 fault_owner_status",30,lambda _:door.fault_owner_status(
            request.cookies[SESSION],request.cookies.get(CONTEXT,""),request.headers.get(DOCUMENT,""),fault,purpose=="contacts",cursor))

    @router.get("/api/owner/panel/{panel}")
    def owner_panel(request: Request, panel: str) -> Response:
        return answer(request,"H58 panel",10,lambda _: door.owner_panel(request.cookies[SESSION],request.cookies.get(CONTEXT,""),request.headers.get(DOCUMENT,""),panel))

    @router.get("/api/owner/feedback/{feedback}")
    def owner_feedback(request: Request, feedback: str) -> Response:
        return answer(request,"H13 feedback_read",5,lambda _: door.owner_feedback(request.cookies[SESSION],request.cookies.get(CONTEXT,""),request.headers.get(DOCUMENT,""),feedback))

    @router.get("/api/owner/accounts")
    def owner_accounts(request: Request) -> Response:
        return answer(request, "H59 overview", H59.bound, lambda _: door.owner_overview(request.cookies[SESSION],request.cookies.get(CONTEXT,""),request.headers.get(DOCUMENT,"")))

    @router.get("/api/owner/operations")
    def owner_operations(request: Request) -> Response:
        return answer(request, "H74 inspect", H74.bound, lambda _: door.owner_operations(request.cookies[SESSION],request.cookies.get(CONTEXT,""),request.headers.get(DOCUMENT,"")))

    @router.post("/api/owner/accounts")
    async def owner_adjust(request: Request) -> Response:
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return Response(status_code=415)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 8192:
                return Response(status_code=413)
            raw.extend(chunk)

        def apply(account: str) -> dict[str, Any]:
            try:
                fields = json.loads(raw, object_pairs_hook=_unique_fields)
                required = {"target", "operation", "expected", "action", "reason", "amount", "begins", "ends"}
                if not isinstance(fields, dict) or not required.issubset(fields) or set(fields) - (required | {"unit"}):
                    raise ValueError
            except (ValueError, RecursionError):
                raise Failure("handover.refused") from None
            return door.owner_adjust(request.cookies[SESSION],account,request.cookies.get(CONTEXT,""),request.headers.get(DOCUMENT,""),fields)
        return await run_sync(lambda: answer(request, "H59 adjust", H59.bound, apply, change=True))

    @router.post("/api/owner/settings")
    async def owner_settings(request: Request) -> Response:
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return Response(status_code=415)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 8192:
                return Response(status_code=413)
            raw.extend(chunk)

        def apply(account: str) -> dict[str, Any]:
            try:
                fields = json.loads(raw, object_pairs_hook=_unique_fields)
                if not isinstance(fields, dict) or set(fields) != {"operation", "expected", "action", "reason", "amount"}:
                    raise ValueError
            except (ValueError, RecursionError):
                raise Failure("handover.refused") from None
            return door.owner_settings(request.cookies[SESSION],account,request.cookies.get(CONTEXT,""),request.headers.get(DOCUMENT,""),fields)
        return await run_sync(lambda: answer(request, "H59 settings", H59.bound, apply, change=True))

    async def _small_json(request: Request, names: set[str]) -> dict[str, Any]:
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            raise Failure("handover.refused")
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 4096:
                raise Failure("handover.refused")
            raw.extend(chunk)
        try:
            fields = json.loads(raw, object_pairs_hook=_unique_fields)
        except (ValueError, RecursionError):
            raise Failure("handover.refused") from None
        if not isinstance(fields, dict) or set(fields) != names or not all(isinstance(value, str) for value in fields.values()):
            raise Failure("handover.refused")
        return fields

    @router.post("/api/owner/dollars")
    async def owner_dollars(request: Request) -> Response:
        """DR-044: the retired Admin area's dollar allowance, given from the console."""
        try:
            fields = await _small_json(request, {"target", "dollars", "reason"})
        except Failure as error:
            records.record_failure(error, part="front door", step="H59 dollars")
            return Response(status_code=400)
        return await run_sync(lambda: answer(request, "H59 dollars", H59.bound, lambda account: door.owner_dollars(
            request.cookies[SESSION], account, request.cookies.get(CONTEXT, ""), request.headers.get(DOCUMENT, ""), fields), change=True))

    @router.post("/api/owner/recheck")
    async def owner_recheck(request: Request) -> Response:
        """DR-044: the owner's password again, so that console changes are allowed for ten minutes."""
        try:
            fields = await _small_json(request, {"password"})
        except Failure as error:
            records.record_failure(error, part="front door", step="H59 recheck")
            return Response(status_code=400)
        network = request.client.host if request.client else ""
        return await run_sync(lambda: answer(request, "H59 recheck", 30, lambda _: door.owner_recheck(
            request.cookies[SESSION], fields["password"], network), change=True))

    @router.get("/api/account-security")
    def security_overview(request: Request) -> Response:
        return answer(request, "H56 overview", H56.bound,
                      lambda account: door.security_overview(account, request.cookies[SESSION]), need=None)

    @router.post("/api/account-security")
    async def security_request(request: Request) -> Response:
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return Response(status_code=415)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 8192:
                return Response(status_code=413)
            raw.extend(chunk)

        def change(account: str) -> Response:
            try:
                given = json.loads(raw, object_pairs_hook=_unique_fields)
                if not isinstance(given, dict) or set(given) - {"operation", "expected", "action", "fields", "password", "proof_provider"}:
                    raise ValueError
                if not {"operation", "expected", "action", "fields"}.issubset(given):
                    raise ValueError
            except (ValueError, RecursionError):
                raise Failure("handover.refused") from None
            done = door.security_request(account=account, session=request.cookies[SESSION], network=request.client.host if request.client else "", **given)
            if "page" in done:
                response = JSONResponse({"page": done["page"]})
                return _with(response, CHECK, f"proof-{done['provider']}.{done['check']}", SIGN_IN_SECONDS)
            permitted = None
            if done.get("binding") and door.protected_private:
                permitted = door.private.member(request.cookies.get(CONTEXT, ""), request.headers.get(DOCUMENT, ""), request.cookies[SESSION])
            done = door.confirm_fresh_proof(account, request.cookies[SESSION], done, permitted)
            if "closure" in done:
                return _without(JSONResponse(done, headers={"x-nm-terminal-receipt": "closure"}), SESSION)
            return JSONResponse(done)
        return await run_sync(lambda: answer(request, "H56 request", H56.bound, change, change=True, need=None))

    @router.post("/api/email-access/{action}")
    async def email_access(request: Request, action: str) -> Response:
        access = door.email_access()
        if access is None or action not in {"sign-in", "register"}:
            return JSONResponse({"told": told("access.not_yours")}, status_code=404)
        with records.step("H1 email_access", part="front door", bound=30, belongs_to=identifiers.new("request")) as one:
            try:
                browser = request.cookies.get(BROWSER, "")
                if not browser:
                    raise Failure("access.other_site")
                door.from_our_page(browser, request.headers.get("origin"), request.headers.get(PAGE_VALUE))
                given = await _email_fields(request)
                address, password = (given.get(name, "") for name in ("email", "password"))
                network = request.client.host if request.client else ""
                if action == "register":
                    await run_sync(access.register, address, password, given.get("password_again", ""), network)
                    return JSONResponse({"told": "Your account is ready. Sign in with your email address and password."}, status_code=201)
                done = await run_sync(access.sign_in, address, password, "", network, browser)
                return _email_signed_in(done)
            except ClientDisconnect:
                one.fails(Failure("handover.refused"))
                return DisconnectedResponse()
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

    @router.get("/api/folder")
    def folder_list(request: Request) -> Response:
        return answer(request, "H5 folder_list", H5.bound, lambda account: door.folder_list(account=account))

    @router.get("/api/folder/{item}")
    def folder_read(request: Request, item: str, expected: int) -> Response:
        return answer(request, "H5 folder_read", H5.bound,
                      lambda account: door.folder_read(account=account, item=item, expected=expected))

    @router.post("/api/folder/{action}")
    async def folder_change(request: Request, action: str) -> Response:
        if action not in ("save", "remove"):
            return Response(status_code=404)
        if request.headers.get("content-type", "").split(";", 1)[0] != "application/json":
            return Response(status_code=415)
        data = bytearray()
        async for part in request.stream():
            if len(data) + len(part) > 100000:
                return Response(status_code=413)
            data.extend(part)

        def change(account):
            try:
                given = json.loads(data, object_pairs_hook=_unique_fields)
                if not isinstance(given, dict) or "account" in given:
                    raise ValueError
                for value in given.values():
                    if isinstance(value, str):
                        value.encode("utf-8")
            except (ValueError, UnicodeError, RecursionError):
                raise Failure("handover.refused") from None
            session = request.cookies[SESSION]
            with door.command(session, account):
                door.allows(account, need)
                result = getattr(door, "folder_" + action)(account=account, **given)
                if door.who(session) != account:
                    raise Failure("access.not_signed_in")
                return result
        need = "new" if action == "save" else "reading"
        return await run_sync(lambda: answer(request, "H2 folder_" + action, 30, change, change=True, need=need))

    @router.get("/api/view")
    def current_view(request: Request, position: bool = False) -> Response:
        return answer(request, "H2 view_current", H2.bound,
                      lambda account: door.view_current(request.cookies[SESSION], account, request.headers.get(READ_VIEW), position))

    @router.post("/api/view")
    async def open_view(request: Request) -> Response:
        raw = await request.body()

        def open_scope(account: str):
            session = request.cookies[SESSION]
            try:
                fields = json.loads(raw, object_pairs_hook=_unique_fields)
                if not isinstance(fields, dict):
                    raise ValueError
            except (ValueError, RecursionError):
                raise Failure("handover.refused") from None
            with door.command(session, account):
                return door.view_open(session, account, fields)
        return await run_sync(lambda: answer(request, "H2 view_open", H2.bound, open_scope, change=True))

    @router.post("/api/papers/{action}")
    async def paper_command(request: Request, action: str) -> Response:
        data = bytearray()
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return Response(status_code=415)
        async for chunk in request.stream():
            # DR-046: one piece of a paper is 512 KiB, which is about 700 KB written in base64, with room for the rest of the request.
            if len(data) + len(chunk) > (720_000 if action == "part" else 8192):
                return Response(status_code=413)
            data.extend(chunk)

        def act(account: str) -> dict[str, Any]:
            session = request.cookies[SESSION]
            try:
                fields = json.loads(data, object_pairs_hook=_unique_fields)
                if not isinstance(fields, dict) or fields.keys() & {"account", "binding", "browser"}:
                    raise ValueError
                for value in fields.values():
                    if isinstance(value, str):
                        value.encode("utf-8")
            except (ValueError, UnicodeError, RecursionError):
                raise Failure("handover.refused") from None
            fields = door.view_fields(session, fields)
            fields["binding"] = fields["view"]
            with door.command(session, account):
                door.allows(account, need)
                door.check_view(account, fields)
                saved = door.paper("paper_" + action, account, fields)
                if door.who(session) != account or not door.paper_evaluator(account):
                    raise Failure("access.not_signed_in")
                return {**saved, "request": fields["request"]}

        if action not in {"start", "part", "finalise", "cancel", "submit", "set_start", "set_cancel", "set_submit", "dictate", "wait"}:
            return Response(status_code=404)
        step = "H53 paper_dictate" if action == "dictate" else "H2 paper_" + action
        # New material: a changed notice holds it. Cancelling what was staged takes nothing in.
        need = "reading" if action in ("cancel", "set_cancel") else "new"
        return await run_sync(lambda: answer(request, step, H2.bound, act, change=True, need=need))

    @router.get("/api/papers/{matter}")
    def paper_evidence(request: Request, matter: str) -> Response:
        def read(account: str) -> dict[str, Any]:
            session = request.cookies[SESSION]
            scope = door.read_scope(session, account, matter, request.headers.get(READ_VIEW))
            result = door.paper("paper_pages", account, {key: value for key, value in scope.items() if key != "account"})
            door.verify_read(session, scope)
            if not door.paper_evaluator(account):
                raise Failure("access.not_signed_in")
            return result
        return answer(request, "H65 paper_pages", H65.bound, read)

    @router.post("/api/messages")
    async def send(request: Request) -> Response:
        raw = await request.body()

        def submit(account: str) -> dict[str, Any]:
            try:
                given = json.loads(raw, object_pairs_hook=_unique_fields)
                if not isinstance(given, dict):
                    raise ValueError
                for value in given.values():
                    if isinstance(value, str):
                        value.encode("utf-8")
            except (ValueError, UnicodeError, RecursionError):
                raise Failure("handover.refused") from None
            session = request.cookies[SESSION]
            given = door.view_fields(session, given)
            with door.command(session, account):
                door.allows(account, "new")
                saved = door.send(**{**given, "account": account})
                # A receipt never grants a session that has been withdrawn meanwhile.
                if door.who(session) != account:
                    raise Failure("access.not_signed_in")
                return saved

        return await run_sync(lambda: answer(request, "H2 send", H2.bound, submit, change=True, need="new"))

    @router.post("/api/control")
    async def control(request: Request) -> Response:
        raw = await request.body()

        def enact(account: str) -> dict[str, Any]:
            try:
                fields = json.loads(raw, object_pairs_hook=_unique_fields)
                if not isinstance(fields, dict) or "account" in fields:
                    raise ValueError
            except (ValueError, RecursionError):
                raise Failure("handover.refused") from None
            session = request.cookies[SESSION]
            fields = door.view_fields(session, fields)
            # Stop is always allowed; continuing paused work waits for the current notices (FR-70.3).
            with door.command(session, account):
                if fields.get("action") != "stop":
                    door.allows(account, "new")
                door.check_view(account, fields)
                return door.control(account=account, **fields)

        return await run_sync(lambda: answer(request, "H2 control", H2.bound, enact, change=True))

    @router.get("/api/matters")
    def matters(request: Request) -> Response:
        def read(account):
            found = door.matters(account=account)
            if door.who(request.cookies.get(SESSION)) != account:
                raise Failure("access.not_signed_in")
            return found
        return answer(request, "H65 list", H65.bound, read)

    @router.get("/api/matters/{matter}")
    def open_one(request: Request, matter: str, after: int = 0) -> Response:
        def read(account):
            session = request.cookies[SESSION]
            scope = door.read_scope(session, account, matter, request.headers.get(READ_VIEW))
            found = door.present(**scope, after=after)
            door.verify_read(session, scope)
            return found
        return answer(request, "H65 open", H65.bound, read)

    @router.post("/api/matters/{matter}/export")
    async def render_file(request: Request, matter: str) -> Response:
        if request.headers.get("content-type", "").split(";",1)[0] != "application/json":
            return Response(status_code=415)
        data = bytearray()
        async for part in request.stream():
            if len(data)+len(part)>4096:
                return Response(status_code=413)
            data.extend(part)
        def render(account):
            try:
                given = json.loads(data,object_pairs_hook=_unique_fields)
                if not isinstance(given,dict) or set(given)!={"version","view","number","format"}:
                    raise ValueError
            except (ValueError,RecursionError):
                raise Failure("handover.refused") from None
            session = request.cookies[SESSION]
            selected = door.view_fields(session,given)
            scope = door.read_scope(session,account,matter,selected["view"])
            guard = door.private_guard(request.cookies.get(CONTEXT,""),request.headers.get(DOCUMENT,""),session,True,matter,True,
                                       export_issue=True)
            if guard.view != scope["view"]:
                raise Failure("access.not_yours")
            result = door.export_file(account=account,matter=matter,**selected,caution=guard.caution)
            door.verify_read(session,scope)
            return result
        return await run_sync(lambda: answer(request,"H2 export",60,render,change=True,need="reading"))

    @router.post("/api/matters/{matter}/entries/{number}/acknowledge")
    async def acknowledge(request: Request, matter: str, number: int) -> Response:
        """DR-047: the advocate has read a draft's open faults."""
        if request.headers.get("content-type", "").split(";",1)[0] != "application/json":
            return Response(status_code=415)
        raw = bytearray()
        async for part in request.stream():
            if len(raw)+len(part)>4096:
                return Response(status_code=413)
            raw.extend(part)
        def apply(account):
            try:
                given = json.loads(raw,object_pairs_hook=_unique_fields)
                if not isinstance(given,dict) or set(given)!={"version","view"}:
                    raise ValueError
            except (ValueError,RecursionError):
                raise Failure("handover.refused") from None
            session = request.cookies[SESSION]
            scoped = door.view_fields(session,given)
            door.verify_read(session,dict(account=account,matter=matter,browser=scoped["browser"],view=scoped["view"]))
            return door.acknowledge(account=account,matter=matter,number=number,**scoped)
        return await run_sync(lambda: answer(request,"H2 acknowledge",5,apply,change=True,need="new"))

    @router.post("/api/matters/{matter}/papers/{entry}")
    async def correct_paper(request: Request, matter: str, entry: int) -> Response:
        """CR-28: the advocate puts right what the list says of a paper."""
        if request.headers.get("content-type", "").split(";",1)[0] != "application/json":
            return Response(status_code=415)
        raw = bytearray()
        async for part in request.stream():
            if len(raw)+len(part)>8192:
                return Response(status_code=413)
            raw.extend(part)
        def apply(account):
            try:
                given = json.loads(raw,object_pairs_hook=_unique_fields)
                if not isinstance(given,dict) or not {"version","view"}<given.keys()<={"version","view",*PUT_RIGHT}:
                    raise ValueError
                for value in given.values():
                    if isinstance(value,str):
                        value.encode("utf-8")
            except (ValueError,UnicodeError,RecursionError):
                raise Failure("handover.refused") from None
            session = request.cookies[SESSION]
            scoped = door.view_fields(session,given)
            door.verify_read(session,dict(account=account,matter=matter,browser=scoped["browser"],view=scoped["view"]))
            return door.correct_paper(account=account,matter=matter,entry=entry,**scoped)
        return await run_sync(lambda: answer(request,"H2 correct_paper",5,apply,change=True,need="new"))

    @router.get("/api/matters/{matter}/feedback/source")
    def feedback_source(request: Request, matter: str, entry: str) -> Response:
        def read(account):
            scope = door.read_scope(request.cookies[SESSION],account,matter,request.headers.get(READ_VIEW))
            return door.feedback_source(**scope,entry=entry)
        return answer(request,"H8 feedback_source",1,read)

    @router.post("/api/matters/{matter}/feedback/{action}")
    async def matter_feedback(request: Request, matter: str, action: str) -> Response:
        if action not in ("preview","commit"):
            return Response(status_code=404)
        if request.headers.get("content-type", "").split(";",1)[0] != "application/json":
            return Response(status_code=415)
        raw = bytearray()
        async for part in request.stream():
            if len(raw)+len(part)>96000:
                return Response(status_code=413)
            raw.extend(part)
        def apply(account):
            try:
                given = json.loads(raw,object_pairs_hook=_unique_fields)
                expected = {"version","view","entry","selection","mark","note"}
                if action == "commit":
                    expected |= {"feedback","digest","operation"}
                if not isinstance(given,dict) or set(given)!=expected:
                    raise ValueError
            except (ValueError,RecursionError):
                raise Failure("handover.refused") from None
            session = request.cookies[SESSION]
            scoped = door.view_fields(session,given)
            door.verify_read(session,dict(account=account,matter=matter,browser=scoped["browser"],view=scoped["view"]))
            if action == "commit":
                return door.confirm_feedback(session,account,matter,scoped)
            return door.feedback_preview(account=account,matter=matter,**scoped)
        return await run_sync(lambda: answer(request,"H2 feedback_"+action,30,apply,change=True,need="new"))

    @router.get("/api/matters/{matter}/entries/{number}/sources/{source}")
    def passage(request: Request, matter: str, number: int, source: int) -> Response:
        def read(account):
            session = request.cookies[SESSION]
            scope = door.read_scope(session, account, matter, request.headers.get(READ_VIEW))
            found = door.passage(**scope, number=number, source=source)
            door.verify_read(session, scope)
            return found
        return answer(request, "H65 passage", H65.bound, read)

    @router.get("/api/matters/{matter}/progress")
    async def progress(request: Request, matter: str, after: int = 0) -> Response:
        """The current admitted view receives status only, never matter words."""
        last = request.headers.get("last-event-id", "")
        after = int(last) if last.isdecimal() and len(last) <= 19 else after
        session = request.cookies.get(SESSION)
        scope = None

        def look(since: int, wait: int) -> dict[str, Any]:
            if door.who(session) != scope["account"]:
                raise Failure("access.not_signed_in")
            found = door.follow(**scope, after=since, wait=wait)
            if door.who(session) != scope["account"]:
                raise Failure("access.not_signed_in")
            if found["last"] != since:
                door.verify_read(session, scope)
            return found

        def first(account: str) -> Response:
            nonlocal scope
            scope = door.stream_scope(session, account, matter)
            look(after, 0)
            return Response()
        refused = await run_sync(lambda: answer(request, "H5 follow", H5.bound, first))
        if refused.status_code != 200:
            return refused

        async def news() -> AsyncIterator[str]:
            since, until = after, clock.running_seconds() + ONE_STREAM_SECONDS
            yield "retry: 1000\n\n"
            while not stopping.is_set() and clock.running_seconds() < until:
                found = await run_sync(_or_none, look, since, limiter=streams, abandon_on_cancel=True)
                if found is None:
                    yield "event: closed\ndata: {}\n\n"
                    return
                yield f"id: {found['last']}\ndata: {json.dumps(_plain(found), ensure_ascii=False)}\n\n" if found["last"] != since else ": still here\n\n"
                since = found["last"]
        return StreamingResponse(news(), media_type="text/event-stream")

    return router


def _or_none(look: Callable[[int, int], dict[str, Any]], since: int) -> dict[str, Any] | None:
    try:
        return look(since, STILL_THERE_SECONDS)
    except Exception as error:
        # A withdrawn view ends its stream just as a refused initial request does.
        with records.look("H5 follow", part="front door") as one:
            one.fails(error)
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


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields = {}
    for field, value in pairs:
        if field in fields:
            raise ValueError("duplicate field")
        fields[field] = value
    return fields


async def _email_fields(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/json":
        raise Failure("handover.refused", kind="EmailAccessForm")
    body = bytearray()
    async for piece in request.stream():
        if len(body) + len(piece) > 8192:
            raise Failure("handover.refused", kind="EmailAccessForm")
        body.extend(piece)
    try:
        given = json.loads(body, object_pairs_hook=_unique_fields)
        if not isinstance(given, dict):
            raise ValueError
        lengths = {"email": 254, "password": 256, "password_again": 256}
        if any(name not in lengths or not isinstance(value, str) or len(value) > lengths[name] for name, value in given.items()):
            raise ValueError
        for value in given.values():
            value.encode()
    except (UnicodeError, ValueError, RecursionError):
        raise Failure("handover.refused", kind="EmailAccessForm") from None
    return given


def _email_signed_in(done: SignedIn) -> Response:
    response = JSONResponse({"signed_in": True, "password_changed": done.changed})
    _with(response, SESSION, done.session, round(LONGEST_SESSION.total_seconds()))
    _without(response, DEVICE)
    return _without(response, BROWSER)
