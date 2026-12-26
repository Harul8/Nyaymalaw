"""A draft as a Word file: its marks become Word's own headings, lists, tables and page numbers (docs/03_design/part-04-export.md, 3.1 and 5)."""
from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Iterator
from copy import deepcopy

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Twips

from nm.export.template import Look, ParagraphLook, same_words
from nm.shared.rendering import BULLET, Block, Run, blocks

_PROPERTIES = ("author", "last_modified_by", "title", "subject", "category", "comments", "keywords", "identifier", "language", "version", "content_status")
#: A4, with 4 cm at each side and 2 cm above and below, in twentieths of a point.
_PAGE, _SIDES, _ENDS, _EDGE = (11906, 16838), 2268, 1134, 567
_SERIF, _SANS = "Times New Roman", "Arial"
_BODY, _SMALL = 14, 12
#: These come with Windows. The first has every script of India; Times New Roman and Arial have the letters of Urdu.
_INDIAN = "Nirmala UI"
_STEP = 567
#: The room of one letter in a table's bold heading, and of a cell's two edges.
_LETTER, _CELL_EDGES = 150, 216
#: The most lines of a row that is kept on one page.
_TOGETHER = 10


#: The order in which Word's own standard has what is said of a paragraph and of a run. Word may refuse a file that has another.
_ORDER = {
    "pPr": ("pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap "
            "overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents "
            "suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange").split(),
    "rPr": ("rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid vanish webHidden color spacing w "
            "kern position sz szCs highlight u effect bdr shd fitText vertAlign rtl cs em lang eastAsianLayout specVanish oMath").split(),
}


def _in_order(root) -> None:
    for group, names in _ORDER.items():
        places = {qn("w:" + name): place for place, name in enumerate(names)}
        for one in root.iter(qn("w:" + group)):
            one[:] = sorted(one, key=lambda child: places[child.tag])


def _element(name: str, **attributes: object):
    made = OxmlElement("w:" + name)
    for key, value in attributes.items():
        made.set(qn("w:" + key), str(value))
    return made


def _chosen(styles) -> dict:
    applied = {}
    for source in styles:
        applied.update(source["style"])
    return applied


def _set_fonts(properties, family: str) -> None:
    for old in properties.findall(qn("w:rFonts")):
        properties.remove(old)
    properties.insert(0, _element("rFonts", ascii=family, hAnsi=family, eastAsia=family, cs=family))


def _restyle(style, *, size=None, bold=None, italic=None, before=None, after=None, line=None, sides=0, centred=False) -> None:
    """One of Word's own styles, in the plain layout. What it said before about its look goes."""
    element = style.element
    for group in ("w:pPr", "w:rPr"):
        for old in element.findall(qn(group)):
            element.remove(old)
    font, form = style.font, style.paragraph_format
    font.bold, font.italic = bold, italic
    font.cs_bold, font.cs_italic = bold, italic
    if size:
        font.size = Pt(size)
        element.rPr.append(_element("szCs", val=size * 2))
    if before is not None:
        form.space_before = Pt(before)
    if after is not None:
        form.space_after = Pt(after)
    if line is not None:
        form.line_spacing = float(line)
    if sides:
        form.left_indent = form.right_indent = Twips(sides)
    if centred:
        form.alignment = WD_ALIGN_PARAGRAPH.CENTER


