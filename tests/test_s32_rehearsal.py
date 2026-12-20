"""S32 rehearsal, logic only (REH-1 load, REH-2 recovery on a simulated clock, REH-8 fallback deletion).

Not qualification. A rehearsal passes no S32 clause; it gives local component observations of the queue, the rotation,
the ledger and the locked deletion list on a disposable store, with a scripted model and a synthetic route. Scale is 1:5 of
the target workload (10 accounts, burst to 12, against 50 and a burst to 60). Actual target, heavy run, destination,
costs, thresholds and elapsed recovery stay pending (P-TARGET, P-HEAVY, P-DEST, P-PAID, P-THRESHOLDS, lead time).
"""
from __future__ import annotations

import json
import os
import re
import statistics
import sys
import threading
import time
from contextlib import closing
from types import SimpleNamespace
from datetime import timedelta
from pathlib import Path

import psycopg
import pytest

from nm import matter_store, records
from nm.front_door.accounts import Accounts
from nm.matter_store.store import MatterStore
from nm.records.book import Book
from nm.shared import clock, identifiers, rehearsal
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.turn_runner.loop import TURNS_AT_ONCE, Loop
from nm.turn_runner.runner import Runner
from standins import matter_store as standin_store
from standins.gateway import Scripted, hand_in
from standins.gateway import ISSUERS
from tests.pg_rehearsal import publish, restore
from tests.s32_contention import contention  # noqa: F401  (pytest fixture)
from tests.test_s11_review import OPEN, SEARCH, _engine, decision
from tests.test_programs import a_free_port, gone
from tests.test_s40_postgres import (EMAIL, MARKER, _attach, _target_healthy, _target_process,
                                     claims, cluster, target)  # noqa: F401 (pytest fixtures)

CALL_SECONDS = 0.05
# A person's page waits on a stream; the generator samples each matter five times a second.
POLL_SECONDS = 0.2


class Ledger:
    """Independent of NM: what the load generator sent and saw, kept outside the store."""

    def __init__(self):
        self.lock = threading.Lock()
        self.sent, self.active, self.peak, self.calls, self.paused = {}, 0, 0, 0, []
        self.refused, self.resent, self.continued = [], 0, []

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
            # A matter's material holds its earlier messages and replies too: answer the newest message, the one with the
            # highest number. Message tags end with a full stop; tags quoted in replies do not.
            tag = max((word for word in material.split() if word.startswith("LOAD-") and word.endswith(".")),
                      key=lambda word: int(word.rstrip(".").rsplit("-", 1)[1]))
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


