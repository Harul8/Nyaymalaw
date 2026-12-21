"""S42 disposable SQLite restore. Restriction replay and writer authorisation are test substitutes."""
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
import sqlite3

import pytest
from playwright.sync_api import expect, sync_playwright

from nm import installation, matter_store, records, web_page
from nm.front_door.accounts import Accounts
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from tests.test_s2_invariants import _screenshot, _served
from tests.recent_work import choose_matter, show_recent
from tests.registered import register_if_new

C = datetime(2026, 12, 18, 9, tzinfo=clock.INDIA)
FREEZE = C + timedelta(hours=1)
DUE = C + timedelta(days=30)
M2 = "OCHRE-14. I act for the payee. Can we proceed on this cheque?"
M3 = "KITE-44. I advise the designer. We repaid everything. Is the case over?"
DATABASES = ("accounts.db", "matters.db", "records.db")


def _copy_closed(source, target):
    """Only synthetic, idle stores. No custody or key file included in these local working copies."""
    target.mkdir()
    for name in DATABASES:
        with closing(sqlite3.connect((source / name).as_uri() + "?mode=ro", uri=True)) as db:
            with closing(sqlite3.connect(target / name)) as copy:
                db.backup(copy)
                assert copy.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    (target / "files").mkdir()


def _eligible(now, epoch, earlier=DUE):
    return epoch == 2 and C <= now < min(DUE, earlier)


def test_s42_only_current_writer_with_original_deadline():
    assert not _eligible(FREEZE, 1)
    assert _eligible(DUE - timedelta(microseconds=1), 2)
    assert not _eligible(DUE, 2)
    assert not _eligible(FREEZE, 2, earlier=FREEZE)
    assert not _eligible(C - timedelta(seconds=1), 2)
    assert DUE < FREEZE + timedelta(days=30)


@contextmanager
def _workspace(folder, key, browser, positions_folder):
    positions = installation.open_rehearsal_positions(positions_folder)
    accounts = Accounts.in_folder(folder, key, anyone=True, claims=lambda: web_page.public.INVENTED_DEMONSTRATION, positions=positions)
    kept = matter_store.open_store(folder, key)
    records.open_book("web server", folder)
    try:
        with _served(accounts, kept, matter_store.asked_by_card(kept)) as address:
            with browser.new_context(viewport={"width": 1280, "height": 800}, service_workers="block") as context:
                errors, outside = [], []

                def limit(route):
                    if route.request.url.startswith(address + "/"):
                        route.continue_()
                    else:
                        outside.append(route.request.resource_type)
                        route.abort()

                context.route("**/*", limit)
                page = context.new_page()
                page.on("pageerror", lambda _: errors.append("page error"))
                page.goto(address + "/app")
                page.get_by_role("link", name="Continue with Google").click()
                page.get_by_role("link", name="first.advocate@example.com").click()
                register_if_new(page)
                expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
                yield page, address
                assert not errors and not outside
    finally:
        kept.close()
        accounts.close()
        positions.close()
        records.close()


def _send(page, words):
    page.get_by_label("Write to NM").fill(words)
    page.get_by_role("button", name="Send").click()
    expect(page.locator(".yours .words")).to_have_text([words])
    matter = page.url.partition("#")[2]
    assert matter.startswith("matter-")
    return matter


