"""Each job's instructions, with its model and how hard it reasons (docs/03_design/part-07-engine.md, section 4). The three together are one
version, which the owner approves (FR-36).

The lead's words here are a place to stand until S34 (docs/04_build_plan.md), where they are written with the owner. Until then only the
scripted model is given them.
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
