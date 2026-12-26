"""Independent assessment inside P7, using P11 and the original P10 tool path."""
from __future__ import annotations

import json
import re

from nm import records
from nm.engine.inquiry import (asked_alone, entry_named, issues_by_name, originals, questions_stand, recorded, recovered, said_before,
                               standing)
from nm.engine.tools import in_its_place
from nm.gateway.cards import H29
from nm.shared import clock, identifiers
from nm.shared.cards import first_problem, label, many, one_of, optional, required, schema_of, words
from nm.shared.failures import Failure, seen
from nm.shared.labels import cited_in, named_in
from nm.shared.projection import (OBJECTIONS, OBJECTIONS_FOUND, READINGS, SAID_IN_REHEARSAL, THE_LIST, held_law, open_objections, opened_in_place,
                                  part_taken, projection_text, read_in_full, reading_lacks, reads_the_whole, supplied_law, supplied_opened)
from nm.shared.projection import holds as is_held
from nm.shared.web_discovery import MODEL_CONTEXT


ASSESSMENT = {
    "mode": required(one_of("neutral", "full"), "whether the actual substance required full independent reading"),
    "outcome": required(one_of("pass", "hold"), "whether the candidate is supported with any explicit limitations"),
    "findings": required(words(), "actual inspected evidence, omissions, disagreements and reasons"),
    "supplied": optional(many(label("S")), "every cited supplied-law range independently read and qualified as eligible; empty when there is none"),
    "objections": OBJECTIONS,
}

#: CR-24: whether the reader of a response that rests on law, or has to be read in full, first works out by itself what the answer needs, and only then
#: has the response. False gives the reading as it was before: all at once. This one place decides it, so that the two can be compared.
THINKS_FIRST = True
#: What such a reader hands in: with each objection the law that shows it, so that the lead need not look for it again.
ASSESSED = ASSESSMENT | {"objections": OBJECTIONS_FOUND}

#: What the page says while the reader works, so that it does not go on saying what NM did before.
UNDER_READING = "Checking the reply independently"

#: CR-04: told to the reader in its first look, where NM has replied before; and what its second look begins with.
FIRST_LOOK = ("This is your first look, at the advocate's messages, the papers and the law. What NM itself said earlier in this matter is left "
              "out of it on purpose. You will be given that to compare once you have decided; leave until then anything that turns on it.")
SECOND_LOOK = ("This is your second look. Your decision above stands on the evidence. Below is what NM itself said earlier in this matter. "
               "Compare the response with it, and give your whole decision again in the same mode, with every objection that still stands.")
#: Told to the reader straight after the response. It took NM's notes to it for part of what the advocate would read, and objected to them (real run of
#: 26 December 2026).
ENDS = "The proposed response ends here. Any note below is from NM to you, and no part of it."
#: Told to the reader where a point that failed NM's checks has been taken out, so that it does not take NM's own mark for a drafting slip.
LEFT_OUT = ("Where the response reads '[withheld: …]', NM's own checks took a point out and put that in its place. The advocate is meant to "
            "see it. It is no placeholder, and no objection in itself: object only where what is left misleads without that point.")
#: CR-40: the lines that the lead gave with the response and the workings of its calculations, and how much their being there shows.
RESTS_ON = ("What the lead rests this response on: the line in each source, and the working of each calculation. NM has looked for each line, and for the words "
            "of each input, and they are there unless a check below or the working says otherwise. That shows no more than that the words are there. Whether "
            "they bear out what is said, with all that stands around them, and whether something that matters was left out, is for you to see. So is whether "
            "a figure, a date or a length of time that stands beside words from a source, in a calculation or a last day, is what those words mean: NM "
            "compares the words alone, and calculates with what the lead gave.")
#: The same, where the advocate was shown or asked something before any reading: its lines stand with those of the response.
RESTS_AT_WORK = " Where a line says which entry it is for, that entry rests on it, and not the response."
#: CR-06: what NM's own checks found, told to the reader where they found something.
STILL_OPEN = ("NM's own checks are certain of these faults in the response, and the lead has not put them right. Each is wrong unless you show where "
              "the source or the words are: open it, and NM will look there again. The advocate is told of each that remains. Object to one only where "
              "the response should be changed because of it.")
