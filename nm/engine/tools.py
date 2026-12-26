"""The lead's tools: searching the library and reading it exactly (docs/03_design/part-07-engine.md, section 3).

A tool is a card of the part that does the work. The model reads the card's own purpose and fields, and is answered in plain text, so that the
words it may quote stand as they are. Whose matter it is, the model neither says nor sees.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Container, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from functools import partial
from itertools import groupby
from typing import Any

from nm import records
from nm.authority_sources.cards import (ACTS, BY_NAMES, FAILED, H19, H20, H22, H95, HOLDINGS, IN_FRONT, IN_FULL, JUDGMENTS, NONE_OF_THESE_YEARS, NOT_HELD,
                                        NOT_REACHED, ONE_LINE, REFUSED, SEARCHED, each_thing)
from nm.checks.cards import H50
from nm.engine.cards import H96
from nm.matter_store.cards import H45, H90, H91, H92, H97
from nm.shared import labels
from nm.shared.cards import Card, first_problem, schema_of
from nm.shared.failures import Failure
from nm.shared.projection import THE_LIST, days_as_kept
from nm.shared.web_discovery import LIMITATION

#: The status of a request that was not taken up, because the words it was asked for from have changed since (CR-06).
HANDED_BACK = "handed back"
#: The status of what was not shown or kept now, for another reason, and can be asked for again (CR-07, CR-08, CR-12).
PUT_OFF = "put off"

#: What the lead is told where the library could not be read.
NOT_READ = "the library could not be read just now, so this was not looked up. That does not mean that the library holds nothing on it."
#: CR-24: what the reader is told where its list says of nothing what to look for in the library.
NOTHING_LISTED = "Your list says of nothing what to look for in the library, so nothing was looked for there."

#: What code puts in itself, and tells no model.
_OURS = ("account", "matter", "turn", "hold", "step", "expected_revision", "instructions", "models", "rehearsal", "has")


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
    #: What each passage it gave is, by the library's own name for it, after the judgment itself where only others' words on it were asked for; and the
    #: names the library offered for one that it did not find.
    passages: tuple[str, ...] = ()
    near: tuple[str, ...] = ()
    #: What the advocate now has of NM's, shown while the lead works (CR-07, CR-08).
    shown: tuple[str, ...] = ()
    #: What the library says of the date of each passage of its law that this gave, by its label; and what NM's own checks objected to in what was to
    #: be shown or put on the board, by the check and the words it is about (CR-19).
    versions: tuple[tuple[str, str | None], ...] = ()
    objected: tuple[tuple[str, str], ...] = ()
    #: The passages of held law that it gave with all their words, by their labels; and each court whose judgments were asked for, with what became of
    #: it, the first and the last year of what was searched, since or until when it serves the State, and whether it only persuades (CR-27).
    whole: tuple[str, ...] = ()
    courts: tuple[tuple[str, str, int | None, int | None, str | None, bool], ...] = ()
    #: Where one request looked for several things (CR-20): each as a request of its own, with what it came to. All that they gave together stands above.
    things: tuple[tuple[str, Answer], ...] = ()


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
    #: What the lead is told it is for, where its card has more than one tool; otherwise the card's own purpose.
    means: str | None = None

    @property
    def offered(self) -> dict[str, str]:
        takes = {name: one for name, one in self.card.tasks[self.task].takes.items() if name not in _OURS}
        return {"name": self.name, "means": self.means or self.card.purpose, "takes": json.dumps(schema_of(takes), ensure_ascii=False)}


class Tools:
    def __init__(self, library: Any, calculations: Any = None, translations: Any = None):
        self._all = {one.name: one for one in (
            Tool("search_the_library", H19, "search", H19.uses("search", library.search), _searching, _found),
            Tool("read_exactly", H20, "read", H20.uses("read", library.read), _reading, _read))}
        if hasattr(library, "later"):
            # CR-22: a tool of its own, so that no reading of what others said of a judgment counts as a reading of the judgment.
            self._all["read_later_courts"] = Tool("read_later_courts", H95, "later", H95.uses("later", library.later), lambda asked: (
                ": ".join(filter(None, ("Reading what later courts said", asked.get("judgment"))))), _later)
        if hasattr(library, "admit"):
            self._all["admit_supplied_law"] = Tool("admit_supplied_law", H22, "admit", H22.uses("admit", library.admit),
                                                   lambda _: "Checking the supplied instrument", _admitted)
        if calculations is not None:
            for task in H50.tasks:
                tool = Tool("calculate_" + task, H50, task, H50.uses(task, getattr(calculations, task)),
                            lambda _: "Checking the calculation", lambda _, result: f'[{result["label"]}] {result["words"]}')
                self._all[tool.name] = tool
        if translations is not None and hasattr(translations, "reread_translation"):
            self._all["reread_translation"] = Tool("reread_translation", H45, "reread_translation",
                H45.uses("reread_translation", translations.reread_translation),
                lambda asked: "Re-reading the translation at " + asked["label"], _rendering)
        if translations is not None and hasattr(translations, "put_on_board"):
            # DR-047: the board filled in steps while the lead works. The reader reads what was put; it puts nothing.
            self._all["put_on_board"] = Tool("put_on_board", H90, "put_on_board", H90.uses("put_on_board", translations.put_on_board),
                                             lambda asked: "Updating the matter board", _put)
        if translations is not None and hasattr(translations, "show_understanding"):
            # CR-07 and CR-08: what the advocate is shown and asked while the lead works.
            for task, line in (("show_understanding", "Setting out what it has understood"), ("ask_while_working", "Putting questions to you")):
                self._all[task] = Tool(task, H91, task, H91.uses(task, getattr(translations, task)), lambda _, line=line: line, _on_the_page, H91.tasks[task].does)
        if translations is not None and hasattr(translations, "keep_account"):
            # CR-12: only the lead writes in the account of the issues.
            self._all["keep_account"] = Tool("keep_account", H92, "keep_account", H92.uses("keep_account", translations.keep_account),
                                             lambda _: "Noting where each issue stands", _accounted, H92.tasks["keep_account"].does)
        if translations is not None and hasattr(translations, "list_papers"):
            # CR-28: what the files hold, which only the lead says. It is offered always, so that the beginning of each of its calls stays the same.
            self._all["list_papers"] = Tool("list_papers", H97, "list_papers", H97.uses("list_papers", translations.list_papers),
                                            lambda _: "Listing the papers", _in_the_list, H97.tasks["list_papers"].does)
        self.offered = [one.offered for one in self._all.values()]
        # What is shown, asked, noted or put on the board belongs to the advocate's own work. A comparison after the library has changed says
        # only what has changed (FR-83).
        self.compare_offered = [one.offered for one in self._all.values() if one.card not in (H90, H91, H92, H97)]
        # A later reading (CR-17) goes by the matter as it stood, so it changes nothing that the advocate's next message may be working with.
        self.later_offered = [one.offered for one in self._all.values() if one.card not in (H45, H90, H91, H92, H97)]
        self.review_offered = [one.offered for one in self._all.values() if one.card not in (H22, H45, H90, H91, H92, H97)]
        # CR-24: only a reader that comes to the response after its own list has this one, beside all that a reader has. Code tells it by what the response
        # rests on, which goes with every request of such a reader.
        self._list = Tool(THE_LIST, H96, "look_for", H96.uses("look_for", H96.provides("look_for", partial(_look_for, self._all["search_the_library"].do))),
                          lambda _: "Looking for what the answer needs", _found)
        self.list_offered = [self._list.offered, *self.review_offered]

    def line(self, name: str, given: str) -> str | None:
        """What the advocate is told of it; nothing, where what was asked cannot be read."""
        try:
            return self._all[name].line(_asked(given))
        except (KeyError, Failure) as error:
            if isinstance(error, Failure) and error.code != "handover.refused":
                raise
            return None

    def to_show(self, name: str, given: str) -> tuple[str, str, list[dict[str, str]]] | None:
        """What a request would put before the advocate at once (H91): what it says, what it asks, and the lines of the sources that both rest on
        (CR-40). None, where it would show nothing, or cannot be read: the lead is told that when the tool is used."""
        if name not in self._all or self._all[name].card is not H91:
            return None
        try:
            asked = _asked(given)
        except Failure as error:
            if error.code != "handover.refused":
                raise
            return None
        if first_problem({name: one for name, one in H91.tasks[self._all[name].task].takes.items() if name not in _OURS}, asked):
            return None
        words, asks = asked.get("words") or "", "\n\n".join(one[part] for one in asked.get("questions") or [] for part in ("question", "why"))
        return (words, asks, asked.get("lines") or []) if words or asks else None

    def use(self, name: str, given: str, *, told: Callable[[dict[str, Any], dict[str, Any]], str] | None = None, **whose: Any) -> Answer:
        """What the tool answers. An asking that does not fit, and a library that cannot be read, are answers too: the lead is told, and goes on.
        `told` puts the answer in other words than the tool's own."""
        diagnostic = {key: whose[key] for key in ("account", "matter", "step") if key in whose}
        if "turn" in whose:
            diagnostic["belongs_to"] = whose["turn"]
        if name == "search_the_web":
            records.record_failure(Failure("gateway.not_allowed", kind="WebDiscoveryDisabled"), part="engine", **diagnostic)
            return Answer(LIMITATION, status="refused", gaps=("external discovery unavailable",))
        try:
            known = {THE_LIST: self._list, **self._all} if "rests_on" in whose else self._all
            if name not in known:
                raise Failure("handover.refused", problem="there is no tool of that name", remedy=f"The tools are: {', '.join(known)}.")
            one, asked = known[name], _asked(given)
            scope = {name: value for name, value in whose.items() if name in one.card.tasks[one.task].takes}
            answer = one.do(**scope, **asked)
        except Failure as failure:
            if failure.code == "handover.refused":
                records.record_failure(failure, part="engine", **diagnostic)
                said = _refusal(field=failure.field, problem=failure.problem, remedy=failure.remedy)
                return Answer(said[0].upper() + said[1:], status="refused", gaps=(failure.problem or "request refused",), near=failure.near)
            if failure.code == "library.unavailable":
                records.record_failure(failure, part="engine", **diagnostic)
                return Answer(NOT_READ[0].upper() + NOT_READ[1:])
            if failure.code in ("paper.unreadable_now", "upload.unchecked", "upload.malware", "paper.kind_not_read"):
                records.record_failure(failure, part="engine", **diagnostic)
                if name == "reread_translation":
                    return Answer("This original could not be re-read using a qualified route. Keep the previous rendering and unresolved points.",
                                  status="unresolved", gaps=("translation rereading unavailable",))
                return Answer("This could not be done. An original named here could not be read well enough to be used as exact evidence.",
                              status="refused", gaps=("an original could not be read well enough",))
            raise
        if one.card is H45:
            return Answer(one.told(asked, answer), (answer["label"],), True, "complete")
        if one.card is H90:
            return (Answer("Nothing was put on the board. " + answer["wrong"], status="refused", gaps=("the entry did not pass NM's checks",),
                           objected=tuple((found["check"], found["about"]) for found in answer.get("checks") or ()))
                    if answer.get("wrong") else Answer(one.told(asked, answer), (), True, "complete"))
        if one.card is H91:
            if answer["saved"] != "yes":
                return Answer("Nothing was shown, because the advocate has written since. Read that first, and then show or ask what still fits.",
                              status=PUT_OFF)
            return Answer(one.told(asked, answer), (), True, "complete", shown=tuple(answer["shown"]))
        if one.card in (H92, H97):
            return Answer(one.told(asked, answer), (), True, "complete") if answer["saved"] == "yes" else Answer("Nothing was kept.", status=PUT_OFF)
        if one.card is H50:
            return Answer(one.told(asked, answer), (answer["label"],), True, "complete")
        if one.card is H22:
            passages = answer["passages"]
            return Answer(one.told(asked, answer), tuple(passage["label"] for passage in passages), bool(passages),
                          "complete" if passages else "unresolved")
        if one.card is H19:
            return _searched(asked, answer)
        if one.card is H96:
            return _searched(_in_one_request(asked), _beside_the_leads(answer["found"], whose)) if answer.get("found") else Answer(NOTHING_LISTED, status="missing")
        shown = (*answer.get("passages", ()), *([answer["opening"]] if answer.get("opening") else ()))
        if answer.get("historical"):
            status = "historical"
        elif one.card is H95 and answer.get("judgment"):
            status = "partial" if answer["not_searched"] else "complete"  # That there is nothing later is an answer too.
        else:
            status = "complete" if shown else "missing"
        return _gave(shown, Answer((told or one.told)(asked, answer), (), status == "complete", status, answer["library"], (), tuple(answer.get("not_searched") or ()),
                                   tuple(filter(None, [answer.get("judgment")])), tuple(answer.get("near") or ())))

    def version_of(self, label: str, **whose: str) -> str | None:
        """What the library says of the date of a passage of its law that this matter has already (CR-19)."""
        return next((one.get("version") for one in self._all["read_exactly"].do(label=label, **whose)["passages"] if one["label"] == label), None)


