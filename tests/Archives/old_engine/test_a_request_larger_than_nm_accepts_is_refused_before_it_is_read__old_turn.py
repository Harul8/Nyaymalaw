"""Moved from tests/test_a_request_larger_than_nm_accepts_is_refused_before_it_is_read.py (plan R1.3, D481-D482, 8 Dec 2026): the turn request's body model and its field lengths went with the retired send route (R1.5).

Archived by retired responsibility; not collected (tests/conftest.py collect_ignore). The kept tests stay in the file
they came from."""
from __future__ import annotations
import asyncio
import json
import pytest
from nm.app import api
from tests.served_application import successful


def test_a_message_that_opens_a_turn_may_be_long_and_not_without_end():
    assert api.TurnRequest(message="న" * 100_000).message, "a pasted brief of a hundred thousand characters is taken"
    with pytest.raises(ValueError):
        api.TurnRequest(message="x" * 100_001)
    for field in ("matter_id", "chat_id", "thread_id", "turn_id"):
        assert getattr(api.TurnRequest(message="A question.", **{field: "i" * 200}), field)
        with pytest.raises(ValueError):
            api.TurnRequest(message="A question.", **{field: "i" * 201})
