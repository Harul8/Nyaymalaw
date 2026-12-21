"""T-30: a checked board and naturally answered question follow real conversation."""
from __future__ import annotations

import json

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, hand_in, in_order
from tests.test_s11_review import decision
from tests.test_s14_corrections import _engine, _practice, _upload
from tests.test_s2_invariants import _outgoing, _screenshot, _served
from tests.test_s3_invariants import _browser, _type
from tests.test_s35_intake import _exercise


def _with_projection(words, projection, *, form="short answer"):
    return json.dumps(json.loads(hand_in(words, form=form)) | {"projection": projection})


@pytest.mark.browser
def test_s14_t30_m10_checked_issue_versions_and_natural_answer(tmp_path):
    _, document = _practice()
    initial = ("I represent the applicant. The peer said collection on 3 March, but the original stamp appears to say "
               "1 March. Prepare a chronology. The forum is still unknown.")
    question = ("The original collection stamp says 1 March [D1.1], and you reported a different date [M1]. "
                "Which forum is confirmed? The applicable period remains open.")
    first = {
        "issues": [
            {"name": "Forum identification", "state": "current", "priority": 2, "standing": "Forum unknown [M1]."},
            {"name": "Collection date", "state": "current", "priority": 1,
             "standing": "Competing collection dates [D1.1, M1]."},
        ],
        "stage": "Preparing the filing chronology [M1].",
        "urgent": "Confirm the collection record [D1.1].",
        "next": "Establish forum and governing period [M1].",
        "missing": "The original register entry supporting the asserted later date [M1].",
    }
    unrelated = "For future correspondence, please use the initials only."
    answer = ("The confirmed forum is the District Training Court. We confirm that collection was on 1 March, "
              "as recorded in the original stamp. The 3 March assertion was an error.")
    latest = ("You have confirmed the forum and corrected the collection date to 1 March [D1.1, M5]. "
              "The applicable period and completeness of medical evidence still require review [D1.1].")
    revised = {
        "issues": [
            {"label": "X1", "state": "current", "priority": 1,
             "standing": "Forum confirmed; governing period still unverified [M5]."},
            {"label": "X2", "state": "removed", "priority": 3, "standing": "Date confirmed as 1 March [D1.1, M5]."},
            {"name": "Medical evidence", "state": "current", "priority": 2,
             "standing": "Completeness of medical evidence still requires review [D1.1]."},
        ],
        "resolutions": [{"question": "M2", "answer": "M5"}],
        "stage": "Chronology ready for period review [D1.1, M5].",
        "urgent": "Confirm the governing period [M5].",
        "next": "Examine the remaining medical support [D1.1].",
        "missing": "Governing period and complete medical proof [D1.1, M5].",
    }
    cleared = {"stage": "", "urgent": "", "next": "", "missing": ""}
    with _exercise(tmp_path, (document,)) as case:
        lead = Scripted(in_order(_with_projection(question, first, form="question"),
                                 hand_in("I will use initials in future correspondence. The forum question remains."),
                                 _with_projection(latest, revised),
                                 _with_projection("The advocate has withdrawn the provisional planning items for fresh consideration [M7].",
                                                  cleared)))
        reader = Scripted(in_order(decision("neutral"), decision("neutral"), decision("neutral"), decision("neutral")),
                          identity="stand-in-review")
        runner = Runner(case.store, _engine(case.store, lead, reader), wait=0)
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": 1280, "height": 1000})
            _upload(page, document, "Appeal chronology.pdf", initial, "D1.1")
            work = runner.next_work()
            assert work
            work.do()
            board = page.locator("#board")
            expect(board).to_contain_text("Questions awaiting an answer")
            expect(board).to_contain_text("Preparing the filing chronology")
            expect(board).to_contain_text("Confirm the collection record")
            expect(board).to_contain_text("Establish forum and governing period")
            expect(board).to_contain_text("original register entry")
            expect(board.get_by_role("listitem").filter(has_text="Collection date")).to_contain_text("Priority 1")
            expect(board.get_by_role("listitem").filter(has_text="Forum identification")).to_contain_text("Priority 2")
            # A dispute's sources are named as its reply names them, never by label, and open as the reply's do (FR-30).
            expect(board).not_to_contain_text("[D1.1")
            expect(board).not_to_contain_text("[M1]")
            dated = board.get_by_role("listitem").filter(has_text="Collection date").locator(".source").first
            expect(dated).to_have_text("your paper 1, page 1")
            dated.click()
            expect(page.locator("#reading-title")).to_contain_text("your paper 1, page 1")
            page.get_by_role("button", name="Close", exact=True).click()
            expect(dated).to_be_focused()
            board.scroll_into_view_if_needed()
            _screenshot(page, "S14-T30-current-issues")
            board.get_by_role("button", name="Collection date", exact=True).click()
            expect(page.locator("#entry-2")).to_be_focused()
            expect(page.locator("#entry-2")).to_contain_text("Which forum is confirmed?")
            before = page.locator("#entry-2 .reply").inner_text()

            _type(page, unrelated)
            expect(page.locator(".yours .words")).to_have_count(2)
            expect(board).to_contain_text("Earlier standing; later input needs review")
            work = runner.next_work()
            assert work
            work.do()
            expect(page.locator("#entry-4 .reply")).to_contain_text("forum question remains")
            expect(board).to_contain_text("Questions awaiting an answer")
            page.reload()
            expect(board).to_contain_text("Questions awaiting an answer")
            expect(board).to_contain_text("Earlier checked situation")
            with case.kept._database.reading() as db:
                assert db.execute("SELECT count(*) FROM checked_answer").fetchone()[0] == 0

            # A natural conversational reply, no answer-specific button or hidden API.
            _type(page, answer)
            expect(page.locator(".yours .words")).to_have_count(3)
            expect(board).to_contain_text("Questions awaiting an answer")
            page.reload()
            expect(board).to_contain_text("Questions awaiting an answer")
            work = runner.next_work()
            assert work
            work.do()
            expect(page.locator("#entry-6 .reply")).to_contain_text("corrected the collection date")
            expect(board).not_to_contain_text("Questions awaiting an answer")
            expect(board).not_to_contain_text("Earlier standing")
            expect(board).to_contain_text("Chronology ready for period review")
            expect(board).to_contain_text("Confirm the governing period")
            expect(board).to_contain_text("remaining medical support")
            expect(board).to_contain_text("complete medical proof")
            expect(board.get_by_role("listitem").filter(has_text="Forum identification")).to_contain_text("Priority 1")
            expect(board.get_by_role("listitem").filter(has_text="Medical evidence")).to_contain_text("Priority 2")
            expect(board.get_by_role("listitem").filter(has_text="Collection date")).to_contain_text("Closed")
            expect(page.locator("#entry-2 .reply")).to_have_text(before)
            board.scroll_into_view_if_needed()
            _screenshot(page, "S14-T30-revised-issues")
            board.get_by_role("button", name="Medical evidence", exact=True).click()
            expect(page.locator("#entry-6")).to_be_focused()
            source = page.locator("#entry-6 .source").last
            source.click()
            expect(page.locator("#reading-title")).to_contain_text("your paper 1, page 1")
            expect(page.locator("#reading-original img")).to_be_visible()
            _screenshot(page, "S14-T30-supporting-original")
            page.get_by_role("button", name="Close", exact=True).click()
            expect(source).to_be_focused()
            assert case.store.list(account=case.account)["matters"][0]["question_waiting"] is False
            with case.kept._database.reading() as db:
                assert [tuple(row) for row in db.execute("SELECT number,answers FROM entry WHERE number=5")] == [(5, None)]
                assert [tuple(row) for row in db.execute("SELECT question,answer,reply FROM checked_answer")] == [(2, 5, 6)]
                assert [tuple(row) for row in db.execute("SELECT number,version,state,priority,reply FROM dispute ORDER BY number,version")] == [
                    (1, 1, "proposed", None, None), (1, 2, "current", 2, 2), (1, 3, "current", 1, 6),
                    (2, 1, "proposed", None, None), (2, 2, "current", 1, 2), (2, 3, "removed", 3, 6),
                    (3, 1, "proposed", None, None), (3, 2, "current", 2, 6)]
            page.reload()
            expect(board).not_to_contain_text("Questions awaiting an answer")
            expect(board).to_contain_text("Date confirmed as 1 March")
            expect(page.locator("#entry-2 .reply")).to_have_text(before)

            _type(page, "Please clear the provisional stage, urgent work, next steps and missing information pending fresh instructions.")
            expect(page.locator(".yours .words")).to_have_count(4)
            work = runner.next_work()
            assert work
            work.do()
            expect(page.locator("#entry-8 .reply")).to_contain_text("withdrawn the provisional planning items")
            expect(board.locator(".board-situation")).to_have_count(0)
            expect(board).not_to_contain_text("complete medical proof")
            expect(board).not_to_contain_text("Confirm the governing period")
            page.reload()
            expect(page.locator("#entry-8 .reply")).to_contain_text("withdrawn the provisional planning items")
            expect(board.locator(".board-situation")).to_have_count(0)
            matter = case.store.list(account=case.account)["matters"][0]["matter"]
            assert case.store.conversation(account=case.account, matter=matter)["situation"] == {
                "reply": 8, "earlier": False, **cleared}
            board.scroll_into_view_if_needed()
            _screenshot(page, "S14-T30-cleared-situation")

            _type(page, "The clerk has now located a possibly different register entry; please review before reliance.")
            expect(page.locator(".yours .words")).to_have_count(5)
            expect(board.locator(".board-situation")).to_have_count(0)
            expect(board).to_contain_text("Earlier standing; later input needs review")
            board.scroll_into_view_if_needed()
            _screenshot(page, "S14-T30-newer-input-needs-review")
            assert _outgoing(case.folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
            context.close()
