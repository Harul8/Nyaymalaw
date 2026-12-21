"""S28 exact owner disclosure and the real browser parent-clearing route."""
import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect,sync_playwright

from nm.engine.folder import FeedbackAssessor
from nm.shared import identifiers
from standins.gateway import ISSUERS
from nm.shared.failures import Failure
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted,in_order,hand_in
from standins.library import LibraryStandIn
from tests.registered import browser_private_headers,observe_private_document,register_if_new,register
from tests.test_s11_review import _engine,decision
from tests.test_s21_drafts import reviewed
from tests.test_s2_invariants import _outgoing,_screenshot,_served
from tests.test_s13_workspace import _upload
from tests.test_s16_supplied import _verified_pack_reader
from tests.test_s35_intake import _exercise,_pdf
from tests.test_s46_tasks import m5_paper
from tests.recent_work import delete_from_list


def assessor(calls):
    def first(**fields):
        calls.append(("first",fields))
        return {"approved":True,"model":"feedback-lead"}
    def second(**fields):
        calls.append(("independent",fields))
        combined=" ".join(fields["projection"].values())
        return {"approved":not ("Amber Reed School" in combined and "Maple Village" in combined),
                "model":"feedback-independent"}
    return FeedbackAssessor(first,second,policy="invented-feedback-v1")


