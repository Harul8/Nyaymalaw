"""S40. All cluster credentials, stores and records are short-lived local inventions."""
import hashlib
import json
import os
import subprocess
import time

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path
from threading import Barrier

import psycopg
import pytest
from playwright.sync_api import expect, sync_playwright

from nm import installation, matter_store, records, web_page
from nm.front_door.accounts import Accounts
from nm.matter_store.store import MatterStore
from nm.records.book import Book
from nm.records.journal import Journal, deadline
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.postgres import AREAS
from tests.pg_rehearsal import Cluster, _grant_runner_access, import_synthetic, publish, restore, temporary_cluster
from tests.test_s2_invariants import M1, _served, _screenshot
from tests.test_s3_invariants import _answer, _new, _send_to

MARKER = "Private test matter quartz-indigo 294628"
EMAIL = "amber-invented-294628@example.test"


def claims():
    return web_page.public.INVENTED_DEMONSTRATION


@pytest.fixture(scope="module")
def cluster():
    with temporary_cluster() as cluster:
        yield cluster


@pytest.fixture
def target(cluster, tmp_path, monkeypatch):
    import secrets
    cluster.database = "nm_test_" + secrets.token_hex(6)
    source = tmp_path / "source"
    key = installation.make_store(source)
    with closing(Accounts.in_folder(source, key, anyone=True, claims=claims)) as accounts:
        session = accounts.enter("google", "synthetic-owner", EMAIL, confirmed=True)
        owner = accounts.who(session)
        accounts.email_access().register("synthetic-other@example.test", "orchard27", "orchard27", "desk")
    body = _new(owner, MARKER)
    with closing(matter_store.open_store(source, key)) as store:
        receipt = store.send(**body)
    import_synthetic(cluster, source)
    with closing(Accounts.on_target(cluster.target("accounts"), key, anyone=True, claims=claims)) as accounts, \
            closing(MatterStore.on_target(cluster.target("matters"), key)) as kept, \
            closing(Book.on_target("worker", cluster.target("records"), tmp_path)) as book:
        monkeypatch.setattr(records, "_book", book)
        yield cluster, key, accounts, kept, matter_store.asked_by_card(kept), body, receipt, session


def _race(work):
    gate = Barrier(2, timeout=10)

    def begin(index):
        gate.wait()
        return work(index)
    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(begin, (0, 1)))


def test_migration_and_identity(target):
    cluster, key, accounts, kept, store, body, receipt, session = target
    assert accounts.who(session) == body["account"]
    access = accounts.email_access()
    assert accounts.who(access.sign_in("synthetic-other@example.test", "orchard27", "", "desk", "browser").session)
    assert store.send(**body) == receipt
    with pytest.raises(Failure, match="handover.refused"):
        store.send(**(body | {"words": "Changed"}))
    scope = dict(account=body["account"], matter=receipt["matter"])
    assert store.open(**scope)["entries"][0]["words"] == MARKER
    assert store.send(**_send_to(**scope, text="More.", revision=1))["entry"] == "M2"
    assert len(store.list(account=body["account"])["matters"]) == 1
    with records._book._database.reading() as db:
        assert db.execute("SELECT count(*) FROM event").fetchone()[0] > 0
        assert db.execute("SELECT count(*) FROM outgoing").fetchone()[0] == 0
    assert not records._book.recovering


