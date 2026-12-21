"""S3: real text receipts, current scope, revision and browser recovery."""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import closing
from functools import wraps

import pytest
from playwright.sync_api import TimeoutError, expect, sync_playwright

from nm.checks import Checks
from nm.engine import Engine
from nm.matter_store import asked_by_card, open_store
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from standins.gateway import Scripted, hand_in, in_order
from standins.library import LibraryStandIn
from tests.test_s2_invariants import disk, _entries, _outgoing, _request_receipt, _rows, _screenshot, _served
from tests.registered import observe_private_document, register_if_new
from tests.recent_work import choose_matter

A = "AMBER-41 arrived on 5 April."
B = "OCHRE-14 was for 24,000."
CORRECTION = "OCHRE-14 was for 20,000."


def _new(account, text=A):
    return dict(account=account, matter="new", words=text, request=identifiers.new("request"), expected_revision=0)


def _send_to(account, matter, text, revision, request=None, **extra):
    return dict(account=account, matter=matter, words=text, expected_revision=revision,
                request=request or identifiers.new("request"), **extra)


def _changed_receipt(folder, account, request, answer):
    with closing(sqlite3.connect(folder / "matters.db")) as db:
        db.execute("UPDATE request SET answer=? WHERE account=? AND number=?", (json.dumps(answer), account, request))
        db.commit()


def test_ft3_same_operation_exact_body_conflicts_and_fresh_request_works(disk):
    folder, _, _, _, store, _ = disk
    owner = identifiers.new("user")
    operation = _new(owner)
    first = store.send(**operation)
    assert store.send(**dict(reversed(list(operation.items()))), answers=None) == first
    for change in ({"words": A.replace("5", "7")}, {"expected_revision": 1}, {"answers": "M1"},
                   {"matter": first["matter"]}):
        with pytest.raises(Failure, match="handover.refused") as refused:
            store.send(**(operation | change))
        assert refused.value.kind == "RequestConflict"
        assert len(_entries(folder, first["matter"])) == 1
        assert store.send(**operation) == first
    receipt = json.loads(_request_receipt(folder, owner, operation["request"])[0][0])
    assert receipt["result"] == first and len(receipt["digest"]) == 64 and A not in json.dumps(receipt)
    second = store.send(**_send_to(owner, first["matter"], A.replace("5", "7"), 1))
    assert second["entry"] == "M2"
    assert [entry["words"] for entry in store.conversation(account=owner, matter=first["matter"])["entries"]] == [A, A.replace("5", "7")]
    assert store.send(**operation) == first
    assert _outgoing(folder) == 0


def test_st3_foreign_deleted_legacy_and_modified_receipts_never_reveal_or_append(disk):
    folder, key, _, kept, store, _ = disk
    owner, other = identifiers.new("user"), identifiers.new("user")
    operation = _new(owner)
    first = store.send(**operation)
    sibling = store.send(**_new(owner, "Another invented matter."))
    with pytest.raises(Failure, match="access.not_yours"):
        store.send(**(operation | {"account": other, "matter": first["matter"], "expected_revision": 1}))
    receipt = json.loads(_request_receipt(folder, owner, operation["request"])[0][0])
    altered = dict(receipt, result=sibling)
    _changed_receipt(folder, owner, operation["request"], altered)
    with pytest.raises(Failure, match="handover.refused") as wrong:
        store.send(**operation)
    assert wrong.value.kind == "ReceiptUnverified"
    _changed_receipt(folder, owner, operation["request"], first)
    with pytest.raises(Failure, match="handover.refused") as old:
        store.send(**operation)
    assert old.value.kind == "ReceiptUnverified"
    _changed_receipt(folder, owner, operation["request"], receipt)
    kept.close()
    reopened = open_store(folder, key)
    try:
        offered = asked_by_card(reopened)
        assert offered.send(**operation) == first
        with closing(sqlite3.connect(folder / "matters.db")) as db:
            db.execute("UPDATE matter SET state='deleted' WHERE id=?", (first["matter"],))
            db.commit()
        errors = []
        for body in (operation, operation | {"words": "A changed valid message"}):
            with pytest.raises(Failure, match="access.not_yours") as denied:
                offered.send(**body)
            errors.append(str(denied.value))
        assert errors == ["access.not_yours", "access.not_yours"]
        assert first["matter"] not in errors[0]
        assert len(_entries(folder, first["matter"])) == len(_entries(folder, sibling["matter"])) == 1
        fresh = offered.send(**_new(other, "Independent permitted control."))
        assert fresh["matter"] not in (first["matter"], sibling["matter"])
    finally:
        reopened.close()


