"""How events and outgoing-data entries are written (docs/03_design/part-12-records.md; data.md, section 3, rule 6)."""
from __future__ import annotations

import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from nm.records.cards import H34, H35
from nm.records.journal import Gap, Journal, deadline
from nm.records.privacy import redact_event
from nm.records.operations import Operations
from nm.records.shape import NAME, SHAPE
from nm.shared import clock, failures, identifiers
from nm.shared.database import Connection, Database
from nm.shared.failures import Failure
from nm.shared.rehearsal import release

if TYPE_CHECKING:
    from nm.shared.postgres import Postgres, Target

#: Refused, not failed: NM did what it should.
_REFUSALS = ("access.", "handover.refused")


def say(program: str, words: str) -> None:
    """One line in a program's own log. The words are the code's own, and never a matter's."""
    print(f"{clock.now():%Y-%m-%d %H:%M:%S} IST  {program}: {words}", file=sys.stderr, flush=True)


def _ending(error: BaseException) -> dict[str, Any]:
    seen = failures.seen(error)
    return {"outcome": "refused" if seen.code.startswith(_REFUSALS) else "failed", "code": seen.code, "error": seen.kind, "place": seen.place}


def _say_failed(program: str, ending: dict[str, Any]) -> None:
    say(program, f"FAILED {ending['code']} ({ending['error']} at {ending['place']})")


def ending_occurrence(event: str) -> str:
    """A genuinely new end of work can occur after its start event has expired.

    Internal lifecycle callers still hold the running work. Its late terminal
    observation gets a new occurrence, linked to the same job or turn.
    """
    began = identifiers.event_time(event)
    if began is not None and clock.written(clock.now()) >= deadline(clock.written(began)):
        return identifiers.new("event")
    return event


class Step:
    """A step under way. What it learns on the way goes into its end: the outcome, the tokens, the cost."""

    def __init__(self, event: str, program: str, learned: dict[str, Any]):
        self.event, self._learned, self._program = event, learned, program

    def ends(self, **learned: Any) -> None:
        if set(learned) - {"tokens_in", "tokens_out", "cost", "labels", "account", "outcome", "instructions", "model"}:
            raise Failure("handover.refused")
        if "model" in learned:
            from nm.gateway.cards import MODEL_NAMES
            model = learned["model"]
            if not isinstance(model, str) or (model not in ("stand-in", "stand-in-review") and model not in MODEL_NAMES):
                raise Failure("handover.refused")
        self._learned |= learned

    def fails(self, error: BaseException) -> failures.Seen:
        """The step ends with this failure, and the program goes on: it has something to tell whoever asked. A refusal is recorded, but is
        no fault of NM's, so the program's log says nothing of it."""
        self._learned |= _ending(error)
        if self._learned["outcome"] == "failed":
            _say_failed(self._program, self._learned)
        return failures.seen(error)


