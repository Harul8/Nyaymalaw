"""S44 actual joined comparison, original work and retained papers."""
import json
import zipfile

import pytest
from playwright.sync_api import expect, sync_playwright

from nm.checks import Checks
from nm.engine import Engine
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner import GoOn
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, asks, hand_in, in_order
from standins.library import LibraryStandIn, PASSAGES
from tests.engine.test_lead import Turn
from tests.test_s11_review import SEARCH, OPEN, decision
from tests.test_s21_drafts import proposed
from tests.test_s2_invariants import disk, _outgoing, _rows, _screenshot, _served
from tests.test_s3_invariants import _browser, _type
from tests.test_s35_intake import _exercise, _pdf, _query
from tests.front_door.test_s26_independent import case, _enter, _register, _request
from tests.recent_work import choose_matter, close_board, open_board


E1="invented-held-E1"
E2="invented-held-E2"
NEW={"kind":"P","document":"NOTICE_19","points_to":"The Invented Notice Act, 2030, section 19",
     "words":"19. A notice ending a lease may now be made electronically. A private agreement remains operative."}
ISSUE=asks(("search_the_library",{"looking_for":"notice ending lease agreement"}))
EXACT=asks(("read_exactly",{"act":"The Invented Notice Act","provision":"section 19"}))
OLD="AMBER-41. The private agreement uses ten days; receipt account 5 April, confirmation pending."
BEFORE="The private agreement requires ten days after 5 April receipt. The register remains unconfirmed [M1]."
SIDE="Current independent comparison: the private agreement still uses ten days [P3]."
POINT={"entry":"M2","state":"unchanged","reason":"The Invented Notice Act permits electronic notice and leaves the ten-day private agreement intact [P3].","action":"Confirm receipt date.","priority":1}


def compare(points,words=SIDE):
    return json.dumps({"reply":words,"form":"short answer","projection":{"comparison":points}})


def claim(store,account,turn):
    return store.claim(account=account,turn=turn,worker=identifiers.new("job"),seconds=120)["hold"]


def engine(store,lead,reader,library,allowance=None):
    if allowance is None:
        return Engine(store,lead,library,Checks(store),GoOn(store),reviewer=reader)
    allowance.bind_standing_verifier(store.standing_position,store.standing_witness)
    def guard(account,turn,hold):
        scope=store.standing_position(account=account,turn=turn,hold=hold).get("context")
        if scope:
            allowance.guard_standing(account,turn,hold,scope)
        else:
            allowance.guard(account,store.earning_origin(account=account,turn=turn)["unit"],hold)
    def settle(account,turn,entry):
        if store.standing_witness(account=account,turn=turn).get("receipt")==entry:
            allowance.complete_checked(account,turn,entry)
        else:
            allowance.complete_checked(account,store.earning_origin(account=account,turn=turn)["unit"],entry)
    return Engine(store,lead,library,Checks(store),GoOn(store),reviewer=reader,before_model=guard,
                  before_issue=guard,finish_work=settle)


def run_next(store,lead,reader,library,allowance=None):
    task=Runner(store,engine(store,lead,reader,library,allowance),wait=0).next_work()
    assert task
    task.do()


def test_h82_scope_and_actual_current_read():
    turn=Turn(in_order(SEARCH,OPEN,hand_in(BEFORE,form="short answer")),words=OLD)
    scope=dict(account=turn.account,matter=turn.matter)
    library=LibraryStandIn(turn.store,edition=E1)
    reader=Scripted(in_order(SEARCH,OPEN,decision("full")),identity="stand-in-review")
    assert engine(turn.store,turn.model,reader,library).run_turn(**scope,turn=turn.turn,hold=turn.hold)["entry"]=="M2"
    assert turn.store.plan_standing(**scope,edition=E1)["standing"]["state"]=="current"
    earlier=turn.store.conversation(**scope)
    library.edition=E2
    library._passages=PASSAGES+(NEW,)
    first=turn.store.plan_standing(**scope,edition=E2,epoch=1)["standing"]
    assert first==turn.store.plan_standing(**scope,edition=E2,epoch=1)["standing"]
    job=first["work"]; hold=claim(turn.store,turn.account,job)
    lead=Scripted(in_order(ISSUE,EXACT,compare([POINT])))
    reader=Scripted(in_order(ISSUE,EXACT,decision("full")),identity="stand-in-review")
    assert engine(turn.store,lead,reader,library).run_turn(**scope,turn=job,hold=hold)["saved"]=="yes"
    standing=turn.store.standing_status(**scope)["standing"]
    assert standing["state"]=="complete" and standing["points"][0]["state"]=="unchanged"
    assert standing["points"][0]["sources"][0]["name"]==NEW["points_to"]
    assert turn.store.conversation(**scope)==earlier
    assert turn.store.plan_standing(**scope,edition=E2,epoch=1)["standing"]==standing
    assert len(lead.calls)==len(reader.calls)==3
    assert any("Invented Notice Act" in call["rounds"][-1]["answers"][0]["words"] for call in lead.given if call["rounds"] and call["rounds"][-1]["answers"])


