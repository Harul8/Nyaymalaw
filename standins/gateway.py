"""The gateway's stand-in: the scripted model (docs/02_architecture.md, section 15), and a provider that signs in pretend people.

Nothing leaves this computer, and nothing is paid for. It counts the calls made for each step, so that a test can show that none was made
twice.
"""
from __future__ import annotations

import json
import re
import time
from collections import Counter
from collections.abc import Callable, Iterable
from typing import Any

from nm.gateway.cards import H29, H33
from nm.shared.failures import Failure
from nm.shared.labels import cited_in
from nm.shared.projection import THE_LIST, projection_text

#: What the provider gives the browser, and who each person is.
PEOPLE = {"first-advocate": "first.advocate@example.com", "second-advocate": "second.advocate@example.com"}
#: Invented issuers, one for each pretend provider: never a real provider's.
ISSUERS = {"google": "https://pretend-google.example.test", "microsoft": "https://pretend-microsoft.example.test/tenant-417/v2.0"}
#: What the model is given, and what it gives: the words it hands in, or what it asks of its tools.
Script = Callable[[dict[str, Any]], "str | list[dict[str, str]]"]


def hand_in(reply: str, form: str = "short answer", name: str | None = None, kind: str | None = None) -> str:
    return json.dumps({"reply": reply, "form": form, "name": name, **({"kind": kind} if kind else {})}, ensure_ascii=False)


def asks(*tools: tuple[str, dict[str, Any]]) -> list[dict[str, str]]:
    """What the model gives when it asks for its tools: each by its name, with what it is given."""
    return [{"asking": f"asking_{place}", "tool": name, "given": json.dumps(given, ensure_ascii=False)} for place, (name, given) in enumerate(tools, 1)]


def in_order(*outputs: str | list | Exception) -> Script:
    """A script that gives each output in turn, whichever step asks. An exception is raised. At its second look (CR-04) a reader gives the
    decision of its first again, and a lead whose reply came back to it for the judgments that it rests on (CR-23) leaves it as it is, unless the
    next output is one that `compared` or `reads_on` marks as meant for that."""
    left, before = list(outputs), []

    def give(call: dict[str, Any]) -> str | list:
        again = bool(before) and (second_look(call) or sent_to_read(call))
        if not again:
            one = left.pop(0)
        else:
            one = left.pop(0)[1] if left and isinstance(left[0], tuple) else before[-1]
        if isinstance(one, Exception):
            raise one
        if not again:
            before.append(one)
        return one
    return give


def compared(output: str | list) -> tuple[str, str | list]:
    """What a scripted reader answers when it compares the response with what NM said earlier."""
    return "second look", output


def reads_on(output: str | list) -> tuple[str, str | list]:
    """What a scripted lead does when its reply comes back to it for the judgments that it rests on."""
    return "reads on", output


def sent_to_read(call: dict[str, Any]) -> bool:
    """Whether the lead's reply has just come back to it, because NM has not opened the judgments that it rests on."""
    then = call["rounds"][-1].get("then") if call.get("rounds") else None
    return any("Your reply rests on these judgments" in one for one in then or ())


def second_look(call: dict[str, Any]) -> bool:
    """Whether the reader is being asked to compare what it has already passed with what NM said earlier."""
    then = call["rounds"][-1].get("then") if call.get("rounds") else None
    return bool(then) and then[0].startswith("This is your second look")


def _listed(call: dict[str, Any]) -> list:
    """CR-28: each file that the list says nothing of yet, listed as what it is to the stand-in: a paper that no AI has read."""
    ends = re.findall(r"(?m)^File [1-9][0-9]*[^\n]*?: (?:[0-9]+ pages?|a recording), \[(D[0-9.]+)\](?: to \[(D[0-9.]+)\])?\.[^\n]*\n"
                      r"- Nothing is said of it yet\.$", "\n".join(call["material"]))
    return [("list_papers", {"papers": [{"what": "A paper that no AI has read", "first": first, "last": last or None} for first, last in ends]})] if ends else []


