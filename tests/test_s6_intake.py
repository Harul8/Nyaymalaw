"""S6 ordered immutable intake through actual P1/P2/P5, with disposable PG."""
from __future__ import annotations

import base64

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.paper_reader import PART
from nm.shared.failures import Failure
from tests.legal_work import begun
from tests.pg_rehearsal import temporary_cluster
from tests.test_s2_invariants import _served, _screenshot
from tests.test_s3_invariants import _browser
from tests.test_s35_intake import _exercise, _pdf, _digest, _request, _query, _drop_ack, _counts, _stage_status

RATE = _pdf("Four units on 30 April cost 100 each.", "Signed amendment changes rate to 75 from 1 May.",
            "Unsigned offer asks for 50, no acceptance.")
NOTICE = _pdf("Ten days from receipt under private agreement. See Annexure Q.", "Receipt might have occurred on 5 April.")
SUPPLEMENT = _pdf("Annexure Q", "The desk register instead records 7 April.")
MALFORMED = b"not a PDF"


def scope(case, *, matter="new", revision=0):
    browser = "b" * 64
    previous = case.store.view_current(account=case.account, browser=browser)["view"]
    view = case.store.view_open(account=case.account, browser=browser, matter=matter, previous=previous, operation=_request())["view"]
    return dict(account=case.account, matter=matter, browser=browser, view=view, binding=view, expected_revision=revision)


