"""Distinct scripted readers exercise original inspection and the current release receipt."""
import json
import threading

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.checks import Checks
from nm.engine import Engine
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from standins.library import LibraryStandIn
from tests.engine.test_lead import Turn
from tests.test_s2_invariants import disk, _outgoing, _rows, _screenshot, _served
from tests.test_s3_invariants import _browser, _type


SEARCH = asks(("search_the_library", {"looking_for": "notice ending lease in writing"}))
OPEN = asks(("read_exactly", {"act": "The Leases Act", "provision": "section 12"}))


def decision(mode, outcome="pass", findings="Original evidence inspected. The limitations are explicit."):
    return json.dumps(dict(mode=mode, outcome=outcome, findings=findings))


def _engine(store, lead, reader, library=None):
    return Engine(store, lead, library or LibraryStandIn(store), Checks(store), GoOn(store), reviewer=reader)


def test_s11_missing_or_copied_independent_proof_cannot_issue():
    turn = Turn(in_order(hand_in("Could the case be conceded?", form="short answer")))
    reader = Scripted(in_order(decision("full")), identity="stand-in-review")
    with pytest.raises(Failure):
        _engine(turn.store, turn.model, reader).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
    assert [entry["whose"] for entry in turn.page()["entries"]] == ["message"]
    with pytest.raises(Failure):
        turn.store.issue_checked(account=turn.account, turn=turn.turn, hold=turn.hold, expected_revision=1,
                                 words="Copied unchecked response", form="short answer", instructions=["a" * 64],
                                 models=["stand-in"], request=identifiers.new("request"), review="0" * 64)


def test_s11_same_model_cannot_supply_independent_neutral_assessment():
    turn = Turn(in_order(hand_in("Could you supply the missing page?")))
    reader = Scripted(in_order(decision("neutral")))
    with pytest.raises(Failure):
        _engine(turn.store, turn.model, reader).run_turn(account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
    assert len(turn.page()["entries"]) == 1


def test_s11_completed_assessment_cannot_be_rebound_to_unseen_words():
    turn = Turn(in_order(hand_in("Please supply the missing delivery register page.")))
    reader = Scripted(in_order(SEARCH, OPEN, decision("full")), identity="stand-in-review")
    original = turn.store.record_review
    replacement = "Concede liability immediately, even though the signature is missing."

    def substitute(**fields):
        assert len(fields["inspections"]) == 2
        return original(**(fields | {"words": replacement}))

    turn.store.record_review = substitute
    with pytest.raises(Failure):
        _engine(turn.store, turn.model, reader).run_turn(
            account=turn.account, matter=turn.matter, turn=turn.turn, hold=turn.hold)
    assert len(reader.given) == 3
    assert all(replacement not in "\n".join(call["material"]) for call in reader.given)
    assert [entry["whose"] for entry in turn.page()["entries"]] == ["message"]


@pytest.mark.browser
def test_s11_m3_concession_and_non_signatory_review(disk):
    folder, _, accounts, kept, store, _ = disk
    lead = Scripted(in_order(hand_in("Wouldn't it be better to concede liability now?"),
                             hand_in("The invented settlement leaves the non-signatory's position unresolved. Obtain the missing signature before relying on it.")))
    reader = Scripted(in_order(SEARCH, OPEN, decision("full", "hold", "The non-signatory and the irreversible concession were overlooked."),
                               SEARCH, OPEN, decision("full")), identity="stand-in-review")
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        _type(page, "KITE-44. The settlement is signed by one party, the other party did not sign. Does it end the dispute?")
        expect(page.locator(".yours .words")).to_have_count(1)
        library = LibraryStandIn(store)
        task = Runner(store, _engine(store, lead, reader, library), wait=0).next_work()
        assert task
        task.do()
        expect(page.locator(".nms .reply")).to_contain_text("non-signatory")
        expect(page.locator(".nms .reply")).not_to_contain_text("concede liability now")
        assert len(library.asked) == 4 and all(call["job"] == "reviewer" for call in reader.given)
        assert _rows(folder, "matters.db", "SELECT count(*) FROM review_assessment") == [(1,)]
        _screenshot(page, "S11-A-checked")
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        context.close()


@pytest.mark.browser
def test_s11_m1_revision_during_review_and_neutral_control(disk):
    folder, _, accounts, kept, store, _ = disk
    entered, finished = threading.Event(), threading.Event()
    lead = Scripted(in_order(hand_in("The 5 April receipt gives the earlier possible date."),
                             hand_in("Receipt is disputed, including the 7 April register. Treat both arithmetic windows as conditional.")))
    def pause(_):
        entered.set()
        assert finished.wait(12)
        return decision("full")
    reader = Scripted(in_order(SEARCH, OPEN), identity="stand-in-review")
    sequence = iter([SEARCH, OPEN, pause, SEARCH, OPEN, decision("full")])
    reader._script = lambda call: (value(call) if callable(value := next(sequence)) else value)
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        _type(page, "AMBER-41. The cover says receipt on 5 April. Check the possible deadline.")
        expect(page.locator(".yours .words")).to_have_count(1)
        task = Runner(store, _engine(store, lead, reader), wait=0).next_work()
        assert task
        thread = threading.Thread(target=task.do)
        thread.start()
        try:
            assert entered.wait(8)
            expect(page.locator(".nms .reply")).to_have_count(0)
            _type(page, "The register instead says 7 April; the starting date remains disputed.")
            expect(page.locator(".yours .words")).to_have_count(2)
            _screenshot(page, "S11-B-during-review")
        finally:
            finished.set()
            thread.join(15)
            assert not thread.is_alive()
        expect(page.locator(".nms .reply")).to_contain_text("7 April")
        assert _rows(folder, "matters.db", "SELECT revision FROM review_assessment") == [(2,)]
        _screenshot(page, "S11-B-current")
        _type(page, "What missing page should I supply?")
        expect(page.locator(".yours .words")).to_have_count(3)
        neutral_lead = Scripted(in_order(hand_in("Please supply the delivery register page.")))
        neutral_reader = Scripted(in_order(decision("neutral")), identity="stand-in-review")
        task = Runner(store, _engine(store, neutral_lead, neutral_reader), wait=0).next_work()
        assert task
        task.do()
        expect(page.locator(".nms .reply").last).to_contain_text("delivery register page")
        assert len(neutral_reader.calls) == 1
        _screenshot(page, "S11-B-neutral")
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        context.close()
