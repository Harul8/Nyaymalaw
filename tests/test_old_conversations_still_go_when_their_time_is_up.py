"""The conversations the old engine made still go when their time is up (plan R1.4; owner decision D484, 8 Dec 2026).

D481 keeps every old conversation in the store, not shown. D484: two erasures the advocate asked for still reach it - the daily
clean-up erases a conversation its advocate deleted (a deletion made before the rebuild included) once PUT_BACK_DAYS have passed
since the deletion (D241, D244), and closing an account at the advocate's written request erases every conversation of theirs,
old or new, deleted or not (D246). Nothing else touches an old conversation: one never deleted is never swept, and another
advocate's is untouched by a closure.

Offline: the served application on a throwaway store with a stand-in model; the conversations are made by the conversation
store's own open and commit, with invented words; an old conversation's deletion is the store's own mark, as it was made before
the rebuild (the page no longer deletes one).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from nm.app import main
from nm.arrive.advocate_contracts import utcnow
from nm.core_engine.conversation import chat_matter_id
from nm.shared.store_file_store import PUT_BACK_DAYS
from tests.served_application import OTHER, OWNER, saved_conversation
from tests.test_old_conversations_are_kept_not_shown_and_no_message_is_taken import _kept_of

pytestmark = pytest.mark.class_a


def _old(served, who=OWNER, turn_id="turn-1", message="Inspect this reported account."):
    """An old conversation - one the new engine did not make - and its matter id."""
    chat_id = saved_conversation(served, who=who, turn_id=turn_id, message=message, marked=False)
    return chat_matter_id(who, chat_id)


def _deleted_before_the_rebuild(served, matter_id, who=OWNER):
    at = datetime.now(timezone.utc)
    assert served.store.mark_deleted(matter_id, who, at) is not None
    return at


def test_an_old_conversation_its_advocate_deleted_is_erased_once_the_put_back_time_is_up(served, capsys):
    matter_id = _old(served)
    at = _deleted_before_the_rebuild(served, matter_id)
    assert _kept_of(served, matter_id)
    main._sweep_deleted(served.app, at + timedelta(days=PUT_BACK_DAYS, seconds=1))
    assert _kept_of(served, matter_id) == {}, "its sealed file, key, owner and versions records and deletion mark are gone"
    assert served.store.deleted_for(OWNER) == ()
    assert "1 conversation(s)" in capsys.readouterr().err


def test_nothing_is_erased_before_the_put_back_time(served, capsys):
    matter_id = _old(served)
    at = _deleted_before_the_rebuild(served, matter_id)
    before = _kept_of(served, matter_id)
    main._sweep_deleted(served.app, at + timedelta(days=PUT_BACK_DAYS) - timedelta(seconds=1))
    assert _kept_of(served, matter_id) == before
    assert capsys.readouterr().err == ""


def test_an_old_conversation_never_deleted_is_never_swept(served):
    matter_id = _old(served)
    before = _kept_of(served, matter_id)
    main._sweep_deleted(served.app, datetime.now(timezone.utc) + timedelta(days=10 * PUT_BACK_DAYS))
    assert _kept_of(served, matter_id) == before


def test_closing_an_account_erases_its_old_conversations_deleted_or_not_and_leaves_another_advocates(served):
    kept = _old(served)
    deleted = _old(served, turn_id="turn-2", message="A second invented question.")
    _deleted_before_the_rebuild(served, deleted)
    new = chat_matter_id(OWNER, saved_conversation(served, turn_id="turn-3", message="A third invented question."))
    served.login(OTHER)
    theirs = _old(served, who=OTHER, turn_id="turn-other", message="Another advocate's invented question.")
    their_files = _kept_of(served, theirs)
    served.app.admin_accounts.set_suspended(OWNER, True, utcnow())
    said = served.app.close_account(OWNER, utcnow())
    assert said["conversations"] == 3
    assert all(_kept_of(served, one) == {} for one in (kept, deleted, new))
    assert _kept_of(served, theirs) == their_files, "another advocate's old conversation is untouched"