def test_restricted_login_and_wrong_key(target, monkeypatch):
    cluster, key, _, _, _, _, _, _ = target
    with pytest.raises(Failure, match="store.version_unknown"):
        MatterStore.on_target(cluster.target("accounts"), key)
    with pytest.raises(Failure, match="store.version_unknown"):
        Accounts.on_target(cluster.target("matters"), key)
    for area in AREAS:
        with cluster.target(area).connect() as db:
            for other in AREAS - {area}:
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    db.execute(f"SELECT * FROM {other}.about")
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                db.execute("UPDATE about SET version=9")
            for statement in ("CREATE TEMP TABLE denied(i int)", "CREATE TABLE public.denied(i int)",
                              "CREATE SCHEMA denied", f"CREATE TABLE {area}.denied(i int)"):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    db.execute(statement)
            assert db.execute("SHOW synchronous_commit").fetchone() == ("on",)
    with pytest.raises(Failure, match="store.key_missing"):
        cluster.open("matters", Key.new())
    monkeypatch.setattr("nm.shared.postgres.VERSION", 160000)
    with pytest.raises(Failure, match="store.version_unknown"):
        cluster.open("accounts", key)


def test_concurrent_cards(target):
    _, _, accounts, kept, store, body, receipt, _ = target
    actor = body["account"]
    claim = lambda _: store.claim(account=actor, turn=receipt["turn"], worker=identifiers.new("job"), seconds=60)
    results = _race(claim)
    assert sorted(row["got"] for row in results) == ["already taken", "claimed"]
    hold = next(row["hold"] for row in results if row["got"] == "claimed")
    assert all(r["held"] == "yes" for r in _race(lambda _: store.renew(account=actor, turn=receipt["turn"], hold=hold, seconds=60)))
    scope = dict(account=actor, matter=receipt["matter"])
    disputes = _race(lambda n: store.name_dispute(**scope, name=f"Issue {n}"))
    assert sorted(r["label"] for r in disputes) == ["X1", "X2"]
    def offer(n):
        return store.give_out(**scope, library="edition", passages=[dict(kind="P", document=f"ACT_{n}", points_to="1", words="Fixture")])
    assert sorted(r["given"][0]["label"] for r in _race(offer)) == ["P1", "P2"]
    created = _race(lambda n: store.send(**_new(actor, f"Additional {n}")))
    assert len({r["turn"] for r in created}) == 2
    assert len(store.waiting()["turns"]) == 2
    tokens = _race(lambda _: accounts.enter("google", "synthetic-owner", EMAIL, confirmed=True))
    assert all(accounts.who(secret) == actor for secret in tokens)
    print("Observed concurrent retry SQLSTATEs", kept._database.retries)


@pytest.mark.parametrize("deadlock", [True, False])
def test_real_serialization_and_deadlock(target, deadlock):
    _, _, _, kept, store, body, receipt, _ = target
    db = kept._database
    other = store.send(**_new(body["account"], "Opposite lock order"))
    ids = [receipt["matter"], other["matter"]]
    calls = [0, 0]
    gate = Barrier(2, timeout=5)
    update = "UPDATE matter SET changes = changes + 1 WHERE id = ?"

    def operation(n):
        def increment(tx):
            calls[n] += 1
            assert tx.execute("SHOW transaction_isolation").fetchone()[0] == "serializable"
            tx.execute("SELECT changes FROM matter WHERE id = ?", (ids[0],)).fetchone()
            if deadlock:
                tx.execute(update, (ids[n],))
            if calls[n] == 1:
                gate.wait()
            tx.execute(update, (ids[1 - n] if deadlock else ids[0],))
        db.write(increment)
    select = "SELECT changes FROM matter WHERE id = ?"
    with db.reading() as snapshot:
        first = snapshot.execute(select, (ids[0],)).fetchone()[0]
        _race(operation)
        assert snapshot.execute(select, (ids[0],)).fetchone()[0] == first
    with db.reading() as current:
        assert current.execute(select, (ids[0],)).fetchone()[0] == first + 2
    assert sorted(calls) == [1, 2]
    assert db.retries == {"40P01": int(deadlock), "40001": int(not deadlock)}
    with pytest.raises(Failure, match="store.write_failed"):
        db.write(lambda tx: tx.execute("INSERT INTO request SELECT * FROM request"))
    assert sum(db.retries.values()) == 1


