"""S2: interrupt the actual SQLite writers and reconcile independently."""
from __future__ import annotations

import json
import os
import socket
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from playwright.sync_api import Error, expect, sync_playwright

from nm import installation, matter_store, records, web_page
from nm.front_door.accounts import Accounts
from nm.front_door.door import Parts
from nm.front_door.server import build
from nm.records.journal import Journal, deadline
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.protected_position import Positions
from nm.web_server import serving
from standins.gateway import Scripted
from standins.web_server import add_the_pretend_page, sign_in_page
from tests.registered import register_if_new
from standins.gateway import ISSUERS

ROOT = Path(__file__).resolve().parents[1]
WHEN = datetime(2026, 12, 18, 11, 0, tzinfo=clock.INDIA)
PRIVATE = "S2 invented private marker quartz prism 619"
EMAIL = "quartz.private.619@example.test"
PASSWORD = "riverfoot42"
PROVIDER = "quartz-provider-private-marker-619"
M1 = "AMBER-41. I act for the receiving desk. When was our contractual reply due?"
M2 = "OCHRE-14. I act for the payee. Give me the documents we need for this cheque."


@pytest.fixture
def disk(tmp_path):
    folder = tmp_path / "store"
    key = installation.make_store(folder)
    positions = Positions.make(tmp_path / "positions.db", Key.new())
    positions.commit("private-fault-gate", 0, "synthetic-fixture-start", {"state": "clear"})
    account_files = Accounts.in_folder(folder, key, anyone=True, claims=lambda: web_page.public.INVENTED_DEMONSTRATION, positions=positions)
    kept = matter_store.open_store(folder, key)
    records.open_book("S2", folder)
    try:
        yield folder, key, account_files, kept, matter_store.asked_by_card(kept), records._book
    finally:
        kept.close()
        account_files.close()
        positions.close()
        records.close()


def _rows(folder, file, sql, args=()):
    with closing(sqlite3.connect(folder / file)) as db:
        return db.execute(sql, args).fetchall()


def _interrupted(writer, phase):
    @contextmanager
    def interrupted():
        with writer() as transaction:
            yield transaction
            if phase == "before":
                raise Failure("store.write_failed")
        if phase == "after":
            raise Failure("store.write_failed")
    return interrupted


def _send(store, account, request, text=PRIVATE, matter="new"):
    return store.send(account=account, matter=matter, request=request, words=text, expected_revision=0)


def _request_receipt(folder, account, request):
    return _rows(folder, "matters.db", "SELECT answer, at FROM request WHERE account=? AND number=?", (account, request))


def _entries(folder, matter):
    return _rows(folder, "matters.db", "SELECT number, id, whose, at FROM entry WHERE matter=? ORDER BY number", (matter,))


def _journal(folder):
    return folder / "records-emergency-S2.jsonl"


def _journal_items(folder):
    return [json.loads(line) for line in _journal(folder).read_text(encoding="utf-8").splitlines()]


def _event_rows(folder, event):
    return _rows(folder, "records.db", "SELECT event, edge, at, outcome FROM event WHERE event=? ORDER BY rowid", (event,))


def _matter_events(folder, request):
    return _rows(folder, "records.db", "SELECT event, edge, at, outcome FROM event WHERE belongs_to=? AND step='H3 send' ORDER BY rowid", (request,))


def _outgoing(folder):
    return _rows(folder, "records.db", "SELECT count(*) FROM outgoing")[0][0]


def _private_absent(folder, *markers):
    for path in folder.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            for marker in markers:
                assert all(marker.encode(encoding) not in data for encoding in ("utf-8", "utf-16le", "utf-16be")), path.name