def test_ft3_message_revision_is_independent_of_progress_and_stale_submission_is_held(disk):
    folder, _, _, _, store, _ = disk
    account = identifiers.new("user")
    sent = store.send(**_new(account))
    matter, turn = sent["matter"], sent["turn"]
    hold = store.claim(account=account, turn=turn, worker=identifiers.new("job"), seconds=120)["hold"]
    store.save_step(account=account, turn=turn, step=identifiers.step_name(turn, "lead", 1), state="started", line="Working")
    progress = store.open(account=account, matter=matter)
    assert progress["revision"] == 1 and progress["last"] > progress["revision"]
    correction = _send_to(account, matter, CORRECTION, 1)
    second = store.send(**correction)
    assert store.send(**correction) == second
    for expected in (0, 1, progress["last"]):
        with pytest.raises(Failure, match="handover.refused") as wrong:
            store.send(**_send_to(account, matter, "Stale proposal", expected))
        assert wrong.value.kind == "InboxChanged"
    assert len(_entries(folder, matter)) == 2
    assert store.send(**_send_to(account, matter, "A deliberate next message.", 2))["entry"] == "M3"
    assert hold == 1


def _answer(account, turn, hold, revision, words, request=None):
    return dict(account=account, turn=turn, hold=hold, expected_revision=revision, words=words, form="short answer",
                instructions=["a" * 64], models=["stand-in"], request=request or identifiers.new("request"))


def test_it3_two_real_handles_reconcile_correction_at_final_write(disk):
    folder, key, _, _, store, _ = disk
    owner = identifiers.new("user")
    sent = store.send(**_new(owner))
    matter, turn = sent["matter"], sent["turn"]
    hold = store.claim(account=owner, turn=turn, worker=identifiers.new("job"), seconds=120)["hold"]
    assert [one["words"] for one in store.read_inbox(account=owner, turn=turn, hold=hold, step=identifiers.step_name(turn, "lead", 1))["entries"]] == [A]
    second = open_store(folder, key)
    try:
        offered = asked_by_card(second)
        changed = _send_to(owner, matter, CORRECTION, 1)
        accepted = offered.send(**changed)
        assert offered.send(**changed) == accepted
        old = _answer(owner, turn, hold, 1, "Stale answer")
        assert store.save_reply(**old) == {"saved": "no", "state": "running", "stale": "yes"}
        assert store.save_reply(**_answer(owner, turn, hold, 2, "Revision claimed without reading")) == {
            "saved": "no", "state": "running", "stale": "yes"}
        assert _rows(folder, "matters.db", "SELECT count(*) FROM reply") == [(0,)]
        step = identifiers.step_name(turn, "lead", 2)
        correction = store.read_inbox(account=owner, turn=turn, hold=hold, step=step)
        assert correction == store.read_inbox(account=owner, turn=turn, hold=hold, step=step)
        assert [one["words"] for one in correction["entries"]] == [CORRECTION]
        reply = _answer(owner, turn, hold, 2, "Corrected answer")
        assert store.save_reply(**reply) == store.save_reply(**reply) == {"saved": "yes", "state": "done", "entry": "M3"}
        assert [entry["words"] for entry in store.conversation(account=owner, matter=matter)["entries"]] == [A, CORRECTION, "Corrected answer"]
        assert _outgoing(folder) == 0
    finally:
        second.close()


