"""Saved tool observations. The lead remains free to decide their legal effect."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, replace
from typing import Any, NamedTuple

from nm import records
from nm.authority_sources.cards import FAILED, NONE_OF_THESE_YEARS, NOT_HELD, NOT_REACHED, SEARCHED
from nm.engine.tools import HANDED_BACK, PUT_OFF, Answer
from nm.matter_store.cards import ANSWERED, ASKED_AGAIN, PUT_RIGHT, SETTLED
from nm.paper_reader import put_right, read_by_model
from nm.shared import labels
from nm.shared.failures import Failure
from nm.shared.labels import cited_in
from nm.shared.projection import SAID_IN_REHEARSAL
from nm.shared.wording import Wording, may_be


def question(tool: str, given: str) -> tuple[str, str]:
    try:
        parsed = json.loads(given)
        if isinstance(parsed, dict):
            parsed = {name: value for name, value in parsed.items() if value not in (None, [])}
        return tool, json.dumps(parsed, sort_keys=True, ensure_ascii=False)
    except ValueError as error:
        records.record_failure(error, part="engine")
        return tool, given


def recorded(tool: str, given: str, revision: int, answer: Answer) -> str:
    return json.dumps({"receipt": 1, "tool": tool, "given": given, "revision": revision, "answer": asdict(answer)}, ensure_ascii=False)


def recovered(produced: str, tool: str, given: str, revision: int) -> Answer:
    # Old checkpoints give the words, but do not qualify a fresh complete search.
    if not produced.startswith('{"receipt":'):
        return Answer(produced, status="historical", gaps=("old checkpoint lacks a qualified scope receipt",))
    saved = json.loads(produced)
    if (saved["receipt"], question(saved["tool"], saved["given"]), saved["revision"]) != (1, question(tool, given), revision):
        raise Failure("handover.refused", kind="ResearchReceiptMismatch")
    return _as_it_was(saved["answer"])


def _as_it_was(value: dict[str, Any]) -> Answer:
    value["labels"] = tuple(value["labels"])
    for part in ("coverage", "versions", "objected", "courts"):
        value[part] = tuple(tuple(row) for row in value.get(part, ()))
    for part in ("gaps", "passages", "near", "shown", "whole"):
        value[part] = tuple(value.get(part, ()))
    return Answer(**value | {"things": tuple((thing, _as_it_was(one)) for thing, one in value.get("things", ()))})


class Papers(NamedTuple):
    """The advocate's papers as they are given to an AI: the list that leads through them (CR-28), and every page and part of a recording."""
    listed: list[str]
    pages: list[str]

    @property
    def all(self) -> list[str]:
        return [*self.listed, *self.pages]

    def since(self, before: Papers) -> list[str]:
        """What says something else than before: all of it, where a page does or a new one has come, and otherwise the list, where that does."""
        return self.all if self.pages != before.pages else self.listed if self.listed != before.listed else []


def papers(store, scope: dict[str, str], *, checking: bool = False) -> Papers:
    """The papers of a matter, for the lead, or for the independent reader who is `checking` its work."""
    found = store.paper_originals(**scope)
    material = [original(page, checking=checking) for paper in found["papers"] for page in paper["pages"]]
    for gap in found["gaps"]:
        material.append(f"Possible missing material mentioned in [{gap['anchor']}]: {gap['reference']}. Confirm before drawing conclusions.")
    return Papers(the_list(found["listed"]) if found.get("listed") else [], material)


def originals(store, scope: dict[str, str], *, checking: bool = False) -> list[str]:
    return papers(store, scope, checking=checking).all


#: What the list says of itself each time that an AI is given it.
A_GUIDE = ("The list of the papers. It is a guide for finding your way through them, and no evidence. Rest every point on the page itself or on the "
           "advocate's own message, and never on this list.")


