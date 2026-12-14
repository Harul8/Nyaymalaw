"""Read admitted document bytes locally in a hard-bounded disposable process.

No OCR, network, filesystem extraction, fact admission or quarantine release.
Pages with no text layer can be drawn as images in the same kind of bounded
process, for the model to read them (owner decision, 15 Oct 2026); drawing reads
no text and carries no image metadata over.
PDF parser limits follow pypdf's documented content-stream warning, with hard
process memory containment because a compressed input bound cannot bound RAM.
"""
from __future__ import annotations

import ctypes
import hashlib
import io
import logging
import math
import multiprocessing
import re
import traceback
import warnings
import zipfile
import zlib
from dataclasses import replace
from pathlib import PurePosixPath
from xml.etree import ElementTree

from nm.open_matter.document_isolation import SandboxUnavailable, memory_limit
from nm.open_matter.document_text_port import (
    DOCUMENT_OPERATION,
    DOCUMENT_PROCESSOR,
    DOCUMENT_READER_VERSION,
    HIDDEN_WHY,
    AdmittedDocument,
    DocumentFormat,
    ExtractionBounds,
    ExtractionResult,
    HiddenText,
    LocatedText,
    TextState,
)
from nm.open_matter.media_contracts import MediaKind
from nm.open_matter.media_policy_contracts import Route, refuse_request
from nm.shared.optional_adapter import library

PROCESSOR = DOCUMENT_PROCESSOR
OPERATION = DOCUMENT_OPERATION
_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_LOCAL_PARTS = re.compile(r"word/(?:document|header\d+|footer\d+|footnotes|endnotes|comments)\.xml")
_log = logging.getLogger(__name__)
#: A drawn page fits within this many pixels on its longer side, as a JPEG.
PAGE_IMAGE_SIDE = 2000
PAGE_IMAGE_QUALITY = 85
#: Time allowed per page drawn, on top of the extraction deadline.
SECONDS_PER_PAGE = 4.0
#: Text that would not show on the page (R3.6, D469) is found from how each character is drawn, never
#: from its words. A character box under this many points tall cannot be read on the printed page.
TINY_POINTS = 2.0
#: Of 255: a glyph differing from what lies under it by less than this does not show (a 20% grey watermark
#: differs by about 21 and shows; white on white differs by 0).
FAINTEST = 12
#: A page is drawn for the check at twice its size, an A4 page about two million pixels; a larger page is
#: drawn smaller, so the drawing stays within the reader's memory bound.
CHECK_SCALE = 2.0
CHECK_PIXELS = 2_100_000
_NOT_PAINTED = (3, 7)   # PDF text render modes that paint nothing
_OUTLINED = (1, 5)      # PDF text render modes that paint only the outline
_FAINT, _TINY, _OUTSIDE, _NOT_SHOWN = HIDDEN_WHY


class ExtractionRefused(ValueError):
    """The trusted input contract was not met; bytes were not parsed."""


class DocumentParserDefect(RuntimeError):
    """An unexpected programming failure, distinct from a malformed document."""


class _Unreadable(ValueError):
    def __init__(self, kind: str, reason: str, observed: int | None = None):
        super().__init__(reason)
        self.kind, self.reason, self.observed = kind, reason, observed


def _result(document: AdmittedDocument, *, failure: str, reason: str,
            observed: int | None = None) -> ExtractionResult:
    return ExtractionResult(document.source_sha256, document.admission.media_id,
        document.format, len(document.data), observed, failure=failure, reason=reason,
        parser=DOCUMENT_PROCESSOR, parser_version=DOCUMENT_READER_VERSION)


def _located(number: int, kind: str, part: str, text: str,
             bounds: ExtractionBounds, total: int) -> LocatedText:
    if len(text) > bounds.max_unit_characters or total + len(text) > bounds.max_text_characters:
        raise _Unreadable("text_bound", "the extracted text exceeds its declared bound")
    if text.strip():
        return LocatedText(number, kind, part, TextState.EXTRACTED, text)
    return LocatedText(number, kind, part, TextState.NO_TEXT_LAYER,
        reason="no readable text was obtained at this location; no OCR was performed")


