"""P9. Bounded offline reading for explicitly approved synthetic text PDFs only."""
from __future__ import annotations

import base64
import hashlib
import io
import struct
import threading
import zlib
import wave
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from typing import Any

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


@dataclass(frozen=True)
class MediaInput:
    """Original core position and exact contextual bytes for a qualified reader."""
    kind: str
    digest: str
    start: int
    end: int
    context_start: int
    context_end: int
    sample_rate: int | None = None


@dataclass(frozen=True)
class MediaReading:
    text: str
    status: str
    reason: str | None = None
    speaker: str | None = None
    alternatives: tuple[str, ...] = ()


class Reader:
    """No default scanner or approved files. Only the isolated evaluator injects these."""

    def __init__(self, approved: frozenset[str], scan: Callable[[bytes], Clearance], *, scanner: str, policy: str, cite: Callable[[str], str],
                 media: Callable[[MediaInput, bytes], MediaReading] | None = None, media_revision: str | None = None,
                 segment_seconds: int = 60, overlap_ms: int = 250):
        if media is not None and (not media_revision or type(segment_seconds) is not int or not 1 <= segment_seconds <= 60
                                or type(overlap_ms) is not int or not 0 <= overlap_ms <= 500):
            raise ValueError("A media evaluator must bind its revision and segment settings")
        self.cite = cite
        self.approved, self.scan, self.scanner, self.policy = approved, scan, scanner, policy
        self.media, self.media_revision = media, media_revision
        self.segment_seconds, self.overlap_ms = segment_seconds, overlap_ms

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
        pdf = data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF")
        media = self.media is not None and (data.startswith(b"\x89PNG\r\n\x1a\n") or data[:4] == b"RIFF" and data[8:12] == b"WAVE")
        if digest not in self.approved or not (pdf or media):
            raise Failure("paper.kind_not_read")
        reading = "visible-text-2" if self.media is None else f"visible-media-1/{self.media_revision}/{self.segment_seconds}/{self.overlap_ms}"
        return {"digest": digest, "scanner": proof.scanner, "policy": proof.policy, "reading": reading}

    def read(self, data: bytes, proof: dict[str, str]) -> list[dict[str, Any]]:
        # Check again at handoff, not just while finishing the upload.
        with _RENDER:
            if self.check(data, proof["digest"]) != proof:
                raise Failure("upload.unchecked")
            if data.startswith(b"%PDF-"):
                pages = _render(data) if self.media is None else _render(data, self._read_image)
            elif data.startswith(b"\x89PNG"):
                pages = [self._read_image(_clean_png(data))]
            else:
                pages = self._audio(data, proof["digest"])
            for page in pages:
                # An uncertain or unread original can be opened, and cannot
                # supply an exact quotation. The evaluator's cite is simulated.
                page["quote"] = ""
                if page["status"] == "read":
                    page["quote"] = self.cite(page["text"])
                    if not page["quote"] or page["quote"] not in page["text"]:
                        raise Failure("paper.unreadable_now")
            return pages

    def _observation(self, position, data):
        result = self.media(position, data)
        if (not isinstance(result, MediaReading) or result.status not in ("read", "uncertain", "unread")
                or not isinstance(result.text, str) or len(result.text) > 6000 or (result.status == "read" and not result.text)
                or (result.status != "read" and not result.reason)
                or (result.reason is not None and (not isinstance(result.reason, str) or len(result.reason) > 1000))
                or (result.speaker is not None and (not isinstance(result.speaker, str) or len(result.speaker) > 200))
                or not isinstance(result.alternatives, tuple) or len(result.alternatives) > 10
                or any(not isinstance(one, str) or len(one) > 1000 for one in result.alternatives)):
            raise Failure("paper.unreadable_now")
        return {"text": result.text, "status": result.status, "reason": result.reason,
                "speaker": result.speaker, "alternatives": list(result.alternatives)}

    def _read_image(self, data):
        position = MediaInput("image", hashlib.sha256(data).hexdigest(), 0, 1, 0, 1)
        return self._observation(position, data) | {"image": base64.b64encode(data).decode("ascii")}

    def _audio(self, data, digest):
        try:
            with wave.open(io.BytesIO(data), "rb") as source:
                channels, width, rate, total = source.getnchannels(), source.getsampwidth(), source.getframerate(), source.getnframes()
                if channels not in (1, 2) or width not in (1, 2) or not 6000 <= rate <= 48000 or not total:
                    raise Failure("paper.kind_not_read")
                frames = source.readframes(total)
                stride = channels * width
                if len(frames) != total * stride:
                    raise Failure("paper.unreadable_now")
        except (wave.Error, EOFError):
            raise Failure("paper.kind_not_read") from None
        pages = []
        size, overlap = rate * self.segment_seconds, rate * self.overlap_ms // 1000
        for start in range(0, total, size):
            end = min(start + size, total)
            left, right = max(0, start - overlap), min(total, end + overlap)
            context = _wav(frames[left * stride:right * stride], channels, width, rate)
            original = _wav(frames[start * stride:end * stride], channels, width, rate)
            position = MediaInput("audio", digest, start, end, left, right, rate)
            reading = self._observation(position, context)
            pages.append(reading | {"audio": base64.b64encode(original).decode("ascii"), "start_frame": start,
                                   "end_frame": end, "sample_rate": rate, "context_start": left, "context_end": right})
        return pages