def _gave(shown: Iterable[dict[str, Any]], answer: Answer) -> Answer:
    """The answer with what it is to say of the passages that it gave."""
    law = [one for one in shown if one["label"].startswith(("P", "J"))]
    return replace(answer, labels=tuple(one["label"] for one in shown), passages=(*answer.passages, *(one["points_to"] for one in shown)),
                   versions=tuple((one["label"], one.get("version")) for one in law), whole=tuple(one["label"] for one in law if one.get("whole", True)))


def _searched(asked: dict[str, Any], answer: dict[str, Any]) -> Answer:
    """What one search came to. Where it looked for several things, what was not found out of one is no gap in what was found out of another, so each has
    an answer of its own too (CR-20). It is a complete search where any one of them was: asked for one at a time, that one would count."""
    each = [(thing, _of_a_page(page)) for thing, page in _pages(asked, answer)]
    if len(each) == 1:
        [(_, alone)] = each
        return _gave([*_places(answer), *(answer.get("supplied") or ())], replace(alone, words=_found(asked, answer), edition=answer["library"], passages=()))
    its = [one for _, one in each]
    states = {one.status for one in its}
    supplied = _gave(answer.get("supplied") or (), Answer(""))

    def together(part: str) -> tuple[Any, ...]:
        return tuple(dict.fromkeys(row for one in (*its, supplied) for row in getattr(one, part)))
    return Answer(_found(asked, answer), complete=any(one.complete for one in its), status=states.pop() if len(states) == 1 else "partial", edition=answer["library"],
                  **{part: together(part) for part in ("labels", "coverage", "gaps", "passages", "near", "versions", "whole")},
                  things=tuple((json.dumps(thing, ensure_ascii=False), replace(one, edition=answer["library"])) for thing, one in each))


