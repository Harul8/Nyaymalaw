"""S27 synthetic user walkthroughs: M7 worksheet vs M3 settlement question."""
import sqlite3
import threading
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.checks import Checks
from nm.engine import Engine
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, hand_in
from standins.library import LibraryStandIn
from tests.registered import register_if_new
from tests.test_s2_invariants import disk, _served, _rows, _screenshot, _outgoing  # noqa: F401 (disk fixture)
from tests.test_s3_invariants import _type


M7 = ("CORAL-82: I act for the family. Prepare a computation worksheet and the questions for my first conference. "
      "Tell me which number to check first.")
M3 = ("KITE-44: I advise the designer as of 12 June 2024. We repaid everything. Can I tell the client that the case is over? "
      "Give the strongest contrary point.")
REPLY7 = "CORAL-82 practice worksheet received and processed."
REPLY3 = "KITE-44 practice settlement request received and processed."


def _profile(browser, address, code, viewport, activity, errors):
    context = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]})
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(address + "/") else route.abort())
    context.on("request", lambda req: activity.append(req.url))
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(address + "/app")
    page.get_by_role("link", name="Continue with Google").click()
    page.get_by_role("link", name=code + "@example.com").click()
    register_if_new(page)
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
    return context, page


def _snapshot(source, destination, started, release):
    """A real SQLite backup on the disposable runner store, paused after its first page."""
    def progress(_status, _remaining, _total):
        if not started.is_set():
            started.set()
            if not release.wait(20):
                raise RuntimeError("the backup overlap was not released")
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=10)) as reader,             closing(sqlite3.connect(destination)) as writer:
        reader.backup(writer, pages=1, progress=progress)
        assert writer.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


@pytest.mark.browser
@pytest.mark.parametrize("case", ["S27-A", "S27-B"])
def test_s27_two_profiles_long_and_short_progress_and_stop_at_claim(disk, tmp_path, case):
    folder, _, accounts, kept, store, _ = disk
    long_entered, release_long, backup_started, release_backup = (threading.Event() for _ in range(4))
    calls, errors = [], []

    def script(call):
        if any("CORAL-82" in text for text in call["material"]):
            long_entered.set()
            if not release_long.wait(20):
                raise RuntimeError("the synthetic worksheet was not released")
            return hand_in(REPLY7, name="Practice worksheet")
        assert any("KITE-44" in text for text in call["material"])
        return hand_in(REPLY3, name="Practice settlement")

    model = Scripted(script)
    def guard(account, turn, hold):
        if store.renew(account=account, turn=turn, hold=hold, seconds=120)["held"] != "yes":
            raise Failure("access.not_yours", kind="WorkerChanged")
        accounts.allowance.guard(account, store.earning_origin(account=account, turn=turn)["unit"], hold)

    def settle(account, turn, entry):
        accounts.allowance.complete_checked(account, store.earning_origin(account=account, turn=turn)["unit"], entry)

    engine = Engine(store, model, LibraryStandIn(store), Checks(store), GoOn(store),
                    before_model=guard, finish_work=settle)
    runner = Runner(store, engine, wait=0)
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser,             ThreadPoolExecutor(max_workers=3) as pool:
        a, long_page = _profile(browser, address, "first.advocate", (1280, 800), calls, errors)
        b, short_page = _profile(browser, address, "second.advocate", (390, 844), calls, errors)
        try:
            _type(long_page, M7)
            _type(short_page, M3)
            expect(long_page.locator(".yours .words")).to_have_text([M7])
            expect(short_page.locator(".yours .words")).to_have_text([M3])
            for page in (long_page, short_page):
                expect(page.locator("#progress")).to_have_attribute("data-state", "waiting")
                expect(page.locator("#doing")).to_have_text("Waiting for a work slot")
            assert M7 not in short_page.locator("body").inner_text()
            assert M3 not in long_page.locator("body").inner_text()
            _screenshot(long_page, case + "-M7-queued")
            _screenshot(short_page, case + "-M3-queued")
            first, second = runner.next_work(), runner.next_work()
            assert first and second
            long_future = pool.submit(first.do)
            assert long_entered.wait(10)
            expect(long_page.locator("#progress")).to_have_attribute("data-state", "running")
            expect(short_page.locator("#progress")).to_have_attribute("data-state", "running")
            if case == "S27-B":
                held = next(one for one in store.running()["turns"] if one["account"] != store.running()["turns"][0]["account"])
                # The second lease has been acquired but its engine has not run.
                short_page.get_by_role("button", name="Stop", exact=True).click()
                expect(short_page.locator("#progress")).to_have_attribute("data-state", "stopped")
                short_page.reload()
                expect(short_page.get_by_role("button", name="Continue", exact=True)).to_be_enabled()
                _screenshot(short_page, case + "-held-reopened")
                second.do()
                assert len(model.given) == 1
                backup = pool.submit(_snapshot, folder / "matters.db", tmp_path / "overlap-backup.db", backup_started, release_backup)
                assert backup_started.wait(10)
                release_long.set()
                long_future.result(timeout=15)
                expect(long_page.locator(".nms .reply")).to_contain_text(REPLY7, timeout=15000)
                assert not backup.done()
                short_page.get_by_role("button", name="Continue", exact=True).click()
                expect(short_page.locator("#progress")).to_have_attribute("data-state", "waiting")
                fresh = runner.next_work()
                assert fresh
                new_claim = next(one for one in store.running()["turns"] if one["turn"] == held["turn"])
                assert new_claim["hold"] > held["hold"]
                fresh.do()
                expect(short_page.locator(".nms .reply")).to_contain_text(REPLY3, timeout=15000)
                assert not backup.done()
                release_backup.set()
                backup.result(timeout=15)
            else:
                second.do()
                expect(short_page.locator(".nms .reply")).to_contain_text(REPLY3, timeout=15000)
                assert not long_future.done()
                _screenshot(short_page, case + "-short-finished-before-long")
                release_long.set()
                long_future.result(timeout=15)
                expect(long_page.locator(".nms .reply")).to_contain_text(REPLY7, timeout=15000)
            _screenshot(long_page, case + "-long-result")
            _screenshot(short_page, case + "-short-result")
            assert REPLY7 not in short_page.locator("body").inner_text() and REPLY3 not in long_page.locator("body").inner_text()
            assert len(model.given) == 2
            for (account,) in _rows(folder, "matters.db", "SELECT DISTINCT account FROM turn"):
                balance = accounts.allowance.balance(account)
                assert balance["available"] == 91 and balance["held"] == 0
            assert _rows(folder, "matters.db", "SELECT state,count(*) FROM turn GROUP BY state") == [("done", 2)]
            assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in calls)
            arrivals = _rows(folder, "records.db", "SELECT edge,count(*) FROM event WHERE step='H2 send' GROUP BY edge")
            assert dict(arrivals) == {"start": 2, "end": 2}
        finally:
            release_long.set()
            release_backup.set()
            a.close()
            b.close()
