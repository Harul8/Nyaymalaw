"""S18 M2/M4 real browser walkthrough with explicit synthetic independent protection."""
from contextlib import closing, nullcontext
from datetime import datetime
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from nm import matter_store
from nm.matter_store.shape import NAME
from nm.matter_store.store import MatterStore
from nm.shared import clock, database, identifiers
from nm.shared.locking import Key
from nm.shared.protected_position import Positions
from nm.front_door.security import Security
from standins.gateway import ISSUERS
from tests.test_s2_invariants import disk, _served, _screenshot, _rows, _outgoing  # noqa: F401
from tests.test_s3_invariants import _browser, _type
from tests.registered import register
from tests.legal_work import begun
from tests.recent_work import choose_matter, delete_from_list, expect_listed

M2 = "OCHRE-14: I act for the payee. Give me the documents we need for this cheque."
M4 = "INDIGO-27: I advise the supplier. Can we rely on the signed rate and what should we ask for first?"


@pytest.mark.browser
@pytest.mark.parametrize("lost_ack", [False, True], ids=["normal", "lost-confirmation-reply"])
def test_s18_archive_preview_cancel_confirm_then_old_restore_preserves_sibling(disk, tmp_path: Path, lost_ack: bool):
    folder, key, accounts, old_kept, _, _ = disk
    old_kept.close()
    # A synthetic provider independently proves the linked account. No
    # actual provider or account is used.
    session = accounts.enter("google", "google-first-advocate", "first.advocate@example.com",
                             confirmed=True, issuer=ISSUERS["google"])
    owner = accounts.who(session)
    register(accounts, session)
    with nullcontext(accounts.positions) as positions:
        kept = MatterStore.in_folder(folder, key, positions=positions)
        old = None
        try:
            store = matter_store.asked_by_card(kept)
            with clock.set_to(datetime(2024, 2, 29, 12, 0, tzinfo=clock.INDIA)):
                old = store.send(account=owner, matter="new", words=M2, expected_revision=0, request=identifiers.new("request"))
            begun(kept, old["matter"])
            assert store.archive_due(due=identifiers.new("job"))["archived"] == 1
            other = store.send(account=owner, matter="new", words=M4, expected_revision=0, request=identifiers.new("request"))
            kept.close()
            cutoff = tmp_path / "cutoff"
            cutoff.mkdir()
            database.copy_whole(folder / NAME, cutoff / NAME)
            kept = MatterStore.in_folder(folder, key, positions=positions)
            store = matter_store.asked_by_card(kept)
            with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
                context, page, asked, errors = _browser(browser, address)
                choose_matter(page, page.locator(f'#matters a[href="#{old["matter"]}"]'))
                expect(page.locator(".yours .words")).to_have_text([M2])
                expect(page.locator("#board")).to_contain_text("Archived")
                delete_from_list(page)
                expect(page.locator("#delete-dialog")).to_contain_text("Matter " + old["matter"][-6:])
                page.get_by_role("button", name="Prepare deletion", exact=True).click()
                expect(page.get_by_role("button", name="Confirm deletion", exact=True)).to_be_visible()
                expect(page.locator(".yours .words")).to_have_count(0)
                _screenshot(page, "S18-A-neutral-preview")
                page.get_by_role("button", name="Cancel", exact=True).click()
                expect(page.locator(".yours .words")).to_have_text([M2])
                delete_from_list(page)
                page.get_by_role("button", name="Prepare deletion", exact=True).click()
                expect(page.get_by_label("Confirm your identity")).to_be_visible()
                page.get_by_role("button", name="Confirm deletion", exact=True).click()
                expect(page.get_by_role("heading", name="Pretend sign-in")).to_be_visible()
                if lost_ack:
                    def lose_reply(route):
                        response = route.fetch(max_redirects=0)
                        assert response.status == 303 and "deletion=1" in response.headers["location"]
                        route.fulfill(status=303, headers={"location": "/app"})
                    page.route("**/sign-in/return?*", lose_reply)
                page.get_by_role("link", name="first.advocate@example.com").click()
                expect(page.locator("#deletion-receipts")).to_contain_text("Deleted from NM", timeout=15000)
                _screenshot(page, "S18-A-lost-reply-recovered-receipt" if lost_ack else "S18-A-confirmed")
                if lost_ack:
                    page.unroute("**/sign-in/return?*", lose_reply)
                choose_matter(page, page.locator(f'#matters a[href="#{other["matter"]}"]'))
                expect(page.locator(".yours .words")).to_have_text([M4])
                with page.expect_response(lambda response: response.url.endswith("/api/view") and response.request.method == "POST") as refused:
                    page.goto(address + "/app#" + old["matter"])
                assert refused.value.status == 404
                expect(page.locator("#matter-name")).to_have_text("This could not be found.")
                expect(page.locator(".yours .words")).to_have_count(0)
                expect_listed(page, page.locator(f'#matters a[href="#{other["matter"]}"]'))
                _screenshot(page, "S18-A-old-link-denied")
                assert all(url.startswith(address + "/") for url in asked) and not errors
                context.close()
            kept.close()
            restored = tmp_path / "restored"
            restored.mkdir()
            database.copy_whole(cutoff / NAME, restored / NAME)
            kept = MatterStore.in_folder(restored, key, positions=positions, restored=True)
            store = matter_store.asked_by_card(kept)
            with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
                context, page, asked, errors = _browser(browser, address)
                choose_matter(page, page.locator(f'#matters a[href="#{other["matter"]}"]'))
                expect(page.locator(".yours .words")).to_have_text([M4])
                expect(page.locator(f'#matters a[href="#{old["matter"]}"]')).to_have_count(0)
                _screenshot(page, "S18-B-unrelated-agreement")
                with page.expect_response(lambda response: response.url.endswith("/api/view") and response.request.method == "POST") as refused:
                    page.goto(address + "/app#" + old["matter"])
                assert refused.value.status == 404
                expect(page.locator("#matter-name")).to_have_text("This could not be found.")
                expect(page.locator(".yours .words")).to_have_count(0)
                expect_listed(page, page.locator(f'#matters a[href="#{other["matter"]}"]'))
                _screenshot(page, "S18-B-old-deleted-link-denied")
                assert all(url.startswith(address + "/") for url in asked) and not errors
                context.close()
            assert _rows(restored, NAME, "SELECT id FROM matter") == [(other["matter"],)]
            assert _outgoing(folder) == 0
        finally:
            kept.close()


