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
#: Where a release's own copy of each file is sent. A proxy in front of NM (Cloudflare) may tell browsers to keep files for hours
#: whatever NM says, so each release gives its files new addresses: a browser can never join one release's page to another's scripts.
VERSIONED = "/static/v/"


def versioned(plain: bytes, release: str) -> bytes:
    """The page or file with each of its own addresses of NM's files, as written in HTML, scripts and styles, moved to this release's."""
    moved = f"{VERSIONED}{release}/".encode("ascii")
    return plain.replace(b'"/static/', b'"' + moved).replace(b"(/static/", b"(" + moved)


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
           public_claims: Callable[[], dict | None] = lambda: None) -> APIRouter:
    kept = {name: _Sent(path) for name, path in files.items()}
    router = APIRouter()
    #: Each file as one release sends it: (release, name) -> (plain, compressed, tag). Only the current release's are kept.
    stamped: dict[tuple[str, str], tuple[bytes, bytes | None, str]] = {}

    def release() -> str:
        """Changes whenever any of the page's files changes on the disk."""
        digest = hashlib.sha256()
        for name in sorted(kept):
            digest.update(name.encode("utf-8") + b"\0" + kept[name].now().tag.encode("ascii") + b"\0")
        return digest.hexdigest()[:16]

    def answer(request: Request, name: str) -> Response:
        if name not in kept:
            raise HTTPException(status_code=404)
        claims = public_claims() if name in web_page.PUBLIC_NAMES or name == web_page.PAGES[web_page.WORKSPACE] else None
        banner = web_page.rehearsal_banner(claims)
        if name in web_page.PUBLIC_NAMES or name == web_page.PAGES[web_page.WORKSPACE]:
            # Public and rehearsal status are rendered fresh, including old static-file aliases.
            if name in web_page.PUBLIC_NAMES:
                plain = web_page.render(name, claims)
            else:
                message = b'<p class="told waiting">' + banner.encode("ascii") + b"</p>" if banner else b""
                plain = kept[name].now().plain.replace(b"<!-- rehearsal-status -->", message).replace(b"<!-- web-discovery-status -->", LIMITATION.encode("utf-8"))
            plain = versioned(plain, release())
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

    @router.get(VERSIONED + "{asked}/{name}", include_in_schema=False)
    def release_file(request: Request, asked: str, name: str) -> Response:
        current = release()
        if asked != current:
            # A page from an earlier release asks after it has changed: the current release's own copy, never a mixture kept as theirs.
            return Response(status_code=307, headers={"location": f"{VERSIONED}{current}/{name}", "cache-control": "no-store"})
        if name not in kept or name in web_page.PUBLIC_NAMES or name == web_page.PAGES[web_page.WORKSPACE]:
            raise HTTPException(status_code=404)
        entry = stamped.get((current, name))
        if entry is None:
            for old in [one for one in list(stamped) if one[0] != current]:
                stamped.pop(old, None)
            file = kept[name].now()
            plain = versioned(file.plain, current) if file.path.suffix in _TEXT else file.plain
            small = gzip.compress(plain, compresslevel=6, mtime=0) if file.small is not None else None
            entry = stamped[(current, name)] = (plain, small, hashlib.sha256(plain).hexdigest()[:32])
        plain, small, tag = entry
        packed = small is not None and "gzip" in request.headers.get("accept-encoding", "")
        # This address belongs to one release only, so the browser may keep it for good.
        headers = {"cache-control": "public, max-age=31536000, immutable", "etag": f'"{tag}{"-gzip" if packed else ""}"',
                   "vary": "Accept-Encoding"}
        if packed:
            headers["content-encoding"] = "gzip"
        return Response(content=small if packed else plain, media_type=web_page.KINDS[kept[name].path.suffix], headers=headers)

    return router