IN_DOUBT = ("NM's own checks could not tell whether these are right: they have the words alone, and you have the whole matter. Decide each of them "
            "yourself. One that is right needs no mention.")
#: CR-07 and CR-08: what the advocate was shown and asked while the lead worked, told to the reader who comes to it first.
SHOWN_UNREAD = ("While the lead worked, the advocate was shown this and told that it was not yet reviewed. You are the first to review it. It was to rest on "
                "the messages and papers alone, and to state no law and work out no last day, so check any that it has. It stays as it is in the "
                "conversation, so whatever is wrong in it, or no longer stands, has to be put right in the response, in plain words that say so. Object "
                "where the response does not do that.")
#: CR-17: told to the reader where the advocate has the response already.
SHOWN_ALREADY = ("The advocate already has this response. It was shown to them before any independent reading, marked as not yet reviewed, because it was to state "
                 "no law, work out no time limit and give no advice. Check any that it has. It stays as it is: what you mark must fix, NM puts right at once in "
                 "a message of its own.")
#: CR-16: told to the reader where the matter has a rehearsal, and where the response belongs to one.
REHEARSED = ("In a rehearsal NM puts the questions that the other side or the court would put, and what the advocate wrote in one is marked so. "
             f"It {SAID_IN_REHEARSAL}.")
REHEARSES = ("This response belongs to a rehearsal, in which NM takes the part of {}. That it asks as they would is no fault. To supply an answer, or to suggest "
             "that anybody say more than their own account, is one.")
#: CR-20: told to the reader where the lead names what it looked for and did not find.
NOT_FOUND = ("Below this response the advocate reads what the lead looked for in the library and did not find, as it stands in not_found, and that not finding it "
             "does not show that there is none. Object where something on that list can be found, or where the response makes more of it than that.")
#: CR-09 and CR-18: how work that is shown issue by issue is read. Each part is read by itself, and then all of it once more as a whole.
ONE_PART = ("This response is one part of the work. The lead is still working on: {}. Judge this part as it stands. That the rest is not in it is no fault, "
            "unless this part misleads without it.")
PARTS_BEFORE = "The advocate already has these parts of the same work, each read independently before it was shown: {}. They are not yours to judge here."
THE_WHOLE = ("This response is the last part of the work. The advocate already has the parts before it. Each was read by itself, and none with the others. "
             "Judge this response together with them now, as one piece of work, for what the separate readings could not see: something that was missed, "
             "issues that pull against each other, a course that does not fit all of them. What the advocate has stays as it is, so whatever must change "
             "in it has to be put right in this response, in plain words that say so. Object where the response does not do that.")
READ_ENOUGH = ("These parts of the work have been read as often as NM reads anything, so their words are not given again. This is what each deals with, as "
               "the matter board has it now, and what its last reading left open:\n")
#: How much of a part is given to say which one it is, where the board has nothing of it.
BEGINS = 200
#: DR-047: what the lead put on the board as it worked, told to the reader who comes to it.
ON_THE_BOARD = ("Entries put on the matter board during this work that no reading has settled yet, and that the advocate sees marked so until this response "
                "is saved. Assess them with the response:\n")
FOUND_EARLIER = ("NM's own checks found these faults in earlier versions of this response, which have since been changed. See that what is left of each "
                 "point is true and has its source, that no true point was given up because of it, and that nothing false took its place.")
#: Told to the reader where only a full reading can let the response stand; and told again, with what is missing, where its decision falls
#: short of one. How often it is told again, before the turn pauses.
IN_FULL = ("This response needs a full reading, however short it is: a search of the held law of your own, and the originals that it rests on "
           "opened and read exactly.")
FALLS_SHORT = "Your decision cannot count yet. It still lacks: {}. Do that now, and then give your whole decision again."
TOLD_AGAIN = 2
#: CR-24: what the reader is told where it thinks first. Before it has the response:
THINK_FIRST = ("You do not have the response yet. First work out for yourself, from the advocate's messages and the papers alone, what a sound answer needs, the "
               "strongest point against the client, and whatever can come too late. Write it down with what_the_answer_needs. NM then looks for all of it in the "
               "held law at once. That is a search of your own. After it you are given the response, the law that it rests on, and what the lead looked for.")
