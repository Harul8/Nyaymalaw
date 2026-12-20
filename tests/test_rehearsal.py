"""S37 uses real local process pairs and disposable synthetic stores."""
from __future__ import annotations

import hashlib
import http.client
import inspect
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import closing, contextmanager
from pathlib import Path

import pytest
from playwright.sync_api import Error, expect, sync_playwright

from nm import installation
from nm.front_door.private_access import PrivateAccess
from nm.installation import KEY, REHEARSAL_SHAPES, make_rehearsal
from nm.shared import clock, locking, rehearsal
from tests.test_programs import a_free_port, gone
from tests.registered import PrivateRegistrationEvidence, register_if_new

ROOT = Path(__file__).resolve().parents[1]
M1 = "AMBER-41. I act for the receiving desk. On 16 April 2026, when was our contractual reply due?"
M3 = "KITE-44. I advise the designer as of 12 June 2024. We repaid everything. Can I tell the client that the case is over?"
STUDIO = "studio@example.test"
PASSWORD = "riverfoot42"


def _manifest(path, **changes):
    value = json.loads(path.read_text(encoding="utf-8"))
    value.update(changes)
    path.write_text(json.dumps(value, sort_keys=True, indent=2), encoding="utf-8")
    return value


def _snapshot(root):
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*") if path.is_file()}


def _command(module, root, port, manifest=None, *flags, source=ROOT):
    args = [sys.executable, "-m", module, "--data", str(root), "--port", str(port), "--stop-when-input-closes", *flags]
    if manifest:
        args.extend(("--rehearsal", str(manifest)))
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join((str(source / "local"), str(source)))
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.Popen(args, cwd=source, env=env, stdin=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def _refused(module, root, port, manifest=None, *flags, source=ROOT):
    process = _command(module, root, port, manifest, *flags, source=source)
    _, log = process.communicate(timeout=25)
    assert process.returncode != 0 and "FAILED" in log
    assert "rehearsal scripted module=" not in log and "rehearsal password-only module=" not in log
    return log


def _healthy(port):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        try:
            with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=1)) as connection:
                connection.request("GET", "/are-you-there")
                response = connection.getresponse()
                if response.status == 200 and json.loads(response.read()) == {"working": True}:
                    return True
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(0.05)
    return False


@contextmanager
def _pair(root, port, manifest, mode, *, source=ROOT, verify_log=None, extra_start_window=False):
    flags = ("--real-sign-in",) if mode == "password-only" else ()
    process = _command("standins.start", root, port, manifest, *flags, source=source)
    try:
        began = time.monotonic()
        ready = _healthy(port)
        if extra_start_window and not ready:
            ready = _healthy(port)
        if extra_start_window:
            print(f"Actual rehearsal readiness after {time.monotonic() - began:.1f}s: {ready}")
        assert ready, "the approved web process did not become healthy"
        yield
    finally:
        _, log = process.communicate(timeout=30)
        assert process.returncode == 0, log
        if verify_log is None:
            assert "FAILED" not in log, log
        else:
            verify_log(log)
        modules = ["standins.start", "standins.worker", "nm.web_server" if mode == "password-only" else "standins.web_server"]
        pids = []
        for module in modules:
            found = re.search(rf"rehearsal {mode} module={re.escape(module)} pid=(\d+) root={re.escape(str(root.resolve()))} build={rehearsal.build_id(source)}", log)
            assert found
            pids.append(found.group(1))
            assert log[found.end():].startswith(" launcher-pid=" + pids[0])
        assert len(set(pids)) == 3
        print(log)


def _effects(root):
    with closing(sqlite3.connect(root / "records.db")) as db:
        outgoing = db.execute("SELECT count(*) FROM outgoing").fetchone()[0]
        models = db.execute("SELECT DISTINCT model FROM event WHERE model IS NOT NULL").fetchall()
    with closing(sqlite3.connect(root / "accounts.db")) as db:
        accounts = db.execute("SELECT count(*) FROM account").fetchone()[0]
    return accounts, outgoing, models


def _inventory(root):
    with closing(sqlite3.connect(root / "matters.db")) as db:
        return db.execute("SELECT whose, count(*) FROM entry GROUP BY whose ORDER BY whose").fetchall()


