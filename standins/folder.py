"""Offline synthetic folder demonstration; no model provider is called."""
from nm.engine import FolderAssessor
from nm.shared.folder_style import DIRECTIONS, HEADINGS

POLICY = "scripted-folder-1"


def propose(*, source, **_):
    text = source.casefold()
    headings = [value for _, value in sorted((text.index(heading.casefold()), heading)
                                             for heading in HEADINGS if heading.casefold() in text)]
    directions = [direction for direction in DIRECTIONS if direction.casefold() in text]
    style = {}
    if headings:
        style["headings"] = headings
    if directions:
        style["directions"] = directions
    for field, values in (("tone", ("Formal", "Plain", "Collegial")), ("detail", ("Concise", "Detailed")),
                          ("font", ("Serif", "Sans serif"))):
        if value := next((choice for choice in values if choice.casefold() in text), None):
            style[field] = value
    return {"style": style, "model": "scripted-folder-proposer"}


def inspect(*, source, style, **_):
    # The stand-in verifies the admitted generic terms independently; actual
    # semantic assessment of arbitrary instructions needs qualified models.
    abstract = all(text.casefold() in source.casefold() for values in (style.get("headings", []), style.get("directions", [])) for text in values)
    abstract &= all(heading in HEADINGS for heading in style.get("headings", []))
    abstract &= all(direction in DIRECTIONS for direction in style.get("directions", []))
    return {"approved": bool(abstract), "model": "scripted-folder-reviewer"}


def assessor():
    return FolderAssessor(propose, inspect, policy=POLICY)
