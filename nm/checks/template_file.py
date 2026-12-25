"""What a finished Word file holds that took its look from the advocate's own template (docs/03_design/part-04-export.md, sections 3.4 and 3.5).

A template can be last year's petition. So the file is read as any other, and besides that nothing may stand in it that could carry a word of
another matter unseen. The words of its header and footer have to be the template's own, and they are given back, for the advocate to be told.
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from xml.etree import ElementTree

from docx import Document
from lxml import etree

from nm.checks.word_file import (
    _DRAWN,
    _RELATION,
    _W,
    PAGE,
    PAGES,
    _Body,
    _check_words,
    _entries,
    _lists,
    _name,
    _parts,
    _tree,
    _value,
)
from nm.shared.word_look import OWN_STYLE, PAGE_LOOK, PARAGRAPH, PICTURE_AT, PICTURE_FROM, RUN, TABLE, allowed, hides

_EDGE = re.compile(r"word/(header|footer)[1-9]\.xml")
_IMAGE = re.compile(r"word/media/image[0-9]{1,2}\.(?:png|jpg|jpeg)")
_LINKS = re.compile(r"word/_rels/(?:header|footer)[1-9]\.xml\.rels")
_ART = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_PICTURE = "{http://schemas.openxmlformats.org/drawingml/2006/picture}"
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
_EDGE_KIND = "application/vnd.openxmlformats-officedocument.wordprocessingml.{}+xml"
_COUNTS = {"PAGE": PAGE, "NUMPAGES": PAGES}
_HOLDS = {"body": {"p", "tbl", "sectPr"}, "hdr": {"p", "tbl"}, "ftr": {"p", "tbl"}, "p": {"pPr", "r", "fldSimple"}, "fldSimple": {"r"},
          "r": {"rPr", "t", "tab", "br", "drawing"}, "tbl": {"tblPr", "tblGrid", "tr"}, "tr": {"trPr", "tc"}, "tc": {"tcPr", "p", "tbl"},
          "t": set(), "tab": set(), "br": set()}
_OF_A_STYLE = {"name", "basedOn", "next", "link", "qFormat", "uiPriority", "unhideWhenUsed", "semiHidden", "rsid"}
_LOOKS = {"pPr": PARAGRAPH, "rPr": RUN, "tblPr": TABLE, "tblGrid": TABLE, "trPr": TABLE, "tcPr": TABLE}
_IN_A_PICTURE = {_DRAWN + name for name in ("inline", "anchor", "simplePos", "positionH", "positionV", "posOffset", "align", "extent", "wrapNone",
                                           "wrapSquare", "wrapTopAndBottom", "docPr")} | {
    _ART + name for name in ("graphic", "graphicData", "blip", "srcRect", "stretch", "fillRect", "xfrm", "off", "ext", "prstGeom", "avLst")} | {
    _PICTURE + name for name in ("pic", "nvPicPr", "cNvPr", "cNvPicPr", "blipFill", "spPr")}
_OF_A_PICTURE = re.compile(rf"-?[0-9]{{1,9}}|Picture [0-9]{{1,2}}|rId[0-9]{{1,3}}|rect|bothSides|{PICTURE_FROM}|{PICTURE_AT}|" + re.escape(_PICTURE[1:-1]))


def _check_look(group, among: dict, more: dict[str, re.Pattern]) -> None:
    for one in group:
        name = _name(one)
        if name in more:
            if len(one) or set(one.attrib) != {_W + "val"} or not more[name].fullmatch(_value(one)):
                raise ValueError("an unexpected mark of style")
            continue
        if name == "numPr" and "numId" in more and not one.attrib:
            _check_look(one, {}, more)
            continue
        if name not in among or hides(name, _value(one)) or any(not allowed(name, key.removeprefix(_W), value, among) for key, value in one.attrib.items()):
            raise ValueError(f"a look that is not known, or that hides words: {name}")
        _check_look(one, among, more)


def _check_all(root, more: dict[str, re.Pattern]) -> None:
    """Everything from here down is a paragraph, a table, a picture or how one of them looks."""
    for one in root:
        name = _name(one)
        if name in _LOOKS and name in _HOLDS.get(_name(root), ()) | {"tblGrid"}:
            _check_look(one, _LOOKS[name], more)
        elif name == "drawing" and _name(root) == "r":
            if any(node.tag not in _IN_A_PICTURE or any(not _OF_A_PICTURE.fullmatch(value) for value in node.attrib.values()) for node in one.iter() if node is not one):
                raise ValueError("a drawing that is not a plain picture")
        elif name not in _HOLDS.get(_name(root), ()) or any(
                key != _XML_SPACE and not (name == "fldSimple" and key == _W + "instr" and value in _COUNTS) for key, value in one.attrib.items()):
            raise ValueError(f"hidden or active content: {name}")
        elif name != "sectPr":
            _check_all(one, more)


def _check_picture(data: bytes) -> None:
    """A picture and nothing written into its file beside it."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        at, last = 8, b""
        while at < len(data):
            last = data[at + 4:at + 8]
            if last not in (b"IHDR", b"PLTE", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"pHYs", b"IDAT", b"IEND"):
                raise ValueError("words in a picture")
            at += 12 + int.from_bytes(data[at:at + 4], "big")
        if last != b"IEND" or at != len(data):
            raise ValueError("a picture that does not end")
        return
    at = 2
    while data[:2] == b"\xff\xd8" and data[at] == 0xFF:
        mark = data[at + 1]
        if 0xE1 <= mark <= 0xEF and mark != 0xEE or mark == 0xFE:
            raise ValueError("words in a picture")
        at += 2 + int.from_bytes(data[at + 2:at + 4], "big")
        if mark == 0xDA:
            if not data.endswith(b"\xff\xd9"):
                raise ValueError("a picture that does not end")
            return
    raise ValueError("no picture")


