"""Puts a file of questions through NM's own search, and counts how often the right law comes back.

    python -m tools.try_the_search QUESTIONS [--library FOLDER] [--data FOLDER] [--kept-aside] [--today | --steps] [--set NAME=VALUE]

QUESTIONS has one question on a line:

    {"id": "q1", "set": "by hand", "asked": "...", "states": ["Telangana"], "right": [{"judgment": "case id"}, {"act": "act id", "provision": "138"}],
     "hide": "case id", "kept_aside": false}

`right` names the law that answers the question, and the best placed of several counts. `hide` names the judgment that the question was made from: no
search for that question may show it. `states`, `hide` and `kept_aside` can be missing. Questions that are kept aside are counted only with --kept-aside,
and then by themselves.

A judgment's place is counted within its court's part of the page, and a provision's among the provisions. Where no right answer is on the page, the
pages are turned to the last one, so that what is found too late is told from what is not found at all. The time and the characters are the first page's.

`--today` counts the page of results as it was before CR-27, and `--steps` counts that one and each change to it, one after the other. `--set` changes one
setting of the page (nm/authority_sources/page.py), and can be given several times: --set places=5 --set by_words=false.

The questions go through the same code that answers the lead. It uses no AI but the library's own small model of meanings, opens no matter, and writes
nothing. `--library` and `--data` are the worker's own (nm/worker.py): from the data folder it reads only the sealed records of the library's indexes.
What it prints has no words of a question.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import statistics
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from nm.authority_sources import Library
from nm.authority_sources.cards import H19
from nm.authority_sources.courts import STATES
from nm.authority_sources.library import SEALED, approved_edition
from nm.authority_sources.page import STEPS, TODAY, Page
from nm.engine.tools import Tools
from nm.shared import identifiers
from nm.shared.cards import first_problem, group, many, one_of, optional, required, words, yes_or_no
from nm.shared.failures import ROOT
from nm.shared.place import USUAL

#: The first places that are counted.
FIRST = (1, 3, 5, 10)

LINE = {
    "id": required(words(), "the question's own name"),
    "set": required(words(), "the questions it is counted with"),
    "asked": required(words(), "what is looked for"),
    "states": optional(many(one_of(*STATES)), "the States whose courts matter to it"),
    "right": required(many(group(judgment=optional(words(), "a judgment, as the library names it"), act=optional(words(), "an Act, as the library names it"),
                                 provision=optional(words(), "with an Act: its provision, as the library numbers it"))), "the law that answers it"),
    "hide": optional(words(), "a judgment that no search for it may show"),
    "kept_aside": optional(yes_or_no(), "whether it is counted only when that is asked for"),
}


class Labels:
    """Stands where the matter store stands, for a question belongs to no matter: it gives the library its labels, and knows what each is for."""

    def __init__(self) -> None:
        self.document: dict[str, str] = {}
        self._numbers: dict[str, int] = {}

    def begin(self) -> None:
        """The next question, which is another matter."""
        self.document.clear()
        self._numbers.clear()

    def give_out(self, *, passages: list[dict[str, Any]], **_: Any) -> dict[str, Any]:
        given = []
        for one in passages:
            number = self._numbers.setdefault(one["document"], len(self._numbers) + 1)
            label = f"{one['kind']}{number}" + (f".{one['place']}" if one["place"] else "")
            self.document[label] = one["document"]
            given.append({"label": label, "words": one["words"]})
        return {"given": given}

    @staticmethod
    def supplied_current(**_: Any) -> dict[str, Any]:
        return {"passages": []}

    @staticmethod
    def admit_supplied(**_: Any) -> dict[str, Any]:
        raise NotImplementedError("a question has no papers")


@dataclass
class Figures:
    """What is counted for one set of questions."""
    #: For each question, the page that has a right answer first, and where the best placed one stands on it; or None, where none was found.
    places: list[tuple[int, int] | None] = field(default_factory=list)
    took: list[float] = field(default_factory=list)
    given: list[int] = field(default_factory=list)


def questions_in(file: Path) -> list[dict[str, Any]]:
    """The questions of a file. A line that is none is refused by its number, and nothing is counted: a figure over some of them would mislead."""
    found: list[dict[str, Any]] = []
    for number, line in enumerate(file.read_text(encoding="utf-8-sig").split("\n"), 1):
        if not line.strip():
            continue
        try:
            one = json.loads(line)
        except ValueError:
            one = None
        if wrong := "it is not JSON" if one is None else _wrong(one, {other["id"] for other in found}):
            raise SystemExit(f"Line {number} of the questions cannot be used: {wrong}. Nothing was counted.")
        found.append(one)
    return found


def _wrong(one: Any, known: set[str]) -> str | None:
    if problem := first_problem(LINE, one):
        return ": ".join(filter(None, problem))
    named = [{name for name, value in answer.items() if value is not None} for answer in one["right"]]
    if not named or any(names not in ({"judgment"}, {"act", "provision"}) for names in named):
        return "right: each is a judgment, or an Act with its provision, and there is at least one"
    if not one["asked"].strip():
        return "asked: it is empty"
    if one["id"] in known:
        return "id: another question has the same"
    if one.get("hide") and all(answer.get("judgment") == one["hide"] for answer in one["right"]):
        return "hide: it is the only right answer"
    return None


def page_set(settings: list[str], page: Page) -> Page:
    """A page of results with what was set on the command line."""
    for one in settings:
        name, _, written = one.partition("=")
        try:
            value = json.loads(written)
        except ValueError:
            value = None
        if name not in (known := [each.name for each in dataclasses.fields(Page)]):
            raise SystemExit(f"There is no setting {name!r}. The settings are: {', '.join(known)}.")
        if type(value) is not type(getattr(page, name)):
            raise SystemExit(f"{name} is now {json.dumps(getattr(page, name))}. Give a value of the same kind.")
        page = dataclasses.replace(page, **{name: value})
    return page


def ask(questions: list[dict[str, Any]], library: Library, labels: Labels) -> tuple[dict[str, Figures], dict[str, list[str]]]:
    """Each question asked as the lead asks, and what is counted of the pages that came back; and which questions there is something to say of."""
    pages: list[dict[str, Any]] = []

    def search(**asked: Any) -> dict[str, Any]:
        pages.append(library.search(**asked))
        return pages[-1]
    tools = Tools(SimpleNamespace(search=H19.provides("search", search), read=library.read))
    account, matter = identifiers.new("user"), identifiers.new("matter")
    sets: dict[str, Figures] = {}
    said: dict[str, list[str]] = {}
    for one in questions:
        pages.clear()
        labels.begin()
        library.hidden = frozenset(filter(None, [one.get("hide")]))
        asked = {"looking_for": one["asked"], **({"states": one["states"]} if one.get("states") else {})}
        began = time.perf_counter()
        answer = tools.use("search_the_library", json.dumps(asked), account=account, matter=matter)
        took = time.perf_counter() - began
        if not pages and answer.status != "refused":
            raise SystemExit("The library could not be searched, so nothing was counted. The reason is above.")
        if answer.status != "complete":
            said.setdefault("Not searched in every way" if pages else "Refused by the search, and counted as not found", []).append(one["id"])
        if not any(library.holds(**right) for right in one["right"]):
            said.setdefault("Not to be found, because the library holds none of the right answers", []).append(one["id"])
        place = _place(one["right"], pages[0], library, labels) if pages else None
        while place is None and pages and pages[-1]["more"]:
            search(account=account, matter=matter, **asked, page=pages[-1]["page"] + 1)
            place = _place(one["right"], pages[-1], library, labels)
        figures = sets.setdefault(one["set"], Figures())
        figures.places.append(place and (pages[-1]["page"], place))
        figures.took.append(took)
        figures.given.append(len(answer.words))
    return sets, said


def _place(right: list[dict[str, Any]], page: dict[str, Any], library: Library, labels: Labels) -> int | None:
    """Where on this page the best placed right answer stands: a judgment among those of its court's part, a provision among the provisions, with those
    that only the judgments cite after the others."""
    judged: dict[str, list[str]] = {}
    for one in page["judgments"]:
        judged.setdefault(one["part"], []).append(labels.document[one["label"]])
    provisions = [library.provision_of(labels.document[one["label"]]) for one in [*page["acts"], *page["cited"]]]
    wanted = [(judged.values(), one["judgment"]) if one.get("judgment") else ([provisions], (one["act"], one["provision"])) for one in right]
    return min((listed.index(one) + 1 for lists, one in wanted for listed in lists if one in listed), default=None)


def table(sets: dict[str, Figures]) -> str:
    """One line for each set, and one for all of them where there are several."""
    everything = Figures(*(sum((getattr(one, name) for one in sets.values()), []) for name in ("places", "took", "given")))
    heads = ["set", "questions", *(f"in first {most}" for most in FIRST), "on the page", "on a later one", "not found",
             "seconds, middle", "nine in ten at most", "characters"]
    rows = [heads]
    for name, one in [*sets.items(), *([("all", everything)] if len(sets) > 1 else [])]:
        found = [place for place in one.places if place is not None]
        placed = [place for page, place in found if page == 1]
        rows.append([name, len(one.places), *(sum(place <= most for place in placed) for most in FIRST), len(placed), len(found) - len(placed),
                     len(one.places) - len(found),
                     f"{statistics.median(one.took):.2f}", f"{sorted(one.took)[(len(one.took) * 9 - 1) // 10]:.2f}", f"{statistics.mean(one.given):,.0f}"])
    wide = [max(len(str(row[at])) for row in rows) for at in range(len(heads))]
    return "\n".join("  ".join([str(row[0]).ljust(wide[0]), *(str(one).rjust(size) for one, size in zip(row[1:], wide[1:]))]) for row in rows)


def _opened(labels: Labels, place: Path, data: Path) -> Library:
    """The library as the worker opens it."""
    sealed = data / SEALED if (data / SEALED).is_dir() else None
    return Library(labels, place, lineage=sealed, expected_edition=approved_edition(sealed or place / ".nm" / "retrieval"))


def main(given: list[str], opened: Callable[[Labels], Library] | None = None) -> None:
    """`opened` is given where a test has a library of its own."""
    parser = argparse.ArgumentParser(prog="python -m tools.try_the_search", description="Counts how often NM's own search brings back the right law.")
    parser.add_argument("questions", type=Path, help="the file of questions, one on a line")
    parser.add_argument("--library", type=Path, default=ROOT, help="the folder that holds legal_database")
    parser.add_argument("--data", type=Path, default=USUAL, help="the data folder that holds the sealed records of the library's indexes")
    parser.add_argument("--kept-aside", action="store_true", help="only the questions that are kept aside")
    start = parser.add_mutually_exclusive_group()
    start.add_argument("--today", action="store_true", help="the page of results as it was before CR-27")
    start.add_argument("--steps", action="store_true", help="that page, and then each change to it, one after the other")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="one setting of the page of results")
    asked = parser.parse_args(given)
    steps = [(said, page_set(asked.set, page)) for said, page in (STEPS if asked.steps else [("", TODAY if asked.today else Page())])]
    questions = questions_in(asked.questions)
    chosen = [one for one in questions if bool(one.get("kept_aside")) == asked.kept_aside]
    if not chosen:
        raise SystemExit("There is no question to ask" + (": every one is kept aside. Ask for those with --kept-aside." if questions and not asked.kept_aside else "."))
    labels = Labels()
    library = opened(labels) if opened else _opened(labels, asked.library, asked.data)
    if opened is None:
        print("Every file of the library is checked first. That takes some minutes.", flush=True)
    library.verify_now()
    if library.current_edition() is None:
        raise SystemExit("This library is not one that the owner has approved, or its records are not in the data folder. Nothing was counted.")
    print(f"Library edition {library.current_edition()}.")
    if asked.kept_aside:
        print("Only the questions that are kept aside.")
    elif aside := len(questions) - len(chosen):
        print(f"Kept aside, and not asked: {aside}.")
    before: dict[str, Any] = {}
    for name, page in steps:
        library.page, settings = page, dataclasses.asdict(page)
        sets, said = ask(chosen, library, labels)
        changed = {one: value for one, value in settings.items() if one not in before or before[one] != value}
        print("", *([f"{name[0].upper()}{name[1:]}."] if name else []),
              "Page of results: " + (", ".join(f"{one}={json.dumps(value)}" for one, value in changed.items()) or "as before") + ".",
              "", table(sets), *([""] if said else []), *(f"{what}: {len(which)} ({', '.join(which[:20])}{', …' if len(which) > 20 else ''})."
                                                          for what, which in said.items()), sep="\n", flush=True)
        before = settings


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
