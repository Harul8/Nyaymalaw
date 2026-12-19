"""Sends the page's files.

Taken from the archive (DR-019): `Archived/nm/app/static_assets.py`. What came across: only files on a closed list are sent, and nothing
a visitor types becomes a file's path; a file is sent compressed, but never an answer that carries a matter; a changed file is
noticed. Left behind: the old list of pages, and pages filled in as they are sent.
"""
from __future__ import annotations

import gzip
import hashlib
from collections.abc import Callable, Mapping
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response

from nm import web_page
from nm.shared.web_discovery import LIMITATION

_TEXT = frozenset({".html", ".css", ".js", ".svg"})
#: A smaller file gains nothing worth a second copy in memory.
_SMALLEST_COMPRESSED = 1024


class _Sent:
    """One file as it is sent, read again when it has changed on the disk."""

    def __init__(self, path: Path):
        self.path, self._state = path, None
        self.plain, self.small, self.tag = b"", None, ""

    def now(self) -> _Sent:
        found = self.path.stat()
        state = (found.st_size, found.st_mtime_ns)
        if state != self._state:
            self.plain = self.path.read_bytes()
            worth_it = self.path.suffix in _TEXT and len(self.plain) >= _SMALLEST_COMPRESSED
            self.small = gzip.compress(self.plain, compresslevel=6, mtime=0) if worth_it else None
            self.tag, self._state = hashlib.sha256(self.plain).hexdigest()[:32], state
        return self


def routes(pages: Mapping[str, str] = web_page.PAGES, files: Mapping[str, Path] = web_page.FILES,
           public_claims: Callable[[], web_page.Claims | None] = lambda: web_page.CLOSED,
           notice_versions: Callable[[], list[tuple[str, str, int, str]]] | None = None) -> APIRouter:
    kept = {name: _Sent(path) for name, path in files.items()}
    router = APIRouter()

    def answer(request: Request, name: str) -> Response:
        if name not in kept:
            raise HTTPException(status_code=404)
        claims = public_claims() if name in web_page.PUBLIC_NAMES or name == web_page.PAGES[web_page.WORKSPACE] else None
        banner = web_page.rehearsal_banner(claims)
        if name in web_page.PUBLIC_NAMES or name == web_page.PAGES[web_page.WORKSPACE]:
            # Public and rehearsal status are rendered fresh, including old static-file aliases.
            if name in web_page.PUBLIC_NAMES:
                plain = web_page.render(name, claims, notice_versions)
            else:
                message = b'<p class="told waiting">' + banner.encode("ascii") + b"</p>" if banner else b""
                plain = kept[name].now().plain.replace(b"<!-- rehearsal-status -->", message).replace(b"<!-- web-discovery-status -->", LIMITATION.encode("utf-8"))
            packed = len(plain) >= _SMALLEST_COMPRESSED and "gzip" in request.headers.get("accept-encoding", "")
            tag = hashlib.sha256(plain).hexdigest()[:32]
            headers = {"cache-control": "no-store", "vary": "Accept-Encoding", "etag": f'"{tag}{"-gzip" if packed else ""}"'}
            if packed:
                headers["content-encoding"] = "gzip"
                plain = gzip.compress(plain, compresslevel=6, mtime=0)
            return Response(plain, media_type=web_page.KINDS[".html"], headers=headers)
        file = kept[name].now()
        packed = file.small is not None and "gzip" in request.headers.get("accept-encoding", "")
        tag = f'"{file.tag}{"-gzip" if packed else ""}"'
        # Kept by the browser, but asked about each time, so an update reaches everyone at once.
        headers = {"cache-control": "no-cache", "etag": tag, "vary": "Accept-Encoding"}
        if request.headers.get("if-none-match") == tag:
            return Response(status_code=304, headers=headers)
        if packed:
            headers["content-encoding"] = "gzip"
        return Response(content=file.small if packed else file.plain, media_type=web_page.KINDS[file.path.suffix], headers=headers)

    def page(name: str):
        def send(request: Request) -> Response:
            return answer(request, name)
        return send

    for address, name in pages.items():
        router.add_api_route(address, page(name), methods=["GET"], include_in_schema=False)

    @router.get("/static/{name}", include_in_schema=False)
    def static(request: Request, name: str) -> Response:
        return answer(request, name)

    return router