def test_a_comparison_after_the_library_changed_shows_and_asks_nothing_and_leaves_the_account_alone():
    """CR-07, CR-08 and CR-12 are for the advocate's own work. A comparison says only what has changed, and the lead is not given its account in it."""
    from tests.test_cr_full_work import WHEN, note
    from tests.test_s11_review import _board
    turn=Turn(in_order(SEARCH,OPEN,asks(("keep_account",{"entries":[note("The agreement gives ten days.","M1")]})),hand_in(BEFORE,form="short answer")),words=OLD)
    scope=dict(account=turn.account,matter=turn.matter)
    library=LibraryStandIn(turn.store,edition=E1)
    assert engine(turn.store,turn.model,Scripted(in_order(SEARCH,OPEN,decision("full")),identity="stand-in-review"),library).run_turn(
        **scope,turn=turn.turn,hold=turn.hold)["entry"]=="M2"
    before=turn.store.conversation(**scope)
    library.edition=E2; library._passages=PASSAGES+(NEW,)
    job=turn.store.plan_standing(**scope,edition=E2,epoch=1)["standing"]["work"]; hold=claim(turn.store,turn.account,job)
    lead=Scripted(in_order(asks(("show_understanding",{"words":"You act for the receiving desk [M1].","questions":None}),("ask_while_working",{"questions":[WHEN]}),
                                ("keep_account",{"entries":[note("It gives eight days.","M1",entry=1)]}),
                                ("put_on_board",{"kind":"fact","words":"Ten days","quote":{"text":"ten days","source":"M1"}})),ISSUE,EXACT,compare([POINT])))
    assert engine(turn.store,lead,Scripted(in_order(ISSUE,EXACT,decision("full")),identity="stand-in-review"),library).run_turn(**scope,turn=job,hold=hold)["saved"]=="yes"
    own={"show_understanding","ask_while_working","keep_account","put_on_board"}
    assert own<={one["name"] for one in turn.model.given[0]["tools"]} and not own&{one["name"] for one in lead.given[0]["tools"]}
    assert turn.store.conversation(**scope)==before
    later=turn.write("What is still open?")["turn"]
    assert [one["words"] for one in turn.store.account_of_issues(account=turn.account,turn=later)["entries"]]==["The agreement gives ten days."]
    assert not _board(turn).get("in_steps")


def test_the_store_itself_shows_and_keeps_nothing_in_a_comparison():
    from tests.test_cr_full_work import note
    turn=Turn(in_order(SEARCH,OPEN,hand_in(BEFORE,form="short answer")),words=OLD)
    scope=dict(account=turn.account,matter=turn.matter)
    library=LibraryStandIn(turn.store,edition=E1)
    assert engine(turn.store,turn.model,Scripted(in_order(SEARCH,OPEN,decision("full")),identity="stand-in-review"),library).run_turn(
        **scope,turn=turn.turn,hold=turn.hold)["entry"]=="M2"
    job=turn.store.plan_standing(**scope,edition=E2,epoch=1)["standing"]["work"]; hold=claim(turn.store,turn.account,job)
    use=dict(account=turn.account,turn=job,hold=hold,step=identifiers.step_name(job,"library",1,1),expected_revision=1)
    made=dict(instructions=["a"*64],models=["stand-in"])
    entry={name:value for name,value in note("It gives eight days.","M1").items() if value is not None}
    for does in (lambda: turn.store.show_understanding(**use,**made,words="You act for the receiving desk [M1]."),
                 lambda: turn.store.ask_while_working(**use,**made,questions=[{"question":"When did it arrive?","why":"The days run from it."}]),
                 lambda: turn.store.keep_account(**use,entries=[entry])):
        with pytest.raises(Failure) as refused:
            does()
        assert refused.value.kind=="StandingScope"


@pytest.mark.parametrize("left",["paused","stopped"])
def test_work_that_the_advocate_has_only_in_part_is_not_compared_until_it_has_ended(left):
    """CR-09: a part can be on the page when the work stops. A change of the library is for the lead that goes on with it, and not for a comparison."""
    from tests.test_cr_full_work import SAID, UNDERSTOOD, last, part, passes, reader, shows
    turn=Turn(in_order(shows(),part(),Failure("gateway.provider_refused"),last()),words=SAID)
    scope=dict(account=turn.account,matter=turn.matter)
    library=LibraryStandIn(turn.store,edition=E1)
    checked=reader(*passes(2))
    with pytest.raises(Failure):
        engine(turn.store,turn.model,checked,library).run_turn(**scope,turn=turn.turn,hold=turn.hold)
    if left=="paused":
        turn.store.set(account=turn.account,turn=turn.turn,hold=turn.hold,state="paused",code="gateway.provider_refused")
    else:
        turn.store.stop(**scope,request=identifiers.new("request"))
    library.edition=E2
    assert turn.store.plan_standing(**scope,edition=E2,epoch=1)["standing"]=={"state":"none"}
    assert turn.store.standing_status(**scope)["standing"]=={"state":"none"}
    turn.store.continue_(**scope,request=identifiers.new("request")); turn.claim()
    assert engine(turn.store,turn.model,checked,library).run_turn(**scope,turn=turn.turn,hold=turn.hold)["entry"]=="M4"
    compared=turn.store.plan_standing(**scope,edition="invented-held-E3",epoch=2)["standing"]
    assert compared["state"]=="pending" and compared["scope"]==["M3","M4"], "what NM had understood, M2, is no advice to compare"
    assert UNDERSTOOD in turn.page()["entries"][1]["words"]


