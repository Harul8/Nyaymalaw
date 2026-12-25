"""What a Word file may say of how it looks, and nothing else. Export keeps only this of an advocate's template, and code's checks refuse a
finished file that says more (docs/03_design/part-04-export.md, sections 3.4 and 3.5)."""
from __future__ import annotations

import re

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

_NUMBER, _COLOUR, _SWITCH = r"-?[0-9]{1,6}", r"auto|[0-9A-Fa-f]{6}", r"0|1|true|false|on|off"
_FONT = r"[\w .&'+-]{1,40}"
#: Each word that Word itself has for a line, a side, a unit and the like. A word that is not Word's own could be somebody's name.
_LINES = "nil|none|single|thick|double|dotted|dashed|dash|dotDash|dotDotDash|triple|wave|words|dashSmallGap|thinThickSmallGap|thickThinSmallGap|thinThickThinSmallGap"
_SIDES = "left|right|center|both|start|end|distribute"
_UNITS = "dxa|pct|auto|nil"
_OFF_OR_ON = {"val": _SWITCH}
_LINE = {"val": _LINES, "sz": _NUMBER, "space": _NUMBER, "color": _COLOUR}

#: Of a paragraph.
PARAGRAPH = {
    **dict.fromkeys(("keepNext", "keepLines", "widowControl", "bidi", "contextualSpacing"), _OFF_OR_ON),
    "spacing": {"before": _NUMBER, "after": _NUMBER, "line": _NUMBER, "lineRule": "auto|exact|atLeast", "beforeAutospacing": _SWITCH, "afterAutospacing": _SWITCH},
    "ind": dict.fromkeys(("left", "right", "start", "end", "hanging", "firstLine"), _NUMBER),
    "jc": {"val": _SIDES}, "outlineLvl": {"val": "[0-9]"}, "tabs": {}, "tab": {"val": _SIDES + "|clear|decimal|bar|num", "pos": _NUMBER, "leader": "none|dot|hyphen|underscore|heavy|middleDot"},
    "pBdr": {}, **dict.fromkeys(("top", "left", "bottom", "right", "between"), _LINE),
}
#: Of a run of words. What hides words, such as `vanish`, is not here.
RUN = {
    "rFonts": dict.fromkeys(("ascii", "hAnsi", "eastAsia", "cs"), _FONT),
    **dict.fromkeys(("b", "bCs", "i", "iCs", "caps", "smallCaps", "rtl"), _OFF_OR_ON),
    "color": {"val": _COLOUR}, "sz": {"val": _NUMBER}, "szCs": {"val": _NUMBER}, "u": {"val": _LINES, "color": _COLOUR},
    "spacing": {"val": _NUMBER}, "position": {"val": _NUMBER}, "kern": {"val": _NUMBER}, "vertAlign": {"val": "baseline|superscript|subscript"},
}
#: Of a table in a header or a footer.
TABLE = {
    **dict.fromkeys(("tblW", "tblInd", "tcW"), {"w": _NUMBER, "type": _UNITS}), "jc": {"val": _SIDES}, "tblLayout": {"type": "fixed|autofit"},
    "tblBorders": {}, "tcBorders": {}, **dict.fromkeys(("top", "left", "bottom", "right", "start", "end", "insideH", "insideV"), _LINE | {"w": _NUMBER, "type": _UNITS}),
    "tblCellMar": {}, "tcMar": {}, "gridCol": {"w": _NUMBER}, "gridSpan": {"val": _NUMBER}, "vMerge": {"val": "restart|continue"}, "vAlign": {"val": "top|center|bottom|both"},
    "trHeight": {"val": _NUMBER, "hRule": "auto|exact|atLeast"}, "cantSplit": _OFF_OR_ON,
    "tblLook": {"val": "[0-9A-Fa-f]{4}", **dict.fromkeys(("firstRow", "lastRow", "firstColumn", "lastColumn", "noHBand", "noVBand"), _SWITCH)},
}
#: Of the page.
PAGE_LOOK = {
    "pgSz": {"w": _NUMBER, "h": _NUMBER, "orient": "portrait|landscape"},
    "pgMar": dict.fromkeys(("top", "right", "bottom", "left", "header", "footer", "gutter"), _NUMBER), "titlePg": _OFF_OR_ON,
}
#: The styles of a template that are not Word's own can bear a client's name, so that each is called by its number here.
OWN_STYLE = re.compile(r"Template style [0-9]{1,3}")
#: In half points, as Word counts.
SMALLEST_SIZE = 16


#: Where a picture may be placed from.
PICTURE_FROM = "page|margin|column|paragraph|character|line|leftMargin|rightMargin|insideMargin|outsideMargin|topMargin|bottomMargin"
PICTURE_AT = "left|right|center|inside|outside|top|bottom"


def allowed(name: str, attribute: str, value: str, among: dict[str, dict[str, str]]) -> bool:
    """Whether this may be said of how something looks: its name, what is said, and in what form."""
    form = among.get(name, {}).get(attribute)
    return form is not None and re.fullmatch(form, value) is not None


def hides(name: str, value: str | None) -> bool:
    """Whether this makes words hard or impossible to see: hidden, almost white, or too small to read."""
    if name in ("vanish", "webHidden", "specVanish"):
        return value not in ("0", "false", "off")
    if name == "color" and value and re.fullmatch(r"[0-9A-Fa-f]{6}", value):
        red, green, blue = (int(value[place:place + 2], 16) for place in (0, 2, 4))
        return 0.299 * red + 0.587 * green + 0.114 * blue >= 200
    return name in ("sz", "szCs") and bool(value) and value.isdecimal() and int(value) < SMALLEST_SIZE