def pretend(call: dict[str, Any]) -> str | list:
    """What the stand-in answers on the screen, while NM is being built. It looks in the library's stand-in first, opens the judgment, and quotes it."""
    comparison=next((words for words in call["material"] if words.startswith("Compare only the earlier work ")),None)
    if comparison:
        if not call["rounds"]:
            return asks(("search_the_library",{"looking_for":"notice ending lease in writing"}))
        if len(call["rounds"])==1:
            return asks(("read_exactly",{"act":"The Leases Act","provision":"section 12"}))
        labels=re.findall(r"M[1-9][0-9]*",comparison.partition(" against held edition")[0])
        return json.dumps({"reply":"Synthetic comparison only. Earlier legal effect remains unexamined by a real model.","form":"short answer",
                           "projection":{"comparison":[{"entry":entry,"state":"unexamined","reason":"Scripted local source inspection only.",
                                                         "action":"Use an independently qualified assessment.","priority":1} for entry in labels]}})
    said = next(words for words in reversed(call["material"]) if words.startswith("The advocate"))
    words = said.partition("\n")[2].strip()
    if not call.get("rounds"):
        return asks(("search_the_library", {"looking_for": "a notice ending a lease, sent by email", "kind": None, "act": None, "court": None,
                                           "from_year": None, "to_year": None}), ("read_exactly", {"judgment": "K. Ramayya vs Sitamma", "whole": True}),
                    *_listed(call))
    return hand_in("No AI model has read your message. This reply comes from a stand-in, so that the way a message travels through NM can be "
                   "seen while NM is being built. **The law below is invented.**\n\n## What an answer looks like\n\n"
                   '- A notice ending a lease "must be in writing" [P1].\n- An email will do: the Court held "that a notice sent by email is a notice in '
                   f'writing" [J1.17].\n\n## What reached the engine\n\n{words}', name="A pretend matter")


#: How NM gives a model the words of a source: a line with its label that ends in a colon, and the words below it. What such a line says that a
#: message answers is another source.
_GIVEN = re.compile(r"(?m)^(?:(?!, answering \[)[^\n])*\[([MDPJS][0-9][\w.]*)\][^\n]*:\n([^\n]+)")


def with_lines(output: str, call: dict[str, Any]) -> str:
    """A reply that is handed in, with a line of each source that it cites, as a model gives them (CR-40): the first line of the source as the
    call has it. A script that gives its lines itself, or an empty list of them, is left as it is."""
    try:
        fields = json.loads(output)
    except ValueError:
        return output  # An answer that is broken off, which some tests are about.
    if not isinstance(fields, dict) or "reply" not in fields or "lines" in fields:
        return output
    beside = fields.get("projection") or {}
    draft = beside.get("draft") or {}
    # A draft also names sources in fields of its own: an earlier statement, what confirms it, what was left out and on whose word.
    named = [one[name] for part in ("sworn_conflicts", "omissions") for one in draft.get(part) or [] for name in ("prior", "confirmation", "source", "instruction") if one.get(name)]
    lines = _lines_of("\n\n".join(filter(None, (fields.get("cannot_wait"), fields["reply"], *_said_in(fields.get("questions")),
                                                *(one for one in draft.values() if isinstance(one, str)), projection_text(beside), *(f"[{one}]" for one in named)))), call)
    return json.dumps(fields | {"lines": lines}, ensure_ascii=False) if lines else output


def shown_with_lines(asked: list[dict[str, str]], call: dict[str, Any]) -> list[dict[str, str]]:
    """The same, of what the model asks NM to show the advocate, or to ask them, before any reading (CR-07, CR-08)."""
    def one(ask: dict[str, str]) -> dict[str, str]:
        try:
            given = json.loads(ask["given"])
        except ValueError:
            return ask
        if ask["tool"] not in ("show_understanding", "ask_while_working") or not isinstance(given, dict) or "lines" in given:
            return ask
        lines = _lines_of("\n\n".join(filter(None, (given.get("words"), *_said_in(given.get("questions"))))), call)
        return ask | {"given": json.dumps(given | {"lines": lines}, ensure_ascii=False)} if lines else ask
    return [one(ask) for ask in asked]


