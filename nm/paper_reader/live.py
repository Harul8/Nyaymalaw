"""The paper reader for the owner's local live route (nm/gateway/spending.py): text PDFs that any advocate uploads, not a list of approved
files. It is made only when the owner's switch allows papers.

The safety check is this computer's own on-access protection (Norton, the owner's). The file is written into a folder of its own, closed,
and opened again: the protection inspects it as it is opened and takes away or locks a file it finds harmful. Only a file that comes back
whole is cleared. Norton offers no command that answers for one file, so NM cannot prove that the inspection ran: this is the owner's
local test route, and the separate scanner qualification of the build plan stays open.
"""
from __future__ import annotations

import hashlib
import time
from pathlib import Path

from nm.gateway import papers_allowed
from nm.paper_reader import Clearance, Reader
from nm.shared import identifiers

SCANNER = "norton-on-access"
POLICY = "write-close-reopen-1"
FOLDER = "paper-scan"
#: Long enough for the on-access protection to have acted on the closed file before it is opened again.
SETTLE_SECONDS = 1.5
#: How long a quotation from a page may be.
QUOTE = 200


def scan_on_access(folder: Path):
    place = folder / FOLDER

    def scan(data: bytes) -> Clearance:
        place.mkdir(exist_ok=True)
        digest = hashlib.sha256(data).hexdigest()
        file = place / f"{identifiers.new('paper')}.pdf"
        file.write_bytes(data)
        try:
            time.sleep(SETTLE_SECONDS)
            if not file.exists():
                return Clearance(digest, SCANNER, POLICY, "infected")
            # A file the protection has locked cannot be opened: the reader takes that as an unfinished check, and holds the paper.
            return Clearance(digest, SCANNER, POLICY, "clean" if file.read_bytes() == data else "unknown")
        finally:
            file.unlink(missing_ok=True)
    return scan


def cite(text: str) -> str:
    """A quotation for the page: its first words as they stand, so that it is always the page's own."""
    start = len(text) - len(text.lstrip())
    return text[start:start + QUOTE].rstrip()


def live_reader(folder: Path) -> Reader | None:
    if not papers_allowed(folder):
        return None
    return Reader(None, scan_on_access(folder), scanner=SCANNER, policy=POLICY, cite=cite)