class _Package:
    """The parts of the file: those of a new Word file, headers, footers and pictures, each of them used and none of them elsewhere."""

    def __init__(self, data: bytes):
        self.parts, blank = _parts(data, lambda others: all(_EDGE.fullmatch(one) or _IMAGE.fullmatch(one) or _LINKS.fullmatch(one) for one in others))
        others = self.parts.keys() - blank.keys()
        self.links = {name: self._linked(name) for name in self.parts if name == "word/document.xml" or _EDGE.fullmatch(name)}
        used = {target for links in self.links.values() for target in links.values()}
        if {one for one in others if not _LINKS.fullmatch(one)} - used or any(
                one.replace("_rels/", "").removesuffix(".rels") not in others for one in others if _LINKS.fullmatch(one)):
            raise ValueError("a part that nothing uses")
        plain = _entries(blank["[Content_Types].xml"])
        for one in _entries(self.parts["[Content_Types].xml"]):
            said = dict(one)
            edge = _EDGE.fullmatch(said.get("PartName", "").removeprefix("/"))
            if one not in plain and not (edge and said["ContentType"] == _EDGE_KIND.format(edge[1])) and said not in (
                    {"Extension": "png", "ContentType": "image/png"}, {"Extension": "jpg", "ContentType": "image/jpeg"}):
                raise ValueError("a part of an unexpected kind")
        for name in others:
            if _IMAGE.fullmatch(name):
                _check_picture(self.parts[name])

    def _linked(self, name: str) -> dict[str, str]:
        folder, _, last = name.rpartition("/")
        raw, plain = self.parts.get(f"{folder}/_rels/{last}.rels"), Document().part.rels
        known = {(one.reltype, one.target_ref) for one in plain.values()} if name == "word/document.xml" else set()
        links = {}
        for one in [] if raw is None else _tree(raw):
            kind, target = one.attrib["Type"], one.attrib["Target"]
            if one.attrib.get("TargetMode") or not (kind, target) in known and (
                    kind.removeprefix(_RELATION[1:-1] + "/") not in ("header", "footer", "image") or f"{folder}/{target}" not in self.parts):
                raise ValueError("unexpected relationship")
            links[one.attrib["Id"]] = f"{folder}/{target}"
        return links


def _check_styles(raw: bytes) -> dict[str, re.Pattern]:
    fresh = Document().styles.element
    plain = {one.get(_W + "styleId") for one in fresh.findall(_W + "style")}
    words_own = {one.get(_W + "name").casefold() for one in fresh.iter(_W + "lsdException")} | {
        one.find(_W + "name").get(_W + "val").casefold() for one in fresh.findall(_W + "style")}
    unchanged = {ElementTree.tostring(one) for one in _tree(etree.tostring(fresh)) if not (one.tail or "").strip()}
    root, known = _tree(raw), set()
    for one in root:
        if _name(one) == "docDefaults":
            for holder in one:
                for group in holder:
                    _check_look(group, _LOOKS[_name(group)], {})
        elif _name(one) == "style":
            called = _value(one.find(_W + "name"))
            if called.casefold() not in words_own and not OWN_STYLE.fullmatch(called) or not re.fullmatch(r"Template[0-9]{1,3}|Own[A-Za-z0-9]{1,40}|" + "|".join(
                    map(re.escape, plain)), _value(one, "styleId")):
                raise ValueError("a style with a name of its own")
            known.add(_value(one, "styleId"))
            if ElementTree.tostring(one) in unchanged:
                continue
            for group in one:
                if _name(group) in ("pPr", "rPr"):
                    _check_look(group, _LOOKS[_name(group)], {})
                elif _name(group) not in _OF_A_STYLE or len(group) or any(not re.fullmatch("[A-Za-z0-9]{1,60}", value) for value in group.attrib.values()
                                                                          if _name(group) != "name"):
                    raise ValueError("a style that says more")
    if any(_name(one) not in ("docDefaults", "latentStyles", "style") for one in root):
        raise ValueError("unexpected style")
    ours = re.compile("|".join(map(re.escape, known)))
    return {"pStyle": ours, "rStyle": ours}


