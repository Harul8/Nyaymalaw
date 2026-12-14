"""A message through the server to the new engine and back (Revamped build plan R8.1; D520, 14 Dec 2026).

The served application on a throwaway store, its model a scripted one that proposes the agents' moves as the adapter checks
them, its held-law search wired and holding nothing: no model is called, nothing is paid for and no corpus is read.
"""
from __future__ import annotations

import json
import threading

import pytest

from nm.app import api
from nm.core_engine import conversation
from nm.engine import turn
from nm.shared.model_port import RateLimited
from tests.served_application import OTHER, OWNER
from tests.test_new_engine_lead import Scripted, entry, question, read_back, search
from tests.test_new_engine_review import report
from tests.test_new_engine_turn import MESSAGE, ask

pytestmark = pytest.mark.class_a


class Model(Scripted):
    """The scripted model as the application binds it: under its permission, traced and metered."""
    provider = "scripted"

    def context_budget(self, tier):
        return 100_000


@pytest.fixture
def engine(served):
    def given(*steps):
        served.app._model_adapter = Model(*steps)
        return served.app._model_adapter
    served.given = given
    return served


def sent(served, turn_id="t1", **body):
    return served.client.post("/api/turn", json={"message": MESSAGE, "turn_id": turn_id, **body})


def test_a_message_is_answered_by_the_new_engine_saved_and_reopened_exactly_as_saved(engine):
    engine.given([read_back(entry())], report())
    reply = sent(engine)
    assert reply.status_code == 200, reply.text
    answer = reply.json()
    assert [part["text"] for part in answer["elements"]][:2] == ["What I understood", "A monthly lease of a shop [M1]."]
    chat = engine.client.get(f"/api/chats/{answer['chat_id']}").json()
    assert [saved["elements"] for saved in chat["turns"]] == [answer["elements"]] and "pending" not in chat
    assert chat["turns"][0]["message"] == MESSAGE and chat["turns"][0]["release_state"] == "released"
    assert [line["chat_id"] for line in engine.client.get("/api/work").json()["chats"]] == [answer["chat_id"]]
    seen = engine.client.get("/api/turn-progress", params={"turn_id": "t1"}).json()
    assert seen["state"] == "finished"
    usage = engine.app.usage.standing(OWNER)
    assert usage["spent"] > 0, "every call is metered against the account"


def test_a_paused_turn_says_why_keeps_its_work_and_continue_finishes_it(engine):
    engine.given(RateLimited("busy"))
    reply = sent(engine)
    assert reply.status_code == 409, reply.text
    detail = reply.json()["detail"]
    assert detail["code"] == "paused" and detail["kept"] is True and detail["why"] == api.PAUSED["service_busy"]
    chat = engine.client.get(f"/api/chats/{detail['chat_id']}").json()
    assert chat["turns"] == [] and chat["pending"]["turn_id"] == "t1" and chat["pending"]["message"] == MESSAGE
    assert chat["pending"]["stopped"] == {"code": "service_busy", "why": api.PAUSED["service_busy"], "can_continue": True,
                                          "by_itself": False}
    engine.given([read_back(entry())], report())
    reply = engine.client.post("/api/turn/continue", json={"chat_id": detail["chat_id"], "turn_id": "t1"})
    assert reply.status_code == 200, reply.text
    chat = engine.client.get(f"/api/chats/{detail['chat_id']}").json()
    assert len(chat["turns"]) == 1 and "pending" not in chat
    again = engine.client.post("/api/turn/continue", json={"chat_id": detail["chat_id"], "turn_id": "t1"})
    assert again.status_code == 404 and again.json()["detail"]["code"] == "nothing_to_continue"


def test_a_turn_the_server_stopped_under_is_shown_stopped_and_nm_goes_on_with_it_by_itself(engine):
    context = conversation.open_turn(engine.app.store, advocate_id=OWNER, message=MESSAGE, turn_id="t1")
    conversation.hold_work(engine.app.store, context, json.loads(turn.lead.Work().to_json()))
    stopped = {"code": "interrupted", "why": api.PAUSED[None], "can_continue": True, "by_itself": True}
    chat = engine.client.get(f"/api/chats/{context.chat_id}").json()
    assert chat["pending"]["stopped"] == stopped
    seen = engine.client.get("/api/turn-progress", params={"turn_id": "t1", "chat_id": context.chat_id}).json()
    assert seen == {"state": "stopped", "stopped": stopped}, "the page, back after a restart, continues it (D73)"


