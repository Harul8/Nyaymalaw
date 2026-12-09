"""The independent review and corrections after it (Revamped build plan R6.1, R6.2; D504, D505; 9 Dec 2026), offline with a
scripted model.

Phase 1: the reviewer alone - how it opens and what it reads, its report and code's checks on it, another move refused, its
failures and Continue. Phase 2: the review in the lead - which messages are reviewed, a clean message shown, faults sent back with
nothing of the message kept, the correction reviewed again with the earlier report, a point still faulty after two corrections
held back, and a review paused and taken up."""
import json

import pytest

from nm.engine import instructions as words
from nm.engine import lead as lead_engine
from nm.engine import review, search_agent
from nm.engine.lead import Paused, Review, Work, hold_back, needs_review, offered
from nm.engine.library import Result
from nm.engine.library_tools import LibraryTools
from nm.shared.model_port import ProviderUnavailable
from tests.test_new_engine_lead import (
    MATTER,
    TODAY,
    Library,
    Scripted,
    entry,
    findings,
    question,
    read_back,
)
from tests.test_new_engine_search_agent import P1, Held, words_search

OTHERS = (*search_agent.moves(), *review.moves())
MESSAGE = {"dispute": "X1", "law_and_facts": "Notice is needed [P1].  The tenant  must pay by the fifth.",
           "strong_and_weak": "Strong.", "other_side": "None."}
CASE_FILE = [entry("X1", state="findings shown", why_no_findings="")]


def report(*faults):
    """Each fault as (words, fault, sources)."""
    return [("report_faults", {"faults": [{"words": w, "fault": f, "sources": list(s)} for w, f, s in faults]})]


def check(model, *, kind="dispute_findings", message=MESSAGE, law=(P1,), arrived=(), earlier=(), work=None, **given):
    tools = LibraryTools(Held(words=[]))
    every = offered(reader=tools, others=OTHERS)
    return review.run(model, MATTER, kind=kind, message=message, case_file=CASE_FILE, law=list(law), arrived=list(arrived),
                      earlier=list(earlier), offered=every, today=TODAY, work=work, **given)


# ---------------------------------------------------------------------------------------------------------------- phase 1


def test_the_reviewer_opens_as_every_agent_does_then_reads_the_law_the_case_file_and_the_message():
    model = Scripted(report())
    found = check(model, arrived=[{"label": "M2", "text": "The tenant paid half."}],
                  earlier=[{"words": "", "fault": "The notice period is missing.", "sources": ["P1"]}])
    prompt = model.seen[0]["prompt"]
    lead_prompt = lead_engine._prompt(MATTER, Work(), None, TODAY)
    assert prompt.system == words.SHARED and prompt.user[:prompt.cache_through] == lead_prompt.user[:lead_prompt.cache_through]
    assert prompt.user[prompt.cache_through:] == "\n\n".join([
        words.REVIEWER, words.TODAY.format(today="2026-12-09"),
        f"{words.ARRIVED_FOR_REVIEW}\n[M2] {words.ADVOCATE}:\nThe tenant paid half.",
        words.LAW_BEFORE_LEAD.format(passages=lead_engine.library_tools.show(P1)),
        words.CASE_FILE_FOR_REVIEW.format(case_file=json.dumps(CASE_FILE, ensure_ascii=False, indent=1)),
        words.EARLIER_REVIEW.format(faults=words.FAULT_MISSING.format(fault="The notice period is missing.") + " " +
                                    words.FAULT_SOURCES.format(sources="P1")),
        words.MESSAGE_FOR_REVIEW.format(kind="findings on a dispute", message=json.dumps(MESSAGE, ensure_ascii=False, indent=1))])
    assert found == Review((), (), tuple(found.calls)) and [call["agent"] for call in found.calls] == ["reviewer"]
    assert prompt.operation == "engine.review"


def test_a_fault_is_kept_with_its_words_matched_with_spacing_evened_out_and_its_sources():
    found = check(Scripted(report(("The tenant must pay by the fifth.", "The lease says the first.", ["M1", "P1"]))))
    assert found.faults == ({"words": "The tenant must pay by the fifth.", "fault": "The lease says the first.",
                             "sources": ["M1", "P1"]},) and found.dropped == ()


def test_words_not_written_and_labels_not_given_are_named_back_once_then_the_fault_is_kept_with_what_checks_out():
    bad = ("The rent is ten.", "No figure is given.", ["M1", "P9"])
    model = Scripted(report(bad), report(bad))
    found = check(model)
    assert model.seen[1]["messages"][-1].text == "\n".join([
        words.NOT_IN_MESSAGE.format(words='"The rent is ten."'), words.NO_SUCH_SOURCE.format(labels="P9"), words.REPORT_AGAIN])
    assert found.faults == ({"words": "", "fault": "No figure is given.", "sources": ["M1"]},)
    assert found.dropped == ({"words": "The rent is ten."}, {"label": "P9"})


