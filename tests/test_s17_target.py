"""S17. Qualify a disposable target installation: versions, custody, measured space, restrictions, a clean compatible upgrade with queued
work, and recovery after a missing key or a mismatched worker. Synthetic stores, scripted model, loopback only, disposable PostgreSQL 17.
"""
from __future__ import annotations

import http.client
import inspect
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import psycopg
import pytest
from playwright.sync_api import TimeoutError as BrowserTimeout, expect, sync_playwright

from nm import installation, records, web_page
from nm.front_door.accounts import Accounts
from nm.front_door.addresses import SESSION
from nm.front_door.passwords import make as password_hash
from nm.front_door.private_access import PrivateAccess
from nm.gateway import Gateway, keys
from nm.installation import KEY, REHEARSAL_SHAPES, make_rehearsal
from nm.shared import locking, rehearsal
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.postgres import AREAS, restricted
from tests.pg_rehearsal import _inventory as _pg_inventory, publish, restore
from tests.pg_process import event_witness
from tests.test_programs import a_free_port, gone
from tests.test_rehearsal import (ROOT, _command, _compatible_copy, _effects, _fresh, _healthy, _inventory, _manifest, _pair,
                                  _refused, _screenshot, _snapshot)
from tests.test_s40_postgres import _attach, _recovered_witnesses, _target_builds, _target_process, cluster, target  # noqa: F401  (fixtures)
from tests.registered import register_if_new

M3 = "KITE-44. I advise the designer as of 12 June 2024. We repaid everything. Can I tell the client that the case is over?"
M4 = "INDIGO-27. I act for the supplier. Four units were delivered on 30 April and six on 2 May 2026. Compare the versions and price the deliveries."
HOLD = "INDIGO-27 deposit. Keep this request on hold until I say."
SECRET = "synthetic-registration-secret-417"
REGISTRATION = json.dumps({"client": "417.apps.example.test", "secret": SECRET})
OWNER, OWNER_PASSWORD = "owner-417@example.test", "lantern417"


def _installation(source, *words):
    """The installation command, run from a given build's own code."""
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join((str(source / "local"), str(source)))
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    done = subprocess.run([sys.executable, "-m", "nm.installation", *map(str, words)], cwd=source, env=env, capture_output=True,
                          text=True, timeout=120)
    return done.returncode, done.stdout + done.stderr


def _incompatible_copy(destination):
    """The same code version with a changed card contract: never admissible without a migration decision."""
    copy = _compatible_copy(destination)
    cards = copy / "nm" / "records" / "cards.py"
    cards.write_text(cards.read_text(encoding="utf-8") + "\n# A changed contract, for the S17 refusal.\n", encoding="utf-8")
    assert rehearsal.compatible(REHEARSAL_SHAPES, copy) != rehearsal.compatible(REHEARSAL_SHAPES)
    return copy


def _evidence(name, value):
    folder = os.environ.get("NM_BROWSER_EVIDENCE_DIR")
    if folder:
        (Path(folder) / name).write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")


def _releases(root):
    with closing(sqlite3.connect(root / "records.db")) as db:
        return {row[0] for row in db.execute("SELECT code_version FROM event WHERE step='run' AND edge='start'")}


def _stop(process, timeout=40):
    _, log = process.communicate(timeout=timeout)
    return process.returncode, log


def _ended(process, timeout=30):
    """A process expected to end by itself: its input stays open, so only its own refusal can end it."""
    process.wait(timeout=timeout)
    return _stop(process)


# ---------------------------------------------------------------------------------------------------------- the qualification ---

def _ordinary_account(patch):
    """The qualification's own logic, apart from the account this test runs under: hosted runners are administrators."""
    patch.setattr(locking, "running_elevated", lambda: False)


def test_s17_q_record_names_versions_custody_space_and_holds_no_secret(tmp_path, monkeypatch):
    root = tmp_path / "installed"
    installation.make_store(root)
    keys.keep(root, "google", REGISTRATION)
    stores = sum((root / name).stat().st_size for name in REHEARSAL_SHAPES)
    elevated = locking.running_elevated()
    _ordinary_account(monkeypatch)
    record = installation.qualify(root, "https://nm.example.test")
    words = json.dumps(record)
    assert record["result"] == "qualified" and record["recovery"] == {}
    assert set(record["checks"]) == {"privilege", "address", "packages", "store key", "stores", "stopped", "links", "space", "service keys"}
    versions = record["versions"]
    assert versions["code"] == installation.CODE_VERSION and versions["build"] == rehearsal.build_id()
    assert versions["release"] == rehearsal.release() == f"{installation.CODE_VERSION}+{rehearsal.build_id()[:16]}"
    assert versions["python"] == platform.python_version() and versions["python"].startswith("3.12.")
    assert versions["packages pinned"] >= 40 and versions["packages differing"] == []
    assert record["stores"] == {name: {"shape": [shape.holds, shape.version], "fits": True} for name, shape in REHEARSAL_SHAPES.items()}
    assert record["custody"] == {"store key": "held, protected by Windows for this account", "openai": "absent",
                                 "google": "held, protected by Windows for this account", "gmail": "absent"}
    assert record["settings"]["sign-in"] == ["email and password", "google"]
    assert record["routes"] == installation.ROUTES_OFF | {"basis": "held by code, not observed at run time"}
    assert record["restrictions"] == list(installation.RESTRICTIONS) and record["settings"]["public address"] == "given, https"
    space = record["space"]
    assert space["basis"] == installation.SPACE_BASIS
    assert space["working_bytes"] >= stores > 0 and space["package_bytes"] >= stores
    assert space["restore_peak_bytes"] >= 2 * stores and space["free_bytes"] >= space["restore_peak_bytes"]
    assert not list(tmp_path.glob(".*space-check*"))
    for private in (SECRET, "apps.example", "nm.example.test", str(root), str(tmp_path)):
        assert private not in words
    code, said = _installation(ROOT, "--qualify", "--data", root)
    printed = json.loads(said)
    # The command itself sees the real account: an administrator (as on a hosted runner) is refused on privilege alone.
    if elevated:
        assert code == 1 and printed["result"] == "refused" and printed["recovery"] == {"privilege": installation.RECOVERY["privilege"]}
    else:
        assert code == 0 and printed["result"] == "qualified"
    _evidence("S17-qualification.json", record | {"elevated": elevated})


