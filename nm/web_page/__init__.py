"""Part 1, the web page (docs/03_design/part-01-web-page.md): the files a browser is sent.

`FILES` is the closed list. Only what is on it is ever sent, and nothing a visitor types becomes a file's path.
"""
from __future__ import annotations

from pathlib import Path

FOLDER = Path(__file__).resolve().parent / "files"

KINDS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".svg": "image/svg+xml", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8"}

#: Where an advocate signs in and works.
WORKSPACE = "/app"
#: The address each page is served at, and its file: the public pages, which anyone can read (FR-71), and the workspace.
PAGES = {"/": "home.html", "/how-it-works": "how-it-works.html", "/what-it-holds": "what-it-holds.html", "/trust": "trust.html",
         "/plans": "plans.html", "/about": "about.html", "/legal": "legal.html", WORKSPACE: "nm.html"}
#: What every address gives when NM cannot open its store (part-02, section 3.8).
UNAVAILABLE = "unavailable.html"

#: Each file's name under /static/, and where it is.
FILES = {path.name: path for path in sorted(FOLDER.rglob("*")) if path.is_file()}

from nm.web_page.public import (CLOSED, INVENTED_DEMONSTRATION, OWNER_OPENED, NAMES as PUBLIC_NAMES, Claims, Qualification,
                                allows_joining, rehearsal_banner, render, verified, read_pages)
