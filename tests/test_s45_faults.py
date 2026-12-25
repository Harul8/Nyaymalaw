"""S45 exact protected exclusions, recipient notices and actual browser gestures."""
import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect,sync_playwright

from nm import matter_store
from nm.shared import identifiers,database
from nm.shared.failures import Failure
from nm.matter_store.shape import NAME
from nm.installation import KEY
from nm.shared.locking import find
from standins.gateway import Scripted,in_order,hand_in,ISSUERS
from standins.library import LibraryStandIn
from tests.registered import register,browser_private_headers
from tests.test_s2_invariants import _served,_screenshot,_outgoing
from tests.test_s13_workspace import _upload
from tests.recent_work import open_board
from tests.test_s28_feedback import browser_page,m3_paper
from tests.test_s35_intake import _exercise,_pdf
from tests.test_s44_standing import E1,run_next,compare,engine
from tests.test_s21_drafts import proposed
from tests.test_s11_review import SEARCH,OPEN,decision


def m1_paper():
    pack=os.environ.get("NM_S14_PRACTICE_PACK")
    return (Path(pack)/"M1-Loom-41.pdf").read_bytes() if pack else _pdf(
        "A private agreement requires ten days from receipt.",
        "The register mentions 5 April; the actual receipt date needs verification.")


def owner_session(case):
    session=case.accounts.enter("google","google-second-advocate","second.advocate@example.com",confirmed=True,issuer=ISSUERS["google"])
    register(case.accounts,session)
    case.accounts.designate_owner("second.advocate@example.com","google")
    context,document="a"*32,"b"*32
    case.accounts.private.register(context,document,session)
    case.accounts.private.mode(context,document,session,"profile")
    member=case.accounts.private.member(context,document,session)
    return case.accounts.owner_proof(session),case.accounts.private.owner_view(member),case.accounts.who(session)


def record_old(case,account,prompt,words,*,matter="new",identity="stand-in-review"):
    revision=0 if matter=="new" else case.store.open(account=account,matter=matter)["revision"]
    sent=case.store.send(account=account,matter=matter,words=prompt,expected_revision=revision,request=identifiers.new("request"))
    library=LibraryStandIn(case.store,edition=E1)
    lead=Scripted(in_order(SEARCH,OPEN,hand_in(words,form="full advice")))
    reader=Scripted(in_order(SEARCH,OPEN,decision("full")),identity=identity)
    hold=case.store.claim(account=account,turn=sent["turn"],worker=identifiers.new("job"),seconds=120)["hold"]
    assert engine(case.store,lead,reader,library).run_turn(account=account,matter=sent["matter"],turn=sent["turn"],hold=hold)["saved"]=="yes"
    return sent["matter"]