def _plain(document: AdmittedDocument, bounds: ExtractionBounds) -> ExtractionResult:
    try:
        text = document.data.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as exc:
        raise _Unreadable("encoding_unavailable", "the text is not valid UTF-8") from exc
    if any(not c.isprintable() and c not in "\t\r\n\f" for c in text):
        raise _Unreadable("malformed", "the input contains non-text control bytes")
    parts = text.split("\f")
    if len(parts) > bounds.max_units:
        raise _Unreadable("unit_bound", "the text exceeds its declared part bound", len(parts))
    units, total = [], 0
    for number, part in enumerate(parts, 1):
        units.append(_located(number, "part", "utf8-text", part, bounds, total))
        total += len(part)
    return ExtractionResult(document.source_sha256, document.admission.media_id,
        document.format, len(document.data), len(units), tuple(units),
        parser="strict-utf8", parser_version="1")


def _xml(data: bytes, bounds: ExtractionBounds) -> ElementTree.Element:
    if len(data) > bounds.max_stream_bytes:
        raise _Unreadable("stream_bound", "a document XML part exceeds its declared bound")
    # Removing NUL bytes for this lexical check also detects UTF-16 declarations.
    # Entities are rejected before parsing, not expanded and then measured.
    if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)\b", data.replace(b"\x00", b""), re.I):
        raise _Unreadable("unsafe_xml", "document XML contains an entity or DTD declaration")
    depth = elements = 0
    root = None
    for event, element in ElementTree.iterparse(io.BytesIO(data), events=("start", "end")):
        if event == "start":
            depth += 1
            elements += 1
            if root is None:
                root = element
            if depth > bounds.max_xml_depth or elements > bounds.max_xml_elements:
                raise _Unreadable("xml_bound", "document XML exceeds its structural bound")
        else:
            depth -= 1
    if root is None:
        raise _Unreadable("malformed", "the document XML has no root")
    return root


