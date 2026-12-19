"""S1, H34. Challenge the receipt independently of the primary writer."""
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from datetime import datetime, timedelta
from threading import Event

import pytest

from nm import program, records
from nm.records.book import Book
from nm.records.journal import Journal
from nm.shared import clock, identifiers
from nm.shared.failures import Failure

LEAP = datetime(2024, 2, 29, 9, 8, 7, 123456, tzinfo=clock.INDIA)
CUTOFF = LEAP.replace(year=2025, day=28)


@pytest.fixture
def setup(folder):
    book = Book.in_folder("worker", folder.path)
    try:
        yield book, folder.path / "records-emergency-worker.jsonl", folder
    finally:
        book.close()


def emit(book, event=None, **extra):
    return book.event(event=event or identifiers.new("event"), edge="end", belongs_to=book.run,
                      step="run", part="worker", outcome="done", **extra)


def unavailable(*args):
    raise Failure("store.write_failed")


def events(path):
    if isinstance(path, Path):  # The S1 envelope fixture observes its source file directly.
        with closing(sqlite3.connect(path)) as db:
            return db.execute("SELECT event, at FROM event ORDER BY rowid").fetchall()
    return [(row["event"], row["at"]) for row in path.rows("event")]


def test_h34_does_not_echo_a_private_key_or_accept_p1_directly(setup):
    book, journal, path = setup
    for given in ({"ConfidentialMarker": 1}, {"part": "web page"}):
        fields = dict(event=identifiers.new("event"), edge="end", belongs_to=book.run,
                      step="run", part="worker", outcome="done")
        with pytest.raises(Failure, match="handover.refused") as caught:
            book.event(**(fields | given))
        assert "ConfidentialMarker" not in repr(vars(caught.value))
    assert not events(path) and not journal.exists()
    emit(book)
    assert len(events(path)) == 1


def test_h35_never_authorises_with_only_an_emergency_record(setup, monkeypatch):
    book, _, _ = setup
    with monkeypatch.context() as patch:
        patch.setattr(book._database, "write", unavailable)
        with pytest.raises(Failure, match="records.unwritable"):
            book.outgoing(belongs_to=book.run, step="run", processor="openai",
                          material="matter text", size=1, outcome="paused")
    emit(book)


def test_indeterminate_commit_reconciles_the_same_event(setup, monkeypatch, capsys):
    book, journal, path = setup
    write = book._database.write
    def lost_ack(work):
        write(work)
        raise Failure("store.write_failed")

    with clock.set_to(LEAP), monkeypatch.context() as patch:
        event = identifiers.new("event")
        patch.setattr(book._database, "write", lost_ack)
        emit(book, event)
    original = journal.read_bytes()
    assert b"ConfidentialMarker" not in original
    assert "records.unwritable" in capsys.readouterr().err
    for _ in range(2):
        journal.write_bytes(original)
        with clock.set_to(LEAP + timedelta(seconds=1)):
            emit(book)
        assert not journal.exists()
    assert [r for r in events(path) if r[0] == event] == [(event, clock.written(LEAP))]


@pytest.mark.parametrize("committed", [False, True], ids=["primary-busy", "lost-commit-ack"])
def test_startup_confirms_its_original_event_without_a_second_occurrence(setup, monkeypatch, committed):
    book, journal_path, folder = setup
    write = book._database.write
    attempts = []
    with clock.set_to(LEAP):
        event = identifiers.new("event")

    def interrupted(work):
        attempts.append(True)
        if len(attempts) == 1:
            if committed:
                write(work)
            raise Failure("store.busy")
        journal = Journal(journal_path)
        journal.read(clock.now())
        assert not journal.partial and len(journal.rows) == 2
        start = journal.rows[1]
        assert (start["event"], start["edge"], start["at"], start["belongs_to"]) == (
            event, "start", clock.written(LEAP), book.run)
        return write(work)

    with clock.set_to(LEAP + timedelta(seconds=5)), monkeypatch.context() as patch:
        patch.setattr(book._database, "write", interrupted)
        assert book.start_run(event, "worker", Event())
    assert len(attempts) == 2 and not journal_path.exists()
    assert not (book.recovering or book.gap or book.unavailable)
    with clock.set_to(LEAP + timedelta(seconds=10)):
        assert book.start_run(event, "worker", Event())
    rows = folder.rows("event")
    assert [(row["edge"], row["at"], row["belongs_to"]) for row in rows if row["event"] == event] == [
        ("start", clock.written(LEAP), book.run)]
    assert len([row for row in rows if row["code"] == "records.unwritable"]) == 1
    assert not folder.rows("outgoing")