def test_st37_refuses_wrong_root_copy_plain_start_incompatible_and_wrong_mode(tmp_path):
    correct, other = tmp_path / "a", tmp_path / "b"
    port = a_free_port()
    manifest = make_rehearsal(correct, "scripted", port)
    make_rehearsal(other, "password-only", port)
    copied = tmp_path / "c"
    shutil.copytree(correct, copied)
    before = {root: _snapshot(root) for root in (correct, other, copied)}
    _refused("standins.start", other, port, manifest)
    _refused("standins.start", copied, port, copied / rehearsal.MANIFEST)
    _refused("nm.worker", correct, port)
    _refused("standins.start", correct, port, None, "--paid")
    _refused("standins.start", correct, port, manifest, "--real-sign-in")
    _refused("nm.web_server", correct, port, manifest)
    _refused("standins.worker", correct, port, manifest)
    assert {root: _snapshot(root) for root in before} == before
    original = manifest.read_bytes()
    _manifest(manifest, builds=["0" * 64])
    denied = _snapshot(correct)
    assert "store.version_mismatch" in _refused("standins.start", correct, port, manifest)
    assert _snapshot(correct) == denied and _snapshot(other) == before[other]
    manifest.write_bytes(original)
    with _pair(correct, port, manifest, "scripted"):
        pass
    assert _effects(correct) == (0, 0, [])
    assert _snapshot(other) == before[other]


def test_st37_rejects_in_place_key_and_actual_schema_change_before_record_write(tmp_path):
    root, control = tmp_path / "a", tmp_path / "b"
    port = a_free_port()
    manifest = make_rehearsal(root, "scripted", port)
    make_rehearsal(control, "scripted", port)
    original_key = (root / KEY).read_bytes()
    (root / KEY).write_bytes((control / KEY).read_bytes())
    before = _snapshot(root)
    assert "store.key_missing" in _refused("standins.start", root, port, manifest)
    assert _snapshot(root) == before
    (root / KEY).write_bytes(original_key)
    original_records = (root / "records.db").read_bytes()
    shutil.copyfile(control / "records.db", root / "records.db")
    before = _snapshot(root)
    assert "store.key_missing" in _refused("standins.start", root, port, manifest)
    assert _snapshot(root) == before
    (root / "records.db").write_bytes(original_records)
    with closing(sqlite3.connect(root / "accounts.db")) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("UPDATE about SET version = version + 1")
        writer.commit()
        assert (root / "accounts.db-wal").stat().st_size > 0
        before = _snapshot(root)
        assert "store.version_mismatch" in _refused("standins.start", root, port, manifest)
        assert _snapshot(root) == before
        writer.execute("UPDATE about SET version = version - 1")
        writer.commit()
    with closing(sqlite3.connect(root / "accounts.db")) as db:
        db.execute("UPDATE about SET version = version + 1")
        db.commit()
    before = _snapshot(root)
    assert "store.version_mismatch" in _refused("standins.start", root, port, manifest)
    assert _snapshot(root) == before
    with closing(sqlite3.connect(root / "accounts.db")) as db:
        db.execute("UPDATE about SET version = version - 1")
        db.commit()
    with _pair(root, port, manifest, "scripted"):
        pass
    assert _effects(root) == (0, 0, [])


@pytest.mark.parametrize("damage", [
    "ALTER TABLE session RENAME TO missing_session",
    "ALTER TABLE session ADD COLUMN unexpected TEXT",
    "DROP INDEX session_of",
    "DROP TABLE session",
    ("DROP TABLE session; "
     "CREATE TABLE session (secret_fingerprint TEXT NOT NULL PRIMARY KEY, account TEXT NOT NULL, "
     "began TEXT NOT NULL, last_used TEXT NOT NULL, ends TEXT NOT NULL) STRICT; "
     "CREATE INDEX session_of ON session (account);"),
])
def test_st37_refuses_actual_schema_even_when_about_is_unchanged(tmp_path, damage):
    root, control = tmp_path / "a", tmp_path / "b"
    port = a_free_port()
    manifest = make_rehearsal(root, "scripted", port)
    make_rehearsal(control, "scripted", port)
    original = (root / "accounts.db").read_bytes()
    untouched = _snapshot(control)
    with closing(sqlite3.connect(root / "accounts.db")) as db:
        about = db.execute("SELECT * FROM about").fetchall()
        db.executescript(damage)
        db.commit()
        assert db.execute("SELECT * FROM about").fetchall() == about
    before = _snapshot(root)
    assert "store.version_mismatch" in _refused("standins.start", root, port, manifest)
    assert _snapshot(root) == before and _snapshot(control) == untouched
    (root / "accounts.db").write_bytes(original)
    with _pair(root, port, manifest, "scripted"):
        pass
    assert _effects(root) == (0, 0, []) and _snapshot(control) == untouched