def _word(document: AdmittedDocument, bounds: ExtractionBounds) -> ExtractionResult:
    if not document.data.startswith(b"PK\x03\x04"):
        raise _Unreadable("malformed", "the document is not a Word ZIP container")
    units, total = [], 0
    with zipfile.ZipFile(io.BytesIO(document.data)) as archive:
        entries = archive.infolist()
        if len(entries) > bounds.max_zip_entries:
            raise _Unreadable("zip_bound", "the document exceeds its ZIP entry bound")
        names = [entry.filename for entry in entries]
        if len(set(names)) != len(names):
            raise _Unreadable("malformed", "duplicate ZIP part names are ambiguous")
        if "word/document.xml" not in names or "[Content_Types].xml" not in names:
            raise _Unreadable("malformed", "the container lacks the required Word parts")
        for entry in entries:
            path = PurePosixPath(entry.filename)
            if path.is_absolute() or ".." in path.parts or "\\" in entry.filename:
                raise _Unreadable("unsafe_container", "a ZIP part has an unsafe path")
            if entry.flag_bits & 1:
                raise _Unreadable("encrypted", "encrypted document parts were not read")
            if entry.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
                raise _Unreadable("unsupported", "a ZIP compression method is unavailable")
            if entry.file_size > bounds.max_stream_bytes:
                raise _Unreadable("stream_bound", "a ZIP part exceeds its declared size bound")
        if sum(entry.file_size for entry in entries) > bounds.max_bytes:
            raise _Unreadable("zip_bound", "expanded ZIP parts exceed the document byte bound")
        if any(name.lower().endswith("vbaproject.bin") for name in names):
            raise _Unreadable("unsupported", "macro-enabled containers are not supported")
        with archive.open("[Content_Types].xml") as stream:
            content_types = _xml(stream.read(bounds.max_stream_bytes + 1), bounds)
        type_namespace = "{http://schemas.openxmlformats.org/package/2006/content-types}"
        main_type = ("application/vnd.openxmlformats-officedocument."
                     "wordprocessingml.document.main+xml")
        if (content_types.tag != type_namespace + "Types"
                or not any(element.tag == type_namespace + "Override"
                    and element.get("PartName") == "/word/document.xml"
                    and element.get("ContentType") == main_type for element in content_types)):
            raise _Unreadable("malformed", "the ZIP content types do not identify a Word document")
        parts = sorted(name for name in names if _LOCAL_PARTS.fullmatch(name))
        parts.remove("word/document.xml")
        parts.insert(0, "word/document.xml")
        for part in parts:
            with archive.open(part) as stream:
                data = stream.read(bounds.max_stream_bytes + 1)
            tree = _xml(data, bounds)
            if part == "word/document.xml" and (tree.tag != _WORD + "document"
                                               or tree.find(_WORD + "body") is None):
                raise _Unreadable("malformed", "the Word main part has no document body")
            for number, paragraph in enumerate(tree.iter(_WORD + "p"), 1):
                if len(units) >= bounds.max_units:
                    raise _Unreadable("unit_bound", "the document exceeds its part bound")
                chunks = []
                for element in paragraph.iter():
                    if element.tag == _WORD + "t":
                        chunks.append(element.text or "")
                    elif element.tag == _WORD + "tab":
                        chunks.append("\t")
                    elif element.tag in {_WORD + "br", _WORD + "cr"}:
                        chunks.append("\n")
                text = "".join(chunks)
                units.append(_located(number, "part", part, text, bounds, total))
                total += len(text)
        excluded = ("embedded objects and image-only content were not read",
                    "external relationships were not followed",
                    "tracked deletions and revision meaning were not assessed")
        if not units:
            units.append(_located(1, "part", "word/document.xml", "", bounds, total))
    return ExtractionResult(document.source_sha256, document.admission.media_id,
        document.format, len(document.data), len(units), tuple(units), excluded=excluded,
        parser="bounded-ooxml", parser_version="1")


def _pdf(document: AdmittedDocument, bounds: ExtractionBounds) -> ExtractionResult:
    if not document.data.startswith(b"%PDF-"):
        raise _Unreadable("malformed", "the input has no PDF container signature")
    if not library("pypdf").usable or not library("pypdfium2").usable:
        raise _Unreadable("capability_unavailable", "the local PDF text reader is unavailable")
    import pypdf
    import pypdfium2 as pdfium
    from pypdf.errors import PdfReadError

    # pypdf checks the container (strict parsing, encryption, the page and content-stream bounds); pdfium
    # reads each page's words and, in the same pass, what would not show (R3.6). One reading, not two.
    unread = {}
    try:
        reader = pypdf.PdfReader(io.BytesIO(document.data), strict=True)
    except PdfReadError as exc:
        raise _Unreadable("malformed", "the PDF container could not be parsed") from exc
    try:
        if reader.is_encrypted:
            raise _Unreadable("encrypted", "the encrypted PDF was not read")
        count = len(reader.pages)
        if count < 1:
            raise _Unreadable("malformed", "the PDF contains no readable pages", 0)
        if count > bounds.max_units:
            raise _Unreadable("unit_bound", "the PDF exceeds its declared page bound", count)
        for number, page in enumerate(reader.pages, 1):
            try:
                content = page.get_contents()
                if content is not None and len(content.get_data()) > bounds.max_stream_bytes:
                    unread[number] = "the page content stream exceeds its declared byte bound"
            except PdfReadError:
                unread[number] = "this PDF page could not be parsed"
    finally:
        reader.close()
    try:
        pdf = pdfium.PdfDocument(document.data)
    except pdfium.PdfiumError as exc:
        raise _Unreadable("malformed", "the PDF container could not be parsed") from exc
    units, total = [], 0
    try:
        if len(pdf) != count:
            raise _Unreadable("malformed", "the PDF's pages could not be counted with certainty", count)
        for number in range(1, count + 1):
            if number in unread:
                units.append(LocatedText(number, "page", "pdf", TextState.UNAVAILABLE, reason=unread[number]))
                continue
            try:
                page = pdf[number - 1]
            except pdfium.PdfiumError:
                units.append(LocatedText(number, "page", "pdf", TextState.UNAVAILABLE,
                    reason="this PDF page could not be parsed"))
                continue
            try:
                text, hidden, unchecked = _page_words(page)
            finally:
                page.close()
            units.append(replace(_located(number, "page", "pdf", text, bounds, total),
                                 hidden=hidden, unchecked=unchecked))
            total += len(text)
    finally:
        pdf.close()
    return ExtractionResult(document.source_sha256, document.admission.media_id,
        document.format, len(document.data), count, tuple(units),
        excluded=("image-only content was not read; no OCR was performed",
                  "embedded objects and external references were not followed"),
        parser="pypdf+pdfium",
        parser_version=f"pypdf {pypdf.__version__}; pypdfium2 {pdfium.PYPDFIUM_INFO}")