def test_it3_engine_reads_racing_correction_without_repeating_completed_step(disk, monkeypatch):
    folder, key, _, _, store, _ = disk
    account = identifiers.new("user")
    sent = store.send(**_new(account))
    matter, turn = sent["matter"], sent["turn"]
    hold = store.claim(account=account, turn=turn, worker=identifiers.new("job"), seconds=120)["hold"]
    another = open_store(folder, key)
    try:
        other = asked_by_card(another)
        original = store.save_reply
        raced = []

        @wraps(original)
        def race(**given):
            if not raced:
                raced.append(other.send(**_send_to(account, matter, CORRECTION, 1)))
            return original(**given)

        monkeypatch.setattr(store, "save_reply", race)
        model = Scripted(in_order(hand_in("Preliminary answer."), hand_in("Corrected answer.")))
        engine = Engine(store, model, LibraryStandIn(store), Checks(store), GoOn(store))
        assert engine.run_turn(account=account, matter=matter, turn=turn, hold=hold) == {"saved": "yes", "entry": "M3"}
        assert [entry["words"] for entry in store.conversation(account=account, matter=matter)["entries"]] == [A, CORRECTION, "Corrected answer."]
        assert len(model.given) == 2 and all(value == 1 for value in model.calls.values())
        assert sum(round_.get("then", []).count(f"The advocate [M2]:\n{CORRECTION}") for round_ in model.given[1]["rounds"]) == 1
        assert _rows(folder, "matters.db", "SELECT count(*) FROM reply") == [(1,)] and _outgoing(folder) == 0
    finally:
        another.close()


def _browser(browser, address):
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    asked, errors = [], []
    context.on("request", lambda request: asked.append(request.url))
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(address + "/") else route.abort())
    page = context.new_page()
    observe_private_document(page)
    page.on("pageerror", lambda error: errors.append(str(error)))
    started = []
    def observe(response):
        if response.url.startswith(address + "/"):
            path = response.url[len(address):].split("?", 1)[0]
            if path == "/app" or path == "/api/me" or path.startswith("/static/"):
                started.append((path, response.status))
    page.on("response", observe)
    try:
        page.goto(address + "/app")
        page.get_by_role("link", name="Continue with Google").click()
        page.get_by_role("link", name="first.advocate@example.com").click()
        register_if_new(page)
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    except TimeoutError as error:
        raise AssertionError(f"Workspace startup timed out: {started}, page errors={len(errors)}") from error
    return context, page, asked, errors


def _type(page, text):
    page.get_by_label("Write to NM").fill(text)
    page.get_by_role("button", name="Send").click()


def _checked_original_send(page, words, label):
    """Observe the full existing receipt-recovery window for a new submission."""
    attempts,observed=[],[]
    def submitted(request):
        if request.url.endswith("/api/messages") and request.method=="POST":
            attempts.append(request.post_data_json)
    def answered(response):
        path=response.url.split("/api/",1)
        if len(path)==2:
            observed.append((response.request.method,path[1].split("?")[0],response.status))
    page.on("request",submitted)
    page.on("response",answered)
    try:
        _type(page,words)
        accepted=page.locator(".yours .words")
        retry=page.locator("#send-told").filter(has_text="NM cannot confirm receipt. Your message is still in the box. Retry it unchanged.")
        # NM itself permits three receipt attempts with bounded backoff. A
        # five-second browser assertion can leave those attempts unfinished.
        expect(accepted.or_(retry).first).to_be_visible(timeout=20000)
        if not accepted.is_visible():
            expect(page.get_by_label("Write to NM")).to_have_value(words)
            _screenshot(page,label+"-retry-required")
            page.get_by_role("button",name="Send").click()
        expect(accepted).to_have_text([words],timeout=20000)
        assert attempts and attempts==[attempts[0]]*len(attempts)
        original=attempts[0]
        assert (original["words"],original["matter"],original["expected_revision"])==(words,"new",0)
        return original
    except (AssertionError,TimeoutError):
        _screenshot(page,label+"-recovery-failed")
        print("Original receipt visible state:",page.locator("body").aria_snapshot())
        print("Original receipt observed statuses:",observed)
        raise
    finally:
        page.remove_listener("request",submitted)
        page.remove_listener("response",answered)


