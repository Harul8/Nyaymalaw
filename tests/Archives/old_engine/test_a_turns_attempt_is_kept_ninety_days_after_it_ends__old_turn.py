"""Moved from tests/test_a_turns_attempt_is_kept_ninety_days_after_it_ends.py (plan R1.3, D481-D482, 8 Dec 2026): a message sent again is refused under R1.5, so answering it from the saved conversation belongs to the retired send route.

Archived by retired responsibility; not collected (tests/conftest.py collect_ignore). The kept tests stay in the file
they came from."""
from __future__ import annotations
import sqlite3
from datetime import datetime, timedelta, timezone
import pytest
from nm.shared import turn_attempt_store
from nm.shared.turn_attempt_port import AttemptRefused
from nm.shared.turn_attempt_store import _SQL_V3, ENDED_KEPT_DAYS, VERSION, FileTurnAttempts
from tests.served_application import successful


def test_a_message_sent_again_after_its_attempt_is_gone_is_answered_from_the_conversation(served, capsys):
    from nm.app import main
    reply = successful(served)
    calls = len(served.model.calls)
    main._sweep_attempts(served.app, datetime.now(timezone.utc) + timedelta(days=ENDED_KEPT_DAYS + 1))
    assert "1 attempt(s) of turns that ended" in capsys.readouterr().err
    again = served.client.post("/api/turn", json={"message": "Inspect this reported account.", "turn_id": "turn-1",
                                                  "chat_id": reply["chat_id"]})
    assert again.status_code == 200, again.text
    assert again.json()["elements"] == reply["elements"], "the saved answer, as it was"
    assert len(served.model.calls) == calls, "no model was asked again"
