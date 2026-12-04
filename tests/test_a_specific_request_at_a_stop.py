"""Plan AN.61 (61b, D309): a request at a stop for one specific thing about the matter - a question answered, a point looked up, a
dispute's analysis - authorises its deliverable and the work it needs. For the disputes it concerns NM researches each not yet
researched and writes its analysis, while the other disputes wait; a point no question of their research asks is researched as what
is new for that dispute (48i); the message joins the matter as the advocate's own (48h); code says what NM does. Code admits it only
for the matter's disputes still to be researched or written. At a guided stop, before the
disputes are confirmed, it is worked on NM's own understanding, and code says so (D353). Offline:
scripted models and search; the words are invented - no claim about how the real model reads
real messages; not browser QA."""
import json

import pytest

from nm.core_engine import message_reader, steps
from tests.guided import intake
from tests.test_a_message_while_a_matter_waits import CHAT, SENT, Reader, held, judged, reading, say
from tests.test_core_answer_sections import Scripted, scripted_answers
from tests.test_research_only_what_is_new import NEW, phrased

ASKED = "What notice did the first dispute need, and was it given in time?"


def waiting(served, *, disputes=2, guided=False):
    """A matter at its first research stop (or, guided, at its first guided stop), its answering scripted."""
    scripted = Scripted()
    scripted_answers(served, scripted)
    served.model.disputes = disputes
    assert served.client.post("/api/turn", json=SENT).json()["detail"]["code"] == "waiting"
    if not guided:
        intake(served.client, CHAT)
    return scripted


def card(served):
    return served.client.get(f"/api/chats/{CHAT}").json()["pending"]["stopped"]["waiting"]


def wrote(scripted, dispute):
    return json.dumps(scripted.payloads("core_response_writer", dispute), ensure_ascii=False)


def test_a_specific_request_for_one_dispute_is_researched_and_written_while_the_other_waits(served):
    scripted = waiting(served)
    reading(served, Reader(judged(kind="go", choice="work", disputes=["D1"], said="You want the first dispute's notice answered.")))
    reply = say(served, ASKED)
    assert reply.status_code == 409 and reply.json()["detail"]["code"] == "waiting", reply.text
    record = held(served)
    assert set(record["steps"]["parts"]) == {"D1"} and steps.waiting_of(record) == "written"
    assert [saved["dispute_id"] for saved in record["steps"]["answered"]["sections"]] == ["D1"]
    # The message joined the matter as the advocate's own, and the analysis was written with it before it.
    assert [entry["text"] for entry in record["added"]] == [ASKED]
    assert ASKED in wrote(scripted, "D1") and not scripted.payloads("core_response_writer", "D2")
    heard = record["go"]["heard"][-1]
    assert heard["text"] == ASKED and heard["taken"] == "go"
    assert heard["said"].startswith("Taken as a request for Dispute 1: NM researches Dispute 1 and writes its analysis; the other "
                                    "disputes wait for you.")
    assert [(item["id"], item["researched"], item["written"]) for item in card(served)["disputes"]] == [
        ("D1", True, True), ("D2", False, False)]


def test_a_point_no_question_asks_is_researched_as_what_is_new_for_that_dispute(served):
    scripted = waiting(served)
    phrased(served)
    before = [work["id"] for work in held(served)["steps"]["understood"]["plan"]["work"]]
    reading(served, Reader(judged(kind="go", choice="work", disputes=["D1"], new_questions=[NEW], said="")))
    reply = say(served, "Was the notice valid when it went only by email?")
    assert reply.status_code == 409 and reply.json()["detail"]["code"] == "waiting", reply.text
    record = held(served)
    new, = [item for item in record["steps"]["understood"]["plan"]["work"] if item["id"] not in before]
    assert new["dispute"]["id"] == "D1" and new["question"] == NEW["question"]
    assert new["sources"][-1]["source_id"] == "turn-1:added1", "named by the message it came from, which joined the matter"
    assert "proposed" not in record["go"] and set(record["steps"]["parts"]) == {"D1"}
    assert NEW["question"] in wrote(scripted, "D1")
    assert record["go"]["heard"][-1]["said"].endswith(f"It researches what is new for Dispute 1: {NEW['question']}")


