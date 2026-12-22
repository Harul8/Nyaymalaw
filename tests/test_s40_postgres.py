"""S40. All cluster credentials, stores and records are short-lived local inventions."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from datetime import timedelta
from pathlib import Path
from threading import Barrier, Event, Thread

import psycopg
import pytest
from playwright.sync_api import Error, expect, sync_playwright

from nm import installation, matter_store, records, web_page
from nm.front_door.accounts import Accounts
from nm.matter_store.store import MatterStore
from nm.records.book import Book
from nm.records.journal import Journal, deadline
from nm.shared import clock, identifiers, locking, rehearsal
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.postgres import AREAS, Postgres
from tests.pg_rehearsal import Cluster, _grant_runner_access, _inventory, import_synthetic, publish, restore, temporary_cluster
from tests.pg_process import event_witness
from tests.test_programs import a_free_port, gone
from tests.test_rehearsal import _fresh, _healthy
from tests.test_s2_invariants import M1, _served, _screenshot
from tests.test_s3_invariants import _answer, _new, _send_to, _checked_original_send, _checked_open
from tests.registered import PrivateRegistrationEvidence, register, register_if_new
from standins.gateway import ISSUERS
from tests.recent_work import choose_matter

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
    installation.make_rehearsal_positions(source)
    with closing(installation.open_rehearsal_positions(source)) as positions, \
            closing(Accounts.in_folder(source, key, anyone=True, claims=claims, positions=positions)) as accounts:
        session = accounts.enter("google", "synthetic-owner", EMAIL, confirmed=True, issuer=ISSUERS["google"])
        owner = accounts.who(session)
        assert register(accounts, session)["state"] == "active"
        accounts.email_access().register("synthetic-other@example.test", "orchard27", "orchard27", "desk")
    body = _new(owner, MARKER)
    with closing(matter_store.open_store(source, key)) as store:
        receipt = store.send(**body)
    import_synthetic(cluster, source)
    with closing(installation.open_rehearsal_positions(source)) as positions, \
            closing(Accounts.on_target(cluster.target("accounts"), key, anyone=True, claims=claims, positions=positions)) as accounts, \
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


def _write_turns(monkeypatch, mode):
    """D5-R2 (FX-23, independent review S6): DR-038 section 4 sets two writers against each other at every step. With write
    turns on, NM's writers take turns; with them off (a switch only a test may use) the same races meet inside PostgreSQL."""
    if mode == "write turns off":
        monkeypatch.setattr(Postgres, "write_turns", False)


@pytest.mark.parametrize("mode", ["write turns on", "write turns off"])
def test_concurrent_cards(target, mode, monkeypatch):
    _write_turns(monkeypatch, mode)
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
    tokens = _race(lambda _: accounts.enter("google", "synthetic-owner", EMAIL, confirmed=True, issuer=ISSUERS["google"]))
    assert all(accounts.who(secret) == actor for secret in tokens)
    print("Observed concurrent retry SQLSTATEs", mode, kept._database.retries)


@pytest.mark.parametrize("deadlock", [True, False])
def test_real_serialization_and_deadlock(target, deadlock, monkeypatch):
    _, _, _, kept, store, body, receipt, _ = target
    db = kept._database
    # D5-R1, FX-23: correctness does not rest on write turns. With them off on this one store (a switch only a test may use), two
    # writers meet inside one write and PostgreSQL's serializable checks alone keep the data right, as before D5.
    monkeypatch.setattr(db, "write_turns", False)
    other = store.send(**_new(body["account"], "Opposite lock order"))
    ids = [receipt["matter"], other["matter"]]
    prior_retries = db.retries.copy()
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
        before = tuple(snapshot.execute(select, (matter,)).fetchone()[0] for matter in ids)
        _race(operation)
        assert tuple(snapshot.execute(select, (matter,)).fetchone()[0] for matter in ids) == before
    with db.reading() as current:
        after = tuple(current.execute(select, (matter,)).fetchone()[0] for matter in ids)
        assert after == (before[0] + 2, before[1] + (2 if deadlock else 0))
        request_count = current.execute("SELECT count(*) FROM request").fetchone()[0]

    observed = {code: count - prior_retries[code] for code, count in db.retries.items()}
    assert observed["40P01"] == int(deadlock)
    # A deadlock victim may start its next serializable snapshot while the
    # surviving transaction is still committing, then lose once more to 40001.
    assert observed["40001"] in ((0, 1) if deadlock else (1,))
    assert sorted(calls) == [1, 1 + sum(observed.values())]
    assert all(1 <= count <= 3 for count in calls)
    print("Actual PostgreSQL retry SQLSTATEs", observed, "transaction attempts", calls)

    retry_counts, duplicate_states = db.retries.copy(), []

    def duplicate(tx):
        try:
            tx.execute("INSERT INTO request SELECT * FROM request")
        except psycopg.errors.UniqueViolation as error:
            duplicate_states.append(error.sqlstate)
            raise

    with pytest.raises(Failure, match="store.write_failed"):
        db.write(duplicate)
    assert duplicate_states == ["23505"] and db.retries == retry_counts
    with db.reading() as current:
        assert current.execute("SELECT count(*) FROM request").fetchone()[0] == request_count


def _attach(cluster, files, key, matter):
    files.mkdir()
    blob = key.lock(MARKER, matter)
    (files / "paper").write_bytes(blob)
    with cluster.admin(cluster.database) as db:
        db.execute("CREATE TABLE public.test_file(matter text REFERENCES matters.matter, filename text, digest text)")
        db.execute("INSERT INTO public.test_file VALUES (%s,'paper',%s)", (matter, hashlib.sha256(blob).hexdigest()))