@pytest.mark.browser
@pytest.mark.parametrize("width",[1280,390],ids=["desktop","phone"])
def test_s44_m1_zero_comparison_and_new_instruction(disk,tmp_path,width):
    folder,key,accounts,kept,store,_=disk
    library=LibraryStandIn(store,edition=E1)
    accounts._database.write(lambda db:db.execute("UPDATE allowance_settings SET trial=39"))
    with _served(accounts,kept,store,standing_edition=library.current_edition) as address, sync_playwright() as play, play.chromium.launch() as browser:
        context,page,asked,errors=_browser(browser,address)
        page.set_viewport_size({"width":width,"height":844 if width==390 else 800})
        _type(page,OLD)
        expect(page.locator(".yours .words")).to_have_text(OLD)
        # Only a draft can be downloaded (the owner, 23 December 2026), so the work whose copy is followed here is one.
        run_next(store,Scripted(in_order(SEARCH,OPEN,proposed(BEFORE.replace(" [M1]",""),document="Private reply note",audience="Client",notes=BEFORE))),
                 Scripted(in_order(SEARCH,OPEN,decision("full")),identity="stand-in-review"),library,accounts.allowance)
        matter=page.url.split("#")[-1]
        assert _rows(folder,"matters.db","SELECT number,whose FROM entry WHERE matter=? ORDER BY number",(matter,))==[(1,"message"),(2,"reply")]
        try:
            expect(page.locator(".nms .reply")).to_contain_text("ten days",timeout=8000)
        except AssertionError:
            # The saved ordinary work must be recovered through the actual
            # admitted workspace, without sending or running that work again.
            expect(page.locator("#allowance-values")).to_contain_text("Allowance could not be confirmed")
            page.get_by_role("link",name="+ New matter").click()
            expect(page.get_by_role("heading",name="Start a matter")).to_be_visible()
            choose_matter(page, page.locator("#matters a[href='#"+matter+"']"))
            expect(page.locator(".nms .reply")).to_contain_text("ten days",timeout=15000)
        assert _rows(folder,"matters.db","SELECT number,whose FROM entry WHERE matter=? ORDER BY number",(matter,))==[(1,"message"),(2,"reply")]
        account=_rows(folder,"matters.db","SELECT account FROM matter")[0][0]
        scope=dict(account=account,matter=matter)
        with page.expect_download(timeout=20000) as receipt:
            page.get_by_role("button",name="Download Word",exact=True).click()
            expect(page.locator(".export-controls [role=status]")).to_have_text("The inspected file was given to your browser.",timeout=20000)
        receipt.value.save_as(tmp_path/"before.docx")
        assert (tmp_path/"before.docx").read_bytes().startswith(b"PK")
        original_clock=_rows(folder,"matters.db","SELECT last_message FROM matter")
        # Debit only the original outcome; grant no second user entitlement.
        unrelated=identifiers.new("request")
        held=accounts.allowance.reserve(account,unrelated)
        before=accounts.allowance.balance(account)
        assert before["available"]==0 and before["held"]==30
        with pytest.raises(Failure):
            accounts.allowance.reserve(account,identifiers.new("turn"),original=identifiers.new("turn"),standing_proof="a"*64,hold=1)
        assert accounts.allowance.balance(account)==before
        library.edition=E2; library._passages=PASSAGES+(NEW,)
        page.get_by_role("link",name="+ New matter").click()
        expect(page.get_by_role("heading",name="Start a matter")).to_be_visible()
        choose_matter(page, page.locator("#matters a[href='#"+matter+"']"))
        expect(page.locator("#current-standing")).to_contain_text("historical",timeout=15000)
        job=store.standing_status(**scope)["standing"]["work"]
        pending=_rows(folder,"matters.db","SELECT count(*) FROM standing_work")
        # Ordinary app reopen, same durable job and original retained text.
        page.get_by_role("link",name="+ New matter").click()
        expect(page.get_by_role("heading",name="Start a matter")).to_be_visible()
        choose_matter(page, page.locator("#matters a[href='#"+matter+"']"))
        expect(page.locator("#current-standing")).to_contain_text("historical",timeout=15000)
        assert _rows(folder,"matters.db","SELECT count(*) FROM standing_work")==pending==[(1,)]
        # Actual source outage cannot advance the old edition. Resume via a
        # fresh browser opening of the same durable comparison.
        library.unavailable=True
        run_next(store,Scripted(in_order(ISSUE,EXACT,compare([POINT|{"reason":"The current source is unavailable.","state":"unexamined"}],"Source unavailable."))),
                 Scripted(in_order(ISSUE,EXACT,decision("full")),identity="stand-in-review"),library,accounts.allowance)
        expect(page.locator("#current-standing")).to_contain_text("could not be completed",timeout=15000)
        assert store.standing_status(**scope)["standing"]["state"]=="held"
        assert accounts.allowance.balance(account)["available"]==0
        _screenshot(page,f"S44-A-{width}-outage-held")
        library.unavailable=False
        page.get_by_role("link",name="+ New matter").click()
        expect(page.get_by_role("heading",name="Start a matter")).to_be_visible()
        choose_matter(page, page.locator("#matters a[href='#"+matter+"']"))
        expect(page.locator("#current-standing")).to_contain_text("waiting",timeout=15000)
        assert store.standing_status(**scope)["standing"]["work"]==job
        hold=claim(store,account,job)
        right=store.standing_position(account=account,turn=job,hold=hold)["context"]
        with pytest.raises(Failure):
            accounts.allowance.reserve(account,job,original=right["source"],standing_proof="a"*64,hold=hold)
        with pytest.raises(Failure):
            accounts.allowance.reserve(account,identifiers.new("turn"),original=right["source"],standing_proof=right["proof"],hold=hold)
        with pytest.raises(Failure):
            accounts.allowance.finish(account,job,outcome="earned",amount=0,rule="standing-v1/"+right["proof"],evidence="a"*64)
        assert accounts.allowance.balance(account)["available"]==0
        lead=Scripted(in_order(ISSUE,EXACT,compare([POINT])))
        reader=Scripted(in_order(ISSUE,EXACT,decision("full")),identity="stand-in-review")
        assert engine(store,lead,reader,library,accounts.allowance).run_turn(**scope,turn=job,hold=hold)["saved"]=="yes"
        expect(page.locator("#current-standing")).to_contain_text("unchanged",timeout=15000)
        expect(page.locator(".nms .reply")).to_contain_text("ten days")
        open_board(page)
        page.get_by_text("Read original · The Invented Notice Act, 2030, section 19",exact=True).click()
        expect(page.locator("#current-standing")).to_contain_text("A private agreement remains operative.")
        close_board(page)
        manifests=[json.loads(key.unlock(packet,f"delivery/{identity}/rendition"))
                   for identity,packet in _rows(folder,"matters.db","SELECT id,rendition FROM private_delivery WHERE matter=?",(matter,))]
        assert any(value.get("standing",{}).get("work")==job and value["standing"]["entries"]==[2]
                   and value["standing"]["sources"]==["P3"] for value in manifests)
        assert accounts.allowance.balance(account)["settled"]==before["settled"]
        assert _rows(folder,"accounts.db","SELECT cap,agreed,earned,state FROM allowance_work WHERE unit=?",(job,))==[(0,0,0,"earned")]
        assert accounts.allowance.balance(account)["available"]==0
        assert _rows(folder,"matters.db","SELECT last_message FROM matter")==original_clock
        _screenshot(page,f"S44-A-{width}-zero-comparison")
        calls=(sum(lead.calls.values()),sum(reader.calls.values()))
        with page.expect_download(timeout=20000) as reissue:
            page.get_by_role("button",name="Download Word",exact=True).click()
            expect(page.locator(".export-controls [role=status]")).to_have_text("The inspected file was given to your browser.",timeout=20000)
        reissue.value.save_as(tmp_path/"reissued.docx")
        with zipfile.ZipFile(tmp_path/"before.docx") as old, zipfile.ZipFile(tmp_path/"reissued.docx") as now:
            assert old.read("word/document.xml")==now.read("word/document.xml")
        assert (sum(lead.calls.values()),sum(reader.calls.values()))==calls
        assert accounts.allowance.balance(account)["available"]==0
        assert _rows(folder,"matters.db","SELECT count(*) FROM standing_work")==[(1,)]
        accounts.allowance.finish(account,unrelated,outcome="cancelled",amount=0,rule=held["rule"],
                                  evidence="fixture unstarted unrelated reservation")
        point=POINT|{"state":"changed","reason":"New signed register reports 7 April, so timing changes.","action":"Warn users of earlier 5 April copy."}
        _type(page,"New signed register reports 7 April rather than 5 April. Review the private deadline.")
        expect(page.locator(".yours .words")).to_have_count(2)
        lead=Scripted(in_order(compare([point],"Receipt now contested between 5 and 7 April; ten days unchanged.")))
        reader=Scripted(in_order(ISSUE,EXACT,decision("full")),identity="stand-in-review")
        run_next(store,lead,reader,library,accounts.allowance)
        expect(page.locator(".nms .reply")).to_have_count(2)
        expect(page.locator("#current-standing")).to_contain_text("7 April",timeout=15000)
        open_board(page)
        page.locator("#current-standing details summary").filter(has_text="prior copies").click()
        expect(page.locator("#current-standing")).to_contain_text("word copy")
        expect(page.locator("#entry-2 .historical-work")).to_contain_text("current use held")
        expect(page.locator("#entry-2 .export-controls")).to_be_hidden()
        page.locator("#current-standing").scroll_into_view_if_needed()
        assert accounts.allowance.balance(account)["settled"]<before["settled"]
        _screenshot(page,f"S44-A-{width}-corrected")
        assert not errors and _outgoing(folder)==0 and all(url.startswith(address+"/") for url in asked)
        context.close()


