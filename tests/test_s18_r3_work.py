"""S18 R3 from one actual older matter package with a synthetic surviving witness."""
from contextlib import closing
from datetime import datetime, timedelta
import sqlite3

import pytest

from nm import installation, matter_store
from nm.front_door.accounts import Accounts, NAME as ACCOUNTS
from nm.matter_store.shape import NAME as MATTERS
from nm.matter_store.store import MatterStore
from nm.shared import clock, database, identifiers
from nm.shared.failures import Failure
from nm.shared.locking import Key
from nm.shared.protected_position import Positions
from nm.web_page.public import INVENTED_DEMONSTRATION
from tests.registered import register
from tests.test_s40_postgres import _attach, cluster  # noqa: F401
from tests.pg_rehearsal import import_synthetic, publish, restore

WHEN = datetime(2024, 2, 29, 12, tzinfo=clock.INDIA)
OLD = "Earlier hearing note and chronology use 5 April."
CORRECTION = "Correction: the controlling register shows 7 April."


def _request():
    return identifiers.new("request")


@pytest.mark.parametrize("branch", ["ordinary", "stop", "stop-before-ack", "stop-lost-ack",
                                     "correction", "correction-before-ack", "correction-lost-ack"])
def test_r3_real_cutoff_current_controls_correction_and_ordinary_continuity(tmp_path, monkeypatch, branch):
    folder, cutoff, restored = (tmp_path/name for name in ("live","cutoff","restored"))
    key = installation.make_store(folder)
    cutoff.mkdir()
    restored.mkdir()
    with closing(Positions.make(tmp_path/"witness.db",Key.new())) as witness, clock.set_to(WHEN):
        # The actual S45 witness predates both the old package and the later recovered work.
        witness.commit("private-fault-gate",0,"synthetic-r3-clear",{"state":"clear"})
        options = dict(anyone=True, claims=lambda: INVENTED_DEMONSTRATION, positions=witness)
        with closing(Accounts.in_folder(folder,key,**options)) as access, closing(MatterStore.in_folder(folder,key,positions=witness)) as kept:
            session = access.enter("google","invented-r3","invented-r3@example.test",issuer="https://invented.example.test",confirmed=True)
            account = access.who(session)
            register(access,session)
            store = matter_store.asked_by_card(kept)
            first = store.send(account=account,matter="new",expected_revision=0,words="Prepare the hearing note.",request=_request())
            matter, first_turn = first["matter"], first["turn"]
            hold = store.claim(account=account,turn=first_turn,worker=identifiers.new("job"),seconds=120)["hold"]
            store.read_inbox(account=account,turn=first_turn,hold=hold,step=identifiers.step_name(first_turn,"lead",1))
            assert store.save_reply(account=account,turn=first_turn,hold=hold,expected_revision=1,words=OLD,
                                    form="chronology",instructions=["a"*64],models=["stand-in"],request=_request())["entry"] == "M2"
            active = store.send(account=account,matter=matter,expected_revision=1,words="Preserve the chronology and prepare the next hearing.",request=_request())
            turn = active["turn"]
            access.allowance.reserve_work(account=account,unit=turn)
            old_hold = store.claim(account=account,turn=turn,worker=identifiers.new("job"),seconds=120)["hold"]
            step = identifiers.step_name(turn,"lead",1)
            store.read_inbox(account=account,turn=turn,hold=old_hold,step=step)
            assert store.save_step(account=account,turn=turn,hold=old_hold,request=_request(),step=step,state="done",produced="Saved prior work",
                                    model="stand-in",cost=7,tokens_in=2,tokens_out=1)["saved"] == "saved"
            with kept._database.reading() as db:
                baseline = dict(db.execute("SELECT * FROM turn WHERE id=?",(turn,)).fetchone())
            before = store.open(account=account,matter=matter)
            for name in (MATTERS,ACCOUNTS):
                with closing(sqlite3.connect(folder/name)) as live_db, closing(sqlite3.connect(cutoff/name)) as package_db:
                    live_db.backup(package_db)
            original = witness.commit
            operation = _request()
            def interrupt(scope,expected,identity,payload):
                if identity == "work-result/"+operation:
                    if "lost-ack" in branch:
                        original(scope,expected,identity,payload)
                    raise Failure("store.busy")
                return original(scope,expected,identity,payload)
            if "ack" in branch:
                monkeypatch.setattr(witness,"commit",interrupt)
            if branch.startswith("stop"):
                command = dict(account=account,matter=matter,turn=turn,expected_change=before["turn_change"],expected_revision=3,
                               action="stop",request=operation)
                if "ack" in branch:
                    with pytest.raises(Failure,match="store.busy"):
                        store.control(**command)
                else:
                    assert store.control(**command)["state"] == "stopped"
            elif branch.startswith("correction"):
                command = dict(account=account,matter=matter,expected_revision=3,words=CORRECTION,request=operation)
                if "ack" in branch:
                    with pytest.raises(Failure,match="store.busy"):
                        store.send(**command)
                else:
                    assert store.send(**command)["entry"] == "M4"
            monkeypatch.setattr(witness,"commit",original)
        for name in (MATTERS,ACCOUNTS):
            database.copy_whole(cutoff/name,restored/name)
        # The former working DB and journal are deliberately not read after this point.
        with clock.set_to(WHEN+timedelta(hours=1)), closing(Accounts.in_folder(restored,key,**options)) as access, \
                closing(MatterStore.in_folder(restored,key,positions=witness,restored=True)) as kept:
            store = matter_store.asked_by_card(kept)
            observed = store.open(account=account,matter=matter)
            with kept._database.reading() as db:
                restored_row = db.execute("SELECT * FROM turn WHERE id=?",(turn,)).fetchone()
                assert restored_row["cost"] == baseline["cost"] == 7
                assert restored_row["calls"] == baseline["calls"] == 1
                assert restored_row["started"] == baseline["started"]
                assert restored_row["hold"] > old_hold
            assert store.renew(account=account,turn=turn,hold=old_hold,seconds=120)["held"] == "no"
            assert access.allowance.balance(account)["available"] == 70
            if branch.startswith("stop"):
                assert observed["turn"] == "stopped" and store.waiting()["turns"] == []
                if branch != "stop-before-ack":
                    receipt=store.control(**command)
                    assert receipt["state"]=="stopped" and store.control(**command)==receipt
                with pytest.raises(Failure,match="handover.refused"):
                    store.control(account=account,matter=matter,turn=turn,expected_change=before["turn_change"],expected_revision=3,action="continue",request=_request())
                continue_request = _request()
                resume = dict(account=account,matter=matter,turn=turn,expected_change=observed["turn_change"],expected_revision=3,action="continue",request=continue_request)
                assert store.control(**resume)["state"] == "waiting"
                assert store.control(**resume)["state"] == "waiting"
                expected_revision = 3
            elif branch.startswith("correction"):
                assert observed["turn"] == "paused"
                assert store.waiting()["turns"] == []
                view = store.view_open(account=account,matter=matter,browser="a"*64,operation=_request())["view"]
                board = store.open_in_view(account=account,matter=matter,browser="a"*64,view=view)["board"]
                assert board["work"] == [{"number":2,"form":"chronology","earlier":True}]
                if branch != "correction-before-ack":
                    assert board["missing_revision"] == 4
                    with pytest.raises(Failure,match="handover.refused"):
                        store.send(account=account,matter=matter,expected_revision=3,words="Assume 5 April.",request=_request())
                recovered = store.send(**command)
                assert recovered["entry"] == "M4" and store.send(**command) == recovered
                if branch != "correction-before-ack":
                    original = witness.replay("work-result/" + operation).payload
                    assert recovered == original["receipt"]
                    with kept._database.reading() as db:
                        row = db.execute("SELECT id,at,turn FROM entry WHERE matter=? AND number=4", (matter,)).fetchone()
                        assert tuple(row) == (original["text"]["entry_id"], original["text"]["accepted_at"], original["turn"])
                        assert db.execute("SELECT at FROM request WHERE account=? AND number=?", (account,operation)).fetchone()[0] == original["text"]["accepted_at"]
                assert store.protected_text_revision(account=account,matter=matter)["original_request"] == operation
                assert store.conversation(account=account,matter=matter)["entries"][1]["words"] == OLD
                expected_revision=4
            else:
                assert observed["turn"] == "waiting"
                expected_revision=3
            lease = store.claim(account=account,turn=turn,worker=identifiers.new("job"),seconds=120)["hold"]
            assert lease > old_hold
            assert store.find_step(account=account,turn=turn,step=step)["produced"] == "Saved prior work"
            assert access.allowance.reserve_work(account=account,unit=turn)["available"] == 70
            if expected_revision == 4:
                store.read_inbox(account=account,turn=turn,hold=lease,step=identifiers.step_name(turn,"lead",2))
            reply = dict(account=account,turn=turn,hold=lease,expected_revision=expected_revision,words="Rechecked current hearing note.",
                         form="chronology",instructions=["a"*64],models=["stand-in"],request=_request())
            done = store.save_reply(**reply)
            assert done["saved"] == "yes" and store.save_reply(**reply) == done
            access.allowance.complete_checked(account,turn,done["entry"])
            access.allowance.complete_checked(account,turn,done["entry"])
            assert access.allowance.balance(account)["available"] == 91
            entries = store.conversation(account=account,matter=matter)["entries"]
            assert entries[1]["words"] == OLD and entries[-1]["words"] == reply["words"]