def test_work_is_admitted_only_for_disputes_still_to_be_researched_or_written(served):
    waiting(served)
    matter = held(served)
    for wrong in ({"disputes": []}, {"disputes": ["D9"]}, {"disputes": ["D1"], "choice": "work_all"}):
        judgement, why = message_reader.admitted({**judged(kind="go", choice="work"), **wrong}, matter)
        assert judgement is None and why, wrong
    judgement, why = message_reader.admitted(judged(kind="go", choice="work", disputes=["D2", "D1"]), matter)
    assert why is None and judgement["go"]["allowed"] == ["research", "write"] and judgement["go"]["disputes"] == ["D1", "D2"]
    assert judgement["joins"] is True and judgement["said"].startswith("Taken as a request for Dispute 1 and Dispute 2: NM "
                                                                       "researches Dispute 1 and Dispute 2 and writes their analyses.")
    # A dispute already written is not open to it, unless a point the request asks is new for that dispute (48i).
    reading(served, Reader(judged(kind="go", choice="work", disputes=["D1"])))
    assert say(served, ASKED).json()["detail"]["code"] == "waiting"
    matter = held(served)
    judgement, why = message_reader.admitted(judged(kind="go", choice="work", disputes=["D1"]), matter)
    assert judgement is None and "still to be researched or written" in why
    judgement, why = message_reader.admitted(judged(kind="go", choice="work", disputes=["D1"], new_questions=[NEW]), matter)
    assert why is None and judgement["go"]["allowed"] == ["research", "write"] and judgement["go"]["disputes"] == ["D1"]
    assert [entry["source"] for entry in judgement["go"]["proposed"]] == ["turn-1:added2"]
    # A new question for a dispute outside the request's scope is not taken with it.
    judgement, why = message_reader.admitted(judged(kind="go", choice="work", disputes=["D2"], new_questions=[NEW]), matter)
    assert why is None and judgement["go"]["disputes"] == ["D2"] and "proposed" not in judgement["go"]
    assert judgement["new_questions"] == []
    # Analysis only, for a dispute researched and not written.
    reading(served, Reader(judged(kind="go", choice="research", disputes=["D2"])))
    assert say(served, "Research the second one.").json()["detail"]["code"] == "waiting"
    judgement, why = message_reader.admitted(judged(kind="go", choice="work", disputes=["D2"]), held(served))
    assert why is None and judgement["go"]["allowed"] == ["write"]
    assert judgement["said"].startswith("Taken as a request for Dispute 2: NM writes its analysis.")


def guided_to(served, stop):
    """The matter taken from its read-back to the guided stop named, by each stop's own go-ahead."""
    while (now := card(served))["after"] != stop:
        move, = [go for go in now["gos"] if go["choice"] in steps.MOVES]
        reply = served.client.post("/api/turn/guide", json={
            "chat_id": CHAT, "turn_id": "turn-1", "choice": move["choice"], "at": now["at"],
            **({"disputes": move["disputes"]} if move["disputes"] else {})})
        assert reply.json()["detail"]["code"] == "waiting", reply.text


@pytest.mark.parametrize("stop", [steps.PROPOSED])
def test_a_specific_request_at_a_guided_stop_is_worked_on_nms_own_understanding(served, stop):
    """D353 (30 Nov 2026): before the disputes are confirmed, a request for one dispute is
    worked for that dispute alone, on NM's own understanding, and code says so; the matter then
    stops as after any analysis, the other dispute waiting. Since D380 the disputes are planned only once the read-back is
    confirmed, so this holds at the stops after it (D417; the read-back below)."""
    scripted = waiting(served, guided=True)
    guided_to(served, stop)
    reading(served, Reader(judged(kind="go", choice="work", disputes=["D1"], said="")))
    reply = say(served, ASKED)
    assert reply.status_code == 409 and reply.json()["detail"]["code"] == "waiting", reply.text
    record = held(served)
    assert set(record["steps"]["parts"]) == {"D1"} and steps.waiting_of(record) == "written"
    assert [entry["text"] for entry in record["added"]] == [ASKED]
    assert ASKED in wrote(scripted, "D1")
    assert not scripted.payloads("core_response_writer", "D2")
    assert record["go"]["heard"][-1]["said"] == (
        "Taken as a request for Dispute 1: NM researches Dispute 1 and writes its analysis; the "
        f"other disputes wait for you. {message_reader.GUIDED_WORK_SAID}")
    # Guided intake's record goes on with the matter; the board is shown at the stop after.
    assert record["go"]["guided"] is not None and not steps.board_withheld(record)
    shown = [(item["id"], item["researched"], item["written"]) for item in card(served)["disputes"]]
    assert shown == [("D1", True, True), ("D2", False, False)]