def the_list(listed: dict[str, Any]) -> list[str]:
    """CR-28: the list of the papers, file by file, with what each file holds. Its entries have no labels, so nothing can cite them."""
    told = []
    for file in listed["files"]:
        number = file["file"]
        size = "a recording" if file.get("recording") else f"{file['pages']} page{'s' if file['pages'] > 1 else ''}"
        again = ", ".join(f"[M{time['came']}]" + _called(time, " as") for time in file.get("again", ()))
        rows = [f"File {number}{_called(file, ',')}{', new' if file.get('new') else ''}: {size}, {_pages_of(number, 1, file['pages'])}."
                + (f" It came with [M{file['came']}]." if "came" in file else "")
                + (f" The same file came again with {again}, and is given once." if again else "")]
        for one in listed["papers"]:
            here = next((part for part in one["places"] if part["file"] == number), None)
            if here is None:
                continue
            if "entry" not in one:
                whole = (here["first"], here["last"]) == (1, file["pages"])
                rows.append("- Nothing is said of it yet." if whole else f"- {_pages_of(number, here['first'], here['last'])}: nothing is said of this yet.")
            elif here is one["places"][0]:
                rows.append(f"- Entry {one['entry']}, {_from_to(one['places'])}: {one['what']}." + _said_of(one))
            else:
                rows.append(f"- {_pages_of(number, here['first'], here['last'])}: part of entry {one['entry']}.")
        if "unread" in file:
            rows.append(f"NM could not read {', '.join(f'[D{number}.{page}]' for page in file['unread'])}.")
        told.append("\n".join(rows))
    return ["\n\n".join([A_GUIDE, *told])]


def _called(one: dict[str, Any], before: str) -> str:
    return f'{before} "{one["name"]}"' if "name" in one else ""


def _pages_of(file: int, first: int, last: int) -> str:
    return f"[D{file}.{first}]" + (f" to [D{file}.{last}]" if last > first else "")


def _from_to(places: list[dict[str, int]]) -> str:
    """The first and the last page of a paper, which can stand in different files."""
    first, last = (places[0]["file"], places[0]["first"]), (places[-1]["file"], places[-1]["last"])
    return f"[D{first[0]}.{first[1]}]" + (f" to [D{last[0]}.{last[1]}]" if last != first else "")


def _said_of(one: dict[str, Any]) -> str:
    return "".join(f" {before} {one[name]}." for name, before in (
        ("from_whom", "From"), ("to_whom", "To"), ("dated", "Dated"), ("missing", "Mentioned there and not among the papers:")) if name in one) + (
        f" The advocate put right {', '.join(PUT_RIGHT[name] for name in one['corrected'])}." if "corrected" in one else "")


def standing(store, scope: dict[str, str], conversation: dict) -> list[str]:
    """Previously checked standing remains context for the next independent work."""
    material = []
    if situation := conversation.get("situation"):
        material.append("Earlier checked situation, review against current input and originals:\n" +
                        json.dumps(situation, ensure_ascii=False))
    issues = [issue for issue in store.disputes(**scope)["disputes"] if issue["state"] != "proposed"]
    if issues:
        material.append("Existing checked issue identities and standing, subject to current verification:\n" +
                        json.dumps(issues, ensure_ascii=False))
    return material


def entry_named(entry: dict[str, Any]) -> str:
    """The label of an entry, with what it has to do with a rehearsal, for the lead and for its reader (CR-16)."""
    there = f", in a rehearsal as {entry['rehearsal']}" if entry.get("rehearsal") else ", in a rehearsal" if entry.get("rehearsed") else ""
    return f"[{entry['label']}]{there}"


def missed_before(kept: dict[str, Any]) -> list[str]:
    """CR-20: what NM's earlier replies said that it had looked for and not found, with the words that it had searched with."""
    missed = [f"- {one['what'].rstrip('.')}, as you said in [{one['entry']}]. You searched with: " + "; ".join(f"\"{words}\"" for words in one["tried"]) + "."
              for one in kept.get("not_found", ())]
    return ["What you looked for in the library in your earlier work and did not find. Other words, or a library that has grown since, can still bring it:\n" +
            "\n".join(missed)] if missed else []