@pytest.mark.browser
@pytest.mark.parametrize("trigger",["take","next"])
def test_s44_m10_wait_for_actual_instruction(tmp_path,trigger):
    original=_pdf("Copy requested on 9 February.","Ready 26 February.")
    late=_pdf("Copy collected 1 March.","Clerk said 3 March. Confirm stamp.")
    with _exercise(tmp_path,documents=(original,late)) as case:
        store,accounts=case.store,case.accounts
        library=LibraryStandIn(store,edition=E1)
        with _served(accounts,case.kept,store,paper_evaluator=lambda account:account==case.account,standing_edition=library.current_edition) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context,page,asked,errors=_browser(browser,address)
            page.set_viewport_size({"width":390 if trigger=="take" else 1280,"height":844 if trigger=="take" else 800})
            _type(page,"PEARL-90. Order 5 February, applied 9 February, ready 26 February. Collection date uncertain. Prepare chronology.")
            expect(page.locator(".yours .words")).to_have_count(1)
            lead=Scripted(in_order(hand_in("Order 5 February; application 9 February; ready 26 February. Collection unexamined.",form="chronology")))
            reader=Scripted(in_order(SEARCH,OPEN,decision("full")),identity="stand-in-review")
            run_next(store,lead,reader,library,accounts.allowance)
            expect(page.locator(".nms .reply")).to_contain_text("Collection unexamined")
            file=tmp_path/"new-copy.pdf";file.write_bytes(late)
            page.locator("#paper-file").set_input_files(file)
            page.get_by_role("button",name="Stage paper").click()
            expect(page.get_by_role("button",name="Keep paper for later")).to_be_visible(timeout=15000)
            page.get_by_role("button",name="Keep paper for later").click()
            expect(page.get_by_role("button",name="Take it in")).to_be_visible(timeout=15000)
            assert _query(case,"SELECT state FROM paper_intake")==[("waiting",)]
            assert not case.cited and _query(case,"SELECT count(*) FROM entry")==[(2,)]
            before=accounts.allowance.balance(case.account)
            _screenshot(page,"S44-B-"+trigger+"-waiting")
            if trigger=="take":
                page.get_by_role("button",name="Take it in").click()
            else:
                _type(page,"Compare the new copying receipt with the chronology.")
            expect(page.locator(".yours .words")).to_have_count(2,timeout=15000)
            assert _query(case,"SELECT state FROM paper_intake")==[("submitted",)] and case.cited
            assert accounts.allowance.balance(case.account)["settled"]==before["settled"]
            point=POINT|{"state":"changed","reason":"Stamp reports collection 1 March, clerk 3 March. Request and ready unchanged; exclusion and filing remain unexamined.","action":"Verify actual collection and applicable filing period."}
            unchanged=POINT|{"topic":"Application and readiness","state":"unchanged","reason":"9 February request and 26 February ready retained.","action":""}
            unseen=POINT|{"topic":"Filing and exclusion","state":"unexamined","reason":"Applicable period and filing date not established.","action":"Obtain governing forum and filing proof."}
            point=point|{"topic":"Collection date"}
            # CR-40: asked once where this comes from, the lead hands it in again as it is.
            lead=Scripted(in_order(*[compare([point,unchanged,unseen],"Collection differs: 1 March stamp vs 3 March report. 9 and 26 February unchanged. Filing and legal exclusion unexamined.")]*2))
            reader=Scripted(in_order(SEARCH,OPEN,decision("full")),identity="stand-in-review")
            run_next(store,lead,reader,library,accounts.allowance)
            expect(page.locator(".nms .reply")).to_have_count(2,timeout=15000)
            expect(page.locator(".nms .reply").last).to_contain_text("unexamined")
            assert _query(case,"SELECT count(*) FROM paper_intake")==[(1,)]
            expect(page.locator("#current-standing")).to_contain_text("Application and readiness")
            expect(page.locator("#current-standing")).to_contain_text("Filing and exclusion")
            expect(page.get_by_role("button",name="Take it in")).to_have_count(0)
            expect(page.locator("#paper-status")).not_to_contain_text("No reading or work started")
            _screenshot(page,"S44-B-"+trigger+"-checked")
            open_board(page)
            page.locator("#current-standing").scroll_into_view_if_needed()
            _screenshot(page,"S44-B-"+trigger+"-standing")
            assert not errors and _outgoing(case.folder)==0 and all(url.startswith(address+"/") for url in asked)
            context.close()

