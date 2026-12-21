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


def test_each_release_gives_its_files_their_own_addresses(tmp_path):
    """A proxy may make browsers keep a file for hours whatever NM says (Cloudflare did, 21 December 2026). A page must then never be
    joined to an earlier release's scripts: each release's page names its own copies, and those name each other."""
    (tmp_path / "nm.html").write_text('<link rel="stylesheet" href="/static/look.css"><script type="module" src="/static/a.js"></script>',
                                      encoding="utf-8")
    (tmp_path / "a.js").write_text('import { b } from "/static/b.js";\nnew SharedWorker("/static/b.js", "x");\n', encoding="utf-8")
    (tmp_path / "b.js").write_text("export const b = 1;\n", encoding="utf-8")
    (tmp_path / "look.css").write_text('@import url("/static/fonts.css");\nsrc: url(/static/font.woff2);\n', encoding="utf-8")
    app = FastAPI()
    app.include_router(files.routes(pages={"/app": "nm.html"}, files={name: tmp_path / name for name in ("nm.html", "a.js", "b.js", "look.css")}))
    with TestClient(app) as client:
        page = client.get("/app")
        release = re.search(r'src="/static/v/([0-9a-f]{16})/a\.js"', page.text).group(1)
        assert page.headers["cache-control"] == "no-store" and f'href="/static/v/{release}/look.css"' in page.text
        script = client.get(f"/static/v/{release}/a.js")
        assert script.status_code == 200 and "immutable" in script.headers["cache-control"]
        assert script.text.count(f'"/static/v/{release}/b.js"') == 2 and '"/static/b.js"' not in script.text
        style = client.get(f"/static/v/{release}/look.css").text
        assert f'url("/static/v/{release}/fonts.css")' in style and f"url(/static/v/{release}/font.woff2)" in style
        # The plain addresses still give each file as it is, asked about each time.
        plain = client.get("/static/a.js")
        assert plain.content == (tmp_path / "a.js").read_bytes() and plain.headers["cache-control"] == "no-cache"
        for refused in (f"/static/v/{release}/nm.html", f"/static/v/{release}/nothing.js", f"/static/v/{release}/../a.js"):
            assert client.get(refused, follow_redirects=False).status_code == 404, refused

        (tmp_path / "b.js").write_text("export const b = 2;\n", encoding="utf-8")
        os.utime(tmp_path / "b.js", ns=(1, 1))
        newer = re.search(r'src="/static/v/([0-9a-f]{16})/a\.js"', client.get("/app").text).group(1)
        assert newer != release, "a changed file gives the whole release new addresses"
        late = client.get(f"/static/v/{release}/a.js", follow_redirects=False)
        assert late.status_code == 307 and late.headers["location"] == f"/static/v/{newer}/a.js" and late.headers["cache-control"] == "no-store"
        assert f'"/static/v/{newer}/b.js"' in client.get(late.headers["location"]).text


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