@pytest.mark.parametrize("fault, expected_calls", [
    ("persistent-busy", 3), ("cancel-retry", 1), ("cancel-confirmed", 1), ("cancel-before", 0),
])
def test_startup_distinguishes_confirmed_cancellation_and_unconfirmed_start(setup, monkeypatch, fault, expected_calls):
    book, journal_path, folder = setup
    stopping = Event()
    write = book._database.write
    attempts = []
    if fault == "cancel-before":
        stopping.set()

    def interrupted(work):
        attempts.append(True)
        if fault == "cancel-confirmed":
            write(work)
            stopping.set()
            return
        if fault == "cancel-retry":
            stopping.set()
        raise Failure("store.busy")

    with clock.set_to(LEAP), monkeypatch.context() as patch:
        event = identifiers.new("event")
        patch.setattr(book._database, "write", interrupted)
        assert book.start_run(event, "worker", stopping) is (fault == "cancel-confirmed")
    assert len(attempts) == expected_calls
    rows = folder.rows("event")
    if fault in ("persistent-busy", "cancel-retry"):
        assert not rows and book.recovering and journal_path.exists()
        journal = Journal(journal_path)
        with clock.set_to(LEAP):
            journal.read(clock.now())
        assert not journal.partial and len(journal.rows) == 2
        assert [(row["edge"], row["at"]) for row in journal.rows if row["event"] == event] == [
            ("start", clock.written(LEAP))]
    elif fault == "cancel-confirmed":
        assert not journal_path.exists()
        assert [(row["event"], row["edge"], row["at"]) for row in rows] == [
            (event, "start", clock.written(LEAP))]
    else:
        assert not journal_path.exists() and not rows
    assert not folder.rows("outgoing")


def test_program_cancellation_after_confirmed_start_records_stopped_without_work(folder, monkeypatch):
    start = records.start_run
    tried = []

    def cancel_after_start(event, part, stopping):
        confirmed = start(event, part, stopping)
        assert confirmed
        stopping.set()
        return confirmed

    monkeypatch.setattr(sys, "argv", ["worker", "--data", str(folder.path)])
    monkeypatch.setattr(program.signal, "signal", lambda *_: None)
    monkeypatch.setattr(program.threading, "excepthook", program.threading.excepthook)
    monkeypatch.setattr(records, "_book", records._book)
    monkeypatch.setattr(records, "start_run", cancel_after_start)
    with clock.set_to(LEAP):
        assert program.run("worker", lambda stopping: tried.append(stopping)) == 0
    assert not tried and not folder.rows("outgoing")
    rows = folder.rows("event")
    assert [(row["edge"], row["outcome"], row["at"]) for row in rows] == [
        ("start", None, clock.written(LEAP)), ("end", "stopped", clock.written(LEAP))]
    assert rows[0]["event"] == rows[1]["event"] and rows[0]["belongs_to"] == rows[1]["belongs_to"]