def test_h82_superseded_live_lease_remains_counted_until_actual_return():
    turn=Turn(in_order(SEARCH,OPEN,hand_in(BEFORE,form="short answer")),words=OLD)
    scope=dict(account=turn.account,matter=turn.matter)
    library=LibraryStandIn(turn.store,edition=E1)
    reader=Scripted(in_order(SEARCH,OPEN,decision("full")),identity="stand-in-review")
    assert engine(turn.store,turn.model,reader,library).run_turn(**scope,turn=turn.turn,hold=turn.hold)["entry"]=="M2"
    first=turn.store.plan_standing(**scope,edition=E2,epoch=1)["standing"]["work"]
    hold=claim(turn.store,turn.account,first)
    second=turn.store.plan_standing(**scope,edition="invented-held-E3",epoch=2)["standing"]["work"]
    assert first!=second
    with pytest.raises(Failure):
        turn.store.standing_position(account=turn.account,turn=first,hold=hold)
    assert turn.store.claim_next(worker=identifiers.new("job"),seconds=120,places_for_one=2,places=2)=={}
    assert turn.store.standing_witness(account=turn.account,turn=first).get("cancelled") is None
    assert turn.store.set(account=turn.account,turn=first,hold=hold,state="paused",code="library.unavailable")["state"]=="done"
    assert turn.store.standing_witness(account=turn.account,turn=first)["cancelled"]
    assert turn.store.claim_next(worker=identifiers.new("job"),seconds=120,places_for_one=2,places=2)["selected"]["turn"]==second