def test_s45_protected_withdrawal_restore_twice_and_harmless_repair(tmp_path):
    with _exercise(tmp_path) as case:
        advocate=case.accounts.enter("google","google-first-advocate","first.advocate@example.com",confirmed=True,issuer=ISSUERS["google"])
        register(case.accounts,advocate)
        owner_proof,owner_view,owner_account=owner_session(case)
        fault=case.accounts.private.faults
        first=record_old(case,case.account,"M1. Private reply period.","Earlier timing advice [P1].")
        record_old(case,case.account,"Check the earlier M2 timing.","Earlier NM work M2 needs the actual original checked [P1].",matter=first,identity="gpt-6.1-terra")
        record_old(case,case.account,"Another question in this enquiry.","Obtain a copy of the original record [P1].",matter=first,identity="gpt-6.1-terra")
        record_old(case,owner_account,"M3. Settlement authority.","Earlier settlement advice [P1].")
        clean=record_old(case,owner_account,"Unrelated private enquiry.","Check the actual notice [P1].",identity="gpt-6.1-terra")
        context,document="c"*32,"d"*32
        case.accounts.private.register(context,document,advocate)
        actual_member=case.accounts.private.member(context,document,advocate)
        member=case.accounts.private.fault_member(actual_member)
        before=case.store.fault_entry(account=case.account,member=member)
        assert before["allowed"] and json.loads(before["notices"])==[]
        # A stopped, older exact synthetic P5 snapshot; protected register is deliberately kept at its current location.
        snapshot=tmp_path/"cutoff"
        snapshot.mkdir()
        case.kept._database.write(lambda db:None)
        # No open transaction; the engine backup sees the checkpointed store.
        case.kept.close()
        database.copy_whole(case.folder/NAME,snapshot/NAME)
        key=find(case.folder/KEY)
        fields=dict(expected=fault.assess(),operation=identifiers.new("request"),selector={"field":"reader","value":"stand-in-review"},
                    reason="reader error",harm="urgent",proof=owner_proof,owner_view=owner_view)
        with pytest.raises(Failure):
            fault.withdraw(**(fields|{"proof":"f"*64}))
        stopped=fault.withdraw(**fields)
        assert fault.withdraw(**fields)==stopped
        with pytest.raises(Failure):
            fault.check({"reader":"stand-in-review"})
        classified=fault.classify(expected=stopped["epoch"],operation=identifiers.new("request"),fault=fields["operation"],
                                 effect="confirmed",proof=owner_proof,owner_view=owner_view)
        current=case.accounts.positions
        notice=None
        for n in range(2):
            folder=tmp_path/f"restore-{n}"
            folder.mkdir()
            database.copy_whole(snapshot/NAME,folder/NAME)
            kept=matter_store.MatterStore.in_folder(folder,key,positions=current,restored=True,
                owner_authority=case.accounts.private.owner_view_authority,feedback_parent=case.accounts.private.feedback_parent_open)
            try:
                store=matter_store.asked_by_card(kept)
                found=store.fault_entry(account=case.account,member=member)
                assert found["epoch"]==classified["epoch"] and not found["allowed"]
                item=json.loads(found["notices"])[0]
                assert item["matter"]==first and item["harm"]=="urgent" and item["affected"]=={"M2":"confirmed","M4":"confirmed","M6":"possible"}
                if notice:
                    assert item["notice"]==notice["notice"] and item["revision"]==notice["revision"]+1 and not item["seen"]
                    assert any(copy["certainty"]=="possible" for copy in item["copies"])
                    with pytest.raises(Failure):
                        store.fault_ack(account=case.account,member=member,notice=notice["notice"],revision=notice["revision"],
                                        digest=notice["digest"],challenge=notice["challenge"],operation=identifiers.new("request"))
                else:
                    notice=item
                    page=json.loads(store.fault_owner_status(proof=owner_proof,owner_view=owner_view,fault=fields["operation"],limit=1)["summary"])
                    assert not page["complete"] and page["cursor"]
                    next_page=page
                    rows=list(page["rows"])
                    while next_page.get("cursor"):
                        next_page=json.loads(store.fault_owner_status(proof=owner_proof,owner_view=owner_view,fault=fields["operation"],
                                                        limit=1,cursor=next_page["cursor"])["summary"])
                        rows.extend(next_page["rows"])
                    assert next_page["confirmed"]==2 and next_page["complete"] and len(rows)==2
                    assert all(set(one)=={"notice","revision","seen"} for one in rows)
                    assert store.fault_material_guard(account=owner_account,matter=clean,entry="M2")=={}
                    with pytest.raises(Failure):
                        store.fault_contacts(proof=owner_proof,owner_view=owner_view,fault=fields["operation"],limit=1,cursor=page["cursor"])
                    # The separately protected, exact synthetic prior notice transfer survives either old cutoff.
                    identity=identifiers.new("request")
                    binding={"context":actual_member.context,"document":actual_member.document,"generation":actual_member.generation}
                    current.commit("private-issue/"+identity,0,"issue/"+identity,{"account":case.account,"matter":None,
                        "guard":"c"*64,"digest":"d"*64,"member":binding,"rendition":{"channel":"/api/faults/notices",
                            "fault_member":member,"fault_presentation":found["presentation"],"fault_checked_epoch":found["epoch"]}})
                    current.commit("private-issue-outcome/"+identity,0,"confirm/"+identity,{"account":case.account,"matter":None,
                                   "guard":"c"*64,"digest":"d"*64,"state":"confirmed"})
                    store.fault_present(account=case.account,member=member,presentation=found["presentation"],delivery=identity)
                    ack=dict(account=case.account,member=member,notice=item["notice"],revision=item["revision"],digest=item["digest"],
                             challenge=item["challenge"],operation=identifiers.new("request"))
                    with pytest.raises(Failure):
                        store.fault_ack(**(ack|{"account":owner_account}))
                    assert store.fault_ack(**ack)==store.fault_ack(**ack)=={"seen":True}
                    # Old protected-only possible exposure, found after the first restored assessment.
                    delivery=identifiers.new("request")
                    current.commit("private-issue/"+delivery,0,"issue/"+delivery,{"account":case.account,"matter":first,
                        "member":binding,"guard":"a"*64,"digest":"b"*64,"rendition":{"entry":2,"format":"word"}})
                    with pytest.raises(Failure):
                        store.fault_entry(account=case.account,member=member,candidate=delivery)
                    with pytest.raises(Failure):
                        store.fault_owner_status(proof=owner_proof,owner_view=owner_view,fault=fields["operation"],limit=1,cursor=page["cursor"])
                with pytest.raises(Failure):
                    store.export_source(account=case.account,matter=first,entry="M2")
                if n==1:
                    sent=store.send(account=case.account,matter="new",words="Unrelated enquiry",expected_revision=0,request=identifiers.new("request"))
                    hold=store.claim(account=case.account,turn=sent["turn"],worker=identifiers.new("job"),seconds=120)["hold"]
                    lead=Scripted(in_order(SEARCH,OPEN,hand_in("Check the notice [P1].",form="full advice")))
                    reader=Scripted(in_order(SEARCH,OPEN,decision("full")),identity="stand-in-review")
                    with pytest.raises(Failure):
                        engine(store,lead,reader,LibraryStandIn(store,edition=E1)).run_turn(account=case.account,matter=sent["matter"],turn=sent["turn"],hold=hold)
                    assert lead.calls and not reader.calls
            finally:
                kept.close()
        # Harmless repair verification is independent and binds the new exact identity.
        other=fault.withdraw(expected=fault.assess(),operation=identifiers.new("request"),
                            selector={"field":"renderer","value":"old-renderer"},reason="rendering error",harm="ordinary",
                            proof=owner_proof,owner_view=owner_view)
        repair=dict(expected=other["epoch"],operation=identifiers.new("request"),fault=other["faults"][-1]["fault"],effect="harmless",
                    successor="fixed-renderer",repair_proof="d"*64,proof=owner_proof,owner_view=owner_view)
        with pytest.raises(Failure):
            fault.classify(**repair)
        fault.verify_repair=lambda one,new,receipt:one["selector"]["value"]=="old-renderer" and new=="fixed-renderer" and receipt=="d"*64
        repaired=fault.classify(**repair)
        assert repaired["faults"][-1]["effect"]=="harmless"
        with pytest.raises(Failure):
            fault.check({"renderer":"old-renderer"})
        fault.check({"renderer":"fixed-renderer"})
        method=fault.withdraw(expected=fault.assess(),operation=identifiers.new("request"),selector={"field":"method","value":"visible-text-2"},
                              reason="reader error",harm="ordinary",proof=owner_proof,owner_view=owner_view)
        before=len(case.scanned)
        from tests.test_s35_intake import NOTICE
        import hashlib
        with pytest.raises(Failure):
            case.reader.check(NOTICE,hashlib.sha256(NOTICE).hexdigest())
        assert len(case.scanned)==before and method["faults"][-1]["effect"]=="unclassified"
        fault.withdraw(expected=fault.assess(),operation=identifiers.new("request"),selector={"field":"document","value":"withdrawn-document"},
                       reason="product error",harm="ordinary",proof=owner_proof,owner_view=owner_view)
        # An index search cannot assert clean absence from an unknown containing index.
        case.kept=matter_store.MatterStore.in_folder(case.folder,key,positions=current,
                  owner_authority=case.accounts.private.owner_view_authority,feedback_parent=case.accounts.private.feedback_parent_open)
        try:
            restored_store=matter_store.asked_by_card(case.kept)
            from nm.authority_sources import Library
            from tests.authority_sources.small_library import make, Meanings
            place=tmp_path/"invented-library"
            make(place)
            library=Library(restored_store,place,meaning=Meanings())
            # Even a query yielding no relevant result must refuse the withdrawn containing index.
            with pytest.raises(Failure) as held:
                library.search(account=case.account,matter=first,looking_for="unrelated imaginary phrase")
            assert held.value.kind=="ContributorWithdrawn"
        finally:
            case.kept.close()


