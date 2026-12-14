"""While NM is being rebuilt, the conversations the old engine made are kept and not shown, and no new message is taken (plan
R1.3-R1.5; owner decisions D481 and D482, 8 Dec 2026).

D481: the conversation window and the history start fresh. Every conversation already in the store stays there untouched - never
modified, and erased only by the clean-up of one its advocate deleted or by the closing of their account (D484; its own tests) -
and the server lists and opens only the conversations the new engine made (conversation.NEW_ENGINE; R8.2 marks each it makes).
Every address of an old one answers in plain words and reads nothing more of it.
D482: until the new engine is wired, every route that would begin, continue or steer a turn refuses in plain words.

Offline: the served application on a throwaway store with a stand-in model; the conversations are made by the conversation
store's own open and commit, with invented words.
"""
from __future__ import annotations

import pytest

from nm.app import api
from nm.core_engine.conversation import chat_matter_id, made_by_new_engine
from tests.served_application import OWNER, saved_conversation

pytestmark = pytest.mark.class_a


@pytest.fixture
def old(served):
    """An old conversation of the owner's - one the new engine did not make - and the bytes of its saved file."""
    chat_id = saved_conversation(served, marked=False)
    matter_id = chat_matter_id(OWNER, chat_id)
    assert not made_by_new_engine(served.store.load(matter_id))
    path = served.store._path(matter_id)
    return chat_id, path, path.read_bytes()


def _kept_of(served, matter_id):
    """Every file the store keeps of one conversation - its sealed file, its key, its owner and versions records - with its bytes
    (not its lock, which only serialises writers)."""
    root = served.store._root
    return {str(path.relative_to(root)): path.read_bytes() for path in root.rglob(f"*{matter_id}*")
            if path.is_file() and path.suffix != ".lock"}


def _addresses(chat_id):
    return (f"/api/chats/{chat_id}", f"/api/chats/{chat_id}/title", f"/api/chats/{chat_id}/particulars",
            f"/api/chats/{chat_id}/documents", f"/api/chats/{chat_id}/board",
            f"/api/chats/{chat_id}/turns/turn-1/note", f"/api/chats/{chat_id}/turns/turn-1/search-said",
            f"/api/chats/{chat_id}/turns/turn-1/drafts", f"/api/chats/{chat_id}/turns/turn-1/passages/x",
            f"/api/chats/{chat_id}/turns/turn-1/brain-sources/0/0")


def test_the_history_is_empty_of_old_conversations(served, old):
    history = served.client.get("/api/work")
    assert history.status_code == 200
    assert history.json()["chats"] == [] and history.json()["total"] == 0 and history.json()["unavailable"] == []
    assert served.client.get("/api/deleted-chats").json() == {"deleted": []}
    limits = served.client.get("/api/time-limits").json()
    assert limits["coming"] == limits["passed"] == limits["not_worked"] == []


def test_opening_an_old_conversation_is_refused_in_plain_words_at_every_address(served, old):
    chat_id, _, _ = old
    for address in _addresses(chat_id):
        reply = served.client.get(address)
        assert reply.status_code == 404, address
        assert reply.json()["detail"] == "This conversation is kept but not shown.", address


def test_an_old_conversation_is_neither_renamed_nor_given_particulars_nor_deleted(served, old):
    chat_id, _, _ = old
    for reply in (served.client.put(f"/api/chats/{chat_id}/name", json={"name": "A new name"}),
                  served.client.put(f"/api/chats/{chat_id}/particulars", json={"client": "A client"}),
                  served.client.request("DELETE", f"/api/chats/{chat_id}")):
        assert reply.status_code == 404 and reply.json()["detail"] == "This conversation is kept but not shown."


def test_its_saved_file_is_unchanged_by_every_request_and_nothing_of_it_is_written_beside_it(served, old):
    chat_id, path, before = old
    kept_before = _kept_of(served, chat_matter_id(OWNER, chat_id))
    api.prepare_history()
    served.client.get("/api/work")
    served.client.get("/api/time-limits")
    for address in _addresses(chat_id):
        served.client.get(address)
    served.client.put(f"/api/chats/{chat_id}/name", json={"name": "A new name"})
    served.client.request("DELETE", f"/api/chats/{chat_id}")
    served.client.post("/api/turn", json={"message": "And the second notice?", "turn_id": "turn-2", "chat_id": chat_id})
    assert path.read_bytes() == before, "the old conversation's file is as it was saved"
    assert _kept_of(served, chat_matter_id(OWNER, chat_id)) == kept_before, \
        "nothing of it changed, and no history line or deletion record is written beside it"
    assert not served.store.deleted_for(OWNER), "it was not deleted"


def test_a_message_is_refused_in_plain_words_and_nothing_is_saved(served):
    before = sorted(entry[0] for entry in served.store.saved_files_for(OWNER))
    for route, body in (("/api/turn", {"message": "Inspect this reported account.", "turn_id": "turn-9"}),
                        ("/api/turn/continue", {"chat_id": "c", "turn_id": "t"}), ("/api/turn/go", {}),
                        ("/api/turn/guide", {}), ("/api/turn/answers", {}), ("/api/turn/message", {}),
                        ("/api/turn/discard", {}), ("/api/turn/stop", {"turn_id": "t"}), ("/api/turn/steer", {}),
                        ("/api/turn-question", {})):
        reply = served.client.post(route, json=body)
        assert reply.status_code == 503, route
        assert reply.json()["detail"]["why"] == "NM is being rebuilt and is not taking new messages.", route
        assert reply.json()["detail"]["committed"] == "not_committed", route
    queued = served.client.put("/api/chats/c/queued", json={"queued": []})
    assert queued.status_code == 503 and queued.json()["detail"]["code"] == "not_taking_messages"
    assert sorted(entry[0] for entry in served.store.saved_files_for(OWNER)) == before
    assert served.model.calls == [], "no model was asked anything"


def test_a_refusal_asks_for_a_sign_in_first_where_there_is_none(served):
    from fastapi.testclient import TestClient
    with TestClient(api.app) as visitor:
        reply = visitor.post("/api/turn", json={"message": "x"}, headers={"origin": "http://testserver"})
    assert reply.status_code in (401, 403)


def test_what_the_page_polls_on_load_answers_idle(served):
    assert served.client.get("/api/turn-progress", params={"turn_id": "turn-1"}).json()["state"] == "unknown"
    outcome = served.client.get("/api/turn/outcome", params={"turn_id": "turn-1"})
    assert outcome.status_code == 404 and outcome.json()["detail"]["code"] == "no_step"
    question = served.client.get("/api/turn-question", params={"turn_id": "turn-1"})
    assert question.status_code == 404 and question.json()["detail"]["code"] == "no_question"
    limits = served.client.get("/api/time-limits")
    assert limits.status_code == 200 and set(limits.json()) == {
        "state", "today", "said", "coming", "passed", "not_worked", "unavailable"}


def test_a_conversation_the_new_engine_made_is_listed_and_opened(served, old):
    chat_id = saved_conversation(served, turn_id="turn-new", message="A matter the new engine took.")
    listed = served.client.get("/api/work").json()["chats"]
    assert [row["chat_id"] for row in listed] == [chat_id], "only the new engine's"
    opened = served.client.get(f"/api/chats/{chat_id}")
    assert opened.status_code == 200
    turn, = opened.json()["turns"]
    assert turn["message"] == "A matter the new engine took." and turn["search_said"] is None and turn["drafts"] == []
    assert served.client.get(f"/api/chats/{chat_id}/board").json() == {"chat_id": chat_id, "state": "empty"}
