"""Part 12, records (docs/03_design/part-12-records.md). Shared code: both programs record through it.

A program opens its book once, when it starts. Until then, and in a test that opens none, a failure is written only to the program's own
log.
"""
from __future__ import annotations

from contextlib import AbstractContextManager
from pathlib import Path
from threading import Event
from typing import Any

from nm.records.book import Book, Step, ending_occurrence, say
from nm.records.evaluation import EvaluationLedger
from nm.records.faults import FaultRegister, H87, current_register, contributor_matches
from nm.records.journal import Gap
from nm.records.operations import WATCH_SECONDS
from nm.records.cards import H40, H54, H74
from nm.shared.failures import Failure
from nm.shared import failures

__all__ = ["EvaluationLedger", "Step", "begin_outgoing", "close", "ending_occurrence", "event", "finish_outgoing", "healthy",
           "look", "open_book", "outgoing", "record_failure", "run", "say", "start_run", "step", "watch", "WATCH_SECONDS",
           "use_protected_positions"]

_book = Book("NM", None, None)


def use_protected_positions(positions) -> None:
    """Attach the explicit synthetic independent witness before serving or dispatching."""
    _book.attach_positions(positions)


def healthy() -> bool:
    """H37 is read-only, including independent missed work and worker freshness."""
    if _book.gap or _book.unavailable or _book.recovering:
        return False
    if _book._database is None:
        return True  # A no-store demonstration has its own closed responder.
    try:
        return _book.operations.status().working
    except (Failure, Gap, ValueError, OverflowError) as error:
        # An outside probe never mutates the observed store, including on failure.
        Book("monitor", None, None).record_failure(error, part="records")
        return False


def _operational_snapshot() -> dict[str, Any]:
    # No records store or a damaged read is an explicit unavailable result, never an empty success.
    if _book._database is None:
        raise Failure("records.unwritable")
    try:
        return _book.operations.owner_snapshot()
    except (Gap, ValueError, OverflowError) as error:
        raise Failure("records.unwritable") from error


operational_snapshot = H74.provides("inspect", _operational_snapshot)


def owner_coded_activity():
    if _book._database is None:
        raise Failure("records.unwritable")
    return _book.operations.owner_coded_activity()


def _anonymize_closed(**fields) -> dict[str, str]:
    # A caller with no opened P12 store has no evidence of diagnostic cleanup.
    # Both real program entry points replay the receipt against the actual store.
    if _book._database is None:
        return {"state": "deferred"}
    return _book.operations.anonymize(**fields)


anonymize_closed = H40.provides("anonymize", _anonymize_closed)


def _actual_totals_status() -> dict[str, bool]:
    try:
        reconciled = _book._database is not None and _book.operations.actual_totals_reconciled()
    except (Failure, Gap, ValueError, OverflowError) as error:
        Book("monitor", None, None).record_failure(error, part="records")
        reconciled = False
    return {"reconciled": bool(reconciled)}


actual_totals_status = H54.provides("status", _actual_totals_status)


def reconcile_actual(apply) -> None:
    """Use only the existing local receipt route; no provider is contacted."""
    if _book._database is not None:
        EvaluationLedger(_book, apply_actual=apply).project_pending()


def watch() -> None:
    """Existing worker's one-minute watchdog; no external route is activated."""
    if _book._database is not None:
        try:
            if _book._positions is not None:
                _book._positions.expire_diagnostics()
            if _book.operations.configured():
                _book.operations.observe()
            if _book.operations.expiry_due():
                result = _book.operations.expire()
                if result["unresolved_expired_attempts"]:
                    _book._alert_gap()
        except (Failure, Gap) as error:
            _book.record_failure(error, part="records")


def open_book(program: str, folder: Path) -> None:
    """Opens the records file in NM's data folder, for this program."""
    global _book
    _book = Book.in_folder(program, folder)


def close() -> None:
    global _book
    _book.close()
    _book = Book("NM", None, None)


def run() -> str:
    """The number of this program's own run, which is a job."""
    return _book.run


def event(**fields: Any) -> None:
    """H34: writes one event."""
    _book.event(**fields)

def start_run(event: str, part: str, stopping: Event) -> bool:
    return _book.start_run(event, part, stopping)


def outgoing(**fields: Any) -> dict[str, Any]:
    """H35: writes one line of what left NM."""
    return _book.outgoing(**fields)


def begin_outgoing(**fields: Any) -> dict[str, Any]:
    return _book.begin_outgoing(**fields)


def finish_outgoing(**fields: Any) -> dict[str, Any]:
    return _book.finish_outgoing(**fields)


def step(name: str, **about: Any) -> AbstractContextManager[Step]:
    """Records the start of a step, and its end, however it ends."""
    return _book.step(name, **about)


def look(name: str, **about: Any) -> AbstractContextManager[Step]:
    """Records a look for news only when there is some, or when it fails (DR-025)."""
    return _book.look(name, **about)


def record_failure(error: BaseException, *, part: str, **about: Any) -> failures.Seen:
    """Records an error that goes no further: its code, its kind and its place in the code, and never its message."""
    return _book.record_failure(error, part=part, **about)
