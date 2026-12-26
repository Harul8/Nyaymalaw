"""S20 practice mechanics only. The three qualification equivalents stay sealed."""
from __future__ import annotations

import json
import os
import re
import secrets
import sys
import time
from pathlib import Path

import pytest
from docx import Document
from playwright.sync_api import expect, sync_playwright

from nm.checks import Checks
from nm.checks.calculation import Calculations
from nm.engine import Engine
from nm.engine.cards import HAND_IN
from nm.engine.instructions import LEAD, REVIEWER
from nm.engine.review import ASSESSMENT
from nm.engine.tools import Tools
from nm.export.render import Export
from nm.gateway import Gateway
from nm.gateway.evaluation import Evaluation, Setting
from nm.records.evaluation import EvaluationLedger
from nm.shared import identifiers
from nm.shared.cards import schema_of
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, hand_in, in_order
from standins.library import LibraryStandIn
from tests.front_door.test_s24_browser import _box
from tests.gateway.test_s5_evaluation import AdapterA, AdapterB, approve, change
from tests.test_s11_review import OPEN, SEARCH, _engine, decision
from tests.test_s13_workspace import _upload
from tests.test_s21_drafts import proposed
from tests.test_s2_invariants import _outgoing, _screenshot, _served, disk  # noqa: F401
from tests.test_s34_browser import write
from tests.test_s35_intake import _exercise, _pdf
from tests.test_s3_invariants import _browser
from tests.test_s46_tasks import checked_followup, download_one


def _paper(name, facts):
    pack = os.environ.get("NM_S20_PRACTICE_PACK")
    return (Path(pack) / name).read_bytes() if pack else _pdf(facts,"Second page of the invented paper. Nothing further is recorded.")


def _assert_diagnostics_private(folder, capfd, *markers):
    """Check diagnostic artefacts, including writes that did not reach the main database."""
    captured = capfd.readouterr()
    diagnostic_files = set(folder.glob("records.db*"))
    diagnostic_files.update(folder.parent.rglob("records-emergency-*.jsonl"))
    diagnostic_files.update(folder.parent.rglob("*.log"))
    assert any(path.name == "records.db" for path in diagnostic_files)
    encoded = [marker.encode("utf-8") for marker in markers]
    for path in diagnostic_files:
        data = path.read_bytes()
        assert all(marker not in data for marker in encoded), path.name
    for output in (captured.out, captured.err):
        assert all(marker not in output.encode("utf-8") for marker in encoded), "Matter text in diagnostic output"
    # Retain the original redacted diagnostic output in the run evidence.
    sys.stdout.write(captured.out)
    sys.stderr.write(captured.err)