def account_kept(kept: dict[str, Any]) -> list[str]:
    """CR-12: the lead's own account of the issues, as it left it when it last worked on this matter. Only the lead is given it."""
    issues: dict[str, list[str]] = {}
    for one in kept["entries"]:
        rests = [f"[{label}]" + (" (NM's own words, no evidence)" if label in one.get("own", ()) else
                                 f" (it {SAID_IN_REHEARSAL})" if label in one.get("rehearsed", ()) else "") for label in one["sources"]]
        rests += [f"entry {other}" for other in one["rests_on"]]
        # CR-23: the judgment's own words first, and then the line on what it decides, which says what it is.
        law = "".join(f"\n[{part['source']}] says: \"{part['exact']}\"" +
                      (f"\nNM's own reading of what [{part['source']}] decides, which never stands in for its words: {part['own_reading']}"
                       if part.get("own_reading") else "") for part in one.get("law", ()))
        issues.setdefault(one["issue"], []).append(
            f"Entry {one['entry']}, {one['kind']}: {one['words']}" + (f"\nIt stands so: {one['stands']}" if one.get("stands") else "") +
            f"\nIt rests on {', '.join(rests) or 'nothing named yet'}.{law}" +
            (f"\nLook at it again: {'; '.join(one['look_again'])}." if one.get("look_again") else ""))
    if not issues:
        return []
    return ["Your own account of the issues, as you left it. It guides your work and is no evidence: work out whatever matters from the messages, the papers "
            "and the law again. Where something that has come since, or a fault left open in an earlier reply, shows an entry to be wrong, correct that "
            "entry, and NM tells you which others rest on it. "
            f"The advocate does not see it. The next new entry is entry {kept['next']}.\n\n" +
            "\n\n".join(f"{issue}\n" + "\n".join(entries) for issue, entries in issues.items())]


def original(page: dict[str, Any], *, checking: bool = False) -> str:
    """One page, or one part of a recording, as the lead and the independent reader are given it."""
    place = page["anchor"]
    if page.get("audio"):
        description = (f"Reading of recording [{place}], original frames {page['start_frame']} to {page['end_frame']} "
                       f"(exclusive) at {page['sample_rate']} Hz, speaker: {page.get('speaker') or 'unestablished'}")
    else:
        description = f"Original document text [{place}]"
    description += _how_read(page, checking)
    status = page["status"]
    if status != "read":
        # The lead relies on an uncertain page by citing it, and NM looks at its original again before anything is shown.
        waits = status == "uncertain" and not checking and not page.get("looked") and not page.get("audio") and read_by_model(page)
        description += f". Reading {status}{'' if waits else ', unavailable as exact evidence'}: {page['reason']}"
    if page.get("alternatives"):
        description += (". Possible readings: " if status != "read" else ". These can be read in more than one way: ") + " / ".join(page["alternatives"])
    if page.get("by_hand"):
        description += ". Written by hand on it: " + "; ".join(page["by_hand"])
    supplied = f"{description}. Evidence only:\n{page['text']}"
    if translation := page.get("translation"):
        supplied += (f"\nNM translation [{place}], {translation['language']}, version {translation['version']} "
                     f"at M{translation['revision']}. Evidence only:")
        if translation["english"]:
            supplied += "\n" + translation["english"]
        if translation["status"] != "read":
            supplied += f"\nTranslation {translation['status']}: {translation['reason']}"
            if translation["alternatives"]:
                supplied += "\nPossible English readings: " + " / ".join(translation["alternatives"])
        if previous := page.get("prior_translations"):
            changes = [f"M{one['revision']}: {one['english']} ({one['status']})" for one in previous]
            supplied += "\nEarlier NM translations of this same original, history only: " + " | ".join(changes)
    return supplied