def test_s45_withdrawn_feedback_reader_exact_projection_and_sibling(tmp_path):
    from nm.engine.folder import FeedbackAssessor
    def propose(**fields):
        return {"approved":True,"model":"feedback-proposer"}
    def assess(**fields):
        return {"approved":True,"model":"bad-feedback-reader" if fields["projection"]["mark"]=="wrong" else "clean-feedback-reader"}
    with _exercise(tmp_path,feedback_assessor=FeedbackAssessor(propose,assess,policy="fault-feedback-v1")) as case:
        advocate=case.accounts.enter("google","google-first-advocate","first.advocate@example.com",confirmed=True,issuer=ISSUERS["google"])
        register(case.accounts,advocate)
        proof,view,owner=owner_session(case)
        one=record_old(case,case.account,"First clean legal work.","Check original [P1].",identity="gpt-6.1-terra")
        two=record_old(case,case.account,"Separate clean legal work.","Read the original [P1].",identity="gpt-6.1-terra")
        browser="a"*64
        def selected(matter,previous,mark,selection):
            scope=case.store.view_open(account=case.account,browser=browser,matter=matter,previous=previous,operation=identifiers.new("request"))["view"]
            fields=dict(account=case.account,matter=matter,browser=browser,view=scope,entry="M2",selection=selection,mark=mark,note="Exact feedback.")
            found=case.store.feedback_preview(**fields)
            case.store.feedback_commit(**fields,feedback=found["feedback"],digest=found["digest"],operation=identifiers.new("request"))
            return scope,found
        previous,bad=selected(one,None,"wrong","Check original")
        previous,good=selected(two,previous,"helpful","Read the original")
        previous=case.store.view_open(account=case.account,browser=browser,matter=one,previous=previous,operation=identifiers.new("request"))["view"]
        fields=dict(account=case.account,matter=one,browser=browser,view=previous,entry="M2",selection="Check original",mark="wrong",note="An unsent selection.")
        pending=case.store.feedback_preview(**fields)
        fault=case.accounts.private.faults
        fault.withdraw(proof=proof,owner_view=view,operation=identifiers.new("request"),expected=fault.assess(),
                       selector={"field":"reader","value":"bad-feedback-reader"},reason="reader error",harm="ordinary")
        with pytest.raises(Failure):
            case.store.feedback_read(proof=proof,owner_view=view,feedback=bad["feedback"])
        with pytest.raises(Failure):
            case.store.feedback_guard(proof=proof,owner_view=view,feedback=bad["feedback"])
        with pytest.raises(Failure):
            case.store.feedback_commit(**fields,feedback=pending["feedback"],digest=pending["digest"],operation=identifiers.new("request"))
        assert case.store.feedback_read(proof=proof,owner_view=view,feedback=good["feedback"])["projection"]==good["projection"]
        assert case.store.feedback_list(proof=proof,owner_view=view)["items"]==[{"feedback":good["feedback"],"mark":"helpful"}]


