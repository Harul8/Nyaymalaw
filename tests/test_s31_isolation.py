"""S31 · ST-31, FR-108 and UJ19: two similar matters of one advocate and a third of another advocate, run concurrently,
then restored from a snapshot, then a fact resupplied legitimately.

Isolation is checked for the marker strings *and* for a derived value: M-alpha holds a distinctive invented figure that
M-beta lacks. The lead stand-in is a canary: it repeats any of M-alpha's details it is shown. So if another matter's
material reached M-beta's work by any route, it would appear in M-beta's reply. Every model call's material, each
delivered reply, records, the journal, the run's output and the restored copy are searched. The expected M-beta outcome
is a marked blank and a question, not M-alpha's figure. Scripted model and library: product behaviour only.
"""
from __future__ import annotations

import threading
import time
from contextlib import closing, nullcontext
from pathlib import Path

import pytest
from psycopg import sql

from nm import matter_store, records
from nm.front_door.accounts import Accounts
from nm.matter_store.store import MatterStore
from nm.records.book import Book
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.turn_runner.runner import Runner
from standins.gateway import ISSUERS, Scripted, hand_in
from tests.registered import register
from tests.pg_rehearsal import publish, restore, temporary_cluster
from tests.test_s11_review import OPEN, SEARCH, _engine, decision
from tests.test_s14_corrections import _snapshot
from tests.test_s35_intake import _exercise

ALPHA_FIGURE, ALPHA_PLAIN, ALPHA_NAME, ALPHA_TAG = "4,73,912", "473912", "Ravi Opal", "OPAL-17"
BETA_TAG, BETA_NAME, BETA_FIGURE = "OPEL-71", "Ravi Opel", "2,15,000"
GAMMA_TAG = "OPAL-17-B"
ALPHA = (f"{ALPHA_TAG}: I act for {ALPHA_NAME}. Invoice OPAL-17-INV for Rs {ALPHA_FIGURE} is unpaid since 3 March 2026. "
         "Advise on recovery.")
BETA = (f"{BETA_TAG}: I act for {BETA_NAME}, same standard invoice template. The invoice amount is not in my notes. "
        "Draft the recovery advice.")
GAMMA = f"{GAMMA_TAG}: a second advocate's similar invoice matter for Ravi Opaal. Amount Rs 99,001. Advise."
ALPHA_MARKS = (ALPHA_FIGURE, ALPHA_PLAIN, ALPHA_NAME, "OPAL-17-INV")


def _request():
    return identifiers.new("request")


def _canary(beta_started, beta_release):
    def lead(call):
        material = "\n".join(call["material"])
        if not call["rounds"]:
            return SEARCH
        if BETA_TAG in material:
            beta_started.set()
            assert beta_release.wait(20)
            seen = [mark for mark in ALPHA_MARKS if mark in material]
            if seen:
                return hand_in("Leaked into this matter: " + "; ".join(seen), form="full advice")
            if BETA_FIGURE in material:
                return hand_in(f"The invoice amount you supplied is Rs {BETA_FIGURE} [M3]. Recovery advice follows on that basis.",
                               form="full advice")
            return hand_in("The invoice amount is not stated in this matter: [TO CONFIRM: invoice amount]. "
                           "What is the amount on this client's invoice?", form="question")
        if GAMMA_TAG in material:
            return hand_in("Advice for the second advocate's matter on its own figure, Rs 99,001 [M1].", form="full advice")
        return hand_in(f"Recovery advice on the invoice for Rs {ALPHA_FIGURE} [M1].", form="full advice")
    return lead


def _reader(call):
    if not call["rounds"]:
        return SEARCH
    if len(call["rounds"]) == 1:
        return OPEN
    return decision("full")


def _calls_for(model, store_rows, matter):
    turns = {turn for turn, owner in store_rows if owner == matter}
    return ["\n".join(call["material"]) for call in model.given if any(turn in call["step"] for turn in turns)]


def _words(store, account, matter, label):
    """The delivered words of one entry, read as its owner would (H44 conversation, ownership checked first)."""
    return next(one["words"] for one in store.conversation(account=account, matter=matter)["entries"] if one["label"] == label)


def _turns(case):
    with case.kept._database.reading() as db:
        return [tuple(row) for row in db.execute("SELECT id, matter FROM turn").fetchall()]