def _how_read(page: dict[str, Any], checking: bool) -> str:
    """CR-05: for what a model wrote out, whether its original has been looked at again since, and what that put right; what it left in
    doubt is told with the page's other possible readings. Only the reader, who comes after that look, is told that it has not been:
    before it, the lead would take the page for one that cannot be relied on. What was put right is said plainly: told only that two
    readings differ, the lead put the choice between them to the advocate (real runs of 23 December 2026)."""
    kind = read_by_model(page)
    if not kind:
        return ""
    source = "recording" if kind == "recording" else "picture"
    said = f", as NM read it from the {source}" + (f" and has checked against the {source} again" if page.get("looked") else
                                                    f", not yet checked against the {source} again" if checking else "")
    said += "".join(f". Before that check, NM's first reading was unsure of part of it: {one['reason'].strip().rstrip('.')}"
                    for one in page.get("prior_readings", []) if one.get("reason"))
    changes = [f'where NM had "{before}", the {source} has "{after}"' for one in page.get("prior_readings", [])
               for before, after in put_right(one["text"], page["text"], page.get("alternatives", ()))]
    return said + (". NM's first reading of it was wrong: " + "; ".join(changes) if changes else "")


def issues_by_name(store, scope: dict[str, str]) -> list[str]:
    """The issues already on the board, so that one the response names is known again; how NM last put them is left out (CR-04)."""
    issues = [{"label": issue["label"], "name": issue["name"]} for issue in store.disputes(**scope)["disputes"] if issue["state"] != "proposed"]
    return ["Issues already on the matter board, by their labels and names alone:\n" + json.dumps(issues, ensure_ascii=False)] if issues else []


#: Where one point of a question ends and the next begins: a line, or a sentence. A full stop after a short word, as in "v. State" or "Smt.", or after
#: the number of a point, ends nothing.
_ENDS = re.compile(r"(?:(?<=[?!\u061f\]])|(?<=\w\w\w\w[.\u0964])|(?<=\d\d\.)|(?<=[)\]\"\u201d*]\.))\s+(?=[\"'(*_\u201c]*[^\Wa-z\d_])|\n+")


def asked_alone(words: str) -> str:
    """An earlier question of NM's for the independent reader's first look (CR-04). Where NM told the advocate something besides what it asked, only
    what it asked is shown there: the rest can be NM's own conclusion, which is for the second look."""
    points = [one for one in _ENDS.split(words) if one and one.strip()]
    asked = [one for one in points if "?" in one or "\u061f" in one]
    return words if len(asked) in (0, len(points)) else "\u2026 " + " \u2026 ".join(asked)


def questions_stand(conversation: dict, heard: list[dict] | None = None) -> dict[str, str]:
    """How each question of NM's stands that something has been said of, by its label (CR-13); as far as the entries `heard` say it, where not all of
    them have been read yet."""
    known = {entry["label"] for entry in (conversation["entries"] if heard is None else heard)}
    says = {SETTLED: "answered by [{0}]", ASKED_AGAIN: "asked again as [{0}]", ANSWERED: "still open: [{0}] was sent as its answer"}
    return {one["question"]: says.get(one["stands"], f"still open: {one['stands']} [{{0}}]").format(one["said_in"])
            for one in conversation.get("questions", []) if one["said_in"] in known}


def said_before(store, scope: dict[str, str], conversation: dict, at_hand: tuple[str, ...] = ()) -> list[str]:
    """CR-04: what NM itself told the advocate earlier in this conversation, and how its board stands. Nothing, where it has neither replied
    yet nor told them anything from a source while it asked. What it showed of its understanding while it worked is read with the work it was part
    of (CR-07), and so is what the advocate already has of the work `at_hand` (CR-09): both are left out here. So is what NM asked in a rehearsal,
    where it spoke for the other side (CR-16)."""
    replies = [entry for entry in conversation["entries"] if entry["label"] not in at_hand and (
        entry["whose"] == "reply" and not entry.get("conversation") and not entry.get("at_work")
        or entry["whose"] == "question" and not entry.get("rehearsal") and asked_alone(entry["words"]) != entry["words"])]
    if not any(entry["whose"] == "reply" or any(cited_in(entry["words"])) for entry in replies):
        return []
    return [*(f"Earlier {'exact reviewed draft' if entry.get('draft') else 'NM question' if entry['whose'] == 'question' else 'NM reply'} {entry_named(entry)}, historical work to compare, not evidence:\n"
              f"{entry['words']}" for entry in replies), *standing(store, scope, conversation)]


