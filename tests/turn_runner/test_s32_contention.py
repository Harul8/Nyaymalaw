"""F-REH1 (S32): a turn whose store write ran out of tries on contention waits again; every other stop still pauses.

Expected results are pinned in the Phase 6 evidence (F-REH1-fix-expected.md, FX-3 to FX-7, FX-11, FX-12), before this code.
Each new behaviour has a deliberately wrong variant beside it that the same check must catch.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event
from types import SimpleNamespace

import psycopg
import pytest

from nm import matter_store
from nm.checks import Checks
from nm.engine import Engine
from nm.engine.instructions import LEAD, REVIEWER
from nm.gateway import approved
from nm.matter_store import shared as store_shared
from nm.matter_store.shape import NAME, SHAPE
from nm.shared import clock, database, identifiers, postgres
from nm.shared.failures import Failure
from nm.shared.locking import Key, issue_exclusion
from nm.turn_runner import GoOn
from nm.turn_runner import runner as runner_module
from nm.turn_runner.runner import RETURNS_FOR_ONE_TURN, Runner
from nm.worker import maintain
from standins import matter_store as standin_store
from standins.gateway import Scripted, hand_in
from standins.library import LibraryStandIn
from tests.front_door.test_s26_independent import case, _balance, _new, _request  # noqa: F401
from tests.front_door.test_s43_model_exclusion import _guard
from tests.gateway.conftest import answered, authorities, outside  # noqa: F401
from tests.test_s11_review import OPEN, SEARCH, _engine, decision
from tests.turn_runner.test_runner import EngineStandIn, write

CONTENTION = Failure("store.busy", kind="Contention")


@pytest.fixture(params=["postgres", "sqlite"])
def kept(request, tmp_path):
    if request.param == "postgres":
        one = standin_store.make()
    else:
        key = Key.new()
        database.create(tmp_path / NAME, SHAPE, key)
        one = matter_store.open_store(tmp_path, key)
    with closing(one):
        yield one


@pytest.fixture
def store(kept):
    return matter_store.asked_by_card(kept)


def _row(kept, turn):
    with kept._database.reading() as db:
        return dict(zip(("state", "code", "in_line", "hold", "calls", "cost", "total_cost"),
                        db.execute("SELECT state, code, in_line, hold, calls, cost, total_cost FROM turn WHERE id = ?", (turn,)).fetchone()))


def _failing_first(turn_id, error, times=1):
    left = {"n": times}

    def script(turn):
        if turn["turn"] == turn_id and left["n"]:
            left["n"] -= 1
            raise error
    return script


# ---------------------------------------------------------------------------------------------------------- FX-4 and D2 ---

@pytest.mark.parametrize("variant", ["fixed", "wrong: plain wait without the account's place"])
def test_fx4_contention_returns_the_turn_to_its_place_and_its_account_goes_first(kept, store, variant, monkeypatch):
    first, second, third = (identifiers.new("user") for _ in range(3))
    sent = write(store, first)
    others = [write(store, second)["turn"], write(store, third)["turn"]]
    engine = EngineStandIn(_failing_first(sent["turn"], CONTENTION))
    runner = Runner(store, engine, wait=0)
    if variant != "fixed":
        monkeypatch.setattr(store, "give_back", lambda **about: store.set(**about, state="waiting"))
    work = runner.next_work()
    before = _row(kept, sent["turn"])
    work.do()
    after = _row(kept, sent["turn"])
    page = store.open(account=first, matter=sent["matter"])
    assert (after["state"], after["code"], page["turn"]) == ("waiting", None, "waiting"), "waiting and shown so, not paused"
    assert (after["in_line"], after["calls"], after["cost"], after["total_cost"]) == (
        before["in_line"], before["calls"], before["cost"], before["total_cost"]), "same place in line; limits carried"
    assert runner.returned[sent["turn"]] == 1
    again = runner.next_work()
    claimed = store.running()["turns"]
    restored = len(claimed) == 1 and claimed[0]["turn"] == sent["turn"]
    if variant == "fixed":
        assert restored, "its account goes first in the next pass (owner decision D2)"
        assert claimed[0]["hold"] == before["hold"] + 1, "the next claim increments the fence"
        again.do()
        assert engine.ran.count(sent["turn"]) == 2 and _row(kept, sent["turn"])["state"] == "running", "taken up again, not paused"
    else:
        assert not restored and claimed[0]["turn"] == others[0], "the check catches a return that leaves the advanced cursor"


# ------------------------------------------------------------------------------------------------------------ FX-5 bound ---

@pytest.mark.parametrize("variant", ["fixed", "wrong: unbounded", "wrong: no returns left after Continue"])
def test_fx5_a_turn_that_keeps_meeting_contention_pauses_after_the_bound_and_continue_works(kept, store, variant, monkeypatch, capfd):
    if variant == "wrong: unbounded":
        monkeypatch.setattr(runner_module, "RETURNS_FOR_ONE_TURN", 10 ** 6)
    account = identifiers.new("user")
    sent = write(store, account)
    always = {"busy": True}

    def script(turn):
        if always["busy"]:
            raise CONTENTION
    engine = EngineStandIn(script)
    runner = Runner(store, engine, wait=0)
    for _ in range(RETURNS_FOR_ONE_TURN + 1):
        runner.next_work().do()
    state = _row(kept, sent["turn"])
    if variant == "wrong: unbounded":
        assert state["state"] == "waiting", "the check catches an unbounded return: still not paused after N+1 claims"
        return
    assert (state["state"], state["code"]) == ("paused", "store.busy")
    assert engine.ran.count(sent["turn"]) == RETURNS_FOR_ONE_TURN + 1, "N returns, then the pause"
    assert "FAILED store.busy (ContentionLimit" in capfd.readouterr().err, "the limit is told apart in the records"
    page = store.open(account=account, matter=sent["matter"])
    assert (page["turn"], page["code"]) == ("paused", "store.busy")
    store.continue_(account=account, matter=sent["matter"], request=identifiers.new("request"))
    if variant != "fixed":
        runner.returned[sent["turn"]] = RETURNS_FOR_ONE_TURN  # as before review finding R1: the count outlived the pause
    # Review finding R1: the advocate's Continue gives the turn its returns again in this worker, so one more clash goes back
    # in line instead of pausing at once.
    runner.next_work().do()
    after_continue = _row(kept, sent["turn"])["state"]
    if variant != "fixed":
        assert after_continue == "paused", "the check catches a turn with no returns left after Continue"
        return
    assert after_continue == "waiting" and runner.returned[sent["turn"]] == 1
    always["busy"] = False
    runner.next_work().do()
    assert engine.ran.count(sent["turn"]) == RETURNS_FOR_ONE_TURN + 3 and _row(kept, sent["turn"])["state"] == "running"


# ------------------------------------------------------------------------------------------------- FX-6 permitted control ---

@pytest.mark.parametrize("error", [
    Failure("store.busy"), Failure("store.busy", kind="PositionChanged"), Failure("store.busy", kind="WorkPositionPending"),
    Failure("store.busy", kind="AnswerNotSaved"), Failure("store.busy", kind="ContentionLimit"), Failure("store.write_failed"),
    Failure("store.key_missing"), Failure("store.file_damaged")], ids=lambda error: f"{error.code}-{error.kind}")
@pytest.mark.parametrize("where", ["before_work", "run_turn"])
def test_fx6_every_other_stop_still_pauses_at_once_with_its_own_code(kept, store, error, where):
    account = identifiers.new("user")
    sent = write(store, account)

    def fail(*_):
        raise error
    if where == "before_work":
        runner = Runner(store, EngineStandIn(), wait=0, before_work=fail)
    else:
        runner = Runner(store, EngineStandIn(fail), wait=0)
    runner.next_work().do()
    state = _row(kept, sent["turn"])
    assert (state["state"], state["code"]) == ("paused", error.code) and not runner.returned


# ---------------------------------------------------------------------------------------------------------- FX-7 fencing ---

@pytest.mark.parametrize("variant", ["fixed", "wrong: a refused return is counted"])
def test_fx7_a_stopped_turn_is_not_revived_and_a_return_before_stop_can_still_be_stopped(kept, store, variant, monkeypatch, capfd):
    account = identifiers.new("user")
    sent = write(store, account)
    if variant != "fixed":
        def counted_anyway(self, about):  # the candidate before review finding R2
            self.returned[about["turn"]] += 1
            self._store.give_back(**about)
            return True
        monkeypatch.setattr(Runner, "_give_back", counted_anyway)

    def stop_then_clash(turn):
        store.stop(account=account, matter=sent["matter"], request=identifiers.new("request"))
        raise CONTENTION
    stopped = Runner(store, EngineStandIn(stop_then_clash), wait=0)
    stopped.next_work().do()
    assert _row(kept, sent["turn"])["state"] == "stopped", "Stop before the return wins"
    told = capfd.readouterr().err
    if variant != "fixed":
        assert stopped.returned[sent["turn"]] == 1, "the check catches a refused return that is counted"
        return
    # Review finding R2: a return the fence refused is not counted, and its record says so.
    assert not stopped.returned and "FAILED store.busy (NotReturned" in told

    other = identifiers.new("user")
    later = write(store, other)
    runner = Runner(store, EngineStandIn(_failing_first(later["turn"], CONTENTION)), wait=0)
    runner.next_work().do()
    assert _row(kept, later["turn"])["state"] == "waiting"
    store.stop(account=other, matter=later["matter"], request=identifiers.new("request"))
    assert _row(kept, later["turn"])["state"] == "stopped", "a returned turn can still be stopped"


@pytest.mark.parametrize("variant", ["fixed", "wrong: unfenced return"])
def test_fx7_a_return_under_a_claim_another_worker_now_holds_changes_nothing(kept, store, variant, monkeypatch):
    account = identifiers.new("user")
    sent = write(store, account)
    taken, newer = {}, EngineStandIn()

    def overtaken(turn):
        time.sleep(1.1)  # this worker's hold runs out unrenewed; another worker claims the turn
        taken["work"] = Runner(store, newer, wait=0).next_work()
        raise CONTENTION
    old = Runner(store, EngineStandIn(overtaken), wait=0, hold_seconds=1, renew_every=60)
    if variant != "fixed":
        def unfenced(**about):
            kept._database.write(lambda db: db.execute("UPDATE turn SET state='waiting', worker=NULL, held_until=NULL WHERE id = ?",
                                                       (about["turn"],)))
            return {"done": "yes", "state": "waiting"}
        monkeypatch.setattr(store, "give_back", unfenced)
    old.next_work().do()
    state = _row(kept, sent["turn"])
    if variant == "fixed":
        assert (state["state"], state["hold"]) == ("running", 2), "the newer claim stands"
        taken["work"].do()
        assert newer.ran == [sent["turn"]], "the worker that holds the turn now runs it"
    else:
        assert state["state"] != "running", "the check catches a return that ignores the hold"


def test_fx7_an_expired_but_unclaimed_hold_may_still_give_the_turn_back(kept, store):
    sent = write(store)

    def late(turn):
        time.sleep(1.1)
        raise CONTENTION
    Runner(store, EngineStandIn(late), wait=0, hold_seconds=1, renew_every=60).next_work().do()
    assert _row(kept, sent["turn"])["state"] == "waiting"


def test_fx7_a_message_during_a_return_joins_the_same_turn(kept, store):
    account = identifiers.new("user")
    sent = write(store, account)
    runner = Runner(store, EngineStandIn(_failing_first(sent["turn"], CONTENTION)), wait=0)
    runner.next_work().do()
    assert write(store, account, sent["matter"])["turn"] == sent["turn"]
    with kept._database.reading() as db:
        assert db.execute("SELECT count(*) FROM turn WHERE matter = ?", (sent["matter"],)).fetchone()[0] == 1


# ------------------------------------------------------------------------------------------------ FX-12 interruptions ---

def test_fx12_contention_at_the_first_renew_gives_the_turn_back(kept, store, monkeypatch):
    sent = write(store)
    runner = Runner(store, EngineStandIn(), wait=0)
    work = runner.next_work()
    real = store.renew
    calls = {"n": 0}

    def renew(**given):
        calls["n"] += 1
        if calls["n"] == 1:
            raise CONTENTION
        return real(**given)
    monkeypatch.setattr(store, "renew", renew)
    before = _row(kept, sent["turn"])
    work.do()
    after = _row(kept, sent["turn"])
    assert (after["state"], after["in_line"]) == ("waiting", before["in_line"]) and runner.returned[sent["turn"]] == 1


def test_fx12_a_failed_return_leaves_the_turn_to_its_hold_and_the_next_claim_takes_it_once(kept, store, monkeypatch):
    sent = write(store)
    engine = EngineStandIn(_failing_first(sent["turn"], CONTENTION))
    runner = Runner(store, engine, wait=0, hold_seconds=1, renew_every=60)
    plain_give_back = store.give_back
    monkeypatch.setattr(store, "give_back", lambda **about: (_ for _ in ()).throw(CONTENTION))
    work = runner.next_work()
    before = _row(kept, sent["turn"])
    with pytest.raises(Failure):
        work.do()
    assert _row(kept, sent["turn"])["state"] == "running", "shown at work only until its hold runs out"
    started = time.monotonic()
    time.sleep(1.1)
    store.give_back = plain_give_back
    again = Runner(store, engine, wait=0).next_work()
    waited = time.monotonic() - started
    state = _row(kept, sent["turn"])
    assert again and (state["in_line"], state["hold"]) == (before["in_line"], before["hold"] + 1)
    assert runner.returned[sent["turn"]] == 1, "counted once, not lost and not doubled"
    again.do()
    assert engine.ran.count(sent["turn"]) == 2 and _row(kept, sent["turn"])["state"] == "running"
    print("FX-12 longest 'at work' with no worker, seconds:", round(waited + 0.0, 2), "(hold 1 s in this test; 120 s in use)")


# ------------------------------------------------------------------------------------------- FX-3 the write's own bound ---

def test_fx3_three_spaced_tries_inside_the_deadline_only_for_conflicts(kept, monkeypatch):
    db = kept._database
    if not isinstance(db, postgres.Postgres):
        pytest.skip("SQLite waits for its writer lock and makes no repeated tries")
    waits = []
    monkeypatch.setattr(db, "pause", waits.append)
    monkeypatch.setattr(db, "spread", lambda: 1.0)
    for error in (psycopg.errors.SerializationFailure, psycopg.errors.DeadlockDetected):
        tries = []

        def clash(transaction):
            tries.append(1)
            raise error("forced")
        with pytest.raises(Failure) as raised:
            db.write(clash)
        assert (raised.value.code, raised.value.kind, len(tries)) == ("store.busy", "Contention", 3)
    assert waits == [0.05, 0.2, 0.05, 0.2]
    tries = []

    def duplicate(transaction):
        tries.append(1)
        raise psycopg.errors.UniqueViolation("forced")
    with pytest.raises(Failure, match="store.write_failed"):
        db.write(duplicate)
    assert len(tries) == 1, "a duplicate is never replayed"
    waits.clear()
    monkeypatch.setattr(db, "pause", lambda seconds: (waits.append(seconds), time.sleep(seconds)))
    # D5-R2 (independent review N2): the same deadline first on NM's own clock, so that its overshoot stays pinned as bounded:
    # a cut measured with it can be off by one Windows tick (0.016 s) at most.
    tries = []
    began = time.perf_counter()
    with pytest.raises(Failure) as raised:
        db.write(lambda transaction: (tries.append(time.perf_counter() - began),
                                      (_ for _ in ()).throw(psycopg.errors.SerializationFailure("forced"))), seconds=0.15)
    took = time.perf_counter() - began
    print("FX-3 deadline 0.15 s on NM's own clock: tries", len(tries), "began at", [round(one, 3) for one in tries],
          "waits", [round(one, 3) for one in waits], "took", round(took, 3))
    assert (raised.value.code, raised.value.kind) == ("store.busy", "Contention")
    assert all(one < 0.2 for one in waits[1:]) and sum(waits) <= 0.15 + 0.016, "the waits stay within one tick of the deadline"
    assert len(tries) <= 3 and took < 0.15 + 0.25, "no wait or try goes on past the deadline"
    waits.clear()
    # The shared clock reads Windows' tick count, which moves in steps of about 15.6 ms, so a cut measured with it can be off by
    # up to one step. The deadline arithmetic itself is checked here on a precise clock (D5 run p6d5a: 0.05 + 0.104 = 0.154 s).
    monkeypatch.setattr(postgres.clock, "running_seconds", time.perf_counter)
    tries = []
    began = time.perf_counter()
    with pytest.raises(Failure) as raised:
        db.write(lambda transaction: (tries.append(time.perf_counter() - began),
                                      (_ for _ in ()).throw(psycopg.errors.SerializationFailure("forced"))), seconds=0.15)
    took = time.perf_counter() - began
    print("FX-3 deadline 0.15 s: tries", len(tries), "began at", [round(one, 3) for one in tries],
          "waits", [round(one, 3) for one in waits], "took", round(took, 3))
    assert (raised.value.code, raised.value.kind) == ("store.busy", "Contention")
    assert waits[0] == 0.05 and len(waits) == 2 and waits[1] < 0.2, "the second wait is cut to the deadline"
    assert sum(waits) <= 0.15 and len(tries) <= 3 and took < 0.15 + 0.25, "no wait or try goes on past the deadline"
    # Review finding R8: when each try is asked for, against the deadline, with waits that overshoot it (0.3 s each against a
    # 0.5 s deadline: a second try at about 0.3 s, then the deadline has passed). The wrong control is a write that never sees
    # its deadline pass; it asks for a third try after the deadline, and the same check catches it.
    real_transaction = db._transaction
    monkeypatch.setattr(db, "pause", lambda seconds: time.sleep(0.3))  # deliberately ignores the cut to the deadline
    for variant in ("fixed", "wrong: deadline never seen"):
        started = []

        def transaction(mode, remaining):
            started.append(time.perf_counter())
            return real_transaction(mode, remaining)
        monkeypatch.setattr(db, "_transaction", transaction)
        with monkeypatch.context() as frozen:
            if variant != "fixed":
                frozen.setattr(postgres.clock, "running_seconds", lambda: 0.0)
            began = time.perf_counter()
            with pytest.raises(Failure, match="store.busy"):
                db.write(lambda transaction: (_ for _ in ()).throw(psycopg.errors.SerializationFailure("forced")), seconds=0.5)
        late = [round(one - began, 3) for one in started if one - began >= 0.5]
        print("FX-3", variant, "tries asked for at", [round(one - began, 3) for one in started], "deadline 0.5, late", late)
        if variant == "fixed":
            assert not late and len(started) == 2, "no try starts after the deadline"
        else:
            assert late, "the check catches a write that tries again after its deadline"


# ------------------------------------------------------------------------------------- FX-11 the real engine, each site ---

def _lead(calls):
    def give(call):
        calls["lead"] += 1
        return SEARCH if not call["rounds"] else hand_in("Reply for this matter only.", form="short answer")
    return give


def _reader(calls):
    def give(call):
        calls["reader"] += 1
        return SEARCH if not call["rounds"] else OPEN if len(call["rounds"]) == 1 else decision("full")
    return give


SITES = {
    "a save_step started": lambda task, given: task == "save_step" and given.get("state") == "started",
    "b renew in the turn": lambda task, given: task == "renew",
    "c save_step done after a paid call": lambda task, given: task == "save_step" and given.get("state") == "done" and given.get("model"),
    "d assign_review": lambda task, given: task == "assign_review",
    "e issue_checked": lambda task, given: task == "issue_checked",
}


@pytest.mark.parametrize("variant", ["fixed", "wrong: returns on a lost paid answer"])
@pytest.mark.parametrize("site", list(SITES))
def test_fx11_three_conflicts_at_each_site_of_a_real_turn(site, variant, monkeypatch, capfd):
    if variant != "fixed" and not site.startswith("c"):
        pytest.skip("the wrong variant concerns only the lost paid answer")
    forced = {"left": 3, "skip": 1 if site.startswith("b") else 0}
    original = store_shared.Shared._writes

    def _writes(self, card, task, work):
        def maybe(db, **given):
            if SITES[site](task, given) and forced["left"]:
                if forced["skip"]:
                    forced["skip"] -= 1
                else:
                    forced["left"] -= 1
                    raise psycopg.errors.SerializationFailure("forced")
            return work(db, **given)
        return original(self, card, task, maybe)
    monkeypatch.setattr(store_shared.Shared, "_writes", _writes)
    # The store binds its writes when it is made, so it is made after the forcing is in place.
    kept = standin_store.make()
    store = matter_store.asked_by_card(kept)
    calls = {"lead": 0, "reader": 0}
    runner = Runner(store, _engine(store, Scripted(_lead(calls)), Scripted(_reader(calls), identity="stand-in-review")), wait=0)
    if variant != "fixed":
        monkeypatch.setattr(Runner, "_contended", staticmethod(lambda error: isinstance(error, Failure) and error.code == "store.busy"))
    account = identifiers.new("user")
    sent = store.send(account=account, matter="new", expected_revision=0, words="An invented question.", request=identifiers.new("request"))
    for _ in range(6):
        work = runner.next_work()
        if work is None:
            break
        work.do()
    state = _row(kept, sent["turn"])
    entries = store.conversation(account=account, matter=sent["matter"])["entries"]
    seen = ("FX-11", site, variant, state, calls, "returns", dict(runner.returned), "forced left", forced["left"])
    told = capfd.readouterr()
    with capfd.disabled():
        print(*seen)
    assert forced["left"] == 0, "the conflicts were actually forced"
    if site.startswith("c") and variant == "fixed":
        assert (state["state"], state["code"]) == ("paused", "store.busy"), "a lost paid answer pauses (owner decision D3)"
        assert calls == {"lead": 1, "reader": 0}, "nothing re-calls the model without a person"
        assert "FAILED store.busy (AnswerNotSaved" in told.err
        return
    if site.startswith("c"):
        assert calls["lead"] > 2 or state["calls"] < calls["lead"] + calls["reader"], \
            "the check catches a return that re-buys a lost paid answer and undercounts it"
        return
    assert state["state"] == "done" and [one["whose"] for one in entries] == ["message", "reply"]
    assert calls == {"lead": 2, "reader": 3}, "no provider call is repeated by a return"
    assert state["calls"] == calls["lead"] + calls["reader"], "the turn counts every physical response"
    assert runner.returned[sent["turn"]] == 1


# -------------------------------------------------------- review finding R6: a provider failure whose record clashes ---

def _provider_failure():
    return Failure("gateway.provider_temporary", kind="CostNotKnown")


@pytest.mark.parametrize("role", ["lead", "reader"])
def test_r6_a_possibly_paid_failure_is_not_called_again_when_saving_it_clashes(role, monkeypatch, capfd):
    """The provider's own failure decides: the turn pauses with its code, as without the clash, and no call is made again."""
    def run(clash):
        forced = {"left": 3 if clash else 0}
        original = store_shared.Shared._writes

        def _writes(self, card, task, work):
            def maybe(db, **given):
                if task == "save_step" and given.get("state") == "failed" and forced["left"]:
                    forced["left"] -= 1
                    raise psycopg.errors.SerializationFailure("forced")
                return work(db, **given)
            return original(self, card, task, maybe)
        with monkeypatch.context() as patched:
            # Only this run's forcing is put in place and taken away: the suite keeps its PostgreSQL stores.
            patched.setattr(store_shared.Shared, "_writes", _writes)
            return run_once(clash, forced)

    def run_once(clash, forced):
        kept = standin_store.make()
        store = matter_store.asked_by_card(kept)
        calls = {"lead": 0, "reader": 0}

        def lead(call):
            calls["lead"] += 1
            if not call["rounds"]:
                return SEARCH
            if role == "lead":
                raise _provider_failure()
            return hand_in("Reply for this matter only.", form="short answer")

        def reader(call):
            calls["reader"] += 1
            if not call["rounds"]:
                return SEARCH
            if len(call["rounds"]) == 1:
                return OPEN
            raise _provider_failure()
        runner = Runner(store, _engine(store, Scripted(lead), Scripted(reader, identity="stand-in-review")), wait=0)
        account = identifiers.new("user")
        sent = store.send(account=account, matter="new", expected_revision=0, words="An invented question.", request=identifiers.new("request"))
        for _ in range(4):
            work = runner.next_work()
            if work is None:
                break
            work.do()
        state = _row(kept, sent["turn"])
        kept.close()
        return state, calls, dict(runner.returned), forced["left"]
    plain = run(clash=False)
    clashed = run(clash=True)
    told = capfd.readouterr()
    with capfd.disabled():
        print("R6", role, "without clash", plain, "with clash", clashed)
        print("R6 records", [line for line in told.err.splitlines() if "NM: FAILED" in line])
    assert clashed[3] == 0, "the clashes were actually forced"
    assert (plain[0]["state"], plain[0]["code"]) == ("paused", "gateway.provider_temporary")
    assert (clashed[0]["state"], clashed[0]["code"]) == ("paused", "gateway.provider_temporary"), "paused with the provider's code"
    assert clashed[1] == plain[1], "no provider call is made again because recording the failure clashed"
    assert clashed[2] == {}, "the turn did not go back in line"
    assert "FAILED gateway.provider_temporary (CostNotKnown" in told.err, "the provider's own failure is what is recorded"


