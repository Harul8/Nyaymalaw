"""The real H2/H48 browser controls reach the explicit R3 witness."""
from contextlib import closing

import pytest
from playwright.sync_api import expect, sync_playwright

from nm import matter_store
from nm.matter_store.store import MatterStore
from tests.test_s2_invariants import disk, _served, _screenshot  # noqa: F401
from tests.test_s3_invariants import _browser, _type

M4 = "INDIGO-27. I advise the supplier. Can we rely on the signed rate?"
CORRECTION = "Correction: the signed rate still controls, and a later invoice bears the wrong date."


@pytest.mark.browser
def test_r3_browser_protected_stop_lost_reply_continue_and_correction(disk):
    folder,key,accounts,old,_,_ = disk
    old.close()
    witness = accounts.positions
    with closing(MatterStore.in_folder(folder,key,positions=witness)) as kept:
        store = matter_store.asked_by_card(kept)
        with _served(accounts,kept,store) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context,page,asked,errors = _browser(browser,address)
            _type(page,M4)
            expect(page.locator(".yours .words")).to_have_text([M4])
            expect(page.get_by_role("button",name="Stop",exact=True)).to_be_enabled()
            head = witness.heads("work-position/")[0]
            scope = head.scope
            assert head.payload["phase"]=="accepted" and head.payload["text"]["revision"]==1
            lost = []
            def lose_reply(route):
                response = route.fetch()
                assert response.ok
                lost.append(response.json())
                route.abort("failed")
            page.route("**/api/control",lose_reply)
            page.get_by_role("button",name="Stop",exact=True).click()
            expect(page.get_by_role("button",name="Retry Stop",exact=True)).to_be_enabled(timeout=15000)
            page.unroute("**/api/control",lose_reply)
            assert lost and witness.read(scope).payload["state"]=="stopped"
            page.get_by_role("button",name="Retry Stop",exact=True).click()
            expect(page.get_by_role("button",name="Continue",exact=True)).to_be_enabled()
            page.reload()
            expect(page.get_by_role("button",name="Continue",exact=True)).to_be_enabled()
            _screenshot(page,"S18-R3-browser-acknowledged-stop")
            page.get_by_role("button",name="Continue",exact=True).click()
            expect(page.get_by_role("button",name="Stop",exact=True)).to_be_enabled()
            assert witness.read(scope).payload["action"]=="continue"
            _type(page,CORRECTION)
            expect(page.locator(".yours .words")).to_have_text([M4,CORRECTION])
            current=witness.read(scope)
            assert current.payload["text"]["revision"]==2 and CORRECTION not in str(current.payload)
            _screenshot(page,"S18-R3-browser-protected-correction")
            assert not errors and all(url.startswith(address+"/") for url in asked)
            context.close()