def _scope(tool: str, given: str) -> str:
    purpose = {"read_exactly": "Exact source read", "search_the_library": "Library search", "read_later_courts": "What later courts said"}.get(tool, "Requested tool")
    try:
        parsed = json.loads(given)
        if isinstance(parsed, dict):
            fields = ("looking_for", "kind", "act", "states", "from_year", "to_year", "page", "label", "provision", "judgment", "paragraph")
            parsed |= {"states": ", ".join(map(str, parsed["states"]))} if isinstance(parsed.get("states"), list) else {}
            scope = ", ".join(f"{key.replace('_', ' ')}: {parsed[key]}" for key in fields if isinstance(parsed.get(key), (str, int)))
            if scope:
                purpose += " (" + scope + ")"
    except ValueError as error:
        records.record_failure(error, part="engine")
    return purpose


def _named(given: str) -> dict[str, Any]:
    """What a request names: one source, or one question and where to look for it. A paragraph is only a place in what it names."""
    try:
        parsed = json.loads(given)
    except ValueError as error:
        records.record_failure(error, part="engine")
        return {}
    return {name: value for name, value in parsed.items() if name not in ("paragraph", "around")} if isinstance(parsed, dict) else {}


def _each_alone(asked: dict[str, Any]) -> list[dict[str, Any]]:
    """The sources that a request names, each by itself. NM reads one at a time, so a request that names two is put right by naming either."""
    sources = [name for name in ("label", "act", "judgment") if name in asked]
    if len(sources) < 2:
        return [asked]
    return [{name: asked[name] for name in (one, *(("provision",) if one == "act" else ())) if name in asked} for one in sources]


def _offered(value: Any, words: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(str(value))}(?!\w)", words, re.IGNORECASE))


def _is_of(passage: str, asked: dict[str, Any], answer: Answer) -> bool:
    """Whether a passage, by the library's own name for it, is of the source that a request named; and, of an Act, whether it is the
    provision asked for, or one that the library offered for it."""
    name, provision = asked.get("judgment") or asked.get("act"), asked.get("provision")
    if not name:
        return False
    source = _offered(name, passage) or _offered(passage.rpartition(", ")[0], answer.words)
    return source and (not provision or passage.casefold().endswith(tuple(f", {one.casefold()}" for one in (provision, *answer.near))))


def _was_offered(given: str, answer: Answer) -> bool:
    """Whether the library, which matches a name exactly (FR-12), offered what it holds by such a name. It is then not without it: what NM
    left unread of what was offered is its own choice, and no limit of its research. Other provisions of an Act are no such offer."""
    asked = _named(given)
    name = set(re.findall(r"\w+", str(asked.get("judgment") or asked.get("act") or "").casefold()))
    return any(name & set(re.findall(r"\w+", one.casefold())) for one in answer.near)


#: What the advocate is told of a court whose judgments were not searched (CR-27).
_NOT_SEARCHED = {FAILED: "the library could not be read", NONE_OF_THESE_YEARS: "NM's library has none of its judgments from the years looked for",
                 NOT_HELD: "NM's library has none of its judgments"}


def _years(runs: list[tuple[int, int]]) -> str:
    """The years that were searched, where some of them can have been searched more than once."""
    together: list[list[int]] = []
    for first, last in sorted(runs):
        if together and first <= together[-1][1] + 1:
            together[-1][1] = max(last, together[-1][1])
        else:
            together.append([first, last])
    return " and ".join(f"{first} to {last}" if last > first else str(first) for first, last in together)


