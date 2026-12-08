"""Moved from tests/test_the_history_is_served_ten_at_a_time.py (plan R1.3, D481-D482, 8 Dec 2026): a conversation's line was prepared in the aftermath of the send route's answer; no answer is given under R1.5 (no new messages), so preparing it after one, replaying one and keeping the answer from failing belong to the retired route.

Archived by retired responsibility; not collected (tests/conftest.py collect_ignore). The kept tests stay in the file
they came from."""
from __future__ import annotations
import logging
import os
import pytest
from nm.app import api
from nm.core_engine.conversation import chat_matter_id
from nm.work_the_file.matter_contracts import Matter
from tests.served_application import OTHER, OWNER, successful


def test_an_answer_prepares_its_conversations_line_once_it_has_gone(served, monkeypatch):
    chat = a_chat(served)
    mid = chat_matter_id(OWNER, chat["chat_id"])
    assert the_lines(served) == [mid], "no history call has been made: the answer's own aftermath kept the line"
    second = a_chat(served, turn="turn-2", chat_id=chat["chat_id"], message="And a second message.")
    assert served.store.kept_line(mid, served.store.signature(mid))["chat"]["turn_count"] == 2
    api._LISTED.clear()
    opened = watched(served, monkeypatch)
    page = served.client.get("/api/work?limit=10").json()
    assert opened == [] and page["chats"][0]["turn_count"] == 2
    assert second["replayed"] is False


def test_a_replayed_answer_derives_no_line_again(served, monkeypatch):
    a_chat(served)
    derived = []
    real = api._derived_line
    monkeypatch.setattr(api, "_derived_line", lambda store, matter_id: derived.append(matter_id) or real(store, matter_id))
    again = successful(served, turn_id="turn-1", expected_version=0)
    assert again["replayed"] is True and derived == []


def test_an_answer_that_names_no_conversation_prepares_nothing(served, monkeypatch):
    real = served.app.run_turn
    monkeypatch.setattr(served.app, "run_turn", lambda **kwargs: {**real(**kwargs), "chat_id": None})
    derived = []
    real_derive = api._derived_line
    monkeypatch.setattr(api, "_derived_line", lambda store, matter_id: derived.append(matter_id) or real_derive(store, matter_id))
    assert successful(served)["chat_id"] is None
    assert derived == [] and the_lines(served) == []


def test_preparing_the_line_never_fails_the_answer(served, monkeypatch):
    def refuse(*_args):
        raise PermissionError("no")

    monkeypatch.setattr(served.store, "keep_line", refuse)
    reply = a_chat(served)
    assert reply["committed"] == "committed"
