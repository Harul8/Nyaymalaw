"""The new engine's loop and its held-law lookup, offline (plan AN.82, piece 82b; D450-D456, 8 Dec 2026).

A scripted model and a stand-in library: these establish the loop's mechanics - what the model is given, that law comes only from
the library under labels that keep their held words, that questions, messages, Stop and failures behave as D454 says - and nothing
about how well a real model advises. Every name, Act and figure here is invented.
"""
from datetime import date

import pytest

from nm.core_engine.retrieval import SearchUnavailable
from nm.engine import instructions as words
from nm.engine import loop
from nm.engine.held_law import Library
from nm.shared.budget_contracts import Completion
from nm.shared.model_port import ModelResult, SchemaViolation, Tier, Usage

ACT = "The Example Supply Act, 2001"


def provision(position, number, text, heading="Heading"):
    return {"chunk_id": f"EXAMPLE_{number}_{position}", "doc_type": "bare_act", "act_id": "EXAMPLE_SUPPLY_ACT_2001",
            "act_name": ACT, "section_number": number, "section_title": heading, "full_text": text}


def paragraph(position, number, text, case="CASE_A"):
    return {"chunk_id": f"{case}_P{number}", "doc_type": "case_law", "case_id": case, "case_name": "Alpha Traders v Beta Mills",
            "court": "Example High Court", "year": "2015", "citation": "2015 EX 1", "locator": str(number),
            "full_text": text}


def candidate(kind, position, row, segments=None):
    return {"id": f"{kind}:{position}", "kind": kind, "position": position, "corpus_revision": "rev-1",
            "title": row.get("act_name") or row.get("case_name"), "locator": "", "text": row["full_text"], "source": row,
            "context": {"segments": segments if segments is not None else [{"position": position, "row": row}]}}


SECTION_PART_1 = provision(10, "12", "12. (1) A supplier shall be paid within forty-five days of acceptance.", "Time for payment")
SECTION_PART_2 = provision(11, "12", "(2) Interest runs from the day after the forty-five days end.", "Time for payment")
WHOLE_12 = [{"position": 10, "row": SECTION_PART_1}, {"position": 11, "row": SECTION_PART_2}]
PARA_7 = paragraph(200, 7, "The period runs from acceptance, not from the invoice.")


class Library_:
    """A stand-in for the held-law search, answering by the words searched."""

    def __init__(self, fail=False):
        self.fail, self.searches, self.read = fail, [], []

    def search(self, queries, instruments=None, *, results=None, named=None):
        if self.fail:
            raise SearchUnavailable("store offline")
        self.searches.append((queries[0]["text"], instruments, named))
        found, named_entries = [], []
        if named:
            item = named[0]
            if item["section"] == "12":
                named_entries = [{**item, "state": "read", "found": ["provision:11"], "reason": ""}]
                found = [candidate("provision", 11, SECTION_PART_2, WHOLE_12)]
            else:
                named_entries = [{**item, "state": "not_held", "found": [], "reason": "The Act we hold has no such provision"}]
            return {"state": "ready", "candidates": [], "issues": [], "named": named_entries, "named_found": found,
                    "instruments": []}
        text = queries[0]["text"]
        if text.startswith("topic "):
            number = int(text.split()[1])
            found = [candidate("provision", 1000 + number, provision(1000 + number, str(50 + number), f"Rule {number}."))]
        elif "payment" in text:
            found = [candidate("provision", 10, SECTION_PART_1, WHOLE_12), candidate("judgment", 200, PARA_7)]
        return {"state": "ready", "candidates": found, "issues": [], "named": [], "named_found": [],
                "instruments": [{"name": name, "candidates": ["x"]} for name in instruments or ()]}

    def read_judgment(self, case_id):
        self.read.append(case_id)
        return {"corpus_revision": "rev-1", "paragraphs": [
            (199, paragraph(199, 6, "The supplier delivered in March.")), (200, PARA_7),
            (201, paragraph(201, 8, "The appeal is dismissed."))]}


class Script:
    """A scripted model: each call takes the next reply (a dict, or an error to raise)."""

    provider = "scripted"

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def context_budget(self, tier):
        return 1_000_000

    def structured(self, prompt, schema, tier, *, max_tokens=None):
        self.prompts.append((prompt, schema))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ModelResult(text=None, data=reply, tier=tier, provider="scripted", model="luna-test",
                           usage=Usage(tokens_in=1000, tokens_out=100, cost_usd=0.0002, cached_tokens=400), latency_ms=7,
                           completion=Completion.COMPLETE)


