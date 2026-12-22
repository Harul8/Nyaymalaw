"""H48, the turns (docs/03_design/part-05-matter-store.md, section 2.2; part-06-turn-runner.md, section 4)."""
from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import timedelta
from typing import Any

from nm.matter_store.cards import H48
from nm.matter_store.shared import Answer, Shared, moment_now, refused, stamp
from nm.shared import clock
from nm.shared.failures import Failure


class Turns(Shared):
    def __init__(self, database, key):
        super().__init__(database, key)
        self.waiting = self._provide(H48, "waiting", self._waiting, news=self._any)
        self.running = self._reads(H48, "running", self._running, news=self._any_run_out)
        self.claim = self._writes(H48, "claim", self._claim)
        self.effort = self._reads(H48, "effort", self._effort)
        self.claim_next = self._writes(H48, "claim_next", self._claim_next)
        self.renew = self._writes(H48, "renew", self._renew)
        self.set = self._writes(H48, "set", self._set)
        self.give_back = self._writes(H48, "give_back", self._give_back)
        self.stop = self._writes(H48, "stop", self._stop)
        self.continue_ = self._writes(H48, "continue", self._continue)
        self.control = self._writes(H48, "control", self._control)
        self.control_in_view = self._writes(H48, "control_in_view", self._control)

    @staticmethod
    def _end_of_line(db: sqlite3.Connection) -> int:
        """A place in line is a number, not a time: a computer's clock moves in steps, and can be set back."""
        if hasattr(db, "queue_position"):
            return db.queue_position()
        return db.execute("SELECT coalesce(max(in_line), 0) + 1 FROM turn").fetchone()[0]

    def _start_turn(self, db: sqlite3.Connection, turn: str, matter: str, account: str, entry: int, purpose: str = 'ordinary',
                    effort: str = "medium") -> None:
        db.execute("INSERT INTO turn (id, matter, account, entry, state, queued, in_line, change, stamp, purpose, effort) "
                   "VALUES (?, ?, ?, ?, 'waiting', ?, ?, ?, ?, ?, ?)",
                   (turn, matter, account, entry, moment_now(), self._end_of_line(db), self._next_change(db, matter), stamp(), purpose,
                    effort))

    def _effort(self, db: sqlite3.Connection, *, account: str, turn: str) -> Answer:
        return {"effort": self._owned_turn(db, account, turn)["effort"]}

    @staticmethod
    def _turns(db: sqlite3.Connection, state: str) -> list[sqlite3.Row]:
        return db.execute("SELECT turn.* FROM turn JOIN matter ON matter.id = turn.matter AND matter.account = turn.account "
                          "WHERE turn.state = ? AND matter.state <> 'deleted' "
                          "AND NOT EXISTS (SELECT 1 FROM account_denial a WHERE a.account=matter.account) "
                          "AND NOT EXISTS (SELECT 1 FROM deletion_intent d WHERE d.matter=matter.id AND d.phase='prepared' AND d.expires>?) "
                          "ORDER BY turn.in_line", (state, moment_now())).fetchall()

    @staticmethod
    def _as_listed(row: sqlite3.Row) -> Answer:
        return {"turn": row["id"], "matter": row["matter"], "account": row["account"], "hold": row["hold"]}

    @staticmethod
    def _any(found: Answer, **_: Any) -> bool:
        return bool(found["turns"])

    @staticmethod
    def _any_run_out(found: Answer, **_: Any) -> bool:
        """What a look at the running turns is for: one whose worker no longer holds it."""
        return any(one["run_out"] == "yes" for one in found["turns"])

    def _work_pending(self, matter: str) -> bool:
        recovery = getattr(self, "_recovery", None)
        return recovery is not None and recovery.blocked(matter)

    def _waiting(self, *, wait: int = 0) -> Answer:
        return self._wait_for(lambda db: {"turns": [self._as_listed(row) for row in self._turns(db, "waiting")
                                                   if not self._work_pending(row["matter"])]},
                              self._any, wait)

    def _running(self, db: sqlite3.Connection) -> Answer:
        return {"turns": [self._as_listed(row) | {"run_out": "yes" if self._run_out(row) else "no"} for row in self._turns(db, "running")]}

    @staticmethod
    def _run_out(row: sqlite3.Row) -> bool:
        return clock.read(row["held_until"]) <= clock.now()

    def _change_turn(self, db: sqlite3.Connection, row: sqlite3.Row, **changes: Any) -> None:
        changes |= {"change": self._next_change(db, row["matter"])}
        db.execute(f"UPDATE turn SET {', '.join(f'{name} = ?' for name in changes)} WHERE id = ?", (*changes.values(), row["id"]))

    def _claim_next(self, db: sqlite3.Connection, *, worker: str, seconds: int, places_for_one: int, places: int) -> Answer:
        """Choose and claim in one transaction. A lost lease returns to its original place."""
        live = Counter()
        active_matters = set()
        for running in self._turns(db, "running"):
            if self._run_out(running):
                # An expired pending lease cannot start work; retain its local
                # command fence so the original Stop can still be reconciled.
                if not self._work_pending(running["matter"]):
                    self._set(db, account=running["account"], turn=running["id"], hold=running["hold"], state="waiting")
            else:
                # A pending Stop may still have an actual earlier call in flight.
                # Count its original live lease until it expires.
                live[running["account"]] += 1
                active_matters.add(running["matter"])
        if sum(live.values()) >= places:
            return {}
        eligible = {row["id"]: row["account"] for row in self._turns(db, "waiting")
                    if not self._work_pending(row["matter"])}
        if not eligible:
            return {}
        # Pin the current rotation only for accounts with presently eligible work.
        position = db.execute("SELECT coalesce(max(last_dispatch),1) FROM account_dispatch").fetchone()[0]
        db.executemany("INSERT INTO account_dispatch (account,last_dispatch) VALUES (?,?) ON CONFLICT(account) DO NOTHING",
                       [(account, position) for account in sorted(set(eligible.values()))])
        rows = db.execute(
            "SELECT turn.* FROM turn JOIN matter ON matter.id=turn.matter AND matter.account=turn.account "
            "LEFT JOIN account_dispatch ON account_dispatch.account=turn.account "
            "WHERE turn.state='waiting' AND matter.state <> 'deleted' "
            "AND NOT EXISTS (SELECT 1 FROM account_denial a WHERE a.account=matter.account) "
            "AND NOT EXISTS (SELECT 1 FROM deletion_intent d WHERE d.matter=matter.id AND d.phase='prepared' AND d.expires>?) "
            "ORDER BY coalesce(account_dispatch.last_dispatch,0), turn.in_line", (moment_now(),))
        for row in rows:
            if row["id"] not in eligible or live[row["account"]] >= places_for_one or row["matter"] in active_matters:
                continue
            claimed = self._claim(db, account=row["account"], turn=row["id"], worker=worker, seconds=seconds)
            if claimed["got"] == "claimed":
                return {"selected": self._as_listed(row) | {"hold": claimed["hold"]}}
        return {}

    @staticmethod
    def _dispatched(db: sqlite3.Connection, account: str) -> None:
        """Advance the durable rotation only for a successful lease acquisition."""
        position = db.execute("SELECT coalesce(max(last_dispatch),0)+1 FROM account_dispatch").fetchone()[0]
        db.execute("INSERT INTO account_dispatch VALUES (?,?) ON CONFLICT(account) DO UPDATE "
                   "SET last_dispatch=excluded.last_dispatch", (account, position))

    def _claim(self, db: sqlite3.Connection, *, account: str, turn: str, worker: str, seconds: int) -> Answer:
        row = self._owned_turn(db, account, turn)
        if (row["state"] != "waiting" or self._work_pending(row["matter"])
                or db.execute("SELECT 1 FROM turn WHERE matter=? AND state='running' AND id<>?",(row["matter"],turn)).fetchone()):
            return {"got": "already taken"}
        hold = row["hold"] + 1
        # Earlier saved turns may have reset their per-resume counters. Recover
        # the provable lower bound at claim time from their durable observations.
        saved_calls = db.execute("SELECT count(*) FROM step WHERE turn=? AND model IS NOT NULL", (turn,)).fetchone()[0]
        self._change_turn(db, row, state="running", code=None, worker=worker, hold=hold, started=row["started"] or moment_now(),
                          held_until=self._from_now(seconds), calls=max(row["calls"], saved_calls),
                          cost=max(row["cost"], row["total_cost"]))
        self._dispatched(db, account)
        return {"got": "claimed", "hold": hold}

    @staticmethod
    def _from_now(seconds: int) -> str:
        return clock.written(clock.now() + timedelta(seconds=seconds))

    def _holds(self, row: sqlite3.Row, hold: int) -> bool:
        return row["state"] == "running" and row["hold"] == hold and not self._run_out(row)

    def _renew(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, seconds: int) -> Answer:
        row = self._owned_turn(db, account, turn)
        held = self._holds(row, hold) and not self._work_pending(row["matter"])
        if held:  # not a change the page shows
            db.execute("UPDATE turn SET held_until = ? WHERE id = ?", (self._from_now(seconds), turn))
        # The lifetime total also protects turns saved before cumulative limits
        # were enforced on Continue.
        return {"held": "yes" if held else "no", "state": row["state"], "calls": row["calls"], "cost": max(row["cost"], row["total_cost"])}

    def _set(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, state: str, code: str | None = None) -> Answer:
        if (state == "paused") != (code is not None):
            raise refused("H48 set", "code", "a paused turn says why, and no other does", "Give a code with paused only.")
        row = self._owned_turn(db, account, turn)
        # A turn whose worker's hold has run out may still be put back to wait, by whoever finds it: nothing else.
        if not self._holds(row, hold) and not (state == "waiting" and row["state"] == "running" and row["hold"] == hold):
            return {"done": "no", "state": row["state"]}
        if row["purpose"]=="standing" and db.execute("SELECT 1 FROM standing_work WHERE turn=? AND state='stale'",(turn,)).fetchone():
            state,code="done",None
        self._change_turn(db, row, state=state, code=code, held_until=None, worker=None,
                          ended=moment_now() if state == "done" else None, stopped=moment_now() if state == "stopped" else row["stopped"])
        return {"done": "yes", "state": state}

    def _give_back(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int) -> Answer:
        """Back to wait in its place in line, fenced by the hold exactly as `set` is; then its account's rotation place is restored."""
        given = self._set(db, account=account, turn=turn, hold=hold, state="waiting")
        if given["done"] == "yes" and given["state"] == "waiting":
            # First in the next pass: just before every other account that has work waiting (owner decision D2). Places stay
            # above zero, so where another account already holds the first place the two tie, and the older turn in line goes first.
            others = db.execute("SELECT min(d.last_dispatch) FROM account_dispatch d WHERE d.account <> ? AND EXISTS "
                                "(SELECT 1 FROM turn t WHERE t.account = d.account AND t.state = 'waiting')", (account,)).fetchone()[0]
            if others is not None:
                db.execute("UPDATE account_dispatch SET last_dispatch = ? WHERE account = ?", (max(1, others - 1), account))
        return given

    def _open_turn(self, db: sqlite3.Connection, card: str, account: str, matter: str, states: tuple[str, ...]) -> sqlite3.Row:
        self._owned(db, account, matter)
        row = db.execute("SELECT * FROM turn WHERE matter=? AND state<>'done' "
                         "ORDER BY CASE WHEN purpose='ordinary' THEN 0 ELSE 1 END,in_line LIMIT 1",(matter,)).fetchone()
        if row is None or row["state"] not in states:
            raise refused(card, "matter", "its turn is not " + " or ".join(states), "Look at the turn's state again.")
        return row

    def _stop(self, db: sqlite3.Connection, *, account: str, matter: str) -> Answer:
        row = self._open_turn(db, "H48 stop", account, matter, ("waiting", "running", "paused"))
        self._change_turn(db, row, state="stopped", code=None, stopped=moment_now(), worker=None, held_until=None)
        return {"turn": row["id"], "state": "stopped"}

    def _continue(self, db: sqlite3.Connection, *, account: str, matter: str) -> Answer:
        row = self._open_turn(db, "H48 continue", account, matter, ("paused", "stopped"))
        if self._missing_revision(db, matter):
            raise Failure("handover.refused", kind="MissingRevision")
        if row["purpose"]=="standing":
            job=db.execute("SELECT state FROM standing_work WHERE turn=?",(row["id"],)).fetchone()
            if not job or job["state"]!="pending":
                raise Failure("handover.refused",kind="StandingChanged")
            db.execute("UPDATE standing_work SET attempt=attempt+1 WHERE turn=?",(row["id"],))
        self._back_in_line(db,row)
        return {"turn":row["id"],"state":"waiting"}

    def _control(self, db: sqlite3.Connection, *, account: str, matter: str, turn: str,
                 expected_change: int, expected_revision: int, action: str) -> Answer:
        row = self._owned_turn(db, account, turn)
        if (row["matter"] != matter or row["change"] != expected_change
                or self._inbox_revision(db, matter) != expected_revision):
            raise Failure("handover.refused", kind="InboxChanged")
        result = (self._stop if action == "stop" else self._continue)(db, account=account, matter=matter)
        return result | {"change": self._owned_turn(db, account, turn)["change"]}

    def _back_in_line(self, db: sqlite3.Connection, row: sqlite3.Row) -> None:
        # Preserve age through resource holds. A voluntary Stop removes the
        # work from the eligible line; an explicit Continue joins it again.
        position = self._end_of_line(db) if row["state"] == "stopped" else row["in_line"]
        self._change_turn(db, row, state="waiting", code=None, stopped=None, in_line=position)