def _page_words(page) -> tuple[str, tuple[HiddenText, ...], str]:
    """A page's words as they show, its runs of text that would not show, and why that check could not be
    made, if it could not (R3.6, D469).

    A character would not show if its box lies outside the page, is under TINY_POINTS tall, is set not to
    be painted, or, on the page as drawn, is no different from what lies under it (white on white, or
    covered over). Unpainted text over a picture is a scan's own recognised text and is read as it is."""
    import pypdfium2.raw as raw

    textpage = page.get_textpage()
    try:
        codes = [raw.FPDFText_GetUnicode(textpage.raw, i)
                 for i in range(raw.FPDFText_CountChars(textpage.raw))]
        # pdfium marks the hyphen of a word broken over a line as 2, and joins the line: the word is read whole.
        chars = [chr(code) if 2 < code <= 0x10FFFF else "" for code in codes]
        if any(char and not char.isspace() for char in chars):
            hidden, unchecked = _hidden_characters(page, textpage.raw, chars)
        else:
            hidden, unchecked = {}, ""
    finally:
        textpage.close()
    runs, covered = [], [False] * len(chars)
    for index in sorted(hidden):
        between = range(runs[-1][2] + 1, index) if runs else ()
        if runs and runs[-1][0] == hidden[index] and all(not chars[j].strip() for j in between):
            runs[-1][2] = index
        else:
            runs.append([hidden[index], index, index])
    for _, first, last in runs:
        covered[first:last + 1] = [True] * (last + 1 - first)
    shown = _joined(char for char, out in zip(chars, covered, strict=True) if not out)
    return shown, tuple(HiddenText(why, _joined(chars[first:last + 1])) for why, first, last in runs), unchecked


