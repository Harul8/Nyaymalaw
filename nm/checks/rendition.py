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

import pypdfium2 as pdf

from nm.checks.folder import H76_FOLDER
from nm.checks.reply import _SECRET_REQUEST, _MARKS, _WITHHELD, _SET_APART, _blank, _in_marks, _without
from nm.checks.template_file import read_on_template
from nm.checks.word_file import PAGE, PAGES, read_word
from nm.shared.failures import Failure
from nm.shared.hidden import without_hidden
from nm.shared.rendering import nothing_lost, visible_text
from nm.shared.outward import clear_projection

_EXTERNAL = re.compile(r"(?:https?://|www\.)", re.I)
# The pinned Writer UTC renderer may include a trailing apostrophe after Z.
_CREATION_DATE = re.compile(r"D:[0-9]{14}(?:Z'?|[+-][0-9]{2}'[0-9]{2}')")


def _normal(text):
    # Compare layout whitespace only. Preserve pronunciation, negation, figures,
    # logical text and punctuation. Rendering direction markers aren't words.
    text = unicodedata.normalize("NFC",text)
    text = "".join(char for char in text if char not in "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
    # The converter writes the hyphen that no line may end after as the hyphen it looks like.
    return " ".join(text.replace("\u2011","-").split())


#: What a page's letters say of the end of a line. It stands apart from them, so that no letter of a draft can be taken for one.
_LINE_ENDS = ""
#: A bracket faces the other way in a line that runs from right to left.
_FACING = str.maketrans(")]}","([{")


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

def _spelt(tokens):
    """What some words are written with, whatever their order: each group of letters and of figures, and each mark."""
    return sorted(re.findall(r"[^\W\d_]+|\d+|[^\w\s]|_"," ".join(tokens).translate(_FACING)))


def _one(words, at, expected):
    """How many of a page's words, from this one on, are this one word of the draft, or 0. A line can end inside a word: after a hyphen, a
    dash or a bracket, or anywhere in one that is too long for it. Whether a space stood there no page shows, and so the draft says it."""
    said, taken = "", 0
    while at + taken < len(words):
        word, ends = words[at+taken]
        said, taken = said+word, taken+1
        if said == expected:
            return taken
        if not ends or not expected.startswith(said):
            break
    return 0


def _same(words, line):
    """How many of a page's words this line takes up, from the first, or None where they are not its words."""
    expected, at = line.split(), 0
    for one in expected:
        taken = _one(words,at,one)
        if not taken:
            break
        at += taken
    else:
        return at
    # A PDF gives the parts of a line that runs both ways in the order of the page and not of the sentence, and a sign that the font of the
    # words does not have, such as a tick, after the rest of its line. Such a line has to have the same words and signs, whatever their
    # order there. The Word file it was made from had them in their exact order.
    if not any(unicodedata.bidirectional(char) in ("R","AL") or unicodedata.category(char) in ("So","Sm") for char in line):
        return None
    length, taken, count = len("".join(expected)), 0, 0
    while count < length and taken < len(words):
        count += len(words[taken][0])
        taken += 1
    return taken if count == length and _spelt(word for word,_ in words[:taken]) == _spelt(expected) else None


def _said(expected, words):
    """How many of these words exactly the expected ones take up, line by line, or None where they differ."""
    at = 0
    for line in expected.split("\n"):
        taken = _same(words[at:],_normal(line))
        if taken is None:
            return None
        at += taken
    return at


def _without_edge(page, edge, below):
    """A page without its header or its footer. It is known by its words and by its place, above or below everything else, and not by when
    the converter wrote it. It has to be there exactly."""
    if not _normal(edge):
        return page
    words = [word for word,_,_ in page]
    for start in range(len(page)):
        taken = _said(edge,words[start:])
        if not taken:
            continue
        found, rest = page[start:start+taken], page[:start]+page[start+taken:]
        if not rest or (max(top for _,_,top in found) <= min(bottom for _,bottom,_ in rest)+1 if below
                        else min(bottom for _,bottom,_ in found) >= max(top for _,_,top in rest)-1):
            return rest
    raise ValueError("different words around the page")


def _placed(chars):
    """Each word of a page, and whether its line ends right after it, with where it stands: its lowest and its highest point."""
    words, current = [], []
    for char,bottom,top in [*chars,(_LINE_ENDS,0,0)]:
        if char != _LINE_ENDS and not char.isspace():
            current.append((char,bottom,top))
        elif current:
            word = _normal("".join(one for one,_,_ in current))
            if word:
                words.append(((word,char == _LINE_ENDS),min(low for _,low,_ in current),max(high for _,_,high in current)))
            current = []
    return words


def _pdf(data, expected, around=None):
    around = json.loads(around) if around else {"footer": PAGE}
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
                    visible, places = [], []
                    pixels=bytes(bitmap.buffer)
                    for offset in range(text.count_chars()):
                        char = chr(pdf.raw.FPDFText_GetUnicode(text,offset))
                        if char.isspace():
                            if char!=" " or not _duplicate_telugu_space(text,offset,visible):
                                visible.append(_LINE_ENDS if char in "\r\n" else char)
                                places.append((0,0))
                            continue
                        # A hyphen that ends a line is reported as a mark of its own, and the end of the line after it is not.
                        hyphen = char == "\x02" and pdf.raw.FPDFText_IsHyphen(text,offset) == 1
                        if hyphen:
                            char = "-"
                        obj = pdf.raw.FPDFText_GetTextObject(text,offset)
                        if not obj or pdf.raw.FPDFTextObj_GetTextRenderMode(obj) != 0:
                            raise ValueError("nonvisible glyph")
                        channels = [pdf.raw.c_uint() for _ in range(4)]
                        if not pdf.raw.FPDFPageObj_GetFillColor(obj,*channels):
                            raise ValueError("unknown glyph appearance")
                        red,green,blue,alpha = (value.value for value in channels)
                        if alpha != 255 or 0.299*red+0.587*green+0.114*blue >= 200:
                            raise ValueError("hidden glyph")
                        left,bottom,right,top = text.get_charbox(offset)
                        if left < -1 or bottom < -1 or right > width+1 or top > height+1:
                            raise ValueError("clipped text")
                        x,y=int(left*1.5),bitmap.height-int(top*1.5+0.99)
                        end,base=int(right*1.5+0.99),bitmap.height-int(bottom*1.5)
                        ink=[pixels[row*bitmap.stride+x:row*bitmap.stride+end] for row in range(y,base)] if (
                            0<=x<end<=bitmap.width and 0<=y<base<=bitmap.height) else []
                        # On the yellow of a blank the ground itself is not white, so the letter has to be darker than that.
                        if not ink or min(map(min,ink)) >= (230 if max(map(max,ink))>=230 else 200):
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
                        places.append((bottom,top))
                        if hyphen:
                            visible.append(_LINE_ENDS)
                            places.append((0,0))
                    pages.append(_placed([(char,*place) for char,place in zip(visible,places,strict=True)]))
    words = []
    for number,page in enumerate(pages,1):
        edges = around.get("first",around) if number == 1 else around
        for name,below in (("footer",True),("header",False)):
            edge = edges.get(name,"").replace(PAGE,str(number)).replace(PAGES,str(len(pages)))
            page = _without_edge(page,edge,below)
        words += [word for word,_,_ in page]
    if _said(expected,words) != len(words):
        raise ValueError("different rendered words")


def _edges(around):
    """Each header and footer of the file, in words."""
    return [one for edges in (around,around.get("first",{})) for name,one in edges.items() if name != "first"]


class RenditionCheck:
    def __init__(self):
        self.inspect_rendition = H76_FOLDER.provides("inspect_rendition",self._inspect)

    def _inspect(self, *, text,caution,format,data,review,style,protection=None,around=None,template=None):
        text = without_hidden(text)
        expected = (caution+"\n" if caution else "")+visible_text(text)
        try:
            ordinary = _SET_APART.sub(_blank, _WITHHELD.sub(_blank, text.translate(_MARKS)))
            ordinary = _without(ordinary, _in_marks(ordinary)[0])
            if not review or not nothing_lost(text) or _SECRET_REQUEST.search(ordinary) or _EXTERNAL.search(text) or not clear_projection(
                    json.loads(protection) if protection else [], expected, "draft.docx" if format == "word" else "reply.pdf"):
                raise ValueError("unsafe projection")
            raw = base64.b64decode(data,validate=True)
            if format == "word":
                around = (read_on_template(raw,expected,text,base64.b64decode(template,validate=True)) if template
                          else read_word(raw,expected,text,json.loads(style)))
            else:
                _pdf(raw,expected,around)
            if protection and around and not clear_projection(json.loads(protection),expected,*_edges(json.loads(around))):
                raise ValueError("unsafe projection")
        except (ValueError, TypeError, KeyError, OSError, zipfile.BadZipFile, ElementTree.ParseError, pdf.PdfiumError):
            raise Failure("export.failed" if format=="word" else "export.pdf_failed") from None
        evidence = ["H76 readback 2",format,review,hashlib.sha256(raw).hexdigest(),expected,style]
        if protection:
            evidence.append(protection)
        if template:
            evidence.append(hashlib.sha256(template.encode("ascii")).hexdigest())
        evidence = json.dumps(evidence,ensure_ascii=False,separators=(",",":"))
        return {"inspection":hashlib.sha256(evidence.encode("utf-8")).hexdigest(),**({"around":around} if around else {})}