def test_s32_r9_stop_acknowledgement_during_checked_issue_contention(monkeypatch):
    """FX-3(c): measure the actual local Stop while the issue owns its mutex."""
    contending, stopping = Event(), Event()
    attempts, backoffs = [], []
    original = store_shared.Shared._writes

    def writes(self, card, task, work):
        def clash(db, **given):
            if task == "issue_checked":
                attempts.append(time.monotonic())
                if len(attempts) == 1:
                    contending.set()
                    assert stopping.wait(10)
                raise psycopg.errors.SerializationFailure("forced checked-issue collision")
            return work(db, **given)
        return original(self, card, task, clash)

    monkeypatch.setattr(store_shared.Shared, "_writes", writes)
    with closing(standin_store.make()) as kept:
        store = matter_store.asked_by_card(kept)
        monkeypatch.setattr(kept._database, "spread", lambda: 1.0)

        def pause(seconds):
            backoffs.append((len(attempts), seconds))
            time.sleep(seconds)

        monkeypatch.setattr(kept._database, "pause", pause)
        account = identifiers.new("user")
        sent = write(store, account)
        engine = Engine(store, Scripted(lambda _: hand_in("Invented administrative summary.")), LibraryStandIn(store),
                        Checks(store), GoOn(store), reviewer=Scripted(lambda _: decision("neutral"), identity="stand-in-review"),
                        issue_exclusion=lambda owner: issue_exclusion(kept._key, owner))
        runner = Runner(store, engine, wait=0)
        working = runner.next_work()
        assert working is not None

        def stop():
            began = time.monotonic()
            stopping.set()
            result = store.stop(account=account, matter=sent["matter"], request=_request())
            return result, time.monotonic() - began, began

        with ThreadPoolExecutor(max_workers=2) as pool:
            active = pool.submit(working.do)
            assert contending.wait(20), "the issue never reached the forced conflict"
            stopped = pool.submit(stop)
            receipt, elapsed, began = stopped.result(timeout=10)
            active.result(timeout=20)

        # The Stop and the worker's subsequent return can also contend. Only
        # pauses between the three issue attempts are the issue's backoffs.
        issue_backoffs = [seconds for attempt, seconds in backoffs if 0 < attempt < 3]
        assert len(attempts) == 3 and issue_backoffs == [0.05, 0.2]
        assert attempts[0] <= began <= attempts[-1], "the Stop must overlap the contention"
        assert began + elapsed >= attempts[-1], "Stop cannot acknowledge an issue still holding exclusion"
        assert receipt == {"turn": sent["turn"], "state": "stopped"}
        assert _row(kept, sent["turn"])["state"] == "stopped"
        assert [entry["whose"] for entry in store.conversation(account=account, matter=sent["matter"])["entries"]] == ["message"]
        assert runner.next_work() is None
        print("R9 FX-3(c) local Stop acknowledgement seconds", round(elapsed, 6), "forced tries", len(attempts),
              "issue retry sleeps", issue_backoffs, "all retry sleeps by issue-attempt count", backoffs,
              "operational Stop threshold not yet qualified")


