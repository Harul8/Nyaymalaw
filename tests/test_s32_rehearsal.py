"""S32 rehearsal, logic only (REH-1 load, REH-2 recovery on a simulated clock, REH-8 fallback deletion).

Not qualification. A rehearsal passes no S32 clause; it gives local component observations of the queue, the rotation,
the ledger and the locked deletion list on a disposable store, with a scripted model and a synthetic route. Scale is 1:5 of
the target workload (10 accounts, burst to 12, against 50 and a burst to 60). Actual target, heavy run, destination,
costs, thresholds and elapsed recovery stay pending (P-TARGET, P-HEAVY, P-DEST, P-PAID, P-THRESHOLDS, lead time).
"""
from __future__ import annotations

import json
import os
import statistics
import threading
import time
from pathlib import Path

from nm import matter_store
from nm.shared import identifiers
from nm.turn_runner.loop import TURNS_AT_ONCE, Loop
from nm.turn_runner.runner import Runner
from standins import matter_store as standin_store
from standins.gateway import Scripted, hand_in
from tests.test_s11_review import OPEN, SEARCH, _engine, decision

CALL_SECONDS = 0.05
# A person's page waits on a stream; the generator samples each matter five times a second.
POLL_SECONDS = 0.2


class Ledger:
    """Independent of NM: what the load generator sent and saw, kept outside the store."""

    def __init__(self):
        self.lock = threading.Lock()
        self.sent, self.active, self.peak, self.calls, self.paused = {}, 0, 0, 0, []

    def note_sent(self, account, matter, tag):
        with self.lock:
            self.sent[tag] = {"account": account, "matter": matter, "at": time.monotonic()}

    def enter(self):
        with self.lock:
            self.active += 1
            self.calls += 1
            self.peak = max(self.peak, self.active)

    def leave(self):
        with self.lock:
            self.active -= 1


def _lead(ledger):
    def give(call):
        material = "\n".join(call["material"])
        if not call["rounds"]:
            return SEARCH
        ledger.enter()
        try:
            time.sleep(CALL_SECONDS)
            tag = next(word for word in material.split() if word.startswith("LOAD-"))
            return hand_in(f"Reply for {tag.rstrip('.')} only.", form="short answer")
        finally:
            ledger.leave()
    return give


def _reader(call):
    if not call["rounds"]:
        return SEARCH
    if len(call["rounds"]) == 1:
        return OPEN
    time.sleep(CALL_SECONDS / 2)
    return decision("full")


def _report(name, values):
    folder = Path(os.environ.get("NM_P6_REPORT", "."))
    (folder / f"{name}.json").write_text(json.dumps(values, indent=2, default=str), encoding="utf-8")
    print(name, json.dumps(values, default=str))