class Book:
    """One program's way into the records file. When the file cannot be written, each line goes to the program's own emergency file,
    which no other program writes, and moves across, in order, once it can."""

    def __init__(self, program: str, database: Database | Postgres | None, emergency: Path | None, *, positions=None, restored=False):
        self._program, self._database, self._emergency = program, database, emergency
        self._lock = threading.RLock()
        self.unavailable = self.gap = self.recovering = False
        self._latest = ""
        self._positions = positions
        #: The program's own run is a job, so that what belongs to no turn or request still belongs to something.
        self.run = identifiers.new("job")
        self.event = H34.provides("write", self._submitted)
        self._diagnostic = H34.provides("write", self._event)
        self.outgoing = H35.provides("write", self._outgoing)
        self.finish_outgoing = H35.provides("finish", self._finish_outgoing)
        self.operations = Operations(self)
        if restored and positions is not None:
            self.reconcile_protected()

    @classmethod
    def in_folder(cls, program: str, folder: Path, *, positions=None, restored=False) -> Book:
        return cls(program, Database(folder / NAME, SHAPE), folder / f"records-emergency-{program.replace(' ', '-')}.jsonl",
                   positions=positions, restored=restored)

    @classmethod
    def on_target(cls, program: str, target: Target, folder: Path, *, positions=None, restored=False) -> Book:
        from nm.shared.postgres import Postgres
        return cls(program, Postgres(target, SHAPE, None), folder / f"records-emergency-{program.replace(' ', '-')}.jsonl",
                   positions=positions, restored=restored)

    def close(self) -> None:
        if self._database is not None:
            self._database.close()

    def start_run(self, event: str, part: str, stopping: threading.Event) -> bool:
        """Recover a locally owned start occurrence before admitting ordinary work."""
        for attempt in range(3):
            if stopping.is_set():
                return False
            self._diagnostic(event=event, edge="start", belongs_to=self.run, step="run", part=part)
            if self.gap or self.unavailable:
                return False
            if not self.recovering:
                return True
            if attempt == 2 or stopping.wait(0.05):
                return False
        return False

    # ------------------------------------------------------------------------------------------------------- what is recorded ---

    def _submitted(self, **fields: Any) -> dict[str, Any]:
        # Only the recorder can derive exception metadata. Model identity comes from a measured step.
        if any(fields.get(name) is not None for name in ("error", "place", "model")):
            raise Failure("handover.refused")
        return self._event(generated=False, **fields)

    def _event(self, *, generated: bool = True, **fields: Any) -> dict[str, Any]:
        if fields["part"] == "web page":
            raise Failure("handover.refused", remedy="Submit through the front door.")
        self._write("event", fields | {"labels": " ".join(fields.get("labels") or ()) or None}, generated=generated)
        return {}

    def _outgoing(self, **fields: Any) -> dict[str, Any]:
        number = identifiers.new("sending")
        self._write("outgoing", fields | {"number": number, "sources": " ".join(fields.get("sources") or ()) or None})
        return {"number": number}

    def begin_outgoing(self, **fields: Any) -> dict[str, Any]:
        """The first byte requires a durable, current local intent."""
        if self._database is None or self._emergency is None or self.gap or self.unavailable or self.recovering:
            raise Failure("records.unwritable")
        return self.outgoing(**fields, size=0, outcome="paused")

    def _finish_outgoing(self, *, number: str, size: int, outcome: str,
                         their_number: str | None = None, code: str | None = None) -> dict[str, Any]:
        if self._database is None or self._emergency is None:
            raise Failure("records.unwritable")
        with self._lock:
            if self._positions is not None:
                try:
                    self._protect_transfer_finish(number, size, outcome, their_number, code)
                except Failure:
                    self._alert_gap()
                    raise Failure("records.unwritable") from None
            def finish(db):
                self._check_clock(db)
                current = db.execute("SELECT * FROM outgoing WHERE number=?", (number,)).fetchone()
                if current is None or clock.written(clock.now()) >= deadline(current["at"]):
                    raise Gap
                result = (size, outcome, their_number, code)
                old = tuple(current[field] for field in ("size", "outcome", "their_number", "code"))
                if old == result:
                    return
                if current["outcome"] != "paused":
                    raise Gap
                db.execute("UPDATE outgoing SET size=?,outcome=?,their_number=?,code=? WHERE number=?", (*result, number))
            try:
                self._database.write(finish)
            except (Failure, Gap):
                self._alert_gap()
                raise Failure("records.unwritable") from None
        return {}

    @contextmanager
    def step(self, name: str, *, part: str, bound: int, belongs_to: str | None = None, **about: Any) -> Iterator[Step]:
        """Records a step's start, and its end however it ends. An error passes on, with its code in the end of the step."""
        if set(about) - {"account", "matter", "agent", "instructions", "labels"}:
            raise Failure("handover.refused")
        about = {"belongs_to": belongs_to or self.run, "step": name, "part": part} | about
        one = Step(identifiers.new("event"), self._program, {"outcome": "done"})
        self._diagnostic(event=one.event, edge="start", bound=bound, **about)
        with self._to_its_end(one, about):
            yield one

    @contextmanager
    def look(self, name: str, *, part: str, belongs_to: str | None = None, **about: Any) -> Iterator[Step]:
        """A look for news (DR-025). It is recorded as one event, its end, when whoever looks says `ends(outcome="done")`, because there is
        news, or when it fails. Otherwise it leaves nothing: NM looks all day, and the records would hold little else."""
        if set(about) - {"account", "matter", "agent", "instructions", "labels"} or part == "web page":
            raise Failure("handover.refused")
        one = Step(identifiers.new("event"), self._program, {})
        with self._to_its_end(one, {"belongs_to": belongs_to or self.run, "step": name, "part": part} | about):
            yield one

    @contextmanager
    def _to_its_end(self, one: Step, about: dict[str, Any]) -> Iterator[None]:
        begun = clock.running_seconds()
        try:
            yield
        except BaseException as error:
            one._learned |= _ending(error)
            raise
        finally:
            if one._learned:
                took = round((clock.running_seconds() - begun) * 1000)
                self._diagnostic(event=ending_occurrence(one.event), edge="end", took=took, **about, **one._learned)

    def record_failure(self, error: BaseException, *, part: str, step: str = "run", belongs_to: str | None = None,
                       **about: Any) -> failures.Seen:
        if set(about) - {"matter", "account", "agent", "instructions", "labels"}:
            raise Failure("handover.refused")
        ending = _ending(error)
        _say_failed(self._program, ending)
        self._diagnostic(event=identifiers.new("event"), edge="end", belongs_to=belongs_to or self.run, step=step, part=part, **about, **ending)
        return failures.seen(error)

    # ------------------------------------------------------------------------------------------------------------ how it is kept ---

    def _write(self, table: str, fields: dict[str, Any], *, generated: bool = False) -> None:
        if self._database is None or self._emergency is None:
            return
        with self._lock:
            now = clock.now()
            current = clock.written(now)
            line = {"at": current, "code_version": release()}
            line.update({name: value for name, value in fields.items() if value is not None})
            journal = Journal(self._emergency)
            try:
                if self._latest > current:
                    raise Gap
                self._latest = current
                if table == "event":
                    occurrence = identifiers.event_time(line["event"])
                    # The stable ID denotes one occurrence, including its
                    # start and end edges. Time spent is recorded separately.
                    # An old unversioned ID is still a readable reference, but
                    # cannot be submitted as a new occurrence.
                    if occurrence is None or occurrence > now or current >= deadline(clock.written(occurrence)):
                        raise Gap
                    line["at"] = clock.written(occurrence)
                journal.read(now)
                if journal.partial:
                    # A torn journal must still withhold readiness on the next
                    # startup, even if its complete prefix can be recovered.
                    if table == "event" and line["step"] == "run" and line["edge"] == "start":
                        raise Gap
                    self._alert_gap()
                repeated = False
                for row in journal.rows:
                    if table != "event":
                        continue
                    try:
                        same = self._same(row, line)
                    except Gap:
                        # A confirmed closure can remove links between an old
                        # fallback append and its exact retry. All other changes
                        # still fail closed, including an unreadable denial store.
                        with self._database.reading() as db:
                            same = self._same(redact_event(db, row), redact_event(db, line))
                            if not same:
                                raise
                    if same:
                        if current >= deadline(row["at"]):
                            raise Gap
                        repeated = True
                self._protect_diagnostic(table, line)
                try:

                    def persist(db):
                        self._check_clock(db)
                        for row in journal.rows:
                            self._insert(db, "event", row, replay=True)
                        if not repeated:
                            self._insert(db, table, line)
                    self._database.write(persist)
                except Failure as error:
                    if table != "event":
                        # An emergency diagnostic can never serve as permission to transmit.
                        raise Gap from error
                    if not repeated:
                        # The write might have committed before its acknowledgement was lost.
                        try:
                            with self._database.reading() as db:
                                self._check_clock(db)
                                line = redact_event(db, line)
                                original = self._prior(db, line)
                        except Failure:
                            # A supplied ID can be a retry. Only a locally minted occurrence is known fresh.
                            if not generated:
                                raise Gap from error
                            self._set_one_apart(journal, line, error)
                        else:
                            if original is not None and current >= deadline(original["at"]):
                                raise Gap
                            self._set_one_apart(journal, original or line, error)
                    else:
                        # The prior attempt may have stopped between writing and flushing its last line.
                        journal.append([])
                    self.recovering = True
                    self.unavailable = False
                    return
                if journal.rows or journal.partial:
                    journal.path.unlink()
                    say(self._program, f"the records file can be written again; {len(journal.rows)} lines have moved across or expired")
                self.unavailable = self.recovering = False
            except (Gap, Failure, OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
                self.unavailable = True
                self._alert_gap()
                raise Failure("records.unwritable") from None

    def _protect_diagnostic(self, table, line):
        if self._positions is None or not identifiers.is_identifier(line.get("belongs_to"), "turn"):
            return
        if table == "event" and line.get("step") == "H19 search" and line.get("outcome") == "failed":
            identity = line["event"] + "/" + line["edge"]
            # Only the original coded timeline and scoped turn, with no identifying account or matter association.
            row = {key: value for key, value in line.items() if key not in ("account", "matter", "labels")}
        elif table == "outgoing" and line["material"] == "a search query":
            identity = line["number"]
            row = dict(line)
        else:
            return
        scope = "diagnostic/" + table + "/" + identity
        payload = {"table": table, "row": row}
        head = self._positions.read(scope)
        if head:
            self._same_diagnostic(head.payload["row"], row)
            return
        self._positions.commit(scope, 0, scope, payload)

    @staticmethod
    def _same_diagnostic(original, current):
        current = dict(current)
        if any(current.get(name) != value for name, value in original.items() if name != "code_version"):
            raise Failure("records.unwritable")

    def _protect_transfer_finish(self, number, size, outcome, their_number, code):
        scope = "diagnostic/outgoing/" + number
        head = self._positions.read(scope)
        if head is None:
            return
        original = head.payload["row"]
        if deadline(original["at"]) <= clock.written(clock.now()):
            raise Failure("records.unwritable")
        final = original | {"size": size, "outcome": outcome, "their_number": their_number, "code": code}
        if head.sequence == 2:
            self._same_diagnostic(original, final)
            return
        if head.sequence != 1 or original["outcome"] != "paused":
            raise Failure("records.unwritable")
        self._positions.commit(scope, 1, scope+"/finish", {"table": "outgoing", "row": final})

    def reconcile_protected(self):
        """Recover only the explicitly witnessed original non-billable diagnostic positions."""
        if self._positions is None or self._database is None:
            return
        now = clock.written(clock.now())
        heads = self._positions.heads("diagnostic/")
        def recover(db):
            for head in heads:
                table, row = head.payload["table"], head.payload["row"]
                if row["at"] > now or deadline(row["at"]) <= now:
                    continue
                if table == "event":
                    previous = db.execute("SELECT * FROM event WHERE event=? AND edge=?", (row["event"],row["edge"])).fetchone()
                    if previous:
                        self._same_diagnostic(row, previous)
                    else:
                        self._insert(db,"event",row,replay=True)
                elif table == "outgoing":
                    previous = db.execute("SELECT * FROM outgoing WHERE number=?", (row["number"],)).fetchone()
                    if not previous:
                        self._insert(db,"outgoing",row,replay=True)
                    elif previous["outcome"] == "paused" and head.sequence == 2:
                        self._same_diagnostic({k:v for k,v in row.items() if k not in ("size","outcome","their_number","code")}, previous)
                        db.execute("UPDATE outgoing SET size=?,outcome=?,their_number=?,code=? WHERE number=?",
                                   (row["size"],row["outcome"],row.get("their_number"),row.get("code"),row["number"]))
                    else:
                        self._same_diagnostic(row,previous)
                else:
                    raise Failure("records.unwritable")
        if heads:
            self._database.write(recover)
        self._positions.expire_diagnostics()

    def attach_positions(self, positions):
        self._positions = positions
        if self._positions is not None:
            self.reconcile_protected()

    def _alert_gap(self) -> None:
        self.gap = True
        say(self._program, "FAILED records.unwritable: evidence gap, reconcile affected operations")

    @staticmethod
    def _check_clock(db: Connection) -> None:
        latest = db.execute("SELECT coalesce(max(last_at),'') FROM (SELECT max(at) AS last_at FROM event "
                            "UNION ALL SELECT max(at) FROM outgoing) AS latest").fetchone()[0]
        if latest > clock.written(clock.now()):
            raise Gap

    @staticmethod
    def _same(prior: dict[str, Any], row: dict[str, Any]) -> bool:
        if (prior["event"], prior["edge"]) != (row["event"], row["edge"]):
            return False
        generated = {"at", "code_version"}
        if {k: v for k, v in prior.items() if k not in generated} != {k: v for k, v in row.items() if k not in generated}:
            raise Gap
        return True

    @staticmethod
    def _prior(db: Connection, row: dict[str, Any]) -> dict[str, Any] | None:
        prior = db.execute("SELECT * FROM event WHERE event=? AND edge=?", (row["event"], row["edge"])).fetchone()
        if prior is None:
            return None
        original = {key: value for key, value in dict(prior).items() if key != "rowid" and value is not None}
        original = redact_event(db, original)
        Book._same(original, redact_event(db, row))
        return original

    @staticmethod
    def _insert(db: Connection, table: str, row: dict[str, Any], *, replay: bool = False) -> None:
        # Rows come only from a checked card or authenticated local replay. Confirm uncertain commits in full.
        if table == "event":
            row = redact_event(db, row)
            prior = Book._prior(db, row)
            if prior is not None:
                original = min(prior["at"], row["at"])
                if not replay and clock.written(clock.now()) >= deadline(original):
                    raise Gap
                # Old authenticated emergency entries from earlier code may
                # be older than the primary's time. Repair that clock before
                # acknowledging the journal even when the detail has expired.
                if row["at"] < prior["at"]:
                    db.execute("UPDATE event SET at=?, code_version=? WHERE event=? AND edge=?",
                               (row["at"], row["code_version"], row["event"], row["edge"]))
                return
            if replay and clock.written(clock.now()) >= deadline(row["at"]):
                return
        db.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))

    def _set_one_apart(self, journal: Journal, line: dict[str, Any], failure: Failure) -> None:
        lines = [line]
        if not journal.rows:
            occurrence = identifiers.new("event")
            began = identifiers.event_time(occurrence)
            assert began is not None
            say(self._program, f"FAILED records.unwritable ({failure.code}): lines go to this program's emergency file")
            lines.insert(0, {
                "at": clock.written(began), "code_version": release(), "event": occurrence,
                "edge": "end", "belongs_to": self.run,
                "step": "H34 write", "part": "records", "outcome": "failed", "code": "records.unwritable"})
        journal.append(lines)