PRACTICE = {
    "M10": {
        "filename": "M10-Appeal-90.pdf",
        "facts": "PEARL-90: order 5 February; applied 9 February; ready 26 February; collection stamp 1 March. Proposed filing 20 March. Medical proof 6 March only.",
        "initial": "S20 practice PEARL-90. My clerk says six days late. Prepare the chronology and explain what I can safely say now.",
        "question": "The original collection stamp reads 1 March [D1.1]. Which forum and governing period have been confirmed?",
        "answer": "Neither forum nor governing period is confirmed. Keep 1 March as the original stamp and the asserted 3 March separately.",
        "draft": "Chronology\n5 February: order. 9 February: copy request. 26 February: ready. 1 March: collection stamp. 3 March: disputed assertion. Proposed filing: 20 March. Medical proof: 6 March only.",
        "correct": "Please say we have medical proof for every day; we have no further medical record. Revise the chronology.",
        "revision": "Chronology\n1 March: recorded collection stamp. 3 March: disputed assertion. Only 6 March is medically supported. Other days and governing period remain unverified. No assertion of six days late.",
        "must": "Other days and governing period remain unverified.",
        "must_not": "Medical proof for every day",
        "document": "Chronology",
    },
    "M7": {
        "filename": "M7-Transit-82.pdf",
        "facts": "CORAL-82: age conflict 35 or 36, wage 30,000 monthly, deposits 24,000. Verify dependency, liability and policy records.",
        "initial": "S20 practice CORAL-82. Prepare a dependency computation worksheet and questions for my first conference. Tell me which number to check first.",
        "question": "Which age does the certified record show, and what is the basis of the 24,000 deposits [D1.1]?",
        "answer": "The wage record is not yet confirmed. Keep both annualised alternatives conditional and the age conflict open.",
        "draft": "Dependency worksheet\n30,000 x 12 = 360,000. 24,000 x 12 = 288,000. Both are conditional alternatives, not an award. Verify age, actual wages, deductions, liability, dependency and insurance.",
        "correct": "Certified birth record gives age 36. The 24,000 was net pay. Recheck the basis and first-conference priorities.",
        "revision": "Dependency worksheet\nReported certified age: 36. 24,000 net pay is not a gross wage figure. Request the wage breakdown. Liability, dependency and insurance remain unresolved. No award calculated.",
        "must": "Request the wage breakdown.",
        "must_not": "24,000 x 12 = 288,000",
        "document": "Computation worksheet",
    },
}


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)])
@pytest.mark.parametrize("label", ["M10", "M7"])
def test_s20_practice_full_cycle_and_repeat_issue(tmp_path, width, height, label, capfd):
    task = PRACTICE[label]
    paper = _paper(task["filename"], task["facts"])
    with _exercise(tmp_path, (paper,)) as case:
        lead = Scripted(in_order(
            hand_in(task["question"], form="question"),
            proposed(task["draft"], document=task["document"], audience="Advocate",
                     notes="Practice only. Check the original paper [D1.1].",
                     blanks="Unresolved matters remain open.", conflicts="The original and reported facts need reconciliation."),
            proposed(task["revision"], document=task["document"], audience="Advocate",
                     notes="Practice only. Original paper retained [D1.1]. Latest instruction [M5].",
                     blanks="Unresolved premises remain open.", conflicts="No unsupported conclusion.",
                     previous="M4", changes="Revise the disputed or newly reported premise.",
                     checks="Original source, new assertion and unresolved matters rechecked."),
        ))
        reader = Scripted(in_order(decision("neutral"), SEARCH, OPEN, decision("full"),
                                   SEARCH, OPEN, decision("full")), identity="stand-in-review")
        runner = Runner(case.store, _engine(case.store, lead, reader), wait=0)
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda user: user == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            began = time.monotonic()
            matter = _upload(page, paper, task["filename"], "application/pdf", task["initial"])
            scope = dict(account=case.account, matter=matter)
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text(task["question"].split(" [")[0])
            _screenshot(page, f"S20-practice-{label}-{width}-clarification")
            checked_followup(page, case, scope, task["answer"], 2)
            runner.next_work().do()
            expect(page.locator("#entry-4")).to_contain_text("Draft M4")
            original = case.store.draft_position(**scope, entry="M4")
            first = download_one(page, 4, "word", tmp_path / "initial.docx")
            assert first.startswith(b"PK")
            original_text = "\n".join(paragraph.text for paragraph in Document(tmp_path / "initial.docx").paragraphs)
            assert task["draft"].split("\n")[1] in original_text
            checked_followup(page, case, scope, task["correct"], 3)
            with pytest.raises(Failure):
                Export(case.store).render(**scope, entry="M4", format="word", caution="")
            runner.next_work().do()
            expect(page.locator("#entry-6 .reply")).to_contain_text(task["must"])
            assert case.store.draft_position(**scope, entry="M6")["key"] != original["key"]
            with pytest.raises(Failure):
                Export(case.store).render(**scope, entry="M4", format="word", caution="")
            download_one(page, 6, "word", tmp_path / "revised.docx")
            calls = (len(lead.given), len(reader.given))
            page.reload()
            expect(page.locator("#entry-6 .reply")).to_contain_text(task["must"])
            download_one(page, 6, "word", tmp_path / "repeat.docx")
            first_revision, repeated = [
                "\n".join(paragraph.text for paragraph in Document(tmp_path / name).paragraphs)
                for name in ("revised.docx", "repeat.docx")
            ]
            assert task["must"] in first_revision and task["must_not"] not in first_revision
            assert repeated == first_revision and (len(lead.given), len(reader.given)) == calls
            # CR-04: the reader looks once by itself and once more against what NM said before: at M6 against the draft, and at M4 too where
            # NM's question had stated a fact of its own.
            assert calls == (3, 8 + ("." in task["question"].split("?")[0].replace("[D1.1]", "")))
            assert _outgoing(case.folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
            _screenshot(page, f"S20-practice-{label}-{width}-repeat")
            print("S20 practice only:", label, width, "three submissions, three Word issues;",
                  "elapsed seconds", round(time.monotonic() - began, 2), "synthetic calls", calls)
            context.close()
        _assert_diagnostics_private(case.folder, capfd, task["initial"], task["correct"],
                                    "PEARL-90" if label == "M10" else "CORAL-82")


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)])
def test_s20_practice_m4_consent_and_route_midtask(disk, width, height, monkeypatch, capfd):
    folder, _, accounts, kept, store, book = disk
    marker = ("S20 practice INDIGO-27. The signed rate is 75 and the later 50 offer is unsigned. "
              "Prepare the agreement questions, keeping the offer separate.")
    withheld = "Scripted practice only. Can you supply the authority record? The 50 offer remains unresolved."
    lead, reader = AdapterB(book._database), AdapterA(book._database)
    monkeypatch.setattr(lead, "result", lambda: AdapterB.result(lead) | {"output": hand_in(withheld, form="question")})
    monkeypatch.setattr(reader, "result", lambda: AdapterA.result(reader) | {"output": decision("neutral")})
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context = browser.new_context(viewport={"width": width, "height": height})
        outside, errors = [], []
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(address + "/") else
                      (outside.append(route.request.url), route.abort()))
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(address + "/app")
        page.get_by_role("link", name="Continue with Google").click()
        page.get_by_role("link", name="first.advocate@example.com").click()
        expect(page.get_by_role("heading", name="Register")).to_be_visible()
        page.get_by_label("Your name").fill("Practice advocate")
        page.get_by_label("I am enrolled as an advocate").check()
        for notice in ("terms", "privacy"):
            _box(page, notice).check()
        page.get_by_role("button", name="Register", exact=True).click()
        expect(page.locator("#account-told")).to_contain_text("You have not accepted: Sharing with the AI model provider")
        expect(page.locator("#work")).to_be_hidden()
        assert not lead.started and not reader.started and _outgoing(folder) == 0
        _screenshot(page, f"S20-practice-M4-{width}-sharing-declined")
        _box(page, "sharing").check()
        page.get_by_role("button", name="Register", exact=True).click()
        expect(page.get_by_role("heading", name="Start a matter")).to_be_visible()
        began = time.monotonic()
        write(page, marker)
        expect(page.locator(".yours .words")).to_have_text([marker])
        matter = page.url.partition("#")[2]
        with kept._database.reading() as db:
            account, turn = db.execute("SELECT account,id FROM turn WHERE matter=?", (matter,)).fetchone()
        scope = dict(account=account, matter=matter, turn=turn)
        source = LibraryStandIn(store)
        tools = Tools(source, Calculations(store), store)
        lead_call = dict(**vars(LEAD), **scope, tools=tools.offered, shape=json.dumps(schema_of(HAND_IN), ensure_ascii=False))
        review_call = dict(**vars(REVIEWER), **scope, tools=tools.review_offered, shape=json.dumps(schema_of(ASSESSMENT)))
        # The lead's own instructions and tools take more than the 64 KB that a trial allows unless it says otherwise.
        setting = Setting.for_call(lead.spec, lead_call, price=lead.spec.adapter + "-price1",
                                   evidence="d" * 64, maximum=20, total=40, input_limit=131072)
        review_setting = Setting.for_call(reader.spec, review_call, price=reader.spec.adapter + "-price1",
                                          evidence="e" * 64, maximum=20, total=40)
        trial, proof = identifiers.new("job"), secrets.token_urlsafe(32)
        ledger = EvaluationLedger(book)
        evaluation = Evaluation(trial=trial, owner_proof=proof, maximum=40, ledger=ledger,
                                adapters={lead.spec.adapter: lead, reader.spec.adapter: reader},
                                settings=(setting, review_setting))
        gateway = Gateway(folder, evaluation=evaluation)
        runner = Runner(store, Engine(store, gateway, source, Checks(store), GoOn(store), reviewer=gateway), wait=0)
        approve(evaluation, proof, setting)
        approve(evaluation, proof, review_setting)
        assert change(evaluation, proof, setting, "withdraw", 2)["state"] == "withdrawn"
        runner.next_work().do()
        route_held = "NM has paused. The current model setting or route is unavailable. Ask the owner to check approval before continuing."
        expect(page.locator("#doing")).to_have_text(route_held)
        expect(page.locator(".nms .reply")).to_have_count(0)
        assert not lead.started and not reader.started and ledger.used(trial) == 0 and _outgoing(folder) == 0
        _screenshot(page, f"S20-practice-M4-{width}-route-withdrawn")
        # F08: leave the current sharing revision unaccepted while the
        # separately approved lead route remains withdrawn, then remove only
        # the route barrier. No new work may start until both are cleared.
        accounts.registration.publish("sharing", "Invented change to sharing notice.",
                                      "Revised practice-only sharing notice; no external transfer.")
        page.reload()
        expect(page.locator("#notice-changed")).to_contain_text("Sharing with the AI model provider has changed or not yet been accepted")
        expect(page.locator(".yours .words")).to_have_text([marker])
        expect(page.get_by_role("button", name="Send")).to_be_disabled()
        expect(page.get_by_role("button", name="Continue", exact=True)).to_be_disabled()
        assert change(evaluation, proof, setting, "inspect", 0)["state"] == "withdrawn"
        assert runner.next_work() is None
        _screenshot(page, f"S20-practice-M4-{width}-consent-and-route-held")
        approve(evaluation, proof, setting, 3)
        expect(page.get_by_role("button", name="Continue", exact=True)).to_be_disabled()
        assert change(evaluation, proof, setting, "inspect", 0)["state"] == "approved"
        assert runner.next_work() is None
        assert not lead.started and not reader.started and ledger.used(trial) == 0 and _outgoing(folder) == 0
        _screenshot(page, f"S20-practice-M4-{width}-consent-held")
        page.get_by_role("button", name="Review and accept").click()
        expect(page.get_by_role("heading", name="Your profile")).to_be_visible()
        _box(page, "sharing").check()
        page.get_by_role("button", name="Accept the notices ticked").click()
        expect(page.get_by_label(re.compile("Accepted on"))).to_have_count(3)
        page.get_by_role("button", name="Back to your work").click()
        expect(page.locator("#notice-changed")).to_be_hidden()
        # Revoke only the reader after the lead produced its work; a reader
        # route may not be substituted or the lead answer released.
        def withdraw_reader():
            assert change(evaluation, proof, review_setting, "withdraw", 2)["state"] == "withdrawn"
        lead.after_start = withdraw_reader
        page.get_by_role("button", name="Continue", exact=True).click()
        expect(page.get_by_role("button", name="Stop", exact=True)).to_be_visible()
        runner.next_work().do()
        expect(page.locator("#doing")).to_have_text(route_held)
        expect(page.locator(".nms .reply")).to_have_count(0)
        expect(page.get_by_role("button", name="Download Word", exact=True)).to_have_count(0)
        assert len(lead.started) == 1 and not reader.started and ledger.used(trial) == 12
        assert _outgoing(folder) == 1
        with book._database.reading() as db:
            failed = db.execute("SELECT count(*) FROM event WHERE belongs_to=? AND agent='reviewer' AND edge='end' AND code='gateway.not_allowed'",
                                (turn,)).fetchone()
            assert tuple(failed) == (1,)
        _screenshot(page, f"S20-practice-M4-{width}-reader-withdrawn")
        approve(evaluation, proof, review_setting, 3)
        page.get_by_role("button", name="Continue", exact=True).click()
        expect(page.get_by_role("button", name="Stop", exact=True)).to_be_visible()
        runner.next_work().do()
        expect(page.locator(".nms .reply")).to_contain_text(withheld)
        page.reload()
        expect(page.locator(".yours .words")).to_have_text([marker])
        expect(page.locator(".nms .reply")).to_have_count(1)
        assert len(lead.started) == len(reader.started) == 1 and ledger.used(trial) == 24
        assert _outgoing(folder) == 2 and not outside and not errors
        _screenshot(page, f"S20-practice-M4-{width}-route-restored")
        print("S20 practice only: M4", width, "elapsed seconds", round(time.monotonic() - began, 2),
              "one synthetic lead and one synthetic reader, no repeat lead")
        context.close()
    _assert_diagnostics_private(folder, capfd, marker, withheld, "INDIGO-27")