def _joined(chars) -> str:
    # pdfium gives characters beyond the basic plane as surrogate pairs and breaks lines as CR LF.
    text = "".join(chars).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _hidden_characters(page, textpage, chars) -> tuple[dict[int, str], str]:
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    width, height = page.get_size()
    scale = min(CHECK_SCALE, (CHECK_PIXELS / max(width * height, 1.0)) ** 0.5)
    size = (math.ceil(width * scale), math.ceil(height * scale))
    to_device = _page_to_device(raw, page, size)
    hidden, styles, pictures, words = {}, {}, None, []
    box = raw.FS_RECTF()
    for index, char in enumerate(chars):
        if not char or char.isspace():
            continue
        text_object = raw.FPDFText_GetTextObject(textpage, index)
        if not text_object or not raw.FPDFText_GetLooseCharBox(textpage, index, box):
            continue
        x0, y0 = to_device(box.left, box.top)
        x1, y1 = to_device(box.right, box.bottom)
        x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        if not (0 <= (x0 + x1) / 2 <= size[0] and 0 <= (y0 + y1) / 2 <= size[1]):
            hidden[index] = _OUTSIDE
            continue
        if max(box.top - box.bottom, box.right - box.left) < TINY_POINTS:  # either way up
            hidden[index] = _TINY
            continue
        key = ctypes.cast(text_object, ctypes.c_void_p).value
        if key not in styles:
            styles[key] = _style(raw, text_object)
        mode, grey = styles[key]
        if mode in _NOT_PAINTED:
            if pictures is None:
                pictures = _pictures(raw, page)
            middle = ((box.left + box.right) / 2, (box.bottom + box.top) / 2)
            if not any(left <= middle[0] <= right and bottom <= middle[1] <= top
                       for left, bottom, right, top in pictures):
                hidden[index] = _NOT_SHOWN
            continue
        if grey is not None:
            # Painted characters are looked at a word at a time: one run of one text object, unbroken by space.
            word = words[-1] if words else None
            if word and word[0] == key and word[2][-1] == index - 1:
                word[2].append(index)
                word[3] = (min(word[3][0], x0), min(word[3][1], y0), max(word[3][2], x1), max(word[3][3], y1))
            else:
                words.append([key, grey, [index], (x0, y0, x1, y1)])
    if not words:
        return hidden, ""
    try:
        drawing = page.render(scale=scale, grayscale=True)
    except pdfium.PdfiumError:
        return hidden, "the page could not be drawn to check its colours"
    try:
        image = drawing.to_pil()
    finally:
        drawing.close()
    distances = {}
    for _, grey, indexes, (x0, y0, x1, y1) in sorted(words, key=lambda word: word[1]):
        if grey not in distances:
            # One grey at a time is kept: each pixel's distance from the glyphs' own grey.
            distances = {grey: image.point([abs(value - grey) for value in range(256)])}
        left, top = max(int(x0), 0), max(int(y0), 0)
        right, bottom = min(max(math.ceil(x1), left + 1), image.width), min(max(math.ceil(y1), top + 1), image.height)
        if left < right and top < bottom:
            # A glyph shows only if some pixels under it lie nearer its grey than others do.
            nearest, farthest = distances[grey].crop((left, top, right, bottom)).getextrema()
            if farthest - nearest < FAINTEST:
                hidden.update(dict.fromkeys(indexes, _FAINT))
    return hidden, ""


def _page_to_device(raw, page, size):
    """Page space to the drawn page's pixels, through pdfium's own mapping (crop box and rotation included)."""
    device_x, device_y = ctypes.c_int(), ctypes.c_int()
    points = []
    for x, y in ((0.0, 0.0), (10_000.0, 0.0), (0.0, 10_000.0)):
        if not raw.FPDF_PageToDevice(page.raw, 0, 0, size[0], size[1], 0, x, y, device_x, device_y):
            raise _Unreadable("malformed", "a PDF page's geometry could not be read")
        points.append((device_x.value, device_y.value))
    (ox, oy), (ax, ay), (bx, by) = points
    xx, yx, xy, yy = (ax - ox) / 10_000, (ay - oy) / 10_000, (bx - ox) / 10_000, (by - oy) / 10_000
    return lambda x, y: (ox + xx * x + xy * y, oy + yx * x + yy * y)


def _style(raw, text_object):
    """A text object's render mode and the grey of the colour it paints with, as pdfium draws a page in grey,
    or None where its colour cannot be read."""
    mode = raw.FPDFTextObj_GetTextRenderMode(text_object)
    red, green, blue, alpha = (ctypes.c_uint() for _ in range(4))
    paint = raw.FPDFPageObj_GetStrokeColor if mode in _OUTLINED else raw.FPDFPageObj_GetFillColor
    if not paint(text_object, red, green, blue, alpha):
        return mode, None
    return mode, (red.value * 30 + green.value * 59 + blue.value * 11) // 100