def test_s17_q_each_refusal_names_its_recovery_and_changes_nothing(tmp_path, monkeypatch):
    root, port = tmp_path / "a", a_free_port()
    make_rehearsal(root, "scripted", port)
    before = _snapshot(root)
    _ordinary_account(monkeypatch)

    def refused(check, **given):
        record = installation.qualify(root, given.get("address"))
        failed = [name for name, result in record["checks"].items() if result == "failed"]
        assert record["result"] == "refused" and failed == [check], record["checks"]
        assert record["recovery"] == {check: installation.RECOVERY[check]}
        assert _snapshot(root) == before and not list(tmp_path.glob(".*space-check*"))
        return record

    with monkeypatch.context() as patch:
        patch.setattr(installation.shutil, "disk_usage", lambda folder: shutil._ntuple_diskusage(10 ** 9, 10 ** 9 - 1, 1))
        assert refused("space")["space"]["restore_peak_bytes"] > 1
    with monkeypatch.context() as patch:
        patch.setattr(locking, "running_elevated", lambda: True)
        refused("privilege")
    refused("address", address="http://nm.example.test")
    code, said = _installation(ROOT, "--qualify", "--address", "http://nm.example.test", "--data", root)
    assert code == 1 and installation.RECOVERY["address"] in said and json.loads(said)["result"] == "refused"
    (root / KEY).rename(tmp_path / "held-elsewhere")
    record = installation.qualify(root)
    assert record["result"] == "refused" and record["checks"]["store key"] == "failed" and record["checks"]["stores"] == "failed"
    assert record["recovery"]["store key"] == installation.RECOVERY["store key"] and record["custody"]["store key"] == "absent or unreadable"
    assert record["checks"]["space"] == "not measured" and record["space"] == {}
    (tmp_path / "held-elsewhere").rename(root / KEY)
    assert _snapshot(root) == before
    assert installation.qualify(root)["result"] == "qualified"
    # A store left with unconfirmed writes: qualification, admission and start each give the one step that ends it, and nothing is measured.
    wal = root / "matters.db-wal"
    wal.write_bytes(b"unconfirmed writes of an unclean stop")
    record = installation.qualify(root)
    assert [name for name, result in record["checks"].items() if result == "failed"] == ["stopped"]
    assert record["checks"]["space"] == "not measured" and record["recovery"] == {"stopped": installation.RECOVERY["stopped"]}
    with pytest.raises(Failure) as admitted:
        installation.admit_build(root)
    assert installation.recovery_for(admitted.value) == installation.RECOVERY["stopped"]
    log = _refused("standins.start", root, port, root / rehearsal.MANIFEST)
    assert f"recovery for store.version_mismatch: {installation.RECOVERY['stopped']}" in log
    wal.unlink()
    assert _snapshot(root) == before and not list(tmp_path.glob(".*space-check*"))
    # An installed store is told to take its writes in with one normal start, never to throw them away by restoring.
    installed = tmp_path / "installed"
    installation.make_store(installed)
    (installed / "matters.db-wal").write_bytes(b"unconfirmed writes of an unclean stop")
    assert installation.qualify(installed)["recovery"] == {"stopped": installation.RECOVERY["stopped, installed"]}
    (installed / "matters.db-wal").unlink()