@pytest.mark.parametrize("phase", ["before", "after"])
def test_ft2_account_interrupted_commit_preserves_identity(disk, monkeypatch, phase):
    folder, key, accounts, _, _, _ = disk
    with clock.set_to(WHEN):
        control = accounts.enter("google", "unaffected-control", "control@example.test", confirmed=True, issuer=ISSUERS["google"])
        control_id = accounts.who(control)
        # S24: an identity is kept by the issuer that vouches for it and its own number there.
        way = key.fingerprint("identity", ISSUERS["google"], PROVIDER)
        with monkeypatch.context() as fault:
            fault.setattr(accounts._database, "writing", _interrupted(accounts._database.writing, phase))
            with pytest.raises(Failure, match="store.write_failed"):
                accounts.enter("google", PROVIDER, EMAIL, confirmed=True, issuer=ISSUERS["google"])
        saved = _rows(folder, "accounts.db", "SELECT account FROM identity WHERE fingerprint=?", (way,))
        assert len(saved) == (phase == "after")
        counts = _rows(folder, "accounts.db", "SELECT count(*) FROM account")[0][0]
        assert counts == 1 + (phase == "after")
        assert _rows(folder, "accounts.db", "SELECT count(*) FROM session")[0][0] == counts
        accounts.close()
        reopened = Accounts.in_folder(folder, key, anyone=True, claims=lambda: web_page.public.INVENTED_DEMONSTRATION, positions=accounts.positions)
        try:
            retry = reopened.enter("google", PROVIDER, EMAIL, confirmed=True, issuer=ISSUERS["google"])
            actual = reopened.who(retry)
            assert actual and actual != control_id and reopened.who(control) == control_id
            if saved:
                assert actual == saved[0][0]
            assert _rows(folder, "accounts.db", "SELECT account FROM identity WHERE fingerprint=?", (way,)) == [(actual,)]
            assert _rows(folder, "accounts.db", "SELECT count(*) FROM account")[0][0] == 2
            # This exercise has no durable authentication-operation receipt yet.
            # A fresh entry makes a distinct session. The unknown first secret was never returned.
            assert _rows(folder, "accounts.db", "SELECT count(*) FROM session")[0][0] == 2 + (phase == "after")
            assert _rows(folder, "accounts.db", "SELECT count(DISTINCT secret_fingerprint) FROM session")[0][0] == 2 + (phase == "after")
            _private_absent(folder, EMAIL, PROVIDER, control, retry)
        finally:
            reopened.close()


@pytest.mark.parametrize("phase", ["before", "after"])
def test_ft2_matter_interrupted_commit_reconciles_original_request(disk, monkeypatch, phase):
    folder, key, _, kept, store, _ = disk
    owner, other = identifiers.new("user"), identifiers.new("user")
    request = identifiers.new("request")
    with clock.set_to(WHEN):
        control = _send(store, other, identifiers.new("request"), "Unrelated invented control")
        with monkeypatch.context() as fault:
            fault.setattr(kept._database, "writing", _interrupted(kept._database.writing, phase))
            with pytest.raises(Failure, match="store.write_failed"):
                _send(store, owner, request)
        first = _request_receipt(folder, owner, request)
        assert len(first) == (phase == "after")
        assert _rows(folder, "matters.db", "SELECT count(*) FROM entry")[0][0] == 1 + (phase == "after")
        kept.close()
        reopened = matter_store.open_store(folder, key)
        try:
            offered = matter_store.asked_by_card(reopened)
            with clock.set_to(WHEN + timedelta(seconds=1)):
                result = _send(offered, owner, request)
                assert _send(offered, owner, request) == result
            assert len(_request_receipt(folder, owner, request)) == 1
            if first:
                assert json.loads(first[0][0])["result"] == result
            entries = _entries(folder, result["matter"])
            assert len(entries) == 1 and entries[0][0] == 1 and entries[0][2] == "message"
            assert entries[0][3] == clock.written(WHEN if phase == "after" else WHEN + timedelta(seconds=1))
            assert len(_entries(folder, control["matter"])) == 1
            assert _outgoing(folder) == 0
            _private_absent(folder, PRIVATE, "Unrelated invented control")
        finally:
            reopened.close()


@pytest.mark.parametrize("phase", ["before", "after"])
def test_ft2_records_interrupted_commit_preserves_exact_event_and_clock(disk, monkeypatch, phase):
    folder, _, _, _, _, book = disk
    def emit(identity):
        return book.event(event=identity, edge="end", belongs_to=book.run, step="run", part="worker", outcome="done")
    with clock.set_to(WHEN):
        event, other = identifiers.new("event"), identifiers.new("event")
        emit(other)
        with monkeypatch.context() as fault:
            fault.setattr(book._database, "writing", _interrupted(book._database.writing, phase))
            emit(event)
        assert len(_event_rows(folder, event)) == (phase == "after")
        saved = [item for item in _journal_items(folder) if item["row"]["event"] == event]
        assert len(saved) == 1 and saved[0]["row"]["at"] == clock.written(WHEN)
        assert saved[0]["deadline"] == deadline(clock.written(WHEN)) and len(saved[0]["checksum"]) == 64
        with clock.set_to(WHEN + timedelta(seconds=1)):
            emit(event)
            emit(event)
        assert not _journal(folder).exists()
        assert _event_rows(folder, event) == [(event, "end", clock.written(WHEN), "done")]
        assert _event_rows(folder, other) == [(other, "end", clock.written(WHEN), "done")]
        assert _outgoing(folder) == 0


