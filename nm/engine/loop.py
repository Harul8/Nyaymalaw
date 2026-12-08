"""The new engine's loop: read, look up, write (plan AN.82, piece 82b; D450-D456, 8 Dec 2026).

The model reads the whole matter - the conversation, its earlier answers and every paper - and asks the held library for the law it
needs, in as many rounds as it needs; code fetches each request from the held law only (held_law.Library) and puts the passages
back before it. It may ask the advocate a question whenever it needs a fact or a decision only they can give (D450); an
unanswered question goes on as the assumption it stated (D454 (7)). A message the advocate sends while it works is read at its
next step (D456). When it is ready it writes the answer D450 sets out, citing the passages it was given.

Everything the model decides - what the disputes are, what law to ask for, what it means, what to advise - is the model's. Code
fetches, labels, records, and bounds the loop so that it cannot run for ever; the checks of the written answer are piece 82c.

The work of a turn is held in a Work, so that a turn stopped by the advocate, by a failed call or by the held law being out of
reach keeps everything done and can be continued from it (D454 (4), (8)): Paused carries it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import time

from nm.core_engine import reasoning
from nm.engine import instructions as words
from nm.engine.held_law import LawUnavailable, Library
from nm.shared.model_port import ModelError, OutputTruncated, Prompt, SchemaViolation, Tier

#: The most look-up rounds before the model is asked to write: only so that the loop cannot run for ever (owner, 2 Nov 2026: no
#: hard limits "unless it may create never ending loop"). The model says when it is ready, and nearly always is well before this.
MOST_ROUNDS = 8
#: Rounds in a row that bring nothing new - no passage, no answer, no message - before the model is asked to write.
IDLE_ROUNDS = 2


@dataclass(frozen=True)
class Paper:
    """One page of a paper the advocate gave. readable False: the page could not be read (D454 (3))."""

    name: str
    page: int | None
    text: str
    readable: bool = True


@dataclass(frozen=True)
class Message:
    """One message of the conversation: the advocate's, or NM's earlier answer."""

    speaker: str
    text: str

    def __post_init__(self):
        if self.speaker not in ("advocate", "nm"):
            raise ValueError("A message is the advocate's or NM's")


@dataclass(frozen=True)
class Matter:
    today: date
    messages: tuple[Message, ...]
    papers: tuple[Paper, ...] = ()


@dataclass
class Work:
    """Everything one turn has done, kept so that it can be continued: the rounds of look-up (what was asked and what the library
    said), the questions put to the advocate and their answers, messages that arrived while NM worked, every model call, and the
    answer once written."""

    library: Library
    rounds: list = field(default_factory=list)
    questions: list = field(default_factory=list)
    arrived: list = field(default_factory=list)
    calls: list = field(default_factory=list)
    answer: dict | None = None


class Paused(Exception):
    """The turn stopped before its answer, with all its work kept. reason: "stopped" (the advocate), "law" (the held law could not
    be reached, D454 (1)) or "model" (a model call failed after its retries, D454 (4))."""

    def __init__(self, reason, work, detail=""):
        super().__init__(detail or reason)
        self.reason, self.work, self.detail = reason, work, detail


# ---------------------------------------------------------------------- what the model reads

def labels(matter, arrived=()):
    """The labels code gives the advocate's messages (M) and the papers' pages (D), in order: {label: (kind, text)}."""
    out, m = {}, 0
    for message in (*matter.messages, *(Message("advocate", text) for text in arrived)):
        if message.speaker == "advocate":
            m += 1
            out[f"M{m}"] = ("message", message.text)
    for d, paper in enumerate(matter.papers, 1):
        out[f"D{d}"] = ("page", paper.text if paper.readable else "")
    return out


def _matter_block(matter, arrived):
    parts, m = [f"## {words.MATTER}"], 0
    for message in (*matter.messages, *(Message("advocate", text) for text in arrived)):
        if message.speaker == "advocate":
            m += 1
            parts.append(f"[M{m}] The advocate:\n{message.text}")
        else:
            parts.append(f"{words.EARLIER_ANSWER}:\n{message.text}")
    if matter.papers:
        parts.append(f"## {words.PAPERS}")
        for d, paper in enumerate(matter.papers, 1):
            where = f"{paper.name}, page {paper.page}" if paper.page is not None else paper.name
            parts.append(f"[D{d}] {where}\n{paper.text if paper.readable else words.UNREADABLE}")
    return "\n\n".join(parts)


def _law_block(library):
    if not library.passages:
        return ""
    return f"## {words.LAW}\n\n" + "\n\n".join(passage.block() for passage in library.passages.values())


def _since_block(work):
    """What the library said about the last requests, and the questions the advocate has not answered (D454 (7)). An answer that
    came is one of the advocate's messages (M), so that it is cited like any other."""
    parts = []
    if work.rounds and work.rounds[-1]["notes"]:
        parts.append(f"## {words.LIBRARY_SAID}\n" + "\n".join(f"- {note}" for note in work.rounds[-1]["notes"]))
    open_ = [asked for asked in work.questions if asked["answer"] is None]
    if open_:
        parts.append(f"## {words.UNANSWERED}\n" + "\n".join(
            f"- {asked['question']} (you said you would assume: {asked['assume']})" for asked in open_))
    return "\n\n".join(parts)


def _prompt(matter, work, task, operation, effort):
    head = _matter_block(matter, work.arrived)
    law = _law_block(work.library)
    since = _since_block(work)
    body = "\n\n".join(part for part in (head, law, since, task.format(today=matter.today.isoformat())) if part)
    marks = len(head) + 2 + len(law) if law else 0
    return Prompt(user=body, system=words.SYSTEM, operation=operation, effort=effort, cache_through=len(head),
                  cache_also=(marks,) if law and marks < len(body) else ())