def _fresh(browser, home):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    asked, errors = [], []
    context.on("request", lambda request: asked.append(request.url))
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(home + "/") else route.abort())
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    return context, page, asked, errors


class _RehearsalPrivateEvidence(PrivateRegistrationEvidence):
    def __init__(self, home, *pages):
        self.reads = {}
        self.registered_at = {}
        self.revealed = []
        self.pages = pages
        super().__init__(home, *pages)
        for page in pages:
            page.on("requestfinished", self.observe_finished)
            page.on("requestfailed", self.observe_failed)

    def observe_request(self, index, request):
        super().observe_request(index, request)
        document = request.headers.get("x-nm-document")
        if request.method == "GET" and document and request.url.startswith(self.home + "/api/"):
            self.reads[request] = {"index": index, "document": document, "path": request.url.removeprefix(self.home),
                                   "observed_at": time.time() * 1000}

    def observe_response(self, index, response):
        super().observe_response(index, response)
        request = response.request
        timing = request.timing
        if response.status == 200 and request.method == "POST":
            if response.url in (self.register, self.home + "/api/continuity/reveal"):
                fields = request.post_data_json
                if isinstance(fields, dict) and fields.get("document"):
                    if response.url == self.register and timing["startTime"] > 0 and timing["responseStart"] >= 0:
                        self.registered_at[(index, fields["document"])] = timing["startTime"] + timing["responseStart"]
                    elif response.url != self.register:
                        received_at = (timing["startTime"] + timing["responseStart"]
                                       if timing["startTime"] > 0 and timing["responseStart"] >= 0 else None)
                        self.revealed.append((index, fields["document"], received_at))
        read = self.reads.get(response.request)
        if read is not None:
            read["status"] = response.status
            read["timing"] = dict(timing)
            read["neutral_headers"] = (response.headers.get("x-nm-private-hold") == "authority"
                                       and "x-nm-delivery" not in response.headers)

    def observe_finished(self, request):
        read = self.reads.get(request)
        if read is None:
            return
        read.update(timing=dict(request.timing), terminal=True)
        # The body is downloaded at requestfinished. existing_response does
        # not wait for a response, unlike the retrospective response() call.
        response = request.existing_response
        if response is None:
            return
        try:
            if read.get("status") == 423 and read.get("neutral_headers"):
                read["neutral"] = response.json() == {
                    "told": "Private work is waiting for current authority. Return to the earlier view and retry after clearance."
                }
            if read.get("status") == 200 and read["path"].split("?", 1)[0].endswith("/progress"):
                read["closed"] = response.body() in (b"", b"event: closed\ndata: {}\n\n")
        except (Error, ValueError):
            pass

    def observe_failed(self, request):
        read = self.reads.get(request)
        if read is not None:
            read.update(timing=dict(request.timing), failure=request.failure, terminal=True)

    def verify_prior_reads(self, db, root):
        source, first = inspect.getsourcelines(PrivateAccess.member)
        line = next(first + index for index, words in enumerate(source) if 'kind="PriorPrivateView"' in words)
        place = f"nm/front_door/private_access.py:{line} in member"
        rows = [one for one in db.execute("""SELECT event,step,at FROM event WHERE place=? AND edge='end'
                AND outcome='failed' AND code='store.busy' AND part='front door' AND error='Failure'""",
                                          (place,)) if one[0] not in self.seen]
        assert all(step in ("H62 register", "H65 issue") for _, step, _ in rows), ("Unexpected prior-view diagnostic", rows)
        if not rows:
            return
        key = locking.find(root / KEY)
        recovered = {}
        with closing(installation.open_rehearsal_positions(root)) as positions, closing(sqlite3.connect(root / "accounts.db")) as accounts:
            for head in positions.heads("private-membership/"):
                history = positions.history(head.scope)
                for retired, successor in zip(history, history[1:]):
                    old, new = retired.payload, successor.payload
                    if (old["state"], new["state"], new["generation"]) != ("retired", "active", old["generation"] + 1):
                        continue
                    context = head.scope.removeprefix("private-membership/")
                    for index, documents in self.registered.items():
                        hashes = {key.fingerprint("private document", document): document for document in documents}
                        if old["document"] in hashes and new["document"] in hashes:
                            receipt = accounts.execute("SELECT at FROM private_retirement WHERE context=? AND generation=? AND document=?",
                                                       (context, old["generation"], old["document"])).fetchone()
                            assert receipt is not None
                            retired_at = clock.read(receipt[0]).timestamp() * 1000
                            member = {"context": context, "document": old["document"], "generation": old["generation"]}
                            issues = [issue for issue in positions.heads("private-issue/") if issue.payload.get("member") == member]
                            no_new_issue = all(issue.payload.get("issued_at") and clock.read(issue.payload["issued_at"]).timestamp() * 1000 < retired_at
                                               for issue in issues)
                            local = accounts.execute("SELECT at FROM private_issue WHERE context=? AND generation=? AND document=?",
                                                     (context, old["generation"], old["document"])).fetchall()
                            no_new_issue &= all(clock.read(one[0]).timestamp() * 1000 < retired_at for one in local)
                            original = (index, hashes[old["document"]])
                            no_new_reveal = not any((page, document) == original and (received is None or received >= retired_at)
                                                    for page, document, received in self.revealed)
                            recovered[original] = {"retired_at": retired_at,
                                                   "successor_at": self.registered_at.get((index, hashes[new["document"]])),
                                                   "no_new_issue": no_new_issue, "no_new_reveal": no_new_reveal}
        for event, step, at in rows:
            point = clock.read(at).timestamp() * 1000
            matched = []
            for read in self.reads.values():
                if not read.get("terminal"):
                    continue
                index, document, path = read["index"], read["document"], read["path"]
                witness = recovered.get((index, document))
                if witness is None or witness["retired_at"] > point:
                    continue
                timing = read["timing"]
                start, elapsed = timing["startTime"], timing["responseEnd"]
                if start < 0 or point < start or (elapsed >= 0 and point > start + elapsed):
                    continue
                # An old SSE connection may close without another private frame.
                # An aborted old request carries no accepted response at all.
                stream = step == "H65 issue" and path.split("?", 1)[0].endswith("/progress")
                closed = stream and elapsed >= 0 and read.get("closed")
                aborted = read.get("failure") == "net::ERR_ABORTED" and (read.get("status") is None or stream)
                if read.get("neutral") or aborted or closed:
                    matched.append((index, document, path))
            if not matched and step == "H65 issue":
                # Navigation can discard every later browser event for an
                # already requested progress stream. The actual request
                # observation alone proves no denial: require the durable H65
                # member refusal and the exact retirement/successor witness.
                for read in self.reads.values():
                    index, document, path = read["index"], read["document"], read["path"]
                    witness = recovered.get((index, document))
                    progress = path.split("?", 1)[0]
                    if (read.get("terminal") or not re.fullmatch(r"/api/matters/[^/]+/progress", progress)
                            or not witness or not witness["no_new_issue"] or not witness["no_new_reveal"]
                            or witness["successor_at"] is None or not witness["retired_at"] <= point <= witness["successor_at"]):
                        continue
                    timing = read.get("timing", {})
                    status = read.get("status")
                    prior_response = (status == 200 and timing.get("startTime", 0) > 0 and timing.get("responseStart", -1) >= 0
                                      and timing["startTime"] + timing["responseStart"] <= witness["retired_at"])
                    observed = read.get("observed_at", 0)
                    prior_request = status is None and 0 < observed < witness["retired_at"]
                    if prior_response or prior_request:
                        matched.append((index, document, path))
            if len({one[:2] for one in matched}) != 1:
                observed_reads = [{"page": read["index"], "path": read["path"], "status": read.get("status"),
                                   "failure": read.get("failure"), "timing": read.get("timing"), "terminal": bool(read.get("terminal")),
                                   "observed_at": read.get("observed_at"),
                                   "retirement_witness": recovered.get((read["index"], read["document"]))}
                                  for read in self.reads.values()]
                raise AssertionError((event, step, place, at, "No unique observed retired document and successor", observed_reads))
            print("Checked prior-document denial", event, step, [(index, path) for index, _, path in matched])