@pytest.mark.parametrize("phase", ["before", "after"])
def test_it2_records_outage_during_matter_save_keeps_original_receipt(disk, monkeypatch, phase):
    folder, _, _, _, store, book = disk
    account, request = identifiers.new("user"), identifiers.new("request")
    with clock.set_to(WHEN):
        control = _send(store, identifiers.new("user"), identifiers.new("request"), "Unaffected")
        with monkeypatch.context() as fault:
            fault.setattr(book._database, "writing", _interrupted(book._database.writing, phase))
            result = _send(store, account, request)
            assert book.recovering and not book.unavailable
        assert len(_request_receipt(folder, account, request)) == 1
        assert len(_entries(folder, result["matter"])) == 1
        rows = [item for item in _journal_items(folder) if item["row"].get("belongs_to") == request]
        assert len(rows) == 2
        assert [row["row"]["edge"] for row in rows] == ["start", "end"]
        assert len({row["row"]["event"] for row in rows}) == 1
        assert all(row["row"]["at"] == clock.written(WHEN) and row["deadline"] == deadline(clock.written(WHEN)) for row in rows)
        original = rows[0]["row"]["event"]
        assert len(_matter_events(folder, request)) == (2 if phase == "after" else 0)
        _private_absent(folder, PRIVATE)
        with clock.set_to(WHEN + timedelta(seconds=1)):
            assert _send(store, account, request) == result
        assert not _journal(folder).exists()
        assert _event_rows(folder, original) == [(original, "start", clock.written(WHEN), None),
                                                 (original, "end", clock.written(WHEN), "done")]
        assert len(_entries(folder, result["matter"])) == len(_entries(folder, control["matter"])) == 1
        assert _outgoing(folder) == 0


@pytest.mark.parametrize("boundary", ["before-domain", "after-domain"])
def test_it2_dual_failure_holds_then_reconciles_zero_or_one_commit(disk, monkeypatch, boundary, capsys):
    folder, _, _, _, store, book = disk
    account, request = identifiers.new("user"), identifiers.new("request")
    with clock.set_to(WHEN):
        control = _send(store, identifiers.new("user"), identifiers.new("request"), "Unaffected")
        primary, calls = book._database.writing, 0
        @contextmanager
        def fail_at_boundary():
            nonlocal calls
            calls += 1
            failing = calls >= (1 if boundary == "before-domain" else 2)
            with (_interrupted(primary, "before")() if failing else primary()) as transaction:
                yield transaction

        def no_journal(*_):
            raise OSError(PRIVATE)

        with monkeypatch.context() as fault:
            fault.setattr(book._database, "writing", fail_at_boundary)
            fault.setattr(Journal, "append", no_journal)
            with pytest.raises(Failure, match="records.unwritable"):
                _send(store, account, request)
        first = _request_receipt(folder, account, request)
        assert len(first) == (boundary == "after-domain")
        assert book.gap and book.unavailable and not _journal(folder).exists()
        assert not records.healthy()
        assert len(_matter_events(folder, request)) == (1 if boundary == "after-domain" else 0)
        diagnostic = capsys.readouterr().err
        assert PRIVATE not in diagnostic and "records.unwritable" in diagnostic and "gap" in diagnostic
        with clock.set_to(WHEN + timedelta(seconds=1)):
            result = _send(store, account, request)
            if first:
                assert json.loads(first[0][0])["result"] == result
            assert _send(store, account, request) == result
        assert book.gap and not book.unavailable
        assert not records.healthy()  # New saves do not erase evidence of the earlier gap.
        assert len(_entries(folder, result["matter"])) == len(_entries(folder, control["matter"])) == 1
        assert _outgoing(folder) == 0