def test_checkpoint_keeps_checked_question_and_issue_links(target, tmp_path):
    from nm.checks import Checks
    from nm.engine import Engine
    from nm.turn_runner import GoOn
    from nm.turn_runner.runner import Runner
    from standins.gateway import Scripted, hand_in, in_order
    from standins.library import LibraryStandIn
    from tests.test_s11_review import SEARCH, OPEN, decision

    cluster, key, _, _, store, body, receipt, _ = target
    account, matter = body["account"], receipt["matter"]
    def run(output, *assessment):
        model = Scripted(in_order(output))
        reader = Scripted(in_order(*assessment), identity="stand-in-review")
        engine = Engine(store, model, LibraryStandIn(store), Checks(store), GoOn(store), reviewer=reader)
        task = Runner(store, engine, wait=0).next_work()
        assert task
        task.do()
    run(hand_in("Where is the original register?", form="question"), decision("neutral"))
    assert store.conversation(account=account, matter=matter)["entries"][-1]["whose"] == "question"
    sent = store.send(account=account, matter=matter, words="It is held at the receiving desk.",
                      expected_revision=1, request=identifiers.new("request"))
    assert sent["entry"] == "M3"
    answer = json.loads(hand_in("The receiving desk holds the register [M3]."))
    answer["projection"] = {
        "resolutions": [{"question": "M2", "answer": "M3"}],
        "issues": [{"name": "Original register", "state": "current", "priority": 1,
                    "standing": "The advocate reports where it is held [M3].", "last_days": []}],
    }
    run(json.dumps(answer), SEARCH, OPEN, decision("full"))
    files, package, backup_key = tmp_path / "files", tmp_path / "package", Key.new()
    _attach(cluster, files, key, matter)
    with cluster.admin(cluster.database) as db:
        assert db.execute("SELECT question,answer,reply FROM matters.checked_answer").fetchall() == [(2, 3, 4)]
        assert db.execute("SELECT version,reply,priority FROM matters.dispute WHERE priority IS NOT NULL").fetchall() == [(2, 4, 1)]
    publish(cluster, package, backup_key, files, lambda: {}, store_key=key)
    intact = package.read_bytes()
    with cluster.admin(cluster.database) as db:
        db.execute("UPDATE matters.checked_answer SET answer=1")
    with pytest.raises(Failure, match="store.backup_failed"):
        publish(cluster, package, backup_key, files, lambda: {}, store_key=key)
    assert package.read_bytes() == intact
    with cluster.admin(cluster.database) as db:
        db.execute("UPDATE matters.checked_answer SET answer=3")
        db.execute("UPDATE matters.dispute SET reply=2 WHERE priority IS NOT NULL")
    with pytest.raises(Failure, match="store.backup_failed"):
        publish(cluster, package, backup_key, files, lambda: {}, store_key=key)
    assert package.read_bytes() == intact
    restored, _ = restore(cluster, package, backup_key, store_key=key)
    with restored.admin(restored.database) as db:
        assert db.execute("SELECT question,answer,reply FROM matters.checked_answer").fetchall() == [(2, 3, 4)]
        assert db.execute("SELECT version,reply,priority FROM matters.dispute WHERE priority IS NOT NULL").fetchall() == [(2, 4, 1)]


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


def test_checkpoint_refuses_invalid_input_links_and_positions(target, tmp_path):
    cluster, key, accounts, kept, store, body, receipt, session = target
    actor, matter, turn = body["account"], receipt["matter"], receipt["turn"]
    correction = _send_to(actor, matter, "Corrected delivery", 1)
    assert store.send(**correction)["entry"] == "M2"
    control = store.send(**_new(actor, "Unaffected control"))
    files, package, backup_key = tmp_path / "files", tmp_path / "package", Key.new()
    _attach(cluster, files, key, matter)
    publish(cluster, package, backup_key, files, lambda: {})
    original = package.read_bytes()
    with cluster.admin(cluster.database) as db:
        position = db.execute("SELECT in_line FROM matters.turn WHERE id=%s", (control["turn"],)).fetchone()[0]
        first = db.execute("SELECT in_line FROM matters.turn WHERE id=%s", (turn,)).fetchone()[0]
        sequence = db.execute("SELECT last_value,is_called FROM matters.queue_position").fetchone()
        damage = (
            ("DELETE FROM matters.inbox WHERE matter=%s AND entry=2", (matter,),
             "INSERT INTO matters.inbox(matter,entry,turn) VALUES (%s,2,%s)", (matter, turn)),
            ("UPDATE matters.inbox SET turn=%s WHERE matter=%s AND entry=2", (control["turn"], matter),
             "UPDATE matters.inbox SET turn=%s WHERE matter=%s AND entry=2", (turn, matter)),
            ("UPDATE matters.turn SET in_line=%s WHERE id=%s", (first, control["turn"]),
             "UPDATE matters.turn SET in_line=%s WHERE id=%s", (position, control["turn"])),
            ("UPDATE matters.matter SET message_no=1 WHERE id=%s", (matter,),
             "UPDATE matters.matter SET message_no=2 WHERE id=%s", (matter,)),
            ("SELECT setval('matters.queue_position',1,false)", (),
             "SELECT setval('matters.queue_position',%s,%s)", sequence),
        )
        for break_sql, break_args, fix_sql, fix_args in damage:
            db.execute(break_sql, break_args)
            try:
                with pytest.raises(Failure, match="store.backup_failed"):
                    publish(cluster, package, backup_key, files, lambda: {})
                assert package.read_bytes() == original
            finally:
                db.execute(fix_sql, fix_args)
        db.execute("UPDATE matters.about SET version=version+1")
        try:
            with pytest.raises(Failure, match="store.version_unknown"):
                publish(cluster, package, backup_key, files, lambda: {})
            assert package.read_bytes() == original
        finally:
            db.execute("UPDATE matters.about SET version=version-1")
    restored, _ = restore(cluster, package, backup_key)
    with closing(MatterStore.on_target(restored.target("matters"), key)) as recovered:
        assert recovered.waiting()["turns"] == []
        for found, expected in ((receipt, [MARKER, "Corrected delivery"]), (control, ["Unaffected control"])):
            scope = dict(account=actor, matter=found["matter"])
            assert recovered.open(**scope)["turn"] == "stopped"
            assert [entry["words"] for entry in recovered.conversation(**scope)["entries"]] == expected
            claim = recovered.claim(account=actor, turn=found["turn"], worker=identifiers.new("job"), seconds=120)
            assert claim["got"] == "already taken"
            assert recovered.continue_(**scope, request=identifiers.new("request")) == {"turn": found["turn"], "state": "waiting"}
            claim = recovered.claim(account=actor, turn=found["turn"], worker=identifiers.new("job"), seconds=120)
            assert claim["got"] == "claimed"
            entries = recovered.read_inbox(account=actor, turn=found["turn"], hold=claim["hold"],
                                           step=identifiers.step_name(found["turn"], "lead", 1))["entries"]
            assert [entry["words"] for entry in entries] == expected
            assert [entry["words"] for entry in recovered.conversation(account=actor, matter=found["matter"])["entries"]] == expected


