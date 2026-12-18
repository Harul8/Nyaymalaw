"""The matter store (docs/03_design/part-05-matter-store.md): its cards, one file for each group of them, over one matters file."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from nm.matter_store.conversation import Conversation
from nm.matter_store.reading import Reading
from nm.matter_store.shape import NAME, SHAPE
from nm.shared.database import Database
from nm.shared.locking import Key


if TYPE_CHECKING:
    from nm.shared.postgres import Target


class MatterStore(Conversation, Reading):
    """Each card's tasks are offered by name: `send` is H3's, `give_out` H23's, and so on."""

    @classmethod
    def in_folder(cls, folder: Path, key: Key) -> MatterStore:
        return cls(Database(folder / NAME, SHAPE, key=key), key)

    @classmethod
    def on_target(cls, target: Target, key: Key) -> MatterStore:
        from nm.shared.postgres import Postgres
        return cls(Postgres(target, SHAPE, key), key)