def _attach(cluster, files, key, matter):
    files.mkdir()
    blob = key.lock(MARKER, matter)
    (files / "paper").write_bytes(blob)
    with cluster.admin(cluster.database) as db:
        db.execute("CREATE TABLE public.test_file(matter text REFERENCES matters.matter, filename text, digest text)")
        db.execute("INSERT INTO public.test_file VALUES (%s,'paper',%s)", (matter, hashlib.sha256(blob).hexdigest()))


def test_snapshot_links_and_storage(target, tmp_path):
    cluster, key, accounts, kept, store, body, receipt, session = target
    files, package, backup_key = tmp_path / "files", tmp_path / "package", Key.new()
    _attach(cluster, files, key, receipt["matter"])
    publish(cluster, package, backup_key, files, lambda: {})
    original = package.read_bytes()
    with cluster.admin(cluster.database) as db:
        db.execute("UPDATE matters.turn SET account='wrong-owner'")
        with pytest.raises(Failure, match="store.backup_failed"):
            publish(cluster, package, backup_key, files, lambda: {})
        db.execute("UPDATE matters.turn SET account=%s", (body["account"],))
    (files / "paper").write_bytes(b"changed")
    with pytest.raises(Failure, match="store.backup_failed"):
        publish(cluster, package, backup_key, files, lambda: {})
    assert package.read_bytes() == original
    with pytest.raises(Failure, match="store.key_missing"):
        restore(cluster, package, Key.new())
    restored, inventory = restore(cluster, package, backup_key)
    assert inventory["matters.entry"][0] == inventory["matters.turn"][0] == 1
    assert key.unlock((tmp_path / (restored.database + "-paper")).read_bytes(), receipt["matter"]) == MARKER
    (files / "paper").unlink()
    (files / "orphan").write_bytes(b"later")
    with pytest.raises(Failure, match="store.backup_failed"):
        publish(cluster, package, backup_key, files, lambda: {})
    publish(cluster, package, backup_key, files, lambda: {receipt["matter"]: "2026-12-18T16:20:00+05:30"})
    restored, _ = restore(cluster, package, backup_key)
    assert not list(tmp_path.glob(restored.database + "-*"))
    with closing(MatterStore.on_target(restored.target("matters"), key)) as denied:
        assert denied.waiting()["turns"] == []
        with pytest.raises(Failure, match="access.not_yours"):
            denied.open(account=body["account"], matter=receipt["matter"])
        with pytest.raises(Failure, match="access.not_yours"):
            denied.claim(account=body["account"], turn=receipt["turn"], worker=identifiers.new("job"), seconds=60)
        with pytest.raises(Failure, match="access.not_yours"):
            denied.send(**body)
    with cluster.admin() as db:
        db.execute("CHECKPOINT")
    total = 0
    for path in cluster.folder.rglob("*"):
        if path.is_file():
            raw = path.read_bytes()
            assert MARKER.encode() not in raw and EMAIL.encode() not in raw and session.encode() not in raw
            total += len(raw)
    print("Scanned PostgreSQL files including WAL, bytes", total)
    assert total > 0


M3 = "KITE-44. I advise the designer. We repaid everything. Is the case over?"


@contextmanager
def _user(browser, address, who):
    with browser.new_context(viewport={"width": 1280, "height": 800}) as context:
        errors, asked = [], []
        context.on("request", lambda req: asked.append(req.url))
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(address + "/") else route.abort())
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(address + "/app")
        page.get_by_role("link", name="Continue with Google").click()
        page.get_by_role("link", name=who + ".advocate@example.com").click()
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
        yield page
        assert not errors and all(url.startswith(address + "/") for url in asked)


def _reopen(page, words, other, label):
    expect(page.get_by_role("link", name=other[:7])).to_have_count(0)
    page.get_by_role("link", name=words[:7]).click()
    expect(page.locator(".yours .words")).to_have_text([words])
    _screenshot(page, label)


