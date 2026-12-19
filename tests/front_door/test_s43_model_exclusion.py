"""S43 actual synthetic request-byte and checked-issue exclusion."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import http.client

import pytest

from nm import records
from nm.checks import Checks
from nm.engine import Engine
from nm.front_door.security import Security
from nm.gateway import Gateway
from nm.gateway.tries import Tries
from nm.shared.failures import Failure
from nm.shared.locking import issue_exclusion
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, hand_in, in_order
from standins.library import LibraryStandIn
from tests.front_door.test_s26_independent import case, _new, _balance, _request  # noqa: F401
from tests.gateway.conftest import answered, authorities, outside  # noqa: F401
from tests.test_s11_review import decision


def _guard(store, ledger):
    def guard(account, turn, hold):
        if hold is None or store.renew(account=account, turn=turn, hold=hold, seconds=120)["held"] != "yes":
            raise Failure("access.not_yours", kind="WorkerChanged")
        ledger.guard(account, store.earning_origin(account=account,turn=turn)["unit"], hold)
    return guard


def _freeze(access, store, account, matter, action):
    if action == "stop":
        return store.stop(account=account,matter=matter,request=_request())
    ledger=access.allowance
    return ledger.adjust(account, operation=_request(), authorize=lambda _: "invented-owner",
                         expected=ledger.balance(account)["revision"], action="suspend",
                         reason="Invented suspension", invalidate=Security.invalidate_all)


@pytest.mark.parametrize("action", ["stop", "suspend"])
def test_tls_connect_does_not_hold_exclusion_and_freeze_prevents_request_bytes(case, outside, monkeypatch, action):
    access,store,_=case
    account, accepted = _new(access,store)
    matter,turn=accepted["matter"],accepted["turn"]
    hold=store.claim(account=account,turn=turn,worker=records.run(),seconds=120)["hold"]
    guard=_guard(store, access.allowance)
    connect=http.client.HTTPSConnection.connect
    frozen=[]
    def during_connect(connection):
        connect(connection)
        # A different thread must be able to revoke while TLS is establishing.
        # Holding the issue mutex over connect would time out this revocation.
        with ThreadPoolExecutor(max_workers=1) as pool:
            frozen.append(pool.submit(_freeze,access,store,account,matter,action).result(timeout=4))
    monkeypatch.setattr(http.client.HTTPSConnection,"connect",during_connect)
    outside.gateway=Gateway(outside.folder,openai_at=outside.provider.at,public_list=str(outside.authorities["public"].list),
        before_model=guard,model_exclusion=lambda owner: issue_exclusion(access._key,owner),tries=lambda:Tries(sleep=outside.waited.append))
    failure="access.not_yours" if action=="stop" else "access.suspended"
    with pytest.raises(Failure,match=failure):
        outside.call(answered("This request must never reach the provider."),account=account,matter=matter,turn=turn,hold=hold)
    assert len(frozen)==1 and not outside.provider.asked and not outside.waited
    assert outside.rows("SELECT outcome,code,size FROM outgoing") == [{"outcome":"refused","code":failure,"size":0}]
    assert len(outside.provider.answers)==1
    assert _balance(access.allowance,account)==(100,30,70)


def test_tls_response_is_outside_exclusion_after_permitted_first_write(case,outside,monkeypatch):
    access,store,_=case
    account, accepted = _new(access,store)
    matter,turn=accepted["matter"],accepted["turn"]
    hold=store.claim(account=account,turn=turn,worker=records.run(),seconds=120)["hold"]
    guard=_guard(store,access.allowance)
    getresponse=http.client.HTTPSConnection.getresponse
    frozen=[]
    def while_waiting(connection):
        # This is after the bounded synchronous request write, before waiting
        # for provider response. Its result must not be confused with a new issue.
        with ThreadPoolExecutor(max_workers=1) as pool:
            frozen.append(pool.submit(_freeze,access,store,account,matter,"suspend").result(timeout=4))
        return getresponse(connection)
    monkeypatch.setattr(http.client.HTTPSConnection,"getresponse",while_waiting)
    outside.gateway=Gateway(outside.folder,openai_at=outside.provider.at,public_list=str(outside.authorities["public"].list),
        before_model=guard,model_exclusion=lambda owner: issue_exclusion(access._key,owner))
    result=outside.call(answered("Previously admitted response."),account=account,matter=matter,turn=turn,hold=hold)
    assert len(frozen)==1 and result["output"]=="Previously admitted response."
    assert len(outside.provider.asked)==1 and access.suspended(account)
    row=outside.rows("SELECT outcome,code,size FROM outgoing")[0]
    assert row["outcome"]=="done" and row["size"]>0 and row["code"] is None


@pytest.mark.parametrize("action",["stop","suspend"])
@pytest.mark.parametrize("form",["short answer","question"])
def test_final_checked_issue_and_clarification_recheck_after_independent_review(case,action,form):
    access,store,_=case
    account,accepted=_new(access,store)
    matter,turn=accepted["matter"],accepted["turn"]
    ledger=access.allowance
    lead=Scripted(in_order(hand_in("Invented reviewed result." if form!="question" else "Which desk do you represent?",form=form)))
    reviewer=Scripted(in_order(decision("neutral")),identity="stand-in-review")
    guard=_guard(store,ledger)
    frozen=[]
    @contextmanager
    def right(owner):
        assert len(lead.given)==len(reviewer.given)==1
        # The freeze wins at the publication boundary, after review has
        # finished but before the final guard takes the same exclusion.
        with ThreadPoolExecutor(max_workers=1) as pool:
            frozen.append(pool.submit(_freeze,access,store,owner,matter,action).result(timeout=4))
        with issue_exclusion(access._key,owner):
            yield
    def finish(*args):
        pytest.fail("A refused publication must not earn an allowance unit.")
    engine=Engine(store,lead,LibraryStandIn(store),Checks(store),GoOn(store),reviewer=reviewer,
                  before_model=guard,before_issue=guard,finish_work=finish,issue_exclusion=right)
    runner=Runner(store,engine,wait=0,before_work=guard)
    work=runner.next_work()
    assert work is not None
    work.do()
    assert len(frozen)==1 and len(lead.given)==len(reviewer.given)==1
    page=store.open(account=account,matter=matter)
    assert [entry["whose"] for entry in page["entries"]]==["message"]
    assert page["turn"]==("stopped" if action=="stop" else "paused")
    assert store.earning_witness(account=account,turn=turn)=={"entry":None}
    assert _balance(ledger,account)==(100,30,70)
