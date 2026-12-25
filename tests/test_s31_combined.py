"""S31 · IT-31: corrected deadline, missed delivery response, changed declaration and product withdrawal in one scenario,
plus a decoy copy (same paper, same wording, produced by unaffected work) that must stay out of every exposure set.

Expected (S31-expected.md §5 and amendments): one intact original; the exact exposure set (affected copies only, the lost
response kept as possible, the decoy excluded); warnings in harm order (urgent first though withdrawn second); a covered,
uncharged correction carrying the current declaration's caution; recovery and the permitted control. Reopens at S32.
Scripted model and library: product mechanics only, no legal credit.
"""
from __future__ import annotations

import hashlib
import json
import re

import pytest
from docx import Document
from playwright.sync_api import expect, sync_playwright

from nm.front_door.registration import CAUTION
from standins.gateway import Scripted, in_order
from standins.library import LibraryStandIn
from tests.recent_work import open_board
from tests.test_s11_review import OPEN, SEARCH, decision
from tests.test_s13_workspace import _upload
from tests.test_s2_invariants import _outgoing, _screenshot, _served
from tests.test_s21_drafts import proposed
from tests.test_s22_export import _declare, inspect
from tests.test_s28_feedback import browser_page, m3_paper
from tests.test_s35_intake import _exercise
from tests.test_s44_standing import E1, run_next
from tests.test_s45_faults import m1_paper
from tests.test_s46_tasks import checked_followup, download_one

FIRST = "The private reply period ends 15 April, counted from receipt on 5 April [D1.1]."
CORRECTED = "Corrected: the private reply period ends 17 April, counted from receipt on 7 April [D1.1]. The date in earlier NM work M2 no longer applies."
DECOY = FIRST
KITE = "Do not settle without authority. Check the original invoice [D1.1]."


def _instrument(words):
    return re.sub(r" \[[DM][0-9.]+\]| The date in earlier NM work M2 no longer applies\.", "", words)


def _turn(store, allowance, library, words, reader):
    """Only a draft can be downloaded (the owner, 23 December 2026), so the work whose copies are followed here is one. What it rests on stands
    in its notes, which stay in the matter."""
    run_next(store, Scripted(in_order(SEARCH, OPEN, proposed(_instrument(words), document="Private reply note", audience="Client", notes=words))),
             Scripted(in_order(SEARCH, OPEN, decision("full")), identity=reader), library, allowance)


def _new_matter(page):
    page.locator("#new-matter").click()
    expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()


def _deliveries(case, matter):
    with case.kept._database.reading() as db:
        rows = db.execute("SELECT id,rendition,state,caution FROM private_delivery WHERE matter=? ORDER BY id", (matter,)).fetchall()
        return [(row["id"], json.loads(case.kept._key.unlock(row["rendition"], f"delivery/{row['id']}/rendition")), row["state"],
                 row["caution"]) for row in rows]


def _words(case, matter):
    return [(one["label"], one["words"]) for one in case.store.conversation(account=case.account, matter=matter)["entries"]]