@pytest.mark.browser
def test_browser_s40_cutover_restore(target, tmp_path, monkeypatch):
    cluster, key, accounts, kept, store, body, receipt, session = target
    files, package, backup_key = tmp_path / "documents", tmp_path / "package", Key.new()
    _attach(cluster, files, key, receipt["matter"])
    with sync_playwright() as play, play.chromium.launch() as browser:
        print("Chromium", browser.version)
        with _served(accounts, kept, store) as address:
            with _user(browser, address, "first") as page:
                attempts, held = [], []

                def lose_first_ack(route):
                    attempts.append(route.request.post_data_json)
                    if len(attempts) == 1:
                        assert route.fetch().ok
                        route.abort("failed")
                    else:
                        held.append(route)

                page.route("**/api/messages", lose_first_ack)
                page.get_by_label("Write to NM").fill(M1)
                page.get_by_role("button", name="Send").click()
                expect(page.locator("#send-told")).to_contain_text("Checking whether your message was saved", timeout=15000)
                _screenshot(page, "S40-A-pending")
                until = time.monotonic() + 10
                while not held and time.monotonic() < until:
                    page.wait_for_timeout(50)
                assert len(held) == 1
                held[0].continue_()
                expect(page.locator(".yours .words")).to_have_text([M1], timeout=15000)
                assert len(attempts) == 2 and attempts[0] == attempts[1]
                first = page.url.partition("#")[2]
                page.reload()
                expect(page.locator(".yours .words")).to_have_text([M1])
                _screenshot(page, "S40-A-reopened")
                with kept._database.reading() as db:
                    assert db.execute("SELECT number FROM entry WHERE matter=?", (first,)).fetchall() == [(1,)]
                    assert db.execute("SELECT entry FROM turn WHERE matter=?", (first,)).fetchall() == [(1,)]
            with _user(browser, address, "second") as page:
                page.get_by_label("Write to NM").fill(M3)
                page.get_by_role("button", name="Send").click()
                expect(page.locator(".yours .words")).to_have_text([M3])
                _screenshot(page, "S40-B-control")
            publish(cluster, package, backup_key, files, lambda: {})
            original = package.read_bytes()
            with pytest.raises(InterruptedError):
                publish(cluster, package, backup_key, files, lambda: {}, interrupt=True)
            assert package.read_bytes() == original
            with _user(browser, address, "second") as page:
                _reopen(page, M3, M1, "S40-B-interrupted")
        accounts.close()
        kept.close()
        records._book.close()
        with cluster.admin() as db:
            db.execute(f"ALTER DATABASE {cluster.database} ALLOW_CONNECTIONS false")
        with pytest.raises(psycopg.OperationalError):
            cluster.target("matters").connect()
        restored, inventory = restore(cluster, package, backup_key)
        print("Verified restore", {table: rows[0] for table, rows in inventory.items()})
        assert inventory["matters.entry"][0] == inventory["matters.request"][0] == inventory["matters.turn"][0] == 3
        assert inventory["records.outgoing"][0] == 0
        with closing(Accounts.on_target(restored.target("accounts"), key, anyone=True, claims=claims)) as access, \
                closing(MatterStore.on_target(restored.target("matters"), key)) as fresh, \
                closing(Book.on_target("worker", restored.target("records"), tmp_path)) as book:
            monkeypatch.setattr(records, "_book", book)
            assert access.who(session) == body["account"]
            assert fresh.send(**body) == receipt
            with _served(access, fresh, matter_store.asked_by_card(fresh)) as address:
                with _user(browser, address, "second") as page:
                    _reopen(page, M3, M1, "S40-B-recovered")
                with _user(browser, address, "first") as page:
                    _reopen(page, M1, M3, "S40-A-recovered")
            with book._database.reading() as db:
                assert db.execute("SELECT count(*) FROM outgoing").fetchone() == (0,)


