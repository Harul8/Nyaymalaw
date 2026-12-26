"""Finding the passages nearest in meaning: on the graphics card where the computer has one, and on its processor where it has none (DR-027).
The answer is the same either way. Only the time is not.
"""
from __future__ import annotations

import threading
from functools import cached_property
from pathlib import Path
from typing import Any

from nm import records

#: Passages moved to the card at a time.
_AT_A_TIME = 50_000


def card() -> str | None:
    """The graphics card, if this computer has one that can be used."""
    import torch
    return "cuda" if torch.cuda.is_available() else None


class Nearest:
    """An index of meanings: one row of numbers for each passage, and the nearest are those whose product with the question's row is greatest."""

    def __init__(self, path: Path, *, on: str | None):
        import faiss
        # It is read from the disk as it is needed, and never written to.
        self._index = faiss.read_index(str(path), faiss.IO_FLAG_MMAP_IFC | faiss.IO_FLAG_READ_ONLY)
        self.shape = self._index.ntotal, self._index.d
        self._on, self._turn = on, threading.Lock()

    @cached_property
    def _rows(self) -> Any:
        """The rows, kept on the card in half the size. They only choose which passages are compared exactly."""
        import torch
        rows = torch.empty(self.shape, dtype=torch.float16, device=self._on)
        for first in range(0, self.shape[0], _AT_A_TIME):
            some = min(_AT_A_TIME, self.shape[0] - first)
            rows[first:first + some] = torch.from_numpy(self._index.reconstruct_n(first, some)).to(self._on)
        return rows

    def to(self, meaning: Any, most: int, within: Any = None) -> list[int]:
        """The places of the nearest passages, best first. `within` marks the only ones that may be given."""
        if self._on:
            try:
                with self._turn:
                    return self._on_the_card(meaning, most, within)
            except RuntimeError as error:
                # The card is full, or gone, as when a laptop changes to its other one. The processor does the same work.
                records.record_failure(error, part="authority sources")
                self._on = None
                self.__dict__.pop("_rows", None)
        import faiss
        import numpy as np
        only = {} if within is None else {"params": faiss.SearchParameters(sel=faiss.IDSelectorBitmap(np.packbits(within, bitorder="little")))}
        _, places = self._index.search(np.asarray(meaning, dtype="float32"), most, **only)
        return [int(one) for one in places[0] if one >= 0]

    def nearest(self, meaning: Any, places: range) -> int:
        """Of a few passages that stand together, the place of the nearest."""
        return places.start + int((self._index.reconstruct_n(places.start, len(places)) @ meaning[0]).argmax())

    def _on_the_card(self, meaning: Any, most: int, within: Any) -> list[int]:
        import numpy as np
        import torch
        allowed = self.shape[0] if within is None else int(within.sum())
        scores = self._rows @ torch.from_numpy(np.asarray(meaning[0], dtype="float32")).to(self._on, torch.float16)
        if within is not None:
            scores[~torch.from_numpy(within).to(self._on)] = -torch.inf
        chosen = scores.topk(min(2 * most, allowed)).indices.cpu().numpy()
        if not len(chosen):
            return []
        # Twice as many as are wanted, put in order by their whole rows.
        exactly = self._index.reconstruct_batch(chosen) @ meaning[0]
        return [int(one) for one in chosen[np.lexsort((chosen, -exactly))][:most]]