@pytest.mark.parametrize("damage", ["partial", "corrupt"])
def test_damaged_startup_journal_remains_held_after_another_restart(setup, monkeypatch, capsys, damage):
    book, journal_path, folder = setup
    with clock.set_to(LEAP), monkeypatch.context() as patch:
        patch.setattr(book._database, "write", unavailable)
        emit(book)
    evidence = journal_path.read_bytes()
    damaged = evidence + b'{"ConfidentialMarker"' if damage == "partial" else evidence.replace(b'"done"', b'"failed"')
    assert damaged != evidence
    journal_path.write_bytes(damaged)
    for _ in range(2):
        with closing(Book.in_folder("worker", folder.path)) as again, clock.set_to(LEAP + timedelta(seconds=1)):
            with pytest.raises(Failure, match="records.unwritable"):
                again.start_run(identifiers.new("event"), "worker", Event())
            assert again.gap and again.unavailable
        assert journal_path.read_bytes() == damaged and not folder.rows("event") and not folder.rows("outgoing")
    message = capsys.readouterr().err
    assert "gap" in message and "ConfidentialMarker" not in message


@pytest.mark.parametrize("damage", ["changed", "reordered", "removed"])
def test_never_replay_unverified_rows(setup, monkeypatch, damage, capsys):
    book, journal, path = setup
    with monkeypatch.context() as patch:
        patch.setattr(book._database, "write", unavailable)
        emit(book)
        emit(book)
    lines = journal.read_bytes().splitlines(keepends=True)
    if damage == "changed":
        lines[1] = lines[1].replace(b'"done"', b'"failed"')
    elif damage == "reordered":
        lines[1], lines[2] = lines[2], lines[1]
    else:
        del lines[1]
    damaged = b"".join(lines)
    journal.write_bytes(damaged)
    with pytest.raises(Failure, match="records.unwritable"):
        emit(book)
    assert journal.read_bytes() == damaged and events(path) == []
    assert "gap" in capsys.readouterr().err


def test_cut_tail_is_reported_and_does_not_damage_earlier_receipt(setup, monkeypatch, capsys):
    book, journal, path = setup
    event = identifiers.new("event")
    with monkeypatch.context() as patch:
        patch.setattr(book._database, "write", unavailable)
        emit(book, event)
    with journal.open("ab") as stream:
        stream.write(b'{"ConfidentialMarker"')
    emit(book)
    message = capsys.readouterr().err
    assert "gap" in message and "ConfidentialMarker" not in message
    assert sum(row[0] == event for row in events(path)) == 1


def test_no_success_if_both_writers_fail(setup, monkeypatch, capsys):
    book, _, path = setup
    effects = []
    with monkeypatch.context() as patch:
        patch.setattr(book._database, "write", unavailable)
        patch.setattr("os.fsync", lambda fd: (_ for _ in ()).throw(OSError("ConfidentialMarker")))
        with pytest.raises(Failure, match="records.unwritable"):
            with book.step("run", part="worker", bound=1):
                effects.append("started")
    assert not effects and not events(path)
    message = capsys.readouterr().err
    assert "ConfidentialMarker" not in message and "gap" in message
    emit(book)
    assert events(path)


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_replay_uses_original_anniversary(setup, monkeypatch, offset):
    book, journal, path = setup
    with clock.set_to(LEAP), monkeypatch.context() as patch:
        first = identifiers.new("event")
        patch.setattr(book._database, "write", unavailable)
        emit(book, first)
    row = json.loads(journal.read_bytes().splitlines()[-1])
    assert row["deadline"] == clock.written(CUTOFF)
    assert row["sequence"] == 2 and row["checksum"]
    now = CUTOFF + timedelta(microseconds=offset)
    with clock.set_to(now):
        later = identifiers.new("event")
        emit(book, later)
    assert ((first, clock.written(LEAP)) in events(path)) == (offset < 0)
    assert (later, clock.written(now)) in events(path)
    assert not journal.exists()


def test_rollback_holds_until_recovery(setup):
    book, _, path = setup
    with clock.set_to(LEAP):
        emit(book)
    with clock.set_to(LEAP - timedelta(seconds=1)), pytest.raises(Failure, match="records.unwritable"):
        emit(book)
    assert len(events(path)) == 1
    with clock.set_to(LEAP + timedelta(seconds=1)):
        emit(book)
    assert len(events(path)) == 2


