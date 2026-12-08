"""Moved from tests/test_an_advocate_deletes_puts_back_and_erases_a_conversation.py (plan R1.3, D481-D482, 8 Dec 2026): each needs a turn - one at work, or a message sent to a deleted conversation - and NM takes no message while it is rebuilt (R1.5); the refusal of a message to a deleted conversation belonged to the old send route.

Archived by retired responsibility; not collected (tests/conftest.py collect_ignore). The kept tests stay in the file
they came from."""
from __future__ import annotations
import pytest
from nm.app import api
from nm.core_engine.conversation import chat_matter_id
from tests.served_application import OTHER, OWNER, successful
from tests.test_core_answer_sections import Scripted, scripted_answers
from tests.test_steps_run_as_jobs import Held


def test_a_conversation_nm_is_working_on_is_not_deleted(served):
    scripted_answers(served, Scripted())
    held = Held(served)
    served.app.step_jobs.wait_seconds = 0.2
    reply = served.client.post("/api/turn", json={"message": "Inspect this reported account.", "turn_id": "turn-1"})
    assert reply.status_code == 202
    assert held.entered.wait(10)
    chat = reply.json()["chat_id"]
    refused = _delete(served.client, chat)
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "conversation_at_work"
    held.go.set()
    served.app.step_jobs.of(OWNER, "turn-1").exception(timeout=30)
    for _ in range(100):
        if not served.app.turn_running(OWNER, "turn-1"):
            break
        import time
        time.sleep(0.02)
    assert _delete(served.client, chat).status_code == 200, "once NM has finished, it can be"


def test_a_message_sent_to_a_deleted_conversation_is_refused_before_nm_does_any_work(served, chat):
    _delete(served.client, chat)
    calls = len(served.model.calls)
    reply = served.client.post("/api/turn", json={"message": "And the second notice?", "turn_id": "turn-2", "chat_id": chat})
    assert reply.status_code == 410, reply.text
    assert reply.json()["detail"]["code"] == "conversation_deleted"
    assert len(served.model.calls) == calls, "no model call was made for it"