def test_shape11_upgrade_preserves_existing_pending_work_and_original_clock(tmp_path):
    from nm import installation,matter_store
    from nm.matter_store.shape import NAME,RENDITION_SHAPE,SHAPE
    from nm.shared import clock,database,locking
    from nm.shared.stamps import Stamp
    key=locking.Key.new()
    locking.keep(key,tmp_path/installation.KEY)
    database.create(tmp_path/NAME,RENDITION_SHAPE,key)
    original=database.Database(tmp_path/NAME,RENDITION_SHAPE,key=key)
    account,matter,turn=(identifiers.new(kind) for kind in ("user","matter","turn"))
    when=clock.written(clock.now())
    def seed(db):
        db.execute("INSERT INTO matter(id,account,began,last_message,state,stamp) VALUES (?,?,?,?,'current',?)",
                   (matter,account,when,when,Stamp(format=1).text()))
        db.execute("INSERT INTO turn(id,matter,account,entry,state,queued,in_line,change,stamp) VALUES (?,?,?,1,'waiting',?,4,1,?)",
                   (turn,matter,account,when,Stamp(format=1).text()))
    original.write(seed);original.close()
    assert installation.work(["installation","--upgrade-matters","--data",str(tmp_path)])=="The matters file was updated"
    assert database.matches_shape(tmp_path/NAME,SHAPE,key)
    kept=matter_store.open_store(tmp_path,key)
    try:
        with kept._database.reading() as db:
            assert tuple(db.execute("SELECT id,purpose,queued,in_line FROM turn").fetchone())==(turn,"ordinary",when,4)
            assert db.execute("SELECT last_message FROM matter").fetchone()[0]==when
    finally:
        kept.close()

def test_shape14_upgrade_keeps_every_turn_and_counts_it_as_medium_effort(tmp_path):
    """The effort chosen with each message (the owner's word, 21 December 2026): a matters file of shape 13 is upgraded in place, its
    turns kept as they were and counted as Medium, and a second upgrade changes nothing."""
    from nm import installation,matter_store
    from nm.matter_store.shape import FEEDBACK_SHAPE,NAME,SHAPE
    from nm.shared import clock,database,locking
    from nm.shared.stamps import Stamp
    key=locking.Key.new()
    locking.keep(key,tmp_path/installation.KEY)
    database.create(tmp_path/NAME,FEEDBACK_SHAPE,key)
    original=database.Database(tmp_path/NAME,FEEDBACK_SHAPE,key=key)
    account,matter,turn=(identifiers.new(kind) for kind in ("user","matter","turn"))
    when=clock.written(clock.now())
    def seed(db):
        db.execute("INSERT INTO matter(id,account,began,last_message,state,stamp) VALUES (?,?,?,?,'current',?)",
                   (matter,account,when,when,Stamp(format=1).text()))
        db.execute("INSERT INTO turn(id,matter,account,entry,state,queued,in_line,change,stamp) VALUES (?,?,?,1,'waiting',?,4,1,?)",
                   (turn,matter,account,when,Stamp(format=1).text()))
    original.write(seed);original.close()
    assert installation.work(["installation","--upgrade-matters","--data",str(tmp_path)])=="The matters file was updated"
    assert installation.work(["installation","--upgrade-matters","--data",str(tmp_path)])=="The matters file is already current"
    assert database.matches_shape(tmp_path/NAME,SHAPE,key)
    kept=matter_store.open_store(tmp_path,key)
    try:
        with kept._database.reading() as db:
            assert tuple(db.execute("SELECT id,purpose,queued,in_line,effort FROM turn").fetchone())==(turn,"ordinary",when,4,"medium")
    finally:
        kept.close()