def test_reh1_load_rotation_ledger_and_fair_wait_at_one_fifth_scale(tmp_path, monkeypatch):
    monkeypatch.setenv("NM_P6_REPORT", str(tmp_path))
    store = matter_store.asked_by_card(standin_store.make())
    ledger = Ledger()
    lead = Scripted(_lead(ledger))
    reader = Scripted(_reader, identity="stand-in-review")
    runner = Runner(store, _engine(store, lead, reader), wait=0)
    accounts = [identifiers.new("user") for _ in range(10)]
    burst = [identifiers.new("user") for _ in range(2)]
    stopping = threading.Event()
    loop = Loop(runner.next_work, say=lambda words: None, look_every=0.01)
    worker = threading.Thread(target=loop.run, args=(stopping,), daemon=True)
    worker.start()

    def send(account, n):
        matter = "new"
        revision = 0
        for j in range(n):
            tag = f"LOAD-{account[-6:]}-{j}"
            sent = store.send(account=account, matter=matter, expected_revision=revision, words=f"{tag}. Invented question {j}.",
                              request=identifiers.new("request"))
            matter = sent["matter"]
            ledger.note_sent(account, matter, tag)
            # Wait for this matter's reply before the next message (a person reads before writing again).
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                opened = store.open(account=account, matter=matter)
                if opened["turn"] in ("paused", "failed"):
                    ledger.paused.append((tag, opened["turn"], opened.get("code")))
                    return
                if opened["entries"][-1]["whose"] in ("reply", "question"):
                    revision = opened["revision"]
                    break
                time.sleep(POLL_SECONDS)
            else:
                raise AssertionError(f"no reply for {tag}")

    started = time.monotonic()
    senders = [threading.Thread(target=send, args=(account, 3)) for account in accounts]
    for thread in senders:
        thread.start()
    time.sleep(0.2)
    bursting = [threading.Thread(target=send, args=(account, 2)) for account in burst]
    for thread in bursting:
        thread.start()
    for thread in senders + bursting:
        thread.join(120)
        assert not thread.is_alive()
    elapsed = time.monotonic() - started
    stopping.set()
    worker.join(30)

    assert not ledger.paused, f"turns paused under the burst instead of waiting their turn: {ledger.paused}"
    # Reconcile the window: every message the generator sent has exactly one reply, in its own matter, with its own tag.
    waits, per_account = [], {}
    for tag, sent in ledger.sent.items():
        entries = store.conversation(account=sent["account"], matter=sent["matter"])["entries"]
        mine = [i for i, one in enumerate(entries) if one["whose"] == "message" and one["words"].startswith(tag + ".")]
        assert len(mine) == 1, tag
        replies = [one for one in entries[mine[0] + 1:mine[0] + 2] if one["whose"] == "reply"]
        assert len(replies) == 1 and f"Reply for {tag} only." in replies[0]["words"], (tag, entries)
        wait = (replies[0]["at"] - entries[mine[0]]["at"]).total_seconds()
        waits.append(wait)
        per_account.setdefault(sent["account"], []).append(wait)
    for account in accounts + burst:
        for matter_entries in [store.conversation(account=account, matter=sent["matter"])["entries"]
                               for sent in ledger.sent.values() if sent["account"] == account][:1]:
            assert all(f"LOAD-{account[-6:]}" in one["words"] for one in matter_entries)
    assert len(ledger.sent) == 10 * 3 + 2 * 2
    assert ledger.peak <= TURNS_AT_ONCE
    means = {account[-6:]: statistics.mean(values) for account, values in per_account.items()}
    _report("REH-1", {
        "label": "rehearsal, logic only; passes no S32 clause",
        "scale": "1:5 (10 accounts, burst to 12)", "call_seconds": CALL_SECONDS, "places": TURNS_AT_ONCE,
        "sent": len(ledger.sent), "lead_calls": ledger.calls, "peak_concurrent_lead_calls": ledger.peak,
        "elapsed_seconds": round(elapsed, 2), "service_rate_per_second": round(len(ledger.sent) / elapsed, 2),
        "wait_seconds": {"median": round(statistics.median(waits), 3), "max": round(max(waits), 3)},
        "per_account_mean_wait": {k: round(v, 3) for k, v in means.items()},
        "fairness_max_over_min_mean": round(max(means.values()) / max(min(means.values()), 1e-6), 2),
    })
    # Fairness at rehearsal scale: no account's mean wait is far beyond another's (owner thresholds pending, P-THRESHOLDS).
    assert max(means.values()) <= 10 * max(min(means.values()), CALL_SECONDS)


def test_reh1_burst_of_first_messages_never_pauses_on_a_transient_store_conflict():
    """Reproducer (20 Dec 2026). Twelve accounts send their first message at once; four places, two per account. Expected:
    every turn is answered once; a transient serialization conflict is retried or the work re-queued, never shown to the
    person as a paused turn. Observed on the scratch base: 75 conflicts (SQLSTATE 40001) and 2-9 of 12 turns paused with
    code store.busy, still paused 15 s later."""
    kept = standin_store.make()
    store = matter_store.asked_by_card(kept)
    lead = Scripted(lambda call: SEARCH if not call["rounds"] else hand_in("Reply.", form="short answer"))
    reader = Scripted(lambda call: SEARCH if not call["rounds"] else OPEN if len(call["rounds"]) == 1 else decision("full"),
                      identity="stand-in-review")
    runner = Runner(store, _engine(store, lead, reader), wait=0)
    stopping = threading.Event()
    loop = Loop(runner.next_work, say=lambda words: None, look_every=0.01)
    worker = threading.Thread(target=loop.run, args=(stopping,), daemon=True)
    worker.start()
    sent = {}

    def first(i):
        account = identifiers.new("user")
        sent[i] = (account, store.send(account=account, matter="new", expected_revision=0, words=f"LOAD-b{i}-0. Invented.",
                                       request=identifiers.new("request"))["matter"])
    threads = [threading.Thread(target=first, args=(i,)) for i in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    deadline = time.monotonic() + 60
    states = {}
    while time.monotonic() < deadline:
        states = {i: store.open(account=a, matter=m) for i, (a, m) in sent.items()}
        if all(one["turn"] in ("done", "paused", "failed") for one in states.values()):
            break
        time.sleep(POLL_SECONDS)
    stopping.set()
    worker.join(30)
    conflicts = dict(getattr(kept._database, "retries", {}))
    _report("REH-1-burst", {"label": "rehearsal, logic only", "conflicts": conflicts,
                            "states": {i: (one["turn"], one.get("code")) for i, one in states.items()}})
    paused = {i: one.get("code") for i, one in states.items() if one["turn"] != "done"}
    assert not paused, f"paused or unfinished under a 12-message burst: {paused}; conflicts {conflicts}"
    assert all([e["whose"] for e in one["entries"]] == ["message", "reply"] for one in states.values())
