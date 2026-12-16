"""Part 11, the gateway (docs/03_design/part-11-gateway.md): the only code that reaches anything outside this computer.

It reaches nothing yet. Its first real connection, to the AI provider, comes with S34, and signing in with Google with S17
(docs/04_build_plan.md). Until then it says what is true: it has no key to any service.
"""
from __future__ import annotations

from typing import Any

from nm.gateway.cards import H29, H33
from nm.shared.failures import Failure

__all__ = ["Gateway"]


class Gateway:
    def __init__(self):
        self.call_model = H29.provides("call_model", self._no_key)
        self.who_is = H33.provides("who_is", self._no_key)

    @staticmethod
    def _no_key(**_: Any) -> dict[str, Any]:
        raise Failure("gateway.key_missing")