def _checked_open(page, words, label):
    """Observe the actual freshly admitted conversation and capture any hold."""
    try:
        expect(page.locator(".yours .words")).to_have_text(words,timeout=20000)
    except AssertionError:
        _screenshot(page,label+"-reopen-failed")
        print("Refused or pending reopen visible state:",page.locator("body").aria_snapshot())
        raise


@pytest.mark.browser
def test_s3_browser_m1_identical_retry_m2_changed_body_and_intentional_correction(disk):
    folder, _, accounts, kept, store, _ = disk
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        attempts = []

        def lost_ack(route):
            attempts.append(route.request.post_data_json)
            if len(attempts) == 1:
                assert route.fetch().ok
                route.abort("failed")
            else:
                route.continue_()

        page.route("**/api/messages", lost_ack)
        _type(page, A)
        expect(page.locator("#send-told")).to_contain_text("Checking whether your message was saved")
        _screenshot(page, "S3-A-lost-ack")
        expect(page.locator(".yours .words")).to_have_text([A], timeout=15000)
        assert len(attempts) == 2 and attempts[0] == attempts[1] and attempts[0]["expected_revision"] == 0
        matter_a = page.url.partition("#")[2]
        first = _entries(folder, matter_a)
        page.reload()
        expect(page.locator(".yours .words")).to_have_text([A])
        _screenshot(page, "S3-A-reopened")
        assert _entries(folder, matter_a) == first and len(first) == 1
        page.unroute("**/api/messages", lost_ack)
        page.get_by_role("link", name="+ New matter").click()
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
        changed = []

        def changed_replay(route):
            fields = route.request.post_data_json
            changed.append(fields)
            if len(changed) == 1:
                assert route.fetch().ok
                route.abort("failed")
            else:
                route.continue_(post_data=json.dumps(fields | {"words": CORRECTION}))

        page.route("**/api/messages", changed_replay)
        _type(page, B)
        expect(page.locator("#send-told")).to_contain_text("This submission conflicts", timeout=15000)
        expect(page.get_by_label("Write to NM")).to_have_value(B)
        _screenshot(page, "S3-B-conflict")
        assert len(changed) == 2 and changed[0] == changed[1]
        assert _rows(folder, "matters.db", "SELECT count(*) FROM entry") == [(2,)]
        page.unroute("**/api/messages", changed_replay)
        page.reload()
        expect(page.locator("#matters a")).to_have_count(2)
        choose_matter(page, page.locator(f'#matters a:not([href="#{matter_a}"])'))
        expect(page.locator(".yours .words")).to_have_text([B])
        matter_b = page.url.partition("#")[2]
        _screenshot(page, "S3-B-original-retained")
        assert matter_b != matter_a and len(_entries(folder, matter_b)) == 1
        submitted = []
        page.on("request", lambda request: submitted.append(request.post_data_json)
                if request.url.endswith("/api/messages") else None)
        _type(page, CORRECTION)
        expect(page.locator(".yours .words")).to_have_text([B, CORRECTION])
        _screenshot(page, "S3-B-intentional-correction")
        assert len(submitted) == 1 and submitted[0]["request"] != changed[0]["request"] and submitted[0]["expected_revision"] == 1
        assert len(_entries(folder, matter_b)) == 2 and _entries(folder, matter_a) == first
        assert _rows(folder, "matters.db", "SELECT count(*) FROM request") == [(3,)]
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        context.close()