def _wav(frames, channels, width, rate):
    stream = io.BytesIO()
    with wave.open(stream, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(width)
        writer.setframerate(rate)
        writer.writeframes(frames)
    return stream.getvalue()


def _clean_png(data: bytes) -> bytes:
    """Bound and retain standard visible PNG pixels, excluding text metadata."""
    signature = b"\x89PNG\r\n\x1a\n"
    if not data.startswith(signature):
        raise Failure("paper.kind_not_read")
    position, header, packed = len(signature), None, bytearray()
    while position + 12 <= len(data):
        length = struct.unpack_from(">I", data, position)[0]
        if position + length + 12 > len(data):
            raise Failure("paper.unreadable_now")
        kind = data[position+4:position+8]
        body = data[position+8:position+8+length]
        crc = struct.unpack_from(">I", data, position+8+length)[0]
        position += length + 12
        if crc != zlib.crc32(kind + body):
            raise Failure("paper.unreadable_now")
        if kind == b"IHDR" and header is None and not packed and len(body) == 13:
            width, height, depth, color, compression, filtering, interlace = struct.unpack(">IIBBBBB", body)
            if not (0 < width <= 2048 and 0 < height <= 2048 and depth == 8 and color in (0, 2, 4, 6)
                    and compression == filtering == interlace == 0):
                raise Failure("paper.kind_not_read")
            header = body
        elif kind == b"IDAT" and header:
            packed.extend(body)
        elif kind in (b"tEXt", b"zTXt", b"iTXt") and header:
            continue
        elif kind == b"IEND" and header and packed and not body and position == len(data):
            channels = {0: 1, 2: 3, 4: 2, 6: 4}[color]
            row = width * channels + 1
            bound = row * height
            try:
                decoder = zlib.decompressobj()
                pixels = decoder.decompress(packed, bound + 1)
            except zlib.error:
                raise Failure("paper.unreadable_now") from None
            if len(pixels) != bound or not decoder.eof or decoder.unused_data or any(pixels[i] > 4 for i in range(0, bound, row)):
                raise Failure("paper.unreadable_now")
            return signature + _chunk(b"IHDR", header) + _chunk(b"IDAT", bytes(packed)) + _chunk(b"IEND", b"")
        else:
            raise Failure("paper.kind_not_read")
    raise Failure("paper.unreadable_now")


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


def _simple_text_page(page, raw) -> None:
    """Hold layers whose visible contribution this small native reader cannot prove.

    A pixel in a glyph box is not evidence that the glyph itself painted it.
    This offline reader only admits the bounded plain-text fixture format. Any
    other paint operation, annotation, or later text intersecting visible text
    needs a visible image reading before it can supply facts.
    """
    if page.get_rotation() != 0 or raw.FPDFPage_GetAnnotCount(page) != 0:
        raise Failure("paper.unreadable_now")
    visible = []
    decorations = []
    def intersects(first, second):
        l, b, r, t = first
        left, bottom, right, top = second
        return left < r and right > l and bottom < t and top > b
    for obj in page.get_objects():
        if obj.type == raw.FPDF_PAGEOBJ_PATH:
            decorations.append(obj.get_bounds())
            continue
        if obj.type != raw.FPDF_PAGEOBJ_TEXT:
            raise Failure("paper.unreadable_now")
        mode = raw.FPDFTextObj_GetTextRenderMode(obj)
        if mode == 3:
            continue
        if mode != 0:
            raise Failure("paper.unreadable_now")
        channels = [raw.c_uint() for _ in range(4)]
        if not raw.FPDFPageObj_GetFillColor(obj, *channels):
            raise Failure("paper.unreadable_now")
        red, green, blue, alpha = (value.value for value in channels)
        if alpha == 0:
            continue
        if alpha != 255:
            raise Failure("paper.unreadable_now")
        bounds = obj.get_bounds()
        if any(intersects(bounds, prior) for prior in visible):
            raise Failure("paper.unreadable_now")
        if max(red, green, blue) < 230:
            visible.append(bounds)
        elif min(red, green, blue) < 250:
            raise Failure("paper.unreadable_now")
    # A disjoint header rule or border cannot supply glyph pixels. A path
    # overlapping the text could obscure a date while retaining its native
    # layer and therefore cannot be accepted on this reading method.
    if any(intersects(bounds, decoration) for bounds in visible for decoration in decorations):
        raise Failure("paper.unreadable_now")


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


def _render(data: bytes, image_read=None) -> list[dict[str, Any]]:
    import pypdfium2 as pdf

    try:
        with closing(pdf.PdfDocument(data)) as doc:
            if not 1 <= len(doc) <= 16:
                raise Failure("paper.unreadable_now")
            pages = []
            for index in range(len(doc)):
                with closing(doc[index]) as page:
                    if not all(0 < value <= 1200 for value in page.get_size()):
                        raise Failure("paper.unreadable_now")
                    with closing(page.render(scale=1.5, grayscale=True)) as bitmap:
                        image = _preview(bitmap)
                        try:
                            _simple_text_page(page, pdf.raw)
                            with closing(page.get_textpage()) as text:
                                pages.append({"image": image, "text": _visible(pdf.raw, text, bitmap), "status": "read"})
                        except Failure:
                            if image_read is None:
                                raise
                            pages.append(image_read(base64.b64decode(image)))
            return pages
    except (pdf.PdfiumError, ValueError, OverflowError):
        raise Failure("paper.unreadable_now") from None
