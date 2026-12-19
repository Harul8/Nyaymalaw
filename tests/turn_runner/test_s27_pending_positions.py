"""A pending R3 witness cannot occupy a new ordinary slot or consume rotation."""
from contextlib import ExitStack, closing
from datetime import timedelta

import pytest

from nm import matter_store
from nm.matter_store.shape import NAME, SHAPE
from nm.shared import clock, database, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.protected_position import Positions


@pytest.fixture(params=["sqlite", "postgres"])
def protected_queue(request, tmp_path):
    key = Key.new()
    with ExitStack() as stack:
        witness = stack.enter_context(closing(Positions.make(tmp_path / "witness.db", Key.new())))
        if request.param == "postgres":
            stores = request.getfixturevalue("pg_stores")
            kept = stack.enter_context(closing(matter_store.MatterStore(stores.new("matters", key), key, positions=witness)))
        else:
            database.create(tmp_path / NAME, SHAPE, key)
            kept = stack.enter_context(closing(matter_store.open_store(tmp_path, key, positions=witness)))
        yield matter_store.asked_by_card(kept), kept._database, witness


def _send(account, words="Invented queued matter"):
    return dict(account=account, matter="new", expected_revision=0, words=words, request=identifiers.new("request"))


def _next(store, *, places=4):
    return store.claim_next(worker=identifiers.new("job"), seconds=120, places_for_one=1, places=places).get("selected")


def test_pending_waiting_head_cannot_claim_or_consume_rotation(protected_queue, monkeypatch):
    store, db, witness = protected_queue
    original = witness.commit
    bodies = [_send(identifiers.new("user")) for _ in range(4)]
    waiting = []
    for body in bodies:
        result_id = "work-result/" + body["request"]

        def fail_result(scope, expected, operation, payload):
            if operation == result_id:
                raise Failure("store.busy", kind="InventedLostResult")
            return original(scope, expected, operation, payload)

        monkeypatch.setattr(witness, "commit", fail_result)
        with pytest.raises(Failure, match="store.busy"):
            store.send(**body)
        head = witness.replay("work-intent/" + body["request"])
        with db.reading() as read:
            row = read.execute("SELECT id,queued,in_line FROM turn WHERE matter=?", (head.payload["matter"],)).fetchone()
            waiting.append((body["account"], row["id"], row["queued"], row["in_line"]))
    monkeypatch.setattr(witness, "commit", original)
    unrelated = identifiers.new("user")
    queue = store.send(**_send(unrelated))
    assert [one["turn"] for one in store.waiting()["turns"]] == [queue["turn"]]
    for account, turn, _, _ in waiting:
        assert store.claim(account=account, turn=turn, worker=identifiers.new("job"), seconds=120) == {"got": "already taken"}
    selected = _next(store, places=1)
    assert selected["turn"] == queue["turn"]
    assert _next(store, places=4) is None
    with db.reading() as read:
        assert [row["account"] for row in read.execute("SELECT account FROM account_dispatch")] == [unrelated]
        assert [tuple(read.execute("SELECT state,hold,queued,in_line FROM turn WHERE id=?", (turn,)).fetchone())
                for _, turn, _, _ in waiting] == [("waiting",0,queued,in_line) for _,_,queued,in_line in waiting]
    # Reconcile the original local result; no new matter, turn, or changed age.
    resolved = store.send(**bodies[0])
    assert resolved["turn"] == waiting[0][1]
    assert _next(store, places=1) is None  # The independent ordinary lease is still live.
    assert store.set(account=unrelated, turn=queue["turn"], hold=selected["hold"], state="done")["done"] == "yes"
    resumed = _next(store, places=1)
    assert resumed["turn"] == waiting[0][1]
    with db.reading() as read:
        assert tuple(read.execute("SELECT queued,in_line FROM turn WHERE id=?", (resumed["turn"],)).fetchone()) == waiting[0][2:]


def test_live_pending_stop_keeps_original_cap_and_fence_until_expiry(protected_queue, monkeypatch):
    store, db, witness = protected_queue
    account, unrelated = identifiers.new("user"), identifiers.new("user")
    now = clock.now()
    with clock.set_to(now):
        original = store.send(**_send(account))
        sibling = store.send(**_send(account))
        other = store.send(**_send(unrelated))
        claimed = store.claim(account=account, turn=original["turn"], worker=identifiers.new("job"), seconds=120)
        hold = claimed["hold"]
        observed = store.open(account=account, matter=original["matter"])
        operation = identifiers.new("request")
        command = dict(account=account, matter=original["matter"], turn=original["turn"],
                       expected_change=observed["turn_change"], expected_revision=1, action="stop", request=operation)
        commit = witness.commit

        def lost_intent(scope, expected, identity, payload):
            result = commit(scope, expected, identity, payload)
            if identity == "work-intent/" + operation:
                raise Failure("store.busy", kind="InventedLostIntent")
            return result

        monkeypatch.setattr(witness, "commit", lost_intent)
        with pytest.raises(Failure, match="store.busy"):
            store.control(**command)
        monkeypatch.setattr(witness, "commit", commit)
        assert store.renew(account=account, turn=original["turn"], hold=hold, seconds=120)["held"] == "no"
        assert _next(store, places=1) is None
        independent = _next(store, places=2)
        assert independent["turn"] == other["turn"]
        assert _next(store, places=2) is None
        with db.reading() as read:
            assert tuple(read.execute("SELECT state,change,hold FROM turn WHERE id=?", (original["turn"],)).fetchone()) == (
                "running", observed["turn_change"], hold)
            assert tuple(read.execute("SELECT state,hold FROM turn WHERE id=?", (sibling["turn"],)).fetchone()) == ("waiting",0)
    with clock.set_to(now + timedelta(seconds=121)):
        # Only the earlier actual lease's original deadline frees the slot;
        # leave the pending Stop's exact local observation and hold intact.
        selected = _next(store, places=2)
        assert selected["turn"] == sibling["turn"]
        with db.reading() as read:
            assert tuple(read.execute("SELECT state,change,hold FROM turn WHERE id=?", (original["turn"],)).fetchone()) == (
                "running", observed["turn_change"], hold)
        stopped = store.control(**command)
        assert stopped["state"] == "stopped"
        assert store.control(**command) == stopped
        assert store.renew(account=account, turn=original["turn"], hold=hold, seconds=120)["held"] == "no"
