"""One turn of the new engine put together from the application's ports (Revamped build plan R8.1, R8.2's first part; D520).

On a throwaway store, with a scripted model and an invented matter: no model is called and nothing is paid for.
"""
from __future__ import annotations

import pytest

from nm.core_engine import conversation
from nm.core_engine.conversation import ConversationRefused
from nm.engine import instructions as words
from nm.engine import turn
from nm.shared.model_port import RateLimited
from nm.shared.store_file_store import FileMatterStore
from tests.test_new_engine_counsel import hand_over
from tests.test_new_engine_lead import TODAY, Scripted, entry, question, read_back, search
from tests.test_new_engine_library import parts  # noqa: F401  (the stand-in library's fixture)
from tests.test_new_engine_review import report
from tests.test_new_engine_search_agent import hand_back

KEY = "new-engine-turn-" + "k" * 32
ADVOCATE = "advocate-1"
MESSAGE = "My client's tenant has not paid rent for three months."


@pytest.fixture
def store(tmp_path):
    return FileMatterStore(tmp_path / "store", key=KEY)


def sent(store, model, parts, **given):  # noqa: F811
    search_, cases = parts
    given.setdefault("turn_id", "t1")
    given.setdefault("message", MESSAGE)
    return turn.send(store, model, search=search_, cases=cases, advocate_id=ADVOCATE, session_current=lambda: True,
                     today=TODAY, **given)


def continued(store, model, parts, chat_id, turn_id="t1", **given):  # noqa: F811
    search_, cases = parts
    return turn.continue_turn(store, model, search=search_, cases=cases, advocate_id=ADVOCATE, chat_id=chat_id,
                              turn_id=turn_id, session_current=lambda: True, today=TODAY, **given)


def saved(store, chat_id):
    return store.load(conversation.chat_matter_id(ADVOCATE, chat_id))


def ask(*questions_, then="wait"):
    return "ask_questions", {"questions": list(questions_), "then": then, "case_file": []}


def test_a_first_message_is_read_back_reviewed_saved_as_the_new_engines_and_reopened_exactly_as_saved(store, parts):  # noqa: F811
    model = Scripted([read_back(entry())], report())
    answer = sent(store, model, parts)
    assert answer["committed"] == "committed" and answer["replayed"] is False and not model.steps
    assert [(part["kind"], part["text"]) for part in answer["elements"]] == [
        ("HEADING", "What I understood"), ("TEXT", "A monthly lease of a shop [M1]."),
        ("HEADING", "The disputes as I see them"), ("TEXT", "Rent arrears: Is the rent due?")]
    matter = saved(store, answer["chat_id"])
    assert conversation.made_by_new_engine(matter), "marked as the new engine's in the turn's commit (D481, D520 (3))"
    assert conversation.work_of(matter) is None, "the kept work goes in the same write"
    [row] = conversation.checked_rows(matter, ADVOCATE)
    assert row["response"] == answer and row["message"] == MESSAGE
    [work] = row["work"]
    assert [spoken["kind"] for spoken in work["spoken"]] == ["read_back"] and list(work["case_file"]) == ["X1"]
    assert [call["agent"] for call in work["calls"]] == ["lead", "reviewer"], "the review ran on the turn's model"
    assert row["records"]["labels"]["M1"]["kind"] == "message"
    assert set(row["records"]["instructions"]) == {"lead", "search_agent", "opposing_counsel", "reviewer", "all"}
    assert set(row["records"]["stores"]) >= {"acts", "judgments", "meaning_model", "searched"}
    assert answer["metrics"]["llm_calls"] == 2 and answer["metrics"]["accounts"]["turn"]["calls"] == 2
    again = sent(store, Scripted(), parts)
    assert again["replayed"] is True and again["elements"] == answer["elements"], "a saved turn comes back as saved (P46)"


def test_a_paused_turn_keeps_its_work_beside_the_conversation_and_continue_finishes_it(store, parts):  # noqa: F811
    with pytest.raises(turn.TurnPaused) as paused:
        sent(store, Scripted(RateLimited("busy")), parts)
    assert paused.value.why == "service_busy" and paused.value.turn_id == "t1"
    chat_id = paused.value.chat_id
    matter = saved(store, chat_id)
    assert conversation.made_by_new_engine(matter), "shown while its first turn is paused"
    assert matter.brain_chat == () and turn.kept_turn(matter) == {"turn_id": "t1", "message": MESSAGE, "documents": [],
                                                                   "choice": [], "paused": "service_busy", "elements": []}
    assert len(conversation.work_of(matter)["work"]["calls"]) == 1, "the failed call is kept on the record"
    with pytest.raises(ConversationRefused) as refused:
        sent(store, Scripted(), parts, turn_id="t2", chat_id=chat_id, message="Another question.")
    assert refused.value.code == "turn_kept" and refused.value.why == turn.KEPT_FIRST
    model = Scripted([read_back(entry())], report())
    answer = continued(store, model, parts, chat_id)
    assert answer["turn_id"] == "t1" and answer["chat_id"] == chat_id and not model.steps
    matter = saved(store, chat_id)
    assert conversation.work_of(matter) is None and len(matter.brain_chat) == 1
    assert len(matter.brain_chat[0]["work"][0]["calls"]) == 3, "the failed call and the two after it"
    with pytest.raises(ConversationRefused) as nothing:
        continued(store, Scripted(), parts, chat_id)
    assert nothing.value.code == "nothing_to_continue"


