"""The library's tools as every agent reads them (Revamped build plan R4.3; D496 (1)-(2), D498 (3), D499; 9 Dec 2026).

The eight tools of nm/engine/library.py, offered to every agent - the lead and each search agent - as the provider's own tools under
the names and descriptions the owner approved (instructions.LIBRARY_TOOLS), and each result put into text in the approved words:
each passage under its label with what it is, then its held words; a later court's recorded treatment of a judgment in that
judgment's own words under its own label (D468); each of the library's notes in its sentence; whether more results are held.

Code runs each request exactly as asked and adds nothing of its own: a page is the library's PAGE (D489) and the agent turns
pages. A request the library cannot run as asked (library.Refused) is told back in one sentence so that the agent can ask again;
the held law out of reach (library.LawUnavailable) is raised to the caller, whose turn pauses with its work kept (D490).

show() is also how a passage an agent hands back is put before the lead (D499), from what that agent was shown (merge()).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace

from nm.engine import instructions as words
from nm.engine.library import (
    JUDGMENT,
    PAGE,
    PROVISION,
    CitingEvidence,
    Piece,
    Refused,
    Result,
    Shown,
    Treatment,
    position_order,
)
from nm.shared.model_port import ToolDefinition

#: The lists a search gives, each under its heading, and what each kind is called in a note.
KINDS = {PROVISION: "Acts", JUDGMENT: "judgments"}
HEADINGS = {PROVISION: words.FROM_ACTS, JUDGMENT: words.FROM_JUDGMENTS}
SEARCHES = ("search_by_meaning", "search_by_words")


@dataclass(frozen=True)
class Read:
    """One request's result: its text for the agent, and every provision and judgment the text shows (those it shows inside
    another, as a later court's words about a judgment, included)."""

    text: str
    shown: tuple[Shown, ...] = ()


class LibraryTools:
    """The turn's Library as the agents read it. Holds nothing of its own, so the lead and every search agent share one."""

    def __init__(self, library):
        self.library = library
        self.definitions = tuple(ToolDefinition(name, tool["description"], tool["parameters"])
                                 for name, tool in words.LIBRARY_TOOLS.items())

    def run(self, name, arguments) -> str:
        """The request's result as text (the lead's reads, D496 (1))."""
        return self.read(name, arguments).text

    def read(self, name, arguments) -> Read:
        """One request, run exactly as asked."""
        asked = dict(arguments)
        page = asked.get("page", 1)
        if type(page) is not int or page < 1:
            return Read(words.CANNOT_RUN.format(reason=words.PAGE_FROM_ONE))
        skip, library = (page - 1) * PAGE, self.library
        try:
            if name == "search_by_meaning":
                result = library.meaning(asked["text"], where=asked["where"], acts=tuple(asked["acts"]), count=PAGE, skip=skip)
            elif name == "search_by_words":
                result = library.words(asked["words"], phrase=asked["phrase"], where=asked["where"], acts=tuple(asked["acts"]),
                                       count=PAGE, skip=skip)
            elif name == "read_provision":
                result = library.provision(asked["act"], asked["number"])
            elif name == "read_act_contents":
                result = library.contents(asked["act"])
            elif name == "read_judgment":
                result = library.judgment(asked["label"], paragraph=_given(asked["paragraph"]), around=asked["around"])
            elif name == "find_judgment":
                result = library.find_judgment(citation=_given(asked["citation"]), name=_given(asked["name"]))
            elif name == "read_referred_provisions":
                result = library.referred(asked["label"])
            elif name == "find_citing_judgments":
                result = library.citing_judgments(asked["label"], count=PAGE, skip=skip)
            else:
                raise ValueError(f"Not one of the library's tools: {name}")
        except Refused as exc:
            return Read(words.CANNOT_RUN.format(reason=str(exc).rstrip(".")))
        target = asked.get("label") if name == "find_citing_judgments" else None
        return Read(render(result, page=page, target=target), tuple(_every(result.shown)))


def _given(value):
    """A field the agent may leave out: null, or empty words, is not given."""
    return value if isinstance(value, str) and value.strip() else None


def _every(shown):
    for item in shown:
        yield from under_labels(item)


# ---------------------------------------------------------------------------------------------------------------- the words


def render(result: Result, *, page: int = 1, target: str | None = None) -> str:
    """A tool's result in the approved words (D499)."""
    parts = []
    for contents in result.contents:
        lines = [words.CONTENTS.format(title=contents.title)]
        if contents.mark:
            lines.append(words.MARKED.format(mark=contents.mark))
        lines += [f"{number}: {heading}" if heading else number for number, heading in contents.entries]
        parts.append("\n".join(lines))
    searched = result.tool in ("meaning", "words")
    for kind in (PROVISION, JUDGMENT):
        shown = [item for item in result.shown if item.kind == kind]
        if shown and searched:
            parts.append(HEADINGS[kind])
        parts += [show(item, target=target) for item in shown]
        if kind in result.more:
            parts.append(words.MORE.format(kind=KINDS[kind], page=page + 1))
    parts += [note(each.code, each.facts) for each in result.notes]
    return "\n\n".join(parts)


