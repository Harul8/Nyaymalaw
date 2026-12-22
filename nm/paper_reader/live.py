"""The paper reader for the owner's local live route (nm/gateway/spending.py): the papers any advocate uploads, not a list of approved
files. It is made only when the owner's switch allows papers. DR-046: PDFs, Word, plain text, photographs, recordings and video; code
reads what it can at once, and the worker has a model read the rest before the lead starts.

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
from nm.paper_reader.formats import Ffmpeg, kind_of
from nm.shared import identifiers

SCANNER = "norton-on-access"
POLICY = "write-close-reopen-1"
FOLDER = "paper-scan"
#: Where ffmpeg is given a recording to read, a file at a time, removed at once.
WORK = "paper-work"
#: DR-046: ffmpeg is held in the project's own folder, not installed across the computer.
FFMPEG = Path(__file__).resolve().parents[2] / ".tools" / "ffmpeg" / "ffmpeg.exe"
#: Each kind is written for the protection to inspect under the name such a file usually has.
_ENDINGS = {"pdf": "pdf", "picture": "jpg", "wav": "wav", "sound": "mp3", "video": "mp4", "word": "docx", "text": "txt"}
#: Long enough for the on-access protection to have acted on the closed file before it is opened again.
SETTLE_SECONDS = 1.5
#: How long a quotation from a page may be.
QUOTE = 200


#: Where a paper's clean scan is noted, one empty file named by its digest. The owner's word, 21 December 2026: a paper is scanned once,
#: when it is uploaded, and not again when its matter opens or it is read. The web server and the worker are separate programs, so the
#: note is on the disk, where both find it. Only clean is noted: a refused or unfinished check is checked again.
CLEARED = "paper-cleared"


def scan_on_access(folder: Path):
    place, cleared = folder / FOLDER, folder / CLEARED

    def scan(data: bytes) -> Clearance:
        digest = hashlib.sha256(data).hexdigest()
        if (cleared / digest).is_file():
            return Clearance(digest, SCANNER, POLICY, "clean")
        place.mkdir(exist_ok=True)
        verdict = _scan_once(place, data, digest)
        if verdict.verdict == "clean":
            cleared.mkdir(exist_ok=True)
            (cleared / digest).touch()
        return verdict
    return scan


def _scan_once(place: Path, data: bytes, digest: str) -> Clearance:
    file = place / f"{identifiers.new('paper')}.{_ENDINGS.get(kind_of(data) or '', 'bin')}"
    file.write_bytes(data)
    try:
        time.sleep(SETTLE_SECONDS)
        if not file.exists():
            return Clearance(digest, SCANNER, POLICY, "infected")
        # A file the protection has locked cannot be opened: the reader takes that as an unfinished check, and holds the paper.
        return Clearance(digest, SCANNER, POLICY, "clean" if file.read_bytes() == data else "unknown")
    finally:
        file.unlink(missing_ok=True)


def cite(text: str) -> str:
    """A quotation for the page: its first words as they stand, so that it is always the page's own."""
    start = len(text) - len(text.lstrip())
    return text[start:start + QUOTE].rstrip()


def live_reader(folder: Path) -> Reader | None:
    if not papers_allowed(folder):
        return None
    return Reader(None, scan_on_access(folder), scanner=SCANNER, policy=POLICY, cite=cite, deferred=True,
                  ffmpeg=Ffmpeg(FFMPEG, folder / WORK) if FFMPEG.is_file() else None)
