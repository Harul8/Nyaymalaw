"""What became of each objection of NM's own checks in one piece of work, to be counted with what that work saves (CR-19).

Code knows what a check objected to, whether the lead then changed it, and whether the independent reading showed its place, so that the check was
wrong. It cannot know that an objection was right."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import Any

from nm.matter_store.cards import CHANGED, FOUND, HELD_BACK, STAYED

#: What the checks found in one look, as the engine has it: the faults they are certain of, and what they doubt.
Look = dict[str, list[dict[str, Any]]]


class Objections:
    """One point counts once, however often it comes back: by its check, whether that was certain, and the words that it is about."""

    def __init__(self) -> None:
        self._points: dict[tuple[str, bool, str], str] = {}

    def at_work(self, objected: Iterable[tuple[str, str]]) -> None:
        """What NM would not show the advocate, or put on the board, until it was changed. That it was changed then says nothing of who was right."""
        for check, about in objected:
            self._points.setdefault((check, True, about), HELD_BACK)

    def handed_in(self, look: Look, *, read: bool) -> None:
        """What the checks find in what was handed in. The lead is told of what they are certain of. What they doubt is for the independent reader
        alone, and is an objection once that reader has it."""
        there = _points(look)
        for point, became in self._points.items():
            if became in (CHANGED, STAYED):
                self._points[point] = STAYED if point in there else CHANGED
        for point in there:
            if (read or point[1]) and self._points.get(point) != FOUND:
                self._points[point] = STAYED

    def read(self, before: Look, after: Look) -> None:
        """What they no longer find in the same words once the independent reading has had them: the reader showed the place, so the check was wrong.
        Nothing that comes later changes that."""
        after_it = _points(after)
        self._points |= {point: FOUND for point in _points(before) if point not in after_it}

    def figures(self) -> list[dict[str, Any]]:
        counted = Counter((check, certain, became) for (check, certain, _), became in self._points.items())
        return [{"check": check, "certain": certain, "outcome": became, "times": times} for (check, certain, became), times in counted.items()]


def _points(look: Look) -> dict[tuple[str, bool, str], None]:
    # A look that was saved before the checks had names is not counted.
    return {(one["check"], kind == "faults", one["about"]): None for kind in ("faults", "doubts") for one in look[kind] if one.get("check")}