def look(*, searches=(), provisions=(), judgments=(), questions=(), ready=False):
    return {"searches": list(searches), "provisions": list(provisions), "whole_judgments": list(judgments),
            "questions": list(questions), "ready": ready}


ANSWER = {"understood": ["A supplier is owed for goods accepted."], "first_thing": "Send a demand.", "disputes": [],
          "need_from_you": []}

MATTER = loop.Matter(today=date(2026, 12, 8),
                     messages=(loop.Message("advocate", "My client supplied goods and was not paid. What can we do?"),),
                     papers=(loop.Paper("invoice.pdf", 1, "Invoice of 1 June 2026 for goods accepted on 3 June 2026."),
                             loop.Paper("letter.pdf", 1, "", readable=False)))


# ------------------------------------------------------------------ the held-law lookup

def test_a_provision_is_given_whole_under_one_label_however_it_is_reached():
    library = Library(Library_())
    found, notes = library.find("time for payment", [ACT])
    assert [p.label for p in found] == ["P1", "J1"]
    p1 = library.passages["P1"]
    assert p1.title == ACT and p1.locator == "s.12"
    assert "forty-five days of acceptance" in p1.text and "Interest runs" in p1.text
    # The same section asked for by name keeps its first label: the same held words are never given twice.
    again, _ = library.section(ACT, "12")
    assert [p.label for p in again] == ["P1"] and len(library.passages) == 2
    assert p1.source["positions"] == [10, 11] and p1.source["corpus_revision"] == "rev-1"


def test_a_provision_the_library_does_not_hold_is_said_so_never_filled():
    library = Library(Library_())
    found, notes = library.section(ACT, "99")
    assert found == [] and any("not in the library" in note for note in notes)


def test_a_judgment_is_read_whole_only_from_a_passage_given():
    search = Library_()
    library = Library(search)
    library.find("time for payment")
    whole, notes = library.judgment("J1")
    assert [p.label for p in whole] == ["J2"] and search.read == ["CASE_A"]
    assert "The appeal is dismissed." in whole[0].text and whole[0].locator == "the whole judgment"
    nothing, notes = library.judgment("J9")
    assert nothing == [] and notes


def test_a_search_that_finds_nothing_is_said_so():
    library = Library(Library_())
    found, notes = library.find("something not held")
    assert found == [] and any("found nothing" in note for note in notes)


# ------------------------------------------------------------------ the loop

def test_the_model_asks_reads_and_writes_from_the_law_it_was_given():
    model = Script(look(searches=[{"question": "time for payment", "acts": [ACT]}]), look(ready=True), ANSWER)
    work = loop.run(model, MATTER, loop.start(Library_()))
    assert work.answer == ANSWER and len(work.rounds) == 2
    first, second, write = (prompt for prompt, _ in model.prompts)
    # Papers and messages carry code's labels; an unreadable page says so and nothing more.
    assert "[M1] The advocate:" in first.user and "[D1] invoice.pdf, page 1" in first.user
    assert f"[D2] letter.pdf, page 1\n{words.UNREADABLE}" in first.user
    assert "[P1]" not in first.user
    # The law fetched is before the model in the next round and when it writes, under its labels.
    assert "[P1] " + ACT + ", s.12" in second.user and "[J1] Alpha Traders v Beta Mills" in write.user
    assert first.system == words.SYSTEM == write.system and write.operation == "engine.write"
    assert model.prompts[2][1] is words.WRITE_SCHEMA and model.prompts[0][1] is words.LOOK_UP_SCHEMA
    assert first.user.endswith(words.LOOK_UP.format(today="2026-12-08"))
    assert len(work.calls) == 3 and all(call["model"] == "luna-test" and call["cached"] == 400 for call in work.calls)


def test_the_conversation_is_marked_for_reuse_and_the_law_after_it():
    model = Script(look(searches=[{"question": "time for payment", "acts": []}]), look(ready=True), ANSWER)
    loop.run(model, MATTER, loop.start(Library_()))
    second = model.prompts[1][0]
    head = second.user[:second.cache_through]
    assert head.startswith(f"## {words.MATTER}") and "[P1]" not in head
    assert second.cache_also and "[J1]" in second.user[:second.cache_also[0]]


