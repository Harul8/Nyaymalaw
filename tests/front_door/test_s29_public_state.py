"""H75 current public claims and actual admission use the same local evidence."""
from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect,sync_playwright

from nm import web_page
from nm.front_door.addresses import SESSION
from nm.shared import clock,identifiers
from nm.shared.failures import Failure
from nm.shared.web_discovery import LIMITATION
from standins.gateway import Scripted,ISSUERS
from standins.library import LibraryStandIn
from tests.front_door.test_public_pages import _effects
from tests.registered import observe_private_document,register_if_new,register
from tests.test_s2_invariants import _screenshot

E1="invented-held-E1"
E2="invented-held-E2"


def configured(make,*args,**kwargs):
    claims=[web_page.Claims(scripted_model=True,joining_open=True,sign_in_mode="scripted")]
    selected=[None]
    instance=make(*args,working=False,claims=lambda:claims[0],
                  standing_edition=lambda:selected[0].current_edition() if selected[0] else None,**kwargs)
    nm=getattr(instance,"nm",instance)
    library=selected[0]=LibraryStandIn(nm.store,edition=E1)
    qualify(nm,claims,library)
    return instance,nm,claims,library


def qualify(nm,claims,library,*,expires=None):
    state=nm.accounts.public_claims()
    now=clock.now()
    qualification=web_page.Qualification(observed=clock.written(now),expires=clock.written(expires or (now+timedelta(minutes=10))),
                           epoch=state["epoch"],notice_digest=state["notice_digest"],settings_revision=state["settings_revision"],
                           edition=library.current_edition(),processor=nm.model.identity,capacity=1)
    claims[0]=replace(claims[0],qualification=qualification)


def start_provider(web):
    return web.get("/sign-in/google",follow_redirects=False).headers["location"].partition("check=")[2]


def finish_provider(web,check,code):
    return web.get("/sign-in/return",params={"check":check,"code":code},follow_redirects=False)


def _account(nm,subject,address):
    return nm.accounts.enter("google",subject,address,confirmed=True,issuer=ISSUERS["google"])


def test_ft29_current_qualification_notice_holdings_expiry_and_withdrawal(whole):
    _,nm,claims,library=configured(whole,"https://testserver",password_only=True)
    with TestClient(nm.app,base_url="https://testserver") as web:
        current=nm.accounts.public_claims()
        assert current["verified"] and current["joining_open"] and current["edition"]==E1
        assert current["processor"]=="stand-in" and current["capacity"]==1
        assert current["trial"]==100 and current["daily"]==20 and not current["web_discovery"]
        assert "Isolated fixture capacity" in web.get("/").text and E1 in web.get("/what-it-holds").text
        assert web.get("/api/me").json()["joining_open"]
        approved=start_provider(web)
        assert finish_provider(web,approved,"first-advocate").headers["location"]=="/app"
        first_session=web.cookies.get(SESSION)
        first_account=nm.accounts.who(first_session)
        assert first_account
        # Current publication changed, stale cached provider authorization cannot create a new identity.
        stale=start_provider(web)
        before=_effects(nm)
        library.edition=E2
        assert "Current qualified legal holdings are unavailable" in web.get("/what-it-holds").text
        assert not nm.accounts.joining_open()
        rejected=finish_provider(web,stale,"second-advocate")
        assert rejected.headers["location"]=="/app?sign-in=not-open"
        assert _effects(nm)==before|{"sign_in_check":before["sign_in_check"]+1}
        qualify(nm,claims,library)
        assert nm.accounts.joining_open() and E2 in web.get("/what-it-holds").text
        # Exact dated current consent changed. Current public notice is available,
        # but approval for previous text cannot admit a new account.
        nm.accounts.registration.publish("privacy","Invented change","Updated invented privacy arrangements.")
        assert "Privacy notice · Current revision 2" in web.get("/legal").text
        assert "Privacy notice · Previous revision 1" in web.get("/legal").text
        assert not nm.accounts.joining_open()
        qualify(nm,claims,library)
        assert nm.accounts.joining_open()
        # The original capacity expiry is checked at the exact boundary.
        expires=clock.now()+timedelta(seconds=2)
        qualify(nm,claims,library,expires=expires)
        with clock.set_to(expires):
            assert not nm.accounts.joining_open()
            assert "Isolated fixture capacity:" not in web.get("/").text
            assert web.cookies.get(SESSION)==first_session
            assert nm.accounts.who(first_session)==first_account # original session still works
        qualify(nm,claims,library)
        # Exercise the actual S45 designated-owner withdrawal, not a page flag.
        owner_session=_account(nm,"google-second-advocate","second.advocate@example.com")
        register(nm.accounts,owner_session)
        nm.accounts.designate_owner("second.advocate@example.com","google")
        context,document="a"*32,"b"*32
        private=nm.accounts.private
        private.register(context,document,owner_session)
        private.mode(context,document,owner_session,"profile")
        member=private.member(context,document,owner_session)
        proof,view=nm.accounts.owner_proof(owner_session),private.owner_view(member)
        withdrawn=private.faults.withdraw(proof=proof,owner_view=view,expected=private.faults.assess(),
                operation=identifiers.new("request"),selector={"field":"model","value":"stand-in"},reason="model error",harm="urgent")
        assert withdrawn["epoch"]>current["epoch"]
        assert not nm.accounts.joining_open() and "New accounts are closed" in web.get("/").text
        assert "Isolated fixture capacity:" not in web.get("/").text
        qualify(nm,claims,library)
        assert not nm.accounts.joining_open(), "same withdrawn identity cannot be requalified by a new date"
        # A different explicitly configured invented adapter must have new proof.
        nm.model=Scripted(identity="gpt-6.1-terra")
        assert not nm.accounts.joining_open()
        qualify(nm,claims,library)
        assert nm.accounts.joining_open() and nm.accounts.public_claims()["processor"]=="gpt-6.1-terra"


