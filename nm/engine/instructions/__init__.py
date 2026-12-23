"""Each job's instructions, with its model and how hard it reasons (docs/03_design/part-07-engine.md, section 4). The three together are one
version, which the owner approves (FR-36). The gateway holds the list of those approved, and refuses any other.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from nm.gateway.cards import version_fingerprint


@dataclass(frozen=True)
class Version:
    job: str
    model: str
    effort: str
    instructions: str

    @property
    def version(self) -> str:
        return version_fingerprint(**vars(self))


def _words(job: str) -> str:
    return Path(__file__).with_name(f"{job}.md").read_text(encoding="utf-8").strip()


LEAD = Version("lead", "luna", "medium", _words("lead"))
#: The advocate chooses how hard the lead reasons for each message: Luna's low, medium or high effort (the owner's word, 21 December 2026).
LEADS = {effort: Version("lead", "luna", effort, LEAD.instructions) for effort in ("low", "medium", "high")}
#: DR-045 (the owner's word, 21 December 2026): Luna at extra high effort reads all work but drafts; Terra reads drafts.
REVIEWER = Version("reviewer", "luna", "xhigh", _words("reviewer"))
DRAFT_REVIEWER = Version("reviewer", "terra", "medium", _words("reviewer"))
#: DR-046 (the owner's word, 22 December 2026): Luna writes out a page that code cannot read from its picture; OpenAI's transcription model
#: writes out what a recording says. Both read before the lead starts.
PAGE_READER = Version("page_reader", "luna", "low", _words("page_reader"))
TRANSCRIBER = Version("transcriber", "transcribe", "low", _words("transcriber"))
#: CR-05: before NM relies on what was read from a page's picture, the picture is looked at again for the details that matter.
PAGE_LOOK = Version("page_reader", "luna", "medium", _words("page_look"))
