"""The matter store (docs/03_design/part-05-matter-store.md): its cards, one file for each group of them, over one matters file."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from nm.matter_store.conversation import Conversation
from nm.matter_store.reading import Reading
from nm.matter_store.papers import Papers
from nm.paper_reader import Reader
from nm.matter_store.shape import NAME, SHAPE
from nm.shared.database import Database
from nm.shared.locking import Key


if TYPE_CHECKING:
    from nm.shared.postgres import Postgres, Target


class MatterStore(Papers, Conversation, Reading):
    """Each card's tasks are offered by name: `send` is H3's, `give_out` H23's, and so on."""

    def __init__(self, database: Database | Postgres, key: Key, *, reader: Reader | None = None):
        super().__init__(database, key)
        self._paper_commands(reader)

    @classmethod
    def in_folder(cls, folder: Path, key: Key, *, reader: Reader | None = None) -> MatterStore:
        return cls(Database(folder / NAME, SHAPE, key=key), key, reader=reader)

    @classmethod
    def on_target(cls, target: Target, key: Key, *, reader: Reader | None = None) -> MatterStore:
        from nm.shared.postgres import Postgres
        return cls(Postgres(target, SHAPE, key), key, reader=reader)
