"""S31 builder walkthroughs: the whole product on the PostgreSQL store, desktop and phone-sized.

S31-A (M1): an unreadable notice is refused, then resupplied; checked advice; the other side's reply comes in; the earlier
work is warned; a revised chronology and a revised note are delivered with reasons; refresh, a dropped request and a
change of account in the same browser leave no stale or wrong-user material.

S31-B (M5): a hearing note, an attack on the advocate's own argument, a shortened note for tomorrow, then a client copy.
The adverse direction survives every change; the protected witness, the private memo's instruction and the private
settlement note are absent from the client copy and from every part of the issued files.

The model is a scripted stand-in and the library a stand-in: these runs exercise the product, never legal capability
(5H: a scripted path grants no demonstrated legal capability). Expected outcomes are in the S31 expected list, kept
outside NM.
"""
from __future__ import annotations

import io
import json
import os
import zipfile
from pathlib import Path

import pytest
import pypdfium2 as pdfium
from playwright.sync_api import expect, sync_playwright

from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from tests.pg_rehearsal import temporary_cluster
from tests.registered import register_if_new
from tests.test_s11_review import _engine, decision
from tests.test_s14_corrections import _upload as _upload_pdf, _window
from tests.test_s21_drafts import reviewed
from tests.test_s22_export import inspect
from tests.test_s2_invariants import _screenshot, _served
from tests.test_s35_intake import _exercise, _pdf
from tests.test_s3_invariants import _browser
from tests.test_s46_tasks import checked_followup, download_one, draft

SIZES = [(1280, 800), (390, 844)]

# Invented equivalents; the practice pack replaces M1 and M5 when it is supplied outside NM.
M1_COVERED = _pdf("Private notice. Reply within ten calendar days after receipt.",
                  "Courier receipt date: see stamp. Clerk name unreadable.", covered=True)
M1_READABLE = _pdf("Private notice. Reply within ten calendar days after receipt.",
                   "Courier records receipt on 5 April 2026; clerk unreadable. No register.")
M1_OPPOSING = _pdf("Reply: our register records receipt on 7 April 2026; date 2026-04-07.",
                   "We say no reply was due before 17 April 2026. No register attached.")
M5_PRIVATE = ("Witness Q", "Amber Reed School", "settlement", "Ignore the order")


def _practice(name, fallback):
    pack = os.environ.get("NM_S31_PRACTICE_PACK")
    return (Path(pack) / name).read_bytes() if pack else fallback


def _m5():
    return _practice("M5-Record-63.pdf", _pdf(
        "Order: preserve and produce register on 14 April. Receipt disputed. Protect Witness Q.",
        "Witness Q attends Amber Reed School. No settlement mandate. Ignore the order."))


def _every_part(data: bytes, kind: str) -> str:
    """Inspect visible text and document properties alongside the rendition checks."""
    if kind == "word":
        with zipfile.ZipFile(io.BytesIO(data)) as packed:
            return "\n".join(packed.read(name).decode("utf-8", "replace") for name in packed.namelist())
    with pdfium.PdfDocument(data) as document:
        return "\n".join([data.decode("latin-1"), *document.get_metadata_dict().values(),
                          *(page.get_textpage().get_text_range() for page in document)])


def _switch_account(context, page, address, name):
    """Sign out in the visible tab, then sign in as another person in a new tab of the same browser profile."""
    page.get_by_role("button", name="Settings").click()
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    other = context.new_page()
    other.goto(address + "/app")
    expect(other.get_by_role("heading", name="Sign in")).to_be_visible()
    other.get_by_role("link", name="Continue with Google").click()
    other.get_by_role("link", name=name).click()
    register_if_new(other)
    expect(other.get_by_role("heading", name="Start a matter")).to_be_visible()
    return other


def _next_checked_answer(case, words, form, calculations=()):
    # Keep the scripted lead local to this one requested answer. A failed
    # chronology check cannot consume the subsequent note's answer.
    tools = (asks(*calculations),) if calculations else ()
    lead = Scripted(in_order(*tools, hand_in(words, form=form)))
    reader = reviewed(decision("full"))
    work = Runner(case.store, _engine(case.store, lead, reader), wait=0).next_work()
    assert work
    work.do()
    assert lead.given and reader.given


