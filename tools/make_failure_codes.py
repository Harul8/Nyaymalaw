"""Writes nm/shared/failure_codes.json from the one list of failure codes, docs/03_design/shared.md, section 5.

The document is the list's home. The code needs the same list while NM runs, so it is copied, never typed. A test fails when the two
differ; then run this again:  python tools/make_failure_codes.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIST = ROOT / "docs" / "03_design" / "shared.md"
COPY = ROOT / "nm" / "shared" / "failure_codes.json"
COLUMNS = ("part", "meaning", "advocate_told", "owner_emailed", "next")


def owner(words: str) -> str:
    """Whether the owner is emailed, as code acts on it. `depends` is decided where the failure is raised."""
    if words == "Yes" or words.startswith("Yes;"):
        return "at_once"
    if words.startswith("Only if it repeats"):
        return "if_it_repeats"
    if words == "No" or words.startswith("No;"):
        return "no"
    return "depends"


def from_the_document() -> dict[str, dict[str, str]]:
    codes = {}
    for line in LIST.read_text(encoding="utf-8").splitlines():
        row = re.match(r"\| `([a-z_.]+)` \| (.*) \|$", line)
        if row:
            cells = [re.sub(r" ?\(\[[^\]]*\]\([^)]*\)[^)]*\)|\[([^\]]*)\]\([^)]*\)", r"\1", cell).strip() for cell in row[2].split(" | ")]
            assert len(cells) == len(COLUMNS), f"{row[1]}: {len(cells)} columns"
            assert row[1] not in codes, f"{row[1]} is listed twice"
            codes[row[1]] = {**dict(zip(COLUMNS, cells, strict=True)), "owner": owner(cells[3])}
    return codes


def as_text() -> str:
    return json.dumps(from_the_document(), indent=1, ensure_ascii=False, sort_keys=True) + "\n"


if __name__ == "__main__":
    COPY.write_text(as_text(), encoding="utf-8", newline="\n")
    print(len(from_the_document()), "codes written")
