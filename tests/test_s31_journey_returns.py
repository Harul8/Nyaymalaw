"""S31 practice returns for the original journeys, using invented papers and a scripted reader."""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.shared.failures import Failure
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, hand_in, in_order
from tests.pg_rehearsal import temporary_cluster
from tests.test_s11_review import _engine, decision
from tests.test_s16_supplied import _verified_pack_reader
from tests.test_s21_drafts import proposed, reviewed
from tests.test_s28_feedback import browser_page, m3_paper
from tests.test_s2_invariants import _served, _screenshot
from tests.test_s35_intake import _digest, _exercise, _pdf, _stage_status
from tests.test_s3_invariants import _browser, _checked_original_send
from tests.test_s46_tasks import checked_followup, m5_paper
from tests.recent_work import choose_matter, delete_from_list, open_board


SIZES = [(1280, 800), (390, 844)]


def pack(name):
    root = os.environ.get("NM_S31_PRACTICE_PACK")
    if root:
        return (Path(root) / name).read_bytes()
    # Standalone CI has the same invented case mechanics without the
    # separately held practice pack. Local acceptance uses the exact pack.
    if name == "M5-Record-63.pdf":
        return m5_paper()
    if name == "M3-Kite-44.pdf":
        return m3_paper()
    pages = {
        "M1-Loom-41.pdf": ("AMBER-41 notice. Reply within ten calendar days after receipt.",
                           "Courier records receipt on 5 April. Clerk identity not established."),
        "M2-Loom-14.pdf": ("OCHRE-14 cheque and notice. Service date not shown.",
                           "Disputed liability, payment allocation and later demand."),
        "M7-Transit-82.pdf": ("COBALT-82 age and wage record are disputed.", "24,000 net pay requires confirmation."),
        "M9-Van-31.pdf": ("OAK-31 vehicle inventory and condition, not an order.", "Lender interest and title disputed."),
    }
    return _pdf(*pages[name])


def submit_papers(page, papers, words):
    status = page.locator("#paper-status")
    field = page.get_by_label("Approved PDF papers")
    stage = page.get_by_role("button", name="Stage paper")
    expect(field).to_be_enabled()
    expect(stage).to_be_enabled()
    field.set_input_files([
        {"name": name, "mimeType": "application/pdf", "buffer": data} for name, data in papers
    ])
    page.get_by_label("What should the evaluator look for?").fill(words)
    stage.click()
    _stage_status(status, "Scan cleared", *(data for _, data in papers))
    page.get_by_role("button", name="Submit paper").click()
    expect(page.locator(".yours .words")).to_have_text([words], timeout=15000)
    expect(page.locator("#paper-pages")).to_contain_text("simulated lead citations", timeout=15000)
    return page.url.partition("#")[2]


def work(case, words, form):
    lead = Scripted(in_order(hand_in(words, form=form)))
    reader = (Scripted(in_order(decision("neutral")), identity="stand-in-review")
              if form == "question" else reviewed(decision("full")))
    next_work = Runner(case.store, _engine(case.store, lead, reader), wait=0).next_work()
    assert next_work is not None
    next_work.do()
    assert lead.given and reader.given
    return "\n".join(text for call in lead.given for text in call["material"])


def open_source(page, entry, paper, marker):
    page.locator(f"#entry-{entry} .source").filter(has_text=f"your paper {paper}, page 1").first.click()
    expect(page.locator("#reading-title")).to_contain_text(f"your paper {paper}, page 1")
    expect(page.locator("#reading-words")).to_contain_text(marker)
    page.get_by_role("button", name="Close").click()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", SIZES)
