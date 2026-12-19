"""Check actual local file components and rendered text, not a generator's statement."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import unicodedata
import zipfile
from contextlib import closing
from xml.etree import ElementTree

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
import pypdfium2 as pdf

from nm.checks.folder import H76_FOLDER
from nm.checks.reply import _SECRET_REQUEST, _MARKS, _WITHHELD, _SET_APART, _blank, _in_marks
from nm.shared.failures import Failure
from nm.shared.rendering import visible_text
from nm.shared.outward import clear_projection

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_FORBIDDEN = {"hyperlink","fldSimple","fldChar","instrText","ins","del","vanish","object","drawing","commentRangeStart","commentRangeEnd","commentReference"}
_EXTERNAL = re.compile(r"(?:https?://|www\.)", re.I)
# The pinned Writer UTC renderer may include a trailing apostrophe after Z.
_CREATION_DATE = re.compile(r"D:[0-9]{14}(?:Z'?|[+-][0-9]{2}'[0-9]{2}')")


def _normal(text):
    # Compare layout whitespace only. Preserve pronunciation, negation, figures,
    # logical text and punctuation. Rendering direction markers aren't words.
    text = unicodedata.normalize("NFC",text)
    text = "".join(char for char in text if char not in "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
    return " ".join(text.split())


def _word(data, expected, styles=()):
    baseline = io.BytesIO()
    approved = Document()
    for field in ("author","last_modified_by","title","subject","category","comments","keywords","identifier","language","version","content_status"):
        setattr(approved.core_properties,field,"")
    approved.save(baseline)
    changed = {"word/document.xml","word/styles.xml"}
    with zipfile.ZipFile(io.BytesIO(data)) as package, zipfile.ZipFile(baseline) as blank:
        if set(package.namelist()) != set(blank.namelist()) or len(package.namelist()) != len(blank.namelist()):
            raise ValueError("unexpected content part")
        for name in package.namelist():
            if name not in changed and package.read(name) != blank.read(name):
                raise ValueError("unexpected hidden content")
            if name.endswith(".rels"):
                for link in ElementTree.fromstring(package.read(name)):
                    if link.attrib.get("TargetMode") == "External":
                        raise ValueError("external relationship")
        tree = ElementTree.fromstring(package.read("word/document.xml"))
        body = tree.find(_W+"body")
        if body is None or any(child.tag not in (_W+"p",_W+"sectPr") for child in body):
            raise ValueError("unexpected visible structure")
        allowed = {"p","pPr","pStyle","r","rPr","t","b","bidi","rtl","br","tab"}
        for paragraph in body.findall(_W+"p"):
            if any(node.tag.removeprefix(_W) not in allowed or node.tag.removeprefix(_W) in _FORBIDDEN for node in paragraph.iter()):
                raise ValueError("hidden or active content")
        original = ElementTree.fromstring(blank.read("word/document.xml")).find(_W+"body").find(_W+"sectPr")
        if ElementTree.tostring(body.find(_W+"sectPr")) != ElementTree.tostring(original):
            raise ValueError("unexpected section")
        style_trees = [ElementTree.fromstring(one.read("word/styles.xml")) for one in (package,blank)]
        for root in style_trees:
            normal = next(one for one in root if one.attrib.get(_W+"styleId") == "Normal")
            for group in list(normal):
                if group.tag in (_W+"pPr",_W+"rPr"):
                    for item in list(group):
                        if item.tag == _W+"rFonts":
                            if any(name not in (_W+"ascii",_W+"hAnsi") or value not in ("Arial","Times New Roman") for name,value in item.attrib.items()):
                                raise ValueError("unexpected font")
                            group.remove(item)
                        elif item.tag == _W+"sz":
                            if item.attrib.get(_W+"val") not in {str(2*n) for n in range(10,17)}:
                                raise ValueError("unexpected font size")
                            group.remove(item)
                        elif item.tag == _W+"jc":
                            if item.attrib.get(_W+"val") not in ("left","both"):
                                raise ValueError("unexpected alignment")
                            group.remove(item)
                    if not len(group):
                        normal.remove(group)
        if ElementTree.tostring(style_trees[0]) != ElementTree.tostring(style_trees[1]):
            raise ValueError("unexpected style")
    document = Document(io.BytesIO(data))
    if any(getattr(document.core_properties, field) for field in ("author","last_modified_by","title","subject","category","comments","keywords","identifier","language","version","content_status")):
        raise ValueError("metadata")
    if "\n".join(paragraph.text for paragraph in document.paragraphs) != expected:
        raise ValueError("different visible words")
    applied = {}
    for item in styles:
        applied.update(item["style"])
    normal = document.styles["Normal"]
    family = {"Serif":"Times New Roman","Sans serif":"Arial"}.get(applied.get("font"))
    alignment = {"Left":WD_ALIGN_PARAGRAPH.LEFT,"Justified":WD_ALIGN_PARAGRAPH.JUSTIFY}.get(applied.get("alignment"))
    size = normal.font.size.pt if normal.font.size else None
    if (normal.font.name,size,normal.paragraph_format.alignment) != (family,applied.get("size"),alignment):
        raise ValueError("different approved presentation")
    for para in document.paragraphs:
        if any(unicodedata.bidirectional(char) in ("R","AL") for char in para.text):
            if para._p.find(".//"+_W+"bidi") is None or para._p.find(".//"+_W+"rtl") is None:
                raise ValueError("direction not preserved")



def _duplicate_telugu_space(text, offset, visible):
    # The renderer can emit an explicit word-space after the first glyph of
    # a shaped Telugu run, while PDFium generates that same physical boundary
    # before the glyph. Keep one boundary only when both positions prove it.
    if (offset < 2 or len(visible)<2 or visible[-2]!=" " or not "\u0c00"<=visible[-1]<="\u0c7f"
            or pdf.raw.FPDFText_GetUnicode(text,offset-2)!=32
            or pdf.raw.FPDFText_IsGenerated(text,offset-2)!=1
            or pdf.raw.FPDFText_IsGenerated(text,offset)!=0):
        return False
    generated=text.get_charbox(offset-2)
    glyph=text.get_charbox(offset-1)
    explicit=text.get_charbox(offset)
    return (generated[0]==generated[2] and generated[1]==generated[3]
            and abs(generated[0]-explicit[2])<0.1 and explicit[0]<explicit[2]
            and explicit[1]<=generated[1]<=explicit[3] and explicit[2]<=glyph[0])

def _pdf(data, expected):
    if any(marker in data for marker in (b"/JavaScript", b"/Launch", b"/EmbeddedFile", b"/URI", b"/AcroForm")):
        raise ValueError("active content")
    pages = []
    with closing(pdf.PdfDocument(data)) as document:
        if not len(document):
            raise ValueError("no pages")
        metadata = document.get_metadata_dict()
        if (any(metadata.get(field) for field in ("Title", "Author", "Subject", "Keywords"))
                or metadata.get("Creator") != "Writer" or metadata.get("Producer") != "LibreOffice 26.8.3.1 (X86_64)"
                or not _CREATION_DATE.fullmatch(metadata.get("CreationDate") or "")
                or metadata.get("ModDate")
                or document.count_attachments()):
            raise ValueError("unexpected PDF metadata")
        # The pinned renderer writes one uncompressed XMP packet. Reject
        # custom properties even when the visible page and Info fields match.
        packets = re.findall(rb"<x:xmpmeta\b[^>]*>.*?</x:xmpmeta>", data, re.S)
        if len(packets) != 1 or data.count(b"/Metadata") != 2:
            raise ValueError("unexpected PDF metadata packet")
        if any(mark in packets[0] for mark in (b"<!--", b"<?", b"<!")):
            raise ValueError("unapproved metadata markup")
        namespaces = {value for _,value in ElementTree.iterparse(io.BytesIO(packets[0]),events=("start-ns",))}
        if namespaces != {("x","adobe:ns:meta/"),("rdf","http://www.w3.org/1999/02/22-rdf-syntax-ns#"),
                          ("pdf","http://ns.adobe.com/pdf/1.3/"),("xmp","http://ns.adobe.com/xap/1.0/")}:
            raise ValueError("unexpected PDF namespaces")
        meta = ElementTree.fromstring(packets[0])
        allowed = {
            "{http://ns.adobe.com/pdf/1.3/}Producer": metadata["Producer"],
            "{http://ns.adobe.com/pdf/1.3/}PDFVersion": "1.7",
            "{http://ns.adobe.com/xap/1.0/}CreatorTool": "Writer",
            "{http://ns.adobe.com/xap/1.0/}CreateDate": None,
            "{http://ns.adobe.com/xap/1.0/}ModifyDate": None,
            "{http://ns.adobe.com/xap/1.0/}MetadataDate": None,
        }
        containers = {"{adobe:ns:meta/}xmpmeta", "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}RDF",
                      "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}Description"}
        for node in meta.iter():
            if node.tail and node.tail.strip():
                raise ValueError("unexpected PDF metadata tail")
            if node.tag in containers:
                if node.text and node.text.strip() or any(key != "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}about" or value
                                                         for key,value in node.attrib.items()):
                    raise ValueError("unexpected PDF metadata properties")
                continue
            value = node.text or ""
            if (node.tag not in allowed or node.attrib or list(node) or
                    (value != allowed[node.tag] if allowed[node.tag] is not None else
                     not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:[+-]\d\d:\d\d|Z)",value))):
                raise ValueError("unexpected PDF metadata values")
        for index in range(len(document)):
            with closing(document[index]) as page:
                width,height = page.get_size()
                with closing(page.get_textpage()) as text, closing(page.render(scale=1.5, force_bitmap_format=pdf.raw.FPDFBitmap_Gray)) as bitmap:
                    if not bitmap.width or not bitmap.height or not text.count_chars():
                        raise ValueError("unrenderable page")
                    visible=[]
                    pixels=bytes(bitmap.buffer)
                    for offset in range(text.count_chars()):
                        char = chr(pdf.raw.FPDFText_GetUnicode(text,offset))
                        if char.isspace():
                            if char!=" " or not _duplicate_telugu_space(text,offset,visible):
                                visible.append(char)
                            continue
                        obj = pdf.raw.FPDFText_GetTextObject(text,offset)
                        if not obj or pdf.raw.FPDFTextObj_GetTextRenderMode(obj) != 0:
                            raise ValueError("nonvisible glyph")
                        channels = [pdf.raw.c_uint() for _ in range(4)]
                        if not pdf.raw.FPDFPageObj_GetFillColor(obj,*channels):
                            raise ValueError("unknown glyph appearance")
                        red,green,blue,alpha = (value.value for value in channels)
                        if alpha != 255 or max(red,green,blue) >= 230:
                            raise ValueError("hidden glyph")
                        left,bottom,right,top = text.get_charbox(offset)
                        if left < -1 or bottom < -1 or right > width+1 or top > height+1:
                            raise ValueError("clipped text")
                        x,y=int(left*1.5),bitmap.height-int(top*1.5+0.99)
                        end,base=int(right*1.5+0.99),bitmap.height-int(bottom*1.5)
                        if not (0<=x<end<=bitmap.width and 0<=y<base<=bitmap.height
                                and any(min(pixels[row*bitmap.stride+x:row*bitmap.stride+end])<230 for row in range(y,base))):
                            if not (unicodedata.category(char).startswith("M") or char in ("\u200c","\u200d")):
                                raise ValueError("glyph not rendered")
                        # PDFium can report the two logical letters of one
                        # shaped Urdu lam-alef glyph in visual order. Require
                        # the same actual text object and identical ink box.
                        # Distinct visible letters are never reordered.
                        if (char == "\u0644" and offset > 0 and visible[-1:] == ["\u0627"]
                                and pdf.raw.FPDFText_GetUnicode(text,offset-1) == 0x0627
                                and text.get_charbox(offset-1) == (left,bottom,right,top)
                                and pdf.raw.cast(pdf.raw.FPDFText_GetTextObject(text,offset-1),pdf.raw.c_void_p).value
                                    == pdf.raw.cast(obj,pdf.raw.c_void_p).value):
                            visible[-1] = char
                            visible.append("\u0627")
                        else:
                            visible.append(char)
                    pages.append("".join(visible))
    if _normal("\n".join(pages)) != _normal(expected):
        raise ValueError("different rendered words")


class RenditionCheck:
    def __init__(self):
        self.inspect_rendition = H76_FOLDER.provides("inspect_rendition",self._inspect)

    def _inspect(self, *, text,caution,format,data,review,style,protection=None):
        expected = (caution+"\n" if caution else "")+visible_text(text)
        try:
            ordinary = _SET_APART.sub(_blank, _WITHHELD.sub(_blank, text.translate(_MARKS)))
            for quote in _in_marks(ordinary):
                ordinary = ordinary[:quote.start] + _blank(ordinary[quote.start:quote.end]) + ordinary[quote.end:]
            if not review or _SECRET_REQUEST.search(ordinary) or _EXTERNAL.search(text) or not clear_projection(
                    json.loads(protection) if protection else [], expected, "draft.docx" if format == "word" else "reply.pdf"):
                raise ValueError("unsafe projection")
            raw = base64.b64decode(data,validate=True)
            if format == "word":
                _word(raw,expected,json.loads(style))
            else:
                _pdf(raw,expected)
        except (ValueError, TypeError, KeyError, OSError, zipfile.BadZipFile, ElementTree.ParseError, pdf.PdfiumError):
            raise Failure("export.failed" if format=="word" else "export.pdf_failed") from None
        evidence = ["H76 readback 1",format,review,hashlib.sha256(raw).hexdigest(),expected,style]
        if protection:
            evidence.append(protection)
        evidence = json.dumps(evidence,ensure_ascii=False,separators=(",",":"))
        return {"inspection":hashlib.sha256(evidence.encode("utf-8")).hexdigest()}