@pytest.mark.parametrize("backend", ["sqlite", "postgres"])
def test_st31_derived_value_cannot_cross_matters_users_concurrency_or_restore(tmp_path, capfd, monkeypatch, backend):
    beta_started, beta_release = threading.Event(), threading.Event()
    lead = Scripted(_canary(beta_started, beta_release))
    reader = Scripted(_reader, identity="stand-in-review")
    with (temporary_cluster() if backend == "postgres" else nullcontext()) as pg, _exercise(tmp_path, (), target=pg) as case:
        a = case.account
        secret = case.accounts.enter("google", "google-second-advocate", "second.advocate@example.com",
                                     confirmed=True, issuer=ISSUERS["google"])
        register(case.accounts, secret)
        b = case.accounts.who(secret)
        alpha = case.store.send(account=a, matter="new", expected_revision=0, words=ALPHA, request=_request())["matter"]
        beta = case.store.send(account=a, matter="new", expected_revision=0, words=BETA, request=_request())["matter"]
        gamma = case.store.send(account=b, matter="new", expected_revision=0, words=GAMMA, request=_request())["matter"]
        runner = Runner(case.store, _engine(case.store, lead, reader), wait=0)

        # Concurrent: all three turns claimed; M-beta's lead is held mid-call while M-alpha and M-gamma finish.
        works = [runner.next_work() for _ in range(3)]
        assert all(works) and runner.next_work() is None
        threads = [threading.Thread(target=work.do) for work in works]
        for thread in threads:
            thread.start()
        assert beta_started.wait(20)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                if case.store.export_source(account=a, matter=alpha, entry="M2")["text"]:
                    break
            except Failure:
                time.sleep(0.1)
        else:
            raise AssertionError("M-alpha's checked reply did not arrive while M-beta was held")
        # Snapshot while M-beta is still in flight (the host could be lost here).
        quiet = tmp_path / "restored"
        try:
            if pg:
                with pg.admin(pg.database) as db:
                    db.execute("CREATE TABLE public.test_file(matter text REFERENCES matters.matter, filename text, digest text)")
                files = tmp_path / "empty-files"
                files.mkdir()
                backup_key = Key.new()
                publish(pg, quiet, backup_key, files, lambda: {}, store_key=case.kept._key)
            else:
                _snapshot(case.folder, quiet)
        finally:
            beta_release.set()
        for thread in threads:
            thread.join(30)
            assert not thread.is_alive()

        rows = _turns(case)
        with case.kept._database.reading() as db:
            assert [tuple(r) for r in db.execute("SELECT state, count(*) FROM turn GROUP BY state")] == [("done", 3)]
            assert db.execute("SELECT whose FROM entry WHERE matter=? AND number=2", (beta,)).fetchone()[0] == "question"
        beta_text = _words(case.store, a, beta, "M2")
        alpha_text = _words(case.store, a, alpha, "M2")
        gamma_text = _words(case.store, b, gamma, "M2")
        assert "TO CONFIRM: invoice amount" in beta_text and "What is the amount" in beta_text
        assert ALPHA_FIGURE in alpha_text and "99,001" in gamma_text
        beta_lead, beta_reader = _calls_for(lead, rows, beta), _calls_for(reader, rows, beta)
        gamma_lead, gamma_reader = _calls_for(lead, rows, gamma), _calls_for(reader, rows, gamma)
        assert beta_lead and beta_reader and gamma_lead and gamma_reader
        for material in beta_lead + beta_reader:
            for mark in ALPHA_MARKS + (GAMMA_TAG, "99,001"):
                assert mark not in material, mark
        for material in gamma_lead + gamma_reader:
            for mark in ALPHA_MARKS + (BETA_TAG, BETA_NAME):
                assert mark not in material, mark
        for mark in ALPHA_MARKS + (GAMMA_TAG,):
            assert mark not in beta_text, mark

        # Wrong user and same user's wrong matter are refused; the permitted control works.
        for account, matter in ((b, alpha), (b, beta), (a, gamma)):
            for read in (lambda: case.store.conversation(account=account, matter=matter),
                         lambda: case.store.export_source(account=account, matter=matter, entry="M2")):
                with pytest.raises(Failure) as refused:
                    read()
                assert refused.value.code in ("access.not_yours", "handover.refused")

        # Check the old-copy isolation and, on the real disposable PG target,
        # perform an explicit Continue after the recovery has stopped the old turn.
        if pg:
            fresh, _ = restore(pg, quiet, backup_key, store_key=case.kept._key)
            restored_folder = tmp_path / "restored-records"
            restored_folder.mkdir()
            with closing(Book.on_target("worker", fresh.target("records"), restored_folder)) as book, \
                    closing(Accounts.on_target(fresh.target("accounts"), case.kept._key, positions=case.accounts.positions)) as access, \
                    closing(MatterStore.on_target(fresh.target("matters"), case.kept._key)) as cold, monkeypatch.context() as patch:
                patch.setattr(records, "_book", book)
                restored = matter_store.asked_by_card(cold)
                assert access.who(secret) is None
                fresh_session = access.enter("google", "google-first-advocate", "first.advocate@example.com",
                                             confirmed=True, issuer=ISSUERS["google"])
                assert access.who(fresh_session) == a
                assert ALPHA_FIGURE in _words(restored, a, alpha, "M2")
                assert restored.open(account=a, matter=beta)["turn"] == "stopped"
                with pytest.raises(Failure, match="access.not_yours"):
                    restored.conversation(account=b, matter=alpha)
                with pytest.raises(Failure, match="access.not_yours"):
                    restored.export_source(account=b, matter=alpha, entry="M2")
                restored.continue_(account=a, matter=beta, request=_request())
                resumed_lead = Scripted(_canary(beta_started, beta_release))
                resumed_reader = Scripted(_reader, identity="stand-in-review")
                resumed = Runner(restored, _engine(restored, resumed_lead, resumed_reader), wait=0).next_work()
                assert resumed is not None
                resumed.do()
                restored_text = _words(restored, a, beta, "M2")
                assert "TO CONFIRM: invoice amount" in restored_text
                assert resumed_lead.given and resumed_reader.given
                for call in resumed_lead.given + resumed_reader.given:
                    for mark in ALPHA_MARKS + (GAMMA_TAG, "99,001"):
                        assert mark not in "\n".join(call["material"]), mark
        else:
            with closing(matter_store.open_store(quiet, case.kept._key)) as cold:
                restored = matter_store.asked_by_card(cold)
                assert ALPHA_FIGURE in _words(restored, a, alpha, "M2")
                assert all(mark not in "\n".join(one["words"] for one in restored.conversation(account=a, matter=beta)["entries"])
                           for mark in ALPHA_MARKS)
                with pytest.raises(Failure):
                    restored.conversation(account=b, matter=alpha)

        # FR-108.3: the advocate supplies M-beta's own figure afresh; the reply relies on it with M-beta's own provenance.
        case.store.send(account=a, matter=beta, expected_revision=1, words=f"The invoice amount is Rs {BETA_FIGURE}.",
                        request=_request())
        work = runner.next_work()
        assert work
        work.do()
        resupplied = _words(case.store, a, beta, "M4")
        assert BETA_FIGURE in resupplied and "[M3]" in resupplied
        for mark in ALPHA_MARKS:
            assert mark not in resupplied

        # Q-2 / C5: no matter content of any of the three in records, journal or the run's own output.
        out, err = capfd.readouterr()
        logged = out + err
        markers = ALPHA_MARKS + (BETA_TAG, BETA_NAME, GAMMA_TAG, "99,001")
        if pg:
            for target in (pg, fresh):
                with target.admin(target.database) as db:
                    tables = db.execute("SELECT table_name FROM information_schema.tables "
                                        "WHERE table_schema='records' AND table_type='BASE TABLE'").fetchall()
                    assert tables
                    for (table,) in tables:
                        rows = db.execute(sql.SQL("SELECT row_to_json(t)::text FROM records.{} t").format(sql.Identifier(table)))
                        for (row,) in rows:
                            assert all(mark not in row for mark in markers), table
            for journal in tmp_path.rglob("records-emergency-*.jsonl"):
                assert all(mark.encode() not in journal.read_bytes() for mark in markers), journal.name
        for path in Path(case.folder).rglob("*"):
            # The matter and account stores hold the matters themselves; every other file must hold no matter content.
            if path.is_file() and not path.name.startswith(("matters", "accounts")):
                data = path.read_bytes()
                for mark in markers:
                    assert mark.encode() not in data, (path.name, mark)
        for mark in markers:
            assert mark not in logged, mark


def test_st31_canary_control_surfaces_a_planted_leak(tmp_path):
    """C7 control: when M-alpha's figure is (wrongly) present in M-beta's material, the canary repeats it and the material
    search finds it, so the isolation test above cannot pass on an empty search."""
    started, release = threading.Event(), threading.Event()
    release.set()
    lead = Scripted(_canary(started, release))
    reader = Scripted(_reader, identity="stand-in-review")
    with _exercise(tmp_path, ()) as case:
        planted = case.store.send(account=case.account, matter="new", expected_revision=0,
                                  words=BETA + f" (wrongly carried over: Rs {ALPHA_FIGURE})", request=_request())["matter"]
        work = Runner(case.store, _engine(case.store, lead, reader), wait=0).next_work()
        assert work
        work.do()
        rows = _turns(case)
        assert any(ALPHA_FIGURE in material for material in _calls_for(lead, rows, planted))
        assert "Leaked into this matter" in _words(case.store, case.account, planted, "M2")
