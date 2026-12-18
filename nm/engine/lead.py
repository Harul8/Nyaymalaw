"""The lead, and its rounds (docs/03_design/part-07-engine.md, sections 2.1, 2.2 and 2.4).

A round is one call to the lead, which answers with what it asks of its tools, or with its reply. Each round, and each use of a tool, is a step
with a stable name, saved as it finishes. A turn taken up again after a crash runs this same code from its start: a step already saved gives
its saved answer, and the first one that is not is where the work goes on (part-06-turn-runner.md, section 2).
"""
from __future__ import annotations

import itertools
import json
from types import SimpleNamespace
from typing import Any

from nm import records
from nm.checks.cards import H24
from nm.engine.cards import H15, HAND_IN
from nm.engine.instructions import LEAD
from nm.engine.tools import Tools
from nm.gateway.cards import H29
from nm.shared import clock, identifiers, labels
from nm.shared.cards import first_problem, schema_of
from nm.shared.failures import Failure, seen
from nm.turn_runner.cards import H49

#: What the advocate sees as a round begins that has something new of theirs to read.
READING_FIRST = "Reading what you wrote"
READING_MORE = "Reading what you have added"
CHECKING = "Putting right what NM's own checks found in the reply"
#: How often the lead is asked to put right what code's checks found (part-07, section 6). What fails after that is withheld.
CORRECTIONS = 2
#: Far more than one use of the library takes, even the first, which opens it.
TOOL_BOUND = 60
#: What a turn gives that was stopped or paused, or that another worker has. What was done is saved.
ENDED_EARLY = {"saved": "no"}


class Engine:
    """`store` is the matter store as its cards give it. `gateway` makes the model calls, `library` holds the law, `checks` looks at each reply,
    and `go_on` says whether the next step may start."""

    def __init__(self, store: SimpleNamespace, gateway: Any, library: Any, checks: Any, go_on: Any):
        self._with = SimpleNamespace(
            store=store, tools=Tools(library), call_model=H29.uses("call_model", gateway.call_model), check=H24.uses("check", checks.check),
            withhold=H24.uses("withhold", checks.withhold), may_i_go_on=H49.uses("may_i_go_on", go_on.may_i_go_on))
        self.run_turn = H15.provides("run_turn", lambda **turn: _Turn(self._with, **turn).run())