def show(item: Shown, *, target: str | None = None) -> str:
    """One provision or judgment under its label: what it is, the library's mark, its held words (a judgment's under each
    paragraph's name), and any later court's recorded treatment of it in that court's own words."""
    if item.kind == PROVISION:
        lines = [words.PROVISION_HEAD.format(label=item.label, title=item.title, locator=item.locator) if item.locator
                 else f"[{item.label}] {item.title}"]
    else:
        named = [part for part in (item.title, item.court, item.year, item.citation) if part]
        lines = [f"[{item.label}] {', '.join(named)}"]
    if item.mark:
        lines.append(words.MARKED.format(mark=item.mark))
    if item.citing is not None:
        if item.citing.decided_on:
            lines.append(words.DECIDED.format(date=item.citing.decided_on))
        lines.append(words.CITES_IT.format(target=target))
    if item.kind == JUDGMENT and not item.pieces:
        lines.append(words.FOUND_ONLY.format(count=item.paragraphs))
    named_place = None
    for piece in item.pieces:
        if item.kind == JUDGMENT and piece.place and piece.place != named_place:
            lines.append(_place(piece.place))
            named_place = piece.place
        lines.append(piece.text)
    if item.found_more:
        lines.append(words.FOUND_MORE.format(count=item.found_more))
    for treatment in item.adverse_treatments:
        lines += [words.TREATMENT.format(verb=treatment.verb), show(treatment.source)]
    for treatment in (item.citing.treatments if item.citing is not None else ()):
        lines += [words.CITING_TREATMENT.format(target=target, verb=treatment.verb), show(treatment.source)]
    return "\n".join(lines)


def _place(place, *, heading=True):
    """A judgment passage's name as a heading ("Paragraph 14:", "Opening of the judgment:") or within a sentence."""
    named = words.PARAGRAPH.format(place=place) if place[:1].isdigit() else place[:1].upper() + place[1:] + ":"
    return named if heading else named[:1].lower() + named[1:-1]


def note(code, facts) -> str:
    """One of the library's notes in its sentence (D499)."""
    facts = dict(facts)
    if code == "nothing_found" and facts.get("kind") == "citing_judgments":
        code = "nothing_more_cites" if facts.get("skip") else "nothing_cites"
    elif code == "case_not_held" and "name" in facts:
        code = "case_not_held_by_name"
    if "kind" in facts:
        facts["kind"] = KINDS.get(facts["kind"], facts["kind"])
    if code == "cases_unchecked":
        facts["value"] = facts.get("citation", facts.get("name"))
    elif code == "provision_ambiguous":
        facts["readings"] = ", ".join(facts["readings"])
    elif code == "paragraph_in_part":
        facts["place"] = _place(facts["paragraph"], heading=False)
    return words.NOTE_WORDS[code].format(**facts)


# ---------------------------------------------------------------------------------------------------------------- what an agent saw


def under_labels(item: Shown):
    """Each provision or judgment an item puts before an agent under its own label - the item, and each later court's judgment
    shown with it, which show() gives under its own label with its treating words. One walk for what a read shows (Read.shown)
    and for what a hand-back puts before the lead (D510 (3))."""
    yield item
    for treatment in item.adverse_treatments:
        yield from under_labels(treatment.source)
    for treatment in (item.citing.treatments if item.citing is not None else ()):
        yield from under_labels(treatment.source)


def merge(seen: Shown | None, item: Shown) -> Shown:
    """One label as an agent has been shown it so far: every piece given to it under the label, in the library's order, and
    every later court's treatment it was shown; what a single page said of it (how many more paragraphs it found, which
    judgment it cites) is left with that page."""
    item = replace(item, found_more=0, citing=None)
    if seen is None:
        return item
    pieces = {piece.position: piece for piece in (*seen.pieces, *item.pieces)}
    treatments = {(each.verb, each.source.label): each for each in (*seen.adverse_treatments, *item.adverse_treatments)}
    return replace(seen, pieces=tuple(sorted(pieces.values(), key=lambda piece: (position_order(piece.position), piece.part))),
                   adverse_treatments=tuple(treatments.values()), paragraphs=max(seen.paragraphs, item.paragraphs))


def to_json(item: Shown) -> str:
    return json.dumps(asdict(item), ensure_ascii=False, sort_keys=True)


def from_json(text: str) -> Shown:
    return _shown(json.loads(text))


def _shown(data):
    data = dict(data)
    data["pieces"] = tuple(Piece(**piece) for piece in data["pieces"])
    data["adverse_treatments"] = tuple(Treatment(each["verb"], _shown(each["source"])) for each in data["adverse_treatments"])
    citing = data.get("citing")
    data["citing"] = None if citing is None else CitingEvidence(
        citing["decided_on"], citing["treatment_checked"],
        tuple(Treatment(each["verb"], _shown(each["source"])) for each in citing["treatments"]))
    return Shown(**data)
