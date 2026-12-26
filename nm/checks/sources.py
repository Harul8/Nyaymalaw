"""What the labels in one piece of NM's work stand for, and where words are written that are not in the source named for them (CR-06)."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from nm.matter_store.cards import CERTAIN
from nm.shared.failures import Failure
from nm.shared.labels import cited_in, read
from nm.shared.wording import Wording, from_pages, says, wordings, writes

#: What NM itself said is no original.
OWN = ("NM's reply", "NM's question")


@dataclass(frozen=True)
class Traced:
    """Where some words are written that a source was named for: there, or else in these others, or in nothing that NM has."""
    there: str | None = None
    elsewhere: tuple[str, ...] = ()
    #: Whether they stand together in none of it, and can begin in one page or paragraph and go on in the next.
    runs_over: bool = False
    #: Whether code can be sure that they are in nothing NM has: what was named for them is typed, and can be compared word for word, or there is no
    #: word in them.
    missing: bool = False
    #: The words after which they leave something out, where all of them stand in a typed source named for them, but not together.
    leaves_out: str | None = None
    #: The message that writes them, where only what was said in a rehearsal does (CR-16): the one that is named for them, where it does.
    rehearsed: str | None = None


class Sources:
    """`store` is the matter store as its cards give it (H23). Each label is looked up once. `within` is for what belongs to a rehearsal itself."""

    def __init__(self, store: SimpleNamespace, whose: dict[str, Any], *, within: bool = False):
        self._store, self._whose, self._within = store, whose, within
        self._matter = {name: whose[name] for name in ("account", "matter")}
        self._found: dict[str, dict[str, Any] | None] = {}

    def __getitem__(self, label: str) -> dict[str, Any] | None:
        """What the label stands for in this matter, or None if it was never given out in it."""
        if label not in self._found:
            self._found[label] = self._look_up(label)
        return self._found[label]

    def _look_up(self, label: str) -> dict[str, Any] | None:
        if read(label) is None:
            return None
        try:
            found = self._store.resolve(**self._matter, label=label)
        except Failure as refused:
            if refused.code == "paper.unreadable_now":
                return {"unavailable": True}
            if refused.code != "handover.refused":
                raise
            return None
        if label.startswith("C") and not ({"turn", "revision"} <= self._whose.keys() and self._store.calculation_current(
                **self._matter, turn=self._whose["turn"], revision=self._whose["revision"], label=label)["current"]):
            found["overtaken"] = True
        return found

    def is_typed(self, label: str) -> bool:
        """Whether its words were typed, by a person or by whoever published them, and are no reading of a picture or a voice."""
        found = self[label]
        return bool(found) and not (found.get("unavailable") or found.get("read_by_model") or found.get("translation"))

    def in_rehearsal(self, label: str) -> str | None:
        """Whether the advocate said this in a rehearsal, for certain or as far as code can tell, so that it is no fact of the matter outside it
        (CR-16)."""
        return None if self._within or label[0] != "M" else (self[label] or {}).get("rehearsed")

    def worked_out_from(self, label: str) -> list[str]:
        """A calculation of NM's, and each earlier one whose result went into it: what is doubtful in one of them is so in all that follow."""
        every = [label]
        for one in every:
            every += [other for point in cited_in(self[one]["words"]) for other in point.labels if other.startswith("C") and other not in every and self[other]]
        return every

    def trace(self, wanted: Iterable[tuple[str, tuple[str, ...]]], *, originals: bool = False) -> list[Traced]:
        """For each of these words, with the labels named for them, where they are written. With `originals`, what NM itself said holds
        nothing, and what is certain to have been said in a rehearsal is told apart."""
        wanted = list(wanted)
        there = [next((label for label in named if self._holds(label, text, originals)), None) for text, named in wanted]
        lost = [text for (text, _), found in zip(wanted, there, strict=True) if found is None]
        others = self._store.where_written(**self._matter, texts=lost) if lost else {"found": (), "runs_over": ()}
        others = zip(others["found"], others["runs_over"], strict=True)
        traced = []
        for (text, named), found in zip(wanted, there, strict=True):
            written, over = ((), False) if found else next(others)
            nowhere = not (found or written or over)
            said = [label for label in written if originals and self.in_rehearsal(label) == CERTAIN]
            written = [label for label in written if label not in said]
            # A page whose reading is uncertain can still be the one that writes them.
            found = found or next((label for label in named if label in written), None)
            real = [label for label in named if self[label]]
            traced.append(Traced(found, () if found else tuple(written), over,
                                 nowhere and (not says(text) or (bool(real) and all(map(self.is_typed, real)))),
                                 None if found else self._left_out(real, text),
                                 next((label for label in named if label in said), said[0]) if said and not written else None))
        return traced

    def _left_out(self, labels: list[str], text: str) -> str | None:
        every = (Wording(one, printed=from_pages(label)).leaves_out(text) for label in labels if self.is_typed(label) for one in wordings(self[label]))
        return next(filter(None, every), None)

    def _holds(self, label: str, text: str, originals: bool) -> bool:
        found = self[label]
        return (bool(found) and not found.get("unavailable") and not (originals and (found["points_to"] in OWN or self.in_rehearsal(label) == CERTAIN))
                and writes(found, text, printed=from_pages(label)))
