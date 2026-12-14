"""The independent review and corrections after it (Revamped build plan R6.1, R6.2, R4.18; D504, D505, D526), offline with a
scripted model.

Phase 1: the reviewer alone - how it opens and what it reads, its report and code's checks on it, another move refused, its
failures and Continue. Phase 2: the review in the lead - every reply reviewed before it is shown, faults sent back with nothing
of the reply shown, the correction reviewed again with the earlier report, a point still faulty after two corrections held back
in the reply or the case file, and a review paused and taken up."""
import json

import pytest

from nm.engine import instructions as words
from nm.engine import lead as lead_engine
from nm.engine import review, search_agent
from nm.engine.lead import Paused, Review, Work, hold_back, offered
from nm.engine.library import Result
from nm.engine.library_tools import LibraryTools
from nm.shared.model_port import ProviderUnavailable
from tests.test_new_engine_lead import (
    MATTER,
    READ_SECTION,
    TODAY,
    Library,
    Reader,
    Scripted,
    entry,
    question,
    working_of,
)
from tests.test_new_engine_search_agent import P1, Held, words_search

OTHERS = (*search_agent.moves(), *review.moves())
REPLY = "Notice is needed [P1].  The tenant  must pay by the fifth."
CASE_FILE = [entry("X1", state="findings shown", why_no_findings="")]


def report(*faults):
    """Each fault as (words, fault, sources)."""
    return [("report_faults", {"faults": [{"words": w, "fault": f, "sources": list(s)} for w, f, s in faults]})]


def check(model, *, reply=REPLY, law=(P1,), arrived=(), earlier=(), limits=(), questions=(), shown=(), work=None, **given):
    every = offered(reader=LibraryTools(Held(words=[])), others=OTHERS)
    return review.run(model, MATTER, reply=reply, case_file=CASE_FILE, law=list(law), arrived=list(arrived),
                      earlier=list(earlier), offered=every, limits=list(limits), questions=list(questions), shown=list(shown),
                      today=TODAY, work=work, **given)


# ---------------------------------------------------------------------------------------------------------------- phase 1


def test_the_reviewer_opens_as_every_agent_does_then_reads_the_law_the_case_file_and_the_reply():
    model = Scripted(report())
    limit = working_of("2026-12-16", 7)
    found = check(model, arrived=[{"label": "M2", "text": "The tenant paid half."}],
                  earlier=[{"words": "", "fault": "The notice period is missing.", "sources": ["P1"]}],
                  limits=[limit], questions=[question()], shown=["I am reading the notice provision first."])
    prompt = model.seen[0]["prompt"]
    lead_prompt = lead_engine._prompt(MATTER, Work(), None, TODAY, False)
    assert prompt.system == words.SHARED and prompt.user[:prompt.cache_through] == lead_prompt.user[:lead_prompt.cache_through]
    assert prompt.user[prompt.cache_through:] == "\n\n".join([
        words.REVIEWER, words.TODAY.format(today="2026-12-09"),
        f"{words.ARRIVED_FOR_REVIEW}\n[M2] {words.ADVOCATE}:\nThe tenant paid half.",
        words.LAW_BEFORE_LEAD.format(passages=lead_engine.library_tools.show(P1)),
        words.CASE_FILE_FOR_REVIEW.format(case_file=json.dumps(CASE_FILE, ensure_ascii=False, indent=1)),
        words.EARLIER_REVIEW.format(faults=words.FAULT_MISSING.format(fault="The notice period is missing.") + " " +
                                    words.FAULT_SOURCES.format(sources="P1")),
        words.SHOWN_EARLIER.format(shown="I am reading the notice provision first."),
        words.ALSO_FOR_REVIEW.format(also=json.dumps({"time_limits": [limit], "questions": [question()]},
                                                     ensure_ascii=False, indent=1)),
        words.MESSAGE_FOR_REVIEW.format(message=REPLY)])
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


def test_words_of_a_question_put_to_the_advocate_may_be_faulted():
    found = check(Scripted(report(("Time runs from it.", "Time runs from the notice.", []))), questions=[question()])
    assert found.faults[0]["words"] == "Time runs from it." and found.dropped == ()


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
        review.run(model, MATTER, reply="Noted.", case_file=[], law=[], offered=offered(), today=TODAY)


# ---------------------------------------------------------------------------------------------------------------- phase 2