@pytest.mark.parametrize("offline", [True, False])
def test_repeating_a_receipt_never_restamps_or_jams_the_journal(setup, monkeypatch, offline):
    book, journal, path = setup
    with monkeypatch.context() as patch:
        if offline:
            patch.setattr(book._database, "write", unavailable)
        with clock.set_to(LEAP):
            event = identifiers.new("event")
            emit(book, event)
        with clock.set_to(LEAP + timedelta(seconds=1)):
            emit(book, event)
            with pytest.raises(Failure, match="records.unwritable"):
                emit(book, event, cost=2)
        if offline:
            assert len(journal.read_bytes().splitlines()) == 2
    with clock.set_to(LEAP + timedelta(seconds=2)):
        emit(book)
        emit(book)
    assert not journal.exists()
    assert [pair for pair in events(path) if pair[0] == event] == [(event, clock.written(LEAP))]


@pytest.mark.parametrize("read_only", [False, True])
def test_restart_does_not_restore_old_time(setup, monkeypatch, read_only):
    book, _, path = setup
    with clock.set_to(LEAP):
        emit(book)
    again = Book.in_folder("worker", path.path)
    try:
        if read_only:
            monkeypatch.setattr(again._database, "write", unavailable)
        with clock.set_to(LEAP - timedelta(seconds=1)), pytest.raises(Failure, match="records.unwritable"):
            emit(again)
        assert again.gap and again.unavailable
        with clock.set_to(LEAP):
            emit(again)
        assert again.gap and not again.unavailable
    finally:
        again.close()


@pytest.mark.parametrize("field,value", [("error", "PrivateMatterMarker"), ("model", "privatemattermarker"),
                                         ("place", "private/matter/file:42 in PrivateName")])
def test_prohibit_submitted_trace_text(setup, field, value):
    book, journal, path = setup
    with pytest.raises(Failure) as caught:
        emit(book, **{field: value})
    assert value not in str(caught.value)
    assert not journal.exists() and not events(path)


def test_full_and_unflushed_receipts_hold_the_effect(setup, monkeypatch):
    book, journal, path = setup
    with monkeypatch.context() as patch:
        patch.setattr(book._database, "write", unavailable)
        emit(book)
        original = journal.read_bytes()
        patch.setattr("nm.records.journal.LIMIT", len(original))
        with pytest.raises(Failure, match="records.unwritable"):
            emit(book)
        assert original == journal.read_bytes() and book.unavailable
    emit(book)
    assert not book.unavailable and not journal.exists() and len(events(path)) == 3


@pytest.mark.parametrize("offline", [True, False])
def test_same_id_at_and_after_cutoff_cannot_recreate_an_occurrence(setup, monkeypatch, offline):
    book, _, path = setup
    with clock.set_to(LEAP), monkeypatch.context() as patch:
        event = identifiers.new("event")
        if offline:
            patch.setattr(book._database, "write", unavailable)
        emit(book, event)
    for offset in (0, 1):
        with clock.set_to(CUTOFF + timedelta(seconds=offset)):
            with pytest.raises(Failure, match="records.unwritable"):
                emit(book, event)
            emit(book)
    assert not any(id_ == event and at != clock.written(LEAP) for id_, at in events(path))


