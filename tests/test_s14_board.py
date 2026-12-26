"""T-30: a checked board and naturally answered question follow real conversation."""
from __future__ import annotations

import json
import re

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from tests.test_s11_review import OPEN, SEARCH, decision
from tests.test_s14_corrections import _engine, _practice, _upload, _window
from tests.test_s2_invariants import _outgoing, _screenshot, _served
from tests.test_s3_invariants import _browser, _type
from tests.recent_work import close_board, open_board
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
            {"name": "Forum identification", "state": "current", "priority": 2, "standing": "Forum unknown [M1].", "last_days": []},
            {"name": "Collection date", "state": "current", "priority": 1,
             "standing": "Competing collection dates [D1.1, M1].", "last_days": []},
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
             "standing": "Forum confirmed; governing period still unverified [M5].", "last_days": []},
            {"label": "X2", "state": "removed", "priority": 3, "standing": "Date confirmed as 1 March [D1.1, M5].", "last_days": []},
            {"name": "Medical evidence", "state": "current", "priority": 2,
             "standing": "Completeness of medical evidence still requires review [D1.1].", "last_days": []},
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
                                 # CR-40: asked once where this comes from, the lead hands it in again as it is.
                                 *[hand_in("I will use initials in future correspondence. The forum question remains.")] * 2,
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


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 900), (390, 844)])
def test_s14_dr018_last_days_that_hold_show_with_their_working(tmp_path, width, height):
    """DR-018 (revised 21 December 2026): the board shows each last day that still holds, nearest first, with what it is for, how code
    counted it, and where its date and period are written; when a later reply says none holds, it leaves the board, and the earlier
    reply that gave it is unchanged."""
    m1, _ = _practice()
    initial = ("I act for the receiving desk. When was the contractual reply due? The courier sheet records 5 April 2026. "
               "The contract asks for a reply within ten days of receipt.")
    named = {"issues": [{"name": "Reply period", "state": "current", "priority": 1, "standing": "The courier records 5 April [D1.2].",
                         "last_days": [{"day": "2026-04-15", "start": {"text": "5 April 2026", "source": "M1", "date": "2026-04-05"},
                                        "period": {"text": "ten days", "source": "M1", "number": 10, "unit": "day"}, "purpose": "Send the contractual reply"}]}],
             "last_days": []}
    none_holds = {"issues": [{"label": "X1", "state": "current", "priority": 1,
                              "standing": "Receipt is disputed between the courier [D1.2] and your register [M3].", "last_days": []}]}
    with _exercise(tmp_path, (m1,)) as case:
        lead = Scripted(in_order(_with_projection("The courier records 5 April [D1.2], and you say the reply is due within ten days of "
                                                  "receipt [M1], so it was due by 15 April.", named),
                                 _with_projection("Your register says 7 April [M3], against the courier's 5 April [D1.2]. No last day can be "
                                                  "relied on until the register is supplied.", none_holds)))
        reader = Scripted(in_order(SEARCH, OPEN, decision("full"), decision("neutral")), identity="stand-in-review")
        runner = Runner(case.store, _engine(case.store, lead, reader), wait=0)
        with _served(case.accounts, case.kept, case.store, paper_evaluator=lambda u: u == case.account) as address, \
                sync_playwright() as play, play.chromium.launch() as browser:
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            _upload(page, m1, "AMBER-41.pdf", initial, "D1.2")
            work = runner.next_work()
            assert work
            work.do()
            expect(page.locator(".nms .reply")).to_have_count(1)
            board = page.locator("#board")
            expect(board).to_be_visible()
            if width < 640:
                expect(page.locator("body")).to_have_class(re.compile(r"\bboard-folded\b"))
            open_board(page)
            days = board.locator(".board-last-days")
            expect(days.locator("li")).to_have_count(1)
            expect(days).to_contain_text("15 April 2026 · Send the contractual reply")
            expect(days).to_contain_text("Reply period")
            expect(days).to_contain_text("Passed")
            assert not re.search(r"\[[MPJCDX]\d", board.inner_text()), "no label is shown on the board"
            expect(days).to_contain_text("Ten days counted from 5 April 2026, that day itself left out (5 April 2026 + 10 days)")
            period = days.get_by_role("button", name="Where the period is written")
            period.click()
            expect(page.locator("#reading")).to_contain_text("within ten days of receipt")
            _screenshot(page, f"S14-DR018-working-{width}")
            page.locator("#reading").get_by_role("button", name="Close").click()
            close_board(page)
            _type(page, "Our register says 7 April 2026 (2026-04-07). I will supply it.")
            expect(page.locator(".yours .words")).to_have_count(2)
            work = runner.next_work()
            assert work
            work.do()
            expect(page.locator(".nms .reply")).to_have_count(2)
            expect(board.locator(".board-last-days")).to_have_count(0)
            expect(page.locator(".nms .reply").first).to_contain_text("15 April")
            open_board(page)
            expect(board.locator(".board-disputes")).to_contain_text("Receipt is disputed")
            assert _outgoing(case.folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
            context.close()


def test_an_issue_standing_that_names_labels_without_brackets_is_left_to_the_reader():
    """Live run of 22 December 2026: an issue's standing named its papers in prose ("are in D1.2") and was refused three times as
    citing nothing. The refusal was then made to say how to cite. CR-06 (C4, the owner, 23 December 2026) governs now: this is no fault that code
    can be certain of, so the lead is not sent back for it, and the independent reader is told."""
    from tests.engine.test_lead import Turn
    from tests.test_s21_drafts import reviewed, run
    words = "The delay is not force majeure [M1]."
    issue = {"name": "Refund", "state": "current", "priority": 1, "standing": "The possession terms are in M1.", "last_days": []}
    bare = _with_projection(words, {"issues": [issue]}, form="full advice")
    cited = _with_projection(words, {"issues": [issue | {"standing": "The possession terms are in [M1]."}]}, form="full advice")
    for handed_in, doubted in ((bare, True), (cited, False)):
        turn, reader = Turn(in_order(handed_in), words="The builder says the delay was force majeure. Advise."), reviewed(decision("full"))
        assert run(turn, reader)["entry"] == "M2" and len(turn.model.given) == 1
        assert ("cites no paper, message or law in square brackets" in json.dumps(reader.given[0]["material"], ensure_ascii=False)) == doubted


def _issue_again(**given):
    """Two messages: the first reply puts an issue on the board, and the second takes it up again with what is given. What the lead and the reader were
    given at the second, and the board after it."""
    from tests.engine.test_lead import Turn
    from tests.test_s21_drafts import next_turn, reviewed, run
    issue = {"name": "Refund of the deposit", "state": "current", "priority": 1, "standing": "The landlord keeps it [M1].", "last_days": []}
    later = {**{key: value for key, value in issue.items() if key != "name"}, "standing": "He has offered half [M3].", **given}
    turn = Turn(in_order(_with_projection("He has to return it [M1].", {"issues": [issue]}),
                         *[_with_projection("Half is not enough [M3].", {"issues": [later]})] * 2, hand_in("Half is not enough [M3].", form="short answer")),
                words="My landlord keeps the deposit.")
    reader = reviewed(*[decision("neutral")] * 5)
    assert run(turn, reader)["entry"] == "M2"
    next_turn(turn, "He now offers half of it.")
    assert run(turn, reader)["entry"] == "M4"
    return turn, reader, [one for one in turn.store.disputes(account=turn.account, matter=turn.matter)["disputes"] if one["state"] != "proposed"]


@pytest.mark.parametrize("given", [{"label": "X1", "name": "Refund of the deposit"}, {"label": "X1", "name": "The deposit"}, {"label": "X1"}, {"label": "X1", "name": None}])
def test_an_issue_given_by_its_label_keeps_the_name_on_the_board(given):
    """R3a and R3c. Real run of 26 December 2026: an issue handed in with its label and its name was refused. Handed in with the label alone, it had the
    independent reader ask for the name back, and in the end the whole board was left out of a reply."""
    turn, reader, board = _issue_again(**given)
    assert len(turn.model.given) == 2
    assert [(one["label"], one["name"], one["standing"]) for one in board] == [("X1", "Refund of the deposit", "He has offered half [M3].")]
    shown = next(one for one in reader.given[-1]["material"] if one.startswith("Proposed checked matter board"))
    assert '"label": "X1"' in shown and '"name": "Refund of the deposit"' in shown and "The deposit" not in shown


@pytest.mark.parametrize("given, why", [({}, "a name where it is new"), ({"label": "X7"}, "names an issue already on the board")])
def test_an_issue_with_neither_or_with_a_label_that_the_board_does_not_have_is_told_to_the_lead(given, why):
    """R3b."""
    turn, _, board = _issue_again(**given)
    assert len(turn.model.given) > 2 and why in json.dumps(turn.model.given[2], ensure_ascii=False)
    assert [(one["label"], one["name"], one["standing"]) for one in board] == [("X1", "Refund of the deposit", "The landlord keeps it [M1].")]


def test_an_issue_with_a_name_and_a_label_that_the_board_does_not_have_is_a_new_one_under_that_name():
    """R3b as it was joined with step 2: NM gives the labels, so such a label was only guessed ahead (real run of 25 December 2026)."""
    turn, _, board = _issue_again(label="X7", name="Another")
    assert len(turn.model.given) == 2
    assert [(one["label"], one["name"]) for one in board] == [("X1", "Refund of the deposit"), ("X2", "Another")]


def test_a_comparison_with_no_earlier_reply_changes_nothing_and_one_with_a_wrong_name_is_told_to_the_lead():
    """Live run of 22 December 2026: the lead compared its answer with an earlier reply of NM's when none had been saved, and code's
    refusal ended the turn. It was then told to the lead, which handed in again without it. With CR-06 that round is spared: where NM has not
    replied yet, there is nothing that such a point could change. Where it has, a wrong name for that reply is still told to the lead."""
    from tests.engine.test_lead import Turn
    from tests.test_s21_drafts import next_turn, reviewed, run
    words = "The delay is not force majeure [M1]."
    point = {"entry": "M1", "topic": None, "state": "unchanged", "reason": "Still holds.", "action": "", "priority": 1}
    again = "The strike had ended by then [M3]."
    turn = Turn(in_order(_with_projection(words, {"comparison": [point]}, form="full advice"),
                         *(_with_projection(again, {"comparison": [point | {"entry": entry, "state": "changed"}]}, form="full advice") for entry in ("M1", "M2"))),
                words="The builder says the delay was force majeure. Advise.")
    reader = reviewed(decision("full"), decision("full"), decision("full"))
    assert run(turn, reader)["entry"] == "M2" and len(turn.model.given) == 1
    assert "comparison" not in json.dumps(reader.given[0]["material"][-1], ensure_ascii=False)
    next_turn(turn, "The strike ended a month before the delay began.")
    assert run(turn, reader)["entry"] == "M4" and len(turn.model.given) == 3
    assert "In comparison, each point names an earlier saved reply of NM's" in json.dumps(turn.model.given[-1], ensure_ascii=False)
