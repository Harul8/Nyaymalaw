"""S18 P5 archive, reversible preparation, durable local denial and synthetic terminal replay."""
from datetime import datetime, timedelta
from contextlib import closing

import pytest

from nm import matter_store
from nm.matter_store.shape import NAME, SHAPE
from nm.matter_store.store import MatterStore
from nm.shared import clock, database, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.protected_position import Positions

WHEN = datetime(2026, 12, 18, 12, 0, tzinfo=clock.INDIA)


def _body(account, words):
    return dict(account=account, matter="new", words=words, expected_revision=0, request=identifiers.new("request"))


def _prepare(store, key, account, matter, revision=1):
    browser = key.fingerprint("browser for deletion", account, identifiers.new("request"))
    view = store.view_open(account=account, browser=browser, matter=matter, operation=identifiers.new("request"))["view"]
    operation = identifiers.new("request")
    prepared = store.delete_prepare(account=account, matter=matter, operation=operation, browser=browser, view=view, revision=revision)
    assert prepared["phase"] == "prepared"
    return dict(account=account, operation=operation, browser=browser, challenge=prepared["challenge"])


@pytest.fixture
def independent(tmp_path):
    positions = Positions.make(tmp_path / "independent.db", Key.new())
    yield positions
    positions.close()


@pytest.fixture(params=["sqlite", "postgres"])
def case(tmp_path, request, independent):
    key = Key.new()
    if request.param == "sqlite":
        folder = tmp_path / "matter-store"
        folder.mkdir()
        database.create(folder / NAME, SHAPE, key)
        kept = MatterStore.in_folder(folder, key, positions=independent)
    else:
        db = request.getfixturevalue("pg_stores").new("matters", key)
        kept = MatterStore(db, key, positions=independent)
    try:
        yield kept, key, matter_store.asked_by_card(kept), independent
    finally:
        kept.close()