def lead(model, work, reviewer, **given):
    saved = []

    def send(*, reply, case_file, law, arrived, earlier, offered, limits, questions, shown, work=None):
        return review.run(reviewer, MATTER, reply=reply, case_file=case_file, law=law, arrived=arrived, earlier=earlier,
                          offered=offered, limits=limits, questions=questions, shown=shown, today=TODAY, work=work)

    given.setdefault("library", Library())
    given.setdefault("checked", False)
    done = lead_engine.run(model, MATTER, work, today=TODAY, review=send, others=OTHERS,
                           save=lambda w: saved.append(w.to_json()), **given)
    return done, saved


def test_a_reply_the_review_finds_clean_is_shown_and_the_review_kept_with_the_turn():
    reviewer = Scripted(report())
    work, _ = lead(Scripted("Notice is needed [P1]."), Work(case_file={"X1": entry("X1", state="findings shown")}), reviewer)
    assert '"state": "findings shown"' in reviewer.seen[0]["prompt"].user
    assert reviewer.seen[0]["tools"] == [*[n for n in words.LEAD_MOVES if n != "send_opposing_counsel"], "hand_back",
                                         "report_faults"]
    assert [spoken["data"]["text"] for spoken in work.spoken] == ["Notice is needed [P1]."] and work.waiting
    assert [call["agent"] for call in work.calls] == ["lead", "reviewer"]
    assert work.reviews == [{"call_id": "reply1", "kind": "reply", "round": 0, "faults": [], "dropped": []}]


def test_faults_send_the_reply_back_with_nothing_shown_and_the_correction_is_reviewed_with_the_earlier_report():
    fault = ("A monthly lease of a shop", "The papers do not say the lease is monthly.", ["M1"])
    reviewer = Scripted(report(fault), report())
    model = Scripted("A monthly lease of a shop [M1].", "A lease of a shop [M1].")
    work, saved = lead(model, Work(), reviewer)
    told = work.messages[1]
    assert (told.role, told.text) == ("user", "\n".join([words.REVIEW_FOUND, words.FAULT_IN.format(
        words=fault[0], fault=fault[1]) + " " + words.FAULT_SOURCES.format(sources="M1")]))
    assert Work.from_json(saved[0]).spoken == [], "nothing of it is shown"
    assert words.EARLIER_REVIEW.split(";")[0] in reviewer.seen[1]["prompt"].user
    assert [each["round"] for each in work.reviews] == [0, 1] and work.corrections == 0 and work.last_faults == []
    assert [spoken["data"]["text"] for spoken in work.spoken] == ["A lease of a shop [M1]."] and work.waiting


def test_a_point_still_faulty_after_two_corrections_is_held_back_and_the_rest_shown():
    reply = "Notice is needed [P1]. The tenant must pay by the fifth. Rent is monthly."
    faults = (("must pay by the fifth", "The lease says the first.", ["M1"]), ("", "Part payment is not addressed.", []))
    reviewer = Scripted(report(*faults), report(*faults), report(*faults))
    work, _ = lead(Scripted(reply, reply, reply), Work(), reviewer)
    shown = work.spoken[0]
    assert shown["data"]["text"] == ("Notice is needed [P1]. " + words.HELD_BACK.format(fault="The lease says the first.")
                                     + " Rent is monthly.")
    assert shown["data"]["not_put_right"] == [words.NOT_PUT_RIGHT.format(fault="Part payment is not addressed.")]
    assert [each["placed"] for each in shown["held_back"]] == [True, False]
    assert shown["written"] == reply, "saved as the lead wrote it as well as released (D515 (2))"
    assert [each["round"] for each in work.reviews] == [0, 1, 2] and work.corrections == 0 and work.waiting


def test_a_point_still_faulty_in_the_case_file_is_held_back_there():
    fault = ("Rent is monthly.", "The papers do not show it.", [])
    reviewer = Scripted(report(fault), report(fault), report(fault))
    work, _ = lead(Scripted("Noted.", "Noted.", "Noted."), Work(case_file={"X1": entry("X1", strong="Rent is monthly.")}),
                   reviewer)
    assert work.case_file["X1"]["strong"] == words.HELD_BACK.format(fault=fault[1])
    assert work.spoken[0]["data"]["text"] == "Noted." and work.spoken[0]["held_back"][0]["placed"]