def test_checkpoint_requires_submitted_paper_parent_and_original_key(tmp_path):
    from tests.test_s35_intake import _exercise, _request
    from tests.test_s6_intake import RATE, scope, stage

    with temporary_cluster() as cluster, _exercise(tmp_path, [RATE], target=cluster) as case:
        base = scope(case)
        root, children = stage(case, base, [RATE])
        case.store.paper_finalise(**children[0], request=_request())
        saved = case.store.paper_set_submit(**base, root=root["root"], papers=root["papers"],
                                             words="Invented document", request=_request())
        key = case.kept._key
        other_secret = case.accounts.enter("google", "other-invented", "other.invented@example.test", confirmed=True, issuer=ISSUERS["google"])
        other = case.accounts.who(other_secret)
        foreign = case.store.send(**_new(other, "Other invented matter"))
        sibling = case.store.send(**_new(case.account, "Same owner, different matter"))
        files, package, backup = tmp_path / "files", tmp_path / "package", Key.new()
        _attach(cluster, files, key, saved["matter"])
        publish(cluster, package, backup, files, lambda: {}, store_key=key)
        original = package.read_bytes()
        for wrong in (None, Key.new()):
            with pytest.raises(Failure, match="store.backup_failed"):
                publish(cluster, package, backup, files, lambda: {}, store_key=wrong)
            assert package.read_bytes() == original
            with pytest.raises(Failure, match="store.backup_failed"):
                restore(cluster, package, backup, store_key=wrong)

        # Relational ownership alone cannot identify a same-account substitution;
        # the original packet's authenticated matter and D position must agree.
        for wrong_matter in (foreign["matter"], sibling["matter"]):
            with cluster.admin(cluster.database) as db:
                db.execute("UPDATE matters.paper_intake SET matter=%s WHERE id=%s", (wrong_matter, root["papers"][0]))
            with pytest.raises(Failure, match="store.backup_failed"):
                publish(cluster, package, backup, files, lambda: {}, store_key=key)
            assert package.read_bytes() == original
        recovered, inventory = restore(cluster, package, backup, store_key=key)
        assert inventory["matters.paper_intake"][0] == 1
        with closing(MatterStore.on_target(recovered.target("matters"), key, reader=case.reader)) as store:
            originals = store.paper_originals(account=case.account, matter=saved["matter"])["papers"]
            assert [one["paper"] for one in originals] == root["papers"]
            assert [p["anchor"] for p in originals[0]["pages"]] == ["D1.1", "D1.2", "D1.3"]
            assert store.paper_originals(account=case.account, matter=sibling["matter"])["papers"] == []
            with pytest.raises(Failure, match="access.not_yours"):
                store.paper_originals(account=other, matter=saved["matter"])

def test_checkpoint_cannot_restart_original_copy_clock(target, tmp_path):
    cluster, key, _, _, _, body, receipt, _ = target
    files, package, backup_key = tmp_path / "files", tmp_path / "package", Key.new()
    _attach(cluster, files, key, receipt["matter"])
    start = clock.now()
    with clock.set_to(start):
        publish(cluster, package, backup_key, files, lambda: {})
    original = package.read_bytes()
    with clock.set_to(start + timedelta(days=30, seconds=-1)):
        recovered, _ = restore(cluster, package, backup_key)
        with closing(MatterStore.on_target(recovered.target("matters"), key)) as store:
            assert store.conversation(account=body["account"], matter=receipt["matter"])["entries"][0]["words"] == MARKER
    for moment in (start - timedelta(seconds=1), start + timedelta(days=30), start + timedelta(days=31)):
        with clock.set_to(moment), pytest.raises(Failure, match="store.backup_failed"):
            restore(cluster, package, backup_key)
        assert package.read_bytes() == original


def test_checkpoint_retires_sessions_and_worker_claims_before_admission(target, tmp_path):
    cluster, key, accounts, kept, store, body, receipt, session = target
    actor, turn, matter = body["account"], receipt["turn"], receipt["matter"]
    hold = store.claim(account=actor, turn=turn, worker=identifiers.new("job"), seconds=60)["hold"]
    binding = key.fingerprint("synthetic browser binding")
    store.view_open(account=actor, browser=binding, matter=matter, previous=None, operation=identifiers.new("request"))
    assert store.view_current(account=actor, browser=binding)["view"]
    files, package, backup_key = tmp_path / "files", tmp_path / "package", Key.new()
    _attach(cluster, files, key, matter)
    publish(cluster, package, backup_key, files, lambda: {})
    accounts.leave(session)
    assert accounts.who(session) is None
    restored, inventory = restore(cluster, package, backup_key)
    assert inventory["accounts.session"][0] == 0
    assert inventory["matters.browser_view"][0] == 0
    with closing(Accounts.on_target(restored.target("accounts"), key, anyone=True, claims=claims, positions=accounts.positions)) as access, \
            closing(MatterStore.on_target(restored.target("matters"), key)) as recovered:
        assert access.who(session) is None
        assert access.who(access.enter("google", "synthetic-owner", EMAIL, confirmed=True, issuer=ISSUERS["google"])) == actor
        assert recovered.view_current(account=actor, browser=binding)["view"] is None
        assert recovered.waiting()["turns"] == []
        assert recovered.renew(account=actor, turn=turn, hold=hold, seconds=60)["held"] == "no"
        assert recovered.save_reply(**_answer(actor, turn, hold, 1, "Late answer"))["saved"] == "no"
        assert recovered.open(account=actor, matter=matter)["turn"] == "stopped"
        assert recovered.send(**body) == receipt
        assert [entry["words"] for entry in recovered.conversation(account=actor, matter=matter)["entries"]] == [MARKER]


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
        register_if_new(page)
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
        yield page
        assert not errors and all(url.startswith(address + "/") for url in asked)