@pytest.mark.browser
def test_s3_browser_slow_receipt_and_current_view_have_separate_bounds(disk):
    folder, _, accounts, kept, store, _ = disk
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        expect(page.get_by_role("button", name="Send")).to_be_enabled()
        attempts, checks, receipt_released = [], [], []

        def slow_receipt(route):
            attempts.append(route.request.post_data_json)
            response = route.fetch()
            assert response.ok
            time.sleep(1.7)
            receipt_released.append(True)
            route.fulfill(response=response)

        def slow_current_view(route):
            if receipt_released and not checks:
                response = route.fetch()
                assert response.ok
                checks.append(response.json()["view"])
                time.sleep(1.7)
                route.fulfill(response=response)
            else:
                route.continue_()

        page.route("**/api/messages", slow_receipt)
        page.route("**/api/view", slow_current_view)
        _type(page, A)
        expect(page.locator(".yours .words")).to_have_text([A], timeout=20000)
        expect(page.get_by_label("Write to NM")).to_have_value("")
        assert len(attempts) == 1 and checks == [attempts[0]["view"]]
        matter = page.url.partition("#")[2]
        assert len(_entries(folder, matter)) == 1
        assert _rows(folder, "matters.db", "SELECT count(*) FROM request") == [(1,)]
        page.unroute("**/api/messages", slow_receipt)
        page.unroute("**/api/view", slow_current_view)
        # The second operation is a new instruction in the newly opened,
        # exactly current matter, after the first receipt was confirmed.
        expect(page.locator(".yours .words")).to_have_text([A],timeout=20000)
        expect(page.get_by_label("Write to NM")).to_have_value("")
        # One button for Send and Stop (the owner's word, 21 December 2026): while NM works and the box is empty it stops
        # the work; words in the box make it Send again, so the new instruction can still go in.
        if page.locator("#progress").is_visible():
            expect(page.get_by_role("button",name="Stop NM's current work")).to_be_enabled()
        else:
            expect(page.get_by_role("button",name="Send")).to_be_enabled()
        assert page.url.endswith("#"+matter)
        second, observed = [], []
        def submitted(request):
            if request.url.endswith("/api/messages") and request.method=="POST":
                second.append(request.post_data_json)
        def answered(response):
            if response.url.endswith("/api/messages") and response.request.method=="POST":
                observed.append(response.status)
        page.on("request",submitted)
        page.on("response",answered)
        try:
            _type(page,CORRECTION)
            accepted = page.locator(".yours .words").filter(has_text=CORRECTION)
            retry = page.locator("#send-told").filter(has_text="Retry it unchanged.")
            expect(accepted.or_(retry).first).to_be_visible(timeout=20000)
            box=page.get_by_label("Write to NM")
            needs_retry=not accepted.is_visible()
            if not needs_retry:
                try:
                    expect(box).to_have_value("",timeout=15000)
                except AssertionError:
                    needs_retry=True
            if needs_retry:
                expect(retry).to_be_visible()
                expect(box).to_have_value(CORRECTION)
                assert second and second==[second[0]]*len(second)
                assert (second[0]["matter"],second[0]["words"],second[0]["expected_revision"])==(matter,CORRECTION,1)
                assert second[0]["view"]!=attempts[0]["view"] and second[0]["request"]!=attempts[0]["request"]
                assert page.url.endswith("#"+matter)
                page.get_by_role("button",name="Send").click()
            expect(page.locator(".yours .words")).to_have_text([A,CORRECTION],timeout=20000)
            expect(box).to_have_value("",timeout=15000)
            assert second and second==[second[0]]*len(second)
            assert (second[0]["matter"],second[0]["words"],second[0]["expected_revision"])==(matter,CORRECTION,1)
            assert second[0]["view"]!=attempts[0]["view"] and second[0]["request"]!=attempts[0]["request"]
            assert 200 in observed
        except (AssertionError,TimeoutError):
            print("Distinct receipt response statuses:",observed,"requests:",len(second))
            print("Distinct receipt durable entries:",len(_entries(folder,matter)))
            print("Distinct receipt visible state:",page.locator("body").aria_snapshot())
            _screenshot(page,"S3-bounded-receipt-distinct-failed")
            raise
        finally:
            page.remove_listener("request",submitted)
            page.remove_listener("response",answered)
        assert len(_entries(folder, matter)) == 2
        assert _rows(folder, "matters.db", "SELECT count(*) FROM request") == [(2,)]
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        _screenshot(page, "S3-bounded-receipt-current-view")
        context.close()


