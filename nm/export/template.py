"""What a draft takes from the advocate's own template (docs/03_design/part-04-export.md, section 3.4).

A template is often last year's petition. So nothing is taken out of a copy of it: the few things that may travel are written anew, and
whatever is not known here stays behind.
"""
from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field

from docx import Document
from docx.oxml import OxmlElement, parse_xml
from lxml import etree

from nm.shared.word_look import PAGE_LOOK, PARAGRAPH, PICTURE_AT, PICTURE_FROM, RUN, TABLE, W, allowed, hides

_LARGEST = 8 * 1024 * 1024
_RELATION = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_DRAWN = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
_ART = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_PICTURE = "{http://schemas.openxmlformats.org/drawingml/2006/picture}"
_OTHERWISE = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
#: What only holds other things, and is opened: a change that was accepted by keeping it, a link, a form field.
_AROUND = {W + name for name in ("ins", "moveTo", "hyperlink", "smartTag", "sdt", "sdtContent", "customXml")}
_COUNTS = {"PAGE": "PAGE", "NUMPAGES": "NUMPAGES", "SECTIONPAGES": "NUMPAGES"}


class NotUsable(Exception):
    """This template cannot give its look."""


@dataclass
class Picture:
    data: bytes
    drawing: etree._Element


@dataclass
class ParagraphLook:
    words: str
    style: str | None
    form: list
    run: list
    title: bool
    numbered: bool


@dataclass
class Look:
    """Everything that travels, made new. Pictures are named by their place in `pictures` until they have a part of their own."""
    page: list = field(default_factory=list)
    around: dict[tuple[str, str], list] = field(default_factory=dict)
    defaults: list = field(default_factory=list)
    styles: list = field(default_factory=list)
    logo: list = field(default_factory=list)
    paragraphs: list[ParagraphLook] = field(default_factory=list)
    pictures: list[Picture] = field(default_factory=list)
    #: Whether a picture or a shape stayed behind that a reader of the template sees.
    left_out: bool = False


def same_words(text: str) -> str:
    return "".join(char for char in text.casefold() if char.isalnum())


def _value(node, name: str = "val") -> str | None:
    return None if node is None else node.get(W + name)


def _name(node) -> str:
    return node.tag.removeprefix(W) if isinstance(node.tag, str) else ""


def _parsed(raw: bytes):
    if re.search(rb"<!(?:DOCTYPE|ENTITY)", raw, re.I):
        raise NotUsable("document declaration")
    return etree.fromstring(raw, etree.XMLParser(resolve_entities=False, no_network=True, remove_comments=True, remove_pis=True))


# ----------------------------------------------------------------------------------------------------------------------- pictures ---

_KEPT_CHUNKS = {b"IHDR", b"PLTE", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"pHYs", b"IDAT", b"IEND"}


