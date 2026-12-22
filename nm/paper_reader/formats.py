"""DR-046: the kinds of paper NM takes beyond PDF, told by their bytes, and what code reads of them without a model.

Word and plain text are read here into pages of words. Pictures, recordings and video are turned by ffmpeg, held in the project's own
folder, into a bounded grey picture or 16 kHz mono sound; a model reads those later, in the worker. Nothing is written to disk, and no
package relationship, macro or link is followed.
"""
from __future__ import annotations

import io
import re
import subprocess
import zipfile
from pathlib import Path

from nm.paper_reader.folder_word import _W, _xml
from nm.shared import identifiers
from nm.shared.failures import Failure

#: How the kinds read here are named in a paper's clearance.
PDF, PICTURE, WAV, SOUND, VIDEO, WORD, TEXT = "pdf", "picture", "wav", "sound", "video", "word", "text"
#: What a model reads: a page that shows no words code can trust, a photograph, and every recording.
NEEDS_FFMPEG = frozenset({PICTURE, SOUND, VIDEO})
#: The words of one page cut from Word or plain text, and the most pages any one paper gives.
PAGE_WORDS, PAGES = 3000, 100
#: The longest recording read, in seconds, and the rate it is read at.
LONGEST, RATE = 60 * 60, 16000
#: The longest side of a picture sent to the model, in pixels.
SIDE = 2000
_SECONDS = 120
_AUDIO_BRANDS = {b"M4A ", b"M4B ", b"M4P ", b"F4A "}


def kind_of(data: bytes) -> str | None:
    """What the bytes are, whatever the file was called; None for a kind NM does not read."""
    if data.startswith(b"%PDF-"):
        return PDF if b"%%EOF" in data[-2048:] else None
    if data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff"):
        return PICTURE
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return WAV
    if data[4:8] == b"ftyp":
        return SOUND if data[8:12] in _AUDIO_BRANDS else VIDEO
    if data.startswith((b"ID3", b"OggS", b"fLaC")) or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):
        return SOUND
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return VIDEO
    if data.startswith(b"PK\x03\x04"):
        return WORD if b"word/document.xml" in data else None
    return TEXT if plain_text(data) is not None else None


def plain_text(data: bytes) -> str | None:
    """The words of a plain text file in UTF-8 (or UTF-16 with its mark), or None where the bytes are not text."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
    elif b"\x00" in data:
        return None
    else:
        text = data.decode("utf-8-sig", errors="replace")
    # Bytes that are not text come out as the replacement mark.
    if "\ufffd" in text or re.search(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", text) or not text.strip():
        return None
    return text.replace("\r\n", "\n").replace("\r", "\n")


def word_text(data: bytes) -> str:
    """The visible words of a Word file's body, paragraph by paragraph, a table's cells each on a line. Hidden text is left out."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            members = package.infolist()
            if (sum(item.file_size for item in members) > 200 * 1024 * 1024
                    or any(item.flag_bits & 1 for item in members) or "word/document.xml" not in package.namelist()):
                raise ValueError("unexpected package")
            body = _xml(package.read("word/document.xml"))
    except (zipfile.BadZipFile, ValueError, KeyError, OSError, SyntaxError):
        raise Failure("paper.unreadable_now") from None
    lines = []
    for paragraph in body.iter(_W + "p"):
        words = []
        for run in paragraph.iter(_W + "r"):
            properties = run.find(_W + "rPr")
            if properties is not None and (properties.find(_W + "vanish") is not None or properties.find(_W + "webHidden") is not None):
                continue
            for part in run:
                if part.tag == _W + "t":
                    words.append(part.text or "")
                elif part.tag == _W + "tab":
                    words.append("\t")
                elif part.tag in (_W + "br", _W + "cr"):
                    words.append("\n")
        lines.append("".join(words))
    text = "\n".join(lines).strip()
    if not text:
        raise Failure("paper.unreadable_now")
    return text


def text_pages(text: str) -> list[str]:
    """Pages of at most PAGE_WORDS characters, cut at a blank line, else a line, else a space, so that no word is split."""
    pages, rest = [], text.strip()
    while rest:
        if len(rest) <= PAGE_WORDS:
            pages.append(rest)
            break
        window = rest[:PAGE_WORDS]
        cut = max(window.rfind("\n\n"), 0) or max(window.rfind("\n"), 0) or max(window.rfind(" "), 0) or PAGE_WORDS
        pages.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
        if len(pages) > PAGES:
            raise Failure("paper.unreadable_now")
    return pages


class Ffmpeg:
    """The project's own ffmpeg (DR-046). A recording is handed to it as a file in NM's own work folder, since a video's index may stand
    at its end, and the file is removed at once; pictures go through its input, and everything comes back through its output."""

    def __init__(self, program: Path, work: Path):
        self.program, self.work = program, work

    def _run(self, arguments: list[str], data: bytes) -> bytes:
        try:
            done = subprocess.run([str(self.program), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *arguments],
                                  input=data, capture_output=True, timeout=_SECONDS, check=False,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired):
            raise Failure("paper.unreadable_now") from None
        if done.returncode != 0 or not done.stdout:
            raise Failure("paper.unreadable_now")
        return done.stdout

    def picture(self, data: bytes) -> bytes:
        """A grey JPEG of the picture, its longest side at most SIDE pixels, its metadata left behind."""
        scale = f"scale='if(gt(iw,ih),min({SIDE},iw),-2)':'if(gt(iw,ih),-2,min({SIDE},ih))',format=gray"
        return self._run(["-i", "pipe:0", "-frames:v", "1", "-vf", scale, "-map_metadata", "-1", "-f", "image2", "-c:v", "mjpeg",
                          "-q:v", "3", "pipe:1"], data)

    def grey_jpeg(self, pixels: bytes, width: int, height: int) -> bytes:
        """A grey JPEG of a rendered page's pixels, one byte each, row by row."""
        return self._run(["-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{width}x{height}", "-i", "pipe:0", "-frames:v", "1",
                          "-f", "image2", "-c:v", "mjpeg", "-q:v", "3", "pipe:1"], pixels)

    def sound(self, data: bytes, *, start: float = 0.0, seconds: float = LONGEST + 1) -> bytes:
        """The recording's sound (a video's sound track) as 16-bit mono samples at RATE: from `start` for `seconds`, or the whole of it
        up to LONGEST seconds and one more."""
        self.work.mkdir(exist_ok=True)
        file = self.work / f"{identifiers.new('paper')}.recording"
        file.write_bytes(data)
        try:
            return self._run(["-ss", f"{start:.4f}", "-i", str(file), "-vn", "-sn", "-dn", "-ac", "1", "-ar", str(RATE),
                              "-t", f"{seconds:.4f}", "-f", "s16le", "pipe:1"], b"")
        finally:
            file.unlink(missing_ok=True)