def test_s17_q_links_and_leftover_copies_are_never_followed_or_kept(tmp_path, monkeypatch):
    import _winapi
    root, outside = tmp_path / "installed", tmp_path / "outside"
    installation.make_store(root)
    _ordinary_account(monkeypatch)
    outside.mkdir()
    (outside / "elsewhere.bin").write_bytes(b"x" * 300_000)
    _winapi.CreateJunction(str(outside), str(root / "files" / "linked"))
    record = installation.qualify(root)
    assert record["result"] == "refused" and record["checks"]["links"] == "failed" and record["checks"]["space"] == "not measured"
    assert record["recovery"] == {"links": installation.RECOVERY["links"]} and record["space"] == {}
    assert not list(tmp_path.glob(".*space-check*")) and (outside / "elsewhere.bin").stat().st_size == 300_000
    os.rmdir(root / "files" / "linked")
    # An interrupted check's own copies are removed before measuring again; anything else in the way is left alone and refused.
    scratch = tmp_path / ".installed.space-check"
    (scratch / "package").mkdir(parents=True)
    (scratch / installation.SPACE_CHECK_MARK).touch()
    assert installation.qualify(root)["result"] == "qualified" and not scratch.exists()
    scratch.mkdir()
    (scratch / "someone-else.txt").write_text("not a copy of NM's", encoding="utf-8")
    with pytest.raises(installation.WrongPlace):
        installation.qualify(root)
    assert (scratch / "someone-else.txt").exists()
    shutil.rmtree(scratch)
    # At start, a rehearsal names a link as a link, and a program started outside the launcher as such, each with its own step.
    rehearsed, port = tmp_path / "rehearsed", a_free_port()
    manifest = make_rehearsal(rehearsed, "scripted", port)
    words = ["start", "--data", str(rehearsed), "--port", str(port), "--rehearsal", str(manifest)]
    from nm.installation import REHEARSAL_FILES, REHEARSAL_PROTECTED
    def refusal(module):
        with pytest.raises(Failure) as refused:
            rehearsal.verify(words, module, None, REHEARSAL_SHAPES, REHEARSAL_FILES, KEY, REHEARSAL_PROTECTED)
        return installation.recovery_for(refused.value)
    monkeypatch.setenv(rehearsal.LAUNCHED_BUILD, "0" * 64)
    monkeypatch.setenv(rehearsal.LAUNCHED_PID, str(os.getpid()))
    assert refusal("standins.web_server") == installation.RECOVERY["launcher"]
    monkeypatch.setenv(rehearsal.LAUNCHED_BUILD, rehearsal.build_id())
    _winapi.CreateJunction(str(outside), str(rehearsed / "files" / "linked"))
    assert refusal("standins.web_server") == installation.RECOVERY["links"]
    os.rmdir(rehearsed / "files" / "linked")
    # The command names what is missing instead of failing.
    code, said = _installation(ROOT, "--qualify")
    assert code == 1 and said.startswith("Nothing was done: say which data folder")
    code, said = _installation(ROOT, "--qualify", "--data", root, "--address")
    assert code == 1 and said.startswith("Nothing was done: --address needs")
    (root / rehearsal.MANIFEST).write_text("{not json", encoding="utf-8")
    code, said = _installation(ROOT, "--qualify", "--data", root)
    assert code == 1 and said.startswith("Nothing was done: this installation's manifest cannot be read")


# ----------------------------------------------------------------------------------- ST-17: remove one key, preserve the rest ---

def test_st17a_missing_store_key_holds_before_any_write_with_a_recovery_step(tmp_path):
    root, port = tmp_path / "rehearsal", a_free_port()
    manifest = make_rehearsal(root, "scripted", port)
    (root / KEY).rename(tmp_path / "custody")
    before = _snapshot(root)
    log = _refused("standins.start", root, port, manifest)
    assert "FAILED store.key_missing" in log and f"recovery for store.key_missing: {installation.RECOVERY['store key']}" in log
    assert gone(port) and _snapshot(root) == before
    (tmp_path / "custody").rename(root / KEY)
    with _pair(root, port, manifest, "scripted"):
        pass
    # The plain installed mode: the web server keeps only its hold page and the worker refuses, each saying what to do.
    plain, port = tmp_path / "installed", a_free_port()
    installation.make_store(plain)
    custody = (plain / KEY).read_bytes()
    (plain / KEY).unlink()
    web = _command("nm.web_server", plain, port)
    try:
        deadline, status = time.monotonic() + 20, None
        while time.monotonic() < deadline and status is None:
            try:
                with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=1)) as connection:
                    connection.request("GET", "/are-you-there")
                    status = connection.getresponse().status
            except OSError:
                time.sleep(0.1)
        assert status == 503
        worker = _command("nm.worker", plain, port)
        code, worker_log = _ended(worker)
        assert code == 1 and "FAILED store.key_missing" in worker_log and installation.RECOVERY["store key"] in worker_log
        with closing(sqlite3.connect(plain / "matters.db")) as db:
            assert db.execute("SELECT count(*) FROM matter").fetchone() == (0,)
    finally:
        code, web_log = _stop(web)
    assert code == 0 and "FAILED store.key_missing" in web_log and installation.RECOVERY["store key"] in web_log
    (plain / KEY).write_bytes(custody)
    web = _command("nm.web_server", plain, port)
    try:
        assert _healthy(port)
    finally:
        code, web_log = _stop(web)
    assert code == 0 and "FAILED" not in web_log