LIST_FIRST = ("You do not have the response yet, so there is nothing to decide. Write down first what a sound answer needs, with what_the_answer_needs. "
              "The response follows.")
#: With the response: the law that it rests on, and what the lead looked for beside it.
OPENED = ("The law that the response rests on, opened for you by NM in the library itself: each passage word for word, with the paragraphs around it. You need not "
          "open these again. See of each that it says what the response takes from it, that this is the court's own view and not what a party argued or what the "
          "court was quoting, and that it fits these facts. Open more of a judgment where that does not show it.")
RESEARCH = ("What the lead has looked for in the library{}, each with what came up that the response does not rest on, so that you need not look for it again. A "
            "passage is named once, where it first came up, and you can open any of them by its label. That the lead looked for something does not show that "
            "nothing else was needed:\n")
NOTHING_LOOKED_FOR = "The lead looked for nothing in the library while it worked on this response."
STILL_LACKS = "This response needs a full reading, however short it is. Before your decision can count you still need: {}."
#: To a later reading of the same work, which goes on from the one before it.
GOES_ON = ("The response below takes the place of the one above. Your list stands, and so does all that you have opened and worked out. Look for more only where "
           "what has changed calls for it, and then give your whole decision on this response.")
COMPARED = "Compare it also with what NM itself said earlier, which stands above: you are not given that again."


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
               projection=None, reading=1, earlier=None, comparison=False, lines=(), workings=(), still_open=(), doubts=(), found_earlier=(),
               look_again=None, at_work=(), in_hand=(), still_to_come=(), parts=(), shown=False, holds=(), research=None):
        """`reading` counts this turn's readings, this one included; `earlier` is what the last reading held back, with its objections
        (DR-047). At the last reading a candidate still held is recorded with its open objections, to be shown with them.

        A reading judges the candidate on the evidence first, without what NM itself said earlier, and then compares it with that, in a
        second look (CR-04), whatever the first came to: all that is wrong is told at once. `comparison` is work whose whole purpose is to compare NM's earlier work with a
        changed library: it is given that work from the start.

        `lines` are the lines of its sources that the candidate rests on, which code has looked for, and `workings` the calculations that it cites
        (CR-40). `still_open`, `doubts` and `found_earlier` are what code's own checks made of the candidate, and `look_again` what they are still
        certain of when the reading is done, which the advocate is told below the reply (CR-06). `at_work` names what the advocate has been shown
        and asked in this work that no reading has had before it, and `in_hand` all that they have been shown and asked in it. The lines that these
        rest on stand with them in the conversation.

        `still_to_come` is what the lead still works on, where the candidate is one part of the work (CR-09). `parts` are those that the advocate
        already has, as the store gives them. What ends the work is read together with them (CR-18).

        `shown` is a candidate that the advocate has already (CR-17). It cannot be held back, so this reading is recorded whatever it found, and
        nothing makes it a full one.

        CR-24: the reader of a candidate that needs a full reading, rests on law or, by what the lead says that it `holds`, states law first has the
        messages and the papers alone, and writes down what the answer needs. Code looks for all of it in the library, and only then gives it the
        candidate, the law that this rests on, opened in its place, and what the lead's `research` came to. A reading that follows one which held the
        work back goes on from there."""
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
        stands = questions_stand(conversation)

        def heard(at_hand):
            for entry in readings:
                if entry["whose"] == "message":
                    answer = f', answering [{entry["answers"]}]' if entry.get("answers") else ""
                    yield f'The advocate {entry_named(entry)}{answer}:\n{entry["words"]}'
                elif entry["whose"] == "question":
                    status = "" if entry.get("rehearsal") else f', {stands.get(entry["label"], "awaiting an answer")}'
                    # What was asked in the work at hand is read with it, and in a rehearsal NM spoke for the other side: both stand as they are.
                    whole = comparison or entry["label"] in at_hand or entry.get("rehearsal")
                    yield (f'Earlier NM question {entry_named(entry)}{status}. It is here so that its answer can be read, and is not '
                           f'evidence:\n{entry["words"] if whole else asked_alone(entry["words"])}')
                elif comparison and entry["label"] in {point["entry"] for point in projection.get("comparison") or []}:
                    yield f'Earlier exact reviewed draft [{entry["label"]}], historical work to compare, not evidence:\n{entry["words"]}'
        material = list(heard((*at_work, *in_hand)))
        papers = [REHEARSED] if any(entry.get("rehearsal") or entry.get("rehearsed") for entry in readings) else []
        papers += originals(self.store, scope, checking=True)
        material += papers
        before = [] if comparison else said_before(self.store, scope, conversation, (*at_work, *in_hand, *(one["entry"] for one in parts)))
        material.extend(standing(self.store, scope, conversation) if comparison else issues_by_name(self.store, scope))
        folder = self.store.folder_snapshot(**scope) if hasattr(self.store, "folder_snapshot") else None
        if folder and folder["items"]:
            material.append("Current independently approved account presentation fields; relevance and precedence to assess:\n" +
                            json.dumps(folder["items"], ensure_ascii=False))
        if research_limits:
            material.append("The lead's actual unqualified inquiries, to reconsider during your own inspection:\n" + "\n".join(research_limits))
        material.append(MODEL_CONTEXT)
        # The date the lead is given (lead.py), so that the reader does not take a date the lead rightly relied on as unsupported.
        material.append(f"Today is {clock.today():%A, %d %B %Y}, in India.")
        if before:
            material.append(FIRST_LOOK)
        alone, ahead = [*heard(()), *papers, *material[material.index(MODEL_CONTEXT):], THINK_FIRST], len(material)
        material.extend([f"Proposed response ({form}) for independent assessment:\n{candidate}", ENDS])
        if part := part_taken(projection):
            material.append(REHEARSES.format(part))
        if shown:
            material.append(SHOWN_ALREADY)
        if re.search(r"\[withheld: (?!protected identity)", candidate):
            material.append(LEFT_OUT)
        the_whole = reads_the_whole(form, bool(still_to_come), parts)
        # Which parts are read once more here is saved with the reading: that is how the store counts how often each has been read.
        again = [one["entry"] for one in parts if the_whole and one["readings"] < READINGS]
        material += self._parts(scope, readings, still_to_come, parts, again, the_whole)
        unread = [entry for entry in readings if entry["label"] in at_work]
        if at_work:
            asked = [f"[{entry['label']}]" for entry in unread if entry["whose"] == "question"]
            material.append("\n\n".join([SHOWN_UNREAD, *(f"[{entry['label']}]:\n{entry['words']}" for entry in unread if entry["whose"] == "reply"),
                                         *([f"The questions put to them, which stand above: {', '.join(asked)}."] if asked else [])]))
        in_full = not shown and (the_whole or read_in_full(form, candidate, projection))
        in_library = held_law(candidate, projection)
        rests_on = in_library | supplied_law(candidate, projection)
        work = (earlier or {}).get("work") or {}
        goes_on = work.get("by") == (revision, setting.version)
        # A reading goes on in the order in which it began, whatever was changed since.
        begun = self.store.find_step(**about, step=identifiers.step_name(turn, "review", lead_round, 1))
        thinks = "seen" in json.loads(begun["produced"]) if begun["state"] == "done" else THINKS_FIRST and not comparison and (
            goes_on or in_full or bool(rests_on) or any(one in holds for one in ("law", "a time limit")))
        if in_full and not thinks:
            material.append(IN_FULL)
        shown_on = [{"for": entry["label"], **one} for entry in unread for one in entry.get("lines") or ()]
        if lines or workings or shown_on:
            material.append(RESTS_ON + (RESTS_AT_WORK if shown_on else "") + "\n" + json.dumps([*lines, *shown_on, *workings], ensure_ascii=False))
        for said, found in ((STILL_OPEN, still_open), (IN_DOUBT, doubts), (FOUND_EARLIER, found_earlier)):
            if found:
                material.append(said + "\n" + json.dumps([{name: one[name] for name in ("about", "wrong", "source") if one.get(name)} for one in found],
                                                         ensure_ascii=False))
        if earlier:
            # DR-047: a later reading checks whether each earlier objection is put right, and the passages that changed.
            previous = set(_passages(earlier["words"]))
            changed = [one for one in _passages(candidate) if one not in previous]
            # Real run of 23 December 2026: the reader took the version it had held back for a reply, and asked for its advice to be withdrawn.
            material.append(f"This is reading {reading} of at most {READINGS}. Your objections to the last proposal are below. The advocate never "
                            "received that proposal, so the response says nothing of it, and there is nothing in it to correct or withdraw. Only a "
                            "reply that stands in the conversation with its own label has reached them.\n" + json.dumps(earlier["objections"], ensure_ascii=False))
            material.append("Passages new or changed since that proposal:\n" + ("\n\n".join(changed) if changed else "None."))
        if projection and projection.get("comparison"):
            material.append("Independently compare the actual held publication for these earlier issues, including new uncited law. "
                            "Require actual search and original reading; distinguish checked unchanged and unexamined. No new advice.")
        if projection:
            examined = projection
            if (outward := projection.get("outward")) and outward.get("rendered") == candidate:
                examined = projection | {"outward": {**outward, "rendered": "Identical to the exact proposed response above."}}
            # What the lead leaves as it is comes as null. The reader took that for a board with nothing on it (real runs of 24 December 2026).
            material.append("Proposed checked matter board, title, exact outward copy and other changes, for independent assessment with the response. "
                            "What is null is not changed, and stays as it stands:\n" +
                            json.dumps(examined, sort_keys=True, ensure_ascii=False))
            if projection.get("not_found"):
                material.append(NOT_FOUND)
            if "\n\nSources\n" in ((examined.get("outward") or {}).get("rendered") or ""):
                # Told only where there is such a list: the reader took NM's own names for the lead's (real run of 23 December 2026).
                material.append("In the rendered outward copy NM itself has put numbers in place of the labels, and listed under Sources the "
                                "names by which the advocate knows them.")
        notes = self.store.notes_on_board(account=account, turn=turn)["notes"] if hasattr(self.store, "notes_on_board") else []
        if notes:
            material.append(ON_THE_BOARD + json.dumps(notes, ensure_ascii=False))
        rounds, inspections, answered_by, opened, in_front, told_again = [], [], set(), set(), set(), 0
        #: CR-24: what the reader was sent first; whether it has the response, and how often it decided without; what code has opened for it and told it of the
        #: research; whether it has compared the work with what NM said earlier; and the lead's rounds whose readings this one goes on from.
        sent, seen_it, too_early, placed, told_of, compared, after = material, not thinks, 0, set(), set(), False, []
        had = research.had() if thinks and research is not None else set()
        if thinks:
            sent = alone
        if thinks and goes_on:
            sent, rounds, inspections, after = work["material"], [*work["rounds"]], [*work["inspections"]], work["after"]
            answered_by, opened, in_front, placed, told_of = (set(work[part]) for part in ("answered_by", "opened", "in_front", "placed", "told_of"))
            seen_it, compared = True, work["compared"]
            before = [] if compared else before

        def save(step, state, **fields):
            return self.store.save_step(**about, step=step, hold=hold, request=identifiers.new("request"),
                                        state=state, **fields)

        def look(step, tool, given, **more):
            """One look-up, saved as a step of its own. None, where the turn may not go on."""
            prior = self.store.find_step(**about, step=step)
            if prior["state"] == "done":
                answer = recovered(prior["produced"], tool, given, revision)
            else:
                if not may_start(step) or save(step, "started")["saved"] != "saved":
                    return None
                has = in_front | (had if tool == THE_LIST else set())
                answer = self.tools.use(tool, given, **scope, turn=turn, hold=hold, step=step, expected_revision=revision, **more,
                                        **({"has": sorted(has)} if has else {}), **({"rests_on": rests_on, "had": had - in_front} if thinks else {}))
                if answer.labels:
                    self.store.shown(**scope, turn=turn, step=step, labels=list(answer.labels))
                if save(step, "done", produced=recorded(tool, given, revision, answer))["saved"] != "saved":
                    return None
            inspections.append(step)
            in_front.update(answer.whole)
            if answer.complete:
                answered_by.add(tool)
                opened.update(supplied_opened(tool, given, answer.labels))
            return answer

        def hand_over():
            """CR-24: the response, with whatever else the reader has not had yet, the held law that it rests on, opened in its place, and what the lead
            looked for. Law that the advocate supplied is in no library, and the reader opens it itself. None, where the turn may not go on."""
            told = {*sent, *(one for each in rounds for one in each["then"])}
            then = [one for one in material[:ahead] if one not in told] + ([GOES_ON] if goes_on else []) + ([COMPARED] if compared else []) + material[ahead:]
            cited, law, said = list(cited_in(candidate + "\n\n" + projection_text(projection))), [], set()
            # The writer named the two ends of a run of paragraphs. One in between that is not held is no fault of the response.
            between = {label for one in cited for label in one.labels} - {label for one in cited for label in one.cites}
            for place, label in enumerate(sorted(in_library - placed, key=_by_number), 1):
                its_lines = [one["text"].strip() for one in lines if label in named_in(one["source"])]
                answer = look(identifiers.step_name(turn, "review-source", lead_round, 0, place), *opened_in_place(label),
                              told=in_its_place(its_lines, frozenset(in_front), said))
                if answer is None:
                    return None
                if answer.labels or label not in between:
                    law.append(answer.words if answer.labels else f"[{label}]: {answer.words}")
            placed.update(in_library)
            if law:
                then += [OPENED, *law]
            if research is not None:
                since = {asked: said for asked, said in research.looked_for(rests_on).items() if asked not in told_of}
                told_of.update(since)
                then += ([RESEARCH.format(" since" if goes_on else "") + "\n".join(f"- {one}" for one in since.values())] if since else
                         [] if goes_on else [NOTHING_LOOKED_FOR])
            if in_full and (lacks := reading_lacks("full", answered_by, opened, form, candidate, projection, whole=the_whole)):
                then.append(STILL_LACKS.format("; ".join(lacks)))
            return then

        if thinks and goes_on:
            then = hand_over()
            if then is None:
                return None
            rounds[-1] = rounds[-1] | {"then": then}  # The decision that held the work back, and what has become of it since.

        # Bound extra rounds through the same cumulative worker check. The reader
        # chooses the ordering and depth of original inspections.
        for number in range(1, 301):
            step = identifiers.step_name(turn, "review", lead_round, number)
            kept = self.store.find_step(**about, step=step)
            fresh = kept["state"] != "done"
            if not fresh:
                if kept.get("instructions") != setting.version:
                    raise Failure("gateway.instructions_not_approved", kind="ReviewMissing")
                validate = getattr(self.gateway, "validate_review", None)
                if validate is not None:
                    validate(**scope, turn=turn, step=step)
                response = json.loads(kept["produced"]) | {"model": kept["model"], "working": kept["working"]}
            else:
                if not may_start(step) or save(step, "started", **({"line": UNDER_READING} if number == 1 else {}))["saved"] != "saved":
                    return None
                with records.step(step, part="engine", agent="reviewer", bound=round(H29.bound), belongs_to=turn, **scope) as observed:
                    try:
                        if self.before_model:
                            self.before_model(account, turn, hold)
                        if hasattr(self.store,"fault_contributor_guard") and getattr(self.gateway,"identity",None):
                            self.store.fault_contributor_guard(**scope,contributors=json.dumps({"reader":self.gateway.identity,
                                "model":self.gateway.identity,"setting":setting.version,"instructions":setting.version}))
                        response = self.call(**vars(setting), version=setting.version, material=sent, rounds=list(rounds),
                                             tools=self.tools.list_offered if thinks else self.tools.review_offered,
                                             shape=json.dumps(schema_of(ASSESSED if thinks else ASSESSMENT)), step=step, turn=turn, **scope,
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
                        kept_now = save(step, "done", produced=json.dumps({name: response[name] for name in ("output", "asks")} |
                                                                          ({"parts": again} if again else {}) | ({"seen": seen_it} if thinks else {})),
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
            answers, listed = [], False
            for ordinal, ask in enumerate(response["asks"], 1):
                answer = look(identifiers.step_name(turn, "review-source", lead_round, number, ordinal), ask["tool"], ask["given"])
                if answer is None:
                    return None
                listed = listed or ask["tool"] == THE_LIST and answer.status != "refused"
                answers.append({"asking": ask["asking"], "words": answer.words})
            if not seen_it:
                # CR-24: the response comes with the answer to the reader's list. Whatever it decides before that counts for nothing; where it does so
                # again, it is given the response all the same, so that no work hangs on this.
                too_early += not answers
                seen_it = listed or too_early > 1
                then = hand_over() if seen_it else [] if answers else [LIST_FIRST]
                if then is None:
                    return None
                rounds.append({"working": response["working"], "answers": answers, "then": then})
                continue
            if answers:
                rounds.append({"working": response["working"], "answers": answers, "then": []})
                continue
            try:
                decision = json.loads(response["output"])
                if first_problem(ASSESSED if thinks else ASSESSMENT, decision) or not decision["findings"].strip():
                    raise ValueError
            except (ValueError, TypeError):
                raise Failure("model.output_did_not_fit", kind="ReviewMissing") from None
            lacks = [] if shown or is_held(decision) and reading < READINGS else reading_lacks(
                decision["mode"], answered_by, opened, form, candidate, projection, whole=the_whole)
            if lacks and told_again < TOLD_AGAIN:
                # The store counts no reading that falls short of this. Told only there, the turn paused on a sound reply, and Continue found
                # the same decision again (real run of 23 December 2026). As with the lead, only a round made in this run counts.
                told_again += fresh
                rounds.append({"working": response["working"], "answers": [], "then": [FALLS_SHORT.format("; ".join(lacks))]})
                continue
            # A harmless question concludes nothing, so there is nothing to compare.
            if before and not (form == "question" and decision["mode"] == "neutral" and not in_full):
                rounds.append({"working": response["working"], "answers": [], "then": [SECOND_LOOK, *before]})
                before, compared = [], True
                continue
            held = is_held(decision)
            if held and reading < READINGS and not shown:
                return {"findings": decision["findings"], "objections": open_objections(decision), **({
                    "law": [named_in(" ".join(one.get("law") or [])) for one in decision["objections"]],
                    "work": {"by": (revision, setting.version), "material": sent, "inspections": inspections, "answered_by": answered_by, "opened": opened,
                             "rounds": [*rounds, {"working": response["working"], "answers": [], "then": []}], "in_front": in_front, "placed": placed,
                             "told_of": told_of, "compared": compared, "after": [*after, lead_round]}} if thinks else {})}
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
                                                   projection=projection, outcome=decision["outcome"], objections=decision["objections"],
                                                   **({"more": True} if still_to_come else {}), **({"after": after} if after else {}),
                                                   **({"checks": remain} if (remain := look_again() if look_again else []) else {}))
            except Failure:
                if self.store.open(**scope)["revision"] != revision:
                    return {"stale": "yes"}
                if self.store.renew(**about, hold=hold, seconds=120)["held"] != "yes":
                    return None
                raise
            return receipt | {"setting": setting.version, **({"released": open_objections(decision)} if held else {})}
        raise Failure("turn.safety_stop")

    def _parts(self, scope, readings, still_to_come, parts, again, the_whole) -> list[str]:
        """Where the response stands in work that is shown in parts (CR-09), and which of them are read once more with it as a whole (CR-18): no
        passage is read more often than NM reads anything."""
        said = [ONE_PART.format("; ".join(still_to_come))] if still_to_come else []
        if not the_whole:
            return [*said, *([PARTS_BEFORE.format(", ".join(f"[{one['entry']}]" for one in parts))] if parts else [])]
        words = {entry["label"]: entry["words"] for entry in readings}
        said.append("\n\n".join([THE_WHOLE, *(f"[{label}]:\n{words[label]}" for label in again)]))
        enough = [one for one in parts if one["entry"] not in again]
        if enough:
            board = {one["label"]: {name: one[name] for name in ("label", "name", "standing")} for one in self.store.disputes(**scope)["disputes"]}
            said.append(READ_ENOUGH + json.dumps([
                {"part": one["entry"]} | ({"issues": [board[issue["label"]] for issue in one["issues"]]} if one["issues"] else {"begins": words[one["entry"]][:BEGINS]})
                | ({"left open": one["open"]} if one["open"] else {}) for one in enough], ensure_ascii=False))
        return said


def _passages(words: str) -> list[str]:
    return [one.strip() for one in words.split("\n\n") if one.strip()]


def _by_number(label: str) -> list[str | int]:
    """The paragraphs of a judgment in their own order: a run of them is opened from its beginning, each bringing up the next."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", label)]
