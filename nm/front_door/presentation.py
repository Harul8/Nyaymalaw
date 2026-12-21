"""Actual ASGI first-write gate for the authorised private response (S43).

The synthetic Positions witness is committed before the short exclusion.
A successful framework response object alone never earns transfer credit.
"""
from __future__ import annotations

import asyncio
import json
import re
from contextlib import nullcontext

import anyio
from starlette.requests import Request
from starlette.responses import JSONResponse

from nm import records
from nm.front_door.words import told
from nm.shared import identifiers
from nm.shared.failures import Failure

CONTEXT = "__Host-nm-private"
DOCUMENT = "x-nm-document"
DELIVERY = b"x-nm-delivery"
_MATTER_PATH = re.compile(r"^/api/(?:matters|papers)/(matter-[23456789abcdefghijkmnpqrstuvwxyz]{16})(?:/|$)")
_MATTER_ENDPOINTS = ("/api/matters", "/api/papers", "/api/messages", "/api/control", "/api/view", "/api/folder")
_SAFE = {"told": "Private work is waiting for current authority. Return to the earlier view and retry after clearance."}
_AUTHORITY_HOLD = {"x-nm-private-hold": "authority"}

def held_reason(error):
    if isinstance(error, Failure) and error.kind == "DeclarationUnavailable":
        return {"told": "NM could not confirm the current lawyer declaration. Your delivery is waiting. Retry after it is confirmed."}
    return _SAFE


def rendition(path: str, body: bytes, stream: bool = False) -> dict:
    """Reconstructible references and versions, never a copy of matter words."""
    payload = json.loads(body.decode("utf-8").split("\n", 1)[1].removeprefix("data: ") if stream else body)
    if not isinstance(payload, dict):
        raise Failure("handover.refused")
    found = {"channel": path}
    for field in ("last", "revision", "entry_last", "matter", "number", "edition", "request", "paper", "entry", "turn", "root", "rendition", "projection", "digest", "format", "feedback"):
        if field in payload and not (field == "projection" and isinstance(payload[field],dict)):
            found[field] = payload[field]
    if "entries" in payload:
        found["entries"] = [one["number"] for one in payload["entries"]]
    if "matters" in payload:
        found["matters"] = [one["matter"] for one in payload["matters"]]
    if "papers" in payload:
        found["papers"] = [one if isinstance(one, str) else {"paper": one["paper"], "anchors": [page["anchor"] for page in one["pages"]]} for one in payload["papers"]]
    if "original" in payload:
        found["original"] = payload["original"]["anchor"]
    if payload.get("comparison_scope"):
        found["standing"]={"state":"complete","work":payload["entry"],"entries":payload["comparison_scope"]}
    if "standing" in payload:
        standing=payload["standing"]
        points=standing.get("points",[])
        found["standing"]={"state":standing["state"],
                           "entries":sorted({int(label[1:]) for label in standing.get("scope",[])}|
                                            {int(point["entry"][1:]) for point in points}),
                           "sources":sorted({source["label"] for point in points for source in point.get("sources",[])})}
        for name in ("work","edition"):
            if name in standing:
                found["standing"][name]=standing[name]
    if "board" in payload:
        board = payload["board"]
        found["board"] = {"intent": board["intent"]["number"],
                          "questions": [one["number"] for one in board["questions"]],
                          "work": [one["number"] for one in board["work"]],
                          "issues": [one["reply"] for one in board["issues"]],
                          "situation": board.get("situation", {}).get("reply"),
                          "gaps": [one["anchor"] for one in board["gaps"]]}
    if path.startswith("/api/folder"):
        items = payload.get("items") or ([payload] if "item" in payload else [])
        found["folder_items"] = [{"item": one["item"], "revision": one["revision"]} for one in items]
    return found


