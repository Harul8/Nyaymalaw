"""A draft as a Word file: its marks become Word's own headings, lists, tables and page numbers (docs/03_design/part-04-export.md, 3.1 and 5)."""
from __future__ import annotations

import io
import unicodedata
from collections.abc import Iterator

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Twips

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


def _write(paragraph, runs: tuple[Run, ...]) -> None:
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
            made.bold = made.font.cs_bold = run.bold or None
            made.italic = made.font.cs_italic = run.italic or None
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
    wanted = [max(map(len, column)) + 1 for column in columns]
    return [one + (room - sum(least)) * more // sum(wanted) for one, more in zip(least, wanted, strict=True)]


def _table(document, block: Block, room: int) -> None:
    table = document.add_table(rows=len(block.rows), cols=len(block.rows[0]), style="Table Grid")
    widths = _widths(block, room)
    for column, width in zip(table._tbl.tblGrid.findall(qn("w:gridCol")), widths, strict=True):
        column.set(qn("w:w"), str(width))
    for place, (row, made) in enumerate(zip(block.rows, table._tbl.tr_lst, strict=True)):
        made.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for cell, held, width in zip(row, table.rows[place].cells, widths, strict=True):
            held.width = Twips(width)
            paragraph = held.paragraphs[0]
            paragraph.style = "No Spacing"
            _write(paragraph, tuple(Run(run.text, True, run.italic, run.blank) for run in cell) if block.headed and not place else cell)


def word_bytes(text, caution, styles):
    document = Document()
    for field in _PROPERTIES:
        setattr(document.core_properties, field, "")
    applied = _chosen(styles)
    _plain(document, applied)
    _approved(document, applied)
    section = document.sections[0]
    section.footer.is_linked_to_previous = False
    _page_number(section.footer.paragraphs[0])
    parts = blocks(text)
    lists = _numbering(document, [block for block in parts if block.kind in ("number", "bullet")])
    if caution:
        document.add_paragraph(caution).runs[0].bold = True
    for block in parts:
        if block.kind == "table":
            _table(document, block, _PAGE[0] - 2 * _SIDES)
            continue
        paragraph = document.add_paragraph(style={"heading": f"Heading {block.level}", "number": "List Number", "bullet": "List Bullet",
                                                  "quotation": "Quote"}.get(block.kind))
        if block.kind in ("number", "bullet"):
            place = paragraph._p.get_or_add_pPr().get_or_add_numPr()
            place.get_or_add_ilvl().val = block.level
            place.get_or_add_numId().val = lists[block.series or "bullet"]
        if block.joined:
            paragraph.paragraph_format.space_after = Pt(0)
        _write(paragraph, block.runs)
    for part in (document.element, document.styles.element, section.footer._element):
        _in_order(part)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()
