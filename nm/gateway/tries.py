"""What is tried again, and how long NM waits (docs/03_design/part-11-gateway.md, sections 4 and 6).

That one refusal holds every call, and that the wait a provider asks for is kept, are taken from the archive's `shared/model_transport.py`
(DR-019). Its reading of one package's own errors, and the settings that went with it, are left behind.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import TypeVar

from nm.shared import clock
from nm.shared.failures import Failure

#: Before each new try, in seconds. After the last of them the failure stands.
WAITS = (2.0, 10.0, 30.0)
AT_ONCE = 16
Got = TypeVar("Got")


class Passing(Failure):
    """This try failed, and another may not. `asked` is how long the provider asked NM to wait, and `busy` that it has too much to do."""

    def __init__(self, kind: str, *, asked: float = 0.0, busy: bool = False):
        super().__init__("gateway.provider_temporary", kind=kind)
        self.asked, self.busy = asked, busy


class Tries:
    """One provider's. All NM's users share one account with it, so all its calls wait together while it is busy."""

    def __init__(self, sleep: Callable[[float], object] = time.sleep):
        self._sleep, self._places = sleep, threading.BoundedSemaphore(AT_ONCE)
        self._lock, self._quiet_until = threading.Lock(), 0.0

    def until_answered(self, send: Callable[[float], Got], *, bound: float, failed: Callable[[Failure], object],
                       retry_unknown: bool = True) -> Got:
        """`send` is given the seconds that are left. Each try that fails is told to `failed`."""
        ends = clock.running_seconds() + bound
        for wait in (*WAITS, None):
            try:
                with self._places:
                    self._wait_while_quiet(ends)
                    return send(max(1.0, ends - clock.running_seconds()))
            except Passing as passing:
                failed(passing)
                if passing.kind == "CostNotKnown" and not retry_unknown:
                    raise
                wait = None if wait is None else max(wait, passing.asked)
                if wait is None or clock.running_seconds() + wait >= ends:
                    raise
                if passing.busy:
                    self._keep_quiet(wait)
            self._sleep(wait)
        raise AssertionError("the last try either answers or fails")

    def _keep_quiet(self, seconds: float) -> None:
        with self._lock:
            self._quiet_until = max(self._quiet_until, clock.running_seconds() + seconds)

    def _wait_while_quiet(self, ends: float) -> None:
        with self._lock:
            until = self._quiet_until
        left = min(until, ends) - clock.running_seconds()
        if left > 0:
            self._sleep(left)