def test_h70_reconciles_terminal_unearned_standing_without_debit(case):
    accounts,store,_=case
    account=_enter(accounts,"invented-s44","s44@example.test")
    assert _register(accounts,account,_request())["standing"]["state"]=="active"
    sent=store.send(account=account,matter="new",request=_request(),expected_revision=0,words=OLD)
    scope=dict(account=account,matter=sent["matter"])
    library=LibraryStandIn(store,edition=E1)
    lead=Scripted(in_order(SEARCH,OPEN,hand_in(BEFORE,form="short answer")))
    reader=Scripted(in_order(SEARCH,OPEN,decision("full")),identity="stand-in-review")
    run_next(store,lead,reader,library,accounts.allowance)
    before=accounts.allowance.balance(account)
    job=store.plan_standing(**scope,edition=E2,epoch=1)["standing"]["work"]
    hold=claim(store,account,job)
    right=store.standing_position(account=account,turn=job,hold=hold)["context"]
    accounts.allowance.guard_standing(account,job,hold,right)
    # The actual P5 source proves the original; the same proof cannot create
    # a second allowance entitlement or earn without an exact checked result.
    with pytest.raises(Failure):
        accounts.allowance.reserve(account,identifiers.new("turn"),original=right["source"],standing_proof=right["proof"],hold=hold)
    accounts.allowance.reconcile_checked(store.earning_witness,store.standing_witness)
    with accounts._database.reading() as db:
        assert tuple(db.execute("SELECT state,cap,earned FROM allowance_work WHERE unit=?",(job,)).fetchone())==("held",0,0)
    store.plan_standing(**scope,edition="invented-held-E3",epoch=2)
    store.set(account=account,turn=job,hold=hold,state="paused",code="library.unavailable")
    for _ in range(2):
        accounts.allowance.reconcile_checked(store.earning_witness,store.standing_witness)
    with accounts._database.reading() as db:
        assert tuple(db.execute("SELECT state,cap,earned FROM allowance_work WHERE unit=?",(job,)).fetchone())==("cancelled",0,0)
    after=accounts.allowance.balance(account)
    assert (after["available"],after["held"],after["settled"])==(before["available"],before["held"],before["settled"])


def test_h63_standing_notice_manifest_retains_exact_references_without_private_words():
    from nm.front_door.presentation import rendition
    turn=identifiers.new("turn")
    body={"entries":[],"standing":{"state":"complete","work":turn,"edition":E2,"scope":["M2"],
          "notice":"invented private marker","points":[{"entry":"M2","reason":"invented private reasoning",
          "sources":[{"label":"P3","name":"invented original","words":"invented private source text"}]}]}}
    manifest=rendition("/api/matters/owned",json.dumps(body).encode())
    assert manifest["standing"]=={"state":"complete","work":turn,"edition":E2,"entries":[2],"sources":["P3"]}
    assert "invented private" not in json.dumps(manifest)

