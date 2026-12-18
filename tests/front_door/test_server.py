"""The page's files and the headers on every answer (docs/03_design/part-02-front-door.md; reuse.md, sections 3.1 and 3.2)."""
import os
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nm import web_page
from nm.front_door import files
from nm.front_door.server import closed


@pytest.fixture
def web(whole):
    with TestClient(whole("http://testserver", working=False).app) as client:
        yield client


def test_are_you_there_says_that_and_nothing_else(web):
    assert web.get("/are-you-there").json() == {"working": True}


def test_emergency_writing_is_visible_to_health_and_a_hold_is_truthful(web, tmp_path, monkeypatch):
    from nm import installation, records
    from nm.shared.failures import Failure

    def unavailable():
        raise Failure("store.write_failed")

    folder = tmp_path / "invented"
    installation.make_store(folder)
    records.open_book("web server", folder)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(records._book._database, "writing", unavailable)
            normal = web.get("/api/me")
            assert normal.status_code == 200 and "unwritable" not in normal.text
            health = web.get("/are-you-there")
            assert health.status_code == 503 and health.json() == {"working": False}
        assert web.get("/api/me").status_code == 200
        assert web.get("/are-you-there").json() == {"working": True}
        with monkeypatch.context() as patch:
            patch.setattr(records._book._database, "writing", unavailable)
            patch.setattr("nm.records.journal.LIMIT", 1)
            held = web.get("/api/me")
            assert held.status_code == 503 and "check its status" in held.json()["told"]
            assert "saved" not in held.text and "recorded" not in held.text
        assert web.get("/api/me").status_code == 200
        assert web.get("/are-you-there").status_code == 503, "a gap still needs reconciliation"
    finally:
        records.close()


@pytest.mark.parametrize("address", ["/", "/app", "/static/look.css", "/static/nothing.css", "/no-such-page", "/are-you-there"])
def test_every_answer_carries_the_headers_and_the_policy_is_in_force(web, address):
    headers = web.get(address).headers
    assert "script-src 'self'" in headers["content-security-policy"] and "unsafe" not in headers["content-security-policy"]
    assert "content-security-policy-report-only" not in headers
    assert headers["x-content-type-options"] == "nosniff" and headers["referrer-policy"] == "same-origin"
    assert headers["cache-control"] in ("no-cache", "no-store")


def test_a_visit_over_https_is_told_to_stay_there(web):
    assert "strict-transport-security" not in web.get("/").headers
    assert "max-age" in TestClient(web.app, base_url="https://testserver").get("/").headers["strict-transport-security"]


def test_when_the_store_cannot_be_opened_every_address_gives_the_one_plain_page():
    with TestClient(closed()) as client:
        for answer in (client.get("/"), client.get("/api/me"), client.get("/sign-in/google"), client.post("/api/messages", json={"words": "Can we sue?"})):
            assert answer.status_code == 503 and "NM is unavailable" in answer.text and not answer.headers.get("set-cookie")
            assert "script-src 'self'" in answer.headers["content-security-policy"]
        assert (client.get("/are-you-there").status_code, client.get("/are-you-there").json()) == (503, {"working": False})
        assert client.get("/static/look.css").status_code == 200


@pytest.mark.parametrize("address", ["/static/../__init__.py", "/static/..%2f__init__.py", "/static/%2e%2e/server.py", "/static/fonts/OFL.txt",
                                     "/static/C:/Windows/win.ini", "/static/nm.html%00", "/static/", "/docs", "/openapi.json", "/redoc"])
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
