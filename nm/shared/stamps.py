"""Version stamps (docs/03_design/shared.md, section 4): what everything saved carries, so that work saved by one version of NM is
never misread by another."""
from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from typing import Any

from nm import CODE_VERSION
from nm.shared.failures import Failure


@dataclass(frozen=True)
class Stamp:
    #: The version of the saved thing's own format.
    format: int
    code: str = CODE_VERSION
    #: For what a model produced: the fingerprint of its approved instructions, and the model actually used (FR-33).
    instructions: str | None = None
    model: str | None = None
    #: For a passage, or work that rests on one: the version of the library it came from.
    library: str | None = None

    def saved(self) -> dict[str, Any]:
        return {name: value for name, value in asdict(self).items() if value is not None}

    def text(self) -> str:
        """As it is kept beside the thing it stamps."""
        return json.dumps(self.saved())


#: For each step of change, how to turn the older format into the next one: {1: one_to_two, 2: two_to_three}.
Conversions = Mapping[int, Callable[[Any], Any]]


def read_back(work: Any, stamp: Mapping[str, Any], wanted: int, conversions: Conversions | None = None) -> Any:
    """Saved work, in the format this code reads: as it is, or converted step by step where each change has a written conversion.
    Otherwise `store.version_mismatch`: the turn pauses, and Continue does that step again. It is never read as if it fitted."""
    found, steps = stamp.get("format"), conversions or {}
    if not isinstance(found, int) or found > wanted:
        raise Failure("store.version_mismatch")
    while found < wanted:
        if found not in steps:
            raise Failure("store.version_mismatch")
        work, found = steps[found](work), found + 1
    return work
