"""NM's web server, with a pretend provider to sign in with. The page a person meets there is NM's only in look: it stands where Google's
or Microsoft's own page will be.

    python -m standins.web_server [--port 8080] [--data FOLDER]
"""
from __future__ import annotations

import html
import sys
from functools import partial
from urllib.parse import urlencode

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from nm import program, web_server
from nm.gateway.cards import PROVIDERS
from standins.gateway import PEOPLE, Scripted
from standins.folder import assessor
from standins.library import VERSION

PAGE = "/pretend-sign-in"


def sign_in_page(check: str) -> str:
    return f"{PAGE}?{urlencode({'check': check})}"


def add_the_pretend_page(app: FastAPI) -> None:
    @app.get(PAGE, include_in_schema=False)
    def pretend(check: str = "") -> HTMLResponse:
        def way_back(code: str) -> str:
            return html.escape("/sign-in/return?" + urlencode({"check": check, "code": code}))
        people = "".join(f'<p><a class="button" href="{way_back(code)}">{html.escape(email)}</a></p>' for code, email in PEOPLE.items())
        return HTMLResponse(f"""<!doctype html>
<html lang="en-IN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pretend sign-in</title><link rel="icon" href="/static/icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/static/look.css"></head>
<body><main class="middle"><h1>Pretend sign-in</h1>
<p>This page stands in for Google&rsquo;s or Microsoft&rsquo;s while NM is being built. No real account is used. Choose who to be:</p>
{people}<p><a href="{way_back('cancelled')}">Cancel</a></p></main></body></html>""")


work = partial(web_server.work, gateway=Scripted(), sign_in_pages=lambda: dict.fromkeys(PROVIDERS, sign_in_page),
               add=add_the_pretend_page, anyone=True, folder_assessor=assessor(),standing_edition=lambda:VERSION)

if __name__ == "__main__":
    sys.exit(program.run(web_server.NAME, work, closed=web_server.closed, module=__spec__.name))