def test_the_same_message_sent_again_while_its_work_is_kept_goes_on_from_that_work(store, parts):  # noqa: F811
    with pytest.raises(turn.TurnPaused) as paused:
        sent(store, Scripted(RateLimited("busy")), parts)
    model = Scripted([read_back(entry())], report())
    answer = sent(store, model, parts, chat_id=paused.value.chat_id)
    assert answer["turn_id"] == "t1" and len(saved(store, answer["chat_id"]).brain_chat[0]["work"][0]["calls"]) == 3


def test_the_next_message_starts_from_the_case_file_the_last_saved_turn_left_so_the_leads_moves_are_carried_out(store, parts):  # noqa: F811
    # D523: in the first run on a real model the second turn began with an empty case file, so every move that named a dispute
    # was thrown away unsaid and the lead read the law itself until the turn paused.
    first = sent(store, Scripted([read_back(entry())], report()), parts)
    model = Scripted([search(("X1", "What notice ends a monthly tenancy?"))],
                     hand_back(not_found="No held provision on notice was found."), [ask(question())])
    answer = sent(store, model, parts, chat_id=first["chat_id"], turn_id="t2", expected_version=None,
                  message="Yes, that is right.")
    assert not model.steps
    opening = model.seen[0]["prompt"].user
    assert words.CASE_FILE_NOW in opening and '"dispute": "X1"' in opening and "Rent arrears" in opening
    [work] = saved(store, answer["chat_id"]).brain_chat[1]["work"]
    assert [call["agent"] for call in work["calls"]] == ["lead", "search_agent", "lead"], "the search agent was sent"
    assert list(work["case_file"]) == ["X1"] and work["case_file"]["X1"]["heading"] == "Rent arrears"


def test_a_new_turn_keeps_each_passage_label_of_the_turns_before_it():
    rows = [{"work": [{"case_file": {"X1": {"heading": "Rent arrears"}}, "labels": [{"label": "P1"}]}]}, {"work": []}]
    work = turn.carried(rows)
    assert work.case_file == {"X1": {"heading": "Rent arrears"}} and work.labels == [{"label": "P1"}]
    work.case_file["X1"]["heading"] = "Changed"
    assert rows[0]["work"][0]["case_file"]["X1"]["heading"] == "Rent arrears", "the saved turn is never changed (P46)"
    assert turn.carried([]) == turn.lead.Work()


class ServerStopped(Exception):
    """The server going down under a turn: nothing in the engine catches it."""


def test_the_work_is_kept_after_every_move_so_a_turn_the_server_stopped_under_goes_on_from_where_it_was(store, parts):  # noqa: F811
    # The lead's move - its call and the search agent's work it sent - is kept as it completes. (A stop while the agent is still
    # working keeps neither yet, and Continue asks the lead again: recorded on the plan as a deferral, R8.1.)
    model = Scripted([search(("Rent arrears", "What notice ends a monthly tenancy?"), case_file=[entry()])],
                     hand_back(not_found="No held provision on notice was found."), ServerStopped())
    with pytest.raises(ServerStopped):
        sent(store, model, parts)
    [matter_id] = [matter_id for matter_id, *_ in store.saved_files_for(ADVOCATE)]
    matter = store.load(matter_id)
    kept = turn.kept_turn(matter)
    assert kept["turn_id"] == "t1" and kept["paused"] is None, "no pause was said: the page continues it by itself (D73)"
    assert [call["agent"] for call in conversation.work_of(matter)["work"]["calls"]] == ["lead", "search_agent"], \
        "the lead's move was kept as it completed, before the call the server stopped under"
    chat_id = conversation.work_of(matter)["request"]["chat_id"]
    model = Scripted([ask(question())])
    answer = continued(store, model, parts, chat_id)
    [work] = saved(store, answer["chat_id"]).brain_chat[0]["work"]
    assert [call["agent"] for call in work["calls"]] == ["lead", "search_agent", "lead"], "no completed move is made again"
    assert not model.steps


