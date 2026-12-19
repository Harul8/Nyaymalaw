"""The worker's loop (docs/03_design/part-06-turn-runner.md, section 4): places, errors, and a planned stop."""
import threading
from collections import deque

from nm.shared.failures import Failure
from nm.turn_runner.loop import Loop, Work


class Running:
    """A loop at work on a thread, with the work a test gives it."""

    def __init__(self, work=(), **settings):
        self.waiting, self.said, self.stopping = deque(work), [], threading.Event()
        self.loop = Loop(lambda: self.waiting.popleft() if self.waiting else None, say=self.said.append,
                         **{"look_every": 0.01, "wait_for_calls": 5} | settings)
        self.thread = threading.Thread(target=lambda: setattr(self, "left", self.loop.run(self.stopping)), daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping.set()
        self.thread.join(5)
        assert not self.thread.is_alive()
        return self.left


def test_work_is_done_and_the_loop_stops_clean():
    done = threading.Event()
    running = Running([Work("turn", done.set)])
    assert done.wait(5)
    assert running.stop() == {}
    assert running.said[-1] == "stopped"


def test_a_planned_stop_starts_nothing_new_and_waits_for_what_is_under_way():
    begun, go_on, ended, never = (threading.Event() for _ in range(4))
    running = Running([Work("turn", lambda: (begun.set(), go_on.wait(5), ended.set()))], places=1)
    assert begun.wait(5)
    running.waiting.append(Work("turn", never.set))
    running.stopping.set()
    threading.Timer(0.1, go_on.set).start()
    assert running.stop() == {} and ended.is_set() and not never.is_set()
    assert "waiting for 1 turn" in running.said[0]


def test_work_that_will_not_end_is_left_and_named():
    begun, for_ever = threading.Event(), threading.Event()
    running = Running([Work("turn", lambda: (begun.set(), for_ever.wait(30)))], wait_for_calls=0.1)
    assert begun.wait(5)
    assert running.stop() == {"turn": 1}
    assert "1 turn cut off" in running.said[-1]
    for_ever.set()


def test_no_more_run_at_once_than_there_are_places():
    lock, now, most = threading.Lock(), 0, 0
    all_done = threading.Semaphore(0)

    def busy():
        nonlocal now, most
        with lock:
            now += 1
            most = max(most, now)
        threading.Event().wait(0.02)
        with lock:
            now -= 1
        all_done.release()

    running = Running([Work("turn", busy) for _ in range(12)], places=3)
    assert all(all_done.acquire(timeout=5) for _ in range(12))
    running.stop()
    assert most == 3


def test_maintenance_runs_while_every_ordinary_slot_remains_busy(monkeypatch):
    from nm.turn_runner import loop
    monkeypatch.setattr(loop, "WATCH_SECONDS", 0.01)
    started, release, observed = threading.Event(), threading.Event(), threading.Event()
    def work():
        started.set()
        assert release.wait(5)
    def watch():
        if started.is_set():
            observed.set()
    running = Running([Work("turn", work)], places=1, watch=watch)
    try:
        assert started.wait(5)
        assert observed.wait(5)
        assert running.loop.in_hand.counts() == {"turn": 1}
    finally:
        release.set()
        assert running.stop() == {}


def test_work_that_fails_is_recorded_without_its_words_and_gives_its_place_back(capsys):
    def fails():
        raise ValueError("the sale deed of Plot 14")
    done = threading.Event()
    running = Running([Work("turn", fails), Work("turn", done.set)], places=1)
    assert done.wait(5)
    running.stop()
    said = capsys.readouterr().err
    assert "FAILED unclassified (ValueError at tests/turn_runner/test_loop.py:" in said and "Plot" not in said


def test_a_store_that_is_busy_for_a_moment_does_not_end_the_loop(capsys):
    done = threading.Event()
    answers = deque([Failure("store.busy"), Work("turn", done.set)])

    def next_work():
        one = answers.popleft() if answers else None
        if isinstance(one, Failure):
            raise one
        return one
    stopping = threading.Event()
    loop = Loop(next_work, say=lambda _: None, look_every=0.01, places=1)
    thread = threading.Thread(target=loop.run, args=(stopping,), daemon=True)
    thread.start()
    assert done.wait(5)
    stopping.set()
    thread.join(5)
    assert "FAILED store.busy" in capsys.readouterr().err

def test_shutdown_during_queue_lookup_abandons_the_claim_without_starting_work():
    begun, resume, ran, released = (threading.Event() for _ in range(4))
    stopping = threading.Event()

    def lookup():
        begun.set()
        assert resume.wait(5)
        return Work("turn", ran.set, released.set)

    loop = Loop(lookup, say=lambda _: None, look_every=0.01, places=1)
    thread = threading.Thread(target=loop.run, args=(stopping,))
    thread.start()
    assert begun.wait(5)
    stopping.set()
    resume.set()
    thread.join(5)
    assert not thread.is_alive() and released.is_set() and not ran.is_set() and not loop.in_hand.counts()