def _reopen(page, words, other, label):
    expect(page.locator("#matters a")).to_have_count(1)
    choose_matter(page, page.locator("#matters a"))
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
                page.reload(wait_until="domcontentloaded")
                _checked_open(page,[M1],"S40-A")
                _screenshot(page, "S40-A-reopened")
                with kept._database.reading() as db:
                    assert db.execute("SELECT number FROM entry WHERE matter=?", (first,)).fetchall() == [(1,)]
                    assert db.execute("SELECT entry FROM turn WHERE matter=?", (first,)).fetchall() == [(1,)]
            with _user(browser, address, "second") as page:
                original = _checked_original_send(page,M3,"S40-B")
                with kept._database.reading() as db:
                    assert db.execute("SELECT count(*) FROM request WHERE number=? AND card='H3 send'",(original["request"],)).fetchone() == (1,)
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
        with closing(Accounts.on_target(restored.target("accounts"), key, anyone=True, claims=claims, positions=accounts.positions)) as access, \
                closing(MatterStore.on_target(restored.target("matters"), key)) as fresh, \
                closing(Book.on_target("worker", restored.target("records"), tmp_path)) as book:
            monkeypatch.setattr(records, "_book", book)
            assert access.who(session) is None
            assert access.who(access.enter("google", "synthetic-owner", EMAIL, confirmed=True, issuer=ISSUERS["google"])) == body["account"]
            assert fresh.send(**body) == receipt
            with _served(access, fresh, matter_store.asked_by_card(fresh)) as address:
                with _user(browser, address, "second") as page:
                    _reopen(page, M3, M1, "S40-B-recovered")
                with _user(browser, address, "first") as page:
                    _reopen(page, M1, M3, "S40-A-recovered")
            with book._database.reading() as db:
                assert db.execute("SELECT count(*) FROM outgoing").fetchone() == (0,)


