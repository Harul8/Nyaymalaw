"""NM's one clock, in Indian Standard Time (docs/03_design/shared.md, section 1).

No other code asks the computer for the date or the time. India keeps one time all year, 5 hours 30 minutes ahead of UTC, so a
fixed offset is exact, and needs no table of time zones on the computer.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

INDIA = timezone(timedelta(hours=5, minutes=30), "IST")

_lock = threading.Lock()
_set_to: datetime | None = None


def now() -> datetime:
    """This moment, in Indian time."""
    with _lock:
        if _set_to is not None:
            return _set_to
    return datetime.now(INDIA)


def today() -> date:
    """Today's date in India."""
    return now().date()


def running_seconds() -> float:
    """A count of seconds that only goes forward, for measuring how long something takes. It is not a time of day."""
    return time.monotonic()


def written(moment: datetime) -> str:
    """A moment as NM saves it: in Indian time, with its offset, so it can never be read as another zone's time."""
    if moment.utcoffset() is None:
        raise ValueError("a moment without its offset from UTC cannot be saved")
    return moment.astimezone(INDIA).isoformat(timespec="microseconds")


def read(text: str) -> datetime:
    """A saved moment, read back."""
    moment = datetime.fromisoformat(text)
    if moment.utcoffset() is None:
        raise ValueError("a saved moment must carry its offset from UTC")
    return moment.astimezone(INDIA)


def year_deadline(at: str) -> str:
    """The original anniversary in IST, including the February 29 policy."""
    start = read(at)
    try:
        end = start.replace(year=start.year + 1)
    except ValueError:
        if (start.month, start.day) != (2, 29):
            raise
        end = start.replace(year=start.year + 1, day=28)
    return written(end)


@contextmanager
def set_to(moment: datetime) -> Iterator[None]:
    """For tests only: every clock reading inside the block gives this moment."""
    global _set_to
    if moment.utcoffset() is None:
        raise ValueError("the moment to set must carry its offset from UTC")
    with _lock:
        before, _set_to = _set_to, moment.astimezone(INDIA)
    try:
        yield
    finally:
        with _lock:
            _set_to = before
