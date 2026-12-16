"""The lead, and its rounds (docs/03_design/part-07-engine.md, section 2.1).

A round is one call to the lead. Each is a step with a stable name, saved as it finishes. A turn taken up again after a crash runs this same
code from its start: a round already saved gives its saved answer, with no call, and the first one that is not is where the work goes on
(part-06-turn-runner.md, section 2).
"""
from __future__ import annotations

import itertools
import json
from types import SimpleNamespace
from typing import Any

from nm import records
from nm.engine.cards import H15, HAND_IN, HAND_IN_SHAPE
from nm.engine.instructions import LEAD
from nm.gateway.cards import H29
from nm.shared import clock, identifiers, labels
from nm.shared.cards import first_problem
from nm.shared.failures import Failure, seen

#: What the advocate sees as a round begins.
READING_FIRST = "Reading what you wrote"
READING_MORE = "Reading what you have added"


class Engine:
    """`store` is the matter store as its cards give it. `gateway` makes the model calls."""

    def __init__(self, store: SimpleNamespace, gateway: Any):
        self._store, self._call_model = store, H29.uses("call_model", gateway.call_model)
        self.run_turn = H15.provides("run_turn", lambda **turn: _Turn(self._store, self._call_model, **turn).run())


class _Turn:
    def __init__(self, store: SimpleNamespace, call_model: Any, *, account: str, matter: str, turn: str, hold: int):
        self._store, self._call_model = store, call_model
        self._account, self._matter, self._turn, self._hold = account, matter, turn, hold
        self._about = {"account": account, "turn": turn}
        #: What the lead reads besides the conversation before this turn: the turn's new messages, its own rounds, and what did not fit.
        self._this_turn: list[str] = []
        self._first_new: int | None = None
        self._models: set[str] = set()

    def run(self) -> dict[str, Any]:
        new, sent_back = self._inbox(1), False
        for number in itertools.count(1):
            handed_in = self._round(number, new)
            # What came while the lead worked is read before anything is shown (FR-21). If the turn is run again, the next round is
            # given the same messages again, and any that came since.
            new = self._inbox(number + 1)
            try:
                fields = _fields(handed_in)
            except Failure as misfit:
                records.record_failure(misfit, part="engine", step=self._step(number), belongs_to=self._turn, account=self._account,
                                       matter=self._matter)
                if sent_back:
                    raise
                sent_back = True
                self._this_turn.append(f"What you handed in could not be used. {misfit.field or 'As a whole'}: {misfit.problem}. "
                                       "Please hand it in again.")
                continue
            sent_back = False
            if not new:
                return self._save(fields)

    def _step(self, number: int) -> str:
        return identifiers.step_name(self._turn, "lead", number)

    def _inbox(self, number: int) -> list[dict[str, Any]]:
        return self._store.read_inbox(**self._about, step=self._step(number))["entries"]

    def _round(self, number: int, new: list[dict[str, Any]]) -> str:
        if self._first_new is None:
            self._first_new = labels.read(new[0]["label"]).number
        self._this_turn += [_as_read("The advocate", entry) for entry in new]
        step = self._step(number)
        saved = self._store.find_step(**self._about, step=step)
        if saved["state"] != "done":
            line = (READING_FIRST if number == 1 else READING_MORE) if new and saved["state"] == "none" else None
            saved = self._call(step, line)
        self._models.add(saved["model"])
        self._this_turn.append(f"You handed in:\n{saved['produced']}")
        return saved["produced"]

    def _call(self, step: str, line: str | None) -> dict[str, Any]:
        with records.step(step, part="engine", agent="lead", bound=round(H29.bound), belongs_to=self._turn, account=self._account,
                          matter=self._matter) as under_way:
            self._store.save_step(**self._about, step=step, state="started", line=line, event=under_way.event if line else None)
            try:
                answer = self._call_model(**vars(LEAD), version=LEAD.version, material=self._view(), shape=json.dumps(HAND_IN_SHAPE),
                                          turn=self._turn, step=step, account=self._account, matter=self._matter)
            except Exception as error:
                self._store.save_step(**self._about, step=step, state="failed", code=seen(error).code)
                raise
            used = {name: answer[name] for name in ("model", "tokens_in", "tokens_out", "cost")}
            # Saved at once: the provider has been paid, and keeps no copy.
            self._store.save_step(**self._about, step=step, state="done", produced=answer["output"], instructions=LEAD.version, **used)
            under_way.ends(instructions=LEAD.version, **used)
            return {"produced": answer["output"], "model": answer["model"]}

    def _view(self) -> list[str]:
        """What the lead reads, what does not change first (part-07, section 2.2)."""
        before = [_as_read("The advocate" if entry["whose"] == "message" else "You", entry)
                  for entry in self._store.conversation(account=self._account, matter=self._matter)["entries"]
                  if labels.read(entry["label"]).number < self._first_new]
        return [*before, *self._this_turn, f"Today is {clock.today():%A, %d %B %Y}, in India."]

    def _save(self, fields: dict[str, Any]) -> dict[str, Any]:
        saved = self._store.save_reply(**self._about, hold=self._hold, words=fields["reply"], form=fields["form"], name=fields.get("name"),
                                       instructions=[LEAD.version], models=sorted(self._models), request=identifiers.new("request"))
        return {"saved": saved["saved"], "entry": saved.get("entry")}


def _as_read(who: str, entry: dict[str, Any]) -> str:
    answering = f", answering [{entry['answers']}]" if entry.get("answers") else ""
    return f"{who} [{entry['label']}]{answering}:\n{entry['words']}"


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