def test_r3_actual_postgresql_package_restores_distinct_work_branches(cluster, tmp_path):
    from nm.records.book import Book
    source, files = tmp_path/"source", tmp_path/"files"
    key = installation.make_store(source)
    package, backup_key = tmp_path/"checkpoint", Key.new()
    with closing(Positions.make(tmp_path/"separate-position.db",Key.new())) as positions:
        options = dict(anyone=True, claims=lambda: INVENTED_DEMONSTRATION, positions=positions)
        with clock.set_to(WHEN), closing(Accounts.in_folder(source,key,**options)) as access:
            session = access.enter("google","invented-r3-pg","invented-pg@example.test",issuer="https://invented.example.test",confirmed=True)
            account = access.who(session)
            register(access,session)
        import_synthetic(cluster,source)
        with clock.set_to(WHEN), closing(MatterStore.on_target(cluster.target("matters"),key,positions=positions)) as kept, \
                closing(Accounts.on_target(cluster.target("accounts"),key,**options)) as access, \
                closing(Book.on_target("worker",cluster.target("records"),source,positions=positions)) as book:
            store = matter_store.asked_by_card(kept)
            cases={}
            for branch in ("ordinary","stop","correction"):
                one = store.send(account=account,matter="new",expected_revision=0,words="Invented "+branch+" matter",request=_request())
                turn=one["turn"]
                access.allowance.reserve_work(account=account,unit=turn)
                hold=store.claim(account=account,turn=turn,worker=identifiers.new("job"),seconds=120)["hold"]
                cases[branch]=(one["matter"],turn,hold)
            _attach(cluster,files,key,cases["ordinary"][0])
            publish(cluster,package,backup_key,files,lambda:{},store_key=key)
            matter,turn,hold=cases["stop"]
            before=store.open(account=account,matter=matter)
            assert store.control(account=account,matter=matter,turn=turn,expected_change=before["turn_change"],expected_revision=1,
                                 action="stop",request=_request())["state"]=="stopped"
            matter,turn,hold=cases["correction"]
            operation=_request()
            assert store.send(account=account,matter=matter,expected_revision=1,words=CORRECTION,request=operation)["entry"]=="M2"
            failed=identifiers.new("event")
            book.event(event=failed,edge="end",belongs_to=turn,step="H19 search",part="authority sources",outcome="failed",code="library.unavailable")
        with clock.set_to(WHEN+timedelta(hours=1)):
            old,_=restore(cluster,package,backup_key,store_key=key,positions=positions)
            with closing(MatterStore.on_target(old.target("matters"),key,positions=positions)) as kept, \
                    closing(Accounts.on_target(old.target("accounts"),key,**options)) as access, \
                    closing(Book.on_target("worker",old.target("records"),source,positions=positions)) as book:
                store=matter_store.asked_by_card(kept)
                for branch,expected in (("ordinary","waiting"),("stop","stopped"),("correction","paused")):
                    matter,turn,hold=cases[branch]
                    assert store.open(account=account,matter=matter)["turn"]==expected
                    assert store.renew(account=account,turn=turn,hold=hold,seconds=120)["held"]=="no"
                assert access.who(session) is None
                assert access.allowance.balance(account)["held"]==90
                matter,turn,hold=cases["correction"]
                assert book.operations.inspect_turn(turn)["events"][0]["event"]==failed
                assert store.send(account=account,matter=matter,expected_revision=1,words=CORRECTION,request=operation)["entry"]=="M2"