def test_stop_pauses_the_turn_before_any_call_and_its_work_is_kept(store, parts):  # noqa: F811
    model = Scripted([read_back(entry())])
    with pytest.raises(turn.TurnPaused) as paused:
        sent(store, model, parts, stopping=lambda: True)
    assert paused.value.why == "stopped" and not model.seen
    assert turn.kept_turn(saved(store, paused.value.chat_id))["paused"] == "stopped"


def test_a_follow_up_reads_the_saved_conversation_and_a_question_asked_in_an_earlier_turn_is_not_asked_again(store, parts):  # noqa: F811
    name, data = read_back(entry())
    first = sent(store, Scripted([(name, {**data, "questions": [question()]})], report()), parts)
    other = {**question(), "question": "Who holds the original lease?"}
    model = Scripted([ask(question())], [ask(other)])
    answer = sent(store, model, parts, turn_id="t2", chat_id=first["chat_id"], message="The notice was served in May.",
                  expected_version=first["matter_version"])
    opening = model.seen[0]["prompt"].user
    assert MESSAGE in opening and "The notice was served in May." in opening and words.EARLIER_ANSWER in opening
    assert words.QUESTION_ASKED_BEFORE in model.seen[1]["messages"][-1].text, "D517: asked in the earlier turn"
    assert [part["text"] for part in answer["elements"]] == ["Who holds the original lease? (Time runs from it.)"]
    assert len(saved(store, first["chat_id"]).brain_chat) == 2


def test_the_search_agents_and_counsel_run_through_the_turn_on_its_model_and_library(store, parts):  # noqa: F811
    model = Scripted([search(("Rent arrears", "What notice ends a monthly tenancy?"), case_file=[entry()])],
                     hand_back(not_found="No held provision on notice was found."),
                     [("send_opposing_counsel", {"dispute": "X1", "case_file": []})], hand_over(),
                     [ask(question())])
    answer = sent(store, model, parts, opposing_on=True)
    assert "send_opposing_counsel" in model.seen[0]["tools"] and not model.steps
    [work] = saved(store, answer["chat_id"]).brain_chat[0]["work"]
    assert [call["agent"] for call in work["calls"]] == ["lead", "search_agent", "lead", "opposing_counsel", "lead"]
    assert [part["text"] for part in answer["elements"]] == ["When was the notice served? (Time runs from it.)"]


def test_counsel_is_not_offered_unless_switched_on(store, parts):  # noqa: F811
    model = Scripted([ask(question())])
    sent(store, model, parts)
    assert "send_opposing_counsel" not in model.seen[0]["tools"]


def test_each_kind_of_message_is_released_as_the_pages_plain_parts_under_its_headings():
    from nm.engine.lead import Work
    done = Work(case_file={"X1": entry("X1", heading="Rent arrears")}, spoken=[
        {"kind": "dispute_findings", "data": {"dispute": "X1", "law_and_facts": "Notice is needed [P1].",
                                              "strong_and_weak": "Strong.", "other_side": "", "next": "The full advice.",
                                              "time_limits": [{"step": "Suit", "provision": "Art. 52", "working": [],
                                                               "last_day": "2029-05-01", "days_left": 900}],
                                              "need_from_you": [question()], "then": "go_on", "case_file": [],
                                              "not_put_right": ["[A point was held back.]"]}},
        {"kind": "full_advice", "data": {"understood": ["A lease."], "first_thing": "Serve notice.", "need_from_you": [],
                                         "case_file": [], "disputes": [{"dispute": "X1", "to_do": "Serve notice.",
                                                                        "have_ready": "The lease.", "advice": "Go.",
                                                                        "could_go_wrong": "", "next_steps": ["File."],
                                                                        "time_limits": []}]}},
        {"kind": "short_answer", "data": {"passages": [{"label": "P1", "says": "Fifteen days."}], "case_file": []}}])
    assert [(part["kind"], part["text"]) for part in turn.released(done)] == [
        ("SUBHEAD", "Rent arrears"), ("TEXT", "Notice is needed [P1]."), ("TEXT", "Strong."),
        ("TEXT", "Suit: last day 2029-05-01, 900 days left (Art. 52)"), ("HEADING", "What I need from you"),
        ("TEXT", "When was the notice served? (Time runs from it.)"), ("TEXT", "The full advice."),
        ("TEXT", "[A point was held back.]"),
        ("HEADING", "What I understood"), ("TEXT", "A lease."), ("HEADING", "In short"), ("TEXT", "Serve notice."),
        ("SUBHEAD", "Rent arrears"), ("TEXT", "Serve notice."), ("TEXT", "The lease."), ("TEXT", "Go."), ("TEXT", "File."),
        ("TEXT", "P1: Fifteen days.")]