def _pictures(raw, page) -> list[tuple[float, float, float, float]]:
    """The bounds of the page's pictures and drawn groups, under which unpainted text is a scan's own text."""
    found = []
    for index in range(raw.FPDFPage_CountObjects(page.raw)):
        page_object = raw.FPDFPage_GetObject(page.raw, index)
        if raw.FPDFPageObj_GetType(page_object) in (raw.FPDF_PAGEOBJ_IMAGE, raw.FPDF_PAGEOBJ_FORM):
            left, bottom, right, top = (ctypes.c_float() for _ in range(4))
            if raw.FPDFPageObj_GetBounds(page_object, left, bottom, right, top):
                found.append((left.value, bottom.value, right.value, top.value))
    return found


def _worker(document: AdmittedDocument, bounds: ExtractionBounds, connection) -> None:
    # Third-party parse diagnostics can quote untrusted original material.
    # This is a disposable process: suppress all of its logging, and send only
    # fixed input failures or value-free programmer stack locations to the parent.
    logging.disable(logging.CRITICAL)
    try:
        job = memory_limit(bounds.memory_bytes)
        del job  # The native handle remains open until this disposable process exits.
        readers = {DocumentFormat.TEXT: _plain, DocumentFormat.DOCX: _word,
                   DocumentFormat.PDF: _pdf}
        result = readers[document.format](document, bounds)
        connection.send(("result", result))
    except _Unreadable as exc:
        connection.send(("result", _result(document, failure=exc.kind,
            reason=exc.reason, observed=exc.observed)))
    except SandboxUnavailable:
        connection.send(("result", _result(document, failure="sandbox_unavailable",
            reason="hard parser memory containment is unavailable; nothing was read")))
    except (UnicodeError, zipfile.BadZipFile, ElementTree.ParseError, zlib.error):
        connection.send(("result", _result(document, failure="malformed",
            reason="the document container or encoded text could not be parsed")))
    except MemoryError:
        connection.send(("result", _result(document, failure="memory_bound",
            reason="the parser reached its hard memory bound; no complete reading is claimed")))
    except Exception as exc:  # noqa: BLE001 -- programming failures are surfaced, not hidden.
        # No exception value or input bytes enter shared diagnostics. Safe stack
        # locations distinguish a programmer failure from missing capability.
        frames = tuple((frame.filename, frame.lineno, frame.name)
                       for frame in traceback.extract_tb(exc.__traceback__))
        connection.send(("defect", (type(exc).__name__, frames)))
    finally:
        connection.close()


def _jpeg(image) -> bytes:
    from PIL import Image

    if image.mode not in ("RGB", "L"):
        rgba = image.convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    image.thumbnail((PAGE_IMAGE_SIDE, PAGE_IMAGE_SIDE))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=PAGE_IMAGE_QUALITY)  # no EXIF or other metadata is copied
    return out.getvalue()


def _pdf_pages(data: bytes, numbers: tuple[int, ...]) -> tuple[dict, dict]:
    import pypdfium2 as pdfium

    images, unread = {}, {}
    pdf = pdfium.PdfDocument(data)
    try:
        count = len(pdf)
        for number in numbers:
            if not 1 <= number <= count:
                unread[number] = "this page is not in the document"
                continue
            page = pdf[number - 1]
            try:
                width, height = page.get_size()
                scale = min(200 / 72, PAGE_IMAGE_SIDE / max(width, height, 1.0))
                bitmap = page.render(scale=scale)
                try:
                    images[number] = _jpeg(bitmap.to_pil())
                finally:
                    bitmap.close()
            except pdfium.PdfiumError:
                unread[number] = "this page could not be drawn as an image"
            finally:
                page.close()
    finally:
        pdf.close()
    return images, unread


def _image_page(data: bytes) -> tuple[dict, dict]:
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(data)) as image:
        if image.format not in ("PNG", "JPEG"):
            raise _Unreadable("unsupported", "only PNG and JPEG images are drawn")
        image.load()
        return {1: _jpeg(ImageOps.exif_transpose(image))}, {}