@pytest.mark.browser
def test_s18_suspended_account_fresh_proof_closes_all_matter_access(disk):
    folder, key, accounts, old_kept, _, _ = disk
    old_kept.close()
    session = accounts.enter("google", "google-first-advocate", "first.advocate@example.com",
                             confirmed=True, issuer=ISSUERS["google"])
    account = accounts.who(session)
    register(accounts, session)
    with closing(MatterStore.in_folder(folder, key, positions=accounts.positions)) as kept:
        store = matter_store.asked_by_card(kept)
        for words in (M2, M4):
            store.send(account=account, matter="new", words=words, request=identifiers.new("request"), expected_revision=0)
        accounts.allowance.adjust(account, operation=identifiers.new("request"), authorize=lambda _: "invented-owner",
                                  expected=0, action="suspend", reason="Invented review", invalidate=Security.invalidate_all)
        with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(address + "/") else route.abort())
            page = context.new_page()
            page.goto(address + "/app")
            page.get_by_role("link", name="Continue with Google").click()
            page.get_by_role("link", name="first.advocate@example.com").click()
            expect(page.get_by_role("heading", name="Your restricted profile")).to_be_visible()
            expect(page.get_by_role("button", name="Close my account")).to_be_visible()
            page.get_by_role("button", name="Close my account").click()
            expect(page.get_by_role("heading", name="Close your account?")).to_be_visible()
            expect(page.get_by_label("Confirm your identity")).to_be_visible()
            _screenshot(page, "S18-suspended-close-proof")
            page.get_by_role("button", name="Confirm account closure").click()
            expect(page.get_by_role("heading", name="Pretend sign-in")).to_be_visible()
            page.get_by_role("link", name="first.advocate@example.com").click()
            expect(page.get_by_role("heading", name="Account closure status")).to_be_visible()
            expect(page.locator("#closure-status")).to_contain_text("Account closed")
            expect(page.locator("#conversation")).to_be_empty()
            expect(page.locator("#closure-receipt")).not_to_contain_text("OCHRE-14")
            _screenshot(page, "S18-suspended-closure-receipt")
            page.reload()
            expect(page.locator("#closure-status")).to_contain_text("Account closed")
            context.close()
        assert _rows(folder, NAME, "SELECT id FROM matter WHERE account=?", (account,)) == []
        assert _outgoing(folder) == 0
