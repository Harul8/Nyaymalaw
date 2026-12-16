"""The page's files and the headers on every answer (docs/03_design/part-02-front-door.md; reuse.md, sections 3.1 and 3.2)."""
import os
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nm import web_page
from nm.front_door import files
from nm.front_door.server import build


@pytest.fixture(scope="module")
def web():
    with TestClient(build()) as client:
        yield client


def test_the_page_says_that_nm_is_working(web):
    answer = web.get("/")
    assert answer.status_code == 200 and "NM is working" in answer.text


def test_are_you_there_says_that_and_nothing_else(web):
    assert web.get("/are-you-there").json() == {"working": True}


@pytest.mark.parametrize("address", ["/", "/static/look.css", "/static/nothing.css", "/no-such-page", "/are-you-there"])
def test_every_answer_carries_the_headers_and_the_policy_is_in_force(web, address):
    headers = web.get(address).headers
    assert "script-src 'self'" in headers["content-security-policy"] and "unsafe" not in headers["content-security-policy"]
    assert "content-security-policy-report-only" not in headers
    assert headers["x-content-type-options"] == "nosniff" and headers["referrer-policy"] == "same-origin"
    assert headers["cache-control"] in ("no-cache", "no-store")


def test_a_visit_over_https_is_told_to_stay_there():
    with TestClient(build(), base_url="https://testserver") as client:
        assert "max-age" in client.get("/").headers["strict-transport-security"]
    with TestClient(build()) as client:
        assert "strict-transport-security" not in client.get("/").headers


@pytest.mark.parametrize("address", ["/static/../__init__.py", "/static/..%2f__init__.py", "/static/%2e%2e/server.py", "/static/fonts/OFL.txt",
                                     "/static/C:/Windows/win.ini", "/static/working.html%00", "/static/", "/docs", "/openapi.json", "/redoc"])
def test_only_files_on_the_closed_list_are_sent(web, address):
    assert web.get(address).status_code == 404


def test_every_file_a_page_asks_for_is_on_the_list():
    for name, path in web_page.FILES.items():
        if path.suffix in (".html", ".css"):
            for wanted in re.findall(r'(?:src|href)="(/static/[^"]+)"|url\("?(/static/[^")]+)"?\)', path.read_text(encoding="utf-8")):
                assert (wanted[0] or wanted[1]).removeprefix("/static/") in web_page.FILES, f"{name} asks for {wanted}"
    assert all(path.suffix in web_page.KINDS for path in web_page.FILES.values())


def test_a_file_is_sent_small_and_a_changed_file_is_noticed(tmp_path):
    path = tmp_path / "look.css"
    path.write_bytes(b"a { color: red }\n" * 200)
    app = FastAPI()
    app.include_router(files.routes(pages={}, files={"look.css": path}))
    with TestClient(app) as client:
        first = client.get("/static/look.css")
        assert first.headers["content-encoding"] == "gzip" and first.text == path.read_text(encoding="utf-8")
        assert int(first.headers["content-length"]) < 400
        again = client.get("/static/look.css", headers={"if-none-match": first.headers["etag"]})
        assert again.status_code == 304 and not again.content
        path.write_bytes(b"a { color: blue }\n" * 200)
        os.utime(path, ns=(1, 1))
        changed = client.get("/static/look.css", headers={"if-none-match": first.headers["etag"]})
        assert changed.status_code == 200 and "blue" in changed.text
        plain = client.get("/static/look.css", headers={"accept-encoding": "identity"})
        assert "content-encoding" not in plain.headers and plain.headers["etag"] != changed.headers["etag"]