def test_a_message_the_advocate_sent_while_nm_worked_may_be_cited():
    found = check(Scripted(report(("", "The part payment is not addressed.", ["M2"]))),
                  arrived=[{"label": "M2", "text": "The tenant paid half."}])
    assert found.faults[0]["sources"] == ["M2"] and found.dropped == ()


def test_another_move_is_refused_once_and_the_reviewer_is_then_offered_only_its_report():
    model = Scripted(words_search(), report())
    check(model)
    assert model.seen[1]["messages"][-1].text == words.NOT_YOUR_MOVE and model.seen[1]["tools"] == ["report_faults"]


def test_no_report_after_three_calls_is_out_of_shape():
    model = Scripted(words_search(), [], [])
    with pytest.raises(Paused) as paused:
        check(model)
    assert paused.value.why == "out_of_shape" and len(model.seen) == 3


def test_a_failed_call_pauses_the_review_and_continue_goes_on_with_the_same_opening():
    model = Scripted(ProviderUnavailable("down"), report())
    with pytest.raises(Paused) as paused:
        check(model)
    assert paused.value.why == "model_failed"
    check(model, law=(), work=paused.value.work.to_json())
    assert model.seen[1]["prompt"] == model.seen[0]["prompt"]


def test_stop_pauses_the_review_before_a_call_and_it_must_be_offered_its_report():
    model = Scripted(report())
    with pytest.raises(Paused):
        check(model, stopping=lambda: True)
    assert not model.seen
    with pytest.raises(ValueError, match="one list"):
        review.run(model, MATTER, kind="short_answer", message={}, case_file=[], law=[], offered=offered(), today=TODAY)


# ---------------------------------------------------------------------------------------------------------------- phase 2


@pytest.mark.parametrize("kind, arguments, reviewed", [
    ("read_back", read_back()[1], True), ("dispute_findings", findings()[1], True), ("full_advice", {}, True),
    ("short_answer", {}, True),
    ("ask_questions", {"questions": [question()]}, False),
    ("ask_questions", {"questions": [question(), {**question(), "would_assume": "That notice was served on 1 March."}]},
     True)])
def test_which_messages_are_reviewed(kind, arguments, reviewed):
    assert needs_review(kind, arguments) is reviewed


def lead(model, work, reviewer, **given):
    saved = []

    def send(*, kind, message, case_file, law, arrived, earlier, offered, coverage=None, work=None):
        return review.run(reviewer, MATTER, kind=kind, message=message, case_file=case_file, law=law, arrived=arrived,
                          earlier=earlier, offered=offered, coverage=coverage, today=TODAY, work=work)

    given.setdefault("library", Library())
    given.setdefault("checked", False)
    done = lead_engine.run(model, MATTER, work, today=TODAY, review=send, others=OTHERS,
                           save=lambda w: saved.append(w.to_json()), **given)
    return done, saved


def test_a_message_the_review_finds_clean_is_shown_and_the_review_kept_with_the_turn():
    reviewer = Scripted(report())
    work, _ = lead(Scripted([findings()]), Work(case_file={"X1": entry("X1")}), reviewer)
    sent = reviewer.seen[0]["prompt"].user
    assert '"state": "findings shown"' in sent and '"case_file"' not in sent.split(words.MESSAGE_FOR_REVIEW[:9])[-1]
    assert reviewer.seen[0]["tools"] == [*[n for n in words.LEAD_MOVES if n != "send_opposing_counsel"], "hand_back",
                                         "report_faults"]
    assert work.spoken[0]["kind"] == "dispute_findings" and work.messages[1].text == words.SHOWN
    assert [call["agent"] for call in work.calls] == ["lead", "reviewer"]
    assert work.reviews == [{"call_id": work.spoken[0]["call_id"], "kind": "dispute_findings", "round": 0, "faults": [],
                             "dropped": []}]


def test_faults_send_the_message_back_with_nothing_kept_and_the_correction_is_reviewed_with_the_earlier_report():
    fault = ("A monthly lease of a shop", "The papers do not say the lease is monthly.", ["M1"])
    reviewer = Scripted(report(fault), report())
    model = Scripted([read_back(entry())], [read_back(entry())])
    work, saved = lead(model, Work(), reviewer)
    told = work.messages[1].text
    assert told == "\n".join([words.REVIEW_FOUND, words.FAULT_IN.format(words=fault[0], fault=fault[1]) + " " +
                              words.FAULT_SOURCES.format(sources="M1")])
    assert Work.from_json(saved[0]).case_file == {} and Work.from_json(saved[0]).spoken == [], "nothing of it stays"
    assert words.EARLIER_REVIEW.split(";")[0] in reviewer.seen[1]["prompt"].user
    assert list(work.case_file) == ["X1"] and work.messages[3].text.count("X1 = Rent arrears") == 1
    assert [each["round"] for each in work.reviews] == [0, 1] and work.corrections == 0 and work.last_faults == []
    assert len(work.spoken) == 1 and work.waiting


