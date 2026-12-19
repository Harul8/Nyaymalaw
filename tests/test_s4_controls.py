"""S4: real gestures, original control identity and stale-worker fencing."""
import json

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.checks import Checks
from nm.engine import Engine
from nm.engine.instructions import LEAD
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from tests.test_s3_invariants import _browser, _type
from tests.test_s2_invariants import disk, _served, _rows, _screenshot, _outgoing
from tests.engine.test_lead import Turn, hand_in


def _command(store, account, matter, action):
    status = store.open(account=account, matter=matter)
    return dict(account=account, matter=matter, turn=status["turn_id"], expected_change=status["turn_change"],
                expected_revision=status["revision"], action=action, request=identifiers.new("request"))


def test_late_worker_cost_is_recorded_once_without_overwriting_new_checkpoint():
    turn = Turn(hand_in)
    owner = dict(account=turn.account, turn=turn.turn)
    step = identifiers.step_name(turn.turn, "lead", 1)
    old = turn.hold
    turn.store.save_step(**owner, step=step, hold=old, state="started", request=identifiers.new("request"))
    stopped = _command(turn.store, turn.account, turn.matter, "stop")
    result = turn.store.control(**stopped)
    assert turn.store.control(**stopped) == result
    continued = _command(turn.store, turn.account, turn.matter, "continue")
    turn.store.control(**continued)
    turn.claim()
    turn.store.save_step(**owner, step=step, hold=turn.hold, state="started", request=identifiers.new("request"))
    current = dict(owner, step=step, hold=turn.hold, state="done", produced="New verified checkpoint", cost=120, request=identifiers.new("request"))
    turn.store.save_step(**current)
    late = dict(owner, step=step, hold=old, state="done", produced="Obsolete checkpoint", cost=40, request=identifiers.new("request"))
    assert turn.store.save_step(**late) == turn.store.save_step(**late) == {"saved": "stale"}
    assert turn.store.find_step(**owner, step=step)["produced"] == "New verified checkpoint"
    assert turn.store.renew(**owner, hold=turn.hold, seconds=120)["cost"] == 160
    with pytest.raises(Failure):
        turn.store.save_step(**dict(late, produced="Different late result"))
    turn.store.control(**_command(turn.store, turn.account, turn.matter, "stop"))
    with pytest.raises(Failure):
        turn.store.control(**dict(continued, request=identifiers.new("request")))
    assert turn.store.control(**continued)["state"] == "waiting"  # original receipt only
    assert turn.page()["turn"] == "stopped"
    turn.store.control(**_command(turn.store, turn.account, turn.matter, "continue"))
    turn.claim()
    assert turn.store.save_step(**current) == {"saved": "saved"}
    assert turn.store.renew(**owner, hold=turn.hold, seconds=120)["cost"] == 160


def test_legacy_reset_cost_recovered_at_claim(disk):
    _, _, _, kept, store, _ = disk
    who = identifiers.new("user")
    saved = store.send(account=who, matter="new", words="Invented prior paid work", expected_revision=0, request=identifiers.new("request"))
    owner = dict(account=who, turn=saved["turn"])
    old = store.claim(**owner, worker=identifiers.new("job"), seconds=120)["hold"]
    step = identifiers.step_name(saved["turn"], "lead", 1)
    store.save_step(**owner, step=step, hold=old, request=identifiers.new("request"), state="started")
    store.save_step(**owner, step=step, hold=old, request=identifiers.new("request"), state="done",
                    produced="Saved result", model="stand-in", tokens_in=1, cost=1_000_000)
    store.stop(account=who, matter=saved["matter"], request=identifiers.new("request"))
    store.continue_(account=who, matter=saved["matter"], request=identifiers.new("request"))
    with kept._database.writing() as db:
        db.execute("UPDATE turn SET cost=0,calls=0 WHERE id=?", (saved["turn"],))
    hold = store.claim(**owner, worker=identifiers.new("job"), seconds=120)["hold"]
    assert store.renew(**owner, hold=hold, seconds=120)["cost"] == 1_000_000
    assert store.renew(**owner, hold=hold, seconds=120)["calls"] == 1
    assert GoOn(store).may_i_go_on(**owner, hold=hold, step=identifiers.step_name(saved["turn"], "lead", 2))["answer"] == "paused"


