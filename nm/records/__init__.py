"""Part 12, records (docs/03_design/part-12-records.md). Shared code: both programs record through it.

Until S2 brings the records file, a failure is written as one line in the program's own log."""
from __future__ import annotations

import sys

from nm.shared import clock, failures


def say(program: str, words: str) -> None:
    """One line in a program's own log. The words are the code's own, and never a matter's."""
    print(f"{clock.now():%Y-%m-%d %H:%M:%S} IST  {program}: {words}", file=sys.stderr, flush=True)


def record_failure(error: BaseException, *, part: str) -> failures.Seen:
    """Record an error: its code, its kind and its place in the code, and never its message."""
    seen = failures.seen(error)
    say(part, f"FAILED {seen.code} ({seen.kind} at {seen.place})")
    return seen