def _of_a_page(page: dict[str, Any]) -> Answer:
    """What one thing that was looked for came to. Its words stand in the answer to the whole request. Those of a refusal stand here as well, since what
    puts a request right is told by them."""
    if undone := page.get("not_done"):
        return Answer(_refusal(**undone) if undone["why"] == REFUSED else "", status=undone["why"], near=tuple(undone.get("near") or ()), gaps=tuple(filter(None, [
            undone.get("problem"), "one request had no time left for it" if undone["why"] == NOT_REACHED else None])))
    coverage = tuple((row["collection"], row["method"], row["status"], row["count"]) for row in page.get("coverage") or ())
    status = "partial" if page["not_searched"] or any(row[2] in ("failed", "partial", "missing") for row in coverage) else "complete"
    return _gave(_places(page), Answer("", complete=status == "complete", status=status, coverage=coverage, gaps=tuple(page["not_searched"]), courts=tuple(
        (one["court"], one["state"], *(one.get(part) for part in ("first", "last", "when")), one["persuades"]) for one in page.get("courts") or ())))


def _pages(asked: dict[str, Any], answer: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Each thing that was looked for, with its page of what was found."""
    return list(zip(each_thing(asked), [answer, *(answer.get("also") or ())], strict=True))


def _places(page: dict[str, Any]) -> list[dict[str, Any]]:
    return [*page["acts"], *(page.get("cited") or ()), *page["judgments"]]


def _refusal(*, field: str | None = None, problem: str | None = None, remedy: str | None = None, **_: Any) -> str:
    return " ".join(part for part in ("this could not be done.", field and f"{field}:", problem and f"{problem}.", remedy) if part)


def _searching(asked: dict[str, Any]) -> str:
    also = asked.get("also")
    more = [one["looking_for"] for one in also if isinstance(one, dict) and one.get("looking_for")] if isinstance(also, list) else []
    return "Searching the law: " + "; ".join(map(str, (asked["looking_for"], *more)))


def _in_one_request(asked: dict[str, Any]) -> dict[str, Any]:
    """The one request to the library that a reader's list comes to, with all on it that is to be looked for there, in its order (CR-24)."""
    things = [{"looking_for": one["looking_for"]} for one in (*asked["needs"], *filter(None, [asked.get("against")]), *(asked.get("last_days") or ())) if one.get("looking_for")]
    return things[0] | ({"states": asked["states"]} if asked.get("states") else {}) | ({"also": things[1:]} if things[1:] else {}) if things else {}


def _look_for(search: Callable[..., dict[str, Any]], *, account: str, matter: str, has: list[str] | None = None, **asked: Any) -> dict[str, Any]:
    if not asked["needs"]:
        raise Failure("handover.refused", field="needs", problem="there is nothing on the list", remedy="Write down what the answer needs.")
    request = _in_one_request(asked)
    return {"found": search(account=account, matter=matter, **({"has": has} if has else {}), **request)} if request else {}


def _beside_the_leads(page: dict[str, Any], whose: dict[str, Any]) -> dict[str, Any]:
    """The page with a mark on each place that is not given in full because the lead had it: whether the response rests on it (CR-24)."""
    def marked(one: dict[str, Any]) -> dict[str, Any]:
        return one | ({"used": one["label"] in whose["rests_on"]} if one.get("shown") == IN_FRONT and one["label"] in whose["had"] else {})
    return page | {part: list(map(marked, page.get(part) or ())) for part in ("acts", "cited", "judgments")} | (
        {"also": [_beside_the_leads(one, whose) for one in page["also"]]} if page.get("also") else {})


def _put(asked: dict[str, Any], answer: dict[str, Any]) -> str:
    return (f"On the board as entry {answer['put']} of this turn, marked not yet reviewed until your reviewed reply is saved: "
            f"{asked['words']}")


def _on_the_page(asked: dict[str, Any], answer: dict[str, Any]) -> str:
    understood = "words" in asked
    asked_now = answer["shown"][understood:]
    said = [f"The advocate now has what you have understood, as [{answer['shown'][0]}], marked as not yet reviewed." if understood else "",
            f"They have now been asked {_and([f'[{one}]' for one in asked_now])}." if asked_now else "",
            f"{_and([f'[{one}]' for one in answer['repeats']])} had asked the same before, so that was not asked again." if answer.get("repeats") else "",
            "Go on with the work. What they answer or correct reaches you as soon as they send it."]
    return " ".join(filter(None, said))


def _accounted(_: dict[str, Any], answer: dict[str, Any]) -> str:
    kept = list(dict.fromkeys(answer["kept"]))
    return "\n".join([f"Kept as {'entry' if len(kept) == 1 else 'entries'} {_and([str(one) for one in kept])}." if kept else "Nothing was kept.", *answer["left_out"],
                      *(f"Look at entry {one['entry']} again: {'; '.join(one['why'])}." for one in answer["look_again"])])


def _in_the_list(_: dict[str, Any], answer: dict[str, Any]) -> str:
    kept, gone = ([str(one) for one in dict.fromkeys(answer[name])] for name in ("kept", "gone"))
    return "\n".join([*([f"The list has {'it as entry' if len(kept) == 1 else 'them as entries'} {_and(kept)}."] if kept else []),
                      *([f"{'Entry' if len(gone) == 1 else 'Entries'} {_and(gone)} {'is' if len(gone) == 1 else 'are'} out of the list now."] if gone else []),
                      *([] if kept or gone else ["Nothing in the list was changed."]), *answer["left_out"]])


def _and(them: list[str]) -> str:
    return " and ".join(filter(None, [", ".join(them[:-1]), them[-1]]))


def _rendering(asked: dict[str, Any], answer: dict[str, Any]) -> str:
    reading = answer["translation"]
    text = (f"NM translation [{answer['label']}], version {answer['version']} at M{reading['revision']}, "
            f"rechecked at M{answer['checked_revision']}. "
            f"Evidence only. Reading {reading['status']}:\n{reading['english']}")
    if reading.get("reason"):
        text += "\n" + reading["reason"]
    if reading["alternatives"]:
        text += "\nPossible English readings: " + " / ".join(reading["alternatives"])
    return text


def _asked(given: str) -> dict[str, Any]:
    """What the model filled in, without what it left out. Whose matter it is can only come from code."""
    try:
        asked = json.loads(given)
    except ValueError as error:
        raise Failure("handover.refused", problem="what was given is not JSON", remedy="Ask again.") from error
    if not isinstance(asked, dict) or set(asked) & set(_OURS):
        raise Failure("handover.refused", problem="what was given is not the tool's own fields", remedy="Ask again, with those fields only.")
    return {name: _bare(value) for name, value in days_as_kept(asked).items() if value is not None}


def _bare(value: Any) -> Any:
    """What was asked, with each label out of the brackets that every label is shown in."""
    if isinstance(value, dict):
        return {name: _bare(one) for name, one in value.items()}
    if isinstance(value, list):
        return [_bare(one) for one in value]
    return value[1:-1] if isinstance(value, str) and value[:1] + value[-1:] == "[]" and labels.read(value[1:-1]) else value


def _reading(asked: dict[str, Any]) -> str:
    if asked.get("act"):
        return f"Reading the law: {asked['act']}, {asked.get('provision', '')}".rstrip(", ")
    return f"Reading the judgment: {asked['judgment']}" if asked.get("judgment") else "Reading more around a passage it found"


def _passage(one: dict[str, Any]) -> str:
    version = f" ({one['version']})" if one.get("version") and one.get("shown", IN_FULL) == IN_FULL else ""
    part = "" if one.get("whole", True) else "\n(This is a part of it. Read it exactly for the whole.)"
    return f"[{one['label']}] {one['points_to']}{_standing(one)}{version}:\n{one['words']}{part}"


def _standing(one: dict[str, Any]) -> str:
    """What code knows of a judgment on the page, beside its name, its court and its year. It says nothing of what the judgment is worth."""
    return (", which only persuades here" if one.get("persuades") else "") + (f", {_cited_by(one)}" if one.get("cited_by") is not None else "")


def _cited_by(one: dict[str, Any]) -> str:
    count = one["cited_by"]
    return f"cited by {count} held judgment{'s' if count > 1 else ''}, the latest of {one['cited_last']}" if count else "cited by no held judgment"


def _placed(passages: list[dict[str, Any]]) -> Iterator[str]:
    """The places of one part of a page of results. Those of one line stand under each other."""
    for one_line, places in groupby(passages, key=lambda one: one.get("shown") in (ONE_LINE, IN_FRONT)):
        if one_line:
            yield "\n".join(f"[{one['label']}] {one['points_to']}{_standing(one)}: " +
                            (_not_again(one) if one["shown"] == IN_FRONT else " ".join(one["words"].split())) for one in places)
        else:
            yield from map(_passage, places)


def _not_again(one: dict[str, Any]) -> str:
    """Why the words of a place are not given: who asks has them already, or, of a reader's own list, the lead had them."""
    return "in front of you already." if "used" not in one else f"the lead had this, and the response {'rests' if one['used'] else 'does not rest'} on it."


def in_its_place(lines: Sequence[str], above: Container[str], said: set[tuple[str, str]]) -> Callable[[dict[str, Any], dict[str, Any]], str]:
    """How a reader is given a passage that the response rests on (CR-24): word for word, with what stands around it, and with the words in it that the
    response rests on. What it has had `above` is not given again, nor what was `said` of the same judgment or Act."""
    def told(asked: dict[str, Any], answer: dict[str, Any]) -> str:
        def parts() -> Iterator[str]:
            for one in answer["passages"]:
                if one["label"] == asked["label"]:
                    rests = "\nThe response rests on these words in it: " + "; ".join(f"\u201c{line}\u201d" for line in lines) if lines else ""
                    yield (next(_placed([one | {"shown": IN_FRONT}])) if one["label"] in above else _passage(one)) + rests
                elif one["label"] not in above:
                    yield _passage(one)
            if answer.get("opening") and answer["opening"]["label"] not in above:
                yield from _opening(answer)
            for one in filter(None, answer["about"]):
                if (asked["label"].partition(".")[0], one) not in said:
                    said.add((asked["label"].partition(".")[0], one))
                    yield one
        return "\n\n".join(parts()) or _read(asked, answer)  # A look-up that says nothing would count for none, and its turn could never end.
    return told


def _courts(courts: list[dict[str, Any]]) -> Iterator[str]:
    """Which courts a search went through, and which it did not, with nothing said that code does not know for certain (CR-27)."""
    for state, said in ((SEARCHED, "Judgments of these courts were searched"), (NONE_OF_THESE_YEARS, "Of the years asked for the library holds no judgment of these courts, only"),
                        (NOT_HELD, "The library holds no judgment of these courts, so they were not searched"), (FAILED, "These courts could not be searched just now")):
        if its := [one for one in courts if one["state"] == state]:
            yield f"{said}: {'; '.join(map(_court, its))}."


def _court(one: dict[str, Any]) -> str:
    years = f", {one['first']} to {one['last']}" if one.get("first") else ""
    held = f" (held up to {one['held_to']})" if one.get("held_to", one.get("last")) != one.get("last") else ""
    return one["court"] + years + held + (f" ({one['when']})" if one.get("when") else "")


def _found(asked: dict[str, Any], answer: dict[str, Any]) -> str:
    """The page of what was found, or one page under another, each below what was looked for (CR-20). What holds of the library is told once, at the end."""
    pages = _pages(asked, answer)

    def parts() -> Iterator[str]:
        for thing, page in pages:
            undone = page.get("not_done")
            if undone and undone["why"] != NOT_REACHED:
                yield f"\u201c{thing['looking_for']}\u201d: {NOT_READ if undone['why'] == FAILED else _refusal(**undone)}"
            elif not undone:
                if len(pages) > 1:
                    yield f"What a search for \u201c{thing['looking_for']}\u201d gave:"
                yield from _a_page(thing, page)
        if late := [f"\u201c{thing['looking_for']}\u201d" for thing, page in pages if page.get("not_done", {}).get("why") == NOT_REACHED]:
            yield f"Not looked for yet, because one request has only so much time: {'; '.join(late)}. Ask for {'it' if len(late) == 1 else 'them'} again."
        yield f"Library edition {answer['library']}."
        yield from (one for one in answer.get("about") or () if one == HOLDINGS)
        if answer.get("supplied"):
            yield "Separately, the supplied instruments with current recorded qualifications (no relevance or legal effect inferred):"
            yield from map(_passage, answer["supplied"])
    return "\n\n".join(parts())


def _a_page(asked: dict[str, Any], page: dict[str, Any]) -> Iterator[str]:
    for kind, passages in ((ACTS, page["acts"]), (JUDGMENTS, page["judgments"])):
        if asked.get("kind") in (None, kind):
            failed = any(name.startswith(kind + ",") for name in page["not_searched"])
            if not passages and (failed or (page.get("page") or 1) == 1):
                yield f"From the {kind}: no usable result, search incomplete." if failed else f"From the {kind}: nothing was found in this search."
            for whose, its in groupby(passages, key=lambda one: one.get("part")):
                its = list(its)
                yield f"From the {kind}{f' of the {whose}' if whose else ''}{', which only persuade here' if its[0].get('persuades') else ''}, the nearest first:"
                yield from _placed(its)
        if kind == ACTS and page.get("cited"):
            yield "Provisions that the judgments found cite:"
            yield from _placed(page["cited"])
    if page.get("more") is not None:
        yield (f"More places of this search come with page {page['page'] + 1}." if page["more"] else "This search has no more places.")
    yield from _courts(page.get("courts") or [])
    if page.get("courts") and not asked.get("states"):
        yield "You named no State of the forum, so its own High Court was not searched."
    if page["not_searched"]:
        yield f"This could not be searched just now, so what is there is not known: {'; '.join(page['not_searched'])}."
    for row in page.get("coverage") or ():
        yield f"{row['collection']}, {row['method']}: {row['status']} ({row['count']} distinct sources)."
    yield from (one for one in page.get("about") or () if one != HOLDINGS)


def _read(asked: dict[str, Any], answer: dict[str, Any]) -> str:
    near = [f"What comes near it: {'; '.join(answer['near'])}."] if answer["near"] else []
    origin = ("Supplied copy outside the held library." if asked.get("label", "").startswith("S")
              else f"Library edition {answer['library']}.")
    read = _under_one_name(answer) if answer.get("title") else map(_passage, answer["passages"])
    return "\n\n".join([*read, *_opening(answer), *(one for one in answer["about"] if one), *near,
                       origin])


def _opening(answer: dict[str, Any]) -> list[str]:
    return ["The first passage of its opening, which mostly says how many judges sat, and when:", *_placed([answer["opening"]])] if answer.get("opening") else []


def _under_one_name(answer: dict[str, Any]) -> Iterator[str]:
    """The paragraphs of one judgment: which part of them this is, where they come in parts, and its name and what the library says of its text, told
    once for all of them (CR-23)."""
    part, parts, version = answer["part"], answer["parts"], answer["passages"][0].get("version")
    if parts > 1:
        yield f"Part {part} of {parts} of what you asked for, cut between paragraphs." + (
            f" Ask the same with part {part + 1} for what follows." if part < parts else "")
    yield f"{answer['title']}{f' ({version})' if version else ''}:"
    for one in answer["passages"]:
        yield _passage(one | {"points_to": one["points_to"].removeprefix(f"{answer['title']}, "),
                              "version": one.get("version") if one.get("version") != version else None})


def _later(_: dict[str, Any], answer: dict[str, Any]) -> str:
    """What was found of later courts, and where NM looked. That nothing was found is said as that, and as nothing more (CR-22)."""
    def parts() -> Iterator[str]:
        if not answer.get("judgment"):
            yield "No judgment was opened, so nothing later was looked for."
            if answer["near"]:
                yield f"What comes near it: {'; '.join(answer['near'])}."
            return
        since, found = f"held judgments of {answer['since']} or later", answer["found"]
        yield f"{answer['judgment']}: {_cited_by(answer)}."
        if found["passages"]:
            first = "The latest come first" if answer.get("latest_first") else (
                "Those nearest to overruling it, doubting it, referring its question or limiting it come first")
            yield (f"In the {since}, passages that cite it or name its parties: {found['passages']}, in {found['judgments']} of them. {first}. "
                   "Read what each says: most only follow it.")
        else:
            yield f"None of the {since} was found to cite it or to name its parties. That does not show that it is still good law."
        yield from map(_said_later, answer["passages"])
        yield (f"NM looked through the {since} of these courts: {'; '.join(map(_court, answer['looked_through']))}." if answer["looked_through"] else
               f"The library has no other {since.removeprefix('held ')}.")
        if answer["not_searched"]:
            yield f"This could not be searched just now, so there may be more: {'; '.join(answer['not_searched'])}."
    return "\n\n".join([*parts(), *(one for one in answer["about"] if one), f"Library edition {answer['library']}."])


def _said_later(one: dict[str, Any]) -> str:
    by = " (found by the names of its parties alone, so see whether this judgment is meant)" if one["by"] == BY_NAMES else ""
    return _passage({**one, "version": None, "points_to": f"{one['points_to']}{', the latest' if one['latest'] else ''}{by}"})


def _admitted(_: dict[str, Any], answer: dict[str, Any]) -> str:
    if answer["passages"]:
        resolution = answer.get("resolution")
        link = ([f'The exact assurance answers the saved warning {resolution["question"]}. Include the question and answer '
                 f'{resolution["answer"]} link in the checked board projection.'] if resolution else [])
        return "\n\n".join(["Proposed qualification of supplied text. Independent scope approval is required before reliance is published. "
                             "Verify legal effect and later treatment independently.",
                             *link, *map(_passage, answer["passages"])])
    return ("Ask the advocate a checked question containing both of the following exact sentences. Await their express answer.\n"
            + answer["warning"] + "\n" + answer["confirmation"])
