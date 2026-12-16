"""The headers on every answer, and what a page may load.

Taken from the archive (DR-019): `Archived/nm/app/api.py`, lines 100 to 114. There the browser only reported a breach of the content
policy. Here it refuses, from the first day.
"""
from __future__ import annotations

from typing import Any

#: A page loads NM's own files only, and carries no script or style inside itself.
CONTENT_POLICY = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; "
                  "font-src 'self'; connect-src 'self'; frame-src 'self'; frame-ancestors 'self'; object-src 'none'; "
                  "base-uri 'none'; form-action 'self'")
HEADERS = (
    (b"content-security-policy", CONTENT_POLICY.encode("ascii")),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"SAMEORIGIN"),
    (b"referrer-policy", b"same-origin"),
)
#: Only on an answer to a request that came over HTTPS: for a year, the browser comes back over HTTPS only.
OVER_HTTPS = (b"strict-transport-security", b"max-age=31536000")
#: An answer that says nothing about keeping it is not kept: it may carry a matter.
NOT_KEPT = (b"cache-control", b"no-store")


class Headers:
    """Adds the headers to every answer, a refusal or an error included, without reading or holding any of it, so that a stream
    stays a stream."""

    def __init__(self, inner: Any):
        self.inner = inner

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        wanted = (*HEADERS, NOT_KEPT, *((OVER_HTTPS,) if scope.get("scheme") == "https" else ()))

        async def sending(message: dict) -> None:
            if message["type"] == "http.response.start":
                given = list(message.get("headers", ()))
                names = {name.lower() for name, _ in given}
                message = {**message, "headers": given + [one for one in wanted if one[0] not in names]}
            await send(message)
        await self.inner(scope, receive, sending)