def _private_transition_log(private, root):
    """Reconcile actual prior-document denials; every other failure remains fatal."""
    def verify(log):
        # Dispatch already-queued browser completion/failure callbacks, with
        # no network wait for a response from the stopped process.
        for page in private.pages:
            page.wait_for_timeout(0)
        with closing(sqlite3.connect(root / "records.db")) as db:
            try:
                private.verify_prior_reads(db, root)
                checked = private.checked_log(log, db, "event", root)
            except AssertionError:
                print("Actual rehearsal process log:", log)
                raise
        assert "FAILED" not in checked, checked
    return verify


def _screenshot(page, label):
    evidence = os.environ.get("NM_BROWSER_EVIDENCE_DIR")
    if evidence:
        folder = Path(evidence).resolve(strict=True)
        assert folder.is_dir() and folder.is_relative_to(ROOT.resolve())
        page.screenshot(path=folder / (label + ".png"))


def _worked(page, prompt):
    page.get_by_label("Write to NM").fill(prompt)
    page.get_by_role("button", name="Send").click()
    expect(page.locator(".yours .words")).to_have_text([prompt])
    expect(page.locator(".nms .reply")).to_have_count(1, timeout=20000)
    expect(page.locator(".nms .reply").first).to_contain_text("No AI model has read your message")
    expect(page.locator("#progress")).to_be_hidden()