@pytest.mark.parametrize("repeat", [1, 2, 3])
def test_reh1_load_rotation_ledger_and_fair_wait_at_one_fifth_scale(contention, pg_stores, tmp_path, monkeypatch, repeat):
    monkeypatch.setenv("NM_P6_REPORT", str(tmp_path))
    kept = standin_store.make()
    store = matter_store.asked_by_card(kept)
    ledger = Ledger()
    pause_kinds, plain_set = {}, store.set

    def set_and_note(**given):
        # The worker pauses inside its handler, so the error being handled is the reason for the pause.
        if given.get("state") == "paused":
            pause_kinds[given["turn"]] = getattr(sys.exc_info()[1], "kind", None)
        return plain_set(**given)
    store.set = set_and_note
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
            # As the page does (owner decision D1): a send refused as busy goes again with the same request, twice at most.
            request = identifiers.new("request")
            for pause in (*PAGE_RESEND_SECONDS, None):
                try:
                    sent = store.send(account=account, matter=matter, expected_revision=revision,
                                      words=f"{tag}. Invented question {j}.", request=request)
                    break
                except Failure as error:
                    if error.code != "store.busy" or pause is None:
                        with ledger.lock:
                            ledger.refused.append((tag, error.code, error.kind))
                        return
                    with ledger.lock:
                        ledger.resent += 1
                    time.sleep(pause)
            matter = sent["matter"]
            ledger.note_sent(account, matter, tag)
            # Wait for this matter's reply before the next message (a person reads before writing again).
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                opened = store.open(account=account, matter=matter)
                if opened["turn"] == "paused" and tag not in ledger.continued:
                    with kept._database.reading() as db:
                        turn = db.execute("SELECT id FROM turn WHERE matter = ? AND state = 'paused'", (matter,)).fetchone()
                    if turn and pause_kinds.get(turn[0]) == "AnswerNotSaved":
                        # Owner decision D3: a clash lost a paid answer and the turn waits for the advocate. The advocate
                        # presses Continue once, as a person would; it is counted, not hidden.
                        ledger.continued.append(tag)
                        store.continue_(account=account, matter=matter, request=identifiers.new("request"))
                        time.sleep(POLL_SECONDS)
                        continue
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
    with contention.sampling_sessions(pg_stores.cluster, kept._database._target.database):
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

    found = contention.summary()
    print(f"REH-1-load-{repeat}-contention", json.dumps({**found, "returns": dict(runner.returned),
                                                       "pause_kinds": pause_kinds, "continued": ledger.continued,
                                                       "resent": ledger.resent, "refused": ledger.refused}, default=str))
    assert not ledger.refused, f"messages refused after the page's resends: {ledger.refused}"
    assert not ledger.paused, f"turns paused under the burst instead of waiting their turn: {ledger.paused}"
    # D5-R1 (FX-19): no clash at all, and no send refused as busy at any try, the first included.
    assert found["conflicts_total"] == 0, f"D5: NM's writes take turns and never clash {found}"
    assert ledger.resent == 0, f"sends refused as busy at their first try: {ledger.resent}"
    # D5-R2 (FX-19, review S3 and S7): the return layer and Continue must not hide a broken write turn. No lost paid answer
    # was continued, no turn went back in line, no write-turn wait ran out, no write ran out of tries, no write-turn
    # connection was opened again.
    _nothing_hidden(found, runner.returned, ledger.continued)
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
        "sent": len(ledger.sent), "resent_after_busy": ledger.resent, "continued_after_lost_answer": ledger.continued,
        "lead_calls": ledger.calls, "peak_concurrent_lead_calls": ledger.peak,
        "elapsed_seconds": round(elapsed, 2), "service_rate_per_second": round(len(ledger.sent) / elapsed, 2),
        "wait_seconds": {"median": round(statistics.median(waits), 3), "max": round(max(waits), 3)},
        "per_account_mean_wait": {k: round(v, 3) for k, v in means.items()},
        "fairness_max_over_min_mean": round(max(means.values()) / max(min(means.values()), 1e-6), 2),
        "write_turns": found["write_turns"], "sends": found["sends"], "sessions": found["sessions"],
        "measured": found["measured"], "conflicts_total": found["conflicts_total"],
    })
    # Fairness at rehearsal scale: no account's mean wait is far beyond another's (owner thresholds pending, P-THRESHOLDS).
    assert max(means.values()) <= 10 * max(min(means.values()), CALL_SECONDS)


#: The page's own resend schedule for a send it could not confirm (nm.js FIRST_TRY, doubled; SEND_TRIES = 3). Owner decision D1.
PAGE_RESEND_SECONDS = (2.0, 4.0)
BURST = 12


def _tagged_lead(call):
    """Answers only for the tag it was given, so a reply placed in the wrong matter is visible."""
    if not call["rounds"]:
        return SEARCH
    tag = next(word for word in "\n".join(call["material"]).split() if word.startswith("LOAD-"))
    return hand_in(f"Reply for {tag.rstrip('.')} only.", form="short answer")


def _tagged_reader(call):
    return SEARCH if not call["rounds"] else OPEN if len(call["rounds"]) == 1 else decision("full")