def _target_builds(root):
    """Capture two compatible builds of the candidate, independent of later source edits."""
    source = Path(__file__).resolve().parents[1]
    current, alternate = root / "current", root / "alternate"
    current.mkdir()
    for package in ("nm", "standins"):
        shutil.copytree(source / package, current / package, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("requirements.txt", "pyproject.toml"):
        shutil.copy2(source / name, current / name)
    guard = source / "local" / "sitecustomize.py"
    if guard.is_file():
        (current / "local").mkdir()
        shutil.copy2(guard, current / "local" / "sitecustomize.py")
    shutil.copytree(current, alternate)
    worker = alternate / "standins" / "worker.py"
    words = worker.read_text(encoding="utf-8")
    assert "ONE_CALL_TAKES_SECONDS = 4.0" in words
    worker.write_text(words.replace("ONE_CALL_TAKES_SECONDS = 4.0", "ONE_CALL_TAKES_SECONDS = 0.5"), encoding="utf-8")
    assert rehearsal.build_id(current) != rehearsal.build_id(alternate)
    assert rehearsal.compatible(installation.REHEARSAL_SHAPES, current) == rehearsal.compatible(installation.REHEARSAL_SHAPES, alternate)
    return current, alternate


def _target_process(cluster, root, port, role, source, *, bad_build=False, busy_step=None):
    if not (root / installation.POSITION_FOLDER).exists():
        installation.make_rehearsal_positions(root)
    launcher = Path(__file__).with_name("pg_process.py")
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join((str(source / "local"), str(source)))
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    args = [sys.executable, "-B", "-c", f"import runpy; runpy.run_path({str(launcher)!r}, run_name='__main__')",
            "--data", str(root), "--port", str(port), "--stop-when-input-closes"]
    process = subprocess.Popen(args, cwd=source, env=env, stdin=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    areas = ("accounts", "matters", "records")
    process.stdin.write(json.dumps(dict(role=role, root=str(root.resolve()), database=cluster.database, port=cluster.port,
        build="0" * 64 if bad_build else rehearsal.build_id(source), compatible=rehearsal.compatible(installation.REHEARSAL_SHAPES, source),
        busy_step=busy_step,
        secrets={area: cluster.credentials[area] for area in areas})) + "\n")
    process.stdin.flush()
    return process


def _target_healthy(port):
    """Observe actual target readiness through one additional bounded startup window."""
    began=time.monotonic()
    # The earlier 20-second harness wait expired at the documented startup
    # boundary under host load. Continue the same H37 bool probe once.
    ready=_healthy(port) or _healthy(port)
    print(f"Actual target readiness after {time.monotonic()-began:.1f}s: {ready}")
    return ready


def _recovered_witnesses(log):
    """An exact recovered busy incident is allowed only with matching durable witnesses."""
    pending, recovered = None, []
    for line in log.splitlines():
        if "FAILED" in line:
            assert pending is None and line.endswith(
                "FAILED records.unwritable (store.busy): lines go to this program's emergency file"), log
            pending = []
        elif "H34 emergency witness " in line:
            assert pending is not None, log
            pending.append(json.loads(line.split("H34 emergency witness ", 1)[1]))
        elif "the records file can be written again" in line:
            count = re.search(r"; (\d+) lines have moved across or expired$", line)
            assert pending and len(pending) >= 2 and count and len(pending) == int(count[1]), log
            recovered.extend(pending)
            pending = None
    assert pending is None, log
    return recovered


@contextmanager
def _target_pair(cluster, root, port, source, *, private, busy_step=None, defer_transition=False):
    processes, failures, logs, actual_pids = [], [], [], set()
    startup_witness = None
    try:
        if busy_step == "run":
            # Isolate the single deliberately failed startup write from the
            # other process's cold startup and first maintenance writes.
            # The health check alone follows the actual startup replay.
            processes.append(_target_process(cluster, root, port, "web server", source, busy_step=busy_step))
            assert _target_healthy(port), "The explicit web startup did not recover its records"
            assert not (root / "records-emergency-web-server.jsonl").exists()
            with cluster.admin(cluster.database) as db:
                rows = db.execute("""SELECT jsonb_strip_nulls(to_jsonb(e)-'rowid') FROM records.event e
                                    WHERE step='run' AND edge='start' AND part='web server'""").fetchall()
                assert len(rows) == 1
                startup_witness = event_witness(rows[0][0])
                assert not db.execute("SELECT event FROM records.event WHERE step='run' AND edge='start' AND part='worker'").fetchall()
                # Start the usual worker only after the original web start is
                # durable. Keep both real processes for all browser actions.
                processes.insert(0, _target_process(cluster, root, port, "worker", source))
                worker_deadline = time.monotonic() + 40
                worker_rows = []
                while time.monotonic() < worker_deadline and processes[0].poll() is None:
                    worker_rows = db.execute("SELECT code_version FROM records.event WHERE step='run' AND edge='start' AND part='worker'").fetchall()
                    if worker_rows:
                        break
                    time.sleep(0.1)
                assert worker_rows == [(rehearsal.release(source),)], "The worker did not confirm its startup"
        else:
            for role in ("worker", "web server"):
                processes.append(_target_process(cluster, root, port, role, source, busy_step=busy_step if role == "web server" else None))
        assert _target_healthy(port), "The explicit target pair did not become healthy"
        assert all(process.poll() is None for process in processes)
        yield
    finally:
        for process in processes:
            try:
                _, log = process.communicate(timeout=40)
            except subprocess.TimeoutExpired:
                process.kill()
                _, log = process.communicate(timeout=10)
                failures.append("Disposable target process did not close")
            loaded = re.search(r"pid=(\d+) database=" + re.escape(cluster.database)
                               + r" build=" + rehearsal.build_id(source), log)
            if loaded:
                actual_pids.add(loaded.group(1))
            if process.returncode != 0 or not loaded:
                failures.append(log)
            logs.append(log)
            print(log)
        assert gone(port)
        assert not failures, "\n".join(failures)
        assert len(actual_pids) == len(processes) == 2
        # Only the web process has browser private-document guards. Every
        # other worker or web failure is still subject to the exact H34 parser.
        with cluster.admin(cluster.database) as db:
            logs[1] = private.checked_log(logs[1], db, "records.event", root, defer_transition=defer_transition)
        recovered = [witness for log in logs for witness in _recovered_witnesses(log)]
        assert not list(root.glob("records-emergency-*.jsonl"))
        if busy_step:
            assert len(recovered) >= 2
        targeted = False
        with cluster.admin(cluster.database) as db:
            for witness in recovered:
                event, edge, _, _ = witness
                row = db.execute("""SELECT jsonb_strip_nulls(to_jsonb(e)-'rowid') FROM records.event e
                                    WHERE event=%s AND edge=%s""", (event, edge)).fetchone()
                assert row and event_witness(row[0]) == witness
                part = "web server" if busy_step == "run" else "front door"
                if row[0]["step"] == busy_step and edge == "start" and row[0]["part"] == part:
                    targeted = True
            if startup_witness:
                assert startup_witness in recovered
                rows = db.execute("""SELECT jsonb_strip_nulls(to_jsonb(e)-'rowid') FROM records.event e
                                    WHERE step='run' AND edge='start' AND part='web server'""").fetchall()
                assert len(rows) == 1 and event_witness(rows[0][0]) == startup_witness
        if busy_step:
            assert targeted, "The selected fault must have an exact recovered event witness"


@pytest.mark.browser
@pytest.mark.parametrize("force_busy", [False, True], ids=["ordinary", "recovered-records-busy"])
def test_it37_target_pair_reversal_during_unacknowledged_submit(target, tmp_path, force_busy):
    cluster, key, accounts, kept, store, body, receipt, session = target
    current, alternate = _target_builds(tmp_path)
    root, port = tmp_path / "source", a_free_port()
    home = f"http://127.0.0.1:{port}"
    suffix = "-recovered-busy" if force_busy else ""
    # Start with two fresh profiles and identical PG storage roots across reversal.
    with sync_playwright() as play, play.chromium.launch() as browser:
        first_context, first, first_urls, first_errors = _fresh(browser, home)
        second_context, second, second_urls, second_errors = _fresh(browser, home)
        private = PrivateRegistrationEvidence(home, first, second, prior_controls=("reveal", "confirm"))
        with _target_pair(cluster, root, port, alternate, private=private, busy_step="run" if force_busy else None,
                          defer_transition=True):
            for page, person in ((first, "first"), (second, "second")):
                page.goto(home + "/app")
                page.get_by_role("link", name="Continue with Google").click()
                page.get_by_role("link", name=person + ".advocate@example.com").click()
                register_if_new(page)
                expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
            control_attempts = []

            def submitted(request):
                if request.url == home + "/api/messages" and request.method == "POST":
                    control_attempts.append(request.post_data_json)

            second.on("request", submitted)
            second.get_by_label("Write to NM").fill(M3)
            second.get_by_role("button", name="Send").click()
            accepted = second.locator(".yours .words")
            retry = second.locator("#send-told").filter(has_text="NM cannot confirm receipt. Your message is still in the box. Retry it unchanged.")
            expect(accepted.or_(retry).first).to_be_visible(timeout=20000)
            if not accepted.is_visible():
                expect(second.get_by_label("Write to NM")).to_have_value(M3)
                _screenshot(second, "S37-target-B-retry-required" + suffix)
                second.get_by_role("button", name="Send").click()
            expect(accepted).to_have_text([M3], timeout=20000)
            expect(second.locator(".nms .reply")).to_have_count(1, timeout=20000)
            second.remove_listener("request", submitted)
            assert control_attempts and control_attempts == [control_attempts[0]] * len(control_attempts)
            original = control_attempts[0]
            assert (original["words"], original["matter"], original["expected_revision"]) == (M3, "new", 0)
            control_matter = second.url.rsplit("#", 1)[1]
            with cluster.admin(cluster.database) as db:
                receipts = db.execute("""SELECT r.number,r.answer FROM matters.request r JOIN matters.request_scope s
                    ON r.account=s.account AND r.number=s.number WHERE s.matter=%s AND r.card='H3 send'""", (control_matter,)).fetchall()
                assert len(receipts) == 1 and receipts[0][0] == original["request"]
                saved = json.loads(receipts[0][1])["result"]
                assert (saved["matter"], saved["entry"]) == (control_matter, "M1")
                assert db.execute("SELECT number,whose,turn FROM matters.entry WHERE matter=%s ORDER BY number",
                                  (control_matter,)).fetchall() == [(1, "message", saved["turn"]), (2, "reply", saved["turn"])]
                assert db.execute("SELECT number FROM matters.reply WHERE matter=%s", (control_matter,)).fetchall() == [(2,)]
                assert db.execute("SELECT state FROM matters.turn WHERE id=%s", (saved["turn"],)).fetchone() == ("done",)
            _screenshot(second, "S37-target-B-control" + suffix)
            attempts, held = [], []
            permit_retry = False

            def lose_ack(route):
                attempts.append(route.request.post_data_json)
                if permit_retry:
                    route.continue_()
                elif len(attempts) == 1:
                    assert route.fetch().ok
                    route.abort("failed")
                else:
                    held.append(route)

            first.route("**/api/messages", lose_ack)
            first.get_by_label("Write to NM").fill(M1)
            first.get_by_role("button", name="Send").click()
            expect(first.locator("#send-told")).to_contain_text("Checking whether your message was saved")
            _screenshot(first, "S37-target-A-unacknowledged" + suffix)
            until = time.monotonic() + 10
            while not held and time.monotonic() < until:
                first.wait_for_timeout(50)
            assert len(held) == 1
            with cluster.admin(cluster.database) as db:
                assert db.execute("SELECT count(*) FROM matters.entry WHERE whose='message'").fetchone() == (3,)
        # Try an incompatible start while the user's original submission remains outstanding.
        with cluster.admin(cluster.database) as db:
            before = _inventory(db)
        refusal_began=time.monotonic()
        refused = _target_process(cluster, root, port, "web server", current, bad_build=True)
        try:
            _, log = refused.communicate(timeout=40)
        except subprocess.TimeoutExpired:
            refused.kill()
            _, log = refused.communicate(timeout=10)
            pytest.fail(f"Incompatible target did not finish its actual refusal: {log}")
        print(f"Incompatible target refusal after {time.monotonic()-refusal_began:.1f}s")
        assert refused.returncode == 1 and "store.version_mismatch" in log and gone(port)
        with cluster.admin(cluster.database) as db:
            assert _inventory(db) == before
        with _target_pair(cluster, root, port, current, private=private, busy_step="H2 send" if force_busy else None):
            # Reversal can outlast the browser's bounded confirmation window.
            # Keep each automatic retry's reply unavailable until its actual
            # deadline, then allow the advocate to retry the retained draft.
            expect(first.locator("#send-told")).to_contain_text("Retry it unchanged", timeout=20000)
            expect(first.get_by_label("Write to NM")).to_have_value(M1)
            expect(first.locator(".yours .words")).to_have_count(0)
            expect(first.get_by_role("button", name="Send")).to_be_enabled()
            automatic = len(attempts)
            assert 2 <= automatic <= 3 and attempts == [attempts[0]] * automatic
            assert len(held) == automatic - 1
            for expired in held:
                # Chromium already cancelled the unconfirmed request, as in
                # the bounded read case. Release test interception only.
                assert expired.request.failure == "net::ERR_ABORTED"
                try:
                    expired.abort()
                except Error:
                    assert expired.request.failure == "net::ERR_ABORTED"
            _screenshot(first, "S37-target-A-retry-required" + suffix)
            permit_retry = True
            first.get_by_role("button", name="Send").click()
            expect(first.locator(".yours .words")).to_have_text([M1], timeout=20000)
            expect(first.locator(".nms .reply")).to_have_count(1, timeout=20000)
            assert len(attempts) == automatic + 1 and attempts == [attempts[0]] * (automatic + 1)
            def reopen(page, index, matter):
                # Revisit the same real matter via public home while the
                # accepting web process is available. Do not discard an
                # unreconciled private document or wait on a full load event.
                address = page.url
                document_key = locking.find(root / installation.KEY)
                documents = {document_key.fingerprint("private document", document): document
                             for document in private.registered[index]}
                with closing(installation.open_rehearsal_positions(root)) as positions, cluster.admin(cluster.database) as db:
                    old, = [head for head in positions.heads("private-membership/")
                            if head.payload["state"] == "active" and head.payload["document"] in documents]
                    scope = (old.scope.removeprefix("private-membership/"), old.payload["generation"], old.payload["document"])
                    if index == 0:
                        # Capture an actual earlier presentation for an explicit
                        # stale-control probe after the usual browser reopen.
                        prior = None
                        for page_index, action, fields in reversed(private.controls):
                            if (page_index != index or action != "reveal" or set(fields) != {"document", "delivery"}
                                    or fields["document"] != documents[old.payload["document"]]):
                                continue
                            delivery = fields["delivery"]
                            if (positions.read("private-issue/" + delivery) is not None
                                    and db.execute("SELECT 1 FROM accounts.private_issue WHERE id=%s AND matter_issue=1",
                                                   (delivery,)).fetchone()):
                                prior = fields
                                break
                        assert prior is not None, "The earlier matter's actual reveal was not observed"
                    assert page.goto(home + "/", wait_until="domcontentloaded").ok
                    expect(page.get_by_role("heading", level=1, name="Research, advice and drafts for advocates.")).to_be_visible()
                    expect(page.locator("body")).not_to_contain_text(matter)
                    until = time.monotonic() + 10
                    committed = None
                    while committed is None and time.monotonic() < until:
                        committed = db.execute("SELECT 1 FROM accounts.private_retirement WHERE context=%s AND generation=%s AND document=%s", scope).fetchone()
                        if committed is None:
                            page.wait_for_timeout(100)
                    assert committed == (1,), "The real prior private document did not retire."
                    retired = positions.read(old.scope)
                    assert retired.sequence == old.sequence + 1
                    assert retired.payload == {"state": "retired", "document": old.payload["document"],
                                               "generation": old.payload["generation"]}
                    assert page.goto(address, wait_until="domcontentloaded").ok
                    _checked_open(page,[matter],f"S37-{index}"+suffix)
                    successor = positions.read(old.scope)
                    assert successor.sequence == retired.sequence + 1
                    assert successor.payload["state"] == "active" and successor.payload["generation"] == old.payload["generation"] + 1
                    assert successor.payload["document"] != old.payload["document"]
                    assert successor.payload["document"] in {document_key.fingerprint("private document", document)
                                                            for document in private.registered[index]}
                    if index == 0:
                        delivery = prior["delivery"]
                        issue = positions.read("private-issue/" + delivery)
                        outcome = positions.read("private-issue-outcome/" + delivery)
                        assert issue is not None
                        local = db.execute("SELECT consumed,revealed,confirmed FROM accounts.private_issue WHERE id=%s",
                                           (delivery,)).fetchone()
                        assert local is not None and local[:2] == (1, 1)
                        for action in ("reveal", "confirm"):
                            # Simulate a delayed control from the retired browser
                            # document. Both exact failures must be recorded.
                            response = page.evaluate("""async ({action, fields}) => {
                                const reply = await fetch("/api/continuity/" + action, {
                                    method: "POST", headers: {"Content-Type": "application/json"},
                                    body: JSON.stringify(fields)
                                });
                                return [reply.status, await reply.json()];
                            }""", {"action": action, "fields": prior})
                            assert response == [503, {"told": "NM is busy. Please try again in a moment."}]
                        assert positions.read(old.scope) == successor
                        assert positions.read("private-issue/" + delivery) == issue
                        assert positions.read("private-issue-outcome/" + delivery) == outcome
                        assert db.execute("SELECT consumed,revealed,confirmed FROM accounts.private_issue WHERE id=%s",
                                          (delivery,)).fetchone() == local

            reopen(first, 0, M1)
            expect(first.locator(".nms .reply")).to_have_count(1)
            expect(first.locator("#matters a")).to_have_count(1)
            expect(first.locator("body")).not_to_contain_text(M3)
            _screenshot(first, "S37-target-A-recovered" + suffix)
            reopen(second, 1, M3)
            expect(second.locator(".nms .reply")).to_have_count(1)
            expect(second.locator("#matters a")).to_have_count(1)
            expect(second.locator("body")).not_to_contain_text(M1)
            _screenshot(second, "S37-target-B-reopened" + suffix)
        assert not private.pending_transition
        first_context.close()
        second_context.close()
        assert not first_errors and not second_errors
        assert all(url.startswith(home + "/") for url in first_urls + second_urls)
    with cluster.admin(cluster.database) as db:
        assert db.execute("SELECT whose,count(*) FROM matters.entry GROUP BY whose ORDER BY whose").fetchall() == [
            ("message", 3), ("reply", 3)]
        # Other scoped control operations also have durable receipts. Count only
        # the original append identity per matter in this assertion.
        assert db.execute("SELECT count(*) FROM matters.request WHERE card='H3 send'").fetchone() == (3,)
        assert db.execute("SELECT count(*) FROM records.outgoing").fetchone() == (0,)
        assert db.execute("SELECT DISTINCT model FROM records.event WHERE model IS NOT NULL").fetchall() == [("stand-in",)]


def _increments(db, ids):
    select = "SELECT changes FROM matter WHERE id = ?"
    with db.reading() as current:
        return tuple(current.execute(select, (matter,)).fetchone()[0] for matter in ids)


def test_fx23_a_writer_without_turns_clashes_with_one_holding_its_turn_and_both_commit(target):
    """D5-R1, FX-23: a writer that takes no write turn (as an older program, an administrator or a test would) clashes with NM's
    write holding its turn. PostgreSQL detects the clash, the loser retries, and both increments are kept."""
    _, _, _, kept, store, body, receipt, _ = target
    db = kept._database
    bypass = Postgres(db._target, db._shape, db._key)
    bypass.write_turns = False
    try:
        ids = [receipt["matter"]]
        before = _increments(db, ids)
        prior = {name: one.retries.copy() for name, one in (("turn", db), ("bypass", bypass))}
        calls, gate = [0, 0], Barrier(2, timeout=5)

        def operation(n):
            def increment(tx):
                calls[n] += 1
                tx.execute("SELECT changes FROM matter WHERE id = ?", (ids[0],)).fetchone()
                if calls[n] == 1:
                    gate.wait()
                tx.execute("UPDATE matter SET changes = changes + 1 WHERE id = ?", (ids[0],))
            (db if n == 0 else bypass).write(increment)
        _race(operation)
        observed = {name: {code: count - prior[name][code] for code, count in one.retries.items()}
                    for name, one in (("turn", db), ("bypass", bypass))}
        print("FX-23 writer without turns against a write-turn holder: retries", observed, "attempts", calls)
        assert _increments(db, ids) == (before[0] + 2,)
        assert sum(one["40001"] for one in observed.values()) == 1, "a real clash was met and retried"
        assert sorted(calls) == [1, 2]
    finally:
        bypass.close()


@pytest.mark.parametrize("deadlock", [True, False])
def test_fx23_with_write_turns_the_same_races_keep_the_same_outcome_without_a_clash(target, deadlock):
    """D5-R1, FX-23: the writers of the test above, both NM's, take turns: the same increments, and no clash at all."""
    _, _, _, kept, store, body, receipt, _ = target
    db = kept._database
    assert db.write_turns is True
    other = store.send(**_new(body["account"], "Opposite lock order"))
    ids = [receipt["matter"], other["matter"]]
    before, prior, calls = _increments(db, ids), db.retries.copy(), [0, 0]
    update = "UPDATE matter SET changes = changes + 1 WHERE id = ?"

    def operation(n):
        def increment(tx):
            calls[n] += 1
            tx.execute("SELECT changes FROM matter WHERE id = ?", (ids[0],)).fetchone()
            if deadlock:
                tx.execute(update, (ids[n],))
            tx.execute(update, (ids[1 - n] if deadlock else ids[0],))
        db.write(increment)
    _race(operation)
    observed = {code: count - prior[code] for code, count in db.retries.items()}
    print("FX-23 with write turns: retries", observed, "attempts", calls, "write turns", db.write_turn_counts)
    assert _increments(db, ids) == (before[0] + 2, before[1] + (2 if deadlock else 0))
    assert observed == {"40001": 0, "40P01": 0} and calls == [1, 1]


def test_fx25_a_stop_and_a_sign_in_complete_during_a_burst_of_writes(target, monkeypatch):
    """D5-R1, FX-25: on real PostgreSQL (accounts, matters and records), while ten threads send to the matters area, a Stop is
    acknowledged and a sign-in completes. Both take a Windows exclusion and then write; no exclusion's wait runs out (that
    would be `store.busy` without a kind) and the longest exclusion hold is reported."""
    cluster, key, accounts, kept, store, body, receipt, session = target
    actor = body["account"]
    holds, real = [], locking.issue_exclusion_for_ref

    @contextmanager
    def timed(reference):
        with real(reference):
            began = time.perf_counter()
            try:
                yield
            finally:
                holds.append(time.perf_counter() - began)
    monkeypatch.setattr(locking, "issue_exclusion_for_ref", timed)
    going, sent, refused = Event(), [], []

    def burst(n):
        while not going.is_set() and len(sent) < 200:
            try:
                sent.append(store.send(**_new(actor, f"Burst {n}"))["matter"])
            except Failure as error:
                refused.append((error.code, error.kind))
    threads = [Thread(target=burst, args=(n,), daemon=True) for n in range(10)]
    for one in threads:
        one.start()
    time.sleep(0.3)
    before = store.open(account=actor, matter=receipt["matter"])
    began = time.perf_counter()
    stopped = store.control(account=actor, matter=receipt["matter"], turn=receipt["turn"], expected_change=before["turn_change"],
                            expected_revision=1, action="stop", request=identifiers.new("request"))
    stop_took, began = time.perf_counter() - began, time.perf_counter()
    secret = accounts.enter("google", "synthetic-owner", EMAIL, confirmed=True, issuer=ISSUERS["google"])
    sign_in_took = time.perf_counter() - began
    in_burst = len(sent)
    going.set()
    for one in threads:
        one.join(30)
    print("FX-25 Stop", stopped["state"], round(stop_took, 3), "s; sign-in", round(sign_in_took, 3), "s; burst sends", in_burst,
          "refused", refused, "exclusion holds", len(holds), "longest", round(max(holds, default=0), 3), "s; write turns",
          {"matters": kept._database.write_turn_counts, "accounts": accounts._database.write_turn_counts})
    assert stopped["state"] == "stopped" and accounts.who(secret) == actor
    assert not refused, "no send in the burst was refused"
    assert in_burst > 10 and len(holds) >= 2, "the Stop and the sign-in ran during the burst, each under its exclusion"
    assert max(holds) < 2.0, "no exclusion was held as long as another's wait for it"


@pytest.mark.parametrize("mode", ["write turns on", "write turns off"])
def test_race_append_reply_and_deletion(target, mode, monkeypatch):
    _write_turns(monkeypatch, mode)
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
    inbox = lambda n: store.read_inbox(account=actor, turn=turn, hold=hold, step=identifiers.step_name(turn, "lead", n))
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
    print("Racing writes elapsed ms", mode, round((time.perf_counter() - started) * 1000), "retries", kept._database.retries)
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

    matter = receipt["matter"]
    select = "SELECT changes FROM matter WHERE id = ?"
    with db.reading() as current:
        before = current.execute(select, (matter,)).fetchone()[0]
    calls = []

    def clash(transaction):
        calls.append(transaction.execute(select, (matter,)).fetchone()[0])
        transaction.execute("UPDATE matter SET changes=changes+1 WHERE id=?", (matter,))
        transaction.execute("DO $$ BEGIN RAISE EXCEPTION 'conflict' USING ERRCODE='40001'; END $$")
    with pytest.raises(Failure, match="store.busy"):
        db.write(clash)
    assert calls == [before] * 3 and db.retries == {"40001": 3, "40P01": 0}
    with pytest.raises(Failure, match="store.busy"):
        db.write(lambda _: pytest.fail("already past the bound"), seconds=0)
    assert db.retries == {"40001": 3, "40P01": 0}
    with db.reading() as current:
        assert current.execute(select, (matter,)).fetchone()[0] == before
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
        secret = accounts.enter("google", "rollback-owner", EMAIL, confirmed=True, issuer=ISSUERS["google"])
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
        return store.read_inbox(account=actor, turn=turn, hold=hold, step=identifiers.step_name(turn, "lead", n))["entries"]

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