def _drawing_failure(exc: Exception) -> bool:
    """Failures a malformed page or image is expected to cause, not programming defects."""
    import pypdfium2 as pdfium
    from PIL import Image, UnidentifiedImageError

    return isinstance(exc, (pdfium.PdfiumError, UnidentifiedImageError, Image.DecompressionBombError,
                            Image.DecompressionBombWarning, OSError, SyntaxError, zlib.error))


def _page_worker(document: AdmittedDocument, numbers: tuple[int, ...], bounds: ExtractionBounds,
                 connection) -> None:
    logging.disable(logging.CRITICAL)
    try:
        job = memory_limit(bounds.memory_bytes)
        del job  # The native handle remains open until this disposable process exits.
        from PIL import Image

        # An image claiming more pixels than a page needs is refused, not decoded.
        Image.MAX_IMAGE_PIXELS = 60_000_000
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        drawn = (_pdf_pages(document.data, numbers) if document.format is DocumentFormat.PDF
                 else _image_page(document.data))
        connection.send(("pages", drawn))
    except _Unreadable as exc:
        connection.send(("failed", exc.reason))
    except SandboxUnavailable:
        connection.send(("failed", "hard memory containment is unavailable; nothing was drawn"))
    except MemoryError:
        connection.send(("failed", "drawing the pages reached its hard memory bound"))
    except Exception as exc:  # noqa: BLE001 -- programming failures are surfaced, not hidden.
        if _drawing_failure(exc):
            connection.send(("failed", "the pages could not be drawn as images"))
        else:
            frames = tuple((frame.filename, frame.lineno, frame.name)
                           for frame in traceback.extract_tb(exc.__traceback__))
            connection.send(("defect", (type(exc).__name__, frames)))
    finally:
        connection.close()


def _bounded(target, args, deadline: float):
    """Run one job in a disposable process: its message, or ('deadline'|'stopped', None)."""
    context = multiprocessing.get_context("spawn")
    incoming, outgoing = context.Pipe(duplex=False)
    process = context.Process(target=target, args=(*args, outgoing), daemon=True)
    try:
        process.start()
        outgoing.close()
        if not incoming.poll(deadline):
            return "deadline", None
        try:
            return incoming.recv()
        except EOFError:
            return "stopped", None
    finally:
        incoming.close()
        outgoing.close()
        if process.is_alive():
            process.terminate()
        if process.pid is not None:
            process.join(timeout=1.0)
            if process.is_alive():
                process.kill()
                process.join(timeout=1.0)