def _burst(contention, pg_stores, monkeypatch, tmp_path, setting, repeat, *, one_thread=False, turns=True):
    """Twelve accounts send their first message at once (the REH-1 burst), and the worker answers them."""
    monkeypatch.setenv("NM_P6_REPORT", str(tmp_path))
    kept = standin_store.make()
    if not turns:
        kept._database.write_turns = False  # a wrong control only
    store = matter_store.asked_by_card(kept)
    lead = Scripted(_tagged_lead)
    reader = Scripted(_tagged_reader, identity="stand-in-review")
    # Which failure each pause came from: the worker pauses inside its handler, so the error being handled is the reason.
    pause_kinds, plain_set = {}, store.set

    def set_and_note(**given):
        if given.get("state") == "paused":
            reason = sys.exc_info()[1]
            pause_kinds[given["turn"]] = getattr(reason, "kind", None)
        return plain_set(**given)
    store.set = set_and_note
    if setting == "harness":
        runner = Runner(store, _engine(store, lead, reader), wait=0)
        loop = Loop(runner.next_work, say=lambda words: None, look_every=0.01)
    else:  # as nm/worker.py wires them
        runner = Runner(store, _engine(store, lead, reader))
        loop = Loop(runner.next_work, say=lambda words: None)
    stopping = threading.Event()
    worker = threading.Thread(target=loop.run, args=(stopping,), daemon=True)
    worker.start()
    offered, admitted, refusals, lock = {}, {}, [], threading.Lock()
    # D5-R2 (FX-19, review S8): the twelve senders start together, so the guard measures the store and not thread start-up.
    together = None if one_thread else threading.Barrier(BURST)

    def first(i):
        account, request, tag = identifiers.new("user"), identifiers.new("request"), f"LOAD-b{i}-{repeat}"
        with lock:
            offered[tag] = account
        if together is not None:
            together.wait(10)
        for wait in (0.0, *PAGE_RESEND_SECONDS):
            time.sleep(wait)
            try:
                sent = store.send(account=account, matter="new", expected_revision=0, words=f"{tag}. Invented question.",
                                  request=request)
            except Failure as error:
                with lock:
                    refusals.append((tag, error.code, error.kind))
                if error.code != "store.busy":
                    return
                continue
            with lock:
                admitted[tag] = (account, sent["matter"])
            return
    if one_thread:  # a wrong control: the same sends, one after another from one thread
        threads = [threading.Thread(target=lambda: [first(i) for i in range(BURST)])]
    else:
        threads = [threading.Thread(target=first, args=(i,)) for i in range(BURST)]
    states = {}
    with contention.sampling_sessions(pg_stores.cluster, kept._database._target.database):
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30 * (BURST if one_thread else 1))
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            states = {tag: store.open(account=a, matter=m) for tag, (a, m) in admitted.items()}
            if all(one["turn"] in ("done", "paused", "failed") for one in states.values()):
                break
            time.sleep(POLL_SECONDS)
    stopping.set()
    kept.stop_waiting()
    worker.join(40)
    returned = dict(getattr(runner, "returned", {}))
    return SimpleNamespace(kept=kept, store=store, found=contention.summary(), offered=offered, admitted=admitted,
                           refusals=refusals, states=states, pause_kinds=pause_kinds, returned=returned)


def _nothing_hidden(found, returned, lost_paid_answers):
    """D5-R2 (FX-19, independent review S3 and S7): what the return layer, the page's resend or Continue could otherwise hide."""
    turns = found["write_turns"]
    hidden = {"lost paid answers": list(lost_paid_answers), "turns returned to the line": sum(dict(returned).values()),
              "write-turn waits that ran out": turns["ran_out"], "writes out of tries": found["exhausted"],
              "write-turn connections opened again": turns["reconnects"]}
    assert not any(hidden.values()), f"D5: nothing may be hidden behind a retry {hidden}"


def _inconclusive(found):
    """D5-R1, FX-19: why a burst did not show its sends arriving at the store at once, or None when it did."""
    turns, sends = found["write_turns"], found["sends"]
    if turns["deepest"] < 2 or sends["queued"] < BURST // 2 or sends["in_store_at_once"] < BURST // 2:
        return (f"inconclusive: deepest queue {turns['deepest']}, sends that queued {sends['queued']} of {sends['writes']}, "
                f"most sends in the store at once {sends['in_store_at_once']}")
    return None


