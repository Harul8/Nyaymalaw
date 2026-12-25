"""DR-046: the kinds of paper NM takes beyond PDF, told by their bytes, and what code reads of them without a model. CR-31: the limits on
what it takes, and why a file is refused.

Word and plain text are read here into pages of words. Pictures, recordings and video are turned by ffmpeg, held in the project's own
folder, into a bounded grey picture or 16 kHz mono sound; a model reads those later, in the worker. Nothing is written to disk, and no
package relationship, macro or link is followed.
"""
from __future__ import annotations

import io
import lzma
import re
import subprocess
import zipfile
import zlib
from pathlib import Path
from typing import Any

from nm.paper_reader.folder_word import _W, _xml
from nm.shared import identifiers
from nm.shared.failures import Failure

#: How the kinds read here are named in a paper's clearance.
PDF, PICTURE, WAV, SOUND, VIDEO, WORD, TEXT = "pdf", "picture", "wav", "sound", "video", "word", "text"
#: What a model reads: a page that shows no words code can trust, a photograph, and every recording.
NEEDS_FFMPEG = frozenset({PICTURE, SOUND, VIDEO})
# CR-31: what NM takes in one paper and with one message. These figures stand here alone: the reader, the store, the words of a refusal and
# the page all take them from here, so that no two of them can disagree.
#: The most bytes of one paper, and of one message's papers together; the bytes of one piece as a paper is sent up; and the most papers.
LIMIT, MESSAGE, PART, PAPERS = 10 * 1024 * 1024, 25 * 1024 * 1024, 512 * 1024, 8
#: The words of one page cut from Word or plain text, and the most pages any one paper gives.
PAGE_WORDS, PAGES = 3000, 100
#: The longest recording read, in seconds, and the rate it is read at.
LONGEST, RATE = 60 * 60, 16000
#: The longest side of a picture sent to the model, in pixels.
SIDE = 2000
_SECONDS = 120
_AUDIO_BRANDS = {b"M4A ", b"M4B ", b"M4P ", b"F4A "}
#: Photographs that begin as a video does, an iPhone's own among them. NM opens none of these.
_PICTURE_BRANDS = {b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"hevm", b"hevs", b"mif1", b"msf1", b"avif", b"avis"}


def limits(ffmpeg: bool = True) -> dict[str, Any]:
    """What NM takes, for the page to show and to keep to, and for the words of a refusal: the figures, the kinds in an advocate's words, and
    the endings that their files go by. ffmpeg opens all the kinds but the first three, and without it NM does not take the rest."""
    kinds = ((f"PDF (up to {PAGES} pages)", (".pdf",)), ("Word (.docx)", (".docx",)), ("text (.txt)", (".txt",)),
             ("photographs (.jpg, .jpeg, .png)", (".jpg", ".jpeg", ".png")),
             ("recordings (.mp3, .m4a, .wav, .ogg)", (".mp3", ".m4a", ".wav", ".ogg")),
             (f"video (.mp4, .mov), both up to {LONGEST // 60} minutes", (".mp4", ".mov")))[:None if ffmpeg else 3]
    *names, last = [name for name, _ in kinds]
    return {"file": LIMIT, "message": MESSAGE, "piece": PART, "papers": PAPERS, "pages": PAGES, "kinds": f"{', '.join(names)} and {last}",
            "endings": [ending for _, endings in kinds for ending in endings]}


def kind_of(data: bytes) -> str | None:
    """What the bytes are, whatever the file was called; None for a kind NM does not read."""
    if data.startswith(b"%PDF-"):
        return PDF if b"%%EOF" in data[-2048:] else None
    if data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff"):
        return PICTURE
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return WAV
    if data[4:8] == b"ftyp":
        return None if data[8:12] in _PICTURE_BRANDS else SOUND if data[8:12] in _AUDIO_BRANDS else VIDEO
    if data.startswith((b"ID3", b"OggS", b"fLaC")) or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):
        return SOUND
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return VIDEO
    if data.startswith(b"PK\x03\x04"):
        return WORD if b"word/document.xml" in data else None
    return TEXT if plain_text(data) is not None else None


def why_not_taken(data: bytes) -> str:
    """Why a file is refused that `kind_of` finds no kind for, as the failure's `kind`. One that NM would take if it were whole, unlocked or
    not empty is told apart from one of another kind."""
    if b"%PDF-" in data[:1024] or (data.startswith(b"PK\x03\x04") and not zipfile.is_zipfile(io.BytesIO(data))):
        return "PaperDamaged"
    if data.startswith(b"\xd0\xcf\x11\xe0") and "EncryptedPackage".encode("utf-16-le") in data:
        return "PaperLocked"  # Word keeps a file with a password in a package of its own
    if _as_text(data) is not None:
        return "PaperEmpty"
    return "PaperKind" if re.search(rb"[\x00-\x08\x0b\x0e-\x1f\x7f]", data) else "PaperEncoding"