def test_stop_reaches_the_turn_at_work_before_its_next_move_and_its_work_is_kept(engine):
    asked, release = threading.Event(), threading.Event()

    class Held(Model):
        def tool_call(self, prompt, tools, tier, *, messages=(), max_tokens=None):
            if not self.seen:
                asked.set()
                release.wait(10)
            return super().tool_call(prompt, tools, tier, messages=messages, max_tokens=max_tokens)
    engine.app._model_adapter = Held([search(("Rent arrears", "What notice?"), case_file=[entry()])])
    outcome = {}

    def work():
        try:
            engine.app.engine_send(advocate_id=OWNER, session_current=lambda: True, message=MESSAGE, turn_id="t1")
        except turn.TurnPaused as paused:
            outcome["paused"] = paused
    worker = threading.Thread(target=work)
    worker.start()
    assert asked.wait(10)
    assert engine.app.engine_stop(OWNER, "t1") is True
    release.set()
    worker.join(10)
    assert outcome["paused"].why == "stopped"
    matter = engine.app.store.load(conversation.chat_matter_id(OWNER, outcome["paused"].chat_id))
    assert turn.kept_turn(matter)["paused"] == "stopped"
    nothing = engine.client.post("/api/turn/stop", json={"turn_id": "t1"})
    assert nothing.status_code == 409 and nothing.json()["detail"]["code"] == "not_working"


def test_a_follow_up_goes_into_the_same_conversation_on_the_version_the_page_knows(engine):
    engine.given([read_back(entry())], report())
    first = sent(engine).json()
    engine.given([ask(question())])
    reply = sent(engine, "t2", message="The notice was served in May.", chat_id=first["chat_id"],
                 expected_version=first["matter_version"])
    assert reply.status_code == 200, reply.text
    assert len(engine.client.get(f"/api/chats/{first['chat_id']}").json()["turns"]) == 2
    stale = sent(engine, "t3", message="Again.", chat_id=first["chat_id"], expected_version=first["matter_version"])
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "stale_version"


def test_one_advocate_cannot_continue_or_read_another_advocates_kept_turn(engine):
    engine.given(RateLimited("busy"))
    chat_id = sent(engine).json()["detail"]["chat_id"]
    other = engine.login(OTHER)
    reply = other.post("/api/turn/continue", json={"chat_id": chat_id, "turn_id": "t1"})
    assert reply.status_code == 404
    assert other.get(f"/api/chats/{chat_id}").status_code == 404


@pytest.mark.parametrize("route, body", [
    ("/api/turn/go", {}), ("/api/turn/guide", {}), ("/api/turn/answers", {}), ("/api/turn/message", {}),
    ("/api/turn/discard", {}), ("/api/turn/steer", {})])
def test_the_routes_of_pieces_not_yet_built_refuse_in_plain_words(engine, route, body):
    reply = engine.client.post(route, json=body)
    assert reply.status_code == 503 and reply.json()["detail"] == api.NOT_YET


def test_a_web_server_whose_steps_a_separate_worker_works_takes_no_message_yet(engine, monkeypatch):
    monkeypatch.setattr(engine.app, "steps_mode", "web")
    reply = sent(engine)
    assert reply.status_code == 503 and reply.json()["detail"] == api.NOT_TAKING


def test_a_message_to_a_conversation_the_old_engine_made_is_refused_and_nothing_of_it_is_read(engine):
    from tests.served_application import saved_conversation
    chat_id = saved_conversation(engine, marked=False)
    model = engine.given()
    reply = sent(engine, "t9", chat_id=chat_id)
    assert reply.status_code == 404 and reply.json()["detail"]["code"] == "kept_not_shown" and not model.seen
    again = engine.client.post("/api/turn/continue", json={"chat_id": chat_id, "turn_id": "turn-1"})
    assert again.status_code == 404 and again.json()["detail"]["code"] == "kept_not_shown"