class _OnTemplate(_Body):
    """The body of such a file: the draft's words, after no more than the pictures that head the page."""

    def __init__(self, package: _Package, styles: dict[str, re.Pattern]):
        self._package, self._styles = package, styles
        self.around: dict = {}
        super().__init__(package.parts["word/document.xml"], _lists(package.parts["word/numbering.xml"]))

    def _check_grammar(self, body, parts: list) -> None:
        number = re.compile("[0-9]{1,4}")
        for part in parts:
            for place in part.iter(_W + "numPr"):
                if [_name(one) for one in place] != ["ilvl", "numId"] or place.attrib:
                    raise ValueError("unexpected numbering")
        _check_all(body, self._styles | {"highlight": re.compile("yellow"), "ilvl": number, "numId": number, "tblStyle": re.compile("TableGrid")})
        while parts and parts[0].find(f".//{_W}drawing") is not None and parts[0].find(f".//{_W}t") is None:
            parts.pop(0)
        if any(part.find(f".//{_W}drawing") is not None or part.find(f".//{_W}fldSimple") is not None for part in parts):
            raise ValueError("a picture or a field among the words")

    def _check_section(self, section) -> None:
        edges, first = {}, False
        for one in section:
            name = _name(one)
            if name in ("headerReference", "footerReference"):
                where, kind = name.removesuffix("Reference"), _value(one, "type")
                target = self._package.links["word/document.xml"][one.attrib[_RELATION + "id"]]
                if kind not in ("default", "first") or (kind, where) in edges or not target.startswith("word/" + where):
                    raise ValueError("unexpected header")
                edges[kind, where] = self._edge(target)
            elif name == "cols":
                if one.attrib != {_W + "space": "720"}:
                    raise ValueError("unexpected section")
            elif name not in PAGE_LOOK or any(not allowed(name, key.removeprefix(_W), value, PAGE_LOOK) for key, value in one.attrib.items()):
                raise ValueError("unexpected section")
            else:
                first = first or name == "titlePg"
        self.around = {where: words for (kind, where), words in edges.items() if kind == "default"}
        if first:
            self.around["first"] = {where: words for (kind, where), words in edges.items() if kind == "first"}

    def _edge(self, target: str) -> str:
        root = _tree(self._package.parts[target])
        _check_all(root, self._styles)
        return "\n".join(line for one in root for line in self._lines_of(one))

    def _lines_of(self, one) -> list[str]:
        if _name(one) == "tbl":
            return ["\t".join(" ".join(line for part in cell if _name(part) != "tcPr" for line in self._lines_of(part)) for cell in row.findall(_W + "tc"))
                    for row in one.findall(_W + "tr")]
        words = []
        for part in one:
            if _name(part) == "fldSimple":
                words.append(_COUNTS[_value(part, "instr")])
            elif _name(part) == "r":
                words += [(node.text or "") if _name(node) == "t" else {"tab": "\t", "br": "\n"}.get(_name(node), "") for node in part]
        return ["".join(words)]

    def _check_style(self, style: str | None) -> None:
        """Every style was looked at, and only those that the file has can be named."""

    def _check_other_fonts(self, fonts) -> None:
        """A template has the fonts it has."""


def _template_edges(template: bytes) -> str:
    """Every word in the headers and footers of the template, read apart from how export reads them."""
    with zipfile.ZipFile(io.BytesIO(template)) as package:
        return " ".join("".join(node.text or "" for node in _loose(package.read(name)).iter(_W + "t"))
                        for name in sorted(package.namelist()) if re.fullmatch(r"word/(?:header|footer)[0-9]{1,2}\.xml", name))


def _loose(raw: bytes):
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("document declaration")
    return ElementTree.fromstring(raw)


def read_on_template(data: bytes, expected: str, text: str, template: bytes) -> str:
    """Refuses a file that says anything but the expected words and the template's own header and footer, or hides anything. Gives those."""
    package = _Package(data)
    body = _OnTemplate(package, _check_styles(package.parts["word/styles.xml"]))
    _check_words(body, expected, text)
    theirs = "".join(_template_edges(template).split())
    first = body.around.get("first", {})
    for words in (*(one for name, one in body.around.items() if name != "first"), *first.values()):
        for piece in re.split(f"[{PAGE}{PAGES}\\s-]+", words):
            if piece not in theirs:
                raise ValueError("words in a header that are not the template's")
    if not any(PAGE in edges.get("footer", "") + edges.get("header", "") for edges in (body.around, first)):
        raise ValueError("no page number")
    return json.dumps(body.around, ensure_ascii=False)
