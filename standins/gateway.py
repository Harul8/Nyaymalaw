"""The gateway's stand-in: the scripted model (docs/02_architecture.md, section 15), and a provider that signs in pretend people.

Nothing leaves this computer, and nothing is paid for. It counts the calls made for each step, so that a test can show that none was made
twice.
"""
from __future__ import annotations

import json
import time
from collections import Counter
from collections.abc import Callable
from typing import Any

from nm.gateway.cards import H29, H33
from nm.shared.failures import Failure

#: What the provider gives the browser, and who each person is.
PEOPLE = {"first-advocate": "first.advocate@example.com", "second-advocate": "second.advocate@example.com"}
Script = Callable[[dict[str, Any]], str]


def hand_in(reply: str, form: str = "short answer", name: str | None = None) -> str:
    return json.dumps({"reply": reply, "form": form, "name": name}, ensure_ascii=False)


def in_order(*outputs: str | Exception) -> Script:
    """A script that gives each output in turn, whichever step asks. An exception is raised."""
    left = list(outputs)

    def give(_: dict[str, Any]) -> str:
        one = left.pop(0)
        if isinstance(one, Exception):
            raise one
        return one
    return give


def pretend(call: dict[str, Any]) -> str:
    """What the stand-in answers on the screen, while NM is being built."""
    said = next(words for words in reversed(call["material"]) if words.startswith("The advocate"))
    words = said.partition("\n")[2].strip()
    return hand_in("No AI model has read your message. This reply comes from a stand-in, so that the way a message travels through NM can be "
                   f"seen while NM is being built.\n\nWhat reached the engine:\n\n{words}", name="A pretend matter")


class Scripted:
    def __init__(self, script: Script = pretend, *, takes: float = 0.0):
        self._script, self._takes = script, takes
        self.calls: Counter[str] = Counter()
        self.given: list[dict[str, Any]] = []
        self.call_model = H29.provides("call_model", self._call_model)
        self.who_is = H33.provides("who_is", self._who_is)

    def _call_model(self, **call: Any) -> dict[str, Any]:
        self.calls[call["step"]] += 1
        self.given.append(call)
        time.sleep(self._takes)
        output = self._script(call)
        return {"output": output, "asks": [], "working": "[]", "model": "stand-in", "cost": 0, "tokens_out": len(output.split()),
                "tokens_in": sum(len(words.split()) for words in (call["instructions"], *call["material"]))}

    @staticmethod
    def _who_is(*, provider: str, code: str, check: str, request: str) -> dict[str, Any]:
        if code not in PEOPLE:
            raise Failure("gateway.provider_refused")
        return {"number": f"{provider}-{code}", "email": PEOPLE[code], "confirmed": True}