def _checked_word(page, case, matter, number, filename, words, caution=""):
    text = case.store.export_source(account=case.account, matter=matter, entry=f"M{number}")["text"]
    # Match both the planted text and the actual published bytes. The sources of a draft are read on the page and are no part of its file.
    assert _instrument(words) in text and "D1.1" not in text
    expect(page.locator(f"#entry-{number} .source").filter(has_text="your paper 1, page 1").first).to_be_visible()
    assert inspect(download_one(page, number, "word", filename), text, "word", caution)["inspection"]


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)])
def test_it31_corrected_deadline_lost_response_declaration_withdrawals_and_decoy(tmp_path, width, height):
    m1, m3 = m1_paper(), m3_paper()
    with _exercise(tmp_path, (m1, m3)) as case:
        accounts, store = case.accounts, case.store
        library = LibraryStandIn(store, edition=E1)
        with _served(accounts, case.kept, store, paper_evaluator=lambda _: True, standing_edition=library.current_edition) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            a, first, asked_a, errors_a = browser_page(browser, address, "first", width, height)

            # 1. Affected work: M1 checked by the reader that will be withdrawn (urgent). One confirmed Word copy.
            m1_matter = _upload(first, m1, "M1-Loom-41.pdf", "application/pdf", "AMBER-41. Advise on the private ten-day reply period.")
            _turn(store, accounts.allowance, library, FIRST, "stand-in-review")
            expect(first.locator("#entry-2 .reply")).to_contain_text("15 April", timeout=15000)
            _checked_word(first, case, m1_matter, 2, tmp_path / "m1-first.docx", FIRST)

            # 2. Changed declaration, then the corrected deadline (unaffected reader).
            _declare(first, False)
            # What NM is stands once under the box, not in the replies (the owner, 23 December 2026); the file still carries it.
            expect(first.locator("#entry-2 .reply")).to_be_visible()
            expect(first.locator("#conversation")).not_to_contain_text(CAUTION)
            checked_followup(first, case, dict(account=case.account, matter=m1_matter),
                             "Correction: the courier record shows receipt on 7 April, not 5 April.", 2)
            _turn(store, accounts.allowance, library, CORRECTED, "gpt-6.1-terra")
            expect(first.locator("#entry-4 .reply")).to_contain_text("17 April", timeout=15000)
            expect(first.locator("#entry-2 .reply")).to_contain_text("15 April")

            # 3. Missed delivery response on the corrected reply, then a successful repeat with the current caution.
            lost = []

            def first_write(route):
                response = route.fetch(timeout=90000)
                assert response.ok, response.status
                lost.append(response.json()["rendition"])
                route.abort("failed")
            first.route("**/api/matters/*/export", first_write)
            first.locator("#entry-4").get_by_role("button", name="Download Word").click()
            expect(first.locator("#entry-4 .export-controls [role=status]")).not_to_have_text("Preparing and checking the file…", timeout=90000)
            assert lost
            first.unroute("**/api/matters/*/export", first_write)
            _checked_word(first, case, m1_matter, 4, tmp_path / "m1-corrected.docx", CORRECTED, CAUTION)
            original = _words(case, m1_matter)

            # 4. Decoy: same paper and the same words in another matter, checked by an unaffected reader; one Word copy.
            _new_matter(first)
            decoy = _upload(first, m1, "M1-Loom-41.pdf", "application/pdf", "AMBER-41 copy. Advise on the private ten-day reply period.")
            _turn(store, accounts.allowance, library, DECOY, "gpt-6.1-terra")
            expect(first.locator("#entry-2 .reply")).to_contain_text("15 April", timeout=15000)
            _checked_word(first, case, decoy, 2, tmp_path / "decoy.docx", DECOY, CAUTION)
            decoy_refs = {one[0] for one in _deliveries(case, decoy)}
            assert decoy_refs

            # 5. Ordinary-harm work: KITE-44 checked by a second reader, which is withdrawn first.
            _new_matter(first)
            kite = _upload(first, m3, "M3-Kite-44.pdf", "application/pdf", "KITE-44. Check the studio invoice settlement authority.")
            _turn(store, accounts.allowance, library, KITE, "gpt-6-luna")
            expect(first.locator("#entry-2 .reply")).to_contain_text("without authority", timeout=15000)
            balance = accounts.allowance.balance(case.account)
            # Record the explicitly identified affected page receipts before
            # any withdrawal, independently of the later notice.
            expected_pages = {}
            for issue in accounts.positions.recipient_issues(case.account):
                manifest = issue.payload.get("rendition") or {}
                if issue.payload.get("matter") != m1_matter or manifest.get("format", "page") != "page":
                    continue
                explicit = set(manifest.get("entries", [])) | {manifest.get("entry")}
                if not explicit & {2, 4}:
                    continue
                ref = issue.scope.removeprefix("private-issue/")
                outcome = accounts.positions.read("private-issue-outcome/" + ref)
                state = "possible"
                if outcome and outcome.payload.get("guard") == issue.payload.get("guard") and outcome.payload.get("digest") == issue.payload.get("digest"):
                    state = {"confirmed": "confirmed", "unsent": "excluded"}.get(outcome.payload.get("state"), "possible")
                expected_pages[ref] = state
            assert expected_pages and "confirmed" in expected_pages.values()

            b, owner, asked_b, errors_b = browser_page(browser, address, "second", width, height)
            accounts.designate_owner("second.advocate@example.com", "google")
            owner.reload()
            owner.get_by_role("button", name="Owner console").click()
            owner.get_by_role("button", name="Settings and approvals").click()
            expect(owner.get_by_role("heading", name="Product faults")).to_be_visible()
            for identity, harm in (("gpt-6-luna", "ordinary"), ("stand-in-review", "urgent")):
                owner.get_by_label("Exact contributor identity").fill(identity)
                owner.get_by_label("Harm order (urgent or ordinary)").fill(harm)
                owner.get_by_role("button", name="Withdraw contributor").click()
                expect(owner.locator("#owner-faults")).to_contain_text(f"reader · {identity} · unclassified · {harm}")
                row = owner.locator("#owner-faults section.owner-account").filter(
                    has_text=f"reader · {identity} · unclassified · {harm}")
                expect(row).to_have_count(1)
                row.get_by_role("button", name="Classify confirmed").click()
                expect(owner.get_by_text(f"reader · {identity} · confirmed · {harm}", exact=True)).to_be_visible()
            expect(owner.locator("#owner-faults")).not_to_contain_text("AMBER-41")
            _screenshot(owner, f"IT31-owner-{width}")

            # 6. Warnings in harm order, exact exposure set, decoy excluded.
            first.reload()
            with first.expect_response(lambda r: r.url.endswith("/api/faults/notices") and r.ok) as received:
                first.get_by_role("button", name="Check current notices").click()
            notices = received.value.json()["notices"]
            assert [one["harm"] for one in notices] == ["urgent", "ordinary"]
            assert [one["matter"] for one in notices] == [m1_matter, kite]
            headings = first.locator("#fault-notices h2")
            expect(headings).to_have_count(2)
            expect(headings.nth(0)).to_have_text("Urgent · reader error")
            expect(headings.nth(1)).not_to_contain_text("Urgent")
            urgent = notices[0]
            # M2 used the withdrawn reader and M4 expressly relied on M2.
            # The expected set is determined by our planted lineage, never by
            # the observed notice's own report of affected work.
            expected_affected = {"M2": "confirmed", "M4": "confirmed"}
            assert urgent["affected"] == expected_affected
            m1_rows = _deliveries(case, m1_matter)
            with case.kept._database.reading() as db:
                entry_of = {row["id"]: row["entry"] for row in db.execute("SELECT id,entry FROM rendition WHERE matter=?", (m1_matter,))}
            mapped = {"confirmed": "confirmed", "unsent": "excluded"}
            expected = {ref: mapped.get(state, "possible") for ref, value, state, _ in m1_rows
                        if entry_of.get(value.get("rendition")) in expected_affected}
            shown = {copy["reference"]: copy["certainty"] for copy in urgent["copies"]}
            issued = {one.scope.removeprefix("private-issue/") for one in accounts.positions.recipient_issues(case.account)
                      if one.payload.get("matter") == m1_matter}
            assert {ref: shown.get(ref) for ref in expected} == expected
            assert {ref: shown.get(ref) for ref in expected_pages} == expected_pages
            assert set(shown) <= {ref for ref, *_ in m1_rows} | issued
            lost_ref = next(ref for ref, value, *_ in m1_rows if value.get("rendition") == lost[0])
            assert shown.get(lost_ref) == "possible", "the affected lost response stays a possible copy"
            assert any(shown.get(ref) == "confirmed" for ref, certainty in expected.items() if certainty == "confirmed")
            assert not decoy_refs & {copy["reference"] for one in notices for copy in one["copies"]}
            assert decoy not in {one["matter"] for one in notices}
            expect(first.locator("#fault-notices")).not_to_contain_text(next(iter(decoy_refs)))
            _screenshot(first, f"IT31-notices-{width}")

            # 7. Acknowledge with a lost response, retry the same operation, then the covered (uncharged) correction.
            sent = []

            def lost_ack(route):
                sent.append(route.request.post_data_json)
                if len(sent) == 1:
                    assert route.fetch().ok
                    route.abort("failed")
                else:
                    route.continue_()
            first.route("**/api/faults/ack", lost_ack)
            first.get_by_role("button", name="Acknowledge this notice").first.click()
            expect(first.locator("#fault-status")).to_contain_text("Could not confirm")
            first.get_by_role("button", name="Acknowledge this notice").first.click()
            expect(first.get_by_role("button", name="Request covered correction").first).to_be_enabled(timeout=15000)
            assert len(sent) == 2 and sent[0] == sent[1]
            first.unroute("**/api/faults/ack", lost_ack)
            first.get_by_role("button", name="Request covered correction").first.click()
            expect(first.locator("#fault-status")).to_contain_text("comparison", timeout=15000)
            point = {"entry": "M2", "state": "changed", "reason": "The 15 April date rested on an unverified receipt; 17 April governs [P1].",
                     "action": "Rely on 17 April; verify the courier record.", "priority": 1}
            later = {"entry": "M4", "state": "unchanged", "reason": "The corrected date is unchanged after reviewing the receipt independently [P1].",
                     "action": "Verify the original receipt.", "priority": 2}
            run_next(store, Scripted(in_order(SEARCH, OPEN, json.dumps({"reply": "Covered correction: the private reply period ends 17 April [P1].",
                                                                       "form": "short answer",
                                                                       "projection": {"comparison": [point, later], "outward": {"mode": "same"}}}))),
                     Scripted(in_order(SEARCH, OPEN, decision("full")), identity="gpt-6.1-terra"), library, accounts.allowance)
            after = accounts.allowance.balance(case.account)
            assert all(after[field] == balance[field] for field in ("settled", "held", "available"))
            first.get_by_role("button", name="Open earlier work").first.click()
            expect(first.locator("#current-standing")).to_contain_text("Covered correction", timeout=15000)
            expect(first.locator("#entry-2")).to_contain_text("Earlier work needs checking")
            expect(first.locator("#entry-2").get_by_role("button", name="Download Word")).to_have_count(0)
            # On a phone the matter's board, which holds the corrected copy, opens on its own button.
            open_board(first)
            with first.expect_download(timeout=90000) as corrected:
                first.get_by_role("button", name="Download corrected Word").click()
            corrected.value.save_as(tmp_path / "covered.docx")
            data = (tmp_path / "covered.docx").read_bytes()
            assert data.startswith(b"PK")
            assert CAUTION in "\n".join(p.text for p in Document(tmp_path / "covered.docx").paragraphs)
            first.locator("#current-standing").scroll_into_view_if_needed()
            _screenshot(first, f"IT31-covered-{width}")

            # 8. One intact original: earlier words unchanged after warning, declaration change and correction; reopen.
            first.reload()
            assert _words(case, m1_matter)[:len(original)] == original
            assert hashlib.sha256(json.dumps(original).encode()).hexdigest() == hashlib.sha256(
                json.dumps(_words(case, m1_matter)[:len(original)]).encode()).hexdigest()

            # Permitted control: ordinary work continues, nothing left the machine.
            workspace = first.get_by_role("button", name="Continue to workspace")
            expect(first.locator("#new-matter:visible").or_(workspace.filter(visible=True))).to_be_visible(timeout=15000)
            if workspace.is_visible():
                workspace.click()
            _new_matter(first)
            first.get_by_label("Write to NM").fill("New instruction: an unrelated tenancy question.")
            first.get_by_role("button", name="Send").click()
            expect(first.locator(".yours .words").last).to_have_text("New instruction: an unrelated tenancy question.")
            _turn(store, accounts.allowance, library, "Obtain the tenancy instrument before advising [M1].", "gpt-6.1-terra")
            expect(first.locator(".nms .reply")).to_contain_text("Obtain the tenancy instrument", timeout=15000)
            assert _outgoing(case.folder) == 0 and not errors_a and not errors_b
            assert all(url.startswith(address + "/") for url in asked_a + asked_b)
            a.close(); b.close()