@pytest.mark.browser
def test_s42_browser_old_copy_denies_m2_and_preserves_m3(tmp_path):
    old, package, restored = (tmp_path / name for name in ("former", "cutoff", "restore"))
    key = installation.make_store(old)
    installation.make_rehearsal_positions(old)
    with sync_playwright() as play, play.chromium.launch() as browser:
        print("S42 default Chromium", browser.version)
        with clock.set_to(C), _workspace(old, key, browser, old) as (page, _):
            affected = _send(page, M2)
            _screenshot(page, "S42-A-before")
            page.get_by_role("link", name="+ New matter").click()
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
            control = _send(page, M3)
            expect(page.locator("#doing")).to_have_text("Waiting for a work slot")
        _copy_closed(old, package)
        # The deletion is later than the snapshot. No running process, worker or production deletion command.
        restrictions = {affected: FREEZE}
        later = FREEZE + timedelta(hours=2)
        assert _eligible(later, 2) and not _eligible(later, 1)
        _copy_closed(package, restored)
        with closing(sqlite3.connect(restored / "matters.db")) as db, db:
            for matter, at in restrictions.items():
                assert at <= later
                assert db.execute("UPDATE matter SET state='deleted' WHERE id=? AND state='current'", (matter,)).rowcount == 1
        with closing(sqlite3.connect(restored / "accounts.db")) as db, db:
            db.execute("DELETE FROM session")  # Test-only cold recovery requires fresh sign-in.
        with clock.set_to(later), _workspace(restored, key, browser, old) as (page, address):
            observed, denied_views = [], []
            def observe(response):
                if response.url == address + "/api/matters/" + affected:
                    observed.append(response.status)
                if (response.url == address + "/api/view" and response.request.method == "POST"
                        and response.request.post_data_json["matter"] == affected):
                    denied_views.append(response.status)
            page.on("response", observe)
            page.goto(address + "/app#" + affected)
            expect(page.locator("#matter-name")).to_have_text("This could not be found.")
            expect(page.get_by_label("Write to NM")).to_be_hidden()
            expect(page.locator("body")).not_to_contain_text("OCHRE-14")
            # The mandatory command view now refuses the deleted scope before
            # any matter-body read. The same owner can still use the recent list.
            assert denied_views == [404] and observed == []
            survivor = page.locator(f'#matters a[href="#{control}"]')
            show_recent(page)
            expect(survivor).to_be_visible()
            expect(page.locator("body")).not_to_contain_text("OCHRE-14")
            _screenshot(page, "S42-A-denied")
            choose_matter(page, survivor)
            expect(page.locator(".yours .words")).to_have_text([M3])
            assert page.url.endswith("#" + control)
            page.reload()
            expect(page.locator(".yours .words")).to_have_text([M3])
            expect(page.locator("body")).not_to_contain_text("OCHRE-14")
            _screenshot(page, "S42-B-reopened")
        # The first feasibility run found that a pre-freeze queue outlived the
        # visibility restriction. Recheck with the local ownership/queue guard.
        with closing(sqlite3.connect(restored / "matters.db")) as db:
            account, turn = db.execute("SELECT account,id FROM turn WHERE matter=?", (affected,)).fetchone()
            control_account, control_turn = db.execute("SELECT account,id FROM turn WHERE matter=?", (control,)).fetchone()
        with closing(matter_store.open_store(restored, key)) as cold:
            waiting = {row["matter"] for row in cold.waiting()["turns"]}
            assert affected not in waiting and control in waiting
            assert cold.open(account=control_account, matter=control)["ahead"] == 0
            with pytest.raises(Failure, match="access.not_yours"):
                cold.claim(account=account, turn=turn, worker=identifiers.new("job"), seconds=120)
            with pytest.raises(Failure, match="access.not_yours"):
                cold.read_inbox(account=account, turn=turn, hold=1, step=identifiers.step_name(turn, "lead", 1))
            assert cold.claim(account=control_account, turn=control_turn, worker=identifiers.new("job"), seconds=120)["got"] == "claimed"
            # No worker, outbound effect, or removal is exercised.
        # The denial above cannot prove removal. Even the locked entry in the live copy is still allocated.
        for folder in (old, package, restored):
            with closing(sqlite3.connect((folder / "matters.db").as_uri() + "?mode=ro", uri=True)) as db:
                assert db.execute("SELECT state FROM matter WHERE id=?", (affected,)).fetchone() == (
                    "deleted" if folder == restored else "current",)
                assert db.execute("SELECT count(*) FROM entry WHERE matter=? AND typeof(words)='blob'", (affected,)).fetchone() == (1,)
                assert db.execute("SELECT count(*) FROM matter WHERE id=? AND state='current'", (control,)).fetchone() == (1,)
            with closing(sqlite3.connect((folder / "records.db").as_uri() + "?mode=ro", uri=True)) as db:
                assert db.execute("SELECT count(*) FROM outgoing").fetchone() == (0,)
            print(folder.name, "M2 blob present, M3 active, sends 0", sorted(p.name for p in folder.iterdir()))
