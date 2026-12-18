"""Independent assessment inside P7, using P11 and the original P10 tool path."""
from __future__ import annotations

import json

from nm import records
from nm.engine.inquiry import originals, recorded, recovered
from nm.gateway.cards import H29
from nm.shared import identifiers
from nm.shared.cards import first_problem, one_of, required, schema_of, words
from nm.shared.failures import Failure, seen


ASSESSMENT = {
    "mode": required(one_of("neutral", "full"), "whether the actual substance required full independent reading"),
    "outcome": required(one_of("pass", "hold"), "whether the candidate is supported with any explicit limitations"),
    "findings": required(words(), "actual inspected evidence, omissions, disagreements and reasons"),
}


class IndependentReader:
    def __init__(self, store, gateway, tools, setting):
        self.store = store
        self.call = H29.uses("call_model", gateway.call_model)
        self.gateway = gateway
        self.tools = tools
        self.setting = setting

    def assess(self, *, account, matter, turn, hold, revision, lead_round, candidate, form, lead_models, may_start, research_limits=()):
        scope = dict(account=account, matter=matter)
        about = dict(account=account, turn=turn)
        assignment = self.store.assign_review(**about, hold=hold, expected_revision=revision, words=candidate, form=form,
                                              setting=self.setting.version, step=identifiers.step_name(turn, "review", lead_round, 1))
        if assignment["assigned"] == "stale":
            return {"stale": "yes"}
        if assignment["assigned"] != "yes":
            return None
        readings = self.store.conversation(**scope)["entries"]
        material = [f'The advocate [{entry["label"]}]:\n{entry["words"]}' for entry in readings if entry["whose"] == "message"]
        material.extend(originals(self.store, scope))
        if research_limits:
            material.append("The lead's actual unqualified inquiries, to reconsider during your own inspection:\n" + "\n".join(research_limits))
        material.append(f"Proposed response ({form}) for independent assessment:\n{candidate}")
        rounds, inspections = [], []

        def save(step, state, **fields):
            return self.store.save_step(**about, step=step, hold=hold, request=identifiers.new("request"),
                                        state=state, **fields)

        # Bound extra rounds through the same cumulative worker check. The reader
        # chooses the ordering and depth of original inspections.
        for number in range(1, 301):
            step = identifiers.step_name(turn, "review", lead_round, number)
            kept = self.store.find_step(**about, step=step)
            if kept["state"] == "done":
                if kept.get("instructions") != self.setting.version:
                    raise Failure("gateway.instructions_not_approved", kind="ReviewMissing")
                validate = getattr(self.gateway, "validate_review", None)
                if validate is not None:
                    validate(**scope, turn=turn, step=step)
                response = json.loads(kept["produced"]) | {"model": kept["model"], "working": kept["working"]}
            else:
                if not may_start(step) or save(step, "started")["saved"] != "saved":
                    return None
                with records.step(step, part="engine", agent="reviewer", bound=round(H29.bound), belongs_to=turn, **scope) as observed:
                    try:
                        response = self.call(**vars(self.setting), version=self.setting.version, material=material, rounds=rounds,
                                             tools=self.tools.offered, shape=json.dumps(schema_of(ASSESSMENT)), step=step, turn=turn, **scope)
                    except Exception as error:
                        save(step, "failed", code=seen(error).code)
                        raise
                    used = {name: response[name] for name in ("model", "tokens_in", "tokens_out", "cost")}
                    if save(step, "done", produced=json.dumps({name: response[name] for name in ("output", "asks")}),
                            working=response["working"], instructions=self.setting.version, **used)["saved"] != "saved":
                        return None
                    observed.ends(instructions=self.setting.version, **used)
            if response["model"] in lead_models:
                raise Failure("handover.refused", kind="ReviewMissing", remedy="Use an independently approved reader.")
            answers = []
            for ordinal, ask in enumerate(response["asks"], 1):
                source_step = identifiers.step_name(turn, "review-source", lead_round, number, ordinal)
                prior = self.store.find_step(**about, step=source_step)
                if prior["state"] == "done":
                    answer = recovered(prior["produced"], ask["tool"], ask["given"], revision)
                else:
                    if not may_start(source_step) or save(source_step, "started")["saved"] != "saved":
                        return None
                    answer = self.tools.use(ask["tool"], ask["given"], **scope, turn=turn, hold=hold, step=source_step,
                                            expected_revision=revision)
                    if answer.labels:
                        self.store.shown(**scope, turn=turn, step=source_step, labels=list(answer.labels))
                    if save(source_step, "done", produced=recorded(ask["tool"], ask["given"], revision, answer))["saved"] != "saved":
                        return None
                inspections.append(source_step)
                answers.append({"asking": ask["asking"], "words": answer.words})
            if answers:
                rounds.append({"working": response["working"], "answers": answers, "then": []})
                continue
            try:
                decision = json.loads(response["output"])
                if first_problem(ASSESSMENT, decision) or not decision["findings"].strip():
                    raise ValueError
            except (ValueError, TypeError):
                raise Failure("model.output_did_not_fit", kind="ReviewMissing") from None
            if decision["outcome"] == "hold":
                return {"findings": decision["findings"]}
            if self.store.open(**scope)["revision"] != revision:
                return {"stale": "yes"}
            try:
                validate = getattr(self.gateway, "validate_review", None)
                if validate is not None:
                    validate(**scope, turn=turn, step=step)
                receipt = self.store.record_review(**about, hold=hold, expected_revision=revision, words=candidate,
                                                   form=form, lead_models=sorted(lead_models), reader=response["model"],
                                                   setting=self.setting.version, step=step, mode=decision["mode"],
                                                   inspections=inspections, findings=decision["findings"])
            except Failure:
                if self.store.open(**scope)["revision"] != revision:
                    return {"stale": "yes"}
                raise
            return receipt | {"setting": self.setting.version}
        raise Failure("turn.safety_stop")
