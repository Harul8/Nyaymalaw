"""Provisional H75/H80 claim source for S38. S29 replaces it with approved public state."""
from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from html import escape

from nm import records, web_page
from nm.shared.failures import Failure
from nm.shared.web_discovery import LIMITATION

NAMES = frozenset(name for address, name in web_page.PAGES.items() if address != web_page.WORKSPACE)
VERSION = "S38-1"
OBSERVED = "2026-12-18"
BUNDLE = "f02d18554e881e3ed0e8e379522ecef22f1735e073c86504550fd3f02954e19e"

@dataclass(frozen=True)
class Claims:
    bundle: str = BUNDLE
    version: str = VERSION
    observed: str = OBSERVED
    scripted_model: bool = False
    joining_open: bool = False
    sign_in_mode: str | None = None


CLOSED = Claims()
INVENTED_DEMONSTRATION = Claims(scripted_model=True, joining_open=True)


def read_pages() -> dict[str, bytes]:
    try:
        return {name: web_page.FILES[name].read_bytes().replace(b"\r\n", b"\n") for name in sorted(NAMES)}
    except (OSError, KeyError) as error:
        records.record_failure(error, part="page", step="H80 render")
        return {}


def verified(claims: Claims | None, pages: dict[str, bytes]) -> bool:
    if not isinstance(claims, Claims) or claims.bundle != BUNDLE or claims.version != VERSION or claims.observed != OBSERVED:
        return False
    if type(claims.scripted_model) is not bool or type(claims.joining_open) is not bool or pages.keys() != NAMES:
        return False
    if claims.sign_in_mode not in (None, "scripted", "password-only") or (claims.sign_in_mode and not claims.scripted_model):
        return False
    digest = hashlib.sha256()
    for name, content in sorted(pages.items()):
        digest.update(name.encode("ascii") + b"\0")
        digest.update(content)
        digest.update(b"\0")
    return digest.hexdigest() == BUNDLE


_UNAVAILABLE = b"""<!doctype html><html lang="en-IN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Nyaymalaw</title></head>
<body><main><h1>Public information unavailable</h1><p>Current claims could not be verified.
New accounts are closed. Please do not send real matter material.</p><p><a href="/app">Existing account sign-in</a></p></main></body></html>"""


def allows_joining(claims: Claims | None) -> bool:
    return verified(claims, read_pages()) and claims.joining_open


def rehearsal_banner(claims: Claims | None) -> str:
    if not isinstance(claims, Claims) or not claims.scripted_model:
        return ""
    if claims.sign_in_mode == "scripted":
        return "Isolated rehearsal with invented provider sign-in and a scripted worker."
    if claims.sign_in_mode == "password-only":
        return "Isolated rehearsal with local password sign-in and a scripted worker."
    return ""


def _notice_index(page: bytes, versions: list[tuple[str, str, int, str]]) -> bytes:
    lines = ['<section id="notice-versions" class="opening"><h2>Published draft notice versions</h2>',
             '<p>Read the current dated texts and earlier versions. The original drafts follow below.</p><ul>']
    current = set()
    for name, title, revision, published in versions:
        status = "Current" if name not in current else "Previous"
        current.add(name)
        lines.append(f'<li><a href="/legal/notices/{escape(name)}/{revision}">{escape(title)}'
                     f' · {status} revision {revision}, published {escape(published)}</a></li>')
    lines.append("</ul></section>")
    page = page.replace(b'<div class="texts">', "\n".join(lines).encode("utf-8") + b'<div class="texts">', 1)
    label = b'<p class="quiet">Original draft. <a href="#notice-versions">Read the published dated versions.</a></p>'
    for name in current:
        article = f'<article id="{escape(name)}">'.encode("utf-8")
        page = page.replace(article, article + label, 1)
    return page


def render(name: str, claims: Claims | None, notice_versions: Callable[[], list[tuple[str, str, int, str]]] | None = None) -> bytes:
    pages = read_pages()
    if not verified(claims, pages):
        return _UNAVAILABLE
    page = pages[name]
    page = page.replace(b'<span id="joining-status">',b'<span id="web-discovery-status">' + LIMITATION.encode("utf-8") + b'</span> <span id="joining-status">', 1)
    if claims.scripted_model:
        page = page.replace(b"Legal and model work is unavailable.", b"Scripted model demonstration only; real legal work and independent review are unavailable.")
    if claims.joining_open:
        page = page.replace(b"New accounts are closed.", b"Joining is open for invented test accounts only.")
        page = page.replace(b'data-joining-link>Existing account sign-in', b'data-joining-link>Try the invented demonstration')
    banner = rehearsal_banner(claims)
    if banner:
        page = page.replace(b"Capability status,", banner.encode("ascii") + b" Capability status,")
    if name == "legal.html" and notice_versions is not None:
        try:
            page = _notice_index(page, notice_versions())
        except Failure as error:
            records.record_failure(error, part="front door", step="H75 notice index")
            return _UNAVAILABLE
    return page
