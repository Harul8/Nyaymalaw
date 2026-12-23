"""P1 claim templates and effective public wording supplied by H75."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from html import escape

from nm import records, web_page
from nm.shared.failures import Failure
from nm.shared.web_discovery import LIMITATION, AVAILABLE
from nm.shared import clock

NAMES = frozenset(name for address, name in web_page.PAGES.items() if address != web_page.WORKSPACE)
VERSION = "S29-2"
OBSERVED = "2026-12-18"
BUNDLE = "a24a52aedf6a2a7ed20dc3a79d4b8d0f9e656dd5d407cadc2cabd55d9c10b2ef"

@dataclass(frozen=True)
class Qualification:
    """An explicit isolated synthetic observation. Real qualification is still held."""
    observed: str
    expires: str
    epoch: int
    notice_digest: str
    settings_revision: int
    edition: str | None
    processor: str
    capacity: int


@dataclass(frozen=True)
class Claims:
    bundle: str = BUNDLE
    version: str = VERSION
    observed: str = OBSERVED
    scripted_model: bool = False
    joining_open: bool = False
    sign_in_mode: str | None = None
    qualification: Qualification | None = None
    #: Joining opened by the owner's switch on an installed store (nm/installation.py, --open-joining): real accounts, not invented.
    owner_opened: bool = False


CLOSED = Claims()
INVENTED_DEMONSTRATION = Claims(scripted_model=True, joining_open=True)
OWNER_OPENED = Claims(joining_open=True, owner_opened=True)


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
    if type(claims.owner_opened) is not bool or (claims.owner_opened and claims != OWNER_OPENED):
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


def allows_joining(state: dict | None) -> bool:
    """Only the typed effective H75 state grants admission, never raw Claims."""
    return bool(isinstance(state,dict) and state.get("verified") is True and state.get("state")=="current"
                and (state.get("scripted_model") is True or state.get("owner_opened") is True) and state.get("joining_open") is True)


def rehearsal_banner(state: dict | None) -> str:
    if not isinstance(state,dict):
        return ""
    mode=state.get("sign_in_mode")
    if mode=="scripted":
        return "Isolated rehearsal with invented provider sign-in and a scripted worker."
    if mode=="password-only":
        return "Isolated rehearsal with local password sign-in and a scripted worker."
    if state.get("state") in ("held","unavailable"):
        return "Current service qualification is unavailable. Use invented examples only."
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


# The template claim points belong to P1. Each names its observing part
# and the actual H75 field(s) used below. Values, dates and expiry come from P2.
CLAIM_FIELDS={
    "web":("P11",("web_discovery",)),
    "evidence":("P2/P6/P11/P12",("as_of","state","observed","expires","capacity","epoch")),
    "trial":("P2",("trial","daily","activation_available","settings_revision")),
    "allowance":("P2",("cap","earning")),
    "holdings":("P10",("edition",)),
    "joining-status":("P2",("joining_open",)),
    "model-status":("P11",("scripted_model","sign_in_mode")),
    "notice-versions":("P2",("notices","notice_digest")),
}


#: Said by a demonstration with invented model answers, and by nothing else. The owner took "Legal and model work is unavailable" off the
#: public pages on 23 December 2026.
_BEING_BUILT=b"<strong>NM is still being built.</strong>"
_DEMONSTRATION=(b' <span id="model-status">Scripted model demonstration only; real legal work and independent review are unavailable.'
                b"</span>")


def _text(page, key, value):
    return page.replace(f"<!-- h75:{key} -->".encode("ascii"),escape(value).encode("utf-8"),1)


def render(name: str, state: dict | None) -> bytes:
    pages=read_pages()
    # A template changed after H75 read cannot inherit its approval.
    if not isinstance(state,dict) or not state.get("verified") or state.get("web_discovery")!=AVAILABLE or not verified(CLOSED,pages):
        return _UNAVAILABLE
    page=pages[name]
    if state["scripted_model"]:
        page=page.replace(_BEING_BUILT,_BEING_BUILT+_DEMONSTRATION,1)
    if allows_joining(state) and state.get("owner_opened") is True:
        page=page.replace(b"New accounts are closed.",b"New accounts are open.")
    elif allows_joining(state):
        page=page.replace(b"New accounts are closed.",b"Joining is open for invented test accounts only.")
        page=page.replace(b'data-joining-link>Existing account sign-in',b'data-joining-link>Try the invented demonstration')
    evidence=f"Capability status, {clock.read(state['as_of']+'T00:00:00+05:30'):%d %B %Y}. "
    if state["state"]=="held":
        evidence+="Current service approval could not be verified. New accounts are closed."
    elif state.get("capacity") is not None:
        capacity=state["capacity"]
        observed=clock.read(state["observed"])
        expires=clock.read(state["expires"])
        unit="slot" if capacity==1 else "slots"
        evidence+=(f"Isolated fixture capacity: {capacity} {unit}. "
                   f"Observed {observed:%d %b %Y, %H:%M:%S} IST; evidence expires {expires:%d %b %Y, %H:%M:%S} IST.")
    else:
        evidence+="Real service capacity and legal readiness have not been established."
    banner=rehearsal_banner(state)
    if banner:
        evidence=banner+" "+evidence
    trial=(f"Configured invented trial: {state['trial']} units, once per eligible address. "
           f"Shared activation limit: {state['daily']} per Indian calendar day. "
           +("Today's activation limit has room." if state["activation_available"] else "Today's activation limit is used up; finishing registration waits.")
           + " These are isolated test terms. Real service funding and joining remain pending.")
    allowance=(f"A new original work unit reserves up to {state['cap']} test units. "
               f"An eligible checked result settles {state['earning']} units. Reservations and actual provider expense are separate. "
               "The required minimum changed-law comparison is covered at zero; separately requested new work uses its normal reservation.")
    holding=(f"Currently observed invented edition: {state['edition']}. This is local exercise material only; no approved real library is mounted."
             if state.get("edition") else "Current qualified legal holdings are unavailable. The dated figures below are historical, not a live inventory.")
    page=_text(page,"web",LIMITATION if state["scripted_model"] else "External web discovery is unavailable.")
    page=_text(page,"evidence",evidence)
    page=_text(page,"trial",trial)
    page=_text(page,"allowance",allowance)
    page=_text(page,"holdings",holding)
    if name=="legal.html":
        versions=[(one["name"],one["title"],one["revision"],one["published"]) for one in state["notices"]]
        page=_notice_index(page,versions)
    return page