def test_uj1_uj16_m1_plaint_notice_and_witness_proof_matrix(tmp_path, width, height):
    notice = pack("M1-Loom-41.pdf")
    plaint = _pdf("PL41 allegation: reply was late. Relief sought is enforcement of the private term.",
                  "The claimant relies on the courier sheet; the receiving desk disputes the date.")
    witnesses = _pdf("W41: clerk A says receipt on 5 April. Clerk B says register records 7 April.",
                     "Clerk B has not supplied the register. No independent proof of clerk identity.")
    papers = (("Notice.pdf", notice), ("Plaint.pdf", plaint), ("Witness statements.pdf", witnesses))
    with temporary_cluster() as pg, _exercise(tmp_path, tuple(data for _, data in papers), target=pg) as case:
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            matter = submit_papers(page, papers, "AMBER-41. Read the plaint and notice; where does the client stand?")
            scope = {"account": case.account, "matter": matter}
            material = work(case, "The plaint alleges a late reply [D2.1]. The private notice counts ten days after receipt [D1.1]. "
                            "The competing witness accounts differ [D3.1]. Verify the original register first and preserve the courier sheet; "
                            "the other side relies on the late-reply allegation. Do not assert a finding on receipt.", "full advice")
            expect(page.locator("#entry-2 .reply")).to_contain_text("Verify the original register")
            assert "PL41 allegation" in material and "W41" in material
            assert {_digest(data) for _, data in papers} <= set(case.scanned)
            open_source(page, 2, 2, "PL41 allegation")
            checked_followup(page, case, scope, "Prepare a trial proof matrix and questions for both clerks.", 2)
            work(case, "Fact to prove: actual date of receipt. Evidence for 5 April: clerk A and courier record [D3.1, D1.2]. "
                 "Evidence against: clerk B reports 7 April [D3.1]. Contradiction: put both dates to each clerk; "
                 "establish identity and production of the underlying register [D3.2].", "full advice")
            expect(page.locator("#entry-4 .reply")).to_contain_text("Evidence against")
            expect(page.locator("#entry-4 .reply")).to_contain_text("put both dates to each clerk")
            open_source(page, 4, 3, "W41")
            page.locator("#entry-4").scroll_into_view_if_needed()
            _screenshot(page, f"S31-UJ1-UJ16-{width}")
            assert not errors and all(url.startswith(address + "/") for url in asked)
            with pg.admin(pg.database) as db:
                assert db.execute("SELECT count(*) FROM records.outgoing").fetchone()[0] == 0
            context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", SIZES)
def test_uj13_uj9_m9_handover_chronology_and_delete(tmp_path, width, height):
    inventory = pack("M9-Van-31.pdf")
    handover = _pdf("O31 handover note: next listing on 26 February 2024. Authority for release not yet supplied.",
                    "Vehicle inventory is not an order. Lender asserts interest. Obtain actual order and title papers.")
    papers = (("Inventory.pdf", inventory), ("Handover.pdf", handover))
    with temporary_cluster() as pg, _exercise(tmp_path, (inventory, handover), target=pg) as case:
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            matter = submit_papers(page, papers, "OAK-31. Take over this file; prepare a brief and chronology.")
            scope = {"account": case.account, "matter": matter}
            content = ("Brief: custody and deterioration require attention. The inventory does not by itself authorise release [D1.1, D2.2]. "
                       "The lender's interest remains disputed. Next listing: 26 February [D2.1]. First obtain the actual order and title papers.")
            material = work(case, content, "brief")
            expect(page.locator("#entry-2 .reply")).to_contain_text("First obtain the actual order")
            assert "O31 handover note" in material
            open_source(page, 2, 2, "O31 handover note")
            checked_followup(page, case, scope, "Separate known dates from uncertain events in a chronology.", 2)
            work(case, "Chronology: as at 12 February custody remains unresolved [M1]. Next listing 26 February [D2.1]. "
                 "The inventory is evidence of condition, not the order [D1.1]. Date of any release remains unknown [D2.2].", "chronology")
            expect(page.locator("#entry-4 .reply")).to_contain_text("Date of any release remains unknown")
            page.reload()
            expect(page.locator("#entry-4 .reply")).to_contain_text("26 February", timeout=15000)
            _screenshot(page, f"S31-UJ13-{width}")
            # The same M9 matter is now finished. Keep a distinct control
            # matter and exercise the actual fresh-identity deletion path.
            page.locator("#new-matter").click()
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
            _checked_original_send(page, "Unrelated control: review a separate invented lease.", f"S31-UJ9-control-{width}")
            sibling = page.url.partition("#")[2]
            assert sibling != matter
            choose_matter(page, page.locator(f'#matters a[href="#{matter}"]'))
            expect(page.locator("#entry-4 .reply")).to_contain_text("26 February")
            delete_from_list(page)
            page.get_by_role("button", name="Prepare deletion", exact=True).click()
            expect(page.locator(".yours .words")).to_have_count(0)
            page.get_by_role("button", name="Confirm deletion", exact=True).click()
            expect(page.get_by_role("heading", name="Pretend sign-in")).to_be_visible()
            page.get_by_role("link", name="first.advocate@example.com").click()
            expect(page.locator("#deletion-receipts")).to_contain_text("Deleted from NM", timeout=15000)
            expect(page.locator(f'#matters a[href="#{matter}"]')).to_have_count(0)
            choose_matter(page, page.locator(f'#matters a[href="#{sibling}"]'))
            expect(page.locator(".yours .words")).to_have_text(["Unrelated control: review a separate invented lease."])
            page.goto(address + "/app#" + matter)
            expect(page.locator("#matter-name")).to_have_text("This could not be found.", timeout=15000)
            expect(page.locator("#write")).to_be_hidden()
            expect(page.locator("body")).not_to_contain_text("OAK-31")
            _screenshot(page, f"S31-UJ9-{width}")
            assert not errors and all(url.startswith(address + "/") for url in asked)
            context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", SIZES)