def test_preview_reuse_explicit_commit_view_and_parent_refusal(tmp_path):
    calls=[]
    with _exercise(tmp_path,feedback_assessor=assessor(calls)) as case:
        store=case.store
        sent=store.send(account=case.account,matter="new",words="A private client issue.",expected_revision=0,request=identifiers.new("request"))
        turn=sent["turn"]; matter=sent["matter"]
        hold=store.claim(account=case.account,turn=turn,worker=identifiers.new("job"),seconds=120)["hold"]
        model=Scripted(in_order(hand_in("The document must be checked. Private amount 1,000 credits.",form="full advice")))
        engine=_engine(store,model,reviewed(decision("full")),LibraryStandIn(store))
        assert engine.run_turn(account=case.account,matter=matter,turn=turn,hold=hold)["saved"]=="yes"
        browser="a"*64
        view=store.view_open(account=case.account,browser=browser,matter=matter,operation=identifiers.new("request"))["view"]
        given=dict(account=case.account,matter=matter,browser=browser,view=view,entry="M2",
                   selection="The document must be checked.",mark="helpful",note="Clear instruction.")
        preview=store.feedback_preview(**given)
        assert store.feedback_preview(**given)==preview and len(calls)==2
        owner=case.accounts.enter("google","google-second-advocate","second.advocate@example.com",confirmed=True,issuer=ISSUERS["google"])
        register(case.accounts,owner)
        case.accounts.designate_owner("second.advocate@example.com","google")
        proof=case.accounts.owner_proof(owner)
        context="a"*32; document="b"*32
        case.accounts.private.register(context,document,owner)
        case.accounts.private.mode(context,document,owner,"profile")
        owner_view=case.accounts.private.owner_view(case.accounts.private.member(context,document,owner))
        assert store.feedback_list(proof=proof,owner_view=owner_view)["items"]==[]
        with pytest.raises(Failure):
            store.feedback_read(proof=proof,owner_view=owner_view,feedback=preview["feedback"])
        confirmation={"feedback":preview["feedback"],"digest":preview["digest"],"operation":identifiers.new("request")}
        with pytest.raises(Failure):
            store.feedback_commit(**(given|{"note":"Different note."}),**confirmation)
        next_view=store.view_open(account=case.account,browser=browser,matter=matter,previous=view,operation=identifiers.new("request"))["view"]
        with pytest.raises(Failure):
            store.feedback_commit(**(given|{"view":next_view}),**confirmation)
        given["view"]=next_view
        preview=store.feedback_preview(**given)
        assert len(calls)==4
        confirmation={"feedback":preview["feedback"],"digest":preview["digest"],"operation":identifiers.new("request")}
        assert store.feedback_commit(**given,**confirmation)==store.feedback_commit(**given,**confirmation)
        with pytest.raises(Failure):
            store.feedback_commit(**given,**(confirmation|{"operation":identifiers.new("request")}))
        expected=preview["projection"]
        assert store.feedback_read(proof=proof,owner_view=owner_view,feedback=preview["feedback"])["projection"]==expected
        assert store.feedback_read(proof=proof,owner_view=owner_view,feedback=preview["feedback"])["projection"]==expected
        with pytest.raises(Failure):
            store.feedback_read(proof=proof,owner_view="f"*64,feedback=preview["feedback"])
        assert "Private amount" not in str(expected)
        manifest=json.dumps({"channel":"/api/owner/feedback/"+preview["feedback"],"feedback":preview["feedback"],"digest":preview["digest"]})
        delivery=dict(account=case.accounts.who(owner),matter=matter,guard="d"*64,delivery=identifiers.new("request"),
                      feedback=preview["feedback"],proof=proof,owner_view=owner_view)
        with pytest.raises(Failure):
            store.issue_prepare(**(delivery|{"account":case.account}),digest="b"*64,rendition=manifest,caution="")
        with pytest.raises(Failure):
            store.issue_prepare(**delivery,digest="b"*64,rendition=manifest.replace(preview["digest"],"c"*64),caution="")
        store.issue_prepare(**delivery,digest="b"*64,rendition=manifest,caution="")
        with pytest.raises(Failure):
            store.issue_consume(**(delivery|{"feedback":identifiers.new("feedback")}))
        prep=store.delete_prepare(account=case.account,matter=matter,browser=browser,view=next_view,revision=1,operation=identifiers.new("request"))
        with pytest.raises(Failure):
            store.feedback_read(proof=proof,owner_view=owner_view,feedback=preview["feedback"])
        with pytest.raises(Failure):
            store.issue_consume(**delivery)
        assert not store.feedback_list(proof=proof,owner_view=owner_view)["items"]
        store.delete_cancel(account=case.account,browser=browser,operation=prep["operation"],challenge=prep["challenge"])
        assert store.feedback_read(proof=proof,owner_view=owner_view,feedback=preview["feedback"])["projection"]==expected
        advocate_session=case.accounts.enter("google","google-first-advocate","first.advocate@example.com",confirmed=True,issuer=ISSUERS["google"])
        register(case.accounts,advocate_session)
        closure=case.accounts.closure.prepare(case.account,advocate_session,identifiers.new("request"))
        with pytest.raises(Failure):
            store.feedback_read(proof=proof,owner_view=owner_view,feedback=preview["feedback"])
        assert not store.feedback_list(proof=proof,owner_view=owner_view)["items"]
        case.accounts.closure.cancel(case.account,advocate_session,closure["operation"],closure["challenge"])
        assert store.feedback_read(proof=proof,owner_view=owner_view,feedback=preview["feedback"])["projection"]==expected
        # Preview on a sibling is still private; freezing that parent blocks confirmation.
        other=store.send(account=case.account,matter="new",words="A disposable enquiry.",expected_revision=0,request=identifiers.new("request"))
        hold=store.claim(account=case.account,turn=other["turn"],worker=identifiers.new("job"),seconds=120)["hold"]
        engine=_engine(store,Scripted(in_order(hand_in("Keep the original.",form="full advice"))),
                       reviewed(decision("full")),LibraryStandIn(store))
        assert engine.run_turn(account=case.account,matter=other["matter"],turn=other["turn"],hold=hold)["saved"]=="yes"
        previous=store.view_current(account=case.account,browser=browser)["view"]
        next_view=store.view_open(account=case.account,browser=browser,matter=other["matter"],previous=previous,
                                  operation=identifiers.new("request"))["view"]
        sibling=given|{"matter":other["matter"],"view":next_view,"selection":"Keep the original."}
        pending=store.feedback_preview(**sibling)
        store.delete_prepare(account=case.account,matter=other["matter"],browser=browser,view=next_view,revision=1,operation=identifiers.new("request"))
        with pytest.raises(Failure):
            store.feedback_commit(**sibling,feedback=pending["feedback"],digest=pending["digest"],operation=identifiers.new("request"))
        assert store.feedback_list(proof=proof,owner_view=owner_view)["items"]==[{"feedback":preview["feedback"],"mark":"helpful"}]
        later=store.send(account=case.account,matter=matter,words="The document and Clear instruction together identify a protected person.",
                         expected_revision=1,request=identifiers.new("request"))
        hold=store.claim(account=case.account,turn=later["turn"],worker=identifiers.new("job"),seconds=120)["hold"]
        protected=json.dumps({"form":"full advice","reply":"Retain the protected details privately.",
            "projection":{"protection":[{"hints":["The document","Clear instruction"],"source":"M3","reason":"New combined identification."}]}})
        engine=_engine(store,Scripted(in_order(protected)),reviewed(decision("full")),LibraryStandIn(store))
        assert engine.run_turn(account=case.account,matter=matter,turn=later["turn"],hold=hold)["saved"]=="yes"
        with pytest.raises(Failure):
            store.feedback_read(proof=proof,owner_view=owner_view,feedback=preview["feedback"])
        assert not store.feedback_list(proof=proof,owner_view=owner_view)["items"]
        # Current designated identity is insufficient after leaving the owner view.
        from nm.owner_console import Console
        current=case.accounts.allowance.settings()
        case.accounts.private.mode(context,document,owner,"workspace")
        with pytest.raises(Failure):
            Console(case.accounts,store).change_settings(proof=proof,owner_view=owner_view,
                operation=identifiers.new("request"),expected=current["revision"],action="daily",reason="Invented test",amount=0)
        assert case.accounts.allowance.settings()==current