def test_race_append_reply_and_deletion(target):
    cluster, key, accounts, kept, store, body, receipt, session = target
    actor = body["account"]
    started = time.perf_counter()
    both = _new(actor, "One simultaneous operation")
    first, second = _race(lambda n: store.send(**both))
    assert first == second
    scope = dict(account=actor, matter=first["matter"])
    assert len(store.conversation(**scope)["entries"]) == 1

    def append(n):
        try:
            return store.send(**_send_to(**scope, text=f"Next {n}", revision=1))["entry"]
        except Failure as refused:
            assert refused.kind == "InboxChanged"
            return "stale"
    assert sorted(_race(append)) == ["M2", "stale"]
    turn = first["turn"]
    hold = store.claim(account=actor, turn=turn, worker=identifiers.new("job"), seconds=60)["hold"]
    inbox = lambda n: store.read_inbox(account=actor, turn=turn, step=identifiers.step_name(turn, "lead", n))
    assert len(inbox(1)["entries"]) == 2
    answer = _answer(actor, turn, hold, 2, "First answer")
    correction = _send_to(**scope, text="Correction", revision=2)
    posted, sent = _race(lambda n: store.save_reply(**answer) if n == 0 else store.send(**correction))
    assert sent == store.send(**correction)
    if posted["saved"] == "yes":
        assert posted["entry"] == "M3" and sent["entry"] == "M4" and sent["turn"] != turn
    else:
        assert posted.get("stale") == "yes" and sent["entry"] == "M3" and sent["turn"] == turn
        assert inbox(2)["entries"][0]["words"] == "Correction"
        assert store.save_reply(**_answer(actor, turn, hold, 3, "Corrected"))["entry"] == "M4"
    assert [item["label"] for item in store.conversation(**scope)["entries"]] == ["M1", "M2", "M3", "M4"]
    print("Racing writes elapsed ms", round((time.perf_counter() - started) * 1000), "retries", kept._database.retries)
    target_turn = receipt["turn"]
    ticket = dict(account=actor, turn=target_turn, worker=identifiers.new("job"), seconds=60)
    active = store.claim(**ticket)["hold"]

    def work(n):
        if n == 0:
            return kept._database.write(lambda tx: tx.execute("UPDATE matter SET state='deleted' WHERE id=?",
                                                             (receipt["matter"],)).rowcount)
        try:
            return store.renew(account=actor, turn=target_turn, hold=active, seconds=60)["held"]
        except Failure as denied:
            assert denied.code == "access.not_yours"
            return "denied"
    removed, renewed = _race(work)
    assert removed == 1 and renewed in ("yes", "denied")
    with pytest.raises(Failure, match="access.not_yours"):
        store.renew(account=actor, turn=target_turn, hold=active, seconds=60)
    assert store.send(**both) == first


def test_drift_and_retry_bound(target, monkeypatch):
    cluster, key, accounts, kept, store, body, receipt, session = target
    db = kept._database

    def clash(transaction):
        transaction.execute("DO $$ BEGIN RAISE EXCEPTION 'conflict' USING ERRCODE='40001'; END $$")
    with pytest.raises(Failure, match="store.busy"):
        db.write(clash)
    assert db.retries == {"40001": 4, "40P01": 0}
    with pytest.raises(Failure, match="store.busy"):
        db.write(lambda _: pytest.fail("already past the bound"), seconds=0)
    with cluster.admin(cluster.database) as admin:
        admin.execute("ALTER TABLE matters.matter DROP COLUMN message_no")
        with pytest.raises(Failure, match="store.version_unknown"):
            cluster.open("matters", key)
        admin.execute("GRANT USAGE ON SCHEMA matters TO nm_records")
        with pytest.raises(Failure, match="store.version_unknown"):
            cluster.open("records", None)
    assert accounts.who(session) == body["account"]


