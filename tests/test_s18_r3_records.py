"""Actual coded non-billable R3 evidence survives independently of the old records package."""
from contextlib import closing
from datetime import datetime, timedelta
import sqlite3

import pytest

from nm import installation
from nm.records.book import Book
from nm.shared import clock, identifiers, database
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.protected_position import Positions

C = datetime(2024, 2, 29, 8, tzinfo=clock.INDIA)
EVENT = C + timedelta(hours=1)
EXPIRY = datetime(2025, 2, 28, 9, tzinfo=clock.INDIA)


@pytest.mark.parametrize("read", ["primary", "emergency", "none"])
@pytest.mark.parametrize("transfer", ["observed", "possible", "prevented", "intent", "none"])
def test_r3_original_read_and_nonbillable_transfer_restore_at_original_year(tmp_path, monkeypatch, read, transfer):
    live, cutoff, restored = (tmp_path/name for name in ("live","cutoff","restored"))
    installation.make_store(live)
    cutoff.mkdir()
    restored.mkdir()
    turn = identifiers.new("turn")
    with closing(Positions.make(tmp_path/"diagnostic.db",Key.new())) as positions:
        with closing(Book.in_folder("worker",live,positions=positions)) as book:
            with clock.set_to(C):
                original = identifiers.new("event")
                book.event(event=original,edge="start",belongs_to=turn,step="run",part="worker")
                with closing(sqlite3.connect(live/"records.db")) as source, closing(sqlite3.connect(cutoff/"records.db")) as package:
                    source.backup(package)
            with clock.set_to(EVENT):
                failure = identifiers.new("event")
                if read != "none":
                    with monkeypatch.context() as fault:
                        if read == "emergency":
                            def unavailable(*args):
                                raise Failure("store.busy")
                            fault.setattr(book._database,"write",unavailable)
                        book.event(event=failure,edge="end",belongs_to=turn,step="H19 search",part="authority sources",outcome="failed",code="library.unavailable")
                    if read == "emergency":
                        assert book._emergency.exists()
                        # If there is a subsequent attempt, its original durable local intent must follow journal reconciliation.
                        if transfer != "none":
                            book.event(event=failure,edge="end",belongs_to=turn,step="H19 search",part="authority sources",outcome="failed",code="library.unavailable")
                number = None
                if transfer != "none":
                    intent = dict(belongs_to=turn,step="run",processor="test-service",material="a search query")
                    number = book.begin_outgoing(**intent)["number"]
                    if transfer == "observed":
                        book.finish_outgoing(number=number,size=8,outcome="done")
                    elif transfer == "possible":
                        book.finish_outgoing(number=number,size=8,outcome="failed",code="gateway.provider_temporary")
                    elif transfer == "prevented":
                        book.finish_outgoing(number=number,size=0,outcome="refused",code="gateway.not_allowed")
        database.copy_whole(cutoff/"records.db",restored/"records.db")
        # Total loss excludes the former database and its emergency journal.
        with clock.set_to(EXPIRY-timedelta(microseconds=1)), closing(Book.in_folder("worker",restored,positions=positions,restored=True)) as book:
            found = book.operations.inspect_turn(turn)
            expected_events = [failure] if read != "none" else []
            actual = [row for row in found["events"] if row["outcome"]=="failed"]
            assert [row["event"] for row in actual] == expected_events
            if actual:
                assert (actual[0]["at"],actual[0]["code"],actual[0]["part"]) == (
                    clock.written(EVENT),"library.unavailable","authority sources")
            transfers = found["transfers"]
            if transfer == "none":
                assert not transfers
            else:
                row = transfers[0]
                assert len(transfers) == 1 and (row["number"],row["at"],row["processor"],row["material"]) == (
                    number,clock.written(EVENT),"test-service","a search query")
                assert row["state"] == ("possible" if transfer=="intent" else transfer)
                if transfer=="prevented":
                    assert row["size"] == 0
                if transfer=="intent":
                    assert row["outcome"] == "paused"
            assert found["expenses"] == [] and found["known_subtotal"] == 0
            book.reconcile_protected()
            assert book.operations.inspect_turn(turn) == found
            with clock.set_to(EXPIRY):
                found = book.operations.inspect_turn(turn)
                assert not found["events"] and not found["transfers"]
                book.operations.expire()
                book.reconcile_protected()
                assert not positions.heads("diagnostic/")
        # Restoring the same cutoff again after expiry refuses to reintroduce the original events.
        second = tmp_path/"second"
        second.mkdir()
        database.copy_whole(cutoff/"records.db",second/"records.db")
        with clock.set_to(EXPIRY+timedelta(seconds=1)), closing(Book.in_folder("worker",second,positions=positions,restored=True)) as book:
            found = book.operations.inspect_turn(turn)
            assert not found["events"] and not found["transfers"]