def test_at_the_read_back_a_request_is_worked_with_its_research_before_the_disputes_are_planned(served):
    """Plan AN.81 (D417): at the read-back NM has planned no dispute (D380), and the stop's state counts the matter as one unit
    already researched, so a request naming no dispute was taken as 'write and finish': the run planned the disputes but wrote
    with no law searched. It is worked through on NM's own understanding - research, writing and finishing, as End to end is
    (D353) - and one naming a dispute is not taken, since none is planned yet."""
    waiting(served, guided=True)
    matter = held(served)
    assert steps.waiting_of(matter) == steps.READ and matter["go"]["guided"]["phase"] == "facts"
    judgement, why = message_reader.admitted(judged(kind="go", choice="work", disputes=[]), matter)
    assert why is None and judgement["go"]["allowed"] == ["research", "write", "finish"]
    assert judgement["go"]["disputes"] is None and judgement["said"].endswith(message_reader.GUIDED_WORK_SAID)
    judgement, why = message_reader.admitted(judged(kind="go", choice="work", disputes=["D1"]), matter)
    assert judgement is None and why
    with pytest.raises(ValueError, match="No dispute is planned"):
        steps.given(matter["go"], steps.WORK, held=matter, disputes=["D1"])


def test_at_a_guided_stop_work_is_admitted_only_for_the_matters_disputes(served):
    waiting(served, guided=True)
    guided_to(served, steps.PROPOSED)
    matter = held(served)
    assert steps.waiting_of(matter) == steps.PROPOSED
    for wrong in ([], ["D9"]):
        asked = judged(kind="go", choice="work", disputes=wrong)
        judgement, why = message_reader.admitted(asked, matter)
        assert judgement is None and why, wrong
    asked = judged(kind="go", choice="work", disputes=["D2"])
    judgement, why = message_reader.admitted(asked, matter)
    assert why is None and judgement["go"]["allowed"] == ["research", "write"]
    assert judgement["go"]["disputes"] == ["D2"] and judgement["go"]["waiting"] is None
    assert judgement["go"]["guided"] == matter["go"]["guided"]
    assert judgement["said"].endswith(message_reader.GUIDED_WORK_SAID)


def test_a_specific_request_on_an_answer_written_as_a_whole_is_worked_to_the_end(served):
    scripted = waiting(served, disputes=1)
    assert card(served)["disputes"] == []
    reading(served, Reader(judged(kind="go", choice="work", disputes=[], said="")))
    reply = say(served, ASKED)
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    assert ASKED in json.dumps(scripted.payloads("core_response_writer"), ensure_ascii=False)


def test_a_request_at_a_guided_stop_on_an_answer_written_as_a_whole_is_worked_to_the_end(served):
    scripted = waiting(served, disputes=1, guided=True)
    assert steps.waiting_of(held(served)) == steps.READ
    judgement, why = message_reader.admitted(judged(kind="go", choice="work"), held(served))
    assert why is None and judgement["said"] == (
        "Taken as a request for the answer: NM works it through to the end and saves it. "
        f"{message_reader.GUIDED_WORK_SAID}")
    reading(served, Reader(judged(kind="go", choice="work", disputes=[], said="")))
    reply = say(served, ASKED)
    assert reply.status_code == 200 and reply.json()["committed"] == "committed", reply.text
    writer = json.dumps(scripted.payloads("core_response_writer"), ensure_ascii=False)
    assert ASKED in writer
    # Plan AN.81 (D417): worked with its research - the go-ahead allows it, and the run researched before it wrote.
    operations = [call["operation"] for call in reply.json()["metrics"]["calls"]]
    assert any(operation.startswith("core_research_pick") for operation in operations), operations