@pytest.mark.parametrize("loss", ["before", "after"])
def test_freeze_before_independent_reply_and_exact_retry_never_recreates_deleted_matter(case, monkeypatch, loss):
    kept, key, store, independent = case
    owner, other = identifiers.new("user"), identifiers.new("user")
    body = _body(owner, "Invented target")
    target = store.send(**body)
    sibling = store.send(**_body(owner, "Unrelated sibling"))
    neighbor = store.send(**_body(other, "Other account"))
    lease = store.claim(account=owner, turn=target["turn"], worker=identifiers.new("job"), seconds=120)["hold"]
    with pytest.raises(Failure, match="access.not_yours"):
        _prepare(store, key, other, target["matter"])
    prepared = _prepare(store, key, owner, target["matter"])
    assert [x["matter"] for x in store.list(account=owner)["matters"]] == [sibling["matter"]]
    with pytest.raises(Failure, match="access.not_yours"):
        store.renew(account=owner, turn=target["turn"], hold=lease, seconds=120)
    assert store.delete_cancel(**prepared)["phase"] == "cancelled"
    assert store.open(account=owner, matter=target["matter"])["entries"][0]["words"] == body["words"]
    prepared = _prepare(store, key, owner, target["matter"])
    original = independent.commit

    def interrupted(*args):
        if loss == "after":
            original(*args)
        raise Failure("store.write_failed")

    freeze_time = clock.now()
    with clock.set_to(freeze_time), monkeypatch.context() as fault:
        fault.setattr(independent, "commit", interrupted)
        pending = store.delete_confirm(**prepared)
        assert pending["phase"] == "frozen" and pending["deadline"] == clock.written(freeze_time + timedelta(days=30))
        assert store.delete_cancel(**prepared)["phase"] == "frozen"
        assert (independent.replay(prepared["operation"]) is not None) == (loss == "after")
        for effect in (lambda: store.open(account=owner, matter=target["matter"]),
                       lambda: store.send(**body),
                       lambda: store.renew(account=owner, turn=target["turn"], hold=lease, seconds=120)):
            with pytest.raises(Failure, match="access.not_yours"):
                effect()
    with clock.set_to(freeze_time + timedelta(days=1)):
        accepted = store.delete_status(account=owner, operation=prepared["operation"])
        assert accepted["phase"] == "accepted" and accepted["deadline"] == pending["deadline"]
        assert store.delete_confirm(**prepared) == accepted
        assert store.delete_cancel(**prepared) == accepted
    with pytest.raises(Failure, match="access.not_yours"):
        store.send(**body)
    with pytest.raises(Failure, match="access.not_yours"):
        store.delete_status(account=other, operation=prepared["operation"])
    assert store.open(account=owner, matter=sibling["matter"])["entries"][0]["words"] == "Unrelated sibling"
    assert store.open(account=other, matter=neighbor["matter"])["entries"][0]["words"] == "Other account"
    with kept._database.reading() as db:
        assert db.execute("SELECT count(*) FROM matter WHERE id=?", (target["matter"],)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM entry WHERE matter=?", (target["matter"],)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM request_scope WHERE matter=?", (target["matter"],)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM request WHERE account=? AND number=?", (owner, body["request"])).fetchone()[0] == 0


def test_archive_uses_calendar_anniversary_and_only_actual_new_message_reactivates(case):
    kept, key, store, _ = case
    owner = identifiers.new("user")
    created = datetime(2024, 2, 29, 12, 0, tzinfo=clock.INDIA)
    anniversary = datetime(2025, 2, 28, 12, 0, tzinfo=clock.INDIA)
    with clock.set_to(created):
        sent = store.send(**_body(owner, "Invented archive case"))
    matter = sent["matter"]
    with clock.set_to(anniversary - timedelta(microseconds=1)):
        assert store.archive_due(due=identifiers.new("job"))["archived"] == 0
    with clock.set_to(anniversary):
        assert store.archive_due(due=identifiers.new("job"))["archived"] == 1
        assert store.list(account=owner)["matters"][0]["state"] == "archived"
        store.open(account=owner, matter=matter)
        store.conversation(account=owner, matter=matter)
        assert store.list(account=owner)["matters"][0]["last_message"] == created
    with clock.set_to(anniversary + timedelta(days=1)):
        assert store.send(account=owner, matter=matter, words="A genuine new question", expected_revision=1,
                          request=identifiers.new("request"))["joined"] == "open turn"
        current = store.list(account=owner)["matters"][0]
        assert current["state"] == "current" and current["last_message"] == anniversary + timedelta(days=1)


def test_old_restore_twice_never_revives_deleted_existing_or_post_cutoff_new_operation(tmp_path, independent):
    key = Key.new()
    live, cutoff = tmp_path / "live", tmp_path / "cutoff"
    live.mkdir()
    cutoff.mkdir()
    database.create(live / NAME, SHAPE, key)
    owner = identifiers.new("user")
    body, sibling_body = _body(owner, "Old target"), _body(owner, "Retained agreement")
    with closing(MatterStore.in_folder(live, key, positions=independent)) as kept:
        store = matter_store.asked_by_card(kept)
        old, sibling = store.send(**body), store.send(**sibling_body)
    database.copy_whole(live / NAME, cutoff / NAME)
    post_cutoff = _body(owner, "Created after cutoff and deleted")
    with closing(MatterStore.in_folder(live, key, positions=independent)) as kept:
        store = matter_store.asked_by_card(kept)
        later = store.send(**post_cutoff)
        old_op = _prepare(store, key, owner, old["matter"])
        new_op = _prepare(store, key, owner, later["matter"])
        assert store.delete_confirm(**old_op)["phase"] == "accepted"
        assert store.delete_confirm(**new_op)["phase"] == "accepted"
    for number in range(2):
        restored = tmp_path / f"restored-{number}"
        restored.mkdir()
        database.copy_whole(cutoff / NAME, restored / NAME)
        with closing(MatterStore.in_folder(restored, key, positions=independent, restored=True)) as kept:
            store = matter_store.asked_by_card(kept)
            assert [one["matter"] for one in store.list(account=owner)["matters"]] == [sibling["matter"]]
            for attempt in (body, post_cutoff):
                with pytest.raises(Failure, match="access.not_yours"):
                    store.send(**attempt)
            for operation in (old_op, new_op):
                assert store.delete_status(account=owner, operation=operation["operation"])["phase"] == "accepted"
            assert store.open(account=owner, matter=sibling["matter"])["entries"][0]["words"] == sibling_body["words"]

def test_preparation_expiry_and_switching_view_never_accepts_a_stale_confirmation(case):
    kept, key, store, positions = case
    owner = identifiers.new("user")
    target = store.send(**_body(owner, "Expired preparation"))
    sibling = store.send(**_body(owner, "Unrelated sibling"))
    first = _prepare(store, key, owner, target["matter"])
    now = clock.now()
    with clock.set_to(now + timedelta(minutes=6)):
        assert store.delete_confirm(**first)["phase"] == "cancelled"
        assert store.open(account=owner, matter=target["matter"])["entries"][0]["words"] == "Expired preparation"
    assert not positions.heads("matter-denial/")
    second = _prepare(store, key, owner, target["matter"])
    store.view_open(account=owner, browser=second["browser"], matter=sibling["matter"], operation=identifiers.new("request"))
    with pytest.raises(Failure, match="access.not_yours"):
        store.delete_confirm(**second)
    still = store.delete_pending(account=owner, browser=second["browser"])["receipts"]
    assert [row["phase"] for row in still] == ["prepared"]
    assert store.delete_cancel(**second)["phase"] == "cancelled"
    assert store.open(account=owner, matter=target["matter"])["entries"][0]["words"] == "Expired preparation"
    assert not positions.heads("matter-denial/")
