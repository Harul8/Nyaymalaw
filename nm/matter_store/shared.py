"""What every card of the matter store shares (docs/03_design/part-05-matter-store.md, section 2.1): both sides of the card are checked, the
call's start and end are recorded, or only the end of a look that found news (DR-025), a write is one transaction, and the same request twice changes nothing.
"""
from __future__ import annotations

import json
import secrets
import sqlite3
import threading
from collections.abc import Callable
from contextlib import nullcontext
from typing import TYPE_CHECKING, Any

from nm import records
from nm.matter_store.cards import CONVERSATION
from nm.shared import clock, identifiers
from nm.shared.cards import Card
from nm.shared.database import Database
from nm.shared.failures import Failure
from nm.shared.locking import Key, issue_exclusion
from nm.shared.stamps import Stamp

if TYPE_CHECKING:
    from nm.shared.postgres import Postgres

Answer = dict[str, Any]

#: How often a call that waits for news looks for some (part-02, section 5).
LOOK_EVERY_SECONDS = 0.5
#: In SQL, of an entry `a`: the first that answers its question. A question hands its work on to that one, and to no later one (CR-13).
FIRST_ANSWER = "NOT EXISTS (SELECT 1 FROM entry sooner WHERE sooner.matter=a.matter AND sooner.answers=a.answers AND sooner.number<a.number)"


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
                if "account" in given:
                    self._account_available(db, given["account"])
                return work(db, **given)
        return self._provide(card, task, in_one_look, news)

    def _writes(self, card: Card, task: str, work: Callable[..., Answer]) -> Callable[..., Answer]:
        def in_one_transaction(**original: Any) -> Answer:
            def save(db, proposed_matter=None):
                given = original.copy()
                if "account" in given:
                    self._account_available(db, given["account"])
                request = given.pop("request", None)
                if card.number == "H28" and task == "save_step" and bool(request) != bool(given.get("hold")):
                    # A fenced usage observation has a stable ID. The legacy
                    # internal read-back fixture cannot persist its private output
                    # in a generic receipt.
                    raise Failure("handover.refused")
                if request:
                    self._check_scope(db, given)
                    self._check_view(db, given)
                    before = self._answered(db, given, request, card, task)
                    if before is not None:
                        return before
                    given.pop("browser", None)
                    given.pop("view", None)
                answer = work(db, **given, new_matter=proposed_matter) if proposed_matter is not None else work(db, **given)
                if request:
                    body = self._payload_digest(given, request, card, task)
                    receipt_answer = answer
                    if card.number == "H3" and task == "paper_dictate":
                        # The unsent draft belongs only to the disposable, encrypted
                        # staging packet. Its receipt proves the outcome, not its text.
                        receipt_answer = {name: value for name, value in answer.items() if name != "text"}
                    receipt = {"version": 1, "revision": card.version, "result": receipt_answer, "payload": body,
                               "digest": self._result_digest(given["account"], request, card, task, body, receipt_answer)}
                    db.execute("INSERT INTO request VALUES (?, ?, ?, ?, ?)",
                               (given["account"], request, f"{card.number} {self._operation_task(task)}", json.dumps(receipt), moment_now()))
                    # A content-free receipt still has a parent. Keep the
                    # association so confirmed deletion can remove just that
                    # parent's receipts without touching a sibling.
                    parent = answer.get("matter") or given.get("matter")
                    if not identifiers.is_identifier(parent, "matter") and given.get("turn"):
                        row = db.execute("SELECT matter FROM turn WHERE id=?", (given["turn"],)).fetchone()
                        parent = row["matter"] if row else None
                    if identifiers.is_identifier(parent, "matter"):
                        db.execute("INSERT INTO request_scope VALUES (?,?,?)", (given["account"], request, parent))
                return answer
            user_control = card.number == "H48" and task in ("stop", "continue", "control", "control_in_view")
            # The same account exclusion orders the Stop against a provider's
            # bounded first write and a final checked issue.
            with issue_exclusion(self._key, original["account"]) if user_control else nullcontext():
                recovery = getattr(self, "_recovery", None)
                if recovery is not None and recovery.protects(card, task):
                    return recovery.execute(card, task, original, save)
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

    def _payload_digest(self, given: Answer, operation: str, card: Card, task: str, version: int | None = None) -> str:
        # Absent optional fields have the same meaning as explicit null. Ordered lists
        # and exact message text keep their identity; only the keyed mark is stored.
        fields = {name: given.get(name) for name in card.tasks[task].takes if name not in ("request", "browser", "view")}
        return self._key.fingerprint("request payload 1", card.number, str(version or card.version), self._operation_task(task), operation, _canonical(fields))

    def _result_digest(self, account: str, operation: str, card: Card, task: str, body: str, answer: Answer, version: int | None = None) -> str:
        # Authenticate the recorded target independently of the supplied payload, so
        # its current authority can be checked before revealing a conflicting retry.
        return self._key.fingerprint("request receipt 1", account, card.number, str(version or card.version), self._operation_task(task), operation, body, _canonical(answer))

    @staticmethod
    def _operation_task(task: str) -> str:
        # The scoped command does not change the durable message identity.
        return "send" if task == "send_in_view" else task

    def _answered(self, db: sqlite3.Connection, given: Answer, request: str, card: Card, task: str) -> Answer | None:
        if db.execute("SELECT 1 FROM denied_request WHERE fingerprint=?",
                      (self._key.fingerprint("deleted request", given["account"], request),)).fetchone():
            raise Failure("access.not_yours")
        row = db.execute("SELECT card, answer FROM request WHERE account = ? AND number = ?", (given["account"], request)).fetchone()
        if row is None:
            protected = db.execute("SELECT recovery_revision.matter,recovery_revision.state FROM recovery_revision JOIN matter "
                                   "ON matter.id=recovery_revision.matter WHERE matter.account=? AND recovery_revision.original_request=?",
                                   (given["account"], request)).fetchone()
            if protected and not (protected["state"] == "missing" and card.number == "H3"
                                  and self._operation_task(task) == "send" and given.get("matter") == protected["matter"]):
                raise refused(f"{card.number} {task}", "request", "an original accepted request is already protected after recovery",
                              "Reopen the matter to confirm its restored history before sending a new message.")
            return None
        if row["card"] != f"{card.number} {self._operation_task(task)}":
            raise Failure("handover.refused", kind="RequestConflict")
        try:
            saved = json.loads(row["answer"])
            if (not isinstance(saved, dict) or set(saved) != {"version", "revision", "digest", "payload", "result"}
                    or type(saved["version"]) is not int or saved["version"] != 1
                    or type(saved["revision"]) is not int
                    or (saved["revision"] != card.version and not (
                        saved["revision"] == 2 and (
                            (card.number == "H3" and self._operation_task(task) == "send")
                            or (card.number == "H48" and task in ("stop", "continue", "control", "control_in_view")))))
                    or not isinstance(saved["result"], dict)
                    or any(not isinstance(saved[name], str) or len(saved[name]) != 64 or not saved[name].isascii()
                           for name in ("digest", "payload"))):
                raise Failure("handover.refused", kind="ReceiptUnverified")
        except (ValueError, TypeError, RecursionError):
            raise Failure("handover.refused", kind="ReceiptUnverified") from None
        answer = saved["result"]
        expected = self._result_digest(given["account"], request, card, task, saved["payload"], answer, saved["revision"])
        if not secrets.compare_digest(saved["digest"], expected):
            raise Failure("handover.refused", kind="ReceiptUnverified")
        # A new-matter receipt binds its resulting scope too. Check that the current
        # account can still reach it before disclosing an exact or conflicting retry.
        self._check_scope(db, {"account": given["account"],
                               "matter": answer.get("matter", given.get("matter")),
                               "turn": answer.get("turn", given.get("turn"))})
        if not secrets.compare_digest(saved["payload"], self._payload_digest(given, request, card, task, saved["revision"])):
            raise Failure("handover.refused", kind="RequestConflict")
        return answer

    @staticmethod
    def _check_view(db: sqlite3.Connection, given: Answer) -> None:
        browser, view = given.get("browser"), given.get("view")
        if browser is None and view is None:
            return  # scoped internal calls, never the browser endpoint
        if not browser or not view:
            raise Failure("access.not_yours")
        row = db.execute("SELECT account,matter,view,expires FROM browser_view WHERE browser=?", (browser,)).fetchone()
        if not row or (row["account"], row["matter"], row["view"]) != (given["account"], given["matter"], view) or row["expires"] <= moment_now():
            raise Failure("access.not_yours")
        if "binding" in given and given["binding"] != view:
            raise Failure("access.not_yours")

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
    def _legal_work(db: sqlite3.Connection, matter: str) -> bool:
        """Whether the lead has taken anything in this conversation for legal work: it has given a reply that is not a natural answer
        (CR-02), or, in work still under way, has used its tools, or handed in an answer whose papers are looked at again (CR-05) or that is
        read independently. The page shows the conversation alone until then: no board, no papers' panel (the owner's word, 23 December
        2026)."""
        return bool(db.execute("SELECT EXISTS (SELECT 1 FROM reply WHERE matter = ? AND form <> ?) OR EXISTS (SELECT 1 FROM step WHERE "
                               "matter = ? AND (name LIKE ? OR name LIKE ? OR name LIKE ?))",
                               (matter, CONVERSATION, matter, "%/library/%", "%/look/%", "%/review-assignment/%")).fetchone()[0])

    @staticmethod
    def _matter_revision(db: sqlite3.Connection, matter: str) -> int:
        """The latest message that bears on the matter. One that NM answered as conversation (CR-02) changes nothing in it, so work done
        before it is as current as it was."""
        return db.execute("SELECT coalesce(max(number), 0) FROM entry WHERE matter = ? AND whose = 'message' AND turn NOT IN "
                          "(SELECT e.turn FROM entry e JOIN reply r ON r.matter = e.matter AND r.number = e.number "
                          "WHERE e.matter = ? AND r.form = ?)", (matter, matter, CONVERSATION)).fetchone()[0]

    @staticmethod
    def _missing_revision(db: sqlite3.Connection, matter: str) -> sqlite3.Row | None:
        return db.execute("SELECT * FROM recovery_revision WHERE matter=? AND state='missing'", (matter,)).fetchone()

    @staticmethod
    def _account_available(db: sqlite3.Connection, account: str) -> None:
        if db.execute("SELECT 1 FROM account_denial WHERE account=?", (account,)).fetchone():
            raise Failure("access.not_yours")

    @staticmethod
    def _owned(db: sqlite3.Connection, account: str, matter: str) -> sqlite3.Row:
        """The matter, if it is this account's and not deleted. Otherwise the same answer whether it exists or not; only what is
        recorded tells the owner which it was."""
        Shared._account_available(db, account)
        row = db.execute("SELECT * FROM matter WHERE id = ?", (matter,)).fetchone()
        if row is None or row["account"] != account or row["state"] == "deleted" or Shared._prepared(db, matter):
            raise Failure("access.not_yours", kind="AnotherAccounts" if row and row["account"] != account else "NotFound")
        return row

    @staticmethod
    def _owned_turn(db: sqlite3.Connection, account: str, turn: str) -> sqlite3.Row:
        Shared._account_available(db, account)
        row = db.execute("SELECT turn.* FROM turn JOIN matter ON matter.id = turn.matter AND matter.account = turn.account "
                         "WHERE turn.id = ? AND matter.state <> 'deleted'", (turn,)).fetchone()
        if row is None or row["account"] != account or Shared._prepared(db, row["matter"]):
            raise Failure("access.not_yours", kind="AnotherAccounts" if row and row["account"] != account else "NotFound")
        return row

    @staticmethod
    def _prepared(db: sqlite3.Connection, matter: str) -> bool:
        return db.execute("SELECT 1 FROM deletion_intent WHERE matter=? AND phase='prepared' AND expires>?",
                          (matter, moment_now())).fetchone() is not None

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
        """How many turns wait before this one. A later reading (CR-17) has a place of its own, and nothing waits for it."""
        return db.execute("SELECT count(*) FROM turn AS other "
                          "JOIN matter ON matter.id = other.matter AND matter.account = other.account "
                          "CROSS JOIN turn AS this WHERE this.id = ? AND other.state = 'waiting' "
                          "AND matter.state <> 'deleted' AND other.in_line < this.in_line AND other.id NOT IN (SELECT turn FROM later_reading) "
                          "AND NOT EXISTS (SELECT 1 FROM deletion_intent d WHERE d.matter=matter.id AND d.phase='prepared' AND d.expires>?)",
                          (turn, moment_now())).fetchone()[0]