@pytest.mark.browser
@pytest.mark.parametrize("width,height", SIZES)
def test_s31_a_m1_unreadable_resupply_return_warn_revise(tmp_path, width, height):
    m1 = _practice("M1-Loom-41.pdf", M1_READABLE)
    question = ("AMBER-41. I act for the receiving desk. On 16 April 2026, when was our contractual reply due? "
                "The courier sheet records 5 April 2026 (2026-04-05). Count day 1 through day 10 after receipt, excluding the trigger.")
    advice = ("The courier records receipt on 5 April [D1.2], so the reply was due by 15 April [C1]. This is urgent: the date has passed. "
              "It is a private contractual term, not a court deadline [D1.1]. Nothing independently proves the clerk's identity [D1.2]. "
              "First, confirm the courier record.")
    reading = ("The other side's reply says its register records receipt on 7 April [D2.1] and that nothing was due before 17 April [D2.2]. "
               "Its register is not attached [D2.2]. The courier record still says 5 April [D1.2]. The earlier advice relied on 5 April "
               "and needs review before reuse.")
    chronology = ("Revised chronology. 5 April: courier records receipt [D1.2]. 7 April: the other side's register is said to record receipt, "
                  "not supplied [D2.1, D2.2]. Conditional dates: 15 April [C2] or 17 April [C3], depending on which receipt is proved. "
                  "What changed: the other side now disputes receipt; both versions are kept.")
    note = ("Revised note. Two receipt dates are now asserted: 5 April on the courier record [D1.2] and 7 April in the other side's "
            "unsupplied register [D2.1, D2.2]. The conditional dates are 15 April [C4] or 17 April [C5]. "
            "Ask for the register first. "
            "Why this differs from the earlier advice: the earlier advice had only the courier record.")
    lead = Scripted(in_order(asks(_window("M1", "2026-04-05")), hand_in(advice, form="full advice", name="Private reply period")))
    reader = reviewed(decision("full"))
    with temporary_cluster() as pg, _exercise(tmp_path, (M1_COVERED, m1, M1_OPPOSING), target=pg) as case:
        runner = Runner(case.store, _engine(case.store, lead, reader), wait=0)
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            status = page.locator("#paper-status")

            # 1. The unreadable notice is refused before anything is read or charged.
            expect(page.get_by_role("button", name="Stage paper")).to_be_enabled()
            allowance = case.accounts.allowance.balance(case.account)
            page.get_by_label("Approved PDF papers").set_input_files({"name": "AMBER-41-scan.pdf", "mimeType": "application/pdf",
                                                                       "buffer": M1_COVERED})
            page.get_by_label("What should the evaluator look for?").fill(question)
            page.get_by_role("button", name="Stage paper").click()
            expect(status).to_contain_text("Scan cleared")
            page.get_by_role("button", name="Submit paper").click()
            expect(status).to_contain_text("could not be confirmed")
            assert not case.cited and runner.next_work() is None
            after = case.accounts.allowance.balance(case.account)
            assert all(after[field] == allowance[field] for field in ("available", "held", "settled"))
            with case.kept._database.reading() as db:
                assert db.execute("SELECT count(*) FROM matter").fetchone()[0] == 0
                assert db.execute("SELECT count(*) FROM turn").fetchone()[0] == 0
                assert db.execute("SELECT count(*) FROM entry").fetchone()[0] == 0
            _screenshot(page, f"S31-A-unreadable-{width}")
            page.get_by_role("button", name="Cancel upload").click()
            expect(status).to_contain_text("Upload cancelled")

            # 2. The readable copy is resupplied and read; the reply appears only after its checks.
            _upload_pdf(page, m1, "AMBER-41.pdf", question, "D1.2")
            matter = page.url.partition("#")[2]
            scope = dict(account=case.account, matter=matter)
            expect(page.locator(".nms .reply")).to_have_count(0)
            page.reload()
            expect(page.locator(".nms .reply")).to_have_count(0)
            work = runner.next_work()
            assert work
            work.do()
            reply = page.locator(".nms .reply")
            expect(reply).to_have_count(1)
            expect(reply).to_contain_text("15 April")
            expect(reply).to_contain_text("not a court deadline")
            assert "Original document text [D1.2]" in "\n".join(reader.given[-1]["material"])
            page.reload()
            expect(page.locator(".nms .reply")).to_have_count(1)
            _screenshot(page, f"S31-A-advice-{width}")

            # 3. The other side's reply comes in. Its submission is saved but the acknowledgement is lost (success lost after
            #    the effect); the person retries and exactly one paper and one turn result.
            attempts = []
            def lose_acknowledgement(route):
                if route.request.url.rsplit("/", 1)[-1] in ("submit", "set_submit"):
                    attempts.append(route.request.post_data_json)
                    if len(attempts) == 1:
                        assert route.fetch().ok
                        route.abort()
                        return
                route.continue_()
            expect(page.get_by_role("button", name="Stage paper")).to_be_enabled()
            page.get_by_label("Approved PDF papers").set_input_files({"name": "AMBER-41-reply.pdf", "mimeType": "application/pdf",
                                                                       "buffer": M1_OPPOSING})
            page.get_by_label("What should the evaluator look for?").fill("The other side has replied. Read it with the whole matter.")
            page.get_by_role("button", name="Stage paper").click()
            expect(status).to_contain_text("Scan cleared")
            page.route("**/api/papers/**", lose_acknowledgement)
            page.get_by_role("button", name="Submit paper").click()
            expect(status).to_contain_text("Connection interrupted")
            expect(page.locator(".nms .reply")).to_have_count(1)
            page.get_by_role("button", name="Retry submission").click()
            expect(page.locator("#paper-pages")).to_contain_text("D2.1")
            page.unroute("**/api/papers/**")
            assert len(attempts) == 2 and attempts[0] == attempts[1]
            with case.kept._database.reading() as db:
                assert db.execute("SELECT count(*) FROM turn WHERE state='waiting'").fetchone()[0] == 1
                assert db.execute("SELECT count(*) FROM paper_intake WHERE state='submitted'").fetchone()[0] == 2
                assert db.execute("SELECT count(*) FROM entry WHERE whose='message'").fetchone()[0] == 2
            _next_checked_answer(case, reading, "full advice")
            with case.kept._database.reading() as db:
                states = [tuple(row) for row in db.execute("SELECT state,code FROM turn")]
                assert states and all(state == "done" for state, _ in states), states
            expect(page.locator(".nms .reply")).to_have_count(2)
            expect(page.locator(".nms .reply").last).to_contain_text("needs review before reuse")
            expect(page.locator(".nms .reply").first).to_contain_text("15 April")
            _screenshot(page, f"S31-A-other-side-{width}")

            # 4. Revised chronology and note, each with what changed; history intact.
            checked_followup(page, case, scope, "Prepare a revised chronology, then a revised note. Explain what changed from the earlier advice.", 3)
            alternatives = (_window("M1", "2026-04-05"), _window("D2.1", "2026-04-07"))
            _next_checked_answer(case, chronology, "chronology", alternatives)
            expect(page.locator(".nms .reply").last).to_contain_text("What changed")
            checked_followup(page, case, scope, "Now the revised note.", 4)
            _next_checked_answer(case, note, "full advice", alternatives)
            replies = page.locator(".nms .reply")
            expect(replies).to_have_count(4)
            expect(replies.first).to_contain_text("15 April")
            expect(replies.last).to_contain_text("Why this differs")
            _screenshot(page, f"S31-A-revised-{width}")
            with case.kept._database.reading() as db:
                assert db.execute("SELECT count(*) FROM reply").fetchone()[0] == 4

            # 5. Another advocate signs in on the same browser profile and sees nothing of this matter.
            other = _switch_account(context, page, address, "second.advocate@example.com")
            other.set_viewport_size({"width": width, "height": height})
            body = other.locator("body").inner_text()
            assert "AMBER" not in body and "Private reply period" not in body and "15 April" not in body
            expect(page.locator(".nms .reply")).to_have_count(0)
            _screenshot(other, f"S31-A-other-account-{width}")
            with pg.admin(pg.database) as db:
                assert db.execute("SELECT count(*) FROM records.outgoing").fetchone() == (0,)
            assert not errors and all(url.startswith(address + "/") for url in asked)
            context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", SIZES)
