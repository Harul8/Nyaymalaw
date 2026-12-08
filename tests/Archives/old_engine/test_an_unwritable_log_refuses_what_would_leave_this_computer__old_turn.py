"""Moved from tests/test_an_unwritable_log_refuses_what_would_leave_this_computer.py (plan R1.3, D481-D482, 8 Dec 2026): each sends a message through the old turn (and Continue) to reach the model; NM takes no message while it is rebuilt (R1.5). The gate and the log are tested by the tests kept in the file.

Archived by retired responsibility; not collected (tests/conftest.py collect_ignore). The kept tests stay in the file
they came from."""
from __future__ import annotations
from dataclasses import replace
import pytest
from nm.arrive.admin_port import UNWRITTEN_LOG_LINES
from nm.core_engine.conversation import stored_chat
from nm.shared.egress_contracts import DataClass, EgressRefused, Processor, Sink
from nm.shared.egress_policy import (
    INDEX_PROCESSOR,
    OUTBOX_PROCESSOR,
    SCRIPTED_PROCESSOR,
    STORAGE_PROCESSOR,
)
from tests.served_application import OWNER
from tests.test_core_answer_sections import Scripted, scripted_answers


def test_a_turn_whose_model_stays_on_this_computer_is_answered_with_the_log_unwritable(served):
    served.app.egress_log = Refusing()
    reply = served.client.post("/api/turn", json=SENT)
    assert reply.status_code == 200, reply.text
    assert _lost(served) > 0, "each line lost is counted"


def test_a_turn_whose_model_is_outside_stops_with_the_notice_and_continues_once_the_log_can_be_written(served):
    """The whole of D236 through the served application: nothing is sent, the advocate is told in code's words, what was
    finished is kept, and Continue finishes the answer once the log is writable."""
    scripted = Scripted()
    scripted_answers(served, scripted)
    _admit_outside(served)
    served.model.provider = OUTSIDE
    writable, served.app.egress_log = served.app.egress_log, Refusing()
    reply = served.client.post("/api/turn", json=SENT)
    assert reply.status_code == 503, reply.text
    assert reply.json()["detail"]["code"] == "sending_refused"
    assert OUTSIDE not in reply.text, "the recipient's name is the operator's"
    assert scripted.calls == [] if hasattr(scripted, "calls") else True
    served.app.turn_progress.end(OWNER, "turn-1", "stopped")
    chat_id = stored_chat(OWNER, None, "turn-1")
    still = served.client.post("/api/turn/continue", json={"chat_id": chat_id, "turn_id": "turn-1"})
    assert still.status_code == 503 and still.json()["detail"]["code"] == "sending_refused", "refused again while it stands"
    served.app.turn_progress.end(OWNER, "turn-1", "stopped")
    served.app.egress_log = writable
    done = served.client.post("/api/turn/continue", json={"chat_id": chat_id, "turn_id": "turn-1"})
    assert done.status_code == 200 and done.json()["committed"] == "committed", done.text