def test_st2_private_credentials_and_matter_marker_stay_out_of_records_and_journal(disk, monkeypatch):
    folder, _, accounts, _, store, book = disk
    with clock.set_to(WHEN):
        secret = accounts.enter("google", PROVIDER, EMAIL, confirmed=True, issuer=ISSUERS["google"])
        account = accounts.who(secret)
        access = accounts.email_access()
        access.register("second.private.619@example.test", PASSWORD, PASSWORD, "fixture")
        sent = access.sign_in("second.private.619@example.test", PASSWORD, "", "fixture", "browser")
        with pytest.raises(Failure, match="store.key_missing"):
            Accounts.in_folder(folder, Key.new())
        with pytest.raises(Failure, match="store.key_missing"):
            matter_store.open_store(folder, Key.new())
        with monkeypatch.context() as failure:
            failure.setattr(book._database, "writing", _interrupted(book._database.writing, "before"))
            _send(store, account, identifiers.new("request"))
            with pytest.raises(Failure, match="records.unwritable"):
                book.outgoing(belongs_to=book.run, step="run", processor="openai", material="matter text", size=1, outcome="paused")
            assert _outgoing(folder) == 0
            assert _journal(folder).exists()
            _private_absent(folder, PRIVATE, EMAIL, PROVIDER, PASSWORD, secret, sent.session, "second.private.619@example.test")
        assert accounts.who(secret) == account
        _send(store, account, identifiers.new("request"), "Permitted local control")
        assert _outgoing(folder) == 0
        _private_absent(folder, PRIVATE, EMAIL, PROVIDER, PASSWORD, secret, sent.session, "second.private.619@example.test")


@contextmanager
def _served(accounts, kept, store, *, paper_evaluator=lambda _: False, standing_edition=None):
    with closing(socket.socket()) as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    address = f"http://127.0.0.1:{port}"
    gateway = Scripted()
    stopping = threading.Event()
    app = build(Parts(store=store, accounts=accounts, who_is=gateway.who_is,
                      sign_in_pages=lambda: dict.fromkeys(("google", "microsoft"), sign_in_page),
                      own_addresses=frozenset({address}), paper_evaluator=paper_evaluator,standing_edition=standing_edition,
                      export_converter=os.environ.get("NM_TEST_LO_BIN"), export_temp=os.environ.get("NM_TEST_LO_TEMP")), stopping)
    add_the_pretend_page(app)
    server = serving(app, port)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        until = time.monotonic() + 10
        while not server.started and time.monotonic() < until:
            time.sleep(0.01)
        assert server.started
        yield address
    finally:
        stopping.set()
        kept.stop_waiting()
        server.should_exit = True
        thread.join(15)
        assert not thread.is_alive()
        assert not gateway.calls


def _screenshot(page, label):
    evidence = os.environ.get("NM_BROWSER_EVIDENCE_DIR")
    if evidence:
        folder = Path(evidence).resolve(strict=True)
        assert folder.is_dir() and folder.is_relative_to(ROOT.resolve())
        page.screenshot(path=folder / (label + ".png"))


@pytest.mark.browser
def test_workspace_recovers_an_unanswered_initial_session_read(disk):
    folder, _, accounts, kept, store, _ = disk
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context = browser.new_context(viewport={"width": 390, "height": 844})
        errors, asked, reads, failed, held = [], [], [], [], []
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(address + "/") else route.abort())
        context.on("request", lambda request: asked.append(request.url))
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("requestfailed", lambda request: failed.append(request.url) if request.url == address + "/api/me" else None)
        def lose_first_read(route):
            response = route.fetch()
            reads.append(response.status)
            if len(reads) == 1:
                held.append(route)
                return
            return route.fulfill(response=response)
        page.route("**/api/me", lose_first_read)
        page.goto(address + "/app")
        expect(page.get_by_role("heading", name="Connecting to NM")).to_be_visible()
        expect(page.get_by_role("link", name="Retry connection")).to_be_visible()
        expect(page.get_by_role("link", name="Continue with Google")).to_be_hidden()
        expect(page.locator("#work")).to_be_hidden()
        expect(page.locator("#starting-status")).to_contain_text("Trying again", timeout=7000)
        assert held and failed == [address + "/api/me"]
        _screenshot(page, "S2-session-read-unconfirmed")
        expect(page.get_by_role("link", name="Continue with Google")).to_be_visible(timeout=12_000)
        assert reads == [200, 200]
        expect(page.locator("#starting")).to_be_hidden()
        expect(page.locator("#work")).to_be_hidden()
        # The first successful server response was withheld and the browser
        # itself cancelled the unconfirmed read; only fresh authority is used.
        try:
            held[0].abort()
        except Error:
            assert failed == [address + "/api/me"]
        page.unroute("**/api/me")
        page.get_by_role("link", name="Continue with Google").click()
        page.get_by_role("link", name="first.advocate@example.com").click()
        register_if_new(page)
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
        expect(page.get_by_role("button", name="Send")).to_be_enabled()
        assert _rows(folder, "matters.db", "SELECT count(*) FROM matter") == [(0,)]
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        _screenshot(page, "S2-session-read-recovered")
        context.close()