def m3_paper():
    pack=os.environ.get("NM_S28_PRACTICE_PACK")
    return (Path(pack)/"M3-Kite-44.pdf").read_bytes() if pack else _pdf(
        "Signed studio invoice. Payment and receipt are disputed.",
        "Settlement requires fresh authority. No signed agreement to settle.")


def browser_page(browser,address,who,width,height):
    context=browser.new_context(viewport={"width":width,"height":height})
    asked,errors=[],[]
    context.on("request",lambda request:asked.append(request.url))
    context.route("**/*",lambda route:route.continue_() if route.request.url.startswith(address+"/") else route.abort())
    page=context.new_page()
    observe_private_document(page)
    page.on("pageerror",lambda error:errors.append(str(error)))
    response=page.goto(address+"/app")
    if response and response.status==503:
        # The protected front door may ask for a retry during a concurrent issue.
        page.reload()
    page.get_by_role("link",name="Continue with Google").click()
    page.get_by_role("link",name=who+".advocate@example.com").click()
    register_if_new(page)
    expect(page.get_by_role("heading",name="Start a matter")).to_be_visible()
    return context,page,asked,errors


def feedback_form(page,excerpt,mark,note):
    page.get_by_role("button",name="Give feedback").click()
    expect(page.get_by_label("Selected excerpt")).to_be_visible()
    page.get_by_label("Selected excerpt").fill(excerpt)
    page.get_by_label("Mark this work").select_option(mark)
    page.get_by_label("Your note").fill(note)


def preview(page):
    page.get_by_role("button",name="Preview for owner").click()


def commit(page):
    expect(page.get_by_role("button",name="Send this feedback")).to_be_visible()
    page.get_by_role("button",name="Send this feedback").click()
    expect(page.get_by_role("status").filter(has_text="Feedback sent to the owner.")).to_be_visible()