@pytest.mark.browser
@pytest.mark.parametrize("width,height",[(1280,800),(390,844)])
def test_s45_browser_m1_m3_urgent_ack_retry_and_covered_correction(tmp_path,width,height):
    m1,m3=m1_paper(),m3_paper()
    with _exercise(tmp_path,(m1,m3)) as case:
        accounts,store=case.accounts,case.store
        accounts._database.write(lambda db:db.execute("UPDATE allowance_settings SET trial=39"))
        library=LibraryStandIn(store,edition=E1)
        with _served(accounts,case.kept,store,paper_evaluator=lambda _:True,standing_edition=library.current_edition) as address, sync_playwright() as play, play.chromium.launch() as browser:
            a,first,asked_a,errors_a=browser_page(browser,address,"first",width,height)
            # Only a draft can be downloaded (the owner, 23 December 2026), so the work whose copies are followed here is one.
            old1=_upload(first,m1,"M1-Loom-41.pdf","application/pdf","AMBER-41. Advise on private ten-day receipt period.")
            run_next(store,Scripted(in_order(SEARCH,OPEN,proposed("Receipt date is uncertain; ten days must be checked.",
                                                          document="Private reply note",audience="Client",notes="Ten days must be checked [D1.1]."))),
                     Scripted(in_order(SEARCH,OPEN,decision("full")),identity="stand-in-review"),library,accounts.allowance)
            expect(first.locator(".nms .reply")).to_contain_text("ten days",timeout=15000)
            with first.expect_download(timeout=30000) as copy:
                first.get_by_role("button",name="Download Word").click()
            copy.value.save_as(tmp_path/"old.docx")
            unrelated=identifiers.new("request")
            accounts.allowance.reserve(case.account,unrelated)
            balance=accounts.allowance.balance(case.account)
            assert balance["available"]==0
            b,second,asked_b,errors_b=browser_page(browser,address,"second",width,height)
            old2=_upload(second,m3,"M3-Kite-44.pdf","application/pdf","KITE-44. Check the studio invoice settlement authority.")
            run_next(store,Scripted(in_order(SEARCH,OPEN,proposed("Do not settle without authority. Check the original invoice.",
                                                          document="Settlement note",audience="Client",notes="The invoice settles it [D1.1]."))),
                     Scripted(in_order(SEARCH,OPEN,decision("full")),identity="stand-in-review"),library,accounts.allowance)
            expect(second.locator(".nms .reply")).to_contain_text("without authority",timeout=15000)
            accounts.designate_owner("second.advocate@example.com","google")
            second.reload()
            second.get_by_role("button",name="Owner console").click()
            second.get_by_role("button",name="Settings and approvals").click()
            expect(second.get_by_role("heading",name="Product faults")).to_be_visible()
            second.get_by_label("Exact contributor identity").fill("stand-in-review")
            second.get_by_role("button",name="Withdraw contributor").click()
            expect(second.locator("#owner-faults")).to_contain_text("unclassified")
            first.reload()
            expect(first.get_by_role("heading",name="Product notices")).to_be_visible()
            expect(first.locator("#fault-status")).to_contain_text("Assessment is still underway")
            expect(first.locator(".nms .reply")).to_have_count(0)
            _screenshot(first,f"S45-A-withdrawal-{width}")
            second.get_by_role("button",name="Classify confirmed").click()
            expect(second.get_by_text("reader · stand-in-review · confirmed · urgent",exact=True)).to_be_visible()
            second.get_by_role("button",name="Read fault status").click()
            expect(second.locator("#owner-faults")).to_contain_text("Confirmed matters 2")
            expect(second.locator("#owner-faults")).not_to_contain_text("AMBER-41")
            _screenshot(second,f"S45-B-owner-impact-{width}")
            second.get_by_role("button",name="Read urgent account contacts").click()
            expect(second.locator("#owner-faults")).to_contain_text("Please sign in to Nyaymalaw and check the current product notice.")
            with first.expect_response(lambda response:response.url.endswith("/api/faults/notices") and response.ok) as received:
                first.get_by_role("button",name="Check current notices").click()
            old_notice=received.value.json()["notices"][0]
            expect(first.get_by_role("heading",name="Urgent · reader error")).to_be_visible()
            expect(first.get_by_role("button",name="Acknowledge this notice")).to_be_enabled()
            expect(first.locator("#fault-notices")).to_contain_text("word · confirmed")
            _screenshot(first,f"S45-A-urgent-{width}")
            first.get_by_role("button",name="Continue to workspace").click()
            expect(first.get_by_role("heading",name="Start a matter")).to_be_visible(timeout=15000)
            first.reload()
            expect(first.get_by_role("button",name="Acknowledge this notice")).to_be_enabled(timeout=15000)
            # A late recovered possible transfer of the earlier exact file grows the copy set.
            late=identifiers.new("request")
            prior=next(one for one in accounts.positions.recipient_issues(case.account)
                       if one.payload.get("matter")==old1 and one.payload.get("rendition",{}).get("format")=="word")
            accounts.positions.commit("private-issue/"+late,0,"issue/"+late,prior.payload|{"digest":"d"*64})
            first.get_by_role("button",name="Acknowledge this notice").click()
            expect(first.locator("#fault-status")).to_contain_text("could not be found",timeout=15000)
            first.get_by_role("button",name="Check current notices").click()
            expect(first.locator("#fault-notices")).to_contain_text("possible")
            expect(first.get_by_role("button",name="Acknowledge this notice")).to_be_enabled()
            first.get_by_role("button",name="Acknowledge this notice").click()
            expect(first.get_by_role("button",name="Request covered correction")).to_be_enabled()
            first.get_by_role("button",name="Request covered correction").click()
            expect(first.locator("#fault-status")).to_contain_text("comparison",timeout=15000)
            point={"entry":"M2","state":"changed","reason":"The original receipt date remains unverified; correct the date assumption [P1].",
                   "action":"Verify the actual receipt before relying on the private period.","priority":1}
            run_next(store,Scripted(in_order(SEARCH,OPEN,json.dumps({"reply":"Corrected advice: verify the actual date before relying on the private period [P1].","form":"short answer","projection":{"comparison":[point],"outward":{"mode":"same"}}}))),
                     Scripted(in_order(SEARCH,OPEN,decision("full")),identity="gpt-6.1-terra"),library,accounts.allowance)
            after=accounts.allowance.balance(case.account)
            assert all(after[field]==balance[field] for field in ("settled","held","available"))
            with accounts._database.reading() as db:
                assert db.execute("SELECT cap,agreed,earned,state FROM allowance_work WHERE account=? AND rule LIKE 'standing-v1/%'",(case.account,)).fetchall()[0][:]==(0,0,0,"earned")
            first.get_by_role("button",name="Open earlier work").click()
            expect(first.locator("#current-standing")).to_contain_text("Corrected advice",timeout=15000)
            expect(first.locator("#entry-2")).to_contain_text("Earlier work needs checking")
            expect(first.locator("#entry-2").get_by_role("button",name="Download Word")).to_have_count(0)
            # On a phone the matter's board, which holds the corrected copy, opens on its own button.
            open_board(first)
            for name,extension in (("Word","docx"),("PDF","pdf")):
                with first.expect_download(timeout=90000) as checked:
                    first.get_by_role("button",name=f"Download corrected {name}").click()
                checked.value.save_as(tmp_path/f"corrected.{extension}")
            from docx import Document
            assert "Corrected advice" in "\n".join(p.text for p in Document(tmp_path/"corrected.docx").paragraphs)
            import pypdfium2 as pdf
            with pdf.PdfDocument(tmp_path/"corrected.pdf") as corrected:
                assert "Corrected advice" in "".join(page.get_textpage().get_text_range() for page in corrected)
            _screenshot(first,f"S45-A-covered-{width}")
            second.get_by_role("button",name="Back to your work").click()
            expect(second.get_by_role("heading",name="Product notices")).to_be_visible()
            expect(second.get_by_role("button",name="Acknowledge this notice")).to_be_enabled()
            sent=[]
            def lost(route):
                sent.append(route.request.post_data_json)
                if len(sent)==1:
                    assert route.fetch().ok
                    route.abort("failed")
                else:
                    route.continue_()
            second.route("**/api/faults/ack",lost)
            second.get_by_role("button",name="Acknowledge this notice").click()
            expect(second.locator("#fault-status")).to_contain_text("Could not confirm")
            second.get_by_role("button",name="Acknowledge this notice").click()
            expect(second.get_by_role("button",name="Request covered correction")).to_be_enabled()
            assert sent[0]==sent[1]
            second.unroute("**/api/faults/ack",lost)
            second.get_by_role("button",name="Request covered correction").click()
            expect(second.locator("#fault-status")).to_contain_text("comparison",timeout=15000)
            point={"entry":"M2","state":"unchanged","reason":"The original signed invoice confirms the authority remains open [P1].",
                   "action":"No concession without instructions.","priority":1}
            run_next(store,Scripted(in_order(SEARCH,OPEN,compare([point],"Independent recheck: no concession without instructions [P1]."))),
                     Scripted(in_order(SEARCH,OPEN,decision("full")),identity="gpt-6.1-terra"),library,accounts.allowance)
            second.get_by_role("button",name="Open earlier work").click()
            expect(second.locator("#current-standing")).to_contain_text("Independent recheck",timeout=15000)
            with second.expect_download(timeout=30000) as checked:
                second.get_by_role("button",name="Download Word").click()
            checked.value.save_as(tmp_path/"checked.docx")
            assert (tmp_path/"checked.docx").read_bytes().startswith(b"PK")
            _screenshot(second,f"S45-B-reissued-{width}")
            words="New instruction: prepare an unrelated instrument."
            first.get_by_label("Write to NM").fill(words)
            # A send may take several bounded receipt and current-view attempts on a busy runner.
            with first.expect_response(lambda response:response.url.endswith("/api/messages")
                                       and response.ok and response.request.post_data_json.get("words")==words,
                                       timeout=30000):
                first.get_by_role("button",name="Send").click()
            expect(first.locator(".yours .words").last).to_have_text(words,timeout=30000)
            entries=store.open(account=case.account,matter=old1)["entries"]
            assert sum(entry.get("words")==words for entry in entries)==1
            assert accounts.allowance.balance(case.account)["available"]==0
            assert _outgoing(case.folder)==0 and not errors_a and not errors_b
            assert all(url.startswith(address+"/") for url in asked_a+asked_b)
            a.close(); b.close()