def test_a_point_still_faulty_after_two_corrections_is_held_back_and_the_rest_shown():
    message = findings()
    message[1]["law_and_facts"] = "Notice is needed [P1]. The tenant must pay by the fifth. Rent is monthly."
    faults = (("must pay by the fifth", "The lease says the first.", ["M1"]), ("", "Part payment is not addressed.", []))
    reviewer = Scripted(report(*faults), report(*faults), report(*faults))
    work, _ = lead(Scripted([message], [message], [message]), Work(case_file={"X1": entry("X1")}), reviewer)
    shown = work.spoken[0]
    assert shown["data"]["law_and_facts"] == ("Notice is needed [P1]. " + words.HELD_BACK.format(
        fault="The lease says the first.") + " Rent is monthly.")
    assert shown["data"]["not_put_right"] == [words.NOT_PUT_RIGHT.format(fault="Part payment is not addressed.")]
    assert [each["placed"] for each in shown["held_back"]] == [True, False]
    assert shown["written"]["law_and_facts"] == message[1]["law_and_facts"] and "not_put_right" not in shown["written"], (
        "saved as the lead wrote it as well as released (D515 (2))")
    assert work.messages[-1].text == words.SHOWN_HELD_BACK.format(count=2) and work.waiting
    assert [each["round"] for each in work.reviews] == [0, 1, 2] and work.corrections == 0


def test_questions_that_only_ask_are_shown_unreviewed_and_questions_with_an_assumption_are_reviewed():
    reviewer = Scripted(report())
    ask = ("ask_questions", {"questions": [question()], "then": "wait", "case_file": []})
    work, _ = lead(Scripted([ask]), Work(), reviewer)
    assert not reviewer.seen and work.spoken and work.reviews == []
    assume = ("ask_questions", {"questions": [{**question(), "would_assume": "Notice was served on 1 March."}], "then": "wait",
                                "case_file": []})
    work, _ = lead(Scripted([assume]), Work(), reviewer)
    assert len(reviewer.seen) == 1 and work.spoken and len(work.reviews) == 1


def test_a_review_paused_is_kept_with_the_message_and_taken_up_on_continue_with_nothing_put_in_twice():
    class ReviewWork:
        calls = [{"agent": "reviewer", "failed": "ProviderUnavailable"}]

        def to_json(self):
            return '{"kept": true}'

    asked = []

    def send(*, work=None, **given):
        asked.append(work)
        if work is None:
            raise Paused("model_failed", ReviewWork())
        return Review((), (), ({"agent": "reviewer", "failed": "ProviderUnavailable"}, {"agent": "reviewer", "failed": None}))

    model = Scripted([read_back(entry())])
    with pytest.raises(Paused) as paused:
        lead_engine.run(model, MATTER, Work(), library=Library(), review=send, others=OTHERS, today=TODAY, checked=False)
    kept = Work.from_json(paused.value.work.to_json())
    assert kept.case_file == {} and list(kept.kept_moves.values())[0]["review"]["paused"] == "model_failed"
    done = lead_engine.run(model, MATTER, kept, library=Library(), review=send, others=OTHERS, today=TODAY,
                           checked=False)
    assert asked == [None, '{"kept": true}'] and len(model.seen) == 1 and list(done.case_file) == ["X1"]
    assert [call["agent"] for call in done.calls].count("reviewer") == 2 and done.kept_moves == {}


def test_holding_back_keeps_the_other_sentences_and_their_spacing_and_takes_every_sentence_the_words_cross():
    data = {"advice": "First point.\nSecond point is wrong. It goes on.  Third point."}
    held, what = hold_back(data, [{"words": "wrong. It goes", "fault": "F.", "sources": []}])
    assert held["advice"] == "First point.\n" + words.HELD_BACK.format(fault="F.") + "  Third point."
    assert data["advice"].startswith("First point.\nSecond"), "the message as written is left alone"
    assert what == [{"words": "wrong. It goes", "fault": "F.", "sources": [], "placed": True}]


def test_the_review_reads_the_law_the_lead_read():
    reviewer = Scripted(report())
    tools = LibraryTools(Held(provision=[Result("provision", shown=(P1,))]))
    model = Scripted([("read_provision", {"act": "The Example Tenancy Act, 1999", "number": "106"})], [findings()])
    lead(model, Work(case_file={"X1": entry("X1")}), reviewer, reader=tools)
    assert words.LAW_BEFORE_LEAD.format(passages=lead_engine.library_tools.show(P1)) in reviewer.seen[0]["prompt"].user


def test_the_review_sees_which_question_an_answer_given_while_nm_worked_answers():
    sent = review._sent("dispute_findings", {}, [], [], [{"label": "M2", "text": "On 1 March.", "question": "When?"},
                                                         {"label": "M3", "text": "He paid half."}], [])
    text = sent if isinstance(sent, str) else "\n".join(sent)
    assert "\n".join([words.ARRIVED_FOR_REVIEW, words.ANSWERED_FOR_REVIEW.format(question="When?"),
                      f"[M2] {words.ADVOCATE}:", "On 1 March.", f"[M3] {words.ADVOCATE}:", "He paid half."]) in text
