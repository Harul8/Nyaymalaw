"""P12's independent schedule, coded incident view and original-clock retention (S19)."""
from __future__ import annotations

import re
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from nm.records.cards import H34, H36
from nm.records.journal import Gap, deadline
from nm.records.privacy import receipt_mark, scope_mark
from nm.shared import clock, identifiers
from nm.shared.failures import Failure
from nm.shared.rehearsal import release

if TYPE_CHECKING:
    from nm.records.book import Book

CHECKPOINT_SECONDS = 6 * 60 * 60
CHECKPOINT_GRACE_SECONDS = 4 * 60 * 60
WATCH_SECONDS = 60
PROBE_SECONDS = 5 * 60
REPEAT_SECONDS = 60 * 60
_PLANS = {"checkpoint": (CHECKPOINT_SECONDS, CHECKPOINT_GRACE_SECONDS, "store.backup_failed")}
_FINGERPRINT = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Incident:
    job: str
    due: str
    deadline: str
    reason: str
    began: str | None
    finished: str | None
    detected: str | None
    alert: str


@dataclass(frozen=True)
class Observation:
    working: bool
    worker_at: str | None
    records_problem: bool
    incidents: tuple[Incident, ...]
    worker_build: str | None = None
    worker_state: str = "unconfigured"


class Operations:
    """Only P12 reads the records tables. External monitoring sees the boolean alone."""

    def __init__(self, book: Book):
        self._book = book

    def _db(self):
        db = self._book._database
        if db is None:
            raise Failure("records.unwritable")
        return db

    def _write(self, work):
        with self._book._lock:
            def checked(tx):
                self._book._check_clock(tx)
                return work(tx)
            try:
                return self._db().write(checked)
            except Gap:
                self._book._alert_gap()
                raise Failure("records.unwritable") from None

    def configured(self) -> bool:
        with self._db().reading() as db:
            return db.execute("SELECT 1 FROM schedule LIMIT 1").fetchone() is not None

    def configure_checkpoint(self, first_due: datetime) -> None:
        """An explicit installed schedule. Restart and an omitted occurrence cannot change its anchor.

        This is an approved synthetic preparation operation; it cannot select a backup destination.
        """
        anchor = clock.written(first_due)
        now = clock.written(clock.now())
        if first_due.microsecond:
            raise Failure("handover.refused")

        def configure(db):
            old = db.execute("SELECT first_due,interval_seconds,grace_seconds FROM schedule WHERE job='checkpoint'").fetchone()
            wanted = (anchor, CHECKPOINT_SECONDS, CHECKPOINT_GRACE_SECONDS)
            if old is not None and tuple(old) != wanted:
                raise Failure("handover.refused")
            if old is None and anchor < now:
                raise Failure("handover.refused")
            db.execute("INSERT INTO schedule VALUES ('checkpoint',?,?,?) ON CONFLICT DO NOTHING", wanted)
        self._write(configure)

    @staticmethod
    def _due(plan, now: datetime):
        """Enumerate the independent live-year due set, bounded by the fixed six-hour cadence."""
        anchor = clock.read(plan["first_due"])
        interval = timedelta(seconds=plan["interval_seconds"])
        grace = timedelta(seconds=plan["grace_seconds"])
        # The oldest possibly live date. Leap anniversaries are checked individually below.
        first = max(0, (now - timedelta(days=366) - anchor) // interval)
        end = (now - anchor) // interval
        for index in range(first, end + 1):
            due = anchor + index * interval
            written = clock.written(due)
            if clock.written(now) < deadline(written):
                yield written, clock.written(due + grace)

    @staticmethod
    def _plans(db):
        plans = db.execute("SELECT * FROM schedule ORDER BY job").fetchall()
        for plan in plans:
            job = plan["job"]
            if (job not in _PLANS or (plan["interval_seconds"], plan["grace_seconds"]) != _PLANS[job][:2]):
                raise Failure("store.version_unknown")
        return plans

    @classmethod
    def _due_row(cls, db, job: str, due: str, now: datetime) -> str:
        for plan in cls._plans(db):
            if plan["job"] == job:
                for expected, cutoff in cls._due(plan, now):
                    if expected == due:
                        return cutoff
        raise Failure("handover.refused")

    @staticmethod
    def _ensure(db, job: str, due: str, cutoff: str):
        db.execute("INSERT INTO scheduled_work (job,due,deadline) VALUES (?,?,?) ON CONFLICT DO NOTHING",
                   (job, due, cutoff))
        row = db.execute("SELECT * FROM scheduled_work WHERE job=? AND due=?", (job, due)).fetchone()
        if row["deadline"] != cutoff:
            raise Failure("records.unwritable")
        return row

    def start(self, job: str, due: str) -> None:
        """Start or resume the same expected occurrence, never an arbitrary job."""
        now = clock.now()

        def start(db):
            cutoff = self._due_row(db, job, due, now)
            row = self._ensure(db, job, due, cutoff)
            if row["finished"] is not None:
                raise Failure("handover.refused")
            db.execute("UPDATE scheduled_work SET started=coalesce(started,?) WHERE job=? AND due=?",
                       (clock.written(now), job, due))
        self._write(start)

    def complete(self, job: str, due: str, receipt: str) -> None:
        """Resolution needs a started occurrence and its actual verified receipt. Replay has one result."""
        if not isinstance(receipt, str) or not _FINGERPRINT.fullmatch(receipt):
            raise Failure("handover.refused")
        now = clock.now()

        def finish(db):
            cutoff = self._due_row(db, job, due, now)
            row = self._ensure(db, job, due, cutoff)
            if row["started"] is None or (row["finished"] is not None and row["receipt"] != receipt):
                raise Failure("handover.refused")
            if row["finished"] is not None:
                return
            written = clock.written(now)
            if written >= cutoff:
                # A late success closes the incident, but cannot remove its original missed deadline.
                db.execute("UPDATE scheduled_work SET detected=coalesce(detected,?),reason=coalesce(reason,?) WHERE job=? AND due=?",
                           (written, _PLANS[job][2], job, due))
            db.execute("UPDATE scheduled_work SET finished=?,receipt=? WHERE job=? AND due=?", (written, receipt, job, due))
        self._write(finish)

    def observe(self, deliver: Callable[[tuple[Incident, ...]], bool] | None = None) -> Observation:
        """One watchdog check, including work that never produced its first event.

        The delivery callback is a local synthetic transport only. No mail route is selected here.
        """
        now = clock.now()
        written = clock.written(now)

        def detect(db):
            plans = self._plans(db)
            if plans:
                working = not (self._book.gap or self._book.unavailable or self._book.recovering)
                prior = db.execute("SELECT at FROM worker_probe WHERE worker='worker'").fetchone()
                if prior and prior["at"] > written:
                    raise Gap
                db.execute("INSERT INTO worker_probe VALUES ('worker',?,?,?) ON CONFLICT(worker) DO UPDATE SET "
                           "at=excluded.at,build=excluded.build,working=excluded.working",
                           (written, release(), int(working)))
                existing = {(row["job"], row["due"]): row for row in db.execute("SELECT * FROM scheduled_work").fetchall()}
                for plan in plans:
                    missing = []
                    for due, cutoff in self._due(plan, now):
                        job = plan["job"]
                        row = existing.get((job, due))
                        if row is None:
                            missing.append((job, due, cutoff))
                        elif row["deadline"] != cutoff:
                            raise Failure("records.unwritable")
                    db.executemany("INSERT INTO scheduled_work (job,due,deadline) VALUES (?,?,?) ON CONFLICT DO NOTHING", missing)
                    db.execute("UPDATE scheduled_work SET detected=?,reason=? WHERE job=? AND deadline<=? "
                               "AND finished IS NULL AND detected IS NULL", (written, _PLANS[plan["job"]][2], plan["job"], written))
            return self._observation(db, now)

        view = self._write(detect)
        pending = tuple(one for one in view.incidents if one.finished is None and one.detected is not None)
        if pending:
            self._alert(pending, deliver, now)
        return self.status()

    def _alert(self, incidents: tuple[Incident, ...], deliver: Callable[[tuple[Incident, ...]], bool] | None, now: datetime) -> None:
        """Reserve a prompt first alert and a bounded repeat outside the retriable database transaction."""
        written = clock.written(now)
        retry_before = clock.written(now - timedelta(seconds=REPEAT_SECONDS))
        def claim(db):
            batch = []
            for incident in incidents:
                identity = (incident.job, incident.due)
                row = db.execute("SELECT finished,alert_at FROM scheduled_work WHERE job=? AND due=?", identity).fetchone()
                if row is not None and row["finished"] is None and (not row["alert_at"] or row["alert_at"] <= retry_before):
                    db.execute("UPDATE scheduled_work SET alert_state='attempting',alert_at=? WHERE job=? AND due=?", (written, *identity))
                    batch.append(incident)
            return tuple(batch)

        batch = self._write(claim)
        if not batch:
            return
        from nm.records.book import say
        oldest = min(batch, key=lambda item: item.due)
        say(self._book._program, f"FAILED {oldest.reason}: {len(batch)} missed checkpoints; oldest due {oldest.due}, deadline {oldest.deadline}")
        try:
            sent = deliver is not None and deliver(batch) is True
        except Exception as error:
            # Failure of the alert route must not expose provider text or recursively alert about itself.
            self._book.record_failure(error, part="records", step="H74 alert")
            sent = False

        def settle(db):
            db.executemany("UPDATE scheduled_work SET alert_state=? WHERE job=? AND due=? AND alert_at=? AND alert_state='attempting'",
                           [("delivered" if sent else "failed", one.job, one.due, written) for one in batch])
        self._write(settle)

    def _observation(self, db, now: datetime) -> Observation:
        written = clock.written(now)
        plans = self._plans(db)
        problem = (self._book.gap or self._book.unavailable or self._book.recovering
                   or db.execute("SELECT 1 FROM actual_reconciliation_hold").fetchone() is not None)
        if not plans:
            return Observation(not problem, None, bool(problem), ())
        rows = {(row["job"], row["due"]): row for row in db.execute("SELECT * FROM scheduled_work").fetchall()}
        incidents = []
        for plan in plans:
            job = plan["job"]
            for due, cutoff in self._due(plan, now):
                row = rows.get((job, due))
                if row is not None and row["deadline"] != cutoff:
                    raise Failure("records.unwritable")
                if (row is not None and row["detected"]) or (written >= cutoff and (row is None or not row["finished"])):
                    incidents.append(Incident(job, due, cutoff, _PLANS[job][2], row["started"] if row else None,
                                              row["finished"] if row else None, row["detected"] if row else None,
                                              row["alert_state"] if row else "pending"))
        worker = db.execute("SELECT at,build,working FROM worker_probe WHERE worker='worker'").fetchone()
        timely = bool(worker and 0 <= (now - clock.read(worker["at"])).total_seconds() < PROBE_SECONDS)
        if not worker:
            state = "missing"
        elif not timely:
            state = "stale"
        elif worker["build"] != release():
            state = "build_mismatch"
        else:
            state = "current" if worker["working"] else "failed"
        return Observation(state == "current" and not problem and not any(one.finished is None for one in incidents),
                           worker["at"] if worker else None, bool(problem), tuple(incidents),
                           worker["build"] if worker else None, state)

    def status(self) -> Observation:
        """Read-only independent schedule observation. H37 publishes only .working."""
        with self._db().reading() as db:
            self._book._check_clock(db)
            return self._observation(db, clock.now())

    @staticmethod
    def _health(view: Observation) -> dict[str, Any]:
        return {"working": view.working, "worker": view.worker_state, "worker_at": view.worker_at,
                "worker_build": view.worker_build, "records_problem": view.records_problem}

    def anonymize(self, *, account: str, operation: str, frozen_at: str, matters: list[str]) -> dict[str, str]:
        """P2 supplies the authenticated combined receipt's scope, never a browser command."""
        if clock.written(clock.read(frozen_at)) != frozen_at or clock.written(clock.now()) < frozen_at:
            raise Failure("handover.refused")
        mark = scope_mark("account", account)
        receipt = receipt_mark(account, operation, frozen_at, matters)

        def known(db):
            old = db.execute("SELECT receipt FROM diagnostic_denial WHERE fingerprint=?", (mark,)).fetchone()
            if old and old[0] != receipt:
                raise Failure("store.file_damaged")
            return old is not None

        with self._db().reading() as db:
            if known(db):
                return {"state": "current"}

        def anonymize(db):
            if known(db):
                return {"state": "current"}
            inherited = db.execute("SELECT DISTINCT trial,role,revision FROM evaluation_attempt WHERE account=?",
                                   (account,)).fetchall()
            children = set(matters)
            for key in [mark, *(scope_mark("matter", child) for child in sorted(children))]:
                previous = db.execute("SELECT receipt FROM diagnostic_denial WHERE fingerprint=?", (key,)).fetchone()
                if previous and previous[0] != receipt:
                    raise Failure("store.file_damaged")
                db.execute("INSERT INTO diagnostic_denial VALUES (?,?) ON CONFLICT DO NOTHING", (key, receipt))
            # Wrong-scope attempts can name a sibling's matter. Only the attested
            # child set permits removing that matter link from other users' events.
            db.execute("UPDATE event SET account=NULL,matter=NULL WHERE account=?", (account,))
            db.executemany("UPDATE event SET matter=NULL WHERE matter=?", [(child,) for child in children])
            settings = {(row["trial"], row["role"], row["revision"]) for row in inherited}
            # Include proposed/approved settings which never dispatched. Preserve
            # other roles/accounts in the same synthetic trial.
            for row in db.execute("SELECT trial,role,revision,manifest FROM evaluation_setting WHERE manifest<>'{}'"):
                try:
                    saved = json.loads(row["manifest"])
                    if not isinstance(saved, dict):
                        raise ValueError
                except (ValueError, TypeError):
                    raise Failure("store.file_damaged") from None
                if saved.get("account") == account:
                    settings.add((row["trial"], row["role"], row["revision"]))
            db.executemany("UPDATE evaluation_setting SET manifest='{}',proof='' WHERE trial=? AND role=? AND revision=?",
                           sorted(settings))
            db.execute("UPDATE evaluation_attempt SET account='',matter='' WHERE account=?", (account,))
            return {"state": "applied"}

        return self._write(anonymize)

    def actual_totals_reconciled(self) -> bool:
        """Only a content-free status. Do not infer that P2 totals match unacknowledged evidence."""
        if self._book.gap or self._book.unavailable or self._book.recovering:
            return False
        with self._db().reading() as db:
            self._book._check_clock(db)
            return (db.execute("SELECT 1 FROM actual_reconciliation_hold").fetchone() is None
                    and db.execute("SELECT 1 FROM evaluation_attempt WHERE projected=0 AND account<>'' LIMIT 1").fetchone() is None)

    def owner_snapshot(self) -> dict[str, Any]:
        """Use a single P12 observation, with the H36 subrecord and H74 schedule validated together."""
        view = self.status()
        health = H36.provides("observe", lambda: self._health(view))()
        return {"health": health, "incidents": [asdict(incident) for incident in view.incidents]}

    def owner_coded_activity(self):
        """Bounded coded diagnostics and approval summaries without parent joins."""
        now = clock.written(clock.now())
        with self._db().reading() as db:
            self._book._check_clock(db)
            events = [dict(row) for row in db.execute(
                "SELECT event,at,step,part,edge,outcome,code,took,cost FROM event ORDER BY at DESC,event DESC LIMIT 100"
            ).fetchall() if row["at"] <= now < deadline(row["at"])]
            settings = [dict(row) for row in db.execute(
                "SELECT role,revision,state,digest,at FROM evaluation_setting s WHERE revision=(SELECT max(revision) "
                "FROM evaluation_setting t WHERE t.trial=s.trial AND t.role=s.role) ORDER BY at DESC LIMIT 100"
            ).fetchall() if row["at"] <= now < deadline(row["at"])]
        return {"events":events,"approvals":settings}

    def inspect_turn(self, turn: str) -> dict[str, Any]:
        """Content-free H10 projection; no join to a turn's original start, no access after original expiry.

        Caller is the owner's P3 boundary, not an anonymous HTTP route. H34 reported cost and
        final provider cost are displayed separately and never added together.
        """
        if not identifiers.is_identifier(turn, "turn"):
            raise Failure("handover.refused")
        now = clock.written(clock.now())
        with self._db().reading() as db:
            self._book._check_clock(db)
            events = [dict(row) for row in db.execute(
                "SELECT event,edge,at,step,part,agent,model,outcome,code,took,tokens_in,tokens_out,cost FROM event WHERE belongs_to=? ORDER BY at,event,edge",
                (turn,)).fetchall() if row["at"] <= now < deadline(row["at"])]
            if any((occurrence := identifiers.event_time(row["event"])) is not None and clock.written(occurrence) != row["at"]
                   for row in events):
                raise Failure("records.unwritable")
            transfers = [dict(row) for row in db.execute(
                "SELECT number,at,step,processor,material,size,outcome,code FROM outgoing WHERE belongs_to=? ORDER BY at,number",
                (turn,)).fetchall() if row["at"] <= now < deadline(row["at"])]
            expenses = [dict(row) for row in db.execute(
                """SELECT a.id,a.at,a.billing_state,c.revision,c.amount,c.final
                   FROM evaluation_attempt a LEFT JOIN evaluation_charge c ON c.attempt=a.id
                   AND c.revision=(SELECT max(revision) FROM evaluation_charge WHERE attempt=a.id)
                   WHERE a.turn=? ORDER BY a.at,a.id""", (turn,)).fetchall()
                        if row["at"] <= now < deadline(row["at"])]
        for transfer in transfers:
            if transfer["outcome"] == "done":
                transfer["state"] = "observed"
            elif transfer["outcome"] == "refused" and transfer["size"] == 0:
                transfer["state"] = "prevented"
            else:
                transfer["state"] = "possible"
        known = sum(row["amount"] for row in expenses if row["billing_state"] == "final" and row["final"] == 1)
        dates = [item["at"] for item in (*events, *transfers, *expenses)]
        return {"window": "Events still within one year. Earlier activity may have expired.",
                "first": min(dates) if dates else None, "last": max(dates) if dates else None,
                "events": events, "transfers": transfers, "expenses": expenses,
                "records_pending": self._book.gap or self._book.recovering or self._book.unavailable,
                "known_subtotal": known, "pending_costs": sum(row["billing_state"] == "pending" for row in expenses),
                "disputed_costs": sum(row["billing_state"] == "disputed" for row in expenses)}

    def expiry_due(self) -> bool:
        """A cheap read-only check before opening a maintenance transaction."""
        now = clock.now()
        written = clock.written(now)
        candidate = clock.written(now - timedelta(days=365))
        with self._db().reading() as db:
            rows = db.execute("SELECT at FROM event WHERE at<=? UNION ALL SELECT at FROM outgoing WHERE at<=? "
                              "UNION ALL SELECT due FROM scheduled_work WHERE due<=? "
                              "UNION ALL SELECT at FROM evaluation_setting WHERE at<=? AND manifest<>'{}'",
                              (candidate, candidate, candidate, candidate))
            return any(written >= deadline(row[0]) for row in rows)

    def expire(self) -> dict[str, int]:
        """Erase original-year diagnostic positions. Preserve only live aggregate exposure and unresolved counts."""
        now = clock.now()
        written = clock.written(now)
        candidate = clock.written(now - timedelta(days=365))

        def remove(db):
            events = [(row["event"], row["edge"]) for row in db.execute("SELECT event,edge,at FROM event WHERE at<=?", (candidate,))
                      if written >= deadline(row["at"])]
            outgoing = [(row["number"],) for row in db.execute(
                "SELECT number,at FROM outgoing WHERE at<=? AND NOT EXISTS (SELECT 1 FROM evaluation_attempt WHERE id=outgoing.number)", (candidate,))
                        if written >= deadline(row["at"])]
            expired_attempts = [dict(row) for row in db.execute(
                """SELECT a.id,a.trial,a.at,a.account,a.maximum,a.billing_state,a.projected,c.final,c.amount
                   FROM evaluation_attempt a LEFT JOIN evaluation_charge c ON c.attempt=a.id
                       AND c.revision=(SELECT max(revision) FROM evaluation_charge WHERE attempt=a.id) WHERE a.at<=?""",
                (candidate,)) if written >= deadline(row["at"])]
            totals = {}
            unresolved = 0
            for row in expired_attempts:
                final = row["billing_state"] == "final" and row["final"] == 1
                exposure, pending = totals.get(row["trial"], (0, 0))
                missing = int(not final or (bool(row["account"]) and not row["projected"]))
                totals[row["trial"]] = exposure + (row["amount"] if final else row["maximum"]), pending + missing
                unresolved += missing
            db.executemany("""INSERT INTO evaluation_retired VALUES (?,?,?) ON CONFLICT(trial) DO UPDATE SET
                             exposure=evaluation_retired.exposure+excluded.exposure,
                             unresolved=evaluation_retired.unresolved+excluded.unresolved""",
                           [(trial, exposure, pending) for trial, (exposure, pending) in totals.items()])
            attempts = [(row["id"],) for row in expired_attempts]
            # Detach every child first, including other expired descendants. The partial index
            # distinguishes a surviving retry from a fresh root; the retired trial cannot send.
            db.executemany("UPDATE evaluation_attempt SET previous=NULL,previous_expired=1 WHERE previous=?", attempts)
            db.executemany("DELETE FROM evaluation_retry WHERE previous=?", attempts)
            db.executemany("DELETE FROM evaluation_charge WHERE attempt=?", attempts)
            db.executemany("DELETE FROM evaluation_attempt WHERE id=?", attempts)
            db.executemany("DELETE FROM outgoing WHERE number=?", attempts)
            if unresolved:
                # The content-free failure and the irreversible detail retirement commit together.
                # Its aggregate qualification survives expiry of the diagnostic failure itself.
                db.execute("INSERT INTO actual_reconciliation_hold VALUES (1) ON CONFLICT DO NOTHING")
                def record_expiry(**fields):
                    occurrence = identifiers.event_time(fields["event"])
                    assert occurrence is not None
                    self._book._insert(db, "event", fields | {"at": clock.written(occurrence), "code_version": release()})
                    return {}
                H34.provides("write", record_expiry)(event=identifiers.new("event"), edge="end",
                    belongs_to=self._book.run, step="H72 apply", part="records", outcome="failed",
                    code="records.balance_differs", error="ExpiredUnreconciledCost")
            # An expired approval row may still be the FK source for a later live attempt.
            # Retain only that opaque key/digest and original deadline; discard its manifest and proof.
            settings = [(row["trial"], row["role"], row["revision"]) for row in db.execute(
                "SELECT trial,role,revision,at FROM evaluation_setting WHERE at<=?", (candidate,)) if written >= deadline(row["at"])]
            db.executemany("""UPDATE evaluation_setting SET manifest='{}',proof='' WHERE trial=? AND role=? AND revision=?""", settings)
            db.executemany("""DELETE FROM evaluation_setting WHERE trial=? AND role=? AND revision=?
                            AND NOT EXISTS (SELECT 1 FROM evaluation_attempt a WHERE a.trial=evaluation_setting.trial
                            AND a.role=evaluation_setting.role AND a.revision=evaluation_setting.revision)""", settings)
            db.execute("""DELETE FROM evaluation_retired WHERE
                        NOT EXISTS (SELECT 1 FROM evaluation_attempt a WHERE a.trial=evaluation_retired.trial)
                        AND NOT EXISTS (SELECT 1 FROM evaluation_setting s WHERE s.trial=evaluation_retired.trial)""")
            expired_work = [(row["job"], row["due"]) for row in db.execute("SELECT job,due FROM scheduled_work WHERE due<=?", (candidate,))
                            if written >= deadline(row["due"])]
            db.executemany("DELETE FROM event WHERE event=? AND edge=?", events)
            db.executemany("DELETE FROM outgoing WHERE number=?", outgoing)
            db.executemany("DELETE FROM scheduled_work WHERE job=? AND due=?", expired_work)
            return {"events": len(events), "transfers": len(outgoing) + len(attempts), "scheduled": len(expired_work),
                    "linked_expired_attempts": 0, "unresolved_expired_attempts": unresolved}
        return self._write(remove)