@pytest.mark.parametrize("case",["sqlite"],indirect=True)
def test_ft44_archived_owned_scope_zero_joins_and_preserves_possible_copy(case):
    from datetime import timedelta
    from nm.shared import clock
    accounts,store,_=case
    # Invented admission with exactly enough for two ordinary checked results
    # and one independent original pending reservation.
    accounts.allowance.change_settings(operation=_request(),authorize=lambda _:"invented fixture operator",expected=0,
                                       action="trial",amount=48,reason="S44 isolated archive arithmetic")
    account=_enter(accounts,"invented-archive","archive@example.test")
    assert _register(accounts,account,_request())["standing"]["state"]=="active"
    library=LibraryStandIn(store,edition=E1)
    matters=[]
    for message in (OLD,"Separate matter. Independently check its own lease terms."):
        sent=store.send(account=account,matter="new",request=_request(),expected_revision=0,words=message)
        run_next(store,Scripted(in_order(SEARCH,OPEN,hand_in(BEFORE,form="short answer"))),
                 Scripted(in_order(SEARCH,OPEN,decision("full")),identity="stand-in-review"),library,accounts.allowance)
        matters.append(sent["matter"])
    scope=dict(account=account,matter=matters[0])
    sibling=dict(account=account,matter=matters[1])
    def possible(target, browser, disposition):
        view=store.view_open(**target,browser=browser,previous=None,operation=_request())["view"]
        identity=_request()
        fields=target|{"browser":browser,"view":view,"delivery":identity,"guard":"a"*64}
        store.issue_prepare(**fields,digest="b"*64,rendition=json.dumps({"entries":[2],"format":"word"}),caution="")
        if disposition=="possible":
            store.issue_consume(**fields)
        else:
            store.issue_unsent(**fields)
        return identity
    uncertain=possible(scope,"a"*64,"possible")
    unsent=possible(scope,"b"*64,"unsent")
    unrelated=possible(sibling,"c"*64,"possible")
    accounts.allowance.reserve(account,_request())
    chronology={one["matter"]:one["last_message"] for one in store.list(account=account)["matters"]}
    earlier=store.conversation(**scope)
    sibling_earlier=store.conversation(**sibling)
    with clock.set_to(clock.now()+timedelta(days=366)):
        assert store.archive_due(due=identifiers.new("job"))=={"archived":2}
        assert all(one["state"]=="archived" for one in store.list(account=account)["matters"])
        assert accounts.allowance.balance(account)["available"]==0
        library.edition=E2;library._passages=PASSAGES+(NEW,)
        first=store.plan_standing(**scope,edition=E2,epoch=1)["standing"]
        assert store.plan_standing(**scope,edition=E2,epoch=1)["standing"]==first
        assert store.standing_status(**sibling)["standing"]["state"]=="none"
        changed=POINT|{"state":"changed","reason":"The electronic notice basis changed under the Invented Notice Act [P3]; private time unchanged.",
                       "action":"Warn of earlier delivery-method assumptions."}
        run_next(store,Scripted(in_order(ISSUE,EXACT,compare([changed],"New electronic notice rule [P3]; warn of earlier method assumptions."))),
                 Scripted(in_order(ISSUE,EXACT,decision("full")),identity="stand-in-review"),library,accounts.allowance)
        answer=store.standing_status(**scope)["standing"]
        assert answer["state"]=="complete"
        assert [(copy["delivery"],copy["certainty"]) for copy in answer["points"][0]["copies"]]==[(uncertain,"possible")]
        assert all(copy["delivery"] not in (unsent,unrelated) for copy in answer["points"][0]["copies"])
        assert store.plan_standing(**scope,edition=E2,epoch=1)["standing"]==answer
        assert store.waiting()["turns"]==[]
        assert store.conversation(**scope)==earlier and store.conversation(**sibling)==sibling_earlier
        assert accounts.allowance.balance(account)["available"]==0
        assert {one["matter"]:one["last_message"] for one in store.list(account=account)["matters"]}==chronology
        assert all(one["state"]=="archived" for one in store.list(account=account)["matters"])


def test_shape16_upgrade_keeps_every_turn_and_starts_with_no_account_of_the_issues(tmp_path):
    """CR-12: a matters file of shape 15, as the live site has it, is upgraded in place, and a second upgrade changes nothing."""
    from nm import installation,matter_store
    from nm.matter_store.shape import NAME,REVIEW_LIMIT_SHAPE,SHAPE
    from nm.shared import clock,database,locking
    from nm.shared.stamps import Stamp
    key=locking.Key.new()
    locking.keep(key,tmp_path/installation.KEY)
    database.create(tmp_path/NAME,REVIEW_LIMIT_SHAPE,key)
    original=database.Database(tmp_path/NAME,REVIEW_LIMIT_SHAPE,key=key)
    account,matter,turn=(identifiers.new(kind) for kind in ("user","matter","turn"))
    when=clock.written(clock.now())
    def seed(db):
        db.execute("INSERT INTO matter(id,account,began,last_message,state,stamp) VALUES (?,?,?,?,'current',?)",
                   (matter,account,when,when,Stamp(format=1).text()))
        db.execute("INSERT INTO turn(id,matter,account,entry,state,queued,in_line,change,stamp,effort) VALUES (?,?,?,1,'waiting',?,4,1,?,'high')",
                   (turn,matter,account,when,Stamp(format=1).text()))
    original.write(seed);original.close()
    assert installation.work(["installation","--upgrade-matters","--data",str(tmp_path)])=="The matters file was updated"
    assert installation.work(["installation","--upgrade-matters","--data",str(tmp_path)])=="The matters file is already current"
    assert database.matches_shape(tmp_path/NAME,SHAPE,key)
    kept=matter_store.open_store(tmp_path,key)
    try:
        with kept._database.reading() as db:
            assert tuple(db.execute("SELECT id,purpose,queued,in_line,effort FROM turn").fetchone())==(turn,"ordinary",when,4,"high")
            assert db.execute("SELECT count(*) FROM issue_account").fetchone()[0]==0
    finally:
        kept.close()