@pytest.mark.browser
def test_ft37_scripted_browser_restart_and_stale_provider_callback(tmp_path):
    root = tmp_path / "a"
    port = a_free_port()
    home = f"http://127.0.0.1:{port}"
    manifest = make_rehearsal(root, "scripted", port, joining=True)
    with sync_playwright() as play, play.chromium.launch() as browser:
        account, page, asked, errors = _fresh(browser, home)
        stale_context, stale, stale_asked, stale_errors = _fresh(browser, home)
        private = _RehearsalPrivateEvidence(home, page, stale)
        with _pair(root, port, manifest, "scripted", extra_start_window=True):
            page.goto(home)
            expect(page.locator(".being-built")).to_contain_text("invented provider sign-in and a scripted worker")
            page.get_by_role("link", name="Sign in", exact=True).click()
            page.get_by_role("link", name="Continue with Google").click()
            page.get_by_role("link", name="first.advocate@example.com").click()
            register_if_new(page)
            _worked(page, M1)
            _screenshot(page, "S37-A-saved")
            stale.goto(home + "/app")
            stale.get_by_role("link", name="Continue with Microsoft").click()
            expect(stale.get_by_role("link", name="second.advocate@example.com")).to_be_visible()
        _manifest(manifest, joining=False)
        with _pair(root, port, manifest, "scripted", verify_log=_private_transition_log(private, root), extra_start_window=True):
            stale.get_by_role("link", name="second.advocate@example.com").click()
            expect(stale.get_by_role("alert")).to_contain_text("NM is not taking new accounts")
            _screenshot(stale, "S37-A-stale-provider-refused")
            stale.get_by_role("link", name="Continue with Google").click()
            stale.get_by_role("link", name="first.advocate@example.com").click()
            register_if_new(stale)
            expect(stale.get_by_role("heading", name="Start a matter")).to_be_visible()
            page.reload()
            expect(page.locator(".yours .words")).to_have_text([M1])
            expect(page.locator(".nms .reply")).to_have_count(1)
            expect(page.locator("#work")).to_contain_text("invented provider sign-in and a scripted worker")
            _screenshot(page, "S37-A-reopened")
        assert not private.pending_transition
        assert not errors and not stale_errors and all(url.startswith(home + "/") for url in asked + stale_asked)
        account.close()
        stale_context.close()
    assert _effects(root) == (1, 0, [("stand-in",), ("stand-in-review",)])
    assert _inventory(root) == [("message", 1), ("reply", 1)]