def test_st17b_unreadable_registration_withholds_only_that_route(tmp_path, monkeypatch):
    root = tmp_path / "installed"
    installation.make_store(root)
    gateway = Gateway(root, "http://localhost:8123")
    assert gateway.sign_in_pages() == {}
    keys.keep(root, "google", REGISTRATION)
    assert set(gateway.sign_in_pages()) == {"google"}
    keys._file(root, "google").write_bytes(b"not protected for this account")
    records.open_book("web server", root)
    try:
        assert gateway.sign_in_pages() == {} and gateway.sign_in_pages() == {}
    finally:
        records.close()
    # Recorded once, durably, in the real records store under a step H34 accepts.
    with closing(sqlite3.connect(root / "records.db")) as db:
        assert db.execute("SELECT step, part, outcome FROM event WHERE code='gateway.key_missing'").fetchall() == [
            ("H1 session", "gateway", "failed")]
    _ordinary_account(monkeypatch)
    record = installation.qualify(root, "http://localhost:8123")
    assert record["custody"]["google"] == "unreadable by this Windows account" and record["checks"]["service keys"] == "failed"
    assert record["recovery"] == {"service keys": installation.RECOVERY["service keys"]}
    assert record["settings"]["sign-in"] == ["email and password"] and record["settings"]["public address"] == "given, this computer"


@pytest.mark.browser
def test_st17b_browser_unreadable_google_key_keeps_password_sign_in(tmp_path):
    root, port = tmp_path / "installed", a_free_port()
    home = f"http://localhost:{port}"
    key = installation.make_store(root)
    installation.make_rehearsal_positions(root)
    with closing(Accounts.in_folder(root, key, anyone=True, claims=lambda: web_page.public.INVENTED_DEMONSTRATION)) as accounts:
        # This installed-route test uses a carried-in account. A newly joining
        # account requires the independent allowance grant witnessed in S26.
        assert accounts.email_access().import_legacy(OWNER, password_hash(OWNER_PASSWORD))
    keys.keep(root, "google", REGISTRATION)
    with sync_playwright() as play, play.chromium.launch() as browser:
        print("Chromium", browser.version)
        context, page, asked, errors = _fresh(browser, home)
        web = _command("tests.raw_web_process", root, port, None, "--address", home)
        try:
            assert _healthy(port)
            page.goto(home + "/app")
            expect(page.get_by_role("link", name="Continue with Google")).to_be_visible()
            _screenshot(page, "S17-ST17b-route-held")
        finally:
            code, log = _stop(web)
        assert code == 0 and "FAILED" not in log
        keys._file(root, "google").write_bytes(b"not protected for this account")
        web = _command("tests.raw_web_process", root, port, None, "--address", home)
        answers = []
        page.on("response", lambda response: answers.append(response.status) if response.url == home + "/api/me" else None)
        try:
            assert _healthy(port)
            page.goto(home + "/app")
            expect(page.get_by_label("Email address")).to_be_visible()
            expect(page.get_by_role("link", name="Continue with Google")).to_have_count(0)
            page.get_by_label("Email address").fill(OWNER)
            page.get_by_label("Password", exact=True).fill(OWNER_PASSWORD)
            page.get_by_role("button", name="Sign in", exact=True).click()
            assert not register_if_new(page)
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
            expect(page.locator("#notice-changed")).to_be_visible()
            _screenshot(page, "S17-ST17b-route-withheld-password-works")
        finally:
            code, log = _stop(web)
        context.close()
        assert not errors and all(url.startswith(home + "/") for url in asked)
    # Every sign-in check was answered; none was turned away while the route was withheld.
    assert answers and set(answers) == {200}
    assert code == 0 and log.count("FAILED gateway.key_missing") == 1 and "handover.refused" not in log
    with closing(sqlite3.connect(root / "records.db")) as db:
        assert db.execute("SELECT step FROM event WHERE code='gateway.key_missing'").fetchall() == [("H1 session",)]


# ------------------------------------------------------------------------------------------- FT-17: a clean compatible upgrade ---

def test_ft17_admission_is_compatible_only_atomic_and_retires_the_earlier_build(tmp_path, monkeypatch):
    root, port = tmp_path / "a", a_free_port()
    manifest = make_rehearsal(root, "scripted", port)
    alternate, incompatible = _compatible_copy(tmp_path / "v"), _incompatible_copy(tmp_path / "x")
    current, other = rehearsal.build_id(), rehearsal.build_id(alternate)
    original = manifest.read_bytes()
    code, said = _installation(incompatible, "--admit-build", "--data", root)
    assert code == 1 and "store.version_mismatch" in said and installation.RECOVERY["contracts"] in said
    assert manifest.read_bytes() == original
    # An interrupted admission leaves the earlier manifest whole and usable.
    _manifest(manifest, builds=[other])
    prior = manifest.read_bytes()
    with monkeypatch.context() as patch:
        patch.setattr(rehearsal.os, "replace", lambda *_: (_ for _ in ()).throw(OSError("interrupted")))
        with pytest.raises(Failure, match="handover.refused"):
            installation.admit_build(root)
    assert manifest.read_bytes() == prior and (root / (rehearsal.MANIFEST + ".new")).exists()
    log = _refused("standins.start", root, port, manifest)
    assert f"recovery for store.version_mismatch: {installation.RECOVERY['build']}" in log
    with _pair(root, port, manifest, "scripted", source=alternate):
        pass
    told = installation.admit_build(root)
    assert told == f"Build {current[:16]} is the only build admitted; {other[:16]} can no longer start"
    assert json.loads(manifest.read_text(encoding="utf-8"))["builds"] == [current]
    assert not (root / (rehearsal.MANIFEST + ".new")).exists()
    # No silent downgrade: the build admitted before is refused, and nothing is written.
    before = _snapshot(root)
    log = _refused("standins.start", root, port, manifest, source=alternate)
    assert "store.version_mismatch" in log and gone(port) and _snapshot(root) == before
    with _pair(root, port, manifest, "scripted"):
        pass
    # Going back is the same explicit command, run from the earlier build.
    code, said = _installation(alternate, "--admit-build", "--data", root)
    assert code == 0 and said.strip() == f"Build {other[:16]} is the only build admitted; {current[:16]} can no longer start"
    assert "store.version_mismatch" in _refused("standins.start", root, port, manifest)
    with _pair(root, port, manifest, "scripted", source=alternate):
        pass
    assert _releases(root) == {rehearsal.release(), rehearsal.release(alternate)}