@pytest.mark.browser
def test_s2_browser_unanswered_accepted_receipt_retries_same_command(disk):
    folder, _, accounts, kept, store, _ = disk
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        asked, errors, messages, held = [], [], [], []
        context.on("request", lambda request: asked.append(request.url))
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(address + "/") else route.abort())
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(address + "/app")
        page.get_by_role("link", name="Continue with Google").click()
        page.get_by_role("link", name="first.advocate@example.com").click()
        register_if_new(page)
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()

        def unanswered(route):
            messages.append(route.request.post_data_json)
            if not held:
                response = route.fetch()
                assert response.ok
                assert _rows(folder, "matters.db", "SELECT count(*) FROM entry") == [(1,)]
                # Keep the successfully accepted response in transit. The
                # page must give up waiting without our forcing a rejection.
                held.append((route, response))
            else:
                route.continue_()

        page.route("**/api/messages", unanswered)
        page.get_by_label("Write to NM").fill(M1)
        page.get_by_role("button", name="Send").click()
        expect(page.locator(".yours .words")).to_have_text([M1], timeout=15000)
        assert len(held) == 1 and len(messages) == 2 and messages[0] == messages[1]
        assert _rows(folder, "matters.db", "SELECT count(*) FROM request") == [(1,)]
        assert _rows(folder, "matters.db", "SELECT count(*) FROM entry") == [(1,)]
        assert _rows(folder, "matters.db", "SELECT state,calls FROM turn") == [("waiting", 0)]
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        _screenshot(page, "S2-unanswered-accepted-receipt")
        context.close()


@pytest.mark.browser
def test_s2_browser_m1_lost_ack_m2_precommit_recovery(disk, monkeypatch):
    folder, _, accounts, kept, store, book = disk
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        asked, errors, messages = [], [], []
        context.on("request", lambda request: asked.append(request.url))
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(address + "/") else route.abort())
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(address + "/app")
        page.get_by_role("link", name="Continue with Google").click()
        page.get_by_role("link", name="first.advocate@example.com").click()
        register_if_new(page)
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()

        def lose_first_ack(route):
            messages.append(route.request.post_data_json)
            if len(messages) == 1:
                response = route.fetch()
                assert response.ok
                route.abort("failed")
            else:
                route.continue_()

        page.route("**/api/messages", lose_first_ack)
        page.get_by_label("Write to NM").fill(M1)
        page.get_by_role("button", name="Send").click()
        expect(page.locator("#send-told")).to_contain_text("Checking whether your message was saved")
        _screenshot(page, "S2-A-lost-ack")
        expect(page.locator(".yours .words")).to_have_text([M1], timeout=15000)
        assert len(messages) == 2 and messages[0] == messages[1]
        matter_a = page.url.partition("#")[2]
        first_entries = _entries(folder, matter_a)
        assert len(first_entries) == 1
        page.reload()
        expect(page.locator(".yours .words")).to_have_text([M1])
        _screenshot(page, "S2-A-reopened")
        assert _entries(folder, matter_a) == first_entries
        page.unroute("**/api/messages", lose_first_ack)

        page.get_by_role("link", name="+ New matter").click()
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
        page.get_by_label("Write to NM").fill(M2)
        expect(page.get_by_role("button", name="Send")).to_be_enabled()
        with monkeypatch.context() as fault:
            fault.setattr(kept._database, "writing", _interrupted(kept._database.writing, "before"))
            page.get_by_role("button", name="Send").click()
            expect(page.locator("#send-told")).to_contain_text("Your message is still in the box")
            expect(page.get_by_label("Write to NM")).to_have_value(M2)
            _screenshot(page, "S2-B-held")
        assert _rows(folder, "matters.db", "SELECT count(*) FROM entry") == [(1,)]
        page.get_by_role("button", name="Send").click()
        expect(page.locator(".yours .words")).to_have_text([M2])
        matter_b = page.url.partition("#")[2]
        assert matter_b != matter_a
        _screenshot(page, "S2-B-retried")
        assert len(_entries(folder, matter_b)) == 1 and _entries(folder, matter_a) == first_entries
        page.goto(address + "/app#" + matter_a)
        expect(page.locator(".yours .words")).to_have_text([M1])
        _screenshot(page, "S2-B-first-preserved")
        assert not errors and all(url.startswith(address + "/") for url in asked)
        assert _outgoing(folder) == 0
        assert _rows(folder, "matters.db", "SELECT count(*) FROM request") == [(2,)]
        context.close()
