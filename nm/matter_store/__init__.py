"""Part 5, the matter store (docs/03_design/part-05-matter-store.md): the only code that opens the matters file."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from nm.matter_store.cards import ALL
from nm.matter_store.store import MatterStore
from nm.shared.locking import Key

__all__ = ["MatterStore", "asked_by_card", "open_store"]


def open_store(folder: Path, key: Key, *, positions=None, restored=False, folder_assessor=None, folder_policy=None, feedback_assessor=None, owner_authority=None, feedback_parent=None, reader=None) -> MatterStore:
    return MatterStore.in_folder(folder, key, reader=reader, positions=positions, restored=restored,
                                 folder_assessor=folder_assessor, folder_policy=folder_policy, feedback_assessor=feedback_assessor, owner_authority=owner_authority, feedback_parent=feedback_parent)


def asked_by_card(store: MatterStore) -> SimpleNamespace:
    """What another part holds: each card's tasks by name, checked once more on the caller's side."""
    cards = {card.number: card for card in ALL}
    offered = {name: one for name, one in vars(store).items() if hasattr(one, "card")}
    return SimpleNamespace(**{name: cards[one.card[0]].uses(one.card[2], one) for name, one in offered.items()})
