"""Offline preflight rehearsal; this does not qualify an independent destination."""
from contextlib import closing
import sqlite3

import pytest

from nm import records
from nm.shared import identifiers
from nm.shared.failures import Failure


class Trial:
    """Invented funding and independent-position fixtures around the one local TLS transport."""
    def __init__(self, outside):
        self.outside = outside
        self.turn = identifiers.new("turn")
        self.step = identifiers.step_name(self.turn, "lead", 1)
        self.attempt = identifiers.new("sending")
        self.approved = True
        self.reserved = 30
        self.setting = "gpt-6-luna"
        self.intent = True
        self.protect = True
        self.path = outside.folder.parent / "synthetic-position.db"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE protected (attempt TEXT PRIMARY KEY, local_intent TEXT, step TEXT, state TEXT, cost INTEGER, price TEXT, currency TEXT)")
            db.execute("CREATE TABLE allowance (available INTEGER)")
            db.execute("INSERT INTO allowance VALUES (100)")

    def prepare(self):
        if not self.approved or self.reserved <= 0 or self.setting != "gpt-6-luna" or not self.intent or not self.protect:
            raise Failure("gateway.not_allowed")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM protected WHERE attempt=?", (self.attempt,)).fetchone():
                raise Failure("gateway.not_allowed")
            if db.execute("UPDATE allowance SET available=available-? WHERE available>=?", (self.reserved, self.reserved)).rowcount != 1:
                raise Failure("gateway.not_allowed")
            intent = records.outgoing(belongs_to=self.turn, step=self.step, processor="openai",
                                      material="matter text", size=0, outcome="paused",
                                      instructions=self.outside.version)
            db.execute("INSERT INTO protected VALUES(?,?,?,?,NULL,?,?)", (self.attempt, intent["number"], self.step, "pending", "synthetic-r1", "credits"))

    def send_lost_reply(self):
        self.prepare()
        # The pretend TLS provider reads this attempt, then disconnects. The receipt
        # position is explicitly simulated separately, including its known charge.
        self.outside.call(None, turn=self.turn)

    def independently_observed(self, cost):
        with closing(sqlite3.connect(self.path)) as db, db:
            assert db.execute("UPDATE protected SET state='settled', cost=? WHERE attempt=? AND state='pending'",
                              (cost, self.attempt)).rowcount == 1
            db.execute("UPDATE allowance SET available=available+?", (self.reserved - cost,))

    def query(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT * FROM protected WHERE attempt=?", (self.attempt,)).fetchone(), db.execute("SELECT available FROM allowance").fetchone()[0]


@pytest.mark.parametrize("missing", ["approved", "reserved", "setting", "intent", "protect"])
def test_missing_proof_at_synthetic_boundary_starts_nothing(outside, missing):
    trial = Trial(outside)
    setattr(trial, missing, False)
    with pytest.raises(Failure, match="gateway.not_allowed"):
        trial.send_lost_reply()
    assert trial.query() == (None, 100)
    assert not outside.provider.asked and outside.rows("SELECT outcome FROM outgoing") == []


def test_synthetic_first_use_lost_ack_reconciles_the_original_attempt(outside):
    trial = Trial(outside)
    with pytest.raises(Failure) as lost:
        trial.send_lost_reply()
    assert lost.value.kind == "CostNotKnown"
    receipt, remaining = trial.query()
    assert receipt[0] == trial.attempt and receipt[2:] == (trial.step, "pending", None, "synthetic-r1", "credits")
    assert remaining == 70 and len(outside.provider.asked) == 1
    assert outside.rows("SELECT number, outcome FROM outgoing ORDER BY rowid")[0] == {"number": receipt[1], "outcome": "paused"}
    # The same original identity cannot allocate another attempt or reserve again.
    with pytest.raises(Failure, match="gateway.not_allowed"):
        trial.prepare()
    trial.independently_observed(9)
    settled, remaining = trial.query()
    assert settled[:3] == receipt[:3] and settled[3:] == ("settled", 9, "synthetic-r1", "credits")
    assert remaining == 91 and len(outside.provider.asked) == 1
    with pytest.raises(Failure, match="gateway.not_allowed"):
        trial.prepare()

def test_synthetic_intent_failure_stops_transport_and_releases_reservation(outside, monkeypatch):
    trial = Trial(outside)
    def cannot_write(**fields):
        raise Failure("records.unwritable")
    monkeypatch.setattr(records, "outgoing", cannot_write)
    with pytest.raises(Failure, match="records.unwritable"):
        trial.send_lost_reply()
    assert trial.query() == (None, 100)
    assert not outside.provider.asked


def test_synthetic_reservation_cannot_exceed_available_amount(outside):
    trial = Trial(outside)
    trial.reserved = 101
    with pytest.raises(Failure, match="gateway.not_allowed"):
        trial.send_lost_reply()
    assert trial.query() == (None, 100)
    assert not outside.provider.asked