def test_words_beside_actions_the_review_faults_are_not_shown_and_the_lead_goes_on():
    fault = ("Rent is monthly.", "The papers do not show it.", [])
    reviewer = Scripted(report(fault), report())
    model = Scripted(("Rent is monthly.", [READ_SECTION]), "Noted.")
    work, _ = lead(model, Work(), reviewer, reader=Reader())
    assert [message.role for message in work.messages] == ["assistant", "tool", "user", "assistant"]
    assert work.messages[2].text.startswith(words.REVIEW_FOUND)
    assert [spoken["data"]["text"] for spoken in work.spoken] == ["Noted."]


def test_the_lead_is_told_what_was_held_back_from_words_shown_on_the_way():
    fault = ("Rent is monthly.", "The papers do not show it.", [])
    reviewer = Scripted(report(fault), report(fault), report(fault), report())
    reads = [("Rent is monthly.", [READ_SECTION])] * 3
    work, _ = lead(Scripted(*reads, "Noted."), Work(), reviewer, reader=Reader())
    assert work.spoken[0]["data"]["text"] == words.HELD_BACK.format(fault=fault[1])
    assert words.SHOWN_HELD_BACK.format(count=1) in [message.text for message in work.messages]
    assert [spoken["data"]["text"] for spoken in work.spoken][1:] == ["Noted."]


def test_a_review_paused_is_kept_with_the_reply_and_taken_up_on_continue_with_nothing_shown_twice():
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

    model = Scripted("Noted.")
    with pytest.raises(Paused) as paused:
        lead_engine.run(model, MATTER, Work(), library=Library(), review=send, others=OTHERS, today=TODAY, checked=False)
    kept = Work.from_json(paused.value.work.to_json())
    assert kept.spoken == [] and kept.said == {"words": "Noted.", "closing": True}
    assert kept.kept_moves["reply"]["review"]["paused"] == "model_failed"
    done = lead_engine.run(model, MATTER, kept, library=Library(), review=send, others=OTHERS, today=TODAY, checked=False)
    assert asked == [None, '{"kept": true}'] and len(model.seen) == 1 and [s["data"]["text"] for s in done.spoken] == ["Noted."]
    assert [call["agent"] for call in done.calls].count("reviewer") == 2 and done.kept_moves == {}


def test_holding_back_keeps_the_other_sentences_and_lines_and_takes_every_sentence_the_words_cross():
    data = {"text": "First point.\nSecond point is wrong. It goes on.  Third point."}
    held, what = hold_back(data, [{"words": "wrong. It goes", "fault": "F.", "sources": []}])
    assert held["text"] == "First point.\n" + words.HELD_BACK.format(fault="F.") + "  Third point."
    assert data["text"].startswith("First point.\nSecond"), "the reply as written is left alone"
    assert what == [{"words": "wrong. It goes", "fault": "F.", "sources": [], "placed": True}]
    listed, _ = hold_back({"text": "- Rent is due.\n- Rent is monthly\n- Notice is needed."},
                          [{"words": "monthly", "fault": "F.", "sources": []}])
    assert listed["text"] == "- Rent is due.\n" + words.HELD_BACK.format(fault="F.") + "\n- Notice is needed."


def test_the_review_reads_the_law_the_lead_read():
    reviewer = Scripted(report())
    tools = LibraryTools(Held(provision=[Result("provision", shown=(P1,))]))
    model = Scripted([("read_provision", {"act": "The Example Tenancy Act, 1999", "number": "106"})], "Noted.")
    lead(model, Work(), reviewer, reader=tools)
    assert words.LAW_BEFORE_LEAD.format(passages=lead_engine.library_tools.show(P1)) in reviewer.seen[0]["prompt"].user


def test_the_review_sees_which_question_an_answer_given_while_nm_worked_answers():
    sent = review._sent("Noted.", [], [], [{"label": "M2", "text": "On 1 March.", "question": "When?"},
                                           {"label": "M3", "text": "He paid half."}], [], [], [], [])
    assert "\n".join([words.ARRIVED_FOR_REVIEW, words.ANSWERED_FOR_REVIEW.format(question="When?"),
                      f"[M2] {words.ADVOCATE}:", "On 1 March.", f"[M3] {words.ADVOCATE}:", "He paid half."]) in sent
