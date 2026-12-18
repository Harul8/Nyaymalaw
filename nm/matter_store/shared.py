"""What every card of the matter store shares (docs/03_design/part-05-matter-store.md, section 2.1): both sides of the card are checked, the
call's start and end are recorded, or only the end of a look that found news (DR-025), a write is one transaction, and the same request twice changes nothing.
"""
from __future__ import annotations

import json
import secrets
import sqlite3
import threading
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from nm import records
from nm.shared import clock, identifiers
from nm.shared.cards import Card
from nm.shared.database import Database
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.stamps import Stamp

if TYPE_CHECKING:
    from nm.shared.postgres import Postgres

Answer = dict[str, Any]

#: How often a call that waits for news looks for some (part-02, section 5).
LOOK_EVERY_SECONDS = 0.5


def stamp(**more: Any) -> str:
    return Stamp(format=1, **more).text()


def moment_now() -> str:
    return clock.written(clock.now())


def refused(card: str, field: str, problem: str, remedy: str) -> Failure:
    return Failure("handover.refused", handover=card, field=field, problem=problem, remedy=remedy)


def _canonical(fields: Answer) -> str:
    try:
        return json.dumps(fields, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    except (TypeError, ValueError, RecursionError):
        raise Failure("handover.refused") from None


class Shared:
    def __init__(self, database: Database | Postgres, key: Key):
        self._database, self._key = database, key
        self._let_go = threading.Event()

    def stop_waiting(self) -> None:
        """Every call that waits for news answers now, with what there is, so that a program can stop at once."""
        self._let_go.set()

    def close(self) -> None:
        self.stop_waiting()
        self._database.close()

    def _wait_for(self, look: Callable[[sqlite3.Connection], Answer], news: Callable[[Answer], bool], seconds: int) -> Answer:
        """Looks now and then every so often, for up to this long, until there is news. Each look is a short read of its own."""
        until = clock.running_seconds() + seconds
        while True:
            with self._database.reading() as db:
                answer = look(db)
            if news(answer) or clock.running_seconds() >= until or self._let_go.wait(LOOK_EVERY_SECONDS):
                return answer

    def _reads(self, card: Card, task: str, work: Callable[..., Answer], news: Callable[..., bool] | None = None) -> Callable[..., Answer]:
        def in_one_look(**given: Any) -> Answer:
            with self._database.reading() as db:
                return work(db, **given)
        return self._provide(card, task, in_one_look, news)

    def _writes(self, card: Card, task: str, work: Callable[..., Answer]) -> Callable[..., Answer]:
        def in_one_transaction(**original: Any) -> Answer:
            def save(db):
                given = original.copy()
                request = given.pop("request", None)
                if request:
                    self._check_scope(db, given)
                    before = self._answered(db, given, request, card, task)
                    if before is not None:
                        return before
                answer = work(db, **given)
                if request:
                    body = self._payload_digest(given, request, card, task)
                    receipt = {"version": 1, "revision": card.version, "result": answer, "payload": body,
                               "digest": self._result_digest(given["account"], request, card, task, body, answer)}
                    db.execute("INSERT INTO request VALUES (?, ?, ?, ?, ?)",
                               (given["account"], request, f"{card.number} {task}", json.dumps(receipt), moment_now()))
                return answer
            return self._database.write(save)
        return self._provide(card, task, in_one_transaction)

    def _provide(self, card: Card, task: str, work: Callable[..., Answer], news: Callable[..., bool] | None = None) -> Callable[..., Answer]:
        """`news` makes the call a look for news, and says whether an answer holds any, given what was asked."""
        checked = card.provides(task, work)

        def recorded(**given: Any) -> Answer:
            # What is recorded is only what fits: a wrong value never reaches the records.
            about = {name: given[name] for name, word in (("account", "user"), ("matter", "matter"))
                     if identifiers.is_identifier(given.get(name), word)}
            belongs = next((given[name] for name in ("turn", "request") if identifiers.is_identifier(given.get(name), name)), None)
            about |= {"part": "matter store", "belongs_to": belongs}
            if news is None:
                with records.step(f"{card.number} {task}", bound=round(card.bound), **about):
                    return checked(**given)
            with records.look(f"{card.number} {task}", **about) as look:
                answer = checked(**given)
                if news(answer, **given):
                    look.ends(outcome="done")
                return answer
        recorded.card = checked.card
        return recorded

    def _payload_digest(self, given: Answer, operation: str, card: Card, task: str) -> str:
        # Absent optional fields have the same meaning as explicit null. Ordered lists
        # and exact message text keep their identity; only the keyed mark is stored.
        fields = {name: given.get(name) for name in card.tasks[task].takes if name != "request"}
        return self._key.fingerprint("request payload 1", card.number, str(card.version), task, operation, _canonical(fields))

    def _result_digest(self, account: str, operation: str, card: Card, task: str, body: str, answer: Answer) -> str:
        # Authenticate the recorded target independently of the supplied payload, so
        # its current authority can be checked before revealing a conflicting retry.
        return self._key.fingerprint("request receipt 1", account, card.number, str(card.version), task, operation, body, _canonical(answer))

    def _answered(self, db: sqlite3.Connection, given: Answer, request: str, card: Card, task: str) -> Answer | None:
        row = db.execute("SELECT card, answer FROM request WHERE account = ? AND number = ?", (given["account"], request)).fetchone()
        if row is None:
            return None
        if row["card"] != f"{card.number} {task}":
            raise Failure("handover.refused", kind="RequestConflict")
        try:
            saved = json.loads(row["answer"])
            if (not isinstance(saved, dict) or set(saved) != {"version", "revision", "digest", "payload", "result"}
                    or type(saved["version"]) is not int or saved["version"] != 1
                    or type(saved["revision"]) is not int or saved["revision"] != card.version
                    or not isinstance(saved["result"], dict)
                    or any(not isinstance(saved[name], str) or len(saved[name]) != 64 or not saved[name].isascii()
                           for name in ("digest", "payload"))):
                raise Failure("handover.refused", kind="ReceiptUnverified")
        except (ValueError, TypeError, RecursionError):
            raise Failure("handover.refused", kind="ReceiptUnverified") from None
        answer = saved["result"]
        expected = self._result_digest(given["account"], request, card, task, saved["payload"], answer)
        if not secrets.compare_digest(saved["digest"], expected):
            raise Failure("handover.refused", kind="ReceiptUnverified")
        # A new-matter receipt binds its resulting scope too. Check that the current
        # account can still reach it before disclosing an exact or conflicting retry.
        self._check_scope(db, {"account": given["account"],
                               "matter": answer.get("matter", given.get("matter")),
                               "turn": answer.get("turn", given.get("turn"))})
        if not secrets.compare_digest(saved["payload"], self._payload_digest(given, request, card, task)):
            raise Failure("handover.refused", kind="RequestConflict")
        return answer

    def _check_scope(self, db: sqlite3.Connection, given: Answer) -> None:
        account, matter, turn = given["account"], given.get("matter"), given.get("turn")
        if matter and matter != "new":
            self._owned(db, account, matter)
        if turn:
            actual = self._owned_turn(db, account, turn)["matter"]
            self._owned(db, account, actual)
            if matter and matter != "new" and actual != matter:
                raise Failure("access.not_yours")

    @staticmethod
    def _inbox_revision(db: sqlite3.Connection, matter: str) -> int:
        return db.execute("SELECT coalesce(max(number), 0) FROM entry WHERE matter = ? AND whose = 'message'", (matter,)).fetchone()[0]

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
        row = db.execute("SELECT turn.* FROM turn JOIN matter ON matter.id = turn.matter AND matter.account = turn.account "
                         "WHERE turn.id = ? AND matter.state <> 'deleted'", (turn,)).fetchone()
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

    @staticmethod
    def _ahead(db: sqlite3.Connection, turn: str) -> int:
        return db.execute("SELECT count(*) FROM turn AS other "
                          "JOIN matter ON matter.id = other.matter AND matter.account = other.account "
                          "CROSS JOIN turn AS this WHERE this.id = ? AND other.state = 'waiting' "
                          "AND matter.state <> 'deleted' AND other.in_line < this.in_line", (turn,)).fetchone()[0]
