"""The matter store (docs/03_design/part-05-matter-store.md): every card's work, on the matters file.

What every card shares is in `_provide`: both sides of the card are checked, the call's start and end are recorded, a write is one
transaction, and the same request twice changes nothing.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

from nm import records
from nm.matter_store.cards import H3, H23, H44, H48
from nm.matter_store.shape import NAME, SHAPE
from nm.shared import clock, identifiers, labels
from nm.shared.cards import Card
from nm.shared.database import Database
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.stamps import Stamp

Answer = dict[str, Any]


def _stamp(format_: int = 1, **more: Any) -> str:
    return json.dumps(Stamp(format=format_, **more).saved())


def _now() -> str:
    return clock.written(clock.now())


def _refused(card: str, field: str, problem: str, remedy: str) -> Failure:
    return Failure("handover.refused", handover=card, field=field, problem=problem, remedy=remedy)


class MatterStore:
    """Each card's tasks are offered by name: `send` is H3's, `give_out` H23's, and so on."""

    def __init__(self, database: Database, key: Key):
        self._database, self._key = database, key
        # H3
        self.send = self._provide(H3, "send", self._send, writes=True)
        # H23
        self.give_out = self._provide(H23, "give_out", self._give_out, writes=True)
        self.name_dispute = self._provide(H23, "name_dispute", self._name_dispute, writes=True)
        self.resolve = self._provide(H23, "resolve", self._resolve)
        self.shown = self._provide(H23, "shown", self._shown, writes=True)
        # H44
        self.conversation = self._provide(H44, "conversation", self._conversation)
        self.disputes = self._provide(H44, "disputes", self._disputes)
        # H48
        self.waiting = self._provide(H48, "waiting", self._waiting)
        self.running = self._provide(H48, "running", self._running)
        self.claim = self._provide(H48, "claim", self._claim, writes=True)
        self.renew = self._provide(H48, "renew", self._renew, writes=True)
        self.set = self._provide(H48, "set", self._set, writes=True)
        self.stop = self._provide(H48, "stop", self._stop, writes=True)
        self.continue_ = self._provide(H48, "continue", self._continue, writes=True)

    @classmethod
    def in_folder(cls, folder: Path, key: Key) -> MatterStore:
        return cls(Database(folder / NAME, SHAPE, key=key), key)

    def close(self) -> None:
        self._database.close()

    # --------------------------------------------------------------------------------------------------- what every card shares ---

    def _provide(self, card: Card, task: str, work: Callable[..., Answer], *, writes: bool = False) -> Callable[..., Answer]:
        def in_one_transaction(**given: Any) -> Answer:
            with (self._database.writing if writes else self._database.reading)() as db:
                request = given.pop("request", None)
                before = self._answered(db, given["account"], request, f"{card.number} {task}") if request else None
                if before is not None:
                    return before
                answer = work(db, **given)
                if request:
                    db.execute("INSERT INTO request VALUES (?, ?, ?, ?, ?)",
                               (given["account"], request, f"{card.number} {task}", json.dumps(answer), _now()))
                return answer

        checked = card.provides(task, in_one_transaction)

        def recorded(**given: Any) -> Answer:
            # What is recorded is only what fits: a wrong value never reaches the records.
            about = {name: given[name] for name, word in (("account", "user"), ("matter", "matter"))
                     if identifiers.is_identifier(given.get(name), word)}
            belongs = next((given[name] for name in ("turn", "request") if identifiers.is_identifier(given.get(name), name)), None)
            with records.step(f"{card.number} {task}", part="matter store", bound=round(card.bound), belongs_to=belongs, **about):
                return checked(**given)
        recorded.card = checked.card
        return recorded

    @staticmethod
    def _answered(db: sqlite3.Connection, account: str, request: str, card: str) -> Answer | None:
        """The first answer to the same request, if it was made before. It is found only under the account that made it."""
        row = db.execute("SELECT card, answer FROM request WHERE account = ? AND number = ?", (account, request)).fetchone()
        if row is None:
            return None
        if row["card"] != card:
            raise _refused(card, "request", "this number was used for another request", "Make a new number for each request.")
        return json.loads(row["answer"])

    @staticmethod
    def _owned(db: sqlite3.Connection, account: str, matter: str) -> sqlite3.Row:
        """The matter, if it is this account's and not deleted. Otherwise the same answer whether it exists or not; only what is
        recorded tells the owner which it was."""
        row = db.execute("SELECT * FROM matter WHERE id = ?", (matter,)).fetchone()
        if row is None or row["account"] != account or row["state"] == "deleted":
            raise Failure("access.not_yours", kind="AnotherAccounts" if row and row["account"] != account else "NotFound")
        return row

    @staticmethod
    def _owned_turn(db: sqlite3.Connection, account: str, turn: str) -> sqlite3.Row:
        row = db.execute("SELECT * FROM turn WHERE id = ?", (turn,)).fetchone()
        if row is None or row["account"] != account:
            raise Failure("access.not_yours", kind="AnotherAccounts" if row else "NotFound")
        return row

    @staticmethod
    def _next_change(db: sqlite3.Connection, matter: str) -> int:
        """Every change the page shows takes the matter's own next number, in the same transaction (part-05, section 3)."""
        return db.execute("UPDATE matter SET changes = changes + 1 WHERE id = ? RETURNING changes", (matter,)).fetchone()[0]

    def _lock(self, words: str, *tied_to: str | int) -> bytes:
        return self._key.lock(words, "/".join(map(str, tied_to)))

    def _unlock(self, locked: bytes, *tied_to: str | int) -> str:
        return self._key.unlock(locked, "/".join(map(str, tied_to)))

    # ------------------------------------------------------------------------------------------ H3, add to the conversation ---

    def _send(self, db: sqlite3.Connection, *, account: str, matter: str, words: str, answers: str | None = None) -> Answer:
        if not words.strip():
            raise _refused("H3 send", "words", "there is nothing in the message", "Send some words.")
        now = _now()
        if matter == "new":
            matter = identifiers.new("matter")
            db.execute("INSERT INTO matter (id, account, began, last_message, state, stamp) VALUES (?, ?, ?, ?, 'current', ?)",
                       (matter, account, now, now, _stamp()))
        else:
            self._owned(db, account, matter)
            # A new message brings an archived matter back (FR-59).
            db.execute("UPDATE matter SET last_message = ?, state = 'current' WHERE id = ?", (now, matter))
        question = labels.read(answers).number if answers else None
        if question is not None and not db.execute("SELECT 1 FROM entry WHERE matter = ? AND number = ? AND whose = 'question'",
                                                   (matter, question)).fetchone():
            raise _refused("H3 send", "answers", "this is not a question NM asked in this matter", "Name the question by its label.")

        number = db.execute("SELECT coalesce(max(number), 0) + 1 FROM entry WHERE matter = ?", (matter,)).fetchone()[0]
        open_turn = db.execute("SELECT * FROM turn WHERE matter = ? AND state <> 'done'", (matter,)).fetchone()
        turn = open_turn["id"] if open_turn else identifiers.new("turn")
        db.execute("INSERT INTO entry (matter, number, id, whose, words, at, turn, answers, change, stamp) "
                   "VALUES (?, ?, ?, 'message', ?, ?, ?, ?, ?, ?)",
                   (matter, number, identifiers.new("entry"), self._lock(words, matter, "entry", number, "words"), now, turn, question,
                    self._next_change(db, matter), _stamp()))
        if open_turn is None:
            db.execute("INSERT INTO turn (id, matter, account, entry, state, queued, in_line, change, stamp) "
                       "VALUES (?, ?, ?, ?, 'waiting', ?, ?, ?, ?)",
                       (turn, matter, account, number, now, self._end_of_line(db), self._next_change(db, matter), _stamp()))
        elif open_turn["state"] in ("paused", "stopped"):
            self._back_in_line(db, open_turn)
        db.execute("INSERT INTO inbox (matter, entry, turn) VALUES (?, ?, ?)", (matter, number, turn))

        state = db.execute("SELECT state FROM turn WHERE id = ?", (turn,)).fetchone()["state"]
        return {"matter": matter, "entry": f"M{number}", "turn": turn, "joined": "open turn" if open_turn else "new turn",
                "state": state, "ahead": self._ahead(db, turn) if state == "waiting" else 0}

    @staticmethod
    def _end_of_line(db: sqlite3.Connection) -> int:
        """A place in line is a number, not a time: a computer's clock moves in steps, and can be set back."""
        return db.execute("SELECT coalesce(max(in_line), 0) + 1 FROM turn").fetchone()[0]

    @staticmethod
    def _ahead(db: sqlite3.Connection, turn: str) -> int:
        return db.execute("SELECT count(*) FROM turn AS other, turn AS this WHERE this.id = ? AND other.state = 'waiting' "
                          "AND other.in_line < this.in_line", (turn,)).fetchone()[0]

    # ------------------------------------------------------------------------------------------------------------ H23, labels ---

    def _give_out(self, db: sqlite3.Connection, *, account: str, matter: str, kind: str, document: str, library: str, words: str,
                  place: str | None = None) -> Answer:
        self._owned(db, account, matter)
        if (place is not None) != (kind in labels.WITH_A_PLACE):
            raise _refused("H23 give_out", "place", "a judgment's passage has a paragraph, and a provision has none",
                           "Give the paragraph for a judgment only.")
        place = place or ""
        source = self._key.fingerprint(matter, kind, document, place)
        row = db.execute("SELECT number, place FROM passage WHERE matter = ? AND kind = ? AND source = ?", (matter, kind, source)).fetchone()
        if row is None:
            whole = self._key.fingerprint(matter, kind, document)
            known = db.execute("SELECT number FROM passage WHERE matter = ? AND kind = ? AND document = ?", (matter, kind, whole)).fetchone()
            number = known["number"] if known else db.execute(
                "SELECT coalesce(max(number), 0) + 1 FROM passage WHERE matter = ? AND kind = ?", (matter, kind)).fetchone()[0]
            tied = (matter, "passage", kind, number, place)
            db.execute("INSERT INTO passage VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (matter, kind, number, place, source, whole, self._lock(document, *tied, "points_to"),
                        self._lock(words, *tied, "words"), library, _now(), _stamp(library=library)))
        else:
            number = row["number"]
        return {"label": str(labels.Label(kind, number, place or None))}

    def _name_dispute(self, db: sqlite3.Connection, *, account: str, matter: str, name: str) -> Answer:
        self._owned(db, account, matter)
        if not name.strip():
            raise _refused("H23 name_dispute", "name", "the dispute has no name", "Say what the dispute is.")
        named = self._key.fingerprint(matter, "X", " ".join(name.split()))
        row = db.execute("SELECT number FROM dispute WHERE matter = ? AND named = ?", (matter, named)).fetchone()
        if row is not None:
            return {"label": f"X{row['number']}"}
        number = db.execute("SELECT coalesce(max(number), 0) + 1 FROM dispute WHERE matter = ?", (matter,)).fetchone()[0]
        db.execute("INSERT INTO dispute (matter, number, version, name, named, state, at, stamp) VALUES (?, ?, 1, ?, ?, 'proposed', ?, ?)",
                   (matter, number, self._lock(name, matter, "dispute", number, 1, "name"), named, _now(), _stamp()))
        return {"label": f"X{number}"}

    def _resolve(self, db: sqlite3.Connection, *, account: str, matter: str, label: str) -> Answer:
        self._owned(db, account, matter)
        one = labels.read(label)
        found = {"M": self._an_entry, "X": self._a_dispute}.get(one.kind, self._a_passage)(db, matter, one)
        if found is None:
            raise _refused("H23 resolve", "label", "this label was never given out in this matter", "Use a label that was given.")
        return {"label": label, **found}

    def _an_entry(self, db: sqlite3.Connection, matter: str, one: labels.Label) -> Answer | None:
        row = db.execute("SELECT whose, words FROM entry WHERE matter = ? AND number = ?", (matter, one.number)).fetchone()
        return row and {"points_to": {"message": "the advocate's message", "reply": "NM's reply", "question": "NM's question"}[row["whose"]],
                        "words": self._unlock(row["words"], matter, "entry", one.number, "words")}

    def _a_dispute(self, db: sqlite3.Connection, matter: str, one: labels.Label) -> Answer | None:
        row = db.execute("SELECT version, name FROM dispute WHERE matter = ? AND number = ? ORDER BY version DESC",
                         (matter, one.number)).fetchone()
        return row and {"points_to": "a dispute", "words": self._unlock(row["name"], matter, "dispute", one.number, row["version"], "name")}

    def _a_passage(self, db: sqlite3.Connection, matter: str, one: labels.Label) -> Answer | None:
        tied = (matter, "passage", one.kind, one.number, one.place or "")
        row = db.execute("SELECT points_to, words, library FROM passage WHERE matter = ? AND kind = ? AND number = ? AND place = ?",
                         (matter, one.kind, one.number, one.place or "")).fetchone()
        return row and {"points_to": self._unlock(row["points_to"], *tied, "points_to"), "words": self._unlock(row["words"], *tied, "words"),
                        "library": row["library"]}

    def _shown(self, db: sqlite3.Connection, *, account: str, matter: str, turn: str, step: str, labels: list[str]) -> Answer:
        for one in labels:
            self._resolve(db, account=account, matter=matter, label=one)
        if self._owned_turn(db, account, turn)["matter"] != matter:
            raise _refused("H23 shown", "turn", "this turn is of another matter", "Name the matter's own turn.")
        db.executemany("INSERT OR IGNORE INTO shown VALUES (?, ?, ?, ?, ?)", [(matter, one, turn, step, _now()) for one in labels])
        return {}

    # --------------------------------------------------------------------------------------------------- H44, read the matter ---

    def _conversation(self, db: sqlite3.Connection, *, account: str, matter: str) -> Answer:
        self._owned(db, account, matter)
        return {"entries": [{
            "label": f"M{row['number']}", "whose": row["whose"], "at": clock.read(row["at"]),
            "words": self._unlock(row["words"], matter, "entry", row["number"], "words"),
            "answers": f"M{row['answers']}" if row["answers"] else None,
        } for row in db.execute("SELECT * FROM entry WHERE matter = ? ORDER BY number", (matter,))]}

    def _disputes(self, db: sqlite3.Connection, *, account: str, matter: str) -> Answer:
        self._owned(db, account, matter)
        rows = db.execute("SELECT * FROM dispute AS one WHERE matter = ? AND version = "
                          "(SELECT max(version) FROM dispute WHERE matter = one.matter AND number = one.number) ORDER BY number", (matter,))
        return {"disputes": [{
            "label": f"X{row['number']}", "state": row["state"], "reply": f"M{row['reply']}" if row["reply"] else None,
            "name": self._unlock(row["name"], matter, "dispute", row["number"], row["version"], "name"),
            "standing": self._unlock(row["standing"], matter, "dispute", row["number"], row["version"], "standing")
            if row["standing"] else None,
        } for row in rows]}

    # ---------------------------------------------------------------------------------------------------- H48, keep the turns ---

    @staticmethod
    def _turns(db: sqlite3.Connection, state: str) -> list[sqlite3.Row]:
        return db.execute("SELECT * FROM turn WHERE state = ? ORDER BY in_line", (state,)).fetchall()

    @staticmethod
    def _as_listed(row: sqlite3.Row) -> Answer:
        return {"turn": row["id"], "matter": row["matter"], "account": row["account"], "hold": row["hold"]}

    def _waiting(self, db: sqlite3.Connection) -> Answer:
        return {"turns": [self._as_listed(row) for row in self._turns(db, "waiting")]}

    def _running(self, db: sqlite3.Connection) -> Answer:
        return {"turns": [self._as_listed(row) | {"run_out": "yes" if self._run_out(row) else "no"} for row in self._turns(db, "running")]}

    @staticmethod
    def _run_out(row: sqlite3.Row) -> bool:
        return clock.read(row["held_until"]) <= clock.now()

    def _change_turn(self, db: sqlite3.Connection, row: sqlite3.Row, **changes: Any) -> None:
        changes |= {"change": self._next_change(db, row["matter"])}
        db.execute(f"UPDATE turn SET {', '.join(f'{name} = ?' for name in changes)} WHERE id = ?", (*changes.values(), row["id"]))

    def _claim(self, db: sqlite3.Connection, *, account: str, turn: str, worker: str, seconds: int) -> Answer:
        row = self._owned_turn(db, account, turn)
        if row["state"] != "waiting":
            return {"got": "already taken"}
        hold = row["hold"] + 1
        self._change_turn(db, row, state="running", code=None, worker=worker, hold=hold, started=row["started"] or _now(),
                          held_until=self._from_now(seconds))
        return {"got": "claimed", "hold": hold}

    @staticmethod
    def _from_now(seconds: int) -> str:
        return clock.written(clock.now() + timedelta(seconds=seconds))

    def _holds(self, row: sqlite3.Row, hold: int) -> bool:
        return row["state"] == "running" and row["hold"] == hold and not self._run_out(row)

    def _renew(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, seconds: int) -> Answer:
        row = self._owned_turn(db, account, turn)
        held = self._holds(row, hold)
        if held:  # not a change the page shows
            db.execute("UPDATE turn SET held_until = ? WHERE id = ?", (self._from_now(seconds), turn))
        return {"held": "yes" if held else "no", "state": row["state"]}

    def _set(self, db: sqlite3.Connection, *, account: str, turn: str, hold: int, state: str, code: str | None = None) -> Answer:
        if (state == "paused") != (code is not None):
            raise _refused("H48 set", "code", "a paused turn says why, and no other does", "Give a code with paused only.")
        row = self._owned_turn(db, account, turn)
        # A turn whose worker's hold has run out may still be put back to wait, by whoever finds it: nothing else.
        if not self._holds(row, hold) and not (state == "waiting" and row["state"] == "running" and row["hold"] == hold):
            return {"done": "no", "state": row["state"]}
        self._change_turn(db, row, state=state, code=code, held_until=None, worker=None,
                          ended=_now() if state == "done" else None, stopped=_now() if state == "stopped" else row["stopped"])
        return {"done": "yes", "state": state}

    def _open_turn(self, db: sqlite3.Connection, card: str, account: str, matter: str, states: tuple[str, ...]) -> sqlite3.Row:
        self._owned(db, account, matter)
        row = db.execute("SELECT * FROM turn WHERE matter = ? AND state <> 'done'", (matter,)).fetchone()
        if row is None or row["state"] not in states:
            raise _refused(card, "matter", "its turn is not " + " or ".join(states), "Look at the turn's state again.")
        return row

    def _stop(self, db: sqlite3.Connection, *, account: str, matter: str) -> Answer:
        row = self._open_turn(db, "H48 stop", account, matter, ("waiting", "running", "paused"))
        self._change_turn(db, row, state="stopped", code=None, stopped=_now(), worker=None, held_until=None)
        return {"turn": row["id"], "state": "stopped"}

    def _continue(self, db: sqlite3.Connection, *, account: str, matter: str) -> Answer:
        row = self._open_turn(db, "H48 continue", account, matter, ("paused", "stopped"))
        self._back_in_line(db, row)
        return {"turn": row["id"], "state": "waiting"}

    def _back_in_line(self, db: sqlite3.Connection, row: sqlite3.Row) -> None:
        self._change_turn(db, row, state="waiting", code=None, in_line=self._end_of_line(db), stopped=None, calls=0, cost=0, ran=0, rounds=0)
