"""Independent assessment inside P7, using P11 and the original P10 tool path."""
from __future__ import annotations

import json

from nm import records
from nm.engine.inquiry import originals, recorded, recovered, standing
from nm.gateway.cards import H29
from nm.shared import clock, identifiers
from nm.shared.cards import first_problem, label, many, one_of, optional, required, schema_of, words
from nm.shared.failures import Failure, seen
from nm.shared.projection import OBJECTIONS, READINGS, holds, open_objections
from nm.shared.web_discovery import MODEL_CONTEXT


ASSESSMENT = {
    "mode": required(one_of("neutral", "full"), "whether the actual substance required full independent reading"),
    "outcome": required(one_of("pass", "hold"), "whether the candidate is supported with any explicit limitations"),
    "findings": required(words(), "actual inspected evidence, omissions, disagreements and reasons"),
    "supplied": optional(many(label("S")), "every cited supplied-law range independently read and qualified as eligible; empty when there is none"),
    "objections": OBJECTIONS,
}


class IndependentReader:
    def __init__(self, store, gateway, tools, setting, *, drafting=None, before_model=None, protected=False):
        self.store = store
        self.call = H29.uses("call_model", gateway.call_model)
        self.gateway = gateway
        self.tools = tools
        self.setting = setting
        self.drafting = drafting
        self.before_model = before_model
        self.protected = protected

    def assess(self, *, account, matter, turn, hold, revision, lead_round, candidate, form, lead_models, may_start, research_limits=(),
               projection=None, reading=1, earlier=None):
        """`reading` counts this turn's readings, this one included; `earlier` is what the last reading held back, with its objections
        (DR-047). At the last reading a candidate still held is recorded with its open objections, to be shown with them."""
        # DR-045 (the owner's word, 21 December 2026): a draft is read by its own model (Terra); all other work by Luna at extra high effort.
        setting = self.drafting if form == "draft" and self.drafting is not None else self.setting
        scope = dict(account=account, matter=matter)
        about = dict(account=account, turn=turn)
        assignment = self.store.assign_review(**about, hold=hold, expected_revision=revision, words=candidate, form=form,
                                              setting=setting.version, step=identifiers.step_name(turn, "review", lead_round, 1),
                                              projection=projection)
        if assignment["assigned"] == "stale":
            return {"stale": "yes"}
        if assignment["assigned"] != "yes":
            return None
        conversation = self.store.conversation(**scope)
        readings = conversation["entries"]
        answered = {entry["answers"]: entry["label"] for entry in readings if entry["whose"] == "message" and entry.get("answers")}
        answered.update({link["question"]: link["answer"] for link in conversation.get("resolved", [])})
        material = []
        for entry in readings:
            if entry["whose"] == "message":
                answer = f', answering [{entry["answers"]}]' if entry.get("answers") else ""
                material.append(f'The advocate [{entry["label"]}]{answer}:\n{entry["words"]}')
            elif entry["whose"] == "question":
                answer = answered.get(entry["label"])
                status = f'answered by [{answer}]' if answer else "awaiting an answer"
                material.append(f'Earlier NM question [{entry["label"]}], {status}:\n{entry["words"]}')
            elif (form == "draft" and entry.get("draft")) or (projection and entry["label"] in
                    {point["entry"] for point in projection.get("comparison") or []}):
                material.append(f'Earlier exact reviewed draft [{entry["label"]}], historical work to compare, not evidence:\n{entry["words"]}')
        material.extend(originals(self.store, scope))
        material.extend(standing(self.store, scope, conversation))
        folder = self.store.folder_snapshot(**scope) if hasattr(self.store, "folder_snapshot") else None
        if folder and folder["items"]:
            material.append("Current independently approved account presentation fields; relevance and precedence to assess:\n" +
                            json.dumps(folder["items"], ensure_ascii=False))
        if research_limits:
            material.append("The lead's actual unqualified inquiries, to reconsider during your own inspection:\n" + "\n".join(research_limits))
        material.append(MODEL_CONTEXT)
        # The date the lead is given (lead.py), so that the reader does not take a date the lead rightly relied on as unsupported.
        material.append(f"Today is {clock.today():%A, %d %B %Y}, in India.")
        material.append(f"Proposed response ({form}) for independent assessment:\n{candidate}")
        if earlier:
            # DR-047: a later reading checks whether each earlier objection is put right, and the passages that changed.
            before = set(_passages(earlier["words"]))
            changed = [one for one in _passages(candidate) if one not in before]
            material.append(f"This is reading {reading} of at most {READINGS}. Your earlier objections to the previous version:\n" +
                            json.dumps(earlier["objections"], ensure_ascii=False))
            material.append("Passages new or changed since that version:\n" + ("\n\n".join(changed) if changed else "None."))
        if projection and projection.get("comparison"):
            material.append("Independently compare the actual held publication for these earlier issues, including new uncited law. "
                            "Require actual search and original reading; distinguish checked unchanged and unexamined. No new advice.")
        if projection:
            examined = projection
            if (outward := projection.get("outward")) and outward.get("rendered") == candidate:
                examined = projection | {"outward": {**outward, "rendered": "Identical to the exact proposed response above."}}
            material.append("Proposed checked matter board, title, exact outward copy and other changes, for independent assessment with the response:\n" +
                            json.dumps(examined, sort_keys=True, ensure_ascii=False))
        notes = self.store.notes_on_board(account=account, turn=turn)["notes"] if hasattr(self.store, "notes_on_board") else []
        if notes:
            material.append("Entries put on the matter board during this work, which the advocate sees as not yet reviewed until this response "
                            "is saved. Assess them with the response:\n" + json.dumps(notes, ensure_ascii=False))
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
                if kept.get("instructions") != setting.version:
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
                        if self.before_model:
                            self.before_model(account, turn, hold)
                        if hasattr(self.store,"fault_contributor_guard") and getattr(self.gateway,"identity",None):
                            self.store.fault_contributor_guard(**scope,contributors=json.dumps({"reader":self.gateway.identity,
                                "model":self.gateway.identity,"setting":setting.version,"instructions":setting.version}))
                        response = self.call(**vars(setting), version=setting.version, material=material, rounds=rounds,
                                             tools=self.tools.review_offered, shape=json.dumps(schema_of(ASSESSMENT)), step=step, turn=turn, **scope,
                                             **({"hold": hold} if self.protected else {}))
                    except Exception as error:
                        try:
                            save(step, "failed", code=seen(error).code)
                        except Failure as unsaved:
                            # The provider's own failure decides what happens next, never a clash while recording it: a call that
                            # may have been paid must not go back in line to be made again without a person (F-REH1, D3).
                            raise error from unsaved
                        raise
                    used = {name: response[name] for name in ("model", "tokens_in", "tokens_out", "cost")}
                    try:
                        kept_now = save(step, "done", produced=json.dumps({name: response[name] for name in ("output", "asks")}),
                                        working=response["working"], instructions=setting.version, **used)
                    except Failure as error:
                        # A paid answer that storage could not keep is not bought again without a person (owner decision D3).
                        if error.code == "store.busy" and error.kind == "Contention":
                            raise Failure("store.busy", kind="AnswerNotSaved") from error
                        raise
                    if kept_now["saved"] != "saved":
                        return None
                    observed.ends(instructions=setting.version, **used)
            if form == "draft" and response["model"] in lead_models:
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
            held = holds(decision)
            if held and reading < READINGS:
                return {"findings": decision["findings"], "objections": open_objections(decision)}
            if self.store.open(**scope)["revision"] != revision:
                return {"stale": "yes"}
            if self.store.renew(**about, hold=hold, seconds=120)["held"] != "yes":
                return None
            try:
                validate = getattr(self.gateway, "validate_review", None)
                if validate is not None:
                    validate(**scope, turn=turn, step=step)
                receipt = self.store.record_review(**about, hold=hold, expected_revision=revision, words=candidate,
                                                   form=form, lead_models=sorted(lead_models), reader=response["model"],
                                                   setting=setting.version, step=step, mode=decision["mode"],
                                                   inspections=inspections, findings=decision["findings"], supplied=decision.get("supplied"),
                                                   projection=projection, outcome=decision["outcome"], objections=decision["objections"])
            except Failure:
                if self.store.open(**scope)["revision"] != revision:
                    return {"stale": "yes"}
                if self.store.renew(**about, hold=hold, seconds=120)["held"] != "yes":
                    return None
                raise
            return receipt | {"setting": setting.version, **({"released": open_objections(decision)} if held else {})}
        raise Failure("turn.safety_stop")


def _passages(words: str) -> list[str]:
    return [one.strip() for one in words.split("\n\n") if one.strip()]