@pytest.mark.parametrize("offline", [True, False])
def test_neither_an_end_nor_a_step_name_can_carry_free_text(setup, monkeypatch, offline, capsys):
    book, journal, path = setup
    if offline:
        monkeypatch.setattr(book._database, "write", unavailable)
    for fields in ({"model": "privatemattermarker"}, {"error": "PrivateMatterMarker"}, {"place": "PrivateMatterMarker:42 in x"}):
        with pytest.raises(Failure, match="handover.refused"):
            with book.step("run", part="worker", bound=1) as step:
                step.ends(**fields)
    for step_name in (book.run + "/lead/PrivateMatterMarker", "H999 privatemattermarker"):
        with pytest.raises(Failure, match="handover.refused"):
            with book.step(step_name, part="worker", bound=1):
                pytest.fail("unrecognised step reached the effect")
    observed = path.observed() + capsys.readouterr().err.encode()
    if offline:
        observed += journal.read_bytes()
    assert b"privatemattermarker" not in observed.lower()


def test_do_not_acknowledge_an_expired_duplicate_while_still_offline(setup, monkeypatch):
    book, journal, path = setup
    with monkeypatch.context() as patch:
        patch.setattr(book._database, "write", unavailable)
        with clock.set_to(LEAP):
            original = identifiers.new("event")
            emit(book, original)
        exact = journal.read_bytes()
        for offset in (0, 1):
            with clock.set_to(CUTOFF + timedelta(seconds=offset)), pytest.raises(Failure, match="records.unwritable"):
                emit(book, original)
            assert journal.read_bytes() == exact
    with clock.set_to(CUTOFF + timedelta(seconds=2)):
        emit(book)
    assert not journal.exists() and len(events(path)) == 1


def test_a_quiet_look_cannot_inject_diagnostic_text(setup):
    book, journal, path = setup
    with pytest.raises(Failure, match="handover.refused"):
        with book.look("H48 waiting", part="matter store", error="PrivateMatterMarker",
                       place="private/matter/file:42 in PrivateName", model="privatemattermarker"):
            pytest.fail("bad caller reached the look")
    assert not journal.exists() and not events(path)


def test_primary_receipt_does_not_renew_when_writes_are_down(setup, monkeypatch):
    book, journal, path = setup
    with clock.set_to(LEAP):
        original = identifiers.new("event")
        emit(book, original)
    with monkeypatch.context() as patch:
        patch.setattr(book._database, "write", unavailable)
        with clock.set_to(CUTOFF), pytest.raises(Failure, match="records.unwritable"):
            emit(book, original)
        assert not journal.exists()
    with clock.set_to(CUTOFF + timedelta(seconds=1)):
        emit(book)
        emit(book)
    assert len(events(path)) == 3 and events(path)[0] == (original, clock.written(LEAP))


def test_unreadable_primary_cannot_turn_an_old_identifier_into_a_new_event(setup, monkeypatch):
    book, journal, path = setup
    with clock.set_to(LEAP):
        original = identifiers.new("event")
        emit(book, original)
    with clock.set_to(CUTOFF), monkeypatch.context() as patch:
        patch.setattr(book._database, "write", unavailable)
        patch.setattr(book._database, "reading", unavailable)
        with pytest.raises(Failure, match="records.unwritable"):
            emit(book, original)
        assert not journal.exists()
        with book.step("run", part="worker", bound=1) as fresh:
            assert fresh.event != original
        rows = [json.loads(line)["row"] for line in journal.read_bytes().splitlines()]
        assert [r["edge"] for r in rows if r["event"] == fresh.event] == ["start", "end"]
        assert all(r["event"] != original for r in rows)
    with clock.set_to(CUTOFF + timedelta(seconds=1)):
        emit(book)
    assert not journal.exists()
    assert [row for row in events(path) if row[0] == original] == [(original, clock.written(LEAP))]