def test_an_unanswered_question_goes_on_as_its_assumption_and_an_answer_becomes_the_advocates_message():
    asked = {"question": "Was the delivery accepted in writing?", "why": "It starts the period.", "choices": ["Yes", "No"],
             "assume": "It was accepted on delivery."}
    other = {"question": "Is there a contract?", "why": "Terms may differ.", "choices": [], "assume": "No written contract."}
    model = Script(look(questions=[asked, other]), look(ready=True), ANSWER)
    work = loop.run(model, MATTER, loop.start(Library_()), ask=lambda questions: ["Yes, on 3 June.", None])
    second = model.prompts[1][0].user
    assert "[M2] The advocate:\n" + words.ANSWERED + ": Was the delivery accepted in writing?\nYes, on 3 June." in second
    assert words.UNANSWERED in second and "Is there a contract? (you said you would assume: No written contract.)" in second
    assert "Was the delivery accepted in writing? (you said" not in second
    assert [q["answer"] for q in work.questions] == ["Yes, on 3 June.", None]
    # With no one to ask, every question goes on as its assumption.
    model = Script(look(questions=[asked]), look(ready=True), ANSWER)
    work = loop.run(model, MATTER, loop.start(Library_()))
    assert work.questions[0]["answer"] is None and "you said you would assume" in model.prompts[2][0].user


def test_a_message_sent_while_nm_works_is_read_at_its_next_step():
    sent = [["Also, they paid part of it on 1 July."], []]
    model = Script(look(ready=True), ANSWER)
    loop.run(model, MATTER, loop.start(Library_()), arriving=lambda: sent.pop(0) if sent else [])
    assert "[M2] The advocate:\nAlso, they paid part of it on 1 July." in model.prompts[0][0].user


def test_stop_keeps_the_work_and_continue_goes_on_from_it():
    pressed = [False, True]
    model = Script(look(searches=[{"question": "time for payment", "acts": []}]), look(ready=True), ANSWER)
    work = loop.start(Library_())
    with pytest.raises(loop.Paused) as stopped:
        loop.run(model, MATTER, work, stopping=lambda: pressed.pop(0) if pressed else False)
    assert stopped.value.reason == "stopped" and stopped.value.work is work
    assert len(work.rounds) == 1 and "P1" in work.library.passages and work.answer is None
    loop.run(model, MATTER, work)
    assert work.answer == ANSWER and len(model.prompts) == 3


def test_the_held_law_out_of_reach_gives_no_legal_answer():
    model = Script(look(searches=[{"question": "time for payment", "acts": []}]), ANSWER)
    with pytest.raises(loop.Paused) as paused:
        loop.run(model, MATTER, loop.start(Library_(fail=True)))
    assert paused.value.reason == "law" and paused.value.work.answer is None and len(model.prompts) == 1


def test_a_reply_out_of_shape_is_asked_once_more_then_the_turn_pauses():
    model = Script(SchemaViolation("bad"), look(ready=True), ANSWER)
    work = loop.run(model, MATTER, loop.start(Library_()))
    assert work.answer == ANSWER and [call["failed"] for call in work.calls] == ["SchemaViolation", "", ""]
    model = Script(SchemaViolation("bad"), SchemaViolation("bad again"))
    with pytest.raises(loop.Paused) as paused:
        loop.run(model, MATTER, loop.start(Library_()))
    assert paused.value.reason == "model"


def test_the_loop_cannot_run_for_ever():
    # A model that keeps asking for new law and never says it is ready is asked to write after MOST_ROUNDS.
    replies = [look(searches=[{"question": f"topic {n}", "acts": []}]) for n in range(loop.MOST_ROUNDS)]
    model = Script(*replies, ANSWER)
    work = loop.run(model, MATTER, loop.start(Library_()))
    assert work.answer == ANSWER and len(work.rounds) == loop.MOST_ROUNDS
    # One that asks only for law already given is asked to write after IDLE_ROUNDS more rounds.
    again = look(searches=[{"question": "time for payment", "acts": []}])
    model = Script(*[again] * (1 + loop.IDLE_ROUNDS), ANSWER)
    work = loop.run(model, MATTER, loop.start(Library_()))
    assert work.answer == ANSWER and len(work.rounds) == 1 + loop.IDLE_ROUNDS


def test_the_effort_the_advocate_chose_goes_with_every_call():
    model = Script(look(ready=True), ANSWER)
    loop.run(model, MATTER, loop.start(Library_()), effort="high", tier=Tier.HARD)
    assert [prompt.effort for prompt, _ in model.prompts] == ["high", "high"]
    with pytest.raises(ValueError):
        loop.run(Script(), MATTER, loop.start(Library_()), effort="extreme")