def test_aborted_before_admission_starts_from_intact_source(cluster, tmp_path, monkeypatch):
    import secrets
    source = tmp_path / "closed"
    key = installation.make_store(source)
    with closing(Accounts.in_folder(source, key, anyone=True, claims=claims)) as accounts:
        secret = accounts.enter("google", "rollback-owner", EMAIL, confirmed=True)
        actor = accounts.who(secret)
    body = _new(actor, "Before the move")
    with closing(matter_store.open_store(source, key)) as kept:
        original = kept.send(**body)

    def stop():
        for area in AREAS:
            with pytest.raises(psycopg.OperationalError):
                cluster.target(area).connect()
        raise InterruptedError

    cluster.database = "nm_test_" + secrets.token_hex(6)
    with monkeypatch.context() as patch, pytest.raises(InterruptedError):
        patch.setattr(cluster, "admit", stop)
        import_synthetic(cluster, source)
    with closing(matter_store.open_store(source, key)) as intact:
        assert intact.send(**body) == original
    with cluster.admin(cluster.database) as admin:
        admin.execute("GRANT USAGE ON SCHEMA matters TO nm_accounts")
    with pytest.raises(Failure, match="store.version_unknown"):
        cluster.admit()
    for area in AREAS:
        with pytest.raises(psycopg.OperationalError):
            cluster.target(area).connect()
    cluster.database = "nm_test_" + secrets.token_hex(6)
    import_synthetic(cluster, source)
    with closing(MatterStore.on_target(cluster.target("matters"), key)) as restored:
        assert restored.send(**body) == original
        assert len(restored.conversation(account=actor, matter=original["matter"])["entries"]) == 1


@pytest.mark.parametrize("phase", ["before", "after"])
def test_it2_record_failure_replays_exact_pg_receipt(target, monkeypatch, phase):
    cluster, key, _, kept, store, body, receipt, _ = target
    book = records._book
    write = book._database.write
    message = _new(body["account"], "Lost records acknowledgement")

    def interrupted(work):
        def apply(db):
            work(db)
            if phase == "before":
                raise Failure("store.write_failed")
        write(apply)
        raise Failure("store.write_failed")

    with monkeypatch.context() as patch:
        patch.setattr(book._database, "write", interrupted)
        result = store.send(**message)
        assert book.recovering and not book.unavailable
    journal = [json.loads(line) for line in book._emergency.read_text(encoding="utf-8").splitlines()]
    edges = [item["row"] for item in journal if item["row"].get("belongs_to") == message["request"]]
    assert len(edges) == 2 and edges[0]["event"] == edges[1]["event"]
    assert all(item["deadline"] == deadline(item["row"]["at"]) for item in journal)
    query = "SELECT edge,at FROM event WHERE event=? ORDER BY rowid"
    event = (edges[0]["event"],)
    with book._database.reading() as db:
        assert len(db.execute(query, event).fetchall()) == (2 if phase == "after" else 0)
    with closing(MatterStore.on_target(cluster.target("matters"), key)) as again:
        assert again.send(**message) == result
        assert again.send(**body) == receipt
    assert not book._emergency.exists()
    with book._database.reading() as db:
        assert db.execute(query, event).fetchall() == [("start", edges[0]["at"]), ("end", edges[1]["at"])]
        assert db.execute("SELECT count(*) FROM outgoing").fetchone() == (0,)
    with kept._database.reading() as db:
        assert db.execute("SELECT number FROM entry WHERE matter=?", (result["matter"],)).fetchall() == [(1,)]
        assert db.execute("SELECT count(*) FROM request WHERE number=?", (message["request"],)).fetchone() == (1,)