class PrivateBoundary:
    def __init__(self, inner, door):
        self.inner, self.door = inner, door
        self._writes = asyncio.Lock()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not self.door.protected_private:
            return await self.inner(scope, receive, send)
        path = scope["path"]
        if not path.startswith("/api/") or path == "/api/closure/status" or path.startswith(("/api/continuity", "/api/email-access/")):
            return await self.inner(scope, receive, send)
        request = Request(scope)
        session = request.cookies.get("__Host-nm")
        if self.door._parts.accounts.who(session) is None:
            if path == "/api/me":
                return await self.inner(scope, receive, send)
            return await JSONResponse({"told": told("access.not_signed_in")}, status_code=401)(scope, receive, send)
        context, document = request.cookies.get(CONTEXT, ""), request.headers.get(DOCUMENT, "")
        matter_issue = path.startswith(_MATTER_ENDPOINTS)
        folder_issue = path.startswith("/api/folder")
        export_issue = path.endswith("/export") and path.startswith("/api/matters/")
        selected = _MATTER_PATH.match(path)
        matter = selected[1] if selected else None
        declaration_required = bool(matter and not path.endswith("/progress"))
        owner_panel = path.removeprefix("/api/owner/panel/") if path.startswith("/api/owner/panel/") else {
            "/api/owner/accounts":"accounts","/api/owner/operations":"today","/api/owner/settings":"settings"}.get(path)
        feedback = path.removeprefix("/api/owner/feedback/") if path.startswith("/api/owner/feedback/") else None
        if path.startswith("/api/owner/faults"):
            owner_panel="settings"
        # The owner's password check (DR-044) is what makes a stale owner session fresh again, so it needs only a current one.
        owner_kind = ("current" if (owner_panel=="accounts" and scope["method"]=="GET") or path=="/api/owner/recheck" else "fresh") \
            if path.startswith("/api/owner/") else None
        fault_notice=path.startswith("/api/faults/")

        def current(candidate=None):
            return self.door.private_guard(context, document, session, matter_issue, matter, declaration_required, owner_kind, folder_issue, export_issue, feedback, owner_panel,fault_notice,candidate)

        # Listing deletion status uses POST for the page proof, but is a read.
        is_read = scope["method"] == "GET" or (scope["method"] == "POST" and path == "/api/deletion/pending")

        def retry_projection(earlier, later):
            # A stale metadata read during a same-document mode switch has
            # no authority to transmit its old bytes, but can be read anew.
            return earlier.same_authority(later) or (is_read and not matter_issue
                                                    and earlier.differs_only_in_mode(later))

        try:
            admitted = await anyio.to_thread.run_sync(current)
        except (Failure, ValueError) as error:
            records.record_failure(error, part="front door", step="H62 register")
            if isinstance(error, Failure):
                if error.code == "access.not_signed_in":
                    return await JSONResponse({"told": told(error.code)}, status_code=401)(scope, receive, send)
                if error.code in ("access.terms_changed", "access.suspended"):
                    return await JSONResponse({"told": told(error.code)}, status_code=403)(scope, receive, send)
                if error.kind == "NotOwner":
                    return await JSONResponse({"told": told("access.not_yours")}, status_code=404)(scope, receive, send)
                if error.kind == "FreshOwnerProof":
                    words = ("Sign in again through the designated provider, or enter your password again, to inspect operations."
                             if owner_panel == "today" else
                             "Sign in again through the designated provider, or enter your password again, before changing an account.")
                    return await JSONResponse({"told": words, "recheck": True}, status_code=403)(scope, receive, send)
                if error.kind == "PrivateScopeNotFound":
                    return await JSONResponse({"told": told("access.not_yours")}, status_code=404)(scope, receive, send)
                if error.kind == "PrivateModeChanged":
                    return await JSONResponse({"told": "The projection changed. Read its current position again.", "retry": "fresh"}, status_code=409)(scope, receive, send)
                if error.kind == "PrivateScopeUnavailable":
                    return await JSONResponse({"told": told("store.busy")}, status_code=503)(scope, receive, send)
            return await JSONResponse(held_reason(error), status_code=423, headers=_AUTHORITY_HOLD)(scope, receive, send)

        # Sign-out is a terminal neutral result. Membership remains to be
        # retired by its exact clearance capability even after session revocation.
        if path == "/api/sign-out":
            return await self.inner(scope, receive, send)

        start, started, stopped = None, False, False
        is_stream = path.endswith("/progress")
        content_issue = path=="/api/faults/notices" or bool(feedback) or declaration_required or path == "/api/papers/dictate" or (folder_issue and scope["method"] == "GET")
        async def hold(retry=False, error=None):
            nonlocal started, stopped
            stopped = True
            if started:
                await send({"type": "http.response.body", "body": b"", "more_body": False})
            else:
                started = True
                if start and 200 <= start["status"] < 300 and scope["method"] == "POST" and not is_read:
                    # The handler may already have committed. The private
                    # receipt did not reach the caller; only its original
                    # operation can be retried or looked up.
                    words = ("NM could not confirm the result. Retry the same operation." if retry else
                             "NM could not confirm the result. Reopen the page and check your saved work before sending again.")
                    await JSONResponse({"told": words,
                                        "retry": "same", "clear": not retry}, status_code=503)(scope, receive, send)
                elif retry:
                    await JSONResponse({"told": "The projection changed. Read its current position again.", "retry": "fresh"}, status_code=409)(scope, receive, send)
                else:
                    await JSONResponse(held_reason(error), status_code=423, headers=_AUTHORITY_HOLD)(scope, receive, send)

        async def guarded(message):
            nonlocal start, started, stopped
            if stopped:
                return
            if message["type"] == "http.response.start":
                start = message
                return
            if message["type"] != "http.response.body" or start is None:
                return await send(message)
            body = message.get("body", b"")
            if start["status"] >= 400 or not body:
                if not started:
                    started = True
                    await send(start)
                return await send(message)
            if path == "/api/account-security" and (b"x-nm-terminal-receipt", b"closure") in start["headers"]:
                try:
                    receipt = json.loads(body)
                    closure = receipt["closure"]
                    if (set(receipt) != {"closure"} or set(closure) != {"operation", "phase", "deadline"}
                            or closure["phase"] not in ("frozen", "accepted")):
                        raise ValueError()
                except (KeyError, TypeError, ValueError) as error:
                    records.record_failure(error, part="front door", step="H65 issue")
                    return await hold()
                started = True
                await send(start)
                return await send(message)
            # The exact neutral terminal signal carries no private position.
            # H5 already recorded the cause of closing this admitted stream.
            if is_stream and body == b"event: closed\ndata: {}\n\n":
                if not started:
                    started = True
                    await send(start)
                return await send(message)
            # Control-only SSE heartbeats carry no private projection. Recheck
            # membership before forwarding even these; actual data gets H63/64.
            if is_stream and not body.startswith(b"id:"):
                try:
                    await anyio.to_thread.run_sync(current)
                except Failure as error:
                    records.record_failure(error, part="front door", step="H65 issue")
                    return await hold(retry=error.kind == "PrivateModeChanged", error=error)
                if not started:
                    started = True
                    await send(start)
                return await send(message)
            delivery = identifiers.new("request")
            prepared = False
            try:
                guard = await anyio.to_thread.run_sync(current)
                if (is_read or export_issue) and not is_stream and admitted.digest != guard.digest:
                    return await hold(retry=retry_projection(admitted, guard))
                if is_stream:
                    line, data = body.decode("utf-8").split("\n", 1)
                    payload = json.loads(data.removeprefix("data: "))
                    payload["_nmDelivery"] = delivery
                    body = f"{line}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
                    message = {**message, "body": body}
                elif matter_issue and path.startswith("/api/matters") and matter:
                    # Preserve issued reply words; the current caution is its
                    # own presentation field, outside the immutable conversation.
                    payload = json.loads(body)
                    if export_issue and (not isinstance(payload, dict) or payload.get("caution") != guard.caution):
                        return await hold()
                    if isinstance(payload, dict) and "entries" in payload:
                        payload["issue_caution"] = guard.caution
                        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                        message = {**message, "body": body}
                        start = {**start, "headers": [(k, v) for k, v in start["headers"] if k != b"content-length"]
                                 + [(b"content-length", str(len(body)).encode("ascii"))]}
                manifest = rendition(path, body, is_stream) if content_issue else {"channel": path}
                if path=="/api/faults/notices":
                    manifest.update(fault_member=guard.fault_member,fault_presentation=guard.fault_presentation)
                if guard.fault_member:
                    manifest["fault_checked_epoch"]=guard.fault
                await anyio.to_thread.run_sync(self.door.prepare_issue, delivery, guard, session, body, matter_issue, manifest, content_issue)
                prepared = content_issue
                # The protected receipt is staged first. Final application
                # guards and actual bounded ASGI send are under short exclusion.
                async with self._writes:
                    if not self.door._commands.acquire(timeout=2):
                        raise Failure("store.busy")
                    try:
                        with (self.door.private.owner_exclusion() if owner_kind else nullcontext()),self.door.private.faults.exclusion(), self.door.private.feedback_exclusion(guard.member.account,guard.feedback_account), self.door.private.lock:
                            fresh = current(delivery)
                            if fresh.digest != guard.digest:
                                if prepared:
                                    prepared = False
                                    self.door.cancel_unsent_issue(delivery, guard, session)
                                return await hold(retry=retry_projection(guard, fresh))
                            # Once consumption starts, a failure may have
                            # crossed the durable boundary. Preserve possible.
                            prepared = False
                            self.door.consume_issue(delivery, fresh, session, content_issue)
                            with anyio.fail_after(3):
                                if not started:
                                    started = True
                                    if not is_stream:
                                        start = {**start, "headers": [*start["headers"], (DELIVERY, delivery.encode("ascii"))]}
                                    await send(start)
                                await send(message)
                    finally:
                        self.door._commands.release()
            except (Failure, ValueError, UnicodeError, TimeoutError) as error:
                records.record_failure(error, part="front door", step="H65 issue")
                if prepared:
                    try:
                        with self.door.private.feedback_exclusion(guard.member.account,guard.feedback_account), self.door.private.lock:
                            self.door.cancel_unsent_issue(delivery, guard, session)
                    except Failure as refusal:
                        records.record_failure(refusal, part="front door", step="H65 issue")
                await hold(retry=isinstance(error, Failure) and error.kind == "PrivateModeChanged", error=error)

        return await self.inner(scope, receive, guarded)