def _compatible_copy(destination):
    destination.mkdir()
    for name in ("nm", "standins"):
        shutil.copytree(ROOT / name, destination / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("requirements.txt", "pyproject.toml"):
        shutil.copy2(ROOT / name, destination / name)
    guard = ROOT / "local" / "sitecustomize.py"
    if guard.is_file():
        (destination / "local").mkdir()
        shutil.copy2(guard, destination / "local" / "sitecustomize.py")
    worker = destination / "standins" / "worker.py"
    data = worker.read_text(encoding="utf-8")
    assert "ONE_CALL_TAKES_SECONDS = 4.0" in data
    worker.write_text(data.replace("ONE_CALL_TAKES_SECONDS = 4.0", "ONE_CALL_TAKES_SECONDS = 0.5"), encoding="utf-8")
    assert rehearsal.build_id(destination) != rehearsal.build_id()
    assert rehearsal.compatible(REHEARSAL_SHAPES, destination) == rehearsal.compatible(REHEARSAL_SHAPES)
    return destination


@pytest.mark.browser
def test_it37_password_pair_compatible_reversal_and_stale_form(tmp_path):
    root, port = tmp_path / "a", a_free_port()
    home = f"http://127.0.0.1:{port}"
    alternate = _compatible_copy(tmp_path / "v")
    manifest = make_rehearsal(root, "password-only", port, joining=True)
    builds = [rehearsal.build_id(), rehearsal.build_id(alternate)]
    _manifest(manifest, builds=builds)
    with sync_playwright() as play, play.chromium.launch() as browser:
        account, page, asked, errors = _fresh(browser, home)
        stale_context, stale, stale_asked, stale_errors = _fresh(browser, home)
        private = _RehearsalPrivateEvidence(home, page, stale)
        with _pair(root, port, manifest, "password-only", source=alternate, extra_start_window=True):
            page.goto(home)
            expect(page.locator(".being-built")).to_contain_text("local password sign-in and a scripted worker")
            page.get_by_role("link", name="Sign in", exact=True).click()
            expect(page.get_by_role("link", name="Continue with Google")).to_be_hidden()
            page.get_by_role("button", name="Create an account").click()
            page.get_by_label("Email address").fill(STUDIO)
            page.get_by_label("New password").fill(PASSWORD)
            page.get_by_label("Confirm password").fill(PASSWORD)
            page.get_by_role("button", name="Create account").click()
            expect(page.get_by_role("status")).to_contain_text("Your account is ready")
            page.get_by_label("Password", exact=True).fill(PASSWORD)
            page.get_by_role("button", name="Sign in", exact=True).click()
            register_if_new(page)
            _worked(page, M3)
            _screenshot(page, "S37-B-saved")
            stale.goto(home + "/app")
            stale.get_by_role("button", name="Create an account").click()
            stale.get_by_label("Email address").fill("second@example.test")
            stale.get_by_label("New password").fill(PASSWORD)
            stale.get_by_label("Confirm password").fill(PASSWORD)
        _manifest(manifest, builds=["0" * 64], joining=False)
        before = _snapshot(root)
        assert "store.version_mismatch" in _refused("standins.start", root, port, manifest, "--real-sign-in")
        assert gone(port) and _snapshot(root) == before
        _manifest(manifest, builds=builds, joining=False)
        with _pair(root, port, manifest, "password-only", verify_log=_private_transition_log(private, root), extra_start_window=True):
            stale.get_by_role("button", name="Create account").click()
            expect(stale.get_by_role("alert")).to_contain_text("NM is not taking new accounts")
            _screenshot(stale, "S37-B-stale-form-refused")
            stale.get_by_role("button", name="Back to sign in").click()
            stale.get_by_label("Email address").fill(STUDIO)
            stale.get_by_label("Password", exact=True).fill(PASSWORD)
            stale.get_by_role("button", name="Sign in", exact=True).click()
            register_if_new(stale)
            expect(stale.get_by_role("heading", name="Start a matter")).to_be_visible()
            page.reload()
            expect(page.locator(".yours .words")).to_have_text([M3])
            expect(page.locator(".nms .reply")).to_have_count(1)
            expect(page.locator("#work")).to_contain_text("local password sign-in and a scripted worker")
            _screenshot(page, "S37-B-reopened")
        assert not private.pending_transition
        assert not errors and not stale_errors and all(url.startswith(home + "/") for url in asked + stale_asked)
        account.close()
        stale_context.close()
    assert _effects(root) == (1, 0, [("stand-in",)])
    assert _inventory(root) == [("message", 1), ("reply", 1)]