@pytest.mark.browser
@pytest.mark.parametrize("width,height",[(1280,800),(390,844)])
def test_s28_browser_m5_m3_feedback_safe_preview_and_deleted_parent(tmp_path,width,height):
    m5,m3=m5_paper(),m3_paper()
    calls=[]
    with _exercise(tmp_path,(m5,m3),feedback_assessor=assessor(calls),**_verified_pack_reader(m5)) as case:
        model=Scripted(in_order(
            hand_in("Amber Reed School is mentioned in private material [D1.2]. Preserve the register [D1.1].",form="full advice"),
            hand_in("Settlement requires fresh authority [D1.1]. Private figures are for the advocate only.",form="full advice")))
        engine=_engine(case.store,model,reviewed(decision("full"),decision("full")),LibraryStandIn(case.store))
        runner=Runner(case.store,engine)
        with _served(case.accounts,case.kept,case.store,paper_evaluator=lambda a:a==case.account) as address, sync_playwright() as play, play.chromium.launch() as browser:
            ca,advocate,asked_a,errors_a=browser_page(browser,address,"first",width,height)
            first=_upload(advocate,m5,"M5-Record-63.pdf","application/pdf","SLATE-63. Advise using private evidence. School and village together identify the protected witness.")
            runner.next_work().do()
            expect(advocate.locator(".nms .reply")).to_contain_text("Preserve the register")
            feedback_form(advocate,"Amber Reed School","wrong","Maple Village")
            preview(advocate)
            expect(advocate.get_by_role("status").filter(has_text="could not approve")).to_be_visible()
            expect(advocate.get_by_role("button",name="Send this feedback")).to_be_hidden()
            assert [kind for kind,_ in calls]==["first","independent"]
            assert any("Original D1.2:" in item and "Amber Reed School" in item for item in calls[-1][1]["context"])
            assert "Maple Village" in calls[-1][1]["projection"]["note"]
            _screenshot(advocate,f"S28-A-unsafe-{width}")
            advocate.get_by_label("Selected excerpt").fill("Preserve the register")
            advocate.get_by_label("Your note").fill("First harmless note")
            with advocate.expect_response(lambda response:response.url.endswith("/feedback/preview") and response.ok) as saved:
                preview(advocate)
            candidate=saved.value.json()
            given=saved.value.request.post_data_json
            expect(advocate.get_by_text("Exactly what the owner will see")).to_be_visible()
            advocate.get_by_label("Your note").fill("The source link is helpful.")
            expect(advocate.get_by_role("button",name="Send this feedback")).to_be_hidden()
            stale=advocate.evaluate("""async ([h,url,body])=>(await fetch(url,{method:"POST",headers:{...h,"content-type":"application/json"},body:JSON.stringify(body)})).status""",
                [browser_private_headers(advocate)|{"x-nm-page":saved.value.request.headers["x-nm-page"]},address+"/api/matters/"+first+"/feedback/commit",
                 given|{"note":"The source link is helpful.","feedback":candidate["feedback"],"digest":candidate["digest"],"operation":identifiers.new("request")}])
            assert stale==409
            advocate.get_by_label("Mark this work").select_option("helpful")
            preview(advocate)
            expect(advocate.get_by_text("Exactly what the owner will see")).to_be_visible()
            _screenshot(advocate,f"S28-A-safe-{width}")
            commit(advocate)
            advocate.get_by_role("link",name="+ New matter").click()
            expect(advocate.get_by_role("heading",name="Start a matter")).to_be_visible()
            second=_upload(advocate,m3,"M3-Kite-44.pdf","application/pdf","KITE-44. Studio invoice dispute. Check authority to settle.")
            runner.next_work().do()
            expect(advocate.locator(".nms .reply")).to_contain_text("Settlement requires fresh authority")
            feedback_form(advocate,"Settlement requires fresh authority","wrong","Please clarify the next instruction.")
            preview(advocate)
            expect(advocate.get_by_text("Exactly what the owner will see")).to_be_visible()
            sent=[]
            def lost(route):
                sent.append(route.request.post_data_json)
                if len(sent)==1:
                    assert route.fetch().ok
                    route.abort("failed")
                else:
                    route.continue_()
            advocate.route("**/feedback/commit",lost)
            advocate.get_by_role("button",name="Send this feedback").click()
            expect(advocate.get_by_role("status").filter(has_text="Retry this same feedback")).to_be_visible()
            commit(advocate)
            assert sent[0]==sent[1]
            advocate.unroute("**/feedback/commit",lost)
            with case.kept._database.reading() as db:
                assert db.execute("SELECT count(*) FROM feedback WHERE state='submitted'").fetchone()[0]==2
                ids={row["matter"]:row["id"] for row in db.execute("SELECT matter,id FROM feedback WHERE state='submitted'")}
            denied=advocate.evaluate("""async ([h,id])=>(await fetch('/api/owner/feedback/'+id,{headers:h})).status""",
                                      [browser_private_headers(advocate),ids[first]])
            assert denied==404
            co,owner,asked_o,errors_o=browser_page(browser,address,"second",width,height)
            case.accounts.designate_owner("second.advocate@example.com","google")
            owner.reload()
            owner.get_by_role("button",name="Owner console").click()
            owner.get_by_role("button",name="Feedback",exact=True).click()
            expect(owner.get_by_role("button",name="Open wrong feedback")).to_be_visible()
            def lose_feedback(route):
                assert route.fetch().ok
                route.abort("failed")
            owner.route("**/api/owner/feedback/"+ids[second],lose_feedback)
            owner.get_by_role("button",name="Open wrong feedback").click()
            expect(owner.locator("#owner-panel")).to_be_hidden(timeout=15000)
            owner.unroute("**/api/owner/feedback/"+ids[second],lose_feedback)
            owner.reload()
            owner.get_by_role("button",name="Owner console").click()
            owner.get_by_role("button",name="Feedback",exact=True).click()
            owner.get_by_role("button",name="Open wrong feedback").click()
            expect(owner.get_by_text("Excerpt: Settlement requires fresh authority",exact=True)).to_be_visible()
            expect(owner.get_by_text("Note: Please clarify the next instruction.",exact=True)).to_be_visible()
            expect(owner.locator("#owner-panel")).not_to_contain_text("Private figures")
            expect(owner.locator("#owner-panel")).not_to_contain_text("Amber Reed School")
            owner.get_by_role("button",name="Read this feedback again").click()
            expect(owner.get_by_text("Excerpt: Settlement requires fresh authority",exact=True)).to_be_visible()
            _screenshot(owner,f"S28-B-owner-{width}")
            delete_from_list(advocate)
            advocate.get_by_role("button",name="Prepare deletion",exact=True).click()
            expect(owner.locator("#owner-feedback")).not_to_contain_text("Settlement requires fresh authority",timeout=15000)
            if advocate.get_by_role("button",name="Retry preparation",exact=True).is_visible():
                advocate.get_by_role("button",name="Retry preparation",exact=True).click()
            expect(advocate.get_by_role("button",name="Confirm deletion",exact=True)).to_be_visible()
            advocate.get_by_role("button",name="Confirm deletion",exact=True).click()
            expect(advocate.get_by_role("heading",name="Pretend sign-in")).to_be_visible()
            advocate.get_by_role("link",name="first.advocate@example.com").click()
            expect(advocate.locator("#deletion-receipts")).to_contain_text("Deleted from NM",timeout=15000)
            owner.reload()
            owner.get_by_role("button",name="Owner console").click()
            owner.get_by_role("button",name="Feedback",exact=True).click()
            expect(owner.get_by_role("button",name="Open helpful feedback")).to_be_visible()
            expect(owner.get_by_role("button",name="Open wrong feedback")).to_have_count(0)
            owner.get_by_role("button",name="Open helpful feedback").click()
            expect(owner.get_by_text("Excerpt: Preserve the register",exact=True)).to_be_visible()
            expect(owner.locator("#owner-feedback")).not_to_contain_text("Amber Reed School")
            _screenshot(owner,f"S28-B-sibling-{width}")
            owner.get_by_role("button",name="Today",exact=True).click()
            expect(owner.get_by_role("region",name="Operational status")).to_contain_text("Schedule")
            owner.get_by_role("button",name="Turns and failures",exact=True).click()
            expect(owner.get_by_role("region",name="Turns and failures")).to_contain_text("Provider")
            owner.get_by_role("button",name="Accounts",exact=True).click()
            expect(owner.get_by_role("region",name="Accounts")).to_contain_text("first.advocate@example.com")
            expect(owner.get_by_role("region",name="Accounts")).to_contain_text("Available")
            owner.get_by_role("button",name="Settings and approvals",exact=True).click()
            expect(owner.get_by_role("region",name="Settings and approvals")).to_contain_text("Daily joining limit")
            expect(owner.get_by_role("region",name="Settings and approvals")).to_contain_text("evaluation setting")
            expect(owner.locator("#owner-panel")).not_to_contain_text("Amber Reed School")
            with case.kept._database.reading() as db:
                assert db.execute("SELECT matter FROM feedback WHERE state='submitted'").fetchall()[0][0]==first
                assert db.execute("SELECT count(*) FROM feedback WHERE matter=?",(second,)).fetchone()[0]==0
            # The remaining approved parent also follows reversible account closure.
            advocate.get_by_role("button", name="Settings").click()
            advocate.get_by_role("button",name="Profile",exact=True).click()
            advocate.get_by_role("button",name="Close my account",exact=True).click()
            expect(advocate.get_by_role("heading",name="Close your account?")).to_be_visible()
            expect(owner.locator("#owner-panel")).to_be_hidden(timeout=15000)
            if advocate.get_by_role("button",name="Retry preparation",exact=True).is_visible():
                advocate.get_by_role("button",name="Retry preparation",exact=True).click()
            expect(advocate.get_by_label("Confirm your identity")).to_be_visible(timeout=15000)
            advocate.get_by_role("button",name="Confirm account closure").click()
            expect(advocate.get_by_role("heading",name="Pretend sign-in")).to_be_visible()
            advocate.get_by_role("link",name="first.advocate@example.com").click()
            expect(advocate.locator("#closure-status")).to_contain_text("Account closed",timeout=15000)
            with case.kept._database.reading() as db:
                assert db.execute("SELECT count(*) FROM feedback WHERE account=?",(case.account,)).fetchone()[0]==0
            _screenshot(advocate,f"S28-B-account-closed-{width}")
            assert _outgoing(case.folder)==0 and not errors_a and not errors_o
            assert all(url.startswith(address+"/") for url in asked_a+asked_o)
            ca.close(); co.close()
