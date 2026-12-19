"""P5's immutable possible issue and conditional consumption (S43)."""
from __future__ import annotations

from nm.matter_store.cards import H63, H64
from nm.matter_store.shared import moment_now
from nm.shared.failures import Failure


class Presentation:
    def __init__(self, database, key):
        super().__init__(database, key)
        self.issue_prepare = self._writes(H63, "issue_prepare", self._issue_prepare)
        self.issue_consume = self._writes(H64, "issue_consume", self._issue_consume)
        self.issue_unsent = self._writes(H64, "issue_unsent", self._issue_unsent)
        self.issue_confirm = self._writes(H64, "issue_confirm", self._issue_confirm)

    def _scope_issue(self, db, account, matter, browser, view):
        self._check_scope(db, {"account": account, "matter": matter})
        if matter:
            self._check_view(db, {"account": account, "matter": matter, "browser": browser, "view": view})

    def _issue_prepare(self, db, *, delivery, account, guard, digest, rendition, caution, matter=None, browser=None, view=None):
        self._scope_issue(db, account, matter, browser, view)
        if db.execute("SELECT 1 FROM private_delivery WHERE id=?", (delivery,)).fetchone():
            raise Failure("access.not_yours")
        db.execute("INSERT INTO private_delivery VALUES (?,?,?,?,?,?,?,?,?,?,'possible')",
                   (delivery, account, matter, browser, view, guard, digest,
                    self._key.lock(rendition, f"delivery/{delivery}/rendition"), caution, moment_now()))
        return {}

    def _current_issue(self, db, delivery, account, guard, matter, browser, view):
        self._scope_issue(db, account, matter, browser, view)
        row = db.execute("SELECT * FROM private_delivery WHERE id=?", (delivery,)).fetchone()
        if row is None or (row["account"], row["matter"], row["browser"], row["view"], row["guard"]) != (
                account, matter, browser, view, guard):
            raise Failure("access.not_yours")
        return row

    def _issue_consume(self, db, *, delivery, account, guard, matter=None, browser=None, view=None):
        row = self._current_issue(db, delivery, account, guard, matter, browser, view)
        if row["state"] != "possible":
            raise Failure("access.not_yours")
        db.execute("UPDATE private_delivery SET state='consumed' WHERE id=?", (delivery,))
        return {}

    def _issue_confirm(self, db, *, delivery, account, guard, matter=None, browser=None, view=None):
        row = db.execute("SELECT * FROM private_delivery WHERE id=?", (delivery,)).fetchone()
        if (row is None or (row["account"], row["matter"], row["browser"], row["view"], row["guard"]) != (
                account, matter, browser, view, guard) or row["state"] not in ("consumed", "confirmed")):
            raise Failure("access.not_yours")
        db.execute("UPDATE private_delivery SET state='confirmed' WHERE id=?", (delivery,))
        return {}

    def _issue_unsent(self, db, *, delivery, account, guard, matter=None, browser=None, view=None):
        # A terminal pre-write outcome identifies the old issue precisely.
        # Its old view need not still be open.
        row = db.execute("SELECT * FROM private_delivery WHERE id=?", (delivery,)).fetchone()
        if (row is None or (row["account"], row["matter"], row["browser"], row["view"], row["guard"]) !=
                (account, matter, browser, view, guard) or row["state"] not in ("possible", "unsent")):
            raise Failure("access.not_yours")
        db.execute("UPDATE private_delivery SET state='unsent' WHERE id=?", (delivery,))
        return {}
