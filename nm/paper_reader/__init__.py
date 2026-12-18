"""P9. Bounded offline reading for explicitly approved synthetic text PDFs only."""
from __future__ import annotations

import base64
import hashlib
import struct
import threading
import zlib
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass

from nm.shared.failures import Failure

# PDFium is process-global. Do not use separate instances concurrently.
_RENDER = threading.Lock()
LIMIT = 65536
PART = 2048


@dataclass(frozen=True)
class Clearance:
    digest: str
    scanner: str
    policy: str
    verdict: str


class Reader:
    """No default scanner or approved files. Only the isolated evaluator injects these."""

    def __init__(self, approved: frozenset[str], scan: Callable[[bytes], Clearance], *, scanner: str, policy: str, cite: Callable[[str], str]):
        self.cite = cite
        self.approved, self.scan, self.scanner, self.policy = approved, scan, scanner, policy

    def check(self, data: bytes, digest: str) -> dict[str, str]:
        if not 0 < len(data) <= LIMIT or hashlib.sha256(data).hexdigest() != digest:
            raise Failure("handover.refused")
        try:
            proof = self.scan(data)
        except (OSError, TimeoutError):
            raise Failure("upload.unchecked") from None
        if not isinstance(proof, Clearance) or not self.scanner or not self.policy or (
                proof.digest, proof.scanner, proof.policy) != (digest, self.scanner, self.policy):
            raise Failure("upload.unchecked")
        if proof.verdict == "infected":
            raise Failure("upload.malware")
        if proof.verdict != "clean":
            raise Failure("upload.unchecked")
        if digest not in self.approved or not data.startswith(b"%PDF-") or not data.rstrip().endswith(b"%%EOF"):
            raise Failure("paper.kind_not_read")
        return {"digest": digest, "scanner": proof.scanner, "policy": proof.policy}

    def read(self, data: bytes, proof: dict[str, str]) -> list[dict[str, str]]:
        # Check again at handoff, not just while finishing the upload.
        with _RENDER:
            if self.check(data, proof["digest"]) != proof:
                raise Failure("upload.unchecked")
            pages = _render(data)
            for page in pages:
                # The simulated lead cites a literal passage only. No legal analysis.
                page["quote"] = self.cite(page["text"])
                if not page["quote"] or page["quote"] not in page["text"]:
                    raise Failure("paper.unreadable_now")
            return pages


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def _preview(bitmap) -> str:
    """Lossless grayscale PNG from the actual visible page, without the original PDF's actions."""
    width, height = bitmap.width, bitmap.height
    pixels = bytes(bitmap.buffer)
    scanlines = b"".join(b"\x00" + pixels[row * bitmap.stride:row * bitmap.stride + width] for row in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(scanlines)) + _chunk(b"IEND", b"")
    return base64.b64encode(png).decode("ascii")


def _visible(raw, text, bitmap) -> str:
    # The only admitted fixtures have opaque, solid foreground text on plain white.
    # Ignore white, hidden and transparent glyphs. No OCR, forms or active PDF actions.
    if not 0 < text.count_chars() <= 6000:
        raise Failure("paper.unreadable_now")
    out = []
    pixels = bytes(bitmap.buffer)
    for i in range(text.count_chars()):
        letter = chr(raw.FPDFText_GetUnicode(text, i))
        if letter.isspace():
            out.append(letter)
            continue
        obj = raw.FPDFText_GetTextObject(text, i)
        if not obj or raw.FPDFTextObj_GetTextRenderMode(obj) != 0:
            continue
        channels = [raw.c_uint() for _ in range(4)]
        if not raw.FPDFPageObj_GetFillColor(obj, *channels):
            raise Failure("paper.unreadable_now")
        red, green, blue, alpha = (value.value for value in channels)
        if alpha != 255 or max(red, green, blue) >= 230:
            continue
        left, bottom, right, top = text.get_charbox(i)
        x, y = int(left * 1.5), bitmap.height - int(top * 1.5 + 0.99)
        end, base = int(right * 1.5 + 0.99), bitmap.height - int(bottom * 1.5)
        if 0 <= x < end <= bitmap.width and 0 <= y < base <= bitmap.height:
            if any(min(pixels[row * bitmap.stride + x:row * bitmap.stride + end]) < 230 for row in range(y, base)):
                out.append(letter)
    result = "".join(out).strip().replace("\r\n", "\n")
    if not result:
        raise Failure("paper.unreadable_now")
    return result


def _render(data: bytes) -> list[dict[str, str]]:
    import pypdfium2 as pdf

    try:
        with closing(pdf.PdfDocument(data)) as doc:
            if len(doc) != 2:
                raise Failure("paper.unreadable_now")
            pages = []
            for index in range(2):
                with closing(doc[index]) as page:
                    if not all(0 < value <= 1200 for value in page.get_size()):
                        raise Failure("paper.unreadable_now")
                    with closing(page.render(scale=1.5, grayscale=True)) as bitmap:
                        image = _preview(bitmap)
                        with closing(page.get_textpage()) as text:
                            pages.append({"image": image, "text": _visible(pdf.raw, text, bitmap)})
            return pages
    except (pdf.PdfiumError, ValueError, OverflowError):
        raise Failure("paper.unreadable_now") from None