def _said_in(questions: Any) -> list[str]:
    """What some questions say, each with why it matters, as far as what was handed in has that shape."""
    return [words for one in (questions if isinstance(questions, list) else []) if isinstance(one, dict) for words in one.values() if isinstance(words, str)]


def _lines_of(said: str, call: dict[str, Any]) -> list[dict[str, str]]:
    """The first line, as the call has it, of each source that these words cite."""
    seen = [*call["material"], *(words for one in call.get("rounds") or () for words in (*(answer["words"] for answer in one["answers"]), *one["then"]))]
    given = {label: line for words in seen for label, line in _GIVEN.findall(words)}
    lines = {}
    for part in (part for one in cited_in(said) for part in one.parts if not isinstance(part, str)):
        for label in [label for label in part if label in given][:1]:
            lines[label] = {"source": label, "text": given[label]}
    return list(lines.values())


#: CR-24: what a scripted reader writes down before it has the response, where its test does not say: a list with nothing on it to be looked for, so that all
#: that is looked up is what the test has it look up.
LISTED = asks((THE_LIST, {"needs": [{"what": "what the advocate asks", "looking_for": None}], "against": None, "last_days": None, "states": None}))


def handed_over(call: dict[str, Any]) -> int | None:
    """After how many of its rounds a reader that thinks first was last given a response (CR-24). None, where it has none yet."""
    return next((place for place in range(len(call["rounds"]), 0, -1) if any(one.startswith("Proposed response (") for one in call["rounds"][place - 1]["then"])), None)


class Scripted:
    """A scripted model. A reader that is to think first (CR-24) does so by itself, as its test says with `thinks` or with an empty list, and its script is
    given each later call as if all had come at once: that is how the other tests of a reading see it. `raw` keeps every call as it came."""

    def __init__(self, script: Script = pretend, *, takes: float = 0.0, costs: int = 0, identity: str = "stand-in", thinks: Iterable[str | list] = ()):
        self._script, self._takes, self.one_call_costs = script, takes, costs
        self.identity = identity
        self.synthetic = True
        self.calls: Counter[str] = Counter()
        self.given: list[dict[str, Any]] = []
        self.raw: list[dict[str, Any]] = []
        self._thinks = iter(thinks)
        self.call_model = H29.provides("call_model", self._call_model)
        self.who_is = H33.provides("who_is", self._who_is)

    def _call_model(self, **call: Any) -> dict[str, Any]:
        self.raw.append(call)
        if THE_LIST in {tool["name"] for tool in call.get("tools") or ()}:
            came = handed_over(call)
            if came is None:
                given = next(self._thinks, LISTED)
                output, asked = (given, []) if isinstance(given, str) else ("", given)
                return {"output": output, "asks": asked, "working": json.dumps([call["step"]]), "model": self.identity, "cost": 0, "tokens_out": 0, "tokens_in": 0}
            call = call | {"material": [*call["material"], *call["rounds"][came - 1]["then"]], "rounds": call["rounds"][came:]}
        self.calls[call["step"]] += 1
        self.given.append(call)
        time.sleep(self._takes)
        given = self._script(call)
        output, asked = (with_lines(given, call), []) if isinstance(given, str) else ("", shown_with_lines(given, call))
        # The working says which call it came with, so that a test can see each come back.
        return {"output": output, "asks": asked, "working": json.dumps([call["step"]]), "model": self.identity, "cost": self.one_call_costs,
                "tokens_out": len(output.split()), "tokens_in": sum(len(words.split()) for words in (call["instructions"], *call["material"]))}

    @staticmethod
    def _who_is(*, provider: str, code: str, check: str, request: str) -> dict[str, Any]:
        if code not in PEOPLE:
            raise Failure("gateway.provider_refused")
        return {"issuer": ISSUERS[provider], "number": f"{provider}-{code}", "email": PEOPLE[code], "confirmed": True}
