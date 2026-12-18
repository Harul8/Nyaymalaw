"""H49, asked before each step (docs/03_design/part-06-turn-runner.md, sections 2, 6 and 8)."""
import pytest

from nm import matter_store
from nm.shared import identifiers
from nm.turn_runner import GoOn
from standins import matter_store as standin_store


class Running:
    """A turn that a worker has, and what its calls cost."""

    def __init__(self):
        self.store = matter_store.asked_by_card(standin_store.make())
        self.account, self.made = identifiers.new("user"), 0
        self.revisions = {}
        sent = self.write("new")
        self.matter, self.turn = sent["matter"], sent["turn"]
        self.claim()

    def write(self, matter=None):
        target = matter or self.matter
        sent = self.store.send(account=self.account, matter=target, words="A message.", expected_revision=self.revisions.get(target, 0),
                               request=identifiers.new("request"))
        self.revisions[sent["matter"]] = int(sent["entry"][1:])
        return sent

    def claim(self, seconds=120):
        self.about = {"account": self.account, "turn": self.turn}
        self.hold = self.store.claim(**self.about, worker=identifiers.new("job"), seconds=seconds)["hold"]

    def spend(self, cost):
        self.made += 1
        self.step = identifiers.step_name(self.turn, "lead", self.made)
        self.store.save_step(**self.about, step=self.step, state="started")
        self.store.save_step(**self.about, step=self.step, state="done", produced="{}", model="stand-in", tokens_in=1, tokens_out=1, cost=cost)

    def ask(self, **stops):
        step = identifiers.step_name(self.turn, "lead", self.made + 1)
        return GoOn(self.store, **stops).may_i_go_on(**self.about, hold=self.hold, step=step)["answer"]


@pytest.fixture
def running():
    return Running()


@pytest.mark.parametrize("stops", [{"cost": 300_000}, {"calls": 3}])
@pytest.mark.parametrize("resume", ["message", "continue"])
def test_a_turn_preserves_its_cumulative_limit_across_resume(running, stops, resume):
    assert running.ask(**stops) == "go on"
    for _ in range(2):
        running.spend(100_000)
        assert running.ask(**stops) == "go on"
    running.spend(100_000)
    assert running.ask(**stops) == "paused"
    page = running.store.open(account=running.account, matter=running.matter)
    assert (page["turn"], page["code"]) == ("paused", "turn.safety_stop")
    assert running.ask(**stops) == "stopped", "nothing more starts on a paused turn"
    if resume == "message":
        running.write()
    else:
        running.store.continue_(account=running.account, matter=running.matter, request=identifiers.new("request"))
    running.claim()
    assert running.ask(**stops) == "paused"
    running.store.continue_(account=running.account, matter=running.matter, request=identifiers.new("request"))
    running.claim()
    # A separately authorised higher test cap permits additional work.
    assert running.ask(**{name: value * 2 for name, value in stops.items()}) == "go on"


def test_a_turn_costs_a_dollar_at_the_most_while_nm_is_first_tried(running):
    running.spend(999_999)
    assert running.ask() == "go on"
    running.spend(1)
    assert running.ask() == "paused"


def test_after_stop_or_once_another_worker_has_the_turn_nothing_starts(running):
    old = running.hold
    running.store.stop(account=running.account, matter=running.matter, request=identifiers.new("request"))
    assert running.ask() == "stopped"
    running.write()
    assert running.ask() == "stopped"
    running.store.continue_(account=running.account, matter=running.matter, request=identifiers.new("request"))
    running.claim()
    assert running.ask() == "go on"
    running.hold = old
    assert running.ask() == "stopped"