def test_st29_plain_joining_flag_cannot_admit_any_account(whole):
    nm=whole("https://testserver",working=False,password_only=True,
             claims=lambda:web_page.Claims(scripted_model=False,joining_open=True))
    with TestClient(nm.app,base_url="https://testserver") as web:
        assert "New accounts are closed" in web.get("/").text
        token=web.get("/api/me").json()
        assert not token["joining_open"]
        before=_effects(nm)
        fields={"email":"invented@example.test","password":"riverfoot42","password_again":"riverfoot42"}
        refusal=web.post("/api/email-access/register",headers={"origin":"https://testserver","x-nm-page":token["email_sign_in"]},json=fields)
        assert refusal.status_code==429
        assert _effects(nm)==before
        result=finish_provider(web,start_provider(web),"first-advocate")
        assert result.headers["location"]=="/app?sign-in=not-open"
        assert _effects(nm)==before|{"sign_in_check":before["sign_in_check"]+1}
        assert not web_page.allows_joining(web_page.Claims(joining_open=True))


def _visitor(browser,address,width):
    context=browser.new_context(viewport={"width":width,"height":844 if width==390 else 800})
    asked=[];errors=[]
    context.route("**/*",lambda route:route.continue_() if route.request.url.startswith(address+"/") else route.abort())
    context.on("request",lambda request:asked.append(request.url))
    page=context.new_page();observe_private_document(page)
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.goto(address+"/")
    return context,page,asked,errors


def _nav(page,name):
    page.get_by_role("navigation",name="Site").get_by_role("link",name=name,exact=True).click()


@pytest.mark.browser
@pytest.mark.parametrize("width",[1280,390],ids=["desktop","phone"])
def test_s29a_m6_visitor_checks_limits_and_terms(served,width):
    instance,nm,claims,library=configured(served)
    address=instance.address
    with sync_playwright() as play,play.chromium.launch() as browser:
        context,page,asked,errors=_visitor(browser,address,width)
        expect(page.locator("#model-status")).to_contain_text("real legal work and independent review are unavailable")
        expect(page.locator("#web-discovery-status")).to_have_text(LIMITATION)
        expect(page.locator("#joining-status")).to_contain_text("invented test accounts only")
        _nav(page,"What it holds")
        expect(page.locator("#holdings-status")).to_contain_text(E1)
        expect(page.locator("main")).to_contain_text("14 December 2026")
        expect(page.locator("#not-held")).to_contain_text("historical coverage gaps")
        _nav(page,"Plans")
        expect(page.locator("#trial-status")).to_contain_text("100 units")
        expect(page.locator("#trial-status")).to_contain_text("20 per Indian calendar day")
        expect(page.locator("#allowance-status")).to_contain_text("30 test units")
        expect(page.locator("#allowance-status")).to_contain_text("9 units")
        expect(page.locator("#allowance-status")).to_contain_text("covered at zero")
        expect(page.locator("main")).to_contain_text("person who arranged it")
        expect(page.locator("main")).to_contain_text("Paid plans and online checkout are outside version 1")
        _screenshot(page,f"S29-A-{width}-trial")
        _nav(page,"Trust")
        expect(page.locator("main")).to_contain_text("Norton exception")
        expect(page.locator("main")).to_contain_text("Defender is required before invitations")
        expect(page.locator("main")).to_contain_text("Cross-matter conflict checks are not provided")
        page.get_by_role("link",name="Support and grievance contact").click()
        expect(page.locator("#responsible")).to_contain_text("person who arranged it for help")
        page.get_by_role("link",name="Privacy notice",exact=True).click()
        index=page.locator("#notice-versions")
        expect(index.get_by_role("link")).to_have_count(3)
        for name in ("Privacy notice","Sharing with the AI model provider","Terms of use"):
            expect(index.get_by_role("link",name=name+" · Current revision 1",exact=False)).to_be_visible()
        index.scroll_into_view_if_needed()
        _screenshot(page,f"S29-A-{width}-notices")
        index.get_by_role("link",name="Privacy notice · Current revision 1",exact=False).click()
        expect(page.locator("body")).to_contain_text("Revision 1")
        assert not context.cookies()
        assert not errors and all(url.startswith(address+"/") for url in asked)
        assert _effects(nm)["account"]==0
        context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width",[1280,390],ids=["desktop","phone"])
