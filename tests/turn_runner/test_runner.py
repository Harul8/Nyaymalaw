"""Which turn runs next, and what becomes of it (docs/03_design/part-06-turn-runner.md, section 8)."""
import threading
import time
from collections import Counter

import pytest

from nm import matter_store
from nm.engine.cards import H15
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.turn_runner.loop import Loop
from nm.turn_runner.runner import Runner
from standins import matter_store as standin_store


class EngineStandIn:
    """Runs no real work: each turn does what the script says, and may fail, hang or take long."""

    def __init__(self, script=lambda turn: None):
        self.ran, self._script = [], script
        self.run_turn = H15.provides("run_turn", self._run)

    def _run(self, **turn):
        self.ran.append(turn["turn"])
        self._script(turn)
        return {"saved": "yes"}


@pytest.fixture
def store():
    one = standin_store.make()
    yield matter_store.asked_by_card(one)
    one.close()


def write(store, account=None, matter="new"):
    return store.send(account=account or identifiers.new("user"), matter=matter, words="A message.", expected_revision=0 if matter == "new" else 1,
                      request=identifiers.new("request"))


def test_the_longest_waiting_starts_first_and_no_account_takes_every_place(store):
    busy, other = identifiers.new("user"), identifiers.new("user")
    its_turns = [write(store, busy)["turn"] for _ in range(4)]
    others = write(store, other)["turn"]
    engine = EngineStandIn()
    runner = Runner(store, engine, wait=0)
    started = [runner.next_work() for _ in range(4)]
    assert started[3] is None, "the busy account holds its two places, and waits"
    for work in started[:3]:
        work.do()
    assert engine.ran == [its_turns[0], others, its_turns[1]]


def test_a_turn_whose_worker_is_gone_is_taken_up_again_and_an_old_worker_cannot_change_it(store):
    sent = write(store)
    gone = Runner(store, EngineStandIn(), wait=0, hold_seconds=1)
    first = gone.next_work()
    assert gone.next_work() is None
    time.sleep(1.05)  # its hold runs out, and nothing renews it
    second = Runner(store, EngineStandIn(), wait=0).next_work()
    assert first and second and store.running()["turns"][0]["hold"] == 2
    assert store.running()["turns"][0]["turn"] == sent["turn"]


def test_the_hold_is_renewed_while_a_long_call_runs(store):
    write(store)
    held = []
    runner = Runner(store, EngineStandIn(lambda _: (time.sleep(1.6), held.append(store.running()["turns"][0]["run_out"]))), wait=0, hold_seconds=1,
                    renew_every=0.3)
    runner.next_work().do()
    assert held == ["no"]


@pytest.mark.parametrize("error, code", [(Failure("gateway.provider_temporary"), "gateway.provider_temporary"), (ZeroDivisionError(), "unclassified")])
def test_whatever_stops_a_turn_pauses_it_with_its_reason_and_a_message_takes_it_up_again(store, error, code, capfd):
    def fails(_):
        raise error
    account = identifiers.new("user")
    sent = write(store, account)
    Runner(store, EngineStandIn(fails), wait=0).next_work().do()
    page = store.open(account=account, matter=sent["matter"])
    assert (page["turn"], page["code"]) == ("paused", code) and f"FAILED {code}" in capfd.readouterr().err
    assert write(store, account, sent["matter"])["turn"] == sent["turn"]
    assert Runner(store, EngineStandIn(), wait=0).next_work() is not None


def test_a_turn_starts_as_soon_as_a_message_comes_and_an_idle_worker_stops_at_once():
    one = standin_store.make()
    store, stopping = matter_store.asked_by_card(one), threading.Event()
    started = threading.Event()
    loop = Loop(Runner(store, EngineStandIn(lambda _: started.set())).next_work, say=lambda _: None)
    worker = threading.Thread(target=loop.run, args=(stopping,))
    worker.start()
    time.sleep(0.3)
    write(store)
    assert started.wait(2), "the look for work ends as soon as there is some"
    stopping.set()
    one.stop_waiting()
    begun = clock.running_seconds()
    worker.join(5)
    assert not worker.is_alive() and clock.running_seconds() - begun < 2
    one.close()


def test_two_workers_never_run_the_same_turn(store):
    turns = [write(store)["turn"] for _ in range(30)]
    engine = EngineStandIn()

    def work(runner):
        # Competing claimers on the disposable PostgreSQL backend may exhaust
        # its bounded transaction retry. The actual Loop looks again after
        # store.busy; keep exercising the same assertion here.
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                one = runner.next_work()
            except Failure as error:
                if error.code != "store.busy":
                    raise
                time.sleep(0.05)
                continue
            if one is None:
                return
            one.do()
            store.waiting()
        raise AssertionError("the synthetic queue did not drain")
    workers = [threading.Thread(target=work, args=(Runner(store, engine, wait=0, places_for_one=99, places=99),)) for _ in range(3)]
    for one in workers:
        one.start()
    for one in workers:
        one.join()
    assert Counter(engine.ran) == Counter(dict.fromkeys(turns, 1))