def test_s32_r9_requeued_checked_issue_keeps_one_outgoing_record_for_each_local_tls_call(outside, monkeypatch):
    """FX-11(e): count physical fixture requests, durable P12 records and the replayed result."""
    forced = {"left": 3}
    original = store_shared.Shared._writes

    def writes(self, card, task, work):
        def clash(db, **given):
            if task == "issue_checked" and forced["left"]:
                forced["left"] -= 1
                raise psycopg.errors.SerializationFailure("forced checked-issue collision")
            return work(db, **given)
        return original(self, card, task, clash)

    monkeypatch.setattr(store_shared.Shared, "_writes", writes)
    for version in (LEAD, REVIEWER):
        monkeypatch.setitem(approved.APPROVED, version.version, "invented local TLS test only")
    outside.provider.answers += [
        answered(hand_in("Invented administrative summary.")),
        # Under DR-045 ordinary work is read by Luna at extra high effort; only a draft goes to Terra.
        answered(decision("neutral")),
    ]
    # Use the actual H29 transport and records through the authorised local
    # TLS fixture. Paid evaluation and its approval gate are separate tests.
    transport = SimpleNamespace(call_model=outside.gateway.call_model)
    with closing(standin_store.make()) as kept:
        store = matter_store.asked_by_card(kept)
        account = identifiers.new("user")
        sent = write(store, account)
        engine = Engine(store, transport, LibraryStandIn(store), Checks(store), GoOn(store), reviewer=transport)
        runner = Runner(store, engine, wait=0)
        first = runner.next_work()
        assert first is not None
        first.do()
        assert forced["left"] == 0 and _row(kept, sent["turn"])["state"] == "waiting"
        assert runner.returned[sent["turn"]] == 1
        assert len(outside.provider.asked) == 2 and not outside.provider.answers
        before = outside.rows("SELECT number, belongs_to, step, processor, material, size, outcome FROM outgoing ORDER BY rowid")
        assert len(before) == len(outside.provider.asked)
        assert len({row["number"] for row in before}) == len({row["step"] for row in before}) == 2
        assert [row["size"] for row in before] == [len(body) for _, body in outside.provider.asked]
        assert all(row["belongs_to"] == sent["turn"] and row["processor"] == "openai"
                   and row["material"] == "matter text" and row["outcome"] == "done" for row in before)
        second = runner.next_work()
        assert second is not None
        second.do()
        assert _row(kept, sent["turn"])["state"] == "done" and runner.next_work() is None
        assert len(outside.provider.asked) == 2
        assert outside.rows("SELECT number, belongs_to, step, processor, material, size, outcome FROM outgoing ORDER BY rowid") == before
        assert [entry["whose"] for entry in store.conversation(account=account, matter=sent["matter"])["entries"]] == ["message", "reply"]
        print("R9 FX-11(e) local TLS physical attempts", len(outside.provider.asked), "durable outgoing", len(before),
              "transfer bytes", [row["size"] for row in before], "after requeue unchanged")