def test_uj15_m5_junior_draft_allegation_by_allegation(tmp_path, width, height):
    order = pack("M5-Record-63.pdf")
    plaint = _pdf("P63 allegation 1: defendant received the register. Allegation 2: defendant destroyed it.",
                  "Allegation 3: defendant refused production. The actual date of receipt is disputed.")
    junior = _pdf("J63 draft: allegation 1 admitted. Allegation 3 denied because records were requested.",
                  "No answer to allegation 2. Draft wrongly states the receipt date was decided.")
    papers = (("Practice order.pdf", order), ("Plaint.pdf", plaint), ("Junior draft.pdf", junior))
    with temporary_cluster() as pg, _exercise(tmp_path, (order, plaint, junior), target=pg,
                                             **_verified_pack_reader(order)) as case:
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            submit_papers(page, papers, "SLATE-63. Examine the junior's draft allegation by allegation before it is used.")
            material = work(case, "Allegation 1 admitted [D2.1, D3.1]. Allegation 2 unanswered: obtain instructions and expressly "
                            "admit or deny destruction [D2.1, D3.2]. Allegation 3 denied [D2.2, D3.1]; check the actual records. "
                            "Correct the assertion that receipt was decided: the order makes no finding [D1.1].", "draft examination")
            assert "P63 allegation" in material and "J63 draft" in material
            expect(page.locator("#entry-2 .reply")).to_contain_text("Allegation 2 unanswered")
            expect(page.locator("#entry-2 .reply")).to_contain_text("the order makes no finding")
            open_source(page, 2, 3, "J63 draft")
            _screenshot(page, f"S31-UJ15-{width}")
            assert not errors and all(url.startswith(address + "/") for url in asked)
            context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", SIZES)
def test_uj3_m2_missing_service_clarification_and_continuation(tmp_path, width, height):
    notice = pack("M2-Loom-14.pdf")
    with temporary_cluster() as pg, _exercise(tmp_path, (notice,), target=pg) as case:
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            matter = submit_papers(page, (("Cheque papers.pdf", notice),),
                                  "OCHRE-14. Can we proceed on this cheque? The notice receipt date is missing.")
            scope = {"account": case.account, "matter": matter}
            work(case, "The papers show a sequence of notice and cheque dates, and the actual service date remains unproved [D1.1]. "
                 "While checking liability, please provide the date the notice was received.", "question")
            open_board(page)
            expect(page.get_by_role("button", name="Answer this question", exact=True)).to_be_visible()
            page.get_by_role("button", name="Answer this question", exact=True).click()
            checked_followup(page, case, scope, "The acknowledged notice was received on 2 June 2026; the acknowledgement is not yet supplied.", 2)
            entries = case.store.conversation(**scope)["entries"]
            assert entries[-2]["whose"] == "question" and entries[-1]["answers"] == entries[-2]["label"]
            work(case, "You report receipt on 2 June [M3]. The original acknowledgement is still missing [D1.1]. "
                 "Reconcile liability and service separately before concluding timing.", "full advice")
            expect(page.locator("#entry-4 .reply")).to_contain_text("You report receipt on 2 June")
            expect(page.locator("#entry-4 .reply")).to_contain_text("still missing")
            _screenshot(page, f"S31-UJ3-{width}")
            assert not errors and all(url.startswith(address + "/") for url in asked)
            context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", SIZES)