def plain_text(data: bytes) -> str | None:
    """The words of a plain text file in UTF-8 (or UTF-16 with its mark), or None where the bytes are not text, or hold no words."""
    text = _as_text(data)
    return text if text and text.strip() else None


def _as_text(data: bytes) -> str | None:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
    elif b"\x00" in data:
        return None
    else:
        text = data.decode("utf-8-sig", errors="replace")
    # Bytes that are not text come out as the replacement mark.
    if "\ufffd" in text or re.search(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", text):
        return None
    return text.replace("\r\n", "\n").replace("\r", "\n")


def word_text(data: bytes) -> str:
    """The visible words of a Word file's body, paragraph by paragraph, a table's cells each on a line. Hidden text is left out."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            members = package.infolist()
            if any(item.flag_bits & 1 for item in members):
                raise Failure("paper.unreadable_now", kind="PaperLocked")
            if sum(item.file_size for item in members) > 200 * 1024 * 1024 or "word/document.xml" not in package.namelist():
                raise ValueError("unexpected package")
            body = _xml(package.read("word/document.xml"))
    except (zipfile.BadZipFile, zlib.error, lzma.LZMAError, NotImplementedError, ValueError, LookupError, OSError, SyntaxError):
        raise Failure("paper.unreadable_now", kind="PaperDamaged") from None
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
    return "\n".join(lines)


def text_pages(text: str) -> list[str]:
    """Pages of at most PAGE_WORDS characters, cut at a blank line, else a line, else a space, so that no word is split. A file with no
    words, or with more than PAGES of these pages, is refused, and all are counted, so that the advocate is told by how much."""
    text, pages, start = text.strip(), [], 0
    if not text:
        raise Failure("paper.unreadable_now", kind="PaperEmpty")
    while len(text) - start > PAGE_WORDS:
        end = start + PAGE_WORDS
        cut = next((at for mark in ("\n\n", "\n", " ") if (at := text.rfind(mark, start, end)) > start), end)
        pages.append(text[start:cut].rstrip())
        start = cut
        while text[start].isspace():
            start += 1
    pages.append(text[start:])
    if len(pages) > PAGES:
        raise Failure("paper.unreadable_now", kind="PaperWords", numbers={"pages": len(pages), "most": PAGES, "letters": PAGE_WORDS})
    return pages


class Ffmpeg:
    """The project's own ffmpeg (DR-046). A recording is handed to it as a file in NM's own work folder, since a video's index may stand
    at its end, and the file is removed at once; pictures go through its input, and everything comes back through its output."""

    def __init__(self, program: Path, work: Path):
        self.program, self.work = program, work

    def _run(self, arguments: list[str], data: bytes, refused: str) -> bytes:
        """What the program writes. `refused` is the failure's `kind` where it can make nothing of what it was given."""
        try:
            done = subprocess.run([str(self.program), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *arguments],
                                  input=data, capture_output=True, timeout=_SECONDS, check=False,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired):
            raise Failure("paper.unreadable_now", kind="PaperTrouble") from None  # NM's own trouble, and nothing wrong with the paper
        if done.returncode != 0 or not done.stdout:
            raise Failure("paper.unreadable_now", kind=refused)
        return done.stdout

    def picture(self, data: bytes) -> bytes:
        """A grey JPEG of the picture, its longest side at most SIDE pixels, its metadata left behind."""
        scale = f"scale='if(gt(iw,ih),min({SIDE},iw),-2)':'if(gt(iw,ih),-2,min({SIDE},ih))',format=gray"
        return self._run(["-i", "pipe:0", "-frames:v", "1", "-vf", scale, "-map_metadata", "-1", "-f", "image2", "-c:v", "mjpeg",
                          "-q:v", "3", "pipe:1"], data, "PaperDamaged")

    def grey_jpeg(self, pixels: bytes, width: int, height: int) -> bytes:
        """A grey JPEG of a rendered page's pixels, one byte each, row by row."""
        return self._run(["-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{width}x{height}", "-i", "pipe:0", "-frames:v", "1",
                          "-f", "image2", "-c:v", "mjpeg", "-q:v", "3", "pipe:1"], pixels, "PaperTrouble")

    def sound(self, data: bytes, *, start: float = 0.0, seconds: float = LONGEST + 1) -> bytes:
        """The recording's sound (a video's sound track) as 16-bit mono samples at RATE: from `start` for `seconds`, or the whole of it
        up to LONGEST seconds and one more."""
        self.work.mkdir(exist_ok=True)
        file = self.work / f"{identifiers.new('paper')}.recording"
        file.write_bytes(data)
        try:
            return self._run(["-ss", f"{start:.4f}", "-i", str(file), "-vn", "-sn", "-dn", "-ac", "1", "-ar", str(RATE),
                              "-t", f"{seconds:.4f}", "-f", "s16le", "pipe:1"], b"", "PaperUnheard")
        finally:
            file.unlink(missing_ok=True)