@pytest.mark.parametrize("case", ["postgres"], indirect=True)
def test_s32_r9_contended_terminal_settlement_reconciles_once(case, monkeypatch):
    """FX-7: the checked reply is terminal even if the original settlement clashes."""
    access, store, witness = case
    account, accepted = _new(access, store)
    ledger, unit, matter = access.allowance, accepted["turn"], accepted["matter"]
    attempts = []
    original = access._database.write

    def finish(owner, turn, entry):
        def conflict(work, **options):
            def clash(transaction):
                attempts.append(time.monotonic())
                raise psycopg.errors.SerializationFailure("forced terminal settlement collision")
            return original(clash, **options)
        with monkeypatch.context() as pause:
            pause.setattr(access._database, "write", conflict)
            ledger.complete_checked(owner, store.earning_origin(account=owner, turn=turn)["unit"], entry)

    guard = _guard(store, ledger)
    lead = Scripted(lambda _: hand_in("Invented reviewed result."))
    reviewer = Scripted(lambda _: decision("neutral"), identity="stand-in-review")
    engine = Engine(store, lead, LibraryStandIn(store), Checks(store), GoOn(store),
                    reviewer=reviewer, before_model=guard, before_issue=guard, finish_work=finish)
    runner = Runner(store, engine, wait=0)
    work = runner.next_work()
    assert work is not None
    work.do()
    assert len(attempts) == 3, "the original settlement actually exhausted its transactions"
    page = store.open(account=account, matter=matter)
    assert page["turn"] == "done" and page["entries"][-1]["whose"] == "reply"
    assert runner.next_work() is None and not runner.returned
    assert store.earning_witness(account=account, turn=unit) == {"entry": "M2"}
    assert _balance(ledger, account) == (100, 30, 70)
    for _ in range(2):
        maintain(store, access)
        assert _balance(ledger, account) == (91, 0, 91)
        assert store.open(account=account, matter=matter) == page
        assert runner.next_work() is None
    with access._database.reading() as db:
        assert [tuple(row) for row in db.execute("SELECT unit,state,earned FROM allowance_work WHERE account=?", (account,))] == [
            (unit, "earned", 9)]
    assert len(witness.history(f"allowance/{account}")) == 2
    assert len(lead.given) == len(reviewer.given) == 1
    print("R9 FX-7 original settlement attempts", len(attempts), "earned units", 9,
          "maintenance reconciliations", 2, "second charge", 0)