@pytest.mark.browser
def test_s3_browser_bounded_ambiguous_retry_keeps_original_identity(disk):
    folder, _, accounts, kept, store, _ = disk
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        attempts = []
        def interrupted(route):
            attempts.append(route.request.post_data_json)
            if len(attempts) <= 3:
                route.abort("failed")
            else:
                route.continue_()

        page.route("**/api/messages", interrupted)
        _type(page, A)
        expect(page.locator("#send-told")).to_contain_text("Retry it unchanged", timeout=15000)
        assert len(attempts) == 3 and attempts.count(attempts[0]) == 3
        assert _rows(folder, "matters.db", "SELECT count(*) FROM entry") == [(0,)]
        _type(page, CORRECTION)
        expect(page.locator("#send-told")).to_contain_text("earlier submission is unconfirmed")
        assert len(attempts) == 3
        _type(page, A)
        expect(page.locator(".yours .words")).to_have_text([A])
        assert len(attempts) == 4 and attempts.count(attempts[0]) == 4
        assert _rows(folder, "matters.db", "SELECT count(*) FROM entry") == [(1,)]
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        context.close()



def test_st3_historical_receipt_cannot_resume_stop_or_acknowledge_on_follow(disk):
    folder, _, _, _, store, _ = disk
    account = identifiers.new("user")
    operation = _new(account)
    original = store.send(**operation)
    matter, turn = original["matter"], original["turn"]
    assert original["state"] == "waiting"
    store.stop(account=account, matter=matter, request=identifiers.new("request"))
    before = _rows(folder, "matters.db", "SELECT last_opened, seen, changes FROM matter WHERE id=?", (matter,))
    assert store.send(**operation) == original
    current = store.open(account=account, matter=matter)
    assert current["turn"] == "stopped"
    assert store.open(account=account, matter=matter, after=current["last"])["entries"] == []
    assert _rows(folder, "matters.db", "SELECT last_opened, seen, changes FROM matter WHERE id=?", (matter,)) == before
    assert store.claim(account=account, turn=turn, worker=identifiers.new("job"), seconds=120)["got"] == "already taken"
    correction = store.send(**_send_to(account, matter, CORRECTION, 1))
    assert correction["state"] == "stopped"
    assert store.waiting()["turns"] == []
    assert store.continue_(account=account, matter=matter, request=identifiers.new("request"))["state"] == "waiting"


@pytest.mark.browser
def test_s3_browser_incomplete_success_keeps_draft_scope_and_operation(disk):
    folder, _, accounts, kept, store, _ = disk
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        attempts = []

        def incomplete(route):
            attempts.append(route.request.post_data_json)
            if len(attempts) <= 3:
                reply = route.fetch()
                assert reply.ok
                actual = reply.json()
                broken = ({}, actual | {"request": identifiers.new("request")},
                          actual | {"number": 3})[len(attempts) - 1]
                route.fulfill(status=200, content_type="application/json", body=json.dumps(broken))
            else:
                route.continue_()

        page.route("**/api/messages", incomplete)
        _type(page, A)
        expect(page.locator("#send-told")).to_contain_text("Retry it unchanged", timeout=15000)
        assert len(attempts) == 3 and attempts.count(attempts[0]) == 3
        assert "#undefined" not in page.url
        expect(page.get_by_label("Write to NM")).to_have_value(A)
        assert _rows(folder, "matters.db", "SELECT count(*) FROM entry") == [(1,)]
        _screenshot(page, "S3-incomplete-receipt-held")
        page.get_by_role("button", name="Send").click()
        expect(page.locator(".yours .words")).to_have_text([A])
        assert len(attempts) == 4 and attempts.count(attempts[0]) == 4
        assert _rows(folder, "matters.db", "SELECT count(*) FROM entry") == [(1,)]
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        _screenshot(page, "S3-incomplete-receipt-recovered")
        context.close()


