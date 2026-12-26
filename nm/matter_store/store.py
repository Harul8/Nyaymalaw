"""The matter store (docs/03_design/part-05-matter-store.md): its cards, one file for each group of them, over one matters file."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from nm.matter_store.at_work import AtWork
from nm.matter_store.conversation import Conversation
from nm.matter_store.counts import Counts
from nm.matter_store.deletion import Deletion
from nm.matter_store.folder import Folder
from nm.matter_store.feedback import Feedback
from nm.matter_store.faults import FaultImpact
from nm.matter_store.issues import Issues
from nm.matter_store.later import Later
from nm.matter_store.other_side import OtherSide
from nm.matter_store.paper_list import PaperList
from nm.matter_store.reading import Reading
from nm.matter_store.recovery import Recovery
from nm.matter_store.papers import Papers
from nm.matter_store.presentation import Presentation
from nm.matter_store.questions import Questions
from nm.matter_store.standing import Standing
from nm.paper_reader import Reader
from nm.matter_store.shape import NAME, SHAPE
from nm.shared.database import Database
from nm.shared.locking import Key


if TYPE_CHECKING:
    from nm.shared.postgres import Postgres, Target
    from nm.shared.protected_position import Positions


class MatterStore(Presentation, Papers, PaperList, Conversation, Questions, OtherSide, AtWork, Later, Issues, Reading, Counts, Deletion, Folder, Standing,
                  Feedback, FaultImpact):
    """Each card's tasks are offered by name: `send` is H3's, `give_out` H23's, and so on."""

    def __init__(self, database: Database | Postgres, key: Key, *, reader: Reader | None = None,
                 positions: Positions | None = None, restored: bool = False, folder_assessor=None, folder_policy=None, feedback_assessor=None, owner_authority=None, feedback_parent=None):
        super().__init__(database, key)
        self._at_work_commands()
        self._issue_commands()
        self._later_commands()
        self._count_commands()
        self._paper_commands(reader)
        self._paper_list_commands()
        self._deletion_commands(positions)
        self._folder_commands(folder_assessor, folder_policy)
        self._feedback_commands(feedback_assessor,owner_authority,feedback_parent)
        self._standing_commands()
        self._fault_commands()
        self._recovery = Recovery(self, positions) if positions is not None else None
        if positions is not None or restored:
            try:
                self.reconcile_restored_denials()
                if restored:
                    self._recovery.restore()
            except BaseException:
                self.close()
                raise

    @classmethod
    def in_folder(cls, folder: Path, key: Key, *, reader: Reader | None = None,
                  positions: Positions | None = None, restored: bool = False, folder_assessor=None, folder_policy=None, feedback_assessor=None, owner_authority=None, feedback_parent=None) -> MatterStore:
        return cls(Database(folder / NAME, SHAPE, key=key), key, reader=reader, positions=positions, restored=restored,
                   folder_assessor=folder_assessor, folder_policy=folder_policy, feedback_assessor=feedback_assessor, owner_authority=owner_authority, feedback_parent=feedback_parent)

    @classmethod
    def on_target(cls, target: Target, key: Key, *, reader: Reader | None = None,
                  positions: Positions | None = None, restored: bool = False, folder_assessor=None, folder_policy=None, feedback_assessor=None, owner_authority=None, feedback_parent=None) -> MatterStore:
        from nm.shared.postgres import Postgres
        return cls(Postgres(target, SHAPE, key), key, reader=reader, positions=positions, restored=restored,
                   folder_assessor=folder_assessor, folder_policy=folder_policy, feedback_assessor=feedback_assessor, owner_authority=owner_authority, feedback_parent=feedback_parent)
