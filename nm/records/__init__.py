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
from nm.shared import failures

__all__ = ["EvaluationLedger", "Step", "begin_outgoing", "close", "ending_occurrence", "event", "finish_outgoing", "healthy",
           "look", "open_book", "outgoing", "record_failure", "run", "say", "start_run", "step"]

_book = Book("NM", None, None)


def healthy() -> bool:
    """Local evidence signal only. An unresolved gap stays visible after writes resume."""
    return not (_book.gap or _book.unavailable or _book.recovering)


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
