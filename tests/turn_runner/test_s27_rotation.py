"""S27 fair durable selection and fencing using the actual P5/P6 contracts."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest

from nm import installation, matter_store
from nm.matter_store.shape import NAME, PRIOR_SHAPE, SHAPE
from nm.shared import clock, database, identifiers, locking
from nm.shared.failures import Failure
from nm.turn_runner.runner import Runner
from tests.turn_runner.test_runner import EngineStandIn, store, write  # noqa: F401 (pytest fixture)


def _take(store, cap=2):
    return store.claim_next(worker=identifiers.new("job"), seconds=120, places_for_one=cap, places=4).get("selected")


def _finish(store, claim):
    assert store.set(account=claim["account"], turn=claim["turn"], hold=claim["hold"], state="done") == {
        "done": "yes", "state": "done"}


def test_round_robin_interleaves_an_always_busy_account_and_preserves_its_own_order(store):
    a, b, c = (identifiers.new("user") for _ in range(3))
    first = [write(store, a)["turn"] for _ in range(4)]
    short = write(store, b)["turn"]
    third = write(store, c)["turn"]
    claims = [_take(store) for _ in range(4)]
    assert [one["turn"] for one in claims] == [first[0], short, third, first[1]]
    assert _take(store) is None
    _finish(store, claims[1])
    # Another request from A does not change the earlier position of its
    # existing work and cannot block a new eligible account.
    write(store, a)
    d = identifiers.new("user")
    fourth = write(store, d)["turn"]
    assert _take(store)["turn"] == fourth


def test_claim_selection_and_per_account_limit_are_one_transaction(store):
    account = identifiers.new("user")
    first, second = [write(store, account)["turn"] for _ in range(2)]
    gate = Barrier(2, timeout=10)

    def competing(_):
        gate.wait()
        return _take(store, cap=1)

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(competing, (0, 1)))
    claimed = [one for one in result if one is not None]
    assert len(claimed) == 1 and claimed[0]["turn"] == first
    _finish(store, claimed[0])
    assert _take(store, cap=1)["turn"] == second


def test_new_accounts_cannot_permanently_jump_an_existing_round(store):
    a, b = (identifiers.new("user") for _ in range(2))
    first, waiting = [write(store, a)["turn"] for _ in range(2)]
    short = write(store, b)["turn"]
    one, two = _take(store), _take(store)
    assert [one["turn"], two["turn"]] == [first, short]
    _finish(store, one)
    _finish(store, two)
    # A first-time account arrives after the first round. It joins the
    # current rotation, rather than taking A's next eligible place.
    newcomer = write(store, identifiers.new("user"))["turn"]
    assert _take(store)["turn"] == waiting
    assert _take(store)["turn"] == newcomer


def test_reopen_preserves_rotation_and_the_original_age_after_a_provider_hold(tmp_path):
    folder = tmp_path / "store"
    folder.mkdir()
    key = locking.Key.new()
    database.create(folder / NAME, SHAPE, key)
    kept = matter_store.open_store(folder, key)
    store = matter_store.asked_by_card(kept)
    a, b, c = (identifiers.new("user") for _ in range(3))
    a1, a2 = [write(store, a) for _ in range(2)]
    b1, b2 = [write(store, b) for _ in range(2)]
    c1 = write(store, c)
    try:
        assert _take(store)["turn"] == a1["turn"]
        held = _take(store)
        assert held["turn"] == b1["turn"]
        with kept._database.reading() as db:
            age = tuple(db.execute("SELECT queued,in_line FROM turn WHERE id=?", (held["turn"],)).fetchone())
        assert store.set(account=b, turn=held["turn"], hold=held["hold"], state="paused",
                         code="gateway.provider_temporary")["done"] == "yes"
        kept.close()
        kept = matter_store.open_store(folder, key)
        store = matter_store.asked_by_card(kept)
        c_claim = _take(store)
        assert c_claim["turn"] == c1["turn"]
        _finish(store, c_claim)
        assert _take(store)["turn"] == a2["turn"]
        later = _take(store)
        assert later["turn"] == b2["turn"], "a blocked older matter does not block the account's other eligible work"
        _finish(store, later)
        store.continue_(account=b, matter=b1["matter"], request=identifiers.new("request"))
        with kept._database.reading() as db:
            assert tuple(db.execute("SELECT queued,in_line FROM turn WHERE id=?", (b1["turn"],)).fetchone()) == age
        write(store, b)
        assert _take(store)["turn"] == b1["turn"]
    finally:
        kept.close()


def test_stop_between_claim_and_engine_entry_and_two_lease_losses(store):
    owner, other = identifiers.new("user"), identifiers.new("user")
    first = write(store, owner)
    independent = write(store, other)
    engine = EngineStandIn()
    runner = Runner(store, engine, wait=0, hold_seconds=1)
    now = clock.now()
    with clock.set_to(now):
        stale = runner.next_work()
        original_hold = store.running()["turns"][0]["hold"]
        with pytest.raises(Failure, match="access.not_yours"):
            store.claim(account=other, turn=first["turn"], worker=identifiers.new("job"), seconds=120)
        assert store.stop(account=owner, matter=first["matter"], request=identifiers.new("request"))["state"] == "stopped"
        stale.do()
        assert engine.ran == []
        assert store.open(account=owner, matter=first["matter"])["turn"] == "stopped"
        unaffected = runner.next_work()
        unaffected.do()
        assert engine.ran == [independent["turn"]]
        store.continue_(account=owner, matter=first["matter"], request=identifiers.new("request"))
        second = runner.next_work()
    with clock.set_to(now + timedelta(seconds=2)):
        third = runner.next_work()  # oldest eligible account is recovered first
        fourth = runner.next_work()
        assert third and fourth
        stale.do()
        second.do()
        assert first["turn"] not in engine.ran
        fresh = next(x for x in store.running()["turns"] if x["turn"] == first["turn"])
        assert fresh["hold"] > original_hold + 1
        assert store.set(account=owner, turn=first["turn"], hold=original_hold, state="done")["done"] == "no"
        third.do()
        fourth.do()
        assert engine.ran.count(first["turn"]) == 1


def test_s27_explicit_shape_upgrade_preserves_pending_queue_identity_and_does_not_run_it(tmp_path):
    folder = tmp_path / "old"
    folder.mkdir()
    key = locking.Key.new()
    locking.keep(key, folder / installation.KEY)
    database.create(folder / NAME, PRIOR_SHAPE, key)
    # Seed the actual earlier shape. New deletion fields do not exist until
    # upgrade, so current callers must not be used to manufacture old rows.
    from nm.shared.stamps import Stamp
    earlier = database.Database(folder / NAME, PRIOR_SHAPE, key=key)
    account, matter, turn = (identifiers.new(kind) for kind in ("user", "matter", "turn"))
    receipt = {"turn": turn}
    at, stamp = clock.written(clock.now()), Stamp(format=1).text()
    def seed(db):
        db.execute("INSERT INTO matter(id,account,began,last_message,state,stamp) VALUES (?,?,?,?,'current',?)",
                   (matter, account, at, at, stamp))
        db.execute("INSERT INTO turn(id,matter,account,entry,state,queued,in_line,change,stamp) "
                   "VALUES (?,?,?,1,'waiting',?,1,1,?)", (turn, matter, account, at, stamp))
    earlier.write(seed)
    with earlier.reading() as db:
        age = tuple(db.execute("SELECT queued,in_line,hold FROM turn WHERE id=?", (receipt["turn"],)).fetchone())
    earlier.close()
    assert installation.work(["installation", "--upgrade-matters", "--data", str(folder)]) == "The matters file was updated"
    assert installation.work(["installation", "--upgrade-matters", "--data", str(folder)]) == "The matters file is already current"
    kept = matter_store.open_store(folder, key)
    try:
        store = matter_store.asked_by_card(kept)
        with kept._database.reading() as db:
            assert tuple(db.execute("SELECT queued,in_line,hold FROM turn WHERE id=?", (receipt["turn"],)).fetchone()) == age
            assert db.execute("SELECT count(*) FROM account_dispatch").fetchone()[0] == 0
        assert _take(store)["turn"] == receipt["turn"]
    finally:
        kept.close()