#: The tools that look something up in the library, and what an answer comes to where it was really looked for, whatever came back.
_OF_THE_LIBRARY = ("read_exactly", "search_the_library", "read_later_courts")
_WAS_LOOKED_FOR = ("complete", "partial", "missing")
#: How many paragraphs of one judgment are named by their labels where one request brought more (CR-24).
SO_MANY = 3


class Inquiry:
    def __init__(self):
        self.attempts: dict[tuple[str, str, int], list[Answer]] = {}
        self.latest: dict[tuple[str, str], Answer] = {}

    def remember(self, tool: str, given: str, revision: int, answer: Answer) -> None:
        if answer.status in (HANDED_BACK, PUT_OFF):
            # Nothing was looked for. The very same can be asked next, and the research lacks nothing by it.
            return
        self.attempts.setdefault((*question(tool, given), revision), []).append(answer)
        for thing, its in answer.things or ((given, answer),):
            # Each of several things is a question of its own: it is put right, or left open, by itself (CR-20).
            key = question(tool, thing)
            self.latest[key] = its
            if answer.things and its.status != NOT_REACHED:
                self.attempts.setdefault((*key, revision), []).append(its)

    def never_asked(self, words: list[str], before: list[str]) -> list[str]:
        """CR-20: those of these words that NM asked the library with neither in this work nor `before` it. They are compared as a quotation is with
        its source."""
        asked = [Wording(one) for one in before]
        for (tool, given, _), answers in self.attempts.items():
            if tool in _OF_THE_LIBRARY and any(one.status in _WAS_LOOKED_FOR and not one.things for one in answers):
                asked.append(Wording(", ".join(value for value in _named(given).values() if isinstance(value, str))))
        return [one for one in words if not any(source.writes(one) for source in asked)]

    def had(self) -> set[str]:
        """CR-24: the passages of held law that NM has had with all their words in this turn, by their labels."""
        return {label for answers in self.attempts.values() for answer in answers for label in answer.whole}

    def looked_for(self, rests_on: set[str]) -> dict[tuple[str, str], str]:
        """CR-24, for the reader: each request with which NM looked for something in the library, and what it brought that the response does not rest on.
        Every passage is named once, where it first came up, and those of one judgment together. What NM made of any of it is not told."""
        named, said = set(rests_on), {}
        for (tool, given), answer in self.latest.items():
            if tool not in _OF_THE_LIBRARY or answer.status not in _WAS_LOOKED_FOR:
                continue
            came: dict[str, list[str]] = {}
            # What later courts said of a judgment stands after that judgment's own name, so labels and names are laid beside each other from the end.
            for label, name in reversed(list(zip(reversed(answer.labels), reversed(answer.passages), strict=False))):
                if label not in named:
                    named.add(label)
                    came.setdefault(name.rpartition(", ")[0] if label.startswith("J") else name, []).append(f"[{label}]")
            brought = [f"{', '.join(its[:SO_MANY])}{f' and {len(its) - SO_MANY} more of its paragraphs' if len(its) > SO_MANY else ''} {name}" for name, its in came.items()]
            said[tool, given] = f"{_scope(tool, given)}: {'; '.join(brought) or ('nothing else' if answer.labels else 'nothing was found')}."
        return said

    def stopped(self, tool: str, given: str, revision: int) -> Answer | None:
        attempts = self.attempts.get((*question(tool, given), revision), [])
        if not attempts:
            return None
        last = attempts[-1]
        if last.complete:
            return None
        if last.status in ("refused", "missing", "unresolved") or len(attempts) >= 2:
            if last.status == "unresolved":
                return last
            return replace(last, status="unresolved", words="The same failed request was not repeated without a correction. "
                           "The prior result remains incomplete.\n" + last.words)
        return None

    def _put_right(self, tool: str, given: str, answer: Answer) -> bool:
        """Whether NM has had, in this turn, what a request that could not be used was after: its passage or its source has been read, by
        whatever label or name, or the same was asked by a name that the library offered instead. The lead is asked to correct such a
        request, and here it did."""
        if answer.status not in ("refused", "missing", "unresolved"):
            return False
        asked = _named(given)
        for (other, instead), found in self.latest.items():
            if other != tool or not found.complete:
                continue
            used = _named(instead)
            if asked.get("label") in found.labels or any(one and used.keys() == one.keys() and all(
                    used[name] == value or _offered(used[name], answer.words) for name, value in one.items()) for one in _each_alone(asked)):
                return True
            if tool in ("read_exactly", "read_later_courts") and any(_is_of(passage, one, answer) for one in _each_alone(asked) for passage in found.passages):
                return True
        return False

    def _was_given(self, given: str) -> bool:
        """Whether a search or a reading in this turn gave NM what can be the judgment that a request named, or another place in the source of the
        label that is all it named. The library's names can be cut short or misspelt, so that the library finds none by the right one, and a label
        that NM guessed at is no gap in the library (real runs of 24 December 2026)."""
        asked = _named(given)
        name, one = asked.get("judgment"), None if asked.get("act") or asked.get("judgment") else labels.read(asked.get("label"))
        return (bool(name) and any(may_be(str(name), passage) for found in self.latest.values() for passage in found.passages)
                or one is not None and any((other.kind, other.number) == (one.kind, one.number)
                                           for found in self.latest.values() for other in map(labels.read, found.labels) if other))

    def courts(self) -> list[str]:
        """Where judgments were looked for, all searches together, for the advocate to see below the reply (FR-14, FR-123). Code says it, and says
        of no court that it was searched where it was not."""
        found: dict[tuple[bool, str], dict[str, Any]] = {}
        for answer in self.latest.values():
            for court, state, first, last, when, persuades in answer.courts:
                kept = found.setdefault((persuades, court + (f" ({when})" if when else "")), {"years": [], "states": set()})
                kept["states"].add(state)
                kept["years"] += [(first, last)] if state == SEARCHED else []
        said = [f"{court}{', whose judgments only persuade here' if persuades else ''}: " + (
            f"judgments of {_years(one['years'])}" if one["years"] else
            f"not searched, because {next(why for state, why in _NOT_SEARCHED.items() if state in one['states'])}")
                for (persuades, court), one in sorted(found.items(), key=lambda one: one[0][0])]
        if sum(not persuades for persuades, _ in found) == 1:  # The Supreme Court alone.
            said.insert(1, "The forum's own High Court: not searched, because no State was named for the search")
        return said

    def limits(self, told: bool = False) -> list[str]:
        """The inquiries that were not fully answered. One that was put right is none of them: the reader would ask the reply to account for
        it, and the advocate would take the library to lack what it has. Where the library offered what it holds by such a name and NM left
        it unread, or gave NM a part of it, only the reader is told."""
        result = []
        for (tool, given), answer in self.latest.items():
            if (answer.complete or tool not in _OF_THE_LIBRARY or self._put_right(tool, given, answer)
                    or told and (_was_offered(given, answer) or self._was_given(given))):
                continue
            details = list(answer.gaps)
            details.extend(f"{collection}, {method}: {state} ({count} distinct sources)"
                           for collection, method, state, count in answer.coverage)
            if not details:
                details.append({"refused": "reference or request refused", "missing": "the library has none of exactly this name or number",
                                "historical": "historical copy only", "failed": "inquiry failed",
                                "unresolved": "unchanged failed request stopped", "partial": "search incomplete"}.get(answer.status, answer.status))
            # The actual request remains in the receipt. The explanation
            # cannot turn a rejected label into a clickable source citation.
            note = f"{_scope(tool, given)}. {'; '.join(details)}. Its dependent conclusions need reconsideration."
            result.append(note.translate(str.maketrans({'[': '(', ']': ')', '"': "'", '\u201c': "'", '\u201d': "'", '\u201e': "'", '\u201f': "'", '\u2033': "'"})))
        return result