# ---------------------------------------------------------------------- one call

def _call(model, prompt, schema, tier, work):
    """One structured call, recorded. A reply cut off, incomplete or out of shape is asked once more; any other failure is the
    caller's."""
    for attempt in (1, 2):
        started = time.monotonic()
        try:
            result = model.structured(prompt, schema, tier, max_tokens=reasoning.room(model, tier, prompt.system or "",
                                                                                      prompt.user))
        except (SchemaViolation, OutputTruncated) as exc:
            usage = getattr(exc, "usage", None)
            work.calls.append(_record(prompt, None, usage, started, f"{type(exc).__name__}"))
            if attempt == 2:
                raise
            continue
        # Only a reply the provider says is complete may carry legal work (Completion.usable_for_legal_work).
        complete = result.usable and isinstance(result.data, dict)
        work.calls.append(_record(prompt, result, result.usage, started, "" if complete else "incomplete"))
        if complete:
            return result.data
        if attempt == 2:
            raise ModelError("The model's reply was not complete")


def _record(prompt, result, usage, started, failed):
    extra = dict(getattr(usage, "provider_extra", None) or {})
    return {"operation": prompt.operation, "effort": prompt.effort, "model": getattr(result, "model", None),
            "tokens_in": getattr(usage, "tokens_in", 0), "tokens_out": getattr(usage, "tokens_out", 0),
            "cached": getattr(usage, "cached_tokens", 0), "cost_usd": getattr(usage, "cost_usd", 0.0),
            "reasoning_tokens": extra.get("reasoning_tokens"),
            "latency_ms": getattr(result, "latency_ms", None) or round((time.monotonic() - started) * 1000),
            "failed": failed}


# ---------------------------------------------------------------------- the loop

def start(search, *, results=None):
    """A new turn's work, with an empty library of passages."""
    return Work(library=Library(search, results=results))


def run(model, matter, work, *, effort=reasoning.DEFAULT_CHOICE, tier=Tier.HARD, ask=None, arriving=None, stopping=None,
        progress=None):
    """Work the matter until its answer is written, from wherever `work` stands; returns work with its answer.

    effort: how thorough the advocate chose NM to be (reasoning.CHOICES), sent as each call's effort. ask(questions): puts NM's
    questions to the advocate and returns, in the same order, each answer or None where none came in time; None: no one is asked,
    and NM goes on with what it said it would assume. arriving(): the messages the advocate has sent since it was last asked.
    stopping(): True once the advocate has pressed Stop. progress(stage, **detail): told as the work moves on.
    Raises Paused with the work kept where it stops before the answer."""
    if effort not in reasoning.CHOICES:
        raise ValueError(f"effort is one of {reasoning.CHOICES}")
    tell = progress or (lambda stage, **detail: None)
    try:
        idle = 0
        while work.answer is None and len(work.rounds) < MOST_ROUNDS and idle < IDLE_ROUNDS:
            if work.rounds and work.rounds[-1]["ready"]:
                break
            _check(stopping, work)
            new = _take(arriving, work)
            tell("looking_up", round=len(work.rounds) + 1)
            asked = _call(model, _prompt(matter, work, words.LOOK_UP, "engine.look_up", effort),
                          words.LOOK_UP_SCHEMA, tier, work)
            before = set(work.library.passages)
            given, notes = _fetch(work.library, asked)
            answered = _put(ask, asked["questions"], work, tell)
            work.rounds.append({"asked": asked, "given": [p.label for p in given], "notes": notes,
                                "ready": bool(asked["ready"])})
            fresh = set(work.library.passages) - before
            idle = 0 if (fresh or answered or new or asked["questions"]) else idle + 1
        _check(stopping, work)
        _take(arriving, work)
        tell("writing")
        work.answer = _call(model, _prompt(matter, work, words.WRITE, "engine.write", effort), words.WRITE_SCHEMA, tier, work)
        tell("written")
        return work
    except LawUnavailable as exc:
        raise Paused("law", work, str(exc)) from exc
    except ModelError as exc:
        raise Paused("model", work, type(exc).__name__) from exc


def _check(stopping, work):
    if stopping is not None and stopping():
        raise Paused("stopped", work)


def _take(arriving, work):
    new = [text for text in (arriving() if arriving is not None else ()) if isinstance(text, str) and text.strip()]
    work.arrived.extend(new)
    return new


def _fetch(library, asked):
    """Every request of one round, from the held law only. A request that finds nothing is said so, never filled."""
    given, notes = [], []
    for search in asked["searches"]:
        if search["question"].strip():
            found, said = library.find(search["question"], search["acts"])
            given += found
            notes += said
    for provision in asked["provisions"]:
        if provision["act"].strip() and provision["number"].strip():
            found, said = library.section(provision["act"], provision["number"])
            given += found
            notes += said
    for label in dict.fromkeys(asked["whole_judgments"]):
        found, said = library.judgment(label.strip().strip("[]"))
        given += found
        notes += said
    return list({passage.label: passage for passage in given}.values()), notes


def _put(ask, questions, work, tell):
    """Put NM's questions to the advocate; True where any answer came. An answer becomes the advocate's message."""
    if not questions:
        return False
    tell("asking", questions=questions)
    answers = list(ask(questions)) if ask is not None else [None] * len(questions)
    if len(answers) != len(questions):
        raise ValueError("Each question asked has one answer or None")
    came = False
    for question, answer in zip(questions, answers):
        answer = answer.strip() if isinstance(answer, str) and answer.strip() else None
        work.questions.append({**question, "answer": answer})
        if answer is not None:
            came = True
            work.arrived.append(f"{words.ANSWERED}: {question['question']}\n{answer}")
    return came