def test_it1_both_sinks_lost_hold_before_pg_write_and_recover(target, monkeypatch):
    _, _, _, kept, store, body, receipt, _ = target
    book = records._book
    message = _new(body["account"], "Valid after recovery")

    def offline(work):
        raise Failure("store.write_failed")

    def unavailable(*_):
        raise OSError("interrupted")

    with pytest.raises(Failure, match="handover.refused"):
        kept.send(**(message | {"words": 9}))
    with book._database.reading() as db:
        assert db.execute("SELECT outcome,code FROM event WHERE belongs_to=? AND edge='end'",
                          (message["request"],)).fetchall() == [("refused", "handover.refused")]
    with monkeypatch.context() as patch:
        patch.setattr(book._database, "write", offline)
        patch.setattr(Journal, "append", unavailable)
        with pytest.raises(Failure, match="records.unwritable"):
            store.send(**message)
        with pytest.raises(Failure, match="records.unwritable"):
            book.outgoing(belongs_to=book.run, step="run", processor="openai", material="matter text", size=1, outcome="paused")
    assert book.gap and book.unavailable
    with kept._database.reading() as db:
        assert db.execute("SELECT count(*) FROM entry").fetchone() == (1,)
    assert store.send(**message) == store.send(**message)
    assert store.send(**body) == receipt
    with book._database.reading() as db:
        assert db.execute("SELECT count(*) FROM outgoing").fetchone() == (0,)
    assert book.gap and not book.unavailable


def test_it3_pg_second_writer_acknowledges_before_worker_final_check(target):
    cluster, key, _, kept, store, body, receipt, _ = target
    actor, turn, matter = body["account"], receipt["turn"], receipt["matter"]
    hold = store.claim(account=actor, turn=turn, worker=identifiers.new("job"), seconds=60)["hold"]

    def read(n):
        return store.read_inbox(account=actor, turn=turn, step=identifiers.step_name(turn, "lead", n))["entries"]

    assert read(1)[0]["words"] == MARKER
    correction = _send_to(actor, matter, "Correction recorded before save", 1)
    with closing(MatterStore.on_target(cluster.target("matters"), key)) as second:
        accepted = second.send(**correction)
        assert second.send(**correction) == accepted and accepted["entry"] == "M2"
    for revision in (1, 2):
        assert store.save_reply(**_answer(actor, turn, hold, revision, "Stale")) == {
            "saved": "no", "state": "running", "stale": "yes"}
    with kept._database.reading() as db:
        assert db.execute("SELECT count(*) FROM reply").fetchone() == (0,)
    assert [entry["words"] for entry in read(2)] == [correction["words"]]
    current = _answer(actor, turn, hold, 2, "Updated")
    assert store.save_reply(**current) == store.save_reply(**current) == {"saved": "yes", "state": "done", "entry": "M3"}
    assert [entry["words"] for entry in store.conversation(account=actor, matter=matter)["entries"]] == [
        MARKER, correction["words"], "Updated"]

def test_hosted_directory_grants_only_the_runner_identity(tmp_path, monkeypatch):
    sid = "S-1-5-21-1-2-3-1001"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("NM_TEST_RUNNER_SID", sid)
    asked = []
    monkeypatch.setattr(subprocess, "run", lambda args, **options: asked.append((args, options)))
    _grant_runner_access(tmp_path)
    assert len(asked) == 1
    args, options = asked[0]
    assert args == [Path(os.environ["SystemRoot"]) / "System32" / "icacls.exe",
                    tmp_path.resolve(), "/grant", f"*{sid}:(OI)(CI)M"]
    assert options["check"] and "shell" not in options
    monkeypatch.setenv("NM_TEST_RUNNER_SID", "BUILTIN\\Users")
    with pytest.raises(RuntimeError, match="Missing authenticated Windows runner user SID"):
        _grant_runner_access(tmp_path)
    assert len(asked) == 1


def test_initdb_failure_reports_native_reason_without_credentials(tmp_path, monkeypatch):
    cluster = Cluster(tmp_path / "data")
    def fails(args, **options):
        raise subprocess.CalledProcessError(1, args, output=f"initialising {cluster.credentials['bootstrap']}",
                                           stderr=f"native access failure {cluster.credentials['accounts']}")
    monkeypatch.setattr(subprocess, "run", fails)
    with pytest.raises(RuntimeError, match="native access failure") as error:
        cluster.run("initdb")
    assert all(secret not in str(error.value) for secret in cluster.credentials.values())