@pytest.mark.parametrize("repeat", [1, 2, 3])
@pytest.mark.parametrize("setting", ["harness", "production"])
def test_reh1_burst_of_first_messages_never_pauses_on_a_transient_store_conflict(contention, pg_stores, tmp_path, monkeypatch,
                                                                                setting, repeat):
    """Reproducer (20 Dec 2026), amended after independent review (F-REH1-fix-expected.md, FX-1, FX-2, finding 3).

    Twelve accounts send their first message at once; four places, two per account. Each send that the store refuses as busy
    is resent with the same request, on the page's own schedule (owner decision D1). Expected: all twelve offered messages are
    admitted exactly once; every turn ends done with [message, its own reply]; none paused or failed; contention was actually
    present (a repeat without conflicts is inconclusive). Observed on the unfixed base: 60-96 conflicts (40001), 2-7 of the
    accepted turns paused with store.busy, 0-3 sends refused.

    Amended by owner decision D5 (20 Dec 2026, FX-19): NM's writes take turns, so the writes no longer clash and contention
    shows as writes that queued for their turn. A repeat in which no write queued is inconclusive.

    Amended after independent review (D5-R1, FX-19): the guard uses the store's own counters, and the run also asserts no
    clash at all and no send refused as busy at any try, the first included."""
    run = _burst(contention, pg_stores, monkeypatch, tmp_path, setting, repeat)
    kept, store, found, offered, admitted = run.kept, run.store, run.found, run.offered, run.admitted
    refusals, states, pause_kinds, returned = run.refusals, run.states, run.pause_kinds, run.returned
    _report(f"REH-1-burst-{setting}-{repeat}", {
        "label": "rehearsal, logic only; passes no S32 clause", "backend": "PostgreSQL 17.12 (test cluster)", "setting": setting,
        "offered": len(offered), "admitted": len(admitted), "refusals": refusals, **found,
        "returns_per_turn_max": max(returned.values(), default=0), "returns_total": sum(returned.values()),
        "paused_lost_paid_answer": sorted(turn for turn, kind in pause_kinds.items() if kind == "AnswerNotSaved"),
        "states": {tag: (one["turn"], one.get("code")) for tag, one in states.items()}})
    assert len(offered) == BURST
    # D5 (FX-19): the earlier guard required conflicts_total > 0; with writes taking turns, contention is writes that queued.
    # D5-R1 (FX-19) supersedes the D5 guard `found["turns"]["queued"] > 0`, which one waiting write could satisfy.
    assert not _inconclusive(found), f"{_inconclusive(found)} {found}"
    assert found["conflicts_total"] == 0, f"D5: NM's writes take turns and never clash {found}"
    assert not refusals, f"no send refused as busy at any try, the first included: {refusals}"
    assert sorted(admitted) == sorted(offered), f"offered but never admitted after the page's resends: {refusals}"
    lost = sorted(turn for turn, kind in pause_kinds.items() if kind == "AnswerNotSaved")
    _nothing_hidden(found, returned, lost)
    # Owner decision D3: a clash that loses a paid answer pauses for the advocate's Continue. It is counted, not hidden; any
    # other pause, and any turn left unfinished, fails.
    decided = {tag for tag, (a, m) in admitted.items()
               if states[tag]["turn"] == "paused" and pause_kinds.get(_turn_of(kept, m)) == "AnswerNotSaved"}
    paused = {tag: one.get("code") for tag, one in states.items() if one["turn"] != "done" and tag not in decided}
    assert not paused, f"paused or unfinished under a {BURST}-message burst: {paused}; {found}"
    for tag, (account, matter) in admitted.items():
        if tag in decided:
            continue
        entries = store.conversation(account=account, matter=matter)["entries"]
        assert [one["whose"] for one in entries] == ["message", "reply"], (tag, entries)
        assert entries[0]["words"].startswith(tag + ".") and f"Reply for {tag} only." in entries[1]["words"], (tag, entries)