def plain_picture(data: bytes) -> bytes | None:
    """The picture alone, without what a camera or a program wrote into its file, or None if it is neither a PNG nor a JPEG."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        kept, at = [data[:8]], 8
        while at + 12 <= len(data):
            ends = at + 12 + int.from_bytes(data[at:at + 4], "big")
            if data[at + 4:at + 8] in _KEPT_CHUNKS:
                kept.append(data[at:ends])
            if data[at + 4:at + 8] == b"IEND":
                return b"".join(kept) if ends <= len(data) else None
            at = ends
        return None
    if not data.startswith(b"\xff\xd8\xff"):
        return None
    kept, at = [b"\xff\xd8"], 2
    while at + 4 <= len(data) and data[at] == 0xFF:
        mark, ends = data[at + 1], at + 2 + int.from_bytes(data[at + 2:at + 4], "big")
        # What is not the picture: every note of a program but the two that say how its colours are written, and comments.
        if not (0xE1 <= mark <= 0xEF and mark != 0xEE or mark == 0xFE):
            kept.append(data[at:ends])
        if mark == 0xDA:
            last = data.rfind(b"\xff\xd9")
            return b"".join(kept) + data[ends:last + 2] if last > ends else None
        at = ends
    return None


_FRAME = """<w:drawing xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
 xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
 xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">{opens}<wp:extent cx="{cx}" cy="{cy}"/>{wraps}<wp:docPr id="{id}"
 name="Picture {id}"/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr
 id="{id}" name="Picture {id}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="{place}"/>{crop}<a:stretch><a:fillRect/></a:stretch>
 </pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
 </pic:spPr></pic:pic></a:graphicData></a:graphic>{closes}</w:drawing>"""


def _whole(value: str | None, least: int, most: int) -> int:
    if not re.fullmatch(r"-?[0-9]{1,9}", value or "") or not least <= int(value) <= most:
        raise NotUsable("a measure out of range")
    return int(value)


def _drawing(source, identity: int, place: int):
    """The same picture in the same place, its description and its old name left behind."""
    holder = next(one for one in source if one.tag in (_DRAWN + "inline", _DRAWN + "anchor"))
    extent = holder.find(_DRAWN + "extent")
    given = {"cx": _whole(extent.get("cx"), 1, 20_000_000), "cy": _whole(extent.get("cy"), 1, 20_000_000), "id": identity, "place": place}
    crop = holder.find(f".//{_PICTURE}blipFill/{_ART}srcRect")
    given["crop"] = "" if crop is None else "<a:srcRect {}/>".format(
        " ".join(f'{side}="{_whole(crop.get(side), -100_000, 100_000)}"' for side in "ltrb" if crop.get(side)))
    if holder.tag == _DRAWN + "inline":
        return parse_xml(_FRAME.format(opens='<wp:inline distT="0" distB="0" distL="0" distR="0">', wraps="", closes="</wp:inline>", **given))
    where = ""
    for way in ("positionH", "positionV"):
        from_what, spot = holder.find(_DRAWN + way), None
        origin = from_what.get("relativeFrom", "")
        offset, aligned = from_what.find(_DRAWN + "posOffset"), from_what.find(_DRAWN + "align")
        if not re.fullmatch(PICTURE_FROM, origin):
            raise NotUsable("a place that is not known")
        if aligned is not None and re.fullmatch(PICTURE_AT, aligned.text or ""):
            spot = f"<wp:align>{aligned.text}</wp:align>"
        else:
            spot = f"<wp:posOffset>{_whole(offset.text, -20_000_000, 40_000_000)}</wp:posOffset>"
        where += f'<wp:{way} relativeFrom="{origin}">{spot}</wp:{way}>'
    wraps = "<wp:wrapTopAndBottom/>" if holder.find(_DRAWN + "wrapTopAndBottom") is not None else (
        '<wp:wrapSquare wrapText="bothSides"/>' if any(holder.find(_DRAWN + one) is not None for one in ("wrapSquare", "wrapTight", "wrapThrough"))
        else "<wp:wrapNone/>")
    behind = "1" if holder.get("behindDoc") in ("1", "true") else "0"
    opens = (f'<wp:anchor distT="0" distB="0" distL="114300" distR="114300" simplePos="0" relativeHeight="{identity}" behindDoc="{behind}" '
             f'locked="0" layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/>{where}')
    return parse_xml(_FRAME.format(opens=opens, wraps=wraps, closes="</wp:anchor>", **given))


# ------------------------------------------------------------------------------------------------------------------ the template read ---

class _Template:
    def __init__(self, data: bytes):
        self.look = Look()
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as package:
                if sum(one.file_size for one in package.infolist()) > _LARGEST or len(set(package.namelist())) != len(package.namelist()):
                    raise NotUsable("too large, or a part named twice")
                self._parts = {name: package.read(name) for name in package.namelist()}
        except (zipfile.BadZipFile, RuntimeError, OSError) as error:
            raise NotUsable("no Word file") from error
        self._links = self._linked("word/document.xml")
        self._read_fonts()
        self._read_styles()
        body = _parsed(self._parts["word/document.xml"]).find(W + "body")
        self._read_page(body)
        self._read_body(body)

    def _linked(self, part: str) -> dict[str, str]:
        """The other parts of the file that this one uses. What stands outside the file is not among them."""
        folder, _, name = part.rpartition("/")
        raw = self._parts.get(f"{folder}/_rels/{name}.rels")
        if raw is None:
            return {}
        found = {}
        for one in _parsed(raw):
            target = one.get("Target", "")
            if one.get("TargetMode") != "External" and ".." not in target:
                found[one.get("Id")] = target.removeprefix("/") if target.startswith("/") else f"{folder}/{target}"
        return found

    def _beside(self, name: str):
        """A part of the document that there is one of, such as its styles."""
        raw = self._parts.get(name)
        return None if raw is None else _parsed(raw)

    # ---- the look of words and paragraphs

    def _read_fonts(self) -> None:
        theme = self._beside("word/theme/theme1.xml")
        self._theme = {}
        for weight in ("major", "minor"):
            for slot, script in (("HAnsi", "latin"), ("Ascii", "latin"), ("EastAsia", "ea"), ("Bidi", "cs")):
                one = None if theme is None else theme.find(f".//{_ART}{weight}Font/{_ART}{script}")
                self._theme[weight + slot] = (one.get("typeface") if one is not None else "") or "Times New Roman"

    def kept(self, group, among: dict) -> list:
        """What may travel of how something looks."""
        made = []
        for one in [] if group is None else group:
            name = _name(one)
            if name not in among or hides(name, _value(one)):
                continue
            new = OxmlElement("w:" + name)
            if name == "rFonts":
                for slot in ("ascii", "hAnsi", "eastAsia", "cs"):
                    themed = one.get(W + slot + "Theme") or (one.get(W + "cstheme") if slot == "cs" else None)
                    family = self._theme.get(themed) if themed else one.get(W + slot)
                    if family and allowed(name, slot, family, among):
                        new.set(W + slot, family)
                if len(new.attrib):
                    made.append(new)
                continue
            for key, value in one.attrib.items():
                if allowed(name, key.removeprefix(W), value, among):
                    new.set(key, value)
            inside = self.kept(one, among)
            new.extend(inside)
            if inside or len(new.attrib) or among[name] and "val" in among[name] and not one.attrib:
                made.append(new)
        return made

    def _read_styles(self) -> None:
        root = self._beside("word/styles.xml")
        self._styles, self.names = {}, {}
        if root is None:
            return
        fresh = Document().styles.element
        known = {_value(one.find(W + "name")).casefold(): _value(one, "styleId") for one in fresh.findall(W + "style")}
        words_own = {_value(one, "name").casefold() for one in fresh.iter(W + "lsdException")} | known.keys()
        for one in root.findall(W + "style"):
            self._styles[_value(one, "styleId")] = one
        self._hidden = {identity for identity in self._styles if any(hides(_name(node), _value(node))
                                                                     for one in self._chain(identity) for node in one.iter())}
        made = {}
        for identity, one in self._styles.items():
            called = _value(one.find(W + "name")) or ""
            if _value(one, "type") not in ("paragraph", "character") or identity in self._hidden:
                continue
            if called.casefold() in words_own:
                self.names[identity] = known.get(called.casefold()) or "Own" + re.sub(r"[^A-Za-z0-9]", "", called.title())
                made[identity] = called
            else:
                number = sum(name.startswith("Template") for name in self.names.values()) + 1
                self.names[identity], made[identity] = f"Template{number}", f"Template style {number}"
        defaults = root.find(W + "docDefaults")
        for group, holder, among in (("rPr", "rPrDefault", RUN), ("pPr", "pPrDefault", PARAGRAPH)):
            outer, inner = OxmlElement("w:" + holder), OxmlElement("w:" + group)
            inner.extend(self.kept(None if defaults is None else defaults.find(f"{W}{holder}/{W}{group}"), among))
            outer.append(inner)
            self.look.defaults.append(outer)
        for identity, called in made.items():
            self.look.styles.append(self._style(self._styles[identity], identity, called))

    def _style(self, source, identity: str, called: str):
        new = OxmlElement("w:style")
        new.set(W + "type", _value(source, "type"))
        if _value(source, "default") in ("1", "true"):
            new.set(W + "default", "1")
        if called.startswith("Template style"):
            new.set(W + "customStyle", "1")
        new.set(W + "styleId", self.names[identity])
        self._say(new, "name", called)
        for link in ("basedOn", "next", "link"):
            if self.names.get(_value(source.find(W + link))):
                self._say(new, link, self.names[_value(source.find(W + link))])
        new.append(OxmlElement("w:qFormat"))
        for group, among in (("pPr", PARAGRAPH), ("rPr", RUN)):
            if kept := self.kept(source.find(W + group), among):
                held = OxmlElement("w:" + group)
                held.extend(kept)
                new.append(held)
        return new

    @staticmethod
    def _say(holder, name: str, value: str) -> None:
        one = OxmlElement("w:" + name)
        one.set(W + "val", value)
        holder.append(one)

    def _chain(self, identity: str | None) -> list:
        """A style and those it is based on, itself first."""
        found = []
        while identity in self._styles and self._styles[identity] not in found:
            found.append(self._styles[identity])
            identity = _value(found[-1].find(W + "basedOn"))
        return found

    def _says(self, group, name: str, style: str | None, holder: str) -> str | None:
        """What a paragraph or a run is, by itself or by its style: whether it is bold, or how it is aligned."""
        for one in [group, *(style.find(W + holder) for style in self._chain(style))]:
            found = None if one is None else one.find(W + name)
            if found is not None:
                return _value(found) or "1"
        return None

    def _is_hidden(self, look) -> bool:
        if look is None:
            return False
        return _value(look.find(W + "rStyle")) in self._hidden or any(hides(_name(one), _value(one)) for one in look)

    # ---- the page, with its header and footer

    def _read_page(self, body) -> None:
        section = next(body.iter(W + "sectPr"), None)
        if section is None:
            raise NotUsable("no page")
        self.look.page = self.kept(section, PAGE_LOOK)
        said = {_name(one): one for one in self.look.page}
        size, room = said.get("pgSz"), said.get("pgMar")
        if size is None or room is None:
            raise NotUsable("no page")
        across, down = _whole(_value(size, "w"), 5000, 32000), _whole(_value(size, "h"), 5000, 32000)
        for side in ("left", "right", "top", "bottom", "header", "footer"):
            _whole(_value(room, side), 0 if side in ("left", "right", "header", "footer") else -15000, 15000)
        if across - int(_value(room, "left")) - int(_value(room, "right")) < 3000 or down - abs(int(_value(room, "top"))) - abs(int(_value(room, "bottom"))) < 3000:
            raise NotUsable("no room on the page")
        first = "titlePg" in said and _value(said["titlePg"]) not in ("0", "false", "off")
        for where in ("header", "footer"):
            for one in section.findall(f"{W}{where}Reference"):
                kind = _value(one, "type")
                part = self._links.get(one.get(_RELATION + "id"))
                if kind == "default" or kind == "first" and first:
                    if part not in self._parts:
                        raise NotUsable("a header that is not there")
                    self.look.around[where, kind] = self._blocks(_parsed(self._parts[part]), self._linked(part))

    def _blocks(self, holder, links: dict[str, str]) -> list:
        made = []
        for one in holder:
            name = _name(one)
            if name == "p":
                made += self._paragraph(one, links)
            elif name == "tbl":
                made.append(self._table(one, links))
            elif one.tag in _AROUND:
                made += self._blocks(one, links)
        return made

    def _table(self, source, links: dict[str, str]):
        def group(name: str, held) -> object:
            made = OxmlElement("w:" + name)
            made.extend(self.kept(held, TABLE))
            return made
        table = OxmlElement("w:tbl")
        table.append(group("tblPr", source.find(W + "tblPr")))
        table.append(group("tblGrid", source.find(W + "tblGrid")))
        for row in source.iter(W + "tr"):
            if next(row.iterancestors(W + "tbl")) is not source or self._gone(row):
                continue
            made = OxmlElement("w:tr")
            made.append(group("trPr", row.find(W + "trPr")))
            for cell in row.iter(W + "tc"):
                if next(cell.iterancestors(W + "tr")) is row:
                    new = OxmlElement("w:tc")
                    new.append(group("tcPr", cell.find(W + "tcPr")))
                    inside = self._blocks(cell, links)
                    new.extend(inside if inside and _name(inside[-1]) == "p" else [*inside, OxmlElement("w:p")])
                    made.append(new)
            table.append(made)
        return table

    @staticmethod
    def _gone(row) -> bool:
        return row.find(f"{W}trPr/{W}del") is not None

    def _paragraph(self, source, links: dict[str, str]) -> list:
        """One paragraph of a header or a footer, and after it those of the text boxes that hang on it."""
        form = source.find(W + "pPr")
        style = _value(None if form is None else form.find(W + "pStyle"))
        if style in getattr(self, "_hidden", ()):
            return []
        new = OxmlElement("w:p")
        held = OxmlElement("w:pPr")
        if style in self.names:
            self._say(held, "pStyle", self.names[style])
        held.extend(self.kept(form, PARAGRAPH))
        new.append(held)
        boxes: list = []
        _Runs(self, links, new, boxes).read(source)
        return [new, *boxes]

    def picture(self, source, links: dict[str, str]):
        """A picture of the template as a new one, or None where it is a shape, a chart or a picture that is kept somewhere else."""
        shown = source.find(f".//{_ART}graphicData/{_PICTURE}pic/{_PICTURE}blipFill/{_ART}blip")
        data = None if shown is None else self._parts.get(links.get(shown.get(_RELATION + "embed"), ""))
        plain = None if data is None else plain_picture(data)
        if plain is None:
            self.look.left_out = True
            return None
        place = len(self.look.pictures)
        drawing = _drawing(source, place + 1, place)
        self.look.pictures.append(Picture(plain, drawing))
        return drawing

    # ---- the body: its look alone

    def _read_body(self, body) -> None:
        opening = True
        for one in body:
            if opening:
                # A logo at the head of the body stays. After the first words it is no letterhead any more.
                pictures = [made for source in one.iter(W + "drawing") if not self._otherwise(source)
                            and source.find(f".//{_PICTURE}pic") is not None and (made := self.picture(source, self._links)) is not None]
                if pictures:
                    self.look.logo.append((self.kept(one.find(W + "pPr"), {"jc": PARAGRAPH["jc"], "ind": PARAGRAPH["ind"]}), pictures))
                opening = not self._words(one)
            if _name(one) == "p" and self._words(one).strip():
                self.look.paragraphs.append(self._looks(one))

    @staticmethod
    def _otherwise(node) -> bool:
        return next(node.iterancestors(_OTHERWISE + "Fallback", W + "del", W + "moveFrom"), None) is not None

    def _shown_runs(self, one) -> Iterator:
        for run in one.iter(W + "r"):
            if not self._otherwise(run) and next(run.iterancestors(W + "txbxContent"), None) is None and not self._is_hidden(run.find(W + "rPr")):
                yield run

    def _words(self, one) -> str:
        return "".join(node.text or "" for run in self._shown_runs(one) for node in run.findall(W + "t"))

    def _looks(self, one) -> ParagraphLook:
        words, form = self._words(one), one.find(W + "pPr")
        style = _value(None if form is None else form.find(W + "pStyle"))
        most = max(self._shown_runs(one), key=lambda run: sum(len(node.text or "") for node in run.findall(W + "t")))
        run = most.find(W + "rPr")
        level = self._says(form, "outlineLvl", style, "pPr")
        capitals = words.upper() == words and any(char.isupper() for char in words)
        bold = self._says(run, "b", style, "rPr") not in (None, "0", "false", "off")
        centred = self._says(form, "jc", style, "pPr") == "center"
        return ParagraphLook(words, self.names.get(style), self.kept(form, PARAGRAPH), self.kept(run, RUN),
                             title=len(words) <= 120 and (level not in (None, "9") or centred or bold or capitals),
                             numbered=self._says(form, "numPr", style, "pPr") is not None)


class _Runs:
    """The words of one paragraph, run by run. A field that counts pages stays one. Any other gives the words it showed last."""

    def __init__(self, template: _Template, links: dict[str, str], into, boxes: list):
        self._template, self._links, self._into, self._boxes = template, links, into, boxes
        self._fields: list[dict] = []

    def read(self, holder) -> None:
        for one in holder:
            name = _name(one)
            if name == "r":
                self._run(one)
            elif name == "fldSimple":
                if not self._count(one.get(W + "instr", ""), one.find(f"{W}r/{W}rPr")):
                    self.read(one)
            elif one.tag in _AROUND:
                self.read(one)

    def _count(self, instruction: str, look) -> bool:
        what = _COUNTS.get((instruction.split() or [""])[0].upper())
        if what is None:
            return False
        made = OxmlElement("w:fldSimple")
        made.set(W + "instr", what)
        made.append(self._made(look, self._text("1")))
        self._into.append(made)
        return True

    def _made(self, look, *inside):
        run, held = OxmlElement("w:r"), OxmlElement("w:rPr")
        style = _value(None if look is None else look.find(W + "rStyle"))
        if style in self._template.names:
            self._template._say(held, "rStyle", self._template.names[style])
        held.extend(self._template.kept(look, RUN))
        run.append(held)
        run.extend(inside)
        return run

    @staticmethod
    def _text(words: str):
        made = OxmlElement("w:t")
        made.text = words
        made.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        return made

    def _run(self, source) -> None:
        look = source.find(W + "rPr")
        for one in source:
            name = _name(one)
            if name == "fldChar":
                self._field(_value(one, "fldCharType"), look)
            elif name == "instrText" and self._fields:
                self._fields[-1]["says"] += one.text or ""
            elif any(field["counts"] or not field["shows"] for field in self._fields) or self._template._is_hidden(look):
                continue
            elif name == "t":
                self._into.append(self._made(look, self._text(one.text or "")))
            elif name in ("tab", "br", "cr") and _value(one, "type") in (None, "textWrapping"):
                self._into.append(self._made(look, OxmlElement("w:tab" if name == "tab" else "w:br")))
            elif name == "noBreakHyphen":
                self._into.append(self._made(look, self._text("-")))
            elif name == "sym":
                self._template.look.left_out = True
            elif name in ("drawing", "pict", "object") or one.tag == _OTHERWISE + "AlternateContent":
                self._shape(one)

    def _field(self, step: str | None, look) -> None:
        if step == "begin":
            self._fields.append({"says": "", "shows": False, "counts": False})
        elif self._fields and step == "separate":
            self._fields[-1]["shows"] = True
            self._fields[-1]["counts"] = self._count(self._fields[-1]["says"], look)
        elif self._fields and step == "end":
            ended = self._fields.pop()
            if not ended["shows"]:
                self._count(ended["says"], look)

    def _shape(self, source) -> None:
        if source.tag == _OTHERWISE + "AlternateContent":
            source = next((one for one in source if len(one)), source)  # the first way of showing it; the others say the same again
        drawn = next(source.iter(W + "drawing"), None)
        boxes = [box for box in source.iter(W + "txbxContent")]
        for box in boxes:
            self._boxes += self._template._blocks(box, self._links)
        if drawn is not None and not boxes and (made := self._template.picture(drawn, self._links)) is not None:
            self._into.append(self._made(None, made))
        elif drawn is None or boxes:
            self._template.look.left_out = True


def look_of(data: bytes) -> Look:
    """The look of this template, or `NotUsable`."""
    try:
        return _Template(data).look
    except (KeyError, ValueError, TypeError, AttributeError, StopIteration, etree.XMLSyntaxError) as error:
        raise NotUsable("not laid out as Word lays out a file") from error
