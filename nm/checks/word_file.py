"""What a finished Word file really holds, read from its parts and not from what made it (docs/03_design/part-04-export.md, section 3.5).

Everything in the file is either exactly what a new Word file has, or is one of the few things named here. Whatever is not known is refused.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import unicodedata
import zipfile
from collections.abc import Iterator
from xml.etree import ElementTree

from docx import Document

from nm.shared.rendering import BULLET, blocks
from nm.shared.word_look import PICTURE_AT

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
_RELATION = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_DRAWN = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
_PROPERTIES = ("author", "last_modified_by", "title", "subject", "category", "comments", "keywords", "identifier", "language", "version", "content_status")
#: Where a page's own number, and the number of pages, stand in the words of a header or a footer.
PAGE, PAGES = "\ue000", "\ue002"
_FOOTER = "word/footer1.xml"
_CHANGED = {"word/document.xml", "word/styles.xml", "word/numbering.xml", "word/_rels/document.xml.rels", "[Content_Types].xml"}
#: NM's plain layout, without the few values that the advocate's approved presentation may set. A change of the layout changes this on purpose.
_PLAIN_STYLES = "502ae7168c846648f1f481c6342bef8f1f152c7fffb7e837b902627f5a363acf"
_FONTS = {"Times New Roman", "Arial"}
_INDIAN = "Nirmala UI"
_PAGE_SETTING = {"pgSz": {"w": "11906", "h": "16838"},
                 "pgMar": {"left": "2268", "right": "2268", "top": "1134", "bottom": "1134", "header": "567", "footer": "567", "gutter": "0"}}
_STYLES = {None, "Heading1", "Heading2", "Heading3", "Heading4", "Heading5", "Heading6", "ListNumber", "ListBullet", "Quote", "NoSpacing"}
#: Each thing that may stand in the body, with what may stand in it and what may be said of it.
_BODY = {
    "body": ("p tbl sectPr", ""), "p": ("pPr r", ""), "pPr": ("pStyle numPr bidi spacing", ""), "pStyle": ("", "val"), "numPr": ("ilvl numId", ""),
    "ilvl": ("", "val"), "numId": ("", "val"), "bidi": ("", ""), "spacing": ("", "after"), "r": ("rPr t br tab", ""),
    "rPr": ("rFonts b bCs i iCs highlight rtl", ""), "rFonts": ("", "ascii hAnsi eastAsia cs"), "b": ("", ""), "bCs": ("", ""), "i": ("", ""),
    "iCs": ("", ""), "highlight": ("", "val"), "rtl": ("", ""), "t": ("", ""), "br": ("", ""), "tab": ("", ""), "tbl": ("tblPr tblGrid tr", ""),
    "tblPr": ("tblStyle tblW tblLook", ""), "tblStyle": ("", "val"), "tblW": ("", "type w"), "tblGrid": ("gridCol", ""), "gridCol": ("", "w"),
    "tblLook": ("", "firstColumn firstRow lastColumn lastRow noHBand noVBand val"), "tr": ("trPr tc", ""), "trPr": ("cantSplit", ""),
    "cantSplit": ("", ""), "tc": ("tcPr p", ""), "tcPr": ("tcW", ""), "tcW": ("", "type w")}
_VALUE = re.compile(r"[0-9A-F]{1,8}|auto|dxa|yellow|TableGrid|" + "|".join(filter(None, _STYLES)) + "|" + _INDIAN)


def _name(node) -> str:
    return node.tag.removeprefix(_W) if isinstance(node.tag, str) else "a comment"


def _value(node, name: str = "val") -> str | None:
    return None if node is None else node.attrib.get(_W + name)


def _tree(raw: bytes):
    if b"<!" in raw or b"<?" in raw.removeprefix(b"\xef\xbb\xbf")[2:]:
        raise ValueError("markup that Word does not show")
    tree = ElementTree.fromstring(raw)
    for node in tree.iter():
        placed = node.tag.startswith(_DRAWN) and re.fullmatch(r"-?[0-9]{1,9}|" + PICTURE_AT, node.text or "")
        if (node.tail or "").strip() or (node.text or "").strip() and node.tag != _W + "t" and not placed:
            raise ValueError("words that Word does not show")
    return tree


def _blank_file() -> dict[str, bytes]:
    document = Document()
    for field in _PROPERTIES:
        setattr(document.core_properties, field, "")
    saved = io.BytesIO()
    document.save(saved)
    with zipfile.ZipFile(saved) as package:
        return {name: package.read(name) for name in package.namelist()}


def _entries(raw: bytes) -> list[tuple]:
    return sorted(tuple(sorted((key, value) for key, value in one.attrib.items() if key != "Id")) for one in _tree(raw))


def _parts(data: bytes, more) -> tuple[dict[str, bytes], dict[str, bytes]]:
    """The file's parts, and those of a new Word file, which it has too and unchanged but for the few that hold the draft. `more` says which
    others it may have."""
    blank = _blank_file()
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        names = package.namelist()
        if len(names) != len(set(names)) or not blank.keys() <= set(names) or not more(set(names) - blank.keys()):
            raise ValueError("unexpected content part")
        parts = {name: package.read(name) for name in names}
    if any(parts[name] != blank[name] for name in blank.keys() - _CHANGED):
        raise ValueError("unexpected hidden content")
    return parts, blank


def _package(data: bytes) -> dict[str, bytes]:
    """A file in the plain layout: a new Word file and one footer. No part is unknown, and none leads out of the file."""
    parts, blank = _parts(data, lambda others: others == {_FOOTER})
    links = _entries(blank["word/_rels/document.xml.rels"]) + [
        (("Target", "footer1.xml"), ("Type", _RELATION[1:-1] + "/footer"))]
    kinds = _entries(blank["[Content_Types].xml"]) + [
        (("ContentType", "application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"), ("PartName", "/" + _FOOTER))]
    if _entries(parts["word/_rels/document.xml.rels"]) != sorted(links) or _entries(parts["[Content_Types].xml"]) != sorted(kinds):
        raise ValueError("unexpected relationship")
    return parts


def _take(group, name: str) -> list:
    found = [] if group is None else group.findall(_W + name)
    for one in found:
        group.remove(one)
    return found


def _check_styles(raw: bytes, styles: list[dict]) -> None:
    applied: dict = {}
    for item in styles:
        applied.update(item["style"])
    root = _tree(raw)
    named = {_value(one, "styleId"): one for one in root}
    normal = named["Normal"]
    look, form = normal.find(_W + "rPr"), normal.find(_W + "pPr")
    fonts, sizes, aligned = _take(look, "rFonts"), _take(look, "sz") + _take(look, "szCs"), _take(form, "jc")
    family = {"Serif": "Times New Roman", "Sans serif": "Arial"}.get(applied.get("font"))
    size = applied.get("size")
    alignment = {"Left": "left", "Justified": "both"}.get(applied.get("alignment"))
    if ([dict(one.attrib) for one in fonts] != ([{_W + slot: family for slot in ("ascii", "hAnsi", "eastAsia", "cs")}] if family else [])
            or [_value(one) for one in sizes] != ([str(size * 2)] * 2 if size else []) or size and not 10 <= size <= 16
            or [_value(one) for one in aligned] != ([alignment] if alignment else [])):
        raise ValueError("different approved presentation")
    for group in (look, form):
        if group is not None and not len(group):
            normal.remove(group)
    for name in ("Quote", "NoSpacing", "Footer"):
        group = named[name].find(_W + "rPr")
        if [_value(one) for one in _take(group, "sz") + _take(group, "szCs")] != [str(2 * min(12, size or 12))] * 2:
            raise ValueError("unexpected font size")
    plain = ElementTree.canonicalize(ElementTree.tostring(root, encoding="unicode"), strip_text=True)
    if hashlib.sha256(plain.encode("utf-8")).hexdigest() != _PLAIN_STYLES:
        raise ValueError("unexpected style")


def _lists(raw: bytes) -> dict[str, tuple[int, str]]:
    """Where each list begins and what stands after its number; nothing stands there for a list of points."""
    root = _tree(raw)
    kinds, lists = {}, {}
    for one in root:
        if _name(one) == "abstractNum":
            levels = one.findall(_W + "lvl")
            starts, forms = {_value(level.find(_W + "start")) for level in levels}, set()
            for level in levels:
                if [_name(node) for node in level.iter()] != ["lvl", "start", "numFmt", "lvlText", "lvlJc", "pPr", "ind"]:
                    raise ValueError("unexpected numbering")
                depth, words = int(_value(level, "ilvl")), _value(level.find(_W + "lvlText"))
                form = {"decimal": words[-1:], "bullet": ""}[_value(level.find(_W + "numFmt"))]
                if form not in ("", ".", ")") or words != (f"%{depth + 1}{form}" if form else BULLET):
                    raise ValueError("words in a number")
                forms.add(form)
            if len(starts) != 1 or len(forms) != 1 or [_name(node) for node in one][:2] != ["nsid", "multiLevelType"] or len(one) != len(levels) + 2:
                raise ValueError("unexpected numbering")
            kinds[_value(one, "abstractNumId")] = (int(starts.pop()), forms.pop())
        elif _name(one) == "num" and [_name(node) for node in one] == ["abstractNumId"] and _value(one[0]) not in lists.values():
            lists[_value(one, "numId")] = _value(one[0])
        else:
            raise ValueError("unexpected numbering")
    if len(set(lists.values())) != len(lists) or set(lists.values()) != set(kinds):
        raise ValueError("lists that count together")
    return {use: kinds[kind] for use, kind in lists.items()}


def _check_footer(raw: bytes) -> None:
    root = _tree(raw)
    field = root.find(f"{_W}p/{_W}fldSimple")
    if ([_name(node) for node in root.iter()] != ["ftr", "p", "pPr", "pStyle", "fldSimple", "r", "t"] or root.find(f".//{_W}t").text != "1"
            or _value(root.find(f".//{_W}pStyle")) != "Footer" or dict(field.attrib) != {_W + "instr": "PAGE"}):
        raise ValueError("unexpected footer")


def is_right_to_left(char: str) -> bool:
    return unicodedata.bidirectional(char) in ("R", "AL")


class _Body:
    """The words of the document itself, as Word shows them, in the plain layout."""

    def __init__(self, raw: bytes, lists: dict[str, tuple[int, str]]):
        self._lists = lists
        self._counts = {use: start - 1 for use, (start, _) in lists.items()}
        self.highlighted: list[str] = []
        body = _tree(raw).find(_W + "body")
        *parts, section = body
        self._check_grammar(body, parts)
        self._check_section(section)
        self.lines = [line for part in parts for line in self._read(part)]

    def _check_grammar(self, body, parts: list) -> None:
        for node in [body, *(one for part in parts for one in part.iter())]:
            holds, says = _BODY.get(_name(node), (None, ""))
            if holds is None or any(_name(one) not in holds.split() for one in node) or any(
                    key != _XML_SPACE and (key.removeprefix(_W) not in says.split() or not _VALUE.fullmatch(value)) for key, value in node.attrib.items()):
                raise ValueError("hidden or active content")

    def _check_section(self, section) -> None:
        said = {_name(node): {key.removeprefix(_W): value for key, value in node.attrib.items()} for node in section}
        reference = said.pop("footerReference", {})
        if (_name(section) != "sectPr" or reference.get("type") != "default" or said.pop("cols", None) != {"space": "720"}
                or said.pop("docGrid", None) != {"linePitch": "360"} or said != _PAGE_SETTING or len(section) != 5):
            raise ValueError("unexpected section")

    def _read(self, part) -> Iterator[str]:
        if _name(part) == "p":
            yield self._paragraph(part)
            return
        if _name(part) != "tbl":
            raise ValueError("unexpected visible structure")
        rows = part.findall(_W + "tr")
        for row in rows:
            cells = row.findall(_W + "tc")
            if len(cells) != len(part.findall(f"{_W}tblGrid/{_W}gridCol")) or any([_name(node) for node in cell if _name(node) != "tcPr"] != ["p"] for cell in cells):
                raise ValueError("unexpected table")
            yield "\t".join(self._paragraph(cell.find(_W + "p")) for cell in cells)
        if not rows:
            raise ValueError("unexpected table")

    def _paragraph(self, paragraph) -> str:
        words = []
        for run in paragraph.iter(_W + "r"):
            self._check_run(run)
            said = "".join((node.text or "") if _name(node) == "t" else {"tab": "\t", "br": "\n"}.get(_name(node), "") for node in run)
            words.append(said)
            if run.find(f"{_W}rPr/{_W}highlight") is not None:
                self.highlighted.append(said)
        self._check_style(_value(paragraph.find(f"{_W}pPr/{_W}pStyle")))
        whole = "".join(words)
        letters = [is_right_to_left(char) for char in whole if unicodedata.bidirectional(char) in ("L", "R", "AL")]
        if (sum(letters) * 2 > len(letters)) != (paragraph.find(f"{_W}pPr/{_W}bidi") is not None):
            raise ValueError("direction not preserved")
        return self._counted(paragraph.find(f"{_W}pPr/{_W}numPr")) + whole

    def _check_style(self, style: str | None) -> None:
        if style not in _STYLES:
            raise ValueError("unexpected style")

    def _check_run(self, run) -> None:
        words, look = "".join(node.text or "" for node in run.findall(_W + "t")), run.find(_W + "rPr")
        fonts = None if look is None else look.find(_W + "rFonts")
        if any(map(is_right_to_left, words)) and (look is None or look.find(_W + "rtl") is None):
            raise ValueError("direction not preserved")
        if any("\u0900" <= char <= "\u0d7f" for char in words) and (fonts is None or set(fonts.attrib.values()) != {_INDIAN}):
            raise ValueError("no font for the script")
        if look is not None and _value(look.find(_W + "highlight")) not in (None, "yellow"):
            raise ValueError("unexpected highlight")
        self._check_other_fonts(fonts)

    def _check_other_fonts(self, fonts) -> None:
        if fonts is not None and set(fonts.attrib.values()) != {_INDIAN}:
            raise ValueError("unexpected font")

    def _counted(self, place) -> str:
        """The number or point that Word itself puts before this paragraph."""
        if place is None:
            return ""
        use = _value(place.find(_W + "numId"))
        closing = self._lists[use][1]
        if not closing:
            return BULLET + " "
        self._counts[use] += 1
        return f"{self._counts[use]}{closing} "


def _check_words(body: _Body, expected: str, text: str) -> None:
    if "\n".join(body.lines) != expected:
        raise ValueError("different visible words")
    made = [run for block in blocks(text) for run in (block.runs, *(cell for row in block.rows for cell in row))]
    if "".join(body.highlighted) != "".join(run.text for runs in made for run in runs if run.blank):
        raise ValueError("a blank that is not marked")


def read_word(data: bytes, expected: str, text: str, styles: list[dict]) -> str:
    """Refuses a file that says anything but the expected words, or hides anything. Gives what stands around the body of each page."""
    parts = _package(data)
    _check_styles(parts["word/styles.xml"], styles)
    _check_footer(parts[_FOOTER])
    _check_words(_Body(parts["word/document.xml"], _lists(parts["word/numbering.xml"])), expected, text)
    return json.dumps({"footer": PAGE})