@pytest.mark.parametrize("control", ["one sender thread", "write turns off"])
def test_reh1_burst_guards_catch_their_wrong_controls(contention, pg_stores, tmp_path, monkeypatch, control):
    """D5-R1, FX-19: the same burst sent from one thread is called inconclusive; with write turns off the burst clashes, which
    the zero-conflict assertion would catch."""
    run = _burst(contention, pg_stores, monkeypatch, tmp_path, "harness", 1, one_thread=control == "one sender thread",
                 turns=control != "write turns off")
    print("REH-1 burst wrong control", control, json.dumps(run.found, default=str))
    if control == "one sender thread":
        assert _inconclusive(run.found), "the guard calls a burst from one thread inconclusive"
    else:
        assert run.found["conflicts_total"] > 0, "the zero-conflict assertion catches writes that do not take turns"


def _turn_of(kept, matter):
    with kept._database.reading() as db:
        return db.execute("SELECT id FROM turn WHERE matter = ?", (matter,)).fetchone()[0]


def test_reh2_local_cutoff_loss_recovery_clock_and_independent_receipt(target, tmp_path, monkeypatch):
    """A local R1 logic rehearsal using a real sealed PostgreSQL checkpoint and fresh admitted store."""
    cluster, key, accounts, kept, _, body, receipt, old_session = target
    monkeypatch.setenv("NM_P6_REPORT", str(tmp_path))
    owner, matter = body["account"], receipt["matter"]
    files, package, backup_key = tmp_path / "files", tmp_path / "cutoff", Key.new()
    _attach(cluster, files, key, matter)
    expected = {"body": body.copy(), "receipt": receipt.copy(), "original": MARKER}
    # The observer's independent accepted-receipt ledger stays outside the
    # package, never in the store being measured.
    port = a_free_port()
    source = Path(__file__).resolve().parents[1]
    web = _target_process(cluster, tmp_path / "source", port, "web server", source)
    try:
        assert _target_healthy(port) and web.poll() is None
        with cluster.admin(cluster.database) as db:
            rows = db.execute("SELECT number,answer FROM matters.request WHERE account=%s AND number=%s AND card='H3 send'",
                              (owner, body["request"])).fetchall()
            assert len(rows) == 1 and rows[0][0] == body["request"]
            assert json.loads(rows[0][1])["result"] == expected["receipt"]
            web_run, = db.execute("SELECT event FROM records.event WHERE part='web server' AND step='run' AND edge='start'").fetchall()
        cutoff = clock.now()
        with clock.set_to(cutoff):
            publish(cluster, package, backup_key, files, lambda: {}, store_key=key)
        assert web.poll() is None and _target_healthy(port)
        killed_at = clock.now()
        began = time.monotonic()
        web.kill()
        _, log = web.communicate(timeout=10)
        # As in the existing launcher-kill test, allow the venv redirector's
        # server listener a bounded interval to disappear. Measure that wait.
        deadline = time.monotonic() + 15
        while not gone(port) and time.monotonic() < deadline:
            time.sleep(0.1)
        assert web.returncode != 0 and gone(port)
        # The Windows venv launcher may have a different PID from Python
        # running the server. Kill only our Popen, not a PID read from a log.
        loaded = re.search(r"web server: Target rehearsal pid=(\d+) database=" + re.escape(cluster.database)
                           + r" build=" + rehearsal.build_id(source) + r"$", log, re.MULTILINE)
        assert loaded is not None
        server_pid = int(loaded.group(1))
        assert "web server: started" in log and "web server: ended" not in log
        kill_confirmation = time.monotonic() - began
        with cluster.admin(cluster.database) as db:
            assert db.execute("SELECT event FROM records.event WHERE event=%s AND edge='end'",
                              (web_run[0],)).fetchone() is None
    finally:
        if web.poll() is None:
            web.kill()
            web.communicate(timeout=10)
    # The sacrificial source database remains allocated for forensic evidence,
    # but this rehearsal denies all new connections before restoring the local
    # package. This does not represent the loss of a physical host.
    accounts.close()
    kept.close()
    records._book.close()
    with cluster.admin() as db:
        db.execute(f"ALTER DATABASE {cluster.database} ALLOW_CONNECTIONS false")
    with pytest.raises(psycopg.OperationalError):
        with closing(cluster.target("matters").connect()):
            pytest.fail("the original source unexpectedly accepted a connection")
    sealed = json.loads(backup_key.unlock(package.read_bytes(), "synthetic-checkpoint"))
    assert clock.read(sealed["cutoff"]) == cutoff
    # Inject a hypothetical loss two hours later. The source is excluded from
    # all verification after this point. Only the eligible package survives
    # in this rehearsal, with the independently held key and positions.
    loss = cutoff + timedelta(hours=2)
    recovered_book = tmp_path / "restored-book"
    recovered_book.mkdir()
    with clock.set_to(loss):
        with pytest.raises(Failure, match="store.key_missing"):
            restore(cluster, package, Key.new(), store_key=key)
        recovered, inventory = restore(cluster, package, backup_key, store_key=key)
        assert recovered.database != cluster.database and inventory["accounts.session"][0] == 0
        with closing(Book.on_target("worker", recovered.target("records"), recovered_book)) as book, \
                closing(Accounts.on_target(recovered.target("accounts"), key, anyone=True, claims=claims,
                                           positions=accounts.positions)) as access, \
                closing(MatterStore.on_target(recovered.target("matters"), key)) as restored, monkeypatch.context() as patch:
            patch.setattr(records, "_book", book)
            store = matter_store.asked_by_card(restored)
            assert access.who(old_session) is None
            fresh = access.enter("google", "synthetic-owner", EMAIL, confirmed=True, issuer=ISSUERS["google"])
            assert access.who(fresh) == owner
            assert store.send(**expected["body"]) == expected["receipt"]
            with pytest.raises(Failure, match="handover.refused"):
                store.send(**(expected["body"] | {"words": "A different operation."}))
            page = store.conversation(account=owner, matter=matter)
            assert [entry["words"] for entry in page["entries"]] == [expected["original"]]
            assert store.open(account=owner, matter=matter)["turn"] == "stopped"
            assert not store.waiting()["turns"], "an old queue must wait for a person's Continue"
            store.continue_(account=owner, matter=matter, request=identifiers.new("request"))
            engine = _engine(store, Scripted(lambda _: hand_in("Invented recovered administrative result.")),
                             Scripted(lambda _: decision("neutral"), identity="stand-in-review"))
            runner = Runner(store, engine, wait=0)
            work = runner.next_work()
            assert work is not None
            work.do()
            reply = store.conversation(account=owner, matter=matter)["entries"]
            assert [entry["whose"] for entry in reply] == ["message", "reply"]
            assert store.open(account=owner, matter=matter)["turn"] == "done" and runner.next_work() is None
            # Obtain a new independent local checkpoint before stopping this
            # measurement. This is only a subset of operational service S.
            observed = time.monotonic() - began
            recovered_files = tmp_path / "recovered-files"
            recovered_files.mkdir()
            (recovered_files / "paper").write_bytes((tmp_path / (recovered.database + "-paper")).read_bytes())
            with clock.set_to(loss + timedelta(seconds=observed)):
                publish(recovered, tmp_path / "next-cutoff", backup_key, recovered_files, lambda: {}, store_key=key)
    elapsed = time.monotonic() - began
    local_service = loss + timedelta(seconds=elapsed)
    _report("REH-2-local", {"label": "rehearsal, logic only; no operational qualification",
                           "cutoff": clock.written(cutoff), "simulated_loss": clock.written(loss),
                           "projected_local_service": clock.written(local_service),
                           "L_minus_C_simulated_seconds": (loss - cutoff).total_seconds(),
                           "owned_web_launcher_killed": True, "owned_web_launcher_pid": web.pid,
                           "observed_web_server_pid": server_pid, "web_listener_gone": True,
                           "source_web_run_end_absent": True,
                           "actual_kill_at": clock.written(killed_at),
                           "actual_cutoff_to_kill_seconds": round((killed_at - cutoff).total_seconds(), 6),
                           "actual_kill_confirmed_seconds": round(kill_confirmation, 6),
                           "original_source_connections_refused": True,
                           "local_restore_observation_seconds": round(elapsed, 6),
                           "original_receipt_reconciled": True, "old_session_refused": True,
                           "checked_reply_once": True, "second_checkpoint_written": True,
                           "operational_clock_uncertainty_and_S_pending": True})