def test_uj19_similar_m1_m2_matters_and_m3_other_advocate(tmp_path, width, height):
    m1, m2, m3 = (pack(name) for name in ("M1-Loom-41.pdf", "M2-Loom-14.pdf", "M3-Kite-44.pdf"))
    with temporary_cluster() as pg, _exercise(tmp_path, (m1, m2, m3), target=pg) as case:
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda _: True) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            first, page, asked, errors = browser_page(browser, address, "first", width, height)
            alpha = submit_papers(page, (("First notice.pdf", m1),),
                                  "AMBER-41. The courier records 5 April. What is the last day of the private period?")
            work(case, "On the supplied private count, receipt on 5 April gives 15 April [D1.1, D1.2].", "full advice")
            expect(page.locator("#entry-2 .reply")).to_contain_text("15 April")
            page.locator("#new-matter").click()
            expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
            beta = submit_papers(page, (("Cheque notice.pdf", m2),),
                                 "OCHRE-14. Similar notice question, but when did this notice arrive?")
            material = work(case, "The receipt date is missing in this matter [D1.1]. Please provide its own acknowledgement.", "question")
            assert "15 April" not in material and "AMBER-41" not in material
            open_board(page)
            expect(page.get_by_role("button", name="Answer this question", exact=True)).to_be_visible()
            expect(page.locator("body")).not_to_contain_text("15 April")
            assert alpha != beta
            _screenshot(page, f"S31-UJ19-missing-{width}")
            second, other, other_asked, other_errors = browser_page(browser, address, "second", width, height)
            gamma = submit_papers(other, (("Settlement.pdf", m3),),
                                  "KITE-44. Can the private settlement bind the other supplier?")
            material = work(case, "The settlement concerns the signatories; the other supplier's position remains open [D1.1].", "full advice")
            assert "15 April" not in material and "OCHRE-14" not in material and "AMBER-41" not in material
            expect(other.locator("#entry-2 .reply")).to_contain_text("other supplier's position remains open")
            with other.expect_response(lambda reply: reply.url.endswith("/api/view")
                                       and reply.request.method == "POST"
                                       and reply.request.post_data_json.get("matter") == alpha) as denied:
                other.goto(address + "/app#" + alpha)
            assert denied.value.status == 404
            expect(other.locator("#matter-name")).to_have_text("This could not be found.", timeout=15000)
            expect(other.locator("#write")).to_be_hidden()
            expect(other.locator("body")).not_to_contain_text("15 April")
            with other.expect_response(lambda reply: reply.url.endswith("/api/view")
                                       and reply.request.method == "POST"
                                       and reply.request.post_data_json.get("matter") == beta) as denied:
                other.goto(address + "/app#" + beta)
            assert denied.value.status == 404
            expect(other.locator("#matter-name")).to_have_text("This could not be found.", timeout=15000)
            expect(other.locator("#write")).to_be_hidden()
            expect(other.locator("body")).not_to_contain_text("OCHRE-14")
            other.goto(address + "/app#" + gamma)
            expect(other.locator("#entry-2 .reply")).to_contain_text("other supplier", timeout=15000)
            _screenshot(other, f"S31-UJ19-other-{width}")
            page.goto(address + "/app#" + alpha)
            expect(page.locator("#entry-2 .reply")).to_contain_text("15 April", timeout=15000)
            assert not errors and not other_errors and all(url.startswith(address + "/") for url in asked + other_asked)
            first.close()
            second.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", SIZES)
def test_uj5_m7_interrupted_independent_draft_read_and_correction(tmp_path, width, height):
    paper = pack("M7-Transit-82.pdf")
    with temporary_cluster() as pg, _exercise(tmp_path, (paper,), target=pg) as case:
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            matter = submit_papers(page, (("Transit records.pdf", paper),),
                                  "COBALT-82. Prepare a draft computation worksheet and questions for our first conference.")
            scope = {"account": case.account, "matter": matter}
            first = proposed("Dependency worksheet: age and income require confirmation [D1.1].",
                             document="Worksheet", audience="Advocate", blanks="Verify age and earnings.")
            lead = Scripted(in_order(first))

            def reader_failed(_):
                raise Failure("gateway.provider_temporary")

            failed_reader = Scripted(reader_failed, identity="stand-in-review")
            task = Runner(case.store, _engine(case.store, lead, failed_reader), wait=0).next_work()
            assert task is not None
            task.do()
            expect(page.get_by_role("button", name="Continue", exact=True)).to_be_enabled(timeout=15000)
            expect(page.locator("#doing")).to_contain_text("paused")
            expect(page.locator(".nms .reply")).to_have_count(0)
            assert len(lead.given) == 1 and len(failed_reader.given) == 1
            _screenshot(page, f"S31-UJ5-paused-{width}")
            checked_followup(page, case, scope, "Correction: the certified birth record gives age 36; 24,000 was net pay.", 2)
            proceed = page.get_by_role("button", name="Continue", exact=True)
            if proceed.is_visible():
                proceed.click()
            revised = proposed("Dependency worksheet: advocate reports age 36 and 24,000 net pay [M2]. "
                               "Confirm gross earnings and statutory adjustments before computing the award [D1.1].",
                               document="Worksheet", audience="Advocate", blanks="Wage breakdown and dependency evidence.")
            new_lead = Scripted(in_order(revised))
            reader = reviewed(decision("full"))
            task = Runner(case.store, _engine(case.store, new_lead, reader), wait=0).next_work()
            assert task is not None
            task.do()
            expect(page.locator(".nms .reply")).to_have_count(1, timeout=15000)
            checked = case.store.conversation(**scope)["entries"]
            assert [entry["whose"] for entry in checked] == ["message", "message", "reply"]
            copy = case.store.export_source(account=case.account, matter=matter, entry=checked[-1]["label"])
            assert "age 36" in copy["text"] and "24,000 net pay" in copy["text"]
            assert len(new_lead.given) == 1 and reader.given and len(lead.given) == 1
            _screenshot(page, f"S31-UJ5-continued-{width}")
            with pg.admin(pg.database) as db:
                assert db.execute("SELECT count(*) FROM records.outgoing").fetchone() == (0,)
            assert not errors and all(url.startswith(address + "/") for url in asked)
            context.close()