def stage(case, base, docs):
    specs = [{"length": len(doc), "digest": _digest(doc)} for doc in docs]
    op = dict(base, files=specs, request=_request())
    root = case.store.paper_set_start(**op)
    assert case.store.paper_set_start(**op) == root
    children = [dict(base, **spec, paper=paper) for spec, paper in zip(specs, root["papers"])]
    for doc, child in zip(docs, children):
        for offset in range(0, len(doc), PART):
            body = dict(child, position=offset // PART, chunk=base64.b64encode(doc[offset:offset+PART]).decode(), request=_request())
            if offset == 0 and len(doc) > PART:
                with pytest.raises(Failure, match="handover.refused"):
                    case.store.paper_part(**dict(body, position=1))
            assert case.store.paper_part(**body) == case.store.paper_part(**body)
            with pytest.raises(Failure, match="handover.refused"):
                case.store.paper_part(**dict(body, chunk="AQ=="))
    return root, children


def test_s6_exact_order_clearance_type_and_atomic_submission(tmp_path):
    with temporary_cluster() as pg, _exercise(tmp_path, (RATE, SUPPLEMENT, MALFORMED), target=pg) as case:
        base = scope(case)
        invalid, children = stage(case, base, [RATE, MALFORMED])
        assert case.store.paper_finalise(**children[0], request=_request())["state"] == "cleared"
        with pytest.raises(Failure, match="paper.kind_not_read"):
            case.store.paper_finalise(**children[1], request=_request())
        with pytest.raises(Failure, match="upload.unchecked"):
            case.store.paper_set_submit(**base, root=invalid["root"], papers=invalid["papers"], words="Hold", request=_request())
        assert not case.cited
        _counts(case, 0)
        cancelled = dict(base, root=invalid["root"], request=_request())
        assert case.store.paper_set_cancel(**cancelled) == case.store.paper_set_cancel(**cancelled)
        assert _query(case, "SELECT count(*) FROM paper_intake WHERE state='cancelled' AND packet IS NULL") == [(2,)]
        base = scope(case)
        with pytest.raises(Failure, match="handover.refused"):
            case.store.paper_set_start(**base, files=[{"length": len(RATE), "digest": _digest(RATE)}]*2, request=_request())
        valid, children = stage(case, base, [RATE, SUPPLEMENT])
        for child in children:
            case.store.paper_finalise(**child, request=_request())
        final = dict(base, root=valid["root"], papers=valid["papers"], words="Review both documents", request=_request())
        with pytest.raises(Failure, match="handover.refused"):
            case.store.paper_set_submit(**dict(final, papers=list(reversed(valid["papers"]))))
        with pytest.raises(Failure, match="handover.refused"):
            case.store.paper_submit(**children[0], words="First only", request=_request())
        case.outcome = "offline"
        with pytest.raises(Failure, match="upload.unchecked"):
            case.store.paper_set_submit(**final)
        assert not case.cited
        _counts(case, 0)
        case.outcome = "clean"
        saved = case.store.paper_set_submit(**final)
        assert saved == case.store.paper_set_submit(**final)
        assert saved["state"] == "submitted"
        read = dict(account=case.account, matter=saved["matter"])
        papers = case.store.paper_originals(**read)["papers"]
        assert [one["paper"] for one in papers] == valid["papers"]
        assert [[page["anchor"] for page in one["pages"]] for one in papers] == [["D1.1", "D1.2", "D1.3"], ["D2.1", "D2.2"]]
        assert "Signed amendment" in case.store.resolve(**read, label="D1.2")["words"]
        assert len(case.cited) == 5
        _counts(case, 1)


@pytest.mark.browser
def test_s6_m4_ordered_upload_and_m1_missing_annexure(tmp_path):
    with temporary_cluster() as pg, _exercise(tmp_path, (RATE, NOTICE, SUPPLEMENT), target=pg) as case:
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            field = page.get_by_label("Approved PDF papers")
            question = page.get_by_label("What should the evaluator look for?")
            stage_button = page.get_by_role("button", name="Stage paper")
            status = page.locator("#paper-status")
            send = page.get_by_role("button", name="Send", exact=True)
            def choose(data, what):
                expect(stage_button).to_be_enabled()
                field.set_input_files([{"name": f"Paper{i+1}.pdf", "mimeType": "application/pdf", "buffer": doc}
                                       for i, doc in enumerate(data)])
                question.fill(what)
                stage_button.click()
            chunks = _drop_ack(page, "part")
            choose([RATE, SUPPLEMENT], "INDIGO-27. Compare the signed rate and unsigned offer.")
            expect(status).to_contain_text("Connection interrupted")
            _counts(case, 0)
            expect(send).to_be_disabled()
            _screenshot(page, "S6-A-part-held")
            page.get_by_role("button", name="Retry upload").click()
            _stage_status(status, "Scan cleared", RATE, SUPPLEMENT)
            assert chunks[0] == chunks[1]
            _counts(case, 0)
            assert not case.cited
            responses = _drop_ack(page, "set_submit")
            page.get_by_role("button", name="Submit paper").click()
            expect(status).to_contain_text("Connection interrupted")
            _counts(case, 1)
            page.get_by_role("button", name="Retry submission").click()
            expect(page.locator(".yours .words")).to_have_text(["INDIGO-27. Compare the signed rate and unsigned offer."], timeout=10_000)
            expect(page.locator("#paper-pages")).to_contain_text("simulated lead citations", timeout=10_000)
            assert responses[0] == responses[1]
            page.get_by_role("button", name="Open page 2 · D1.2").click()
            expect(page.locator("#paper-pages pre")).to_contain_text("Signed amendment")
            page.get_by_role("button", name="Open page 3 · D1.3").click()
            expect(page.locator("#paper-pages pre")).to_contain_text("Unsigned offer")
            _screenshot(page, "S6-A-ordered-pages")
            _counts(case, 1)
            page.unroute("**/api/papers/part")
            page.unroute("**/api/papers/set_submit")
            page.get_by_role("link", name="+ New matter").click()
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
            choose([NOTICE], "AMBER-41. The annexure has not been supplied.")
            _stage_status(status, "Scan cleared", NOTICE)
            page.get_by_role("button", name="Submit paper").click()
            expect(page.locator(".yours .words")).to_have_text(["AMBER-41. The annexure has not been supplied."], timeout=10_000)
            expect(page.locator("#paper-pages")).to_contain_text("Possibly missing · Annexure Q", timeout=10_000)
            # No lead has answered here, so nothing has begun legal work and no board stands beside the conversation.
            expect(page.locator("#board")).to_be_hidden()
            begun(case.kept, page.url.partition("#")[2])
            page.reload()
            expect(page.locator("#board").get_by_role("button", name="Possibly missing · Annexure Q", exact=True)).to_be_visible()
            page.locator("#paper-pages p").filter(has_text="Possibly missing · Annexure Q").scroll_into_view_if_needed()
            _screenshot(page, "S6-B-missing-annexure")
            matter = page.url.partition("#")[2]
            page.get_by_role("button", name="Open page 2 · D1.2").click()
            expect(page.locator("#paper-pages pre")).to_contain_text("5 April")
            choose([SUPPLEMENT], "Here is the separate register.")
            _stage_status(status, "Scan cleared", SUPPLEMENT)
            page.get_by_role("button", name="Submit paper").click()
            expect(page.locator(".yours .words").last).to_have_text("Here is the separate register.", timeout=10_000)
            expect(page.locator("#paper-pages")).to_contain_text("D2.2", timeout=10_000)
            expect(page.locator("#paper-pages")).not_to_contain_text("Possibly missing · Annexure Q")
            expect(page.locator("#board")).not_to_contain_text("Possibly missing · Annexure Q")
            page.get_by_role("button", name="Open page 2 · D2.2").click()
            expect(page.locator("#paper-pages pre").last).to_contain_text("7 April")
            assert page.url.partition("#")[2] == matter
            page.reload()
            expect(page.locator(".yours .words")).to_have_text([
                "AMBER-41. The annexure has not been supplied.",
                "Here is the separate register."], timeout=15_000)
            assert page.url.partition("#")[2] == matter
            expect(page.locator("#paper-pages")).to_contain_text("D1.2", timeout=15_000)
            _screenshot(page, "S6-B-reopened-originals")
            assert _query(case, "SELECT count(*) FROM matter") == [(2,)]
            assert _query(case, "SELECT count(*) FROM entry") == [(3,)]
            assert not errors and all(url.startswith(address + "/") for url in asked)
            context.close()
