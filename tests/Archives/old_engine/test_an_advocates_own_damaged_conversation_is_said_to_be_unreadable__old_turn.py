"""Moved from tests/test_an_advocates_own_damaged_conversation_is_said_to_be_unreadable.py (plan R1.3, D481-D482, 8 Dec 2026): saving what waits to be sent and discarding a turn are refused under R1.5 (no new messages), so what they said of a damaged conversation belongs to the retired turn routes.

Archived by retired responsibility; not collected (tests/conftest.py collect_ignore). The kept tests stay in the file
they came from."""
from __future__ import annotations
import pytest
from tests.served_application import OWNER, successful


@pytest.mark.parametrize("damaged", sorted(DAMAGE), indirect=True)
def test_what_waits_is_said_not_to_be_saved_and_a_discard_says_it_could_not_be_read(damaged):
    served, parts = damaged
    queued = served.client.put(f"/api/chats/{parts['chat']}/queued", json={"queued": [{"text": "A line that waits."}]})
    assert queued.status_code == 503 and queued.json()["detail"]["code"] == "queue_not_saved"
    discard = served.client.post("/api/turn/discard", json={"chat_id": parts["chat"], "turn_id": parts["turn"]})
    assert discard.status_code == 503 and discard.json()["detail"] == SAID