@pytest.mark.browser
def test_s3_sibling_substitution_stale_view_and_reopen_on_postgres(tmp_path):
    from tests.test_s35_intake import _exercise, _query
    from tests.pg_rehearsal import temporary_cluster

    with temporary_cluster() as target, _exercise(tmp_path, target=target) as case:
        with _served(case.accounts, case.kept, case.store) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            original_a = _checked_original_send(page,A,"S3-PG-A")
            first = page.url.partition("#")[2]
            with case.kept._database.reading() as db:
                assert db.execute("SELECT count(*) FROM request WHERE number=? AND card='H3 send'",(original_a["request"],)).fetchone()==(1,)
            page.get_by_role("link", name="+ New matter").click()
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
            expect(page.get_by_role("button", name="Send")).to_be_enabled()
            original_b = _checked_original_send(page,B,"S3-PG-B")
            second = page.url.partition("#")[2]
            assert first != second
            with case.kept._database.reading() as db:
                assert db.execute("SELECT count(*) FROM request WHERE number=? AND card='H3 send'",(original_b["request"],)).fetchone()==(1,)
            attempts = []

            def sibling(route):
                data = route.request.post_data_json
                attempts.append(data)
                assert data["matter"] == second
                response = route.fetch(post_data=json.dumps(data | {"matter": first}))
                assert response.status == 404
                route.fulfill(response=response)

            page.route("**/api/messages", sibling)
            _type(page, CORRECTION)
            expect(page.locator("#send-told")).to_contain_text("Your message is still in the box")
            assert _query(case, "SELECT count(*) FROM entry") == [(2,)]
            _screenshot(page, "S3-sibling-denied")
            page.unroute("**/api/messages", sibling)
            # A committed message with a lost reply can be recovered on a new
            # current generation of the same matter, with its original ID.
            held = []
            def lose(route):
                held.append(route.request)
                assert route.fetch().ok
                route.abort("failed")
            page.route("**/api/messages", lose)
            page.get_by_role("button", name="Send").click()
            expect(page.locator("#send-told")).to_contain_text("Checking whether your message was saved")
            previous = held[0]
            command = previous.post_data_json
            choose_matter(page, page.locator(f'#matters a[href="#{first}"]'))
            expect(page.locator(".yours .words")).to_have_text([A])
            page.unroute("**/api/messages", lose)
            # Browser fetch retains the secure loopback session cookie. The
            # APIRequestContext would not send that cookie on HTTP.
            stale = page.evaluate("""async ([body, proof, document]) => (await fetch("/api/messages", {
              method: "POST", headers: {"content-type": "application/json", "x-nm-page": proof, "x-nm-document": document}, body: JSON.stringify(body)
            })).status""", [command, previous.headers["x-nm-page"], previous.headers["x-nm-document"]])
            assert stale == 404
            assert _query(case, "SELECT count(*) FROM entry") == [(3,)]
            _screenshot(page, "S3-stale-denied-unaffected")
            choose_matter(page, page.locator(f'#matters a[href="#{second}"]'))
            expect(page.locator(".yours .words")).to_have_text([B, CORRECTION])
            expect(page.get_by_label("Write to NM")).to_have_value(CORRECTION)
            expect(page.get_by_role("button", name="Send")).to_be_enabled()
            retried = []
            page.on("request", lambda request: retried.append(request.post_data_json)
                    if request.url.endswith("/api/messages") else None)
            page.get_by_role("button", name="Send").click()
            expect(page.get_by_label("Write to NM")).to_have_value("")
            assert retried[0]["request"] == command["request"] and retried[0]["view"] != command["view"]
            assert _query(case, "SELECT count(*) FROM entry") == [(3,)]
            _screenshot(page, "S3-reopen-reconciled")
            assert not errors and all(url.startswith(address + "/") for url in asked)
            context.close()
