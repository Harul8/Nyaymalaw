"""Moved from tests/test_a_message_sent_to_a_damaged_conversation_is_refused_in_words.py (plan R1.3, D481-D482, 8 Dec 2026): a new message to a conversation is refused under R1.5 (no new messages); how the retired send route answered a damaged conversation goes with it.

Archived by retired responsibility; not collected (tests/conftest.py collect_ignore). The kept tests stay in the file
they came from."""
from __future__ import annotations
import pytest
from nm.shared.storage_errors_port import StoredObjectUnreadable
from nm.shared.store_envelope import KeyUnavailable
from nm.shared.store_file_store import FileMatterStore
from nm.work_the_file.matter_contracts import Matter
from tests.served_application import OWNER, successful


@pytest.mark.parametrize("how", sorted(DAMAGE))
def test_a_new_message_to_the_advocates_own_damaged_conversation_is_refused_in_words(served, how):
    successful(served)
    (matter,) = served.store.list_for(OWNER).matters
    chat = served.client.get("/api/work").json()["chats"][0]["chat_id"]
    path = served.store._matters / f"{matter.id}.nm"
    damaged = DAMAGE[how](path.read_bytes())
    path.write_bytes(damaged)
    answer = served.client.post("/api/turn", json={"message": "A further question.", "turn_id": "turn-next", "chat_id": chat})
    assert 400 <= answer.status_code < 500 or answer.status_code == 503, answer.text
    assert "could not be loaded reliably" in answer.text
    assert path.read_bytes() == damaged, "and nothing is written over the file that could not be read"