def test_cross_writer_fallback_retry_keeps_first_occurrence(setup, monkeypatch):
    worker, journal, path = setup
    with clock.set_to(LEAP):
        event = identifiers.new("event")
        fields = dict(event=event, edge="end", belongs_to=worker.run,
                      step="run", part="worker", outcome="done")
        with monkeypatch.context() as patch:
            patch.setattr(worker._database, "write", unavailable)
            worker.event(**fields)
        assert journal.exists() and not events(path)
    with closing(Book.in_folder("web server", path.path)) as web:
        with clock.set_to(LEAP + timedelta(days=1)):
            web.event(**fields)
            worker.event(**fields)
            assert not journal.exists()
        assert [row for row in events(path) if row[0] == event] == [(event, clock.written(LEAP))]
        with clock.set_to(CUTOFF), pytest.raises(Failure, match="records.unwritable"):
            web.event(**fields)
        with clock.set_to(CUTOFF + timedelta(seconds=1)):
            emit(web)
        assert len([row for row in events(path) if row[0] != event]) == 2


def test_expired_fallback_identity_stays_refused_after_restart(setup, monkeypatch):
    book, journal, path = setup
    with clock.set_to(LEAP):
        event = identifiers.new("event")
        fields = dict(event=event, edge="end", belongs_to=book.run,
                      step="run", part="worker", outcome="done")
        with monkeypatch.context() as patch:
            patch.setattr(book._database, "write", unavailable)
            book.event(**fields)
    with clock.set_to(CUTOFF), pytest.raises(Failure, match="records.unwritable"):
        book.event(**fields)
    with clock.set_to(CUTOFF):
        emit(book)
    assert not journal.exists() and all(row[0] != event for row in events(path))
    with closing(Book.in_folder("worker", path.path)) as restarted:
        with clock.set_to(CUTOFF + timedelta(seconds=1)):
            with pytest.raises(Failure, match="records.unwritable"):
                restarted.event(**fields)
            fresh = identifiers.new("event")
            emit(restarted, fresh)
        assert all(row[0] != event for row in events(path))
        assert (fresh, clock.written(CUTOFF + timedelta(seconds=1))) in events(path)


def test_legacy_authenticated_journal_repairs_a_later_primary_timestamp(setup):
    book, journal, path = setup
    # A persisted v1 row and authenticated v1 journal can be carried forward.
    # Neither v1's random identity nor a later primary timestamp can start a new year.
    legacy = "event-" + "a" * 16
    earliest = clock.written(LEAP)
    later = clock.written(LEAP + timedelta(days=1))
    fields = dict(event=legacy, edge="end", belongs_to=book.run, part="worker",
                  step="run", outcome="done", code_version="0.1.0")
    with clock.set_to(LEAP):
        Journal(journal).append([fields | {"at": earliest}])
    book._database.write(lambda db: db.execute(
        f"INSERT INTO event ({', '.join(fields)}, at) VALUES ({', '.join('?' for _ in range(len(fields) + 1))})",
        (*fields.values(), later)))
    with clock.set_to(LEAP + timedelta(days=1)):
        emit(book)
    assert not journal.exists()
    assert [row for row in events(path) if row[0] == legacy] == [(legacy, earliest)]
    with closing(Book.in_folder("worker", path.path)) as again:
        with clock.set_to(CUTOFF):
            with pytest.raises(Failure, match="records.unwritable"):
                again.event(**{k: v for k, v in fields.items() if k != "code_version"})
            emit(again)


def test_actual_later_completion_gets_new_occurrence_without_renewing_start(setup, monkeypatch):
    book, _, path = setup
    current = [LEAP]
    monkeypatch.setattr(clock, "now", lambda: current[0])
    turn = identifiers.new("turn")
    with book.step("run", part="worker", bound=2, belongs_to=turn) as step:
        current[0] = CUTOFF
    rows = path.rows("event")
    assert len(rows) == 2
    start, end = rows
    assert start["event"] == step.event and start["edge"] == "start" and start["at"] == clock.written(LEAP)
    assert end["event"] != step.event and end["edge"] == "end" and end["at"] == clock.written(CUTOFF)
    assert end["belongs_to"] == start["belongs_to"] == turn
    with pytest.raises(Failure, match="records.unwritable"):
        book.event(event=step.event, edge="start", belongs_to=turn, step="run", part="worker", bound=2)
    assert len(path.rows("event")) == 2