@pytest.mark.parametrize("branch", ["absent-parent", "absent-turn"])
def test_r3_acknowledged_text_does_not_recreate_missing_original_work_identity(tmp_path, branch):
    live, cutoff, recovered = (tmp_path / name for name in ("live", "cutoff", "recovered"))
    key = installation.make_store(live)
    cutoff.mkdir()
    recovered.mkdir()
    with closing(Positions.make(tmp_path / "separate-position.db", Key.new())) as witness, clock.set_to(WHEN):
        # The actual S45 witness predates both the old package and the later recovered work.
        witness.commit("private-fault-gate",0,"synthetic-r3-clear",{"state":"clear"})
        options = dict(anyone=True, claims=lambda: INVENTED_DEMONSTRATION, positions=witness)
        with closing(Accounts.in_folder(live,key,**options)) as access, \
                closing(MatterStore.in_folder(live,key,positions=witness)) as kept:
            session = access.enter("google", "invented-missing-r3", "missing-r3@example.test",
                                   issuer="https://invented.example.test", confirmed=True)
            account = access.who(session)
            assert register(access, session)["state"] == "active"
            store = matter_store.asked_by_card(kept)
            control = store.send(account=account, matter="new", words="Independent earlier matter.",
                                 expected_revision=0, request=_request())
            if branch == "absent-turn":
                parent = store.send(account=account, matter="new", words="Earlier complete matter.",
                                    expected_revision=0, request=_request())
                hold = store.claim(account=account,turn=parent["turn"],worker=identifiers.new("job"),seconds=120)["hold"]
                store.read_inbox(account=account,turn=parent["turn"],hold=hold,step=identifiers.step_name(parent["turn"],"lead",1))
                assert store.save_reply(account=account,turn=parent["turn"],hold=hold,expected_revision=1,
                                        words="Earlier completed work.",form="chronology",instructions=["a"*64],
                                        models=["stand-in"],request=_request())["entry"] == "M2"
                selected, revision = parent["matter"], 1
            else:
                selected, revision = "new", 0
            for name in (MATTERS, ACCOUNTS):
                with closing(sqlite3.connect(live/name)) as source, closing(sqlite3.connect(cutoff/name)) as package:
                    source.backup(package)
            operation = _request()
            command = dict(account=account,matter=selected,expected_revision=revision,words=CORRECTION,request=operation)
            with clock.set_to(WHEN+timedelta(minutes=5)):
                response = store.send(**command)
                original = witness.replay("work-result/"+operation)
                assert original.payload["receipt"] == response
                access.allowance.reserve_work(account=account,unit=response["turn"])
        for name in (MATTERS, ACCOUNTS):
            database.copy_whole(cutoff/name,recovered/name)
        with clock.set_to(WHEN+timedelta(hours=1)), closing(Accounts.in_folder(recovered,key,**options)) as access, \
                closing(MatterStore.in_folder(recovered,key,positions=witness,restored=True)) as kept:
            store = matter_store.asked_by_card(kept)
            with kept._database.reading() as db:
                counts = {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                          for table in ("matter","entry","turn","request")}
                assert not db.execute("SELECT 1 FROM turn WHERE id=?", (response["turn"],)).fetchone()
                assert not db.execute("SELECT 1 FROM request WHERE account=? AND number=?", (account,operation)).fetchone()
                if branch == "absent-parent":
                    assert not db.execute("SELECT 1 FROM matter WHERE id=?", (response["matter"],)).fetchone()
                else:
                    assert db.execute("SELECT 1 FROM matter WHERE id=?", (response["matter"],)).fetchone()
            before = access.allowance.balance(account)
            assert before["held"] == 30
            for _ in range(2):
                with pytest.raises(Failure, match="handover.refused") as refused:
                    store.send(**command)
                assert refused.value.kind == "RecoveryReceipt"
            with kept._database.reading() as db:
                assert counts == {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in counts}
                assert not db.execute("SELECT 1 FROM turn WHERE id=?", (response["turn"],)).fetchone()
                assert not db.execute("SELECT 1 FROM request WHERE account=? AND number=?", (account,operation)).fetchone()
            assert witness.replay("work-result/"+operation) == original
            assert access.allowance.balance(account) == before
            assert store.open(account=account,matter=control["matter"])["entries"][0]["words"] == "Independent earlier matter."
            assert [row["turn"] for row in store.waiting()["turns"]] == [control["turn"]]