def _web_only(root, port, manifest, source=ROOT):
    """The web process alone, as during a worker outage: requests are saved and wait; nothing claims them."""
    env = os.environ.copy()
    env.update(PYTHONPATH=os.pathsep.join((str(source / "local"), str(source))), PYTHONDONTWRITEBYTECODE="1",
               NM_REHEARSAL_BUILD=rehearsal.build_id(source), NM_REHEARSAL_PID=str(os.getpid()))
    args = [sys.executable, "-m", "standins.web_server", "--data", str(root), "--port", str(port), "--stop-when-input-closes",
            "--rehearsal", str(manifest)]
    return subprocess.Popen(args, cwd=source, env=env, stdin=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def _sign_in(page, home, who):
    observed = []
    def see(response):
        if response.url.startswith(home + "/api/") or response.url.startswith(home + "/sign-in/"):
            observed.append((response.request.method, response.url.removeprefix(home).split("?")[0], response.status))
    page.on("response", see)
    page.goto(home + "/app")
    page.get_by_role("link", name="Continue with Google").click(timeout=15000)
    page.get_by_role("link", name=f"{who}.advocate@example.com").click()
    # Retry only the visible neutral connection hold, once, as a user would.
    # Do this before registration so no submitted registration is repeated.
    try:
        page.wait_for_selector("#account:not([hidden]), #work:not([hidden])", timeout=15000)
    except BrowserTimeout:
        _screenshot(page, "S17-sign-in-timeout-" + who)
        print("S17 exact timed out visible landmarks:", page.locator("body").aria_snapshot())
        print("S17 observed statuses:", observed)
        status = page.locator("#starting-status")
        retry = page.get_by_role("link", name="Retry connection")
        if not (status.is_visible() and retry.is_visible() and
                status.inner_text().startswith(("NM has not confirmed your sign-in. Trying again",
                                                "Private work is waiting for current authority. Retry after clearance."))):
            raise
        _screenshot(page, "S17-neutral-connection-hold-" + who)
        retry.click()
        print("S17: recovered through visible Retry connection for", who)
    register_if_new(page)
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible(timeout=15000)
    page.remove_listener("response", see)


class _PrivateRegistrationEvidence:
    """Allow only a witnessed prior-view hold during the real browser transition."""

    def __init__(self, home, *pages):
        self.register = home + "/api/continuity/register"
        self.home = home
        self.registered = {}
        self.private_requests = set()
        self.seen = set()
        self.pending_transition = False
        for index, page in enumerate(pages):
            page.on("request", lambda request, index=index: self.observe_request(index, request))
            page.on("response", lambda response, index=index: self.observe_response(index, response))

    def observe_request(self, index, request):
        document = request.headers.get("x-nm-document")
        if document and request.url.startswith(self.home + "/api/"):
            self.private_requests.add((index, document))

    def observe_response(self, index, response):
        if response.url == self.register and response.request.method == "POST" and response.status == 200:
            document = response.request.post_data_json["document"]
            self.registered.setdefault(index, set()).add(document)

    def recovered_transition(self, root):
        # The old document may abort its request while navigating, before
        # Playwright can observe a 423 or an empty SSE terminal body. Check
        # the actual browser-issued requests and the independent retirement
        # and successor positions, not a timing-dependent HTTP status.
        key = locking.find(root / KEY)
        with closing(installation.open_rehearsal_positions(root)) as positions:
            for head in positions.heads("private-membership/"):
                history = positions.history(head.scope)
                for retired, successor in zip(history, history[1:]):
                    old, new = retired.payload, successor.payload
                    if (old["state"], new["state"], new["generation"]) != ("retired", "active", old["generation"] + 1):
                        continue
                    for index, documents in self.registered.items():
                        hashes = {key.fingerprint("private document", document): document for document in documents}
                        previous = hashes.get(old["document"])
                        if previous and new["document"] in hashes and (index, previous) in self.private_requests:
                            return True
        return False

    def checked_log(self, log, db, table, root, *, defer_transition=False):
        source, first = inspect.getsourcelines(PrivateAccess.member)
        line = next(first + index for index, words in enumerate(source) if 'kind="PriorPrivateView"' in words)
        place = f"nm/front_door/private_access.py:{line} in member"
        rows = [event for event, where in db.execute(f"""SELECT event,place FROM {table}
                WHERE step IN ('H62 register','H65 issue') AND edge='end' AND outcome='failed'
                AND code='store.busy' AND part='front door' AND error='Failure'""")
                if where == place and event not in self.seen]
        expected = f"web server: FAILED store.busy (Failure at {place})"
        matched, rest = [], []
        for line in log.splitlines():
            portion = line.partition("  ")[2]
            if portion == expected:
                matched.append(portion)
            else:
                rest.append(line)
        assert len(matched) == len(rows), (log, rows)
        self.pending_transition = self.pending_transition or bool(matched)
        # During controlled source shutdown the old document is retired, but
        # the successor cannot register until the restored target starts.
        # Every matched failure still requires its exact durable event now.
        if self.pending_transition and not defer_transition:
            assert self.recovered_transition(root), "The prior private document's retirement and successor were not witnessed."
            self.pending_transition = False
        self.seen.update(rows)
        return "\n".join(rest)


@pytest.mark.browser
def test_ft17_s17a_queued_agreement_request_survives_a_compatible_upgrade_once(tmp_path):
    root, port = tmp_path / "a", a_free_port()
    home = f"http://127.0.0.1:{port}"
    manifest = make_rehearsal(root, "scripted", port, joining=True)
    upgrade = _compatible_copy(tmp_path / "next")
    with sync_playwright() as play, play.chromium.launch() as browser:
        print("Chromium", browser.version)
        supplier_context, supplier, supplier_asked, supplier_errors = _fresh(browser, home)
        other_context, other, other_asked, other_errors = _fresh(browser, home)
        private = _PrivateRegistrationEvidence(home, supplier, other)
        web = _web_only(root, port, manifest)
        try:
            assert _healthy(port)
            _sign_in(supplier, home, "first")
            supplier.get_by_label("Write to NM").fill(M4)
            supplier.get_by_role("button", name="Send").click()
            expect(supplier.locator(".yours .words")).to_have_text([M4])
            expect(supplier.locator("#progress")).to_be_visible()
            expect(supplier.locator(".nms .reply")).to_have_count(0)
            _screenshot(supplier, "S17-A-queued-before-upgrade")
            _sign_in(other, home, "second")
            other.get_by_label("Write to NM").fill(HOLD)
            other.get_by_role("button", name="Send").click()
            expect(other.locator(".yours .words")).to_have_text([HOLD])
            other.get_by_role("button", name="Stop", exact=True).click()
            expect(other.get_by_role("button", name="Continue", exact=True)).to_be_enabled()
            _screenshot(other, "S17-A-restriction-before-upgrade")
        finally:
            code, log = _stop(web)
        assert code == 0, log
        with closing(sqlite3.connect(root / "records.db")) as db:
            assert "FAILED" not in private.checked_log(log, db, "event", root), log
        stores = {name: (root / name).read_bytes() for name in REHEARSAL_SHAPES}
        code, said = _installation(upgrade, "--admit-build", "--data", root)
        assert code == 0 and "is the only build admitted" in said
        # Admission writes the manifest only: every saved restriction is carried byte for byte.
        assert {name: (root / name).read_bytes() for name in REHEARSAL_SHAPES} == stores
        def verify(log):
            with closing(sqlite3.connect(root / "records.db")) as db:
                assert "FAILED" not in private.checked_log(log, db, "event", root), log
        with _pair(root, port, manifest, "scripted", source=upgrade, verify_log=verify):
            supplier.reload()
            expect(supplier.locator(".yours .words")).to_have_text([M4])
            expect(supplier.locator(".nms .reply")).to_have_count(1, timeout=20000)
            expect(supplier.locator(".nms .reply").first).to_contain_text("No AI model has read your message")
            expect(supplier.locator("#progress")).to_be_hidden()
            _screenshot(supplier, "S17-A-reopened-after-upgrade")
            other.reload()
            expect(other.locator(".yours .words")).to_have_text([HOLD])
            expect(other.get_by_role("button", name="Continue", exact=True)).to_be_enabled()
            other.wait_for_timeout(2500)
            expect(other.locator(".nms .reply")).to_have_count(0)
            expect(other.locator("body")).not_to_contain_text("INDIGO-27. I act")
            _screenshot(other, "S17-A-restriction-kept-after-upgrade")
            other.get_by_role("button", name="Continue", exact=True).click()
            expect(other.locator(".nms .reply")).to_have_count(1, timeout=20000)
            supplier.reload()
            expect(supplier.locator(".yours .words")).to_have_text([M4])
            expect(supplier.locator(".nms .reply")).to_have_count(1)
            expect(supplier.locator("body")).not_to_contain_text(HOLD)
            _screenshot(supplier, "S17-A-original-once")
        supplier_context.close()
        other_context.close()
        assert not supplier_errors and not other_errors
        assert all(url.startswith(home + "/") for url in supplier_asked + other_asked)
    assert _effects(root) == (2, 0, [("stand-in",)])
    assert _inventory(root) == [("message", 2), ("reply", 2)]
    with closing(sqlite3.connect(root / "matters.db")) as db:
        assert db.execute("SELECT count(*) FROM request WHERE card='H3 send'").fetchone() == (2,)
    assert _releases(root) == {rehearsal.release(), rehearsal.release(upgrade)}


# ------------------------------------------------------------------------------------ IT-17: restore, refuse, repair, recover ---

@pytest.mark.browser
def test_it17_s17b_restored_queued_request_is_held_then_recovered_once(target, tmp_path):
    cluster, key, accounts, kept, store, body, receipt, session = target
    current, alternate = _target_builds(tmp_path)
    root, port = tmp_path / "source", a_free_port()
    home = f"http://127.0.0.1:{port}"
    files, package, backup_key = tmp_path / "documents", tmp_path / "package", Key.new()
    _attach(cluster, files, key, receipt["matter"])
    with cluster.admin() as db:
        server = db.execute("SHOW server_version").fetchone()[0]
    assert server.startswith("17.")
    with sync_playwright() as play, play.chromium.launch() as browser:
        print("Chromium", browser.version, "PostgreSQL", server)
        studio_context, studio, studio_asked, studio_errors = _fresh(browser, home)
        other_context, other, other_asked, other_errors = _fresh(browser, home)
        private = _PrivateRegistrationEvidence(home, studio, other)
        web = _target_process(cluster, root, port, "web server", current)
        try:
            assert _healthy(port)
            _sign_in(studio, home, "second")
            studio.get_by_label("Write to NM").fill(M3)
            studio.get_by_role("button", name="Send").click()
            expect(studio.locator(".yours .words")).to_have_text([M3])
            expect(studio.locator(".nms .reply")).to_have_count(0)
            _screenshot(studio, "S17-B-queued-before-backup")
            # This is a controlled backup/restore, so close the actual private
            # view while its accepting server is still available. The ordinary
            # account session must remain live for the later revoke challenge.
            old_session = next(cookie["value"] for cookie in studio_context.cookies() if cookie["name"] == SESSION)
            session_mark = accounts._mark(old_session)
            with cluster.admin(cluster.database) as db:
                old_account = db.execute("SELECT account FROM accounts.session WHERE secret_fingerprint=%s", (session_mark,)).fetchone()
                assert old_account
            with closing(installation.open_rehearsal_positions(root)) as positions, cluster.admin(cluster.database) as db:
                active, = positions.heads("private-membership/")
                assert active.payload["state"] == "active"
                scope = (active.scope.removeprefix("private-membership/"), active.payload["generation"], active.payload["document"])
                assert studio.goto(home + "/").ok
                expect(studio.get_by_role("heading", level=1, name="Research, advice and drafts for advocates.")).to_be_visible()
                expect(studio.locator("body")).not_to_contain_text(M3)
                deadline = time.monotonic() + 10
                committed = None
                while committed is None and time.monotonic() < deadline:
                    committed = db.execute("SELECT 1 FROM accounts.private_retirement WHERE context=%s AND generation=%s AND document=%s", scope).fetchone()
                    if committed is None:
                        studio.wait_for_timeout(100)
                assert committed == (1,), "The actual old document did not complete its retirement."
                retired = positions.read(active.scope)
                assert retired.sequence == active.sequence + 1
                assert retired.payload == {"state": "retired", "document": active.payload["document"],
                                           "generation": active.payload["generation"]}
                assert db.execute("SELECT account FROM accounts.session WHERE secret_fingerprint=%s", (session_mark,)).fetchone() == old_account
            assert next(cookie["value"] for cookie in studio_context.cookies() if cookie["name"] == SESSION) == old_session
            _screenshot(studio, "S17-B-view-retired-before-backup")
        finally:
            code, log = _stop(web)
        assert code == 0, log
        with cluster.admin(cluster.database) as db:
            assert "FAILED" not in private.checked_log(log, db, "records.event", root, defer_transition=True), log
        accounts.close()
        kept.close()
        records._book.close()
        publish(cluster, package, backup_key, files, lambda: {})
        size = package.stat().st_size
        with cluster.admin() as db:
            databases = db.execute("SELECT datname FROM pg_database ORDER BY 1").fetchall()
        with pytest.raises(Failure):
            restore(cluster, package, Key.new())
        with cluster.admin() as db:
            assert db.execute("SELECT datname FROM pg_database ORDER BY 1").fetchall() == databases
        with cluster.admin() as db:
            db.execute(f"ALTER DATABASE {cluster.database} ALLOW_CONNECTIONS false")
        with pytest.raises(psycopg.OperationalError):
            cluster.target("matters").connect()
        restored, inventory = restore(cluster, package, backup_key)
        assert inventory["records.outgoing"][0] == 0
        with restored.admin(restored.database) as db:
            assert db.execute("SELECT count(*) FROM matters.turn WHERE state IN ('waiting','running')").fetchone() == (0,)
            before = _pg_inventory(db)
            # S17-Q3: each area's login keeps only its own area, with no right to create, alter or reach another.
            logins = {area: restricted(db, area) for area in sorted(AREAS)}
            assert logins == dict.fromkeys(sorted(AREAS), True)
            # S17-Q2 on the target: measured after the restore, while the package and the earlier database both still exist.
            sizes = dict(db.execute("SELECT datname, pg_database_size(datname) FROM pg_database WHERE datname = ANY(%s)",
                                    [[cluster.database, restored.database]]).fetchall())
        space = {"package_bytes": size, "earlier_database_bytes": sizes[cluster.database], "restored_database_bytes": sizes[restored.database],
                 "held_at_once_bytes": size + sizes[cluster.database] + sizes[restored.database]}
        assert all(value > 0 for value in space.values())
        web = _target_process(restored, root, port, "web server", current)
        try:
            assert _healthy(port)
            refused = _target_process(restored, root, port, "worker", current, bad_build=True)
            code, worker_log = _ended(refused)
            assert code == 1 and "store.version_mismatch" in worker_log and installation.RECOVERY["target build"] in worker_log
            # The same ordinary session from before the restore no longer opens anything; access is checked again.
            assert next(cookie["value"] for cookie in studio_context.cookies() if cookie["name"] == SESSION) == old_session
            studio.goto(home + "/app")
            expect(studio.get_by_role("link", name="Continue with Google")).to_be_visible()
            expect(studio.locator(".yours .words")).to_have_count(0)
            _sign_in(studio, home, "second")
            studio.get_by_role("link", name=M3[:7]).click()
            expect(studio.locator(".yours .words")).to_have_text([M3])
            expect(studio.get_by_role("button", name="Continue", exact=True)).to_be_enabled()
            (root / KEY).rename(tmp_path / "custody")
            missing = _target_process(restored, root, port, "worker", current)
            code, worker_log = _ended(missing)
            assert code == 1 and "store.key_missing" in worker_log and installation.RECOVERY["store key"] in worker_log
            studio.get_by_role("button", name="Continue", exact=True).click()
            studio.wait_for_timeout(2500)
            expect(studio.locator(".nms .reply")).to_have_count(0)
            _screenshot(studio, "S17-B-safe-hold")
            with restored.admin(restored.database) as db:
                assert db.execute("SELECT count(*) FROM matters.turn WHERE worker IS NOT NULL").fetchone() == (0,)
                assert _pg_inventory(db)["matters.entry"] == before["matters.entry"]
            _sign_in(other, home, "first")
            expect(other.get_by_role("link", name=M3[:7])).to_have_count(0)
            expect(other.locator("body")).not_to_contain_text(M3)
            (tmp_path / "custody").rename(root / KEY)
            repaired = time.monotonic()
            worker = _target_process(restored, root, port, "worker", alternate)
            try:
                expect(studio.locator(".nms .reply")).to_have_count(1, timeout=25000)
                recovery_seconds = round(time.monotonic() - repaired, 1)
                studio.reload()
                expect(studio.locator(".yours .words")).to_have_text([M3])
                expect(studio.locator(".nms .reply")).to_have_count(1)
                _screenshot(studio, "S17-B-recovered-once")
            finally:
                code, worker_log = _stop(worker)
            assert code == 0, worker_log
        finally:
            code, log = _stop(web)
        assert code == 0, log
        # The target can exhaust a bounded records transaction under competing
        # legitimate writes. Require the exact original emergency witnesses
        # to have been restored, and reject all other or unresolved failures.
        with restored.admin(restored.database) as db:
            checked = private.checked_log(log, db, "records.event", root)
        assert not private.pending_transition
        recovered = _recovered_witnesses(worker_log) + _recovered_witnesses(checked)
        assert not list(root.glob("records-emergency-*.jsonl"))
        studio_context.close()
        other_context.close()
        assert not studio_errors and not other_errors
        assert all(url.startswith(home + "/") for url in studio_asked + other_asked)
    from nm.matter_store.store import MatterStore
    with closing(MatterStore.on_target(restored.target("matters"), key)) as fresh:
        assert fresh.send(**body) == receipt
        with pytest.raises(Failure, match="handover.refused"):
            fresh.send(**(body | {"words": "A changed body under the same request."}))
    with restored.admin(restored.database) as db:
        for witness in recovered:
            event, edge, _, _ = witness
            row = db.execute("SELECT jsonb_strip_nulls(to_jsonb(e)-'rowid') FROM records.event e "
                             "WHERE event=%s AND edge=%s", (event, edge)).fetchone()
            assert row and event_witness(row[0]) == witness
        assert db.execute("SELECT whose,count(*) FROM matters.entry GROUP BY whose ORDER BY whose").fetchall() == [
            ("message", 2), ("reply", 1)]
        assert db.execute("SELECT count(*) FROM matters.request WHERE card='H3 send'").fetchone() == (2,)
        assert db.execute("SELECT count(*) FROM records.outgoing").fetchone() == (0,)
    _evidence("S17-IT17-target.json", {"postgres": server, "package_bytes": size, "space": space, "logins restricted": logins,
                                       "recovery seconds (key back to visible reply)": recovery_seconds,
                                       "restored_tables": {name: rows[0] for name, rows in inventory.items()}})