def test_changed_setting_keeps_prior_words_without_opaque_work_or_old_release():
    from standins.gateway import in_order

    turn = Turn(in_order(hand_in("The new setting has reconsidered the prior answer.")))
    owner = dict(account=turn.account, turn=turn.turn)
    step = identifiers.step_name(turn.turn, "lead", 1)
    turn.store.read_inbox(**owner, hold=turn.hold, step=step)
    turn.store.save_step(**owner, step=step, hold=turn.hold, request=identifiers.new("request"), state="started")
    original = "The prior answer needs rechecking."
    turn.store.save_step(**owner, step=step, hold=turn.hold, request=identifiers.new("request"), state="done",
                         produced=json.dumps({"output": hand_in(original), "asks": []}), working="provider-only-opaque",
                         instructions="a" * 64, model="stand-in", tokens_in=1, cost=25)
    turn.crashed()
    current = Engine(turn.store, turn.model, turn.library, Checks(turn.store), turn.go_on, lead_setting=LEAD)
    assert current.run_turn(**owner, matter=turn.matter, hold=turn.hold)["saved"] == "yes"
    assert turn.reply() == "The new setting has reconsidered the prior answer."
    call, = turn.model.given
    assert call["step"] == identifiers.step_name(turn.turn, "lead", 2)
    assert original in "\n".join(call["material"]) and call["rounds"] == []
    assert "provider-only-opaque" not in json.dumps(call)


@pytest.mark.browser
@pytest.mark.parametrize("matter_text", ["AMBER-41: Check the notice and its reply time.", "CORAL-82: Calculate the disputed claim."])
def test_s4_stop_reconnect_continue_and_stale_control(disk, matter_text):
    folder, _, accounts, kept, store, _ = disk
    with _served(accounts, kept, store) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context, page, asked, errors = _browser(browser, address)
        _type(page, matter_text)
        expect(page.locator(".yours .words")).to_have_text([matter_text])
        expect(page.get_by_role("button", name="Stop", exact=True)).to_be_enabled()
        first = store.waiting()["turns"][0]
        who, turn = first["account"], first["turn"]
        hold = store.claim(account=who, turn=turn, worker=identifiers.new("job"), seconds=120)["hold"]
        expect(page.locator("#progress")).to_have_attribute("data-state", "running")
        if matter_text.startswith("CORAL"):
            # A separate synthetic worker ended without completing; the existing
            # runner's expired-lease recovery returns it to its original position.
            store.set(account=who, turn=turn, hold=hold, state="waiting")
            expect(page.locator("#progress")).to_have_attribute("data-state", "waiting")
        attempts = []
        def lose_ack(route):
            attempts.append(route.request.post_data_json)
            if len(attempts) == 1:
                assert route.fetch().ok
                route.abort("failed")
            else:
                route.continue_()
        page.route("**/api/control", lose_ack)
        page.get_by_role("button", name="Stop", exact=True).click()
        expect(page.locator("#progress")).to_have_attribute("data-state", "stopped")
        expect(page.get_by_role("button", name="Continue", exact=True)).to_be_enabled(timeout=15000)
        assert len(attempts) == 2 and attempts[0] == attempts[1]
        _screenshot(page, "S4-" + matter_text[:5] + "-stopped")
        page.unroute("**/api/control", lose_ack)
        page.reload()
        expect(page.get_by_role("button", name="Continue", exact=True)).to_be_enabled()
        controls = []
        page.on("request", lambda request: controls.append(request.post_data_json) if request.url.endswith("/api/control") else None)
        page.get_by_role("button", name="Continue", exact=True).click()
        expect(page.locator("#progress")).to_have_attribute("data-state", "waiting")
        expect(page.get_by_role("button", name="Stop", exact=True)).to_be_enabled()
        continued = controls[0]
        page.get_by_role("button", name="Stop", exact=True).click()
        expect(page.get_by_role("button", name="Continue", exact=True)).to_be_enabled()
        def stale(route):
            current = route.request.post_data_json
            route.continue_(post_data=json.dumps({**continued, "view": current["view"], "request": current["request"]}))
        page.route("**/api/control", stale)
        page.get_by_role("button", name="Continue", exact=True).click()
        expect(page.locator("#send-told")).to_contain_text("turn has changed")
        expect(page.locator("#progress")).to_have_attribute("data-state", "stopped")
        _screenshot(page, "S4-" + matter_text[:5] + "-stale-held")
        page.unroute("**/api/control", stale)
        page.get_by_role("button", name="Continue", exact=True).click()
        expect(page.locator("#progress")).to_have_attribute("data-state", "waiting")
        _screenshot(page, "S4-" + matter_text[:5] + "-resumed")
        assert _rows(folder, "matters.db", "SELECT count(*) FROM entry") == [(1,)]
        assert _outgoing(folder) == 0 and not errors and all(url.startswith(address + "/") for url in asked)
        context.close()