class LocalDocumentText:
    """The upload-owner-facing reader. It accepts immutable admitted bytes only."""

    def extract(self, document: AdmittedDocument, *,
                bounds: ExtractionBounds | None = None) -> ExtractionResult:
        bounds = bounds or ExtractionBounds()
        self._admit(document, bounds)
        if document.format is DocumentFormat.IMAGE:
            raise ExtractionRefused("an image has no text layer to read")
        kind, payload = _bounded(_worker, (document, bounds), bounds.deadline_seconds)
        if kind == "deadline":
            return _result(document, failure="deadline_bound",
                reason="the local reader reached its deadline; no complete reading is claimed")
        if kind == "stopped":
            return _result(document, failure="worker_unavailable",
                reason="the bounded reader stopped before returning its result")
        if kind == "defect":
            error_kind, frames = payload
            _log.error("local document reader defect: %s; safe stack %s", error_kind, frames)
            raise DocumentParserDefect(f"the document reader raised {error_kind}")
        if kind != "result" or not isinstance(payload, ExtractionResult):
            raise DocumentParserDefect(
                "the document reader returned a malformed internal result")
        return _checked_worker_result(document, payload)

    def page_images(self, document: AdmittedDocument, numbers, *,
                    bounds: ExtractionBounds | None = None) -> tuple[dict[int, bytes], dict[int, str]]:
        """The listed pages of a PDF, or an image's one page, drawn as JPEGs.

        Returns the drawn pages and, for each page not drawn, why. When the whole
        drawing fails, every page carries that reason; nothing is claimed drawn."""
        bounds = bounds or ExtractionBounds()
        self._admit(document, bounds)
        numbers = tuple(numbers)
        if (document.format not in (DocumentFormat.PDF, DocumentFormat.IMAGE) or not numbers
                or len(numbers) > bounds.max_units or len(set(numbers)) != len(numbers)
                or any(type(n) is not int or n < 1 for n in numbers)
                or (document.format is DocumentFormat.IMAGE and numbers != (1,))):
            raise ExtractionRefused("only listed pages of a PDF, or an image's one page, are drawn")
        kind, payload = _bounded(_page_worker, (document, numbers, bounds),
                                 bounds.deadline_seconds + SECONDS_PER_PAGE * len(numbers))
        if kind == "defect":
            error_kind, frames = payload
            _log.error("local page drawing defect: %s; safe stack %s", error_kind, frames)
            raise DocumentParserDefect(f"the page drawing raised {error_kind}")
        if kind == "pages":
            images, unread = payload
            if (not isinstance(images, dict) or not isinstance(unread, dict)
                    or set(images) | set(unread) != set(numbers) or set(images) & set(unread)
                    or any(not isinstance(v, bytes) or not v.startswith(b"\xff\xd8\xff")
                           for v in images.values())
                    or any(not isinstance(v, str) or not v for v in unread.values())):
                raise DocumentParserDefect("the page drawing returned a malformed result")
            return images, unread
        reasons = {"deadline": "drawing the pages reached its deadline",
                   "stopped": "the bounded page drawing stopped before returning"}
        reason = payload if kind == "failed" and isinstance(payload, str) else reasons.get(kind)
        if reason is None:
            raise DocumentParserDefect("the page drawing returned a malformed result")
        return {}, {number: reason for number in numbers}

    @staticmethod
    def _admit(document: AdmittedDocument, bounds: ExtractionBounds) -> None:
        allowed, reason = document.admission.may_reach_reasoning()
        if not allowed or document.admission.kind is not MediaKind.DOCUMENT:
            raise ExtractionRefused(reason if not allowed else "the admission is not a document")
        if not document.admission.media_id.strip():
            raise ExtractionRefused("the admitted original has no identity")
        if not isinstance(document.data, bytes) or not 0 < len(document.data) <= bounds.max_bytes:
            raise ExtractionRefused("original bytes are absent or exceed their declared bound")
        if (not isinstance(document.format, DocumentFormat)
                or document.format is DocumentFormat.UNKNOWN):
            raise ExtractionRefused("the document format is not supported")
        if not re.fullmatch(r"[a-f0-9]{64}", document.source_sha256 or ""):
            raise ExtractionRefused("the original has no valid SHA-256 identity")
        if hashlib.sha256(document.data).hexdigest() != document.source_sha256:
            raise ExtractionRefused("the supplied bytes do not match the admitted original digest")
        refused = refuse_request(Route(
            PROCESSOR, (OPERATION,), configuration_known=True, off_premises=False))
        if refused:
            raise ExtractionRefused(refused[0])


def _checked_worker_result(document, payload):
    """Revalidate child metadata; never repair an invalid result into success."""
    try:
        result = replace(payload, units=tuple(replace(unit) for unit in payload.units))
    except (TypeError, ValueError) as exc:
        raise DocumentParserDefect(
            "the bounded reader returned invalid extraction metadata") from exc
    expected = (document.source_sha256, document.admission.media_id,
                document.format, len(document.data))
    observed = (result.source_sha256, result.original_id, result.format, result.byte_length)
    if observed != expected:
        raise DocumentParserDefect("the extraction belongs to different original bytes")
    return result