def test_s29b_m4_stale_public_page_cannot_join(served,width):
    instance,nm,claims,library=configured(served)
    address=instance.address
    # Existing active account survives the withdrawn/new-admission state.
    first=_account(nm,"google-first-advocate","first.advocate@example.com")
    register(nm.accounts,first)
    with sync_playwright() as play,play.chromium.launch() as browser:
        context,page,asked,errors=_visitor(browser,address,width)
        _nav(page,"Plans")
        expect(page.locator("#trial-status")).to_contain_text("100 units")
        page.get_by_role("link",name="Try the invented demonstration").first.click()
        page.get_by_role("link",name="Continue with Google").click()
        # User is already on the pretend provider screen from the older public page.
        before=_effects(nm)
        settings=nm.accounts.allowance.settings()
        nm.accounts.allowance.change_settings(operation=identifiers.new("request"),authorize=lambda _:"invented fixture owner",
                     expected=settings["revision"],action="trial",amount=135,reason="M4 local trial settings exercise")
        assert not nm.accounts.joining_open()
        page.get_by_role("link",name="second.advocate@example.com").click()
        expect(page.locator("body")).to_contain_text("NM is not taking new accounts at present",timeout=15000)
        assert _effects(nm)["account"]==before["account"]
        assert _effects(nm)["identity"]==before["identity"]
        assert _effects(nm)["session"]==before["session"]
        # Reopen the public page and see the new setting, not the old positive claim.
        page.goto(address+"/plans")
        expect(page.locator("#joining-status")).to_have_text("New accounts are closed.")
        expect(page.locator("#trial-status")).to_contain_text("135 units")
        expect(page.locator("#evidence-status")).to_contain_text("could not be verified")
        _screenshot(page,f"S29-B-{width}-closed")
        page.get_by_role("link",name="Existing account sign-in").first.click()
        page.get_by_role("link",name="Continue with Google").click()
        page.get_by_role("link",name="first.advocate@example.com").click()
        assert not register_if_new(page)
        expect(page.get_by_role("heading",name="Start a matter")).to_be_visible(timeout=15000)
        assert _effects(nm)["account"]==before["account"]
        expect(page.locator("#words")).to_be_editable()
        assert page.locator("#words").bounding_box()["width"]>width*0.45
        # The message box no longer carries the web-discovery line (the owner's word, 21 December 2026); the public pages still say it.
        expect(page.locator("#web-discovery-status")).to_have_count(0)
        page.locator("#words").fill("Invented M4 chronology exercise.")
        expect(page.locator("#words")).to_have_value("Invented M4 chronology exercise.")
        page.locator("#words").fill("")
        _screenshot(page,f"S29-B-{width}-existing")
        page.get_by_role("button", name="Settings").click()
        page.get_by_role("button",name="Sign out").click()
        qualify(nm,claims,library)
        page.goto(address+"/plans")
        expect(page.locator("#joining-status")).to_contain_text("invented test accounts only")
        expect(page.locator("#trial-status")).to_contain_text("135 units")
        _screenshot(page,f"S29-B-{width}-requalified")
        assert not errors and all(url.startswith(address+"/") for url in asked)
        context.close()