class _Turn:
    def __init__(self, using: SimpleNamespace, *, account: str, matter: str, turn: str, hold: int):
        self._using, self._store = using, using.store
        self._matter, self._turn, self._hold = matter, turn, hold
        self._about = {"account": account, "turn": turn}
        self._whose = {"account": account, "matter": matter}
        #: What the turn began with, and each round since: the lead's working, its tools' answers, and what else it was then told.
        self._opening: list[str] = []
        self._rounds: list[dict[str, Any]] = []
        self._models: set[str] = set()
        self._read_revision = 0

    def run(self) -> dict[str, Any]:
        new = self._inbox(1)
        self._opening = self._view(new)
        corrections, misfits, line = 0, 0, READING_FIRST
        for number in itertools.count(1):
            handed_back = self._round(number, line)
            if handed_back is None:
                return ENDED_EARLY
            output, asks = handed_back
            answers = []
            for place, ask in enumerate(asks, 1):
                words = self._use(number, place, ask["tool"], ask["given"])
                if words is None:
                    return ENDED_EARLY
                answers.append({"asking": ask["asking"], "words": words})
            # What came while the lead worked is read before anything is shown (FR-21). If the turn is run again, the next round is given the
            # same messages again, and any that came since.
            new = self._inbox(number + 1)
            then, line = [_as_read("The advocate", entry) for entry in new], READING_MORE if new else None
            if new:
                # What it hands in next is another reply, and is checked as one.
                corrections = 0
            if not asks:
                try:
                    fields = _fields(output)
                except Failure as misfit:
                    records.record_failure(misfit, part="engine", step=self._step(number), belongs_to=self._turn, **self._whose)
                    misfits += 1
                    if misfits > 1:
                        raise
                    then.append(f"What you handed in could not be used. {misfit.field or 'As a whole'}: {misfit.problem}. Please hand it in again.")
                else:
                    misfits = 0
                    faults = self._using.check(**self._whose, words=fields["reply"])["faults"] if not new else []
                    if not new and (not faults or corrections == CORRECTIONS):
                        saved = self._save(fields, withhold=bool(faults))
                        if not saved.get("stale"):
                            return saved
                        # A correction committed after the final read. The old answer
                        # stays in its saved step. Read the new input for the next round.
                        new = self._inbox(number + 1)
                        if not new:
                            raise Failure("handover.refused")
                        then = [_as_read("The advocate", entry) for entry in new]
                        line, corrections, faults = READING_MORE, 0, []
                    if faults:
                        corrections, line = corrections + 1, CHECKING
                        then.append(_to_put_right(faults))
            self._rounds[-1] |= {"answers": answers, "then": then}
        raise AssertionError("the rounds end with a reply, a failure or a stop")

    # ------------------------------------------------------------------------------------------------------------------- its steps ---

    def _step(self, number: int) -> str:
        return identifiers.step_name(self._turn, "lead", number)

    def _inbox(self, number: int) -> list[dict[str, Any]]:
        entries = self._store.read_inbox(**self._about, step=self._step(number))["entries"]
        self._read_revision = max([self._read_revision, *(labels.read(entry["label"]).number for entry in entries)])
        return entries

    def _may_start(self, step: str) -> bool:
        return self._using.may_i_go_on(**self._about, hold=self._hold, step=step)["answer"] == "go on"

    def _round(self, number: int, line: str | None) -> tuple[str, list[dict[str, str]]] | None:
        """What the lead wrote and what it asks for; or None, if the round may not start."""
        step = self._step(number)
        saved = self._store.find_step(**self._about, step=step)
        if saved["state"] != "done":
            if not self._may_start(step):
                return None
            saved = self._call(step, line if saved["state"] == "none" else None)
        self._models.add(saved["model"])
        self._rounds.append({"working": saved["working"]})
        produced = json.loads(saved["produced"])
        return produced["output"], produced["asks"]

    def _call(self, step: str, line: str | None) -> dict[str, Any]:
        with records.step(step, part="engine", agent="lead", bound=round(H29.bound), belongs_to=self._turn, **self._whose) as under_way:
            self._store.save_step(**self._about, step=step, state="started", line=line, event=under_way.event if line else None)
            try:
                answer = self._using.call_model(
                    **vars(LEAD), version=LEAD.version, material=[*self._opening, f"Today is {clock.today():%A, %d %B %Y}, in India."],
                    rounds=list(self._rounds), tools=self._using.tools.offered, shape=json.dumps(schema_of(HAND_IN), ensure_ascii=False),
                    turn=self._turn, step=step, **self._whose)
            except Exception as error:
                self._store.save_step(**self._about, step=step, state="failed", code=seen(error).code)
                raise
            used = {name: answer[name] for name in ("model", "tokens_in", "tokens_out", "cost")}
            saved = {"produced": json.dumps({name: answer[name] for name in ("output", "asks")}, ensure_ascii=False), "working": answer["working"]}
            # Saved at once, before any tool runs: the provider has been paid, and keeps no copy.
            self._store.save_step(**self._about, step=step, state="done", **saved, instructions=LEAD.version, **used)
            under_way.ends(instructions=LEAD.version, **used)
            return {**saved, "model": answer["model"]}

    def _use(self, number: int, place: int, tool: str, given: str) -> str | None:
        """One use of a tool, and what it answered; or None, if it may not start."""
        step = identifiers.step_name(self._turn, "library", number, place)
        saved = self._store.find_step(**self._about, step=step)
        if saved["state"] == "done":
            return saved["produced"]
        if not self._may_start(step):
            return None
        line = self._using.tools.line(tool, given) if saved["state"] == "none" else None
        with records.step(step, part="engine", agent="lead", bound=TOOL_BOUND, belongs_to=self._turn, **self._whose) as under_way:
            self._store.save_step(**self._about, step=step, state="started", line=line, event=under_way.event if line else None)
            try:
                answer = self._using.tools.use(tool, given, **self._whose)
                if answer.labels:
                    self._store.shown(**self._whose, turn=self._turn, step=step, labels=list(answer.labels))
            except Exception as error:
                self._store.save_step(**self._about, step=step, state="failed", code=seen(error).code)
                raise
            self._store.save_step(**self._about, step=step, state="done", produced=answer.words)
            return answer.words

    # ------------------------------------------------------------------------------------------------- what it reads, and its reply ---

    def _view(self, new: list[dict[str, Any]]) -> list[str]:
        """What the turn begins with: the conversation so far, then what is new (part-07, section 2.2)."""
        first_new = labels.read(new[0]["label"]).number
        before = [_as_read("The advocate" if entry["whose"] == "message" else "You", entry)
                  for entry in self._store.conversation(**self._whose)["entries"] if labels.read(entry["label"]).number < first_new]
        return [*before, *(_as_read("The advocate", entry) for entry in new)]

    def _save(self, fields: dict[str, Any], *, withhold: bool) -> dict[str, Any]:
        words = self._using.withhold(**self._whose, words=fields["reply"])["words"] if withhold else fields["reply"]
        saved = self._store.save_reply(**self._about, hold=self._hold, words=words, form=fields["form"], name=fields.get("name"),
                                       instructions=[LEAD.version], models=sorted(self._models), request=identifiers.new("request"),
                                       expected_revision=self._read_revision)
        return {"saved": saved["saved"], "entry": saved.get("entry"), **({"stale": "yes"} if saved.get("stale") else {})}


def _as_read(who: str, entry: dict[str, Any]) -> str:
    answering = f", answering [{entry['answers']}]" if entry.get("answers") else ""
    return f"{who} [{entry['label']}]{answering}:\n{entry['words']}"


def _to_put_right(faults: list[dict[str, Any]]) -> str:
    said = "\n\n".join(f"- {one['about']}\n  {one['wrong']}" + (f"\n  What the source says: {one['source']}" if one.get("source") else "") for one in faults)
    return ("The advocate has not seen your reply yet. Its labels and quotations were first compared with their sources, and these do not match:\n\n"
            f"{said}\n\nPlease put them right, and hand in the whole reply again.")


def _fields(handed_in: str) -> dict[str, Any]:
    """The hand-in's fields, checked. What does not fit is said without repeating it."""
    try:
        fields = json.loads(handed_in)
    except ValueError as error:
        raise Failure("model.output_did_not_fit", handover="H15 hand-in", problem="it is not JSON") from error
    wrong = first_problem(HAND_IN, fields) or (("reply", "it is empty") if not fields["reply"].strip() else None)
    if wrong:
        raise Failure("model.output_did_not_fit", handover="H15 hand-in", field=wrong[0] or None, problem=wrong[1])
    return fields
