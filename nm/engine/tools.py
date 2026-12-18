"""The lead's tools: searching the library and reading it exactly (docs/03_design/part-07-engine.md, section 3).

A tool is a card of the part that does the work. The model reads the card's own purpose and fields, and is answered in plain text, so that the
words it may quote stand as they are. Whose matter it is, the model neither says nor sees.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from nm import records
from nm.authority_sources.cards import ACTS, H19, H20, JUDGMENTS
from nm.checks.cards import H50
from nm.shared.cards import Card, schema_of
from nm.shared.failures import Failure

#: What code puts in itself, and tells no model.
_OURS = ("account", "matter", "turn", "hold", "step", "expected_revision")


@dataclass(frozen=True)
class Answer:
    words: str
    #: The labels that this answer puts before the lead.
    labels: tuple[str, ...] = ()
    complete: bool = False
    status: str = "failed"
    edition: str | None = None
    coverage: tuple[tuple[str, str, str, int], ...] = ()
    gaps: tuple[str, ...] = ()


@dataclass(frozen=True)
class Tool:
    name: str
    card: Card
    task: str
    do: Callable[..., dict[str, Any]]
    #: What the advocate sees while it works.
    line: Callable[[dict[str, Any]], str]
    #: The card's answer, as the lead reads it.
    told: Callable[[dict[str, Any], dict[str, Any]], str]

    @property
    def offered(self) -> dict[str, str]:
        takes = {name: one for name, one in self.card.tasks[self.task].takes.items() if name not in _OURS}
        return {"name": self.name, "means": self.card.purpose, "takes": json.dumps(schema_of(takes), ensure_ascii=False)}


class Tools:
    def __init__(self, library: Any, calculations: Any = None):
        self._all = {one.name: one for one in (
            Tool("search_the_library", H19, "search", H19.uses("search", library.search), lambda asked: f"Searching the law: {asked['looking_for']}", _found),
            Tool("read_exactly", H20, "read", H20.uses("read", library.read), _reading, _read))}
        if calculations is not None:
            for task in H50.tasks:
                tool = Tool("calculate_" + task, H50, task, H50.uses(task, getattr(calculations, task)),
                            lambda _: "Checking the calculation", lambda _, result: f'[{result["label"]}] {result["words"]}')
                self._all[tool.name] = tool
        self.offered = [one.offered for one in self._all.values()]

    def line(self, name: str, given: str) -> str | None:
        """What the advocate is told of it; nothing, where what was asked cannot be read."""
        try:
            return self._all[name].line(_asked(given))
        except (KeyError, Failure) as error:
            if isinstance(error, Failure) and error.code != "handover.refused":
                raise
            return None

    def use(self, name: str, given: str, **whose: str) -> Answer:
        """What the tool answers. An asking that does not fit, and a library that cannot be read, are answers too: the lead is told, and goes on."""
        try:
            if name not in self._all:
                raise Failure("handover.refused", problem="there is no tool of that name", remedy=f"The tools are: {', '.join(self._all)}.")
            one, asked = self._all[name], _asked(given)
            scope = {name: value for name, value in whose.items() if name in one.card.tasks[one.task].takes}
            answer = one.do(**scope, **asked)
        except Failure as failure:
            if failure.code == "handover.refused":
                records.record_failure(failure, part="engine")
                return Answer(" ".join(part for part in ("This could not be done.", failure.field and f"{failure.field}:", f"{failure.problem}.",
                                                         failure.remedy) if part), status="refused",
                              gaps=(failure.problem or "request refused",))
            if failure.code == "library.unavailable":
                records.record_failure(failure, part="engine")
                return Answer("The library could not be read just now, so this was not looked up. That does not mean that the library holds nothing on it.")
            raise
        if one.card is H50:
            return Answer(one.told(asked, answer), (answer["label"],), True, "complete")
        shown = (*answer.get("acts", ()), *answer.get("judgments", ()), *answer.get("passages", ()))
        coverage = tuple((row["collection"], row["method"], row["status"], row["count"]) for row in answer.get("coverage") or ())
        if one.card is H19:
            status = "partial" if answer["not_searched"] or any(row[2] in ("failed", "partial", "missing") for row in coverage) else "complete"
        elif answer.get("historical"):
            status = "historical"
        else:
            status = "complete" if shown else "missing"
        return Answer(one.told(asked, answer), tuple(passage["label"] for passage in shown), status == "complete",
                      status, answer["library"], coverage, tuple(answer.get("not_searched") or ()))


def _asked(given: str) -> dict[str, Any]:
    """What the model filled in, without what it left out. Whose matter it is can only come from code."""
    try:
        asked = json.loads(given)
    except ValueError as error:
        raise Failure("handover.refused", problem="what was given is not JSON", remedy="Ask again.") from error
    if not isinstance(asked, dict) or set(asked) & set(_OURS):
        raise Failure("handover.refused", problem="what was given is not the tool's own fields", remedy="Ask again, with those fields only.")
    return {name: value for name, value in asked.items() if value is not None}


def _reading(asked: dict[str, Any]) -> str:
    if asked.get("act"):
        return f"Reading the law: {asked['act']}, {asked.get('provision', '')}".rstrip(", ")
    return f"Reading the judgment: {asked['judgment']}" if asked.get("judgment") else "Reading more around a passage it found"


def _passage(one: dict[str, Any]) -> str:
    version = f" ({one['version']})" if one.get("version") else ""
    part = "" if one.get("whole", True) else "\n(This is a part of it. Read it exactly for the whole.)"
    return f"[{one['label']}] {one['points_to']}{version}:\n{one['words']}{part}"


def _found(asked: dict[str, Any], answer: dict[str, Any]) -> str:
    def parts() -> Iterator[str]:
        for kind, passages in ((ACTS, answer["acts"]), (JUDGMENTS, answer["judgments"])):
            if asked.get("kind") in (None, kind):
                failed = any(name.startswith(kind + ",") for name in answer["not_searched"])
                yield (f"From the {kind}, the nearest first:" if passages else
                       f"From the {kind}: no usable result, search incomplete." if failed else f"From the {kind}: nothing was found in this search.")
                yield from map(_passage, passages)
        if answer["not_searched"]:
            yield f"This could not be searched just now, so what is there is not known: {'; '.join(answer['not_searched'])}."
        for row in answer.get("coverage") or ():
            yield f"{row['collection']}, {row['method']}: {row['status']} ({row['count']} distinct sources)."
        yield f"Library edition {answer['library']}."
        yield from answer.get("about") or ()
    return "\n\n".join(parts())


def _read(_: dict[str, Any], answer: dict[str, Any]) -> str:
    near = [f"What comes near it: {'; '.join(answer['near'])}."] if answer["near"] else []
    return "\n\n".join([*map(_passage, answer["passages"]), *(one for one in answer["about"] if one), *near,
                       f"Library edition {answer['library']}."])