def _plain(document, applied: dict) -> None:
    """The layout a draft has when no template gives it another. Its body stands in Word's own defaults, so that the Normal style holds only
    what the advocate's approved presentation asks for."""
    defaults = document.styles.element.find(qn("w:docDefaults"))
    run = defaults.find(qn("w:rPrDefault")).find(qn("w:rPr"))
    _set_fonts(run, _SERIF)
    run.find(qn("w:sz")).set(qn("w:val"), str(_BODY * 2))
    run.find(qn("w:szCs")).set(qn("w:val"), str(_BODY * 2))
    run.find(qn("w:lang")).set(qn("w:val"), "en-IN")
    spacing = defaults.find(qn("w:pPrDefault")).find(qn("w:pPr")).find(qn("w:spacing"))
    for name, value in (("after", 120), ("line", 360), ("lineRule", "auto")):
        spacing.set(qn("w:" + name), str(value))
    small = min(_SMALL, applied.get("size") or _SMALL)
    for level in range(1, 7):
        style = document.styles[f"Heading {level}"]
        _restyle(style, bold=level < 6, italic=level in (4, 6), before=12, after=6, centred=level == 1)
        style.paragraph_format.keep_with_next = True
        style.element.pPr.append(_element("outlineLvl", val=level - 1))
    _restyle(document.styles["Quote"], size=small, before=0, after=8, line=1, sides=720)
    _restyle(document.styles["No Spacing"], size=small, before=0, after=0, line=1)
    document.styles["No Spacing"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    _restyle(document.styles["Footer"], size=small, after=0, line=1, centred=True)
    for name in ("List Number", "List Bullet"):
        _restyle(document.styles[name])
    section = document.sections[0]._sectPr
    size, margins = section.find(qn("w:pgSz")), section.find(qn("w:pgMar"))
    size.set(qn("w:w"), str(_PAGE[0]))
    size.set(qn("w:h"), str(_PAGE[1]))
    for side, room in (("left", _SIDES), ("right", _SIDES), ("top", _ENDS), ("bottom", _ENDS), ("header", _EDGE), ("footer", _EDGE)):
        margins.set(qn("w:" + side), str(room))


def _approved(document, applied: dict) -> None:
    style = document.styles["Normal"]
    family = {"Serif": _SERIF, "Sans serif": _SANS}.get(applied.get("font"))
    if family:
        _set_fonts(style.element.get_or_add_rPr(), family)
    if applied.get("size"):
        style.font.size = Pt(applied["size"])
        style.element.rPr.append(_element("szCs", val=applied["size"] * 2))
    alignment = {"Justified": WD_ALIGN_PARAGRAPH.JUSTIFY, "Left": WD_ALIGN_PARAGRAPH.LEFT}.get(applied.get("alignment"))
    if alignment is not None:
        style.paragraph_format.alignment = alignment


def _page_number(paragraph) -> None:
    field = _element("fldSimple", instr="PAGE")
    run = _element("r")
    text = _element("t")
    text.text = "1"
    run.append(text)
    field.append(run)
    paragraph._p.append(field)


def _numbering(document, items: list[Block]) -> dict[object, int]:
    """One list of Word's own for each list of the draft, so that a paragraph added to one renumbers what follows it there and nothing else."""
    root = document.part.numbering_part.element
    for old in list(root):
        root.remove(old)
    lists = {}
    for block in items:
        lists.setdefault(block.series or "bullet", block)
    for identity, block in enumerate(lists.values(), 1):
        kind = _element("abstractNum", abstractNumId=identity)
        kind.append(_element("nsid", val=f"{identity:08X}"))
        kind.append(_element("multiLevelType", val="hybridMultilevel"))
        for depth in range(9):
            level = _element("lvl", ilvl=depth)
            level.append(_element("start", val=block.number or 1))
            level.append(_element("numFmt", val="decimal" if block.number else "bullet"))
            level.append(_element("lvlText", val=f"%{depth + 1}{block.closing}" if block.number else BULLET))
            level.append(_element("lvlJc", val="left"))
            look = _element("pPr")
            look.append(_element("ind", left=_STEP * (depth + 1), hanging=_STEP))
            level.append(look)
            kind.append(level)
        root.append(kind)
    for identity in range(1, len(lists) + 1):
        use = _element("num", numId=identity)
        use.append(_element("abstractNumId", val=identity))
        root.append(use)
    return {key: identity for identity, key in enumerate(lists, 1)}


def _script(char: str) -> str | None:
    """Which kind of letter this is. A space, a figure or a stop is of none, and goes with the letters beside it."""
    kind = unicodedata.bidirectional(char)
    if kind in ("R", "AL"):
        return "right to left"
    if "\u0900" <= char <= "\u0d7f":
        return "Indian"
    return "plain" if kind == "L" else None


def _write(paragraph, runs: tuple[Run, ...], look: list = ()) -> None:
    whole = "".join(run.text for run in runs)
    kinds = [_script(char) for char in whole]
    if kinds.count("right to left") * 2 > sum(kind is not None for kind in kinds):
        paragraph._p.get_or_add_pPr().append(OxmlElement("w:bidi"))
    current = next(filter(None, kinds), "plain")
    at = 0
    for run in runs:
        for script, words in _by_script(run.text, kinds[at:at + len(run.text)], current):
            current = script
            made = paragraph.add_run(words)
            if look:
                made._r.get_or_add_rPr().extend(deepcopy(one) for one in look)
            if run.bold:
                made.bold = made.font.cs_bold = True
            if run.italic:
                made.italic = made.font.cs_italic = True
            if script == "Indian":
                _set_fonts(made._r.get_or_add_rPr(), _INDIAN)
            if run.blank:
                made.font.highlight_color = WD_COLOR_INDEX.YELLOW
            if script == "right to left":
                made.font.rtl = True
        at += len(run.text)


def _by_script(text: str, kinds: list[str | None], current: str) -> Iterator[tuple[str, str]]:
    # The words keep their order. Only their direction and their font change with the script.
    start = 0
    for place, kind in enumerate(kinds):
        if kind and kind != current:
            if place > start:
                yield current, text[start:place]
            start, current = place, kind
    if text[start:]:
        yield current, text[start:]


def _widths(block: Block, room: int) -> list[int]:
    """The room each column gets: enough for its longest word where the page allows it, and what is left goes to the longer accounts."""
    columns = [["".join(run.text for run in row[place]) for row in block.rows] for place in range(len(block.rows[0]))]
    least = [_LETTER * max([len(word) for cell in column for word in cell.split()] or [1]) + _CELL_EDGES for column in columns]
    if sum(least) >= room:
        return [room * one // sum(least) for one in least]
    # A short column, such as one of dates, gets the room to stay on one line before the longer accounts share the rest.
    wanted = [_LETTER * max(map(len, column)) + _CELL_EDGES for column in columns]
    widths = list(least)
    for left, place in zip(range(len(columns), 0, -1), sorted(range(len(columns)), key=wanted.__getitem__), strict=True):
        spare = room - sum(widths)
        widths[place] += min(max(0, wanted[place] - widths[place]), spare if left == 1 else spare // 2)
    spare = room - sum(widths)
    return [one + spare * more // sum(wanted) for one, more in zip(widths, wanted, strict=True)]


def _table(document, block: Block, room: int, look: list) -> None:
    table = document.add_table(rows=len(block.rows), cols=len(block.rows[0]), style="Table Grid")
    widths = _widths(block, room)
    for column, width in zip(table._tbl.tblGrid.findall(qn("w:gridCol")), widths, strict=True):
        column.set(qn("w:w"), str(width))
    for place, (row, made) in enumerate(zip(block.rows, table._tbl.tr_lst, strict=True)):
        # A longer row may go on over the page. One that may not, and that no page can hold, runs off the page in Word, and its last words
        # are seen nowhere.
        if all(_LETTER * sum(len(run.text) for run in cell) <= _TOGETHER * (width - _CELL_EDGES) for cell, width in zip(row, widths, strict=True)):
            made.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for cell, held, width in zip(row, table.rows[place].cells, widths, strict=True):
            held.width = Twips(width)
            paragraph = held.paragraphs[0]
            paragraph.style = "No Spacing"
            _write(paragraph, tuple(Run(run.text, True, run.italic, run.blank) for run in cell) if block.headed and not place else cell, look)


def _place_pictures(part, elements: list, look: Look) -> None:
    for element in elements:
        for shown in element.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}blip"):
            identity, _ = part.get_or_add_image(io.BytesIO(look.pictures[int(shown.get(qn("r:embed")))].data))
            shown.set(qn("r:embed"), identity)


def _take_look(document, look: Look) -> None:
    """The template's page, header, footer and styles, in place of the plain ones. A style that it lacks keeps the plain layout's."""
    styles = document.styles.element
    defaults = styles.find(qn("w:docDefaults"))
    defaults[:] = look.defaults
    known = {one.get(qn("w:styleId")): one for one in styles.findall(qn("w:style"))}
    for style in look.styles:
        if (old := known.get(style.get(qn("w:styleId")))) is not None:
            styles.remove(old)
        styles.append(style)
    section = document.sections[0]
    section._sectPr.attrib.clear()
    for name in ("pgSz", "pgMar", "docGrid"):
        section._sectPr.remove(section._sectPr.find(qn("w:" + name)))
    for one in look.page:
        if one.tag in (qn("w:pgSz"), qn("w:pgMar")):
            section._sectPr.insert(len(section._sectPr) - 1, one)
    first = any(one.tag == qn("w:titlePg") for one in look.page)
    section.different_first_page_header_footer = first
    counted = any(field.get(qn("w:instr")) == "PAGE" for parts in look.around.values() for one in parts for field in one.iter(qn("w:fldSimple")))
    for where in ("header", "footer"):
        for kind in ("default", "first") if first else ("default",):
            held = getattr(section, where if kind == "default" else "first_page_" + where)
            parts = look.around.get((where, kind), [])
            if not parts and (where == "header" or counted):
                continue
            held.is_linked_to_previous = False
            _place_pictures(held.part, parts, look)
            empty = held.paragraphs[0]._p
            for one in parts:
                empty.addprevious(one)
            if where == "footer" and not counted:
                # Each page of a draft has its number, whether or not the template thought of one.
                held.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                _page_number(held.paragraphs[-1])
            elif parts and parts[-1].tag == qn("w:p"):
                held._element.remove(empty)
    for form, pictures in look.logo:
        _place_pictures(document.part, pictures, look)
        paragraph = document.add_paragraph()
        paragraph._p.get_or_add_pPr().extend(form)
        for picture in pictures:
            paragraph.add_run()._r.append(picture)


class _Dress:
    """Which paragraph of the template each one of the draft takes its look from: the one with the same words, or else a heading from the
    heading in the same place, and any other from the look that most of the template's text has."""

    def __init__(self, look: Look | None):
        self._left = [] if look is None else [one for one in look.paragraphs if same_words(one.words)]
        self._titles = [one for one in self._left if one.title]
        looks = Counter()
        for one in self._left:
            if not one.title:
                looks[self._key(one)] += len(one.words)
        self._usual = next((one for one in self._left if looks and self._key(one) == looks.most_common(1)[0][0] and not one.title), None)
        self._headings = 0

    @staticmethod
    def _key(one: ParagraphLook) -> tuple:
        return one.style, *(tuple(sorted((node.tag, *node.attrib.items()) for node in group)) for group in (one.form, one.run))

    def of(self, block: Block) -> tuple[ParagraphLook | None, bool]:
        """The look, and whether it is that of the same words."""
        heading = block.kind == "heading"
        self._headings += heading
        words = same_words(block.words)
        same = next((one for one in self._left if words and same_words(one.words) == words), None) if block.kind in ("heading", "paragraph") else None
        if same is not None:
            self._left.remove(same)
            return same, True
        if heading:
            return (self._titles[min(self._headings, len(self._titles)) - 1] if self._titles else None), False
        return self._usual, False

    @property
    def fonts(self) -> list:
        return [] if self._usual is None else [one for one in self._usual.run if one.tag == qn("w:rFonts")]


#: What a look does not bring along: the direction follows the words, and the place of a list's items follows the list.
_WITH_THE_WORDS = {qn("w:bidi"), qn("w:rtl"), qn("w:outlineLvl")}
_OF_ONE_PLACE = {qn("w:" + name) for name in ("b", "bCs", "i", "iCs", "u", "caps", "smallCaps", "color", "vertAlign", "keepNext")}


def _dress_heading(paragraph, block: Block) -> list:
    """A heading of the draft where the template has none: the template's own letters, bold. Word's blue headings are nobody's choice."""
    form = paragraph._p.get_or_add_pPr()
    form.remove(form.find(qn("w:pStyle")))
    form.extend((_element("keepNext"), _element("spacing", before=240, after=120), _element("outlineLvl", val=block.level - 1)))
    if block.level == 1:
        form.append(_element("jc", val="center"))
    return [_element(name) for name in (*(("b", "bCs") if block.level < 6 else ()), *(("i", "iCs") if block.level in (4, 6) else ()))]


def _dress(paragraph, block: Block, look: ParagraphLook, same: bool) -> list:
    """Gives a paragraph the look, and returns what its words take."""
    dropped = _WITH_THE_WORDS | (set() if same or block.kind == "heading" else _OF_ONE_PLACE)
    form = paragraph._p.get_or_add_pPr()
    if block.kind in ("heading", "paragraph", "space"):
        for old in form.findall(qn("w:pStyle")):
            form.remove(old)
        if look.style:
            form.append(_element("pStyle", val=look.style))
    in_list = block.kind in ("number", "bullet")
    listed = {qn("w:" + name) for name in ("ind", "tabs", "contextualSpacing")} if in_list or look.numbered else set()
    form.extend(deepcopy(one) for one in look.form if one.tag not in dropped | listed)
    if look.numbered and not in_list:
        # The style of the template's numbered paragraphs can push them in and set them close, too. That is a list's, and this is none.
        form.extend((_element("contextualSpacing", val=0), _element("ind", left=0, firstLine=0)))
    if block.kind == "heading":
        form.append(_element("outlineLvl", val=block.level - 1))
    return [one for one in look.run if one.tag not in dropped]


def word_bytes(text, caution, styles, look: Look | None = None):
    document = Document()
    for field in _PROPERTIES:
        setattr(document.core_properties, field, "")
    applied = _chosen(styles) if look is None else {}
    _plain(document, applied)
    section = document.sections[0]
    if look is None:
        _approved(document, applied)
        section.footer.is_linked_to_previous = False
        _page_number(section.footer.paragraphs[0])
    else:
        _take_look(document, look)
    parts = blocks(text)
    lists = _numbering(document, [block for block in parts if block.kind in ("number", "bullet")])
    dress = _Dress(look)
    if caution:
        document.add_paragraph(caution).runs[0].bold = True
    for block in parts:
        if block.kind == "table":
            _table(document, block, section.page_width.twips - section.left_margin.twips - section.right_margin.twips, dress.fonts)
            continue
        paragraph = document.add_paragraph(style={"heading": f"Heading {block.level}", "number": "List Number", "bullet": "List Bullet",
                                                  "quotation": "Quote"}.get(block.kind))
        if block.kind in ("number", "bullet"):
            place = paragraph._p.get_or_add_pPr().get_or_add_numPr()
            place.get_or_add_ilvl().val = block.level
            place.get_or_add_numId().val = lists[block.series or "bullet"]
        found, same = dress.of(block)
        run = (dress.fonts if block.kind == "quotation" else _dress(paragraph, block, found, same) if found is not None
               else _dress_heading(paragraph, block) if look is not None and block.kind == "heading" else [])
        if block.joined and not same:
            paragraph.paragraph_format.space_after = Pt(0)
        _write(paragraph, block.runs, run)
    for part in (document.element, document.styles.element, *(one._element for one in _around(section))):
        _in_order(part)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def _around(section) -> list:
    """Each header and footer the file has. To ask for one that it has not would make it."""
    return [one for one in (section.header, section.footer, section.first_page_header, section.first_page_footer) if not one.is_linked_to_previous]


def for_the_converter(data: bytes) -> bytes:
    """The same file without the name of the font of India's scripts, for the PDF alone. LibreOffice finds that font by itself. Where it is
    named, it writes the letters into the PDF without some of their spaces and joining marks, so that the words there are no longer the draft's."""
    named = re.compile(rb'<w:rFonts(?: w:[A-Za-z]+="' + _INDIAN.encode() + rb'")+/>')
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as before, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as after:
        for name in before.namelist():
            raw = before.read(name)
            after.writestr(name, named.sub(b"", raw) if name == "word/document.xml" else raw)
    return out.getvalue()