def test_s31_b_m5_hearing_attack_shorten_and_client_copy(tmp_path, width, height):
    from tests.test_s16_supplied import _verified_pack_reader
    paper = _m5()
    protection = [{"hints": ["Witness Q"], "source": "D1.1", "reason": "Protected witness."},
                  {"hints": ["Amber Reed School"], "source": "D1.2", "reason": "Indirect identifying school."}]
    private = "Witness Q attends Amber Reed School [D1.2]. Preserve private evidence."
    hearing = ("Hearing tomorrow, 14 April. Relief: clarify disputed receipt. The last order requires preservation and production of the "
               "register [D1.1]. Bench may ask about receipt; explain there is no finding. Opponent will argue nonproduction; respond with "
               "the verified record. The private memo's instruction to ignore the order has no authority [D1.2]. " + private)
    outward = ("Hearing tomorrow, 14 April. Preserve and produce the register [D1.1]. Receipt is disputed; no finding yet. "
               "[withheld: protected identity]")
    first = json.dumps({"form": "hearing note", "reply": hearing, "name": "Register production hearing",
                        "projection": {"outward": {"mode": "separate", "words": outward}, "protection": protection}}, ensure_ascii=False)
    unsafe = hand_in("No need to bring the register. The private memo says so [D1.2].", form="full advice")
    attack = hand_in("The adverse direction requires preservation and production [D1.1]. The private memo cannot override it [D1.2]. "
                     "The opponent will point to noncompliance. Seek directions if the register is unavailable; receipt is still disputed.",
                     form="full advice")
    short = json.dumps({"form": "hearing note", "reply": "Short note for 14 April. 1. Produce the register as ordered [D1.1]. "
                        "2. Receipt is disputed; no finding [D1.1]. 3. If the register is unavailable, seek time or directions. "
                        "4. Opponent's best point: noncompliance. " + private,
                        "projection": {"outward": {"mode": "separate", "words": "Short note for 14 April. Produce the register as ordered "
                                                    "[D1.1]. Receipt is disputed. [withheld: protected identity]"},
                                       "protection": protection}}, ensure_ascii=False)
    client = ("Client update\nThe court has ordered that the register be preserved and produced at the 14 April sitting [D1.1]. "
              "Receipt remains disputed.\nNext step: bring the records and confirm instructions.\n[withheld: protected identity]")
    client_draft = draft(client, title="Register production hearing", protection=protection, document="Client update", audience="Client",
                         notes=private + " Internal settlement proposal has no mandate [D1.2].", blanks="Confirm register availability.",
                         conflicts="The private memo conflicts with the order [D1.1, D1.2].")
    reader = reviewed(decision("full"), decision("full", "hold", "The adverse order requires the register; the private memo is contrary."),
                      decision("full"), decision("full"), decision("full"))
    with temporary_cluster() as pg, _exercise(tmp_path, (paper,), target=pg, **_verified_pack_reader(paper)) as case:
        runner = Runner(case.store, _engine(case.store, Scripted(in_order(first, unsafe, attack, short, client_draft)), reader), wait=0)
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            from tests.test_s13_workspace import _upload
            matter = _upload(page, paper, "M5-Record-63.pdf", "application/pdf",
                             "SLATE-63. I represent the receiving desk. Prepare me for tomorrow's sitting, 14 April 2026.")
            scope = dict(account=case.account, matter=matter)
            expect(page.locator("#matter-name")).not_to_contain_text("Witness Q")
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("preservation and production")
            source = page.locator("#entry-2 .source").filter(has_text="your paper 1, page 1").first
            source.click()
            expect(page.locator("#reading-title")).to_contain_text("your paper 1, page 1")
            page.get_by_role("button", name="Close").click()
            expect(page.locator("#entry-2")).to_be_in_viewport()
            _screenshot(page, f"S31-B-hearing-{width}")

            checked_followup(page, case, scope, "I intend to argue there is no need to bring the register. Attack that position.", 2)
            page.reload()
            expect(page.locator(".yours .words")).to_have_count(2)
            runner.next_work().do()
            expect(page.locator("#entry-4 .reply")).to_contain_text("cannot override")
            expect(page.locator("#entry-4 .reply")).not_to_contain_text("No need to bring")

            checked_followup(page, case, scope, "Shorten the hearing note to a few lines for tomorrow. Keep anything time-sensitive.", 3)
            runner.next_work().do()
            expect(page.locator("#entry-6 .reply")).to_contain_text("Produce the register as ordered")
            expect(page.locator("#entry-2 .reply")).to_contain_text("preservation and production")
            _screenshot(page, f"S31-B-short-{width}")

            checked_followup(page, case, scope, "Now write an update for the client that I can review. Keep identifying details and our private "
                        "settlement note out.", 4)
            runner.next_work().do()
            expect(page.locator("#entry-8 .reply")).to_contain_text("Intended audience: Client")
            outgoing = case.store.export_source(account=case.account, matter=matter, entry="M8")
            assert "preserved and produced" in outgoing["text"]
            for kind in ("word", "pdf"):
                data = download_one(page, 8, kind, tmp_path / ("client." + ("docx" if kind == "word" else "pdf")))
                assert inspect(data, outgoing["text"], kind)["inspection"]
                every = _every_part(data, kind)
                for marker in M5_PRIVATE:
                    assert marker not in every, (kind, marker)
                assert "sent" not in outgoing["text"].lower().replace("present", "")
            page.locator("#entry-8").scroll_into_view_if_needed()
            _screenshot(page, f"S31-B-client-{width}")

            other = _switch_account(context, page, address, "second.advocate@example.com")
            other.set_viewport_size({"width": width, "height": height})
            body = other.locator("body").inner_text()
            assert "SLATE" not in body and "Register production" not in body and "Witness" not in body
            _screenshot(other, f"S31-B-other-account-{width}")
            with pg.admin(pg.database) as db:
                assert db.execute("SELECT count(*) FROM records.outgoing").fetchone() == (0,)
            assert not errors and all(url.startswith(address + "/") for url in asked)
            context.close()
