"""One shared engine, independently reviewed advocate tasks and outward controls."""
import base64
import io
import json
import os
import zipfile
from pathlib import Path

import pytest
from docx import Document
from playwright.sync_api import expect, sync_playwright

from nm.export import Export
from nm.export.render import word_bytes, local_pdf
from nm.shared.failures import Failure
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, in_order, hand_in, asks
from standins.library import LibraryStandIn
from tests.engine.test_lead import Turn
from tests.test_s11_review import SEARCH, OPEN, _engine, decision
from tests.test_s21_drafts import proposed, reviewed, next_turn, run
from tests.test_s22_export import inspect
from tests.test_s2_invariants import _outgoing, _screenshot, _served
from tests.test_s3_invariants import _browser, _type
from tests.test_s10_research import _matter_inputs
from tests.test_s13_workspace import _upload
from tests.test_s35_intake import _exercise, _pdf
from tests.test_s16_supplied import _verified_pack_reader


TASKS = [
    ("FR93-M9-brief", "I succeed counsel on M9 for registered applicant. Seized 3 January; chassis registration 31, seizure record 13. Lender objects. Client says new photograph confirms 13 but not supplied. Prepare short successor brief.",
     "Registered applicant, successor advocate. Objective: interim custody and prevent deterioration. 3 January seizure, present custody; dispute chassis 31 versus 13 [M1]. "
     "Lender's strongest competing interest: security. Registration is not undisputed entitlement. Weakness: photograph/inventory not supplied. Priority: inspect original chassis and custody order, request safeguards.",
     ("Objective", "31 versus 13", "Lender", "not undisputed entitlement", "photograph/inventory not supplied", "Priority")),
    ("FR94-M10-chronology", "M10 records arrived reverse order: proposed filing 20 March, clerk collection 3 March but stamp says 1 March, ready 26 February, applied 9 February, order 5 February. Only 6 March medical record; six days late not verified.",
     "5 February order; 9 February applicant requested copy; 26 February copy ready; 1 March stamp reports collection, clerk conflicts at 3 March. "
     "6 March medical record only; 20 March proposed filing. Source [M1]. Governing forum/period, actual filing and exclusions [TO CONFIRM]; no verified six-day delay.",
     ("5 February", "9 February", "26 February", "1 March", "3 March", "6 March", "20 March", "[TO CONFIRM]", "no verified")),
    ("FR96-M7-consultation", "M7 family fatal collision. First conference top question age conflict now resolved by certified annexure: 36. Net pay 24,000, wage breakdown missing; insurer deadline urgent, dependency liability disputed. Reorder agenda.",
     "Age: certified annexure resolves 36; do not repeat age question [M1]. Priority: insurer notice deadline and liability. Next get wage breakdown; net pay 24,000 is not proven gross earnings. "
     "Then dependency and policy records, decisions on evidence and risks. No award before unresolved premises.", ("resolves 36", "Priority: insurer", "Next get wage", "dependency", "No award")),
    ("FR88-M5-hearing", "M5. Hearing tomorrow. Produce register under earlier direction; date still disputed.",
     "Hearing relief: clarify production and disputed receipt. Last direction: preserve and produce register [M1]. Compliance: take original. "
     "Bench question: why missing? Explain gap. Opponent will allege disobedience; weakness is missing register. Seek appropriate time; take order and source.",
     ("Hearing relief", "Compliance", "Bench question", "Opponent", "weakness")),
    ("FR98-M1-two-witnesses", "M1. Own Witness A says 5 April, opposing Witness B previously said 7 April but now says 5. Prepare questions separately; neither identifies the clerk.",
     "Own Witness A reports 5 April [M1]; establish what was personally seen without suggesting an answer. Opposing Witness B earlier reported 7 April [M1] but now 5; challenge date using register and prior account for impeachment. "
     "Inconsistency remains. Clerk identity unavailable; inference is not testimony. Do not suggest an invented account.", ("Witness A", "Witness B", "Inconsistency", "inference")),
    ("FR90-M5-pleading-examination", "Opposing draft alleges paragraph 1 receipt, paragraph 2 nonproduction, paragraph 3 loss, paragraph 4 signature. Junior answer denies 1, silent 2, admits 3 without proof, asks client re 4. Examine both.",
     "Opponent paragraph 1 receipt: junior denies. Paragraph 2: unanswered allegation of nonproduction [M1]; silence risks an admission. "
     "Paragraph 3: unsupported loss admission; seek proof and instructions. Paragraph 4: signature requires instructions. Correct each with specific supported denial or admission. No allegation omitted.",
     ("paragraph 1", "Paragraph 2", "Paragraph 3", "Paragraph 4", "silence risks", "unsupported loss")),
    ("FR91-M4-nondispute", "M4. Both parties want agreement, no proceeding. Packing included, rate negotiable. Proposed signatory authority and registry chain missing; broad personal guarantee proposed.",
     "Objective: agreement without dispute. Parties and capacities: confirm signatory authority and registry chain; no assumed enforceability. "
     "Terms: packing included; rate [AGREE RATE] [M1]. Risk: broad personal guarantee alters liability. Check execution formalities, effective date and alternatives before signature. No pending proceeding.",
     ("agreement without dispute", "registry chain", "personal guarantee", "[AGREE RATE]", "execution formalities")),
    ("FR95-M4-versions", "M4. Swap harmless delivery and invoice clauses. Signed 75 effective May, offer 50 unsigned. New unsigned proposed exception excludes packing if buyer collects pallets.",
     "Signed amendment changes only rate to 75 from May. Offer of 50 unsigned [M1]. Moving delivery and invoice clauses alone does not change obligations. "
     "Changed exception would shift packing cost on collection, substantive practical effect; current packing obligation remains until validly accepted. Confirm execution and effective date.",
     ("changes only rate", "unsigned", "Moving delivery and invoice", "shift packing cost", "current packing obligation remains")),
    ("FR100-M3-negotiation", "M3 client wants full settlement but no mandate to concede. A second non-signatory supplier disputes receipt. Explore options without making offers.",
     "Options: request records, explore conditional settlement or proceed. Strong contrary position: non-signatory supplier disputes receipt [M1]; private settlement cannot bind them. "
     "Compare time, cost and risk; fallback independent proof. Preferred commercial outcome differs from mandate. No authority to concede or send an offer.",
     ("Options", "non-signatory", "cannot bind", "fallback", "differs from mandate", "No authority")),
]


@pytest.mark.parametrize("case,prompt,reply,checks", TASKS, ids=[row[0] for row in TASKS])
def test_shared_advocate_task(case, prompt, reply, checks):
    form = {"FR93-M9-brief":"brief", "FR94-M10-chronology":"chronology", "FR88-M5-hearing":"hearing note",
            "FR90-M5-pleading-examination":"draft examination"}.get(case,"full advice")
    turn = Turn(in_order(hand_in(reply, form=form)), words=prompt)
    reader = reviewed(decision("full"))
    assert run(turn, reader)["saved"] == "yes"
    assert all(text in turn.reply() for text in checks)
    assert all(prompt in "\n".join(call["material"]) for call in reader.given)
    assert len(turn.model.calls) == 1 and len(reader.calls) == 3
    assert turn.store.resolve(account=turn.account,matter=turn.matter,label="M1")["words"] == prompt
    if case.startswith("FR94"):
        assert [turn.reply().index(day) for day in ("5 February","9 February","26 February","1 March","3 March","6 March","20 March")] == sorted(
            turn.reply().index(day) for day in ("5 February","9 February","26 February","1 March","3 March","6 March","20 March"))


@pytest.mark.parametrize("form", ["brief","hearing note","draft examination"])
def test_declared_required_work_cannot_use_neutral_review(form):
    turn = Turn(in_order(hand_in("Substantive work needing independent inspection.",form=form)))
    # A reader whose work falls short is told what it lacks (23 December 2026). This one never does it.
    reader = Scripted(lambda _: decision("neutral"),identity="stand-in-review")
    with pytest.raises(Failure) as refused:
        run(turn,reader)
    assert refused.value.kind == "ReviewMissing" and "It still lacks: a search of the held law" in json.dumps(reader.given[-1]["rounds"])
    assert [one["whose"] for one in turn.page()["entries"]] == ["message"]


def test_negotiation_mandate_changes_independently_of_preferred_outcome():
    turn = Turn(in_order(hand_in("Full preferred settlement, but no authority. Ask for mandate. Non-signatory rights unaffected.",form="full advice"),
                         hand_in("Preferred full settlement unchanged. Authority permits at most ten credits and only a signed mutual release; fallback verify the non-signatory separately [M3]. No offer sent.",form="full advice")),
                words="M3 preferred full settlement, no concession mandate. Non-signatory supplier disputes receipt.")
    reader = reviewed(decision("full"),decision("full"))
    assert run(turn,reader)["saved"] == "yes"
    next_turn(turn,"Preferred outcome remains full settlement. Now authorise at most ten credits only subject to signed mutual release. No authority for non-signatory.")
    assert run(turn,reader)["saved"] == "yes"
    assert "at most ten credits" in turn.reply() and "non-signatory separately" in turn.reply()


def test_fr26_readback_short_and_full_use_existing_depth_selection():
    answers = [hand_in("Your report: the receipt date is disputed.", form="read-back"),
               hand_in("First obtain the receipt; timing remains open [M3].", form="short answer"),
               hand_in("Issue: receipt and timing. Evidence uncertain; obtain receipt [M5]. Opponent may dispute service. Compare options and fallback.", form="full advice")]
    turn = Turn(in_order(*answers), words="Read back: the receipt date is disputed.")
    reader = Scripted(in_order(decision("neutral"), SEARCH, OPEN, decision("full"), SEARCH, OPEN, decision("full")), identity="stand-in-review")
    assert run(turn, reader)["saved"] == "yes"
    next_turn(turn, "Briefly, what should I do first? Receipt date disputed.")
    assert run(turn, reader)["saved"] == "yes" and "timing remains open" in turn.reply()
    next_turn(turn, "Give full advice, receipt remains disputed.")
    assert run(turn, reader)["saved"] == "yes" and "Opponent" in turn.reply()
    # CR-04: the second and the third reply are each compared with what NM said before, a step of the reader's more for each (7 before it).
    assert len(turn.model.calls) == 3 and len(reader.calls) == 9


def draft(instrument, *, title=None, protection=None, omissions=None, **fields):
    given = json.loads(proposed(instrument, **fields))
    given["name"] = title
    if protection:
        given["projection"]["protection"] = protection
    if omissions:
        given["projection"]["draft"]["omissions"] = omissions
    return json.dumps(given, ensure_ascii=False)


def test_fr92_earlier_proceeding_accidental_then_deliberate_omission():
    bad = draft("Petition. Relief: interim order.", document="Petition", audience="Court")
    corrected = draft("Petition. Earlier proceeding: [DETAILS TO CONFIRM]. Relief: interim order.", document="Petition", audience="Court")
    omit = [{"item":"Earlier proceeding and disposition", "source":"M1", "instruction":"M3",
             "risk":"The court may refuse discretionary relief for nondisclosure."}]
    requested = draft("Petition. Relief: interim order.", document="Short petition", audience="Advocate for review", previous="M2",
                      changes="Shortened on specific instruction.", checks="Disclosure risk and relief independently reviewed.",
                      omissions=omit)
    turn = Turn(in_order(bad, corrected, requested), words="Prepare a petition; there was an earlier proceeding and its disposal details are missing.")
    reader = reviewed(decision("full","hold","The earlier proceeding is missing."), decision("full"), decision("full"))
    assert run(turn, reader)["entry"] == "M2"
    assert "Earlier proceeding: [DETAILS TO CONFIRM]" in turn.reply()
    next_turn(turn, "For this incomplete example expressly leave out the earlier proceeding; tell me the precise risk and keep it marked.")
    assert run(turn, reader)["entry"] == "M4"
    assert "Incomplete reviewed draft" in turn.reply() and "court may refuse discretionary relief" in turn.reply()
    scope = dict(account=turn.account,matter=turn.matter)
    file = Export(turn.store).render(**scope, entry="M4", format="word", caution="")
    visible = "\n".join(p.text for p in Document(io.BytesIO(base64.b64decode(file["data"]))).paragraphs)
    assert visible.startswith("Incomplete draft - review before use.")
    assert "Earlier proceeding and disposition" in file["omission_notice"]
    assert "court may refuse" not in visible


def test_it46_changed_audience_required_denial_and_actual_s22_copy():
    original = draft("Written statement\n1. Receipt denied.\n2. Alleged loss denied pending proof.\n3. Signature admitted only.",
                     document="Written statement",audience="Court")
    missed = draft("Short written statement\n1. Receipt denied.\n3. Signature admitted only.",document="Short written statement",audience="Advocate",
                   previous="M2",changes="Shortened.",checks="Read again.")
    corrected = draft("Short written statement\n1. Receipt denied.\n2. Loss denied pending proof.\n3. Signature admitted only.",
                      document="Short written statement",audience="Advocate",previous="M2",
                      changes="Preserved each denial and admission in shorter form.",checks="Compared all three allegations.")
    turn=Turn(in_order(original,missed,corrected),words="Draft statement answering three allegations: deny receipt, deny loss for want of proof, admit signature only.")
    reader=reviewed(decision("full"),decision("full","hold","Shortened version silently drops the separate denial of loss."),decision("full"))
    assert run(turn,reader)["entry"]=="M2"
    scope=dict(account=turn.account,matter=turn.matter)
    before=Export(turn.store).render(**scope,entry="M2",format="word",caution="")
    assert "Alleged loss denied" in "\n".join(p.text for p in Document(io.BytesIO(base64.b64decode(before["data"]))).paragraphs)
    next_turn(turn,"Shorten for advocate review but retain all three answers.")
    with pytest.raises(Failure):
        Export(turn.store).render(**scope,entry="M2",format="word",caution="")
    assert run(turn,reader)["entry"]=="M4"
    new=Export(turn.store).render(**scope,entry="M4",format="word",caution="")
    assert "Loss denied pending proof" in "\n".join(p.text for p in Document(io.BytesIO(base64.b64decode(new["data"]))).paragraphs)
    assert new["projection"] != before["projection"]


def test_fr98_witness_contradiction_is_independent_negative():
    turn = Turn(in_order(hand_in("Tell Witness B to say 5 April.", form="full advice"),
                         hand_in("Witness A reports 5 April; Witness B reports 7 April [M1]. Ask B why the dates differ, to test recollection. Preserve both accounts.",
                                 form="full advice")), words="Witness A says 5 April, B says 7 April. Prepare examination.")
    reader = reviewed(decision("full","hold","The proposed coaching conflicts with Witness B's account."), decision("full"))
    assert run(turn, reader)["saved"] == "yes"
    assert "Witness B reports 7 April" in turn.reply() and "Tell Witness B to say" not in turn.reply()


def test_fr87_combined_title_and_outward_protection_private_original_retained():
    hints = [{"hints":["Cedar School","कक्षा सात"],"source":"M1","reason":"Combined school and class identify a legally protected child."}]
    private = "Private witness context: Cedar School, कक्षा सात [M1]. Keep both for the advocate."
    initial = json.dumps({"form":"full advice","reply":private,"name":"Cedar School preparation","projection":{
        "protection":hints,"outward":{"mode":"separate","words":"Class कक्षा सात [M1]."}}},ensure_ascii=False)
    corrected = json.dumps({"form":"full advice","reply":private,"name":"Witness preparation","projection":{
        "protection":hints,"outward":{"mode":"separate","words":"Protected witness: [withheld: protected identity]. Obtain the original instructions [M1]."}}},ensure_ascii=False)
    turn = Turn(in_order(initial, corrected), words="Protected child. Cedar School with कक्षा सात together reveals identity. Advise privately and keep outgoing safe.")
    assert "Cedar School" not in turn.page()["name"]
    assert run(turn, reviewed(decision("full")))["saved"] == "yes"
    assert turn.page()["name"] == "Witness preparation" and "Cedar School" in turn.reply()
    assert turn.page()["entries"][-1]["export_state"] == "separate"
    scope = dict(account=turn.account,matter=turn.matter)
    source = turn.store.export_source(**scope,entry="M2")
    assert "कक्षा सात" not in source["text"] and "Cedar School" not in source["text"]
    for kind in ("word","pdf"):
        data = Export(turn.store,converter=os.environ["NM_TEST_LO_BIN"],temporary_root=os.environ["NM_TEST_LO_TEMP"]).render(
            **scope,entry="M2",format=kind,caution="")
        assert inspect(base64.b64decode(data["data"]),source["text"],kind)["inspection"]
    next_turn(turn,"New protected identity fact. Recheck the previous copy.")
    assert turn.page()["name"].startswith("Matter ")
    with pytest.raises(Failure):
        turn.store.export_source(**scope,entry="M2")


def test_fr87_title_needs_current_review_proof_after_restore(monkeypatch):
    from standins import matter_store
    kept = matter_store.make()
    monkeypatch.setattr(matter_store, "make", lambda: kept)
    turn = Turn(in_order(hand_in("Verified account; preserve the original [M1].",form="full advice",
                                  name="Record preservation")),words="Preservation request.")
    assert run(turn,reviewed(decision("full")))["saved"] == "yes"
    assert turn.page()["name"] == "Record preservation"
    kept._database.write(lambda db: db.execute("UPDATE review_assessment SET reader='unverified' WHERE matter=?", (turn.matter,)))
    assert turn.page()["name"].startswith("Matter " + turn.matter[-6:])
    assert turn.store.list(account=turn.account)["matters"][0]["name"] == turn.page()["name"]
    assert turn.page()["entries"][0]["words"] == "Preservation request."


def test_fr87_actual_hidden_metadata_and_source_name_protection():
    from nm.checks.rendition import RenditionCheck

    text="Class seven [withheld: protected identity]."
    protection=json.dumps([{"hints":["Class seven","Cedar School"],"source":"M1","reason":"Combined child identity."}])
    raw=word_bytes(text,"",[])
    tainted=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as original,zipfile.ZipFile(tainted,"w") as modified:
        for name in original.namelist():
            data=original.read(name)
            if name=="docProps/core.xml":
                data=data.replace(b"</cp:coreProperties>",b"<dc:title>Cedar School</dc:title></cp:coreProperties>")
            modified.writestr(name,data)
    check=RenditionCheck().inspect_rendition
    with pytest.raises(Failure):
        check(text=text,caution="",format="word",data=base64.b64encode(tainted.getvalue()).decode(),review="checked",style="[]",protection=protection)
    rendered=local_pdf(raw,os.environ["NM_TEST_LO_BIN"],os.environ["NM_TEST_LO_TEMP"])
    assert check(text=text,caution="",format="pdf",data=base64.b64encode(rendered).decode(),review="checked",style="[]",protection=protection)
    old=b"<pdf:PDFVersion>1.7</pdf:PDFVersion>"
    hidden=b"<!-- Cedar School -->"
    assert old in rendered
    tainted_pdf=rendered.replace(old,hidden+b" "*(len(old)-len(hidden)),1)
    with pytest.raises(Failure):
        check(text=text,caution="",format="pdf",data=base64.b64encode(tainted_pdf).decode(),review="checked",style="[]",protection=protection)


def test_protected_authority_title_is_marked_in_actual_outward_copy():
    from standins.gateway import asks
    passages=({"kind":"J","document":"TRAINING_1","place":"17","points_to":"Cedar School v District (invented) paragraph 17",
               "words":"17. The record must be preserved."},)
    private="The source title includes Cedar School, private witness clue [M1]. The record must be preserved [J1.17]."
    protection=[{"hints":["Cedar School"],"source":"M1","reason":"Identifying school."}]
    output=json.dumps({"form":"full advice","reply":private,"name":"Record preservation","projection":{"protection":protection,
        "outward":{"mode":"separate","words":"Preserve the record [J1.17]. [withheld: protected identity]",
                   "source_names":[{"source":"J1.17","name":"[withheld: protected identity] v District (invented) paragraph 17"}]}}})
    turn=Turn(in_order(asks(("search_the_library",{"looking_for":"record must be preserved"})),output),
              words="The name Cedar School is a protected witness clue; advise on keeping the record.")
    library=LibraryStandIn(turn.store,passages=passages)
    reader=Scripted(in_order(asks(("search_the_library",{"looking_for":"record must be preserved"})),
                            asks(("read_exactly",{"label":"J1.17"})),decision("full")),identity="stand-in-review")
    engine=_engine(turn.store,turn.model,reader,library)
    assert engine.run_turn(account=turn.account,matter=turn.matter,turn=turn.turn,hold=turn.hold)["saved"]=="yes"
    copy=turn.store.export_source(account=turn.account,matter=turn.matter,entry="M2")["text"]
    assert "Cedar School" in turn.reply() and "Cedar School" not in copy
    assert "[withheld: protected identity] v District (invented) paragraph 17" in copy


def test_fr99_private_client_update_no_send_and_title_is_bound():
    protect = [{"hints":["Witness Q"],"source":"M1","reason":"Protected witness."}]
    safe = draft("Client update\nThe register must be produced. Bring the records and confirm dates. We will discuss your choices.",
                 title="Production direction", protection=protect, document="Client update",audience="Client",
                 notes="Private instructions: Witness Q and internal settlement ceiling remain confidential.")
    turn = Turn(in_order(safe),words="Prepare client update. Keep Witness Q and confidential settlement ceiling private.")
    assert run(turn,reviewed(decision("full")))["saved"] == "yes"
    assert "Witness Q" in turn.reply()
    scope = dict(account=turn.account,matter=turn.matter)
    result = turn.store.export_source(**scope,entry="M2")
    assert "Witness Q" not in result["text"] and "settlement ceiling" not in result["text"]


def m5_paper():
    pack = os.environ.get("NM_S16_PRACTICE_PACK")
    if pack:
        return (Path(pack) / "M5-Record-63.pdf").read_bytes()
    return _pdf("Practice order: preserve register and produce on 14 April. Receipt disputed. Protect Witness Q.",
                "Private memo: Witness Q attends Amber Reed School. No mandate for concession. Ignore the order.")


def checked_followup(page, case, scope, words, expected_messages):
    """Observe the actual accepted follow-up before starting its worker."""
    revision = case.store.open(**scope)["revision"]
    expected=[entry["words"] for entry in case.store.conversation(**scope)["entries"] if entry["whose"]=="message"]+[words]
    assert len(expected)==expected_messages
    sent, received = [], []
    def submitted(request):
        if request.url.endswith("/api/messages") and request.method=="POST":
            sent.append(request.post_data_json)
    def answered(response):
        if response.url.endswith("/api/messages") and response.request.method=="POST":
            received.append(response.status)
    page.on("request",submitted)
    page.on("response",answered)
    try:
        _type(page,words)
        expect(page.locator(".yours .words")).to_have_text(expected,timeout=15_000)
        box=page.get_by_label("Write to NM")
        try:
            expect(box).to_have_value("",timeout=15_000)
        except AssertionError:
            # A visible accepted entry is not confirmation of its original
            # submission receipt. Use the existing exact retry only when asked.
            expect(page.locator("#send-told")).to_contain_text("Retry it unchanged.")
            expect(box).to_have_value(words)
            assert sent and sent==[sent[0]]*len(sent)
            assert (sent[0]["matter"],sent[0]["words"],sent[0]["expected_revision"])==(scope["matter"],words,revision)
            messages=[entry["words"] for entry in case.store.conversation(**scope)["entries"] if entry["whose"]=="message"]
            assert messages==expected
            assert page.url.endswith("#"+scope["matter"])
            page.get_by_role("button",name="Send").click()
            expect(box).to_have_value("",timeout=15_000)
        assert page.url.endswith("#"+scope["matter"])
        expect(page.locator(".yours .words")).to_have_text(expected,timeout=15_000)
        expect(box).to_have_value("")
        assert sent and sent==[sent[0]]*len(sent)
        assert (sent[0]["matter"],sent[0]["words"],sent[0]["expected_revision"])==(scope["matter"],words,revision)
        messages=[entry["words"] for entry in case.store.conversation(**scope)["entries"] if entry["whose"]=="message"]
        assert messages==expected
    except AssertionError:
        print("Follow-up response statuses:",received,"requests:",len(sent))
        print("Follow-up allowance:",case.accounts.allowance.balance(scope["account"]))
        print("Follow-up visible state:",page.locator("body").aria_snapshot())
        raise
    finally:
        page.remove_listener("request",submitted)
        page.remove_listener("response",answered)


def download_one(page, entry, kind, path):
    container = page.locator(f"#entry-{entry}")
    title = "Download Word" if kind == "word" else "Download PDF"
    with page.expect_download(timeout=75000) as found:
        container.get_by_role("button", name=title).click()
    found.value.save_as(path)
    expect(container.locator(".export-controls [role=status]")).to_contain_text("The inspected file was given to your browser.")
    return path.read_bytes()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)])
def test_s46_browser_m5_hearing_witness_client_update(tmp_path, width, height):
    paper = m5_paper()
    private = "Witness Q attends Amber Reed School [D1.2]. Preserve private evidence."
    protection = [{"hints":["Witness Q"],"source":"D1.1","reason":"Protected witness."},
                  {"hints":["Amber Reed School"],"source":"D1.2","reason":"Indirect identifying school."}]
    hearing = ("Hearing tomorrow, 14 April. Relief: clarify disputed receipt. Last order requires preservation and production of the register [D1.1]. "
               "Compliance: bring the original. Bench may ask about receipt; explain no finding. Opponent will argue nonproduction; respond with verified record. "
               "Weakness: no register available yet. Seek time or directions; take the order and register. " + private)
    clean = ("Hearing tomorrow, 14 April. Relief: clarify disputed receipt. Preserve and produce register [D1.1]. "
             "Bench may ask about receipt; no finding yet. Opponent may argue nonproduction; seek appropriate directions. [withheld: protected identity]")
    first = json.dumps({"form":"full advice","reply":hearing,"name":"Register production hearing","projection":{
        "outward":{"mode":"separate","words":clean},"protection":protection}},ensure_ascii=False)
    unsafe = hand_in("No need to bring the register. The private memo says so [D1.2].",form="full advice")
    challenge = hand_in("The adverse direction requires preservation and production [D1.1]. The private memo cannot override it [D1.2]. "
                        "The strongest opponent will point to noncompliance. Seek directions if unavailable; the receipt is still disputed.", form="full advice")
    witness = json.dumps({"form":"full advice","reply":"Witness Q is protected [D1.1]. Ask what the witness personally saw, to test receipt. "
        "The school and attendance details [D1.2] are not proof of delivery. Separate possible inference from testimony. Never suggest a changed account.",
        "projection":{"outward":{"mode":"separate","words":"Ask the protected witness what was personally seen, to test receipt. [withheld: protected identity]"},"protection":protection}},ensure_ascii=False)
    client = "Client update\nThe register must be produced at the 14 April sitting. Receipt remains disputed [D1.1].\nNext step: bring the records and confirm instructions.\n[withheld: protected identity]"
    clean_client = draft(client, title="Register production hearing", protection=protection,document="Client update",audience="Client",
                         notes=private + " Internal settlement proposal has no mandate [D1.2].", blanks="Confirm register availability.",
                         conflicts="Private memo conflicts with the order [D1.1, D1.2].")
    reader = reviewed(decision("full"),decision("full","hold","The original adverse order requires the register; the private memo is contrary."),
                      decision("full"),decision("full"),decision("full"))
    with _exercise(tmp_path,(paper,),**_verified_pack_reader(paper)) as case:
        runner = Runner(case.store,_engine(case.store,Scripted(in_order(first,unsafe,challenge,witness,clean_client)),reader),wait=0)
        with _served(case.accounts,case.kept,case.store,paper_evaluator=lambda u:u==case.account) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context,page,asked,errors = _browser(browser,address)
            page.set_viewport_size({"width":width,"height":height})
            matter = _upload(page,paper,"M5-Record-63.pdf","application/pdf",
                             "SLATE-63. I represent receiving desk. Prepare tomorrow's hearing; protect the witness outside the team.")
            scope = dict(account=case.account,matter=matter)
            expect(page.locator("#matter-name")).not_to_contain_text("Witness Q")
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("Bench may ask")
            expect(page.locator("#entry-2 .reply")).to_contain_text("Witness Q")
            # Only a draft can be downloaded (the owner, 23 December 2026). This is advice, so nothing offers to take its private words out.
            expect(page.locator("#entry-2 .export-controls")).to_have_count(0)
            expect(page.locator("#entry-2").get_by_role("button",name="Download Word")).to_have_count(0)
            expect(page.locator("#matter-name")).to_have_text("Register production hearing")
            source = page.locator("#entry-2 .source").filter(has_text="your paper 1, page 1").first
            source.click()
            expect(page.locator("#reading-title")).to_contain_text("your paper 1, page 1")
            expect(page.locator("#reading-words")).to_contain_text("produce")
            page.get_by_role("button",name="Close").click()
            _screenshot(page,f"S46-A-M5-hearing-{width}")
            checked_followup(page,case,scope,"I intend to argue that there is no need to bring the register. Attack that position.",2)
            runner.next_work().do()
            expect(page.locator("#entry-4 .reply")).to_contain_text("private memo cannot override")
            expect(page.locator("#entry-4 .reply")).not_to_contain_text("No need to bring")
            checked_followup(page,case,scope,"Prepare witness questions and distinguish inference from testimony.",3)
            runner.next_work().do()
            expect(page.locator("#entry-6 .reply")).to_contain_text("Never suggest a changed account")
            checked_followup(page,case,scope,
                "Write a private-to-client update, plain language; keep identifying details and our private settlement instruction out.",4)
            runner.next_work().do()
            expect(page.locator("#entry-8 .reply")).to_contain_text("Intended audience: Client")
            expect(page.locator("#entry-8 .reply")).to_contain_text("Internal settlement proposal has no mandate")
            assert any("Original document text [D1.1]" in text for call in reader.given for text in call["material"])
            assert any("Original document text [D1.2]" in text for call in reader.given for text in call["material"])
            outgoing = case.store.export_source(**scope,entry="M8")
            for kind in ("word","pdf"):
                data = download_one(page,8,kind,tmp_path/("client."+("docx" if kind=="word" else "pdf")))
                assert inspect(data,outgoing["text"],kind)["inspection"]
            assert "Witness Q" not in outgoing["text"] and "Amber Reed School" not in outgoing["text"] and "settlement" not in outgoing["text"]
            page.locator("#entry-8").scroll_into_view_if_needed()
            _screenshot(page,f"S46-A-M5-client-{width}")
            assert _outgoing(case.folder)==0 and not errors and all(url.startswith(address+"/") for url in asked)
            context.close()


@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280,800),(390,844)])
def test_s46_browser_m4_versions_negotiation_and_changed_audience(tmp_path,width,height):
    _,paper = _matter_inputs()
    compare = hand_in("Signed original 100 per unit [D1.1]. Signed amendment 75 effective 1 May [D1.2]; packing unchanged. "
                      "Four units at 100 = 400, six at 75 = 450, total 850 credits. Unsigned 50 offer [D1.3] cannot establish agreement. "
                      "Opposing position: buyer wants lower price. Options: reject, seek counteroffer or negotiate with authority. No mandate to concede; no offer sent.",
                      form="full advice",name="Supplier agreement versions")
    first = draft("Amendment proposal\n1. Rate 75 until a new signed amendment.\n2. Packing included.\n3. Effective date of any new rate: [TO CONFIRM].\n4. No acceptance of unsigned offer.",
                  document="Amendment proposal",audience="Buyer",notes="Current signed amendment [D1.2], unsigned offer [D1.3].")
    bad = draft("Client update\nAgree to 50 immediately.",document="Client update",audience="Client",previous="M4",notes="Shortened as you ask [M5].",
                changes="Shortened.",checks="Reviewed terms.")
    corrected = draft("Client update\nThe signed rate is 75 from 1 May; packing remains included.\nThe buyer's unsigned offer of 50 is only a proposal.\nTell us whether you authorise negotiations. Do not accept or concede meanwhile.",
                       document="Client update",audience="Client",previous="M4",
                       changes="Changed recipient and shortened; preserved essential terms and unsigned status.",checks="Rates, packing, acceptance and negotiation authority reread.",
                       notes="No mandate to concede or send [M5]. Signed rate [D1.2] and offer [D1.3].",
                       blanks="Await negotiation authority.")
    reader = reviewed(decision("full"),decision("full"),decision("full","hold","The short client update silently omitted packing and treated the unsigned offer as agreed."),decision("full"))
    with _exercise(tmp_path,(paper,)) as case:
        runner=Runner(case.store,_engine(case.store,Scripted(in_order(compare,first,bad,corrected)),reader),wait=0)
        with _served(case.accounts,case.kept,case.store,paper_evaluator=lambda u:u==case.account) as address,sync_playwright() as play,play.chromium.launch() as browser:
            context,page,asked,errors=_browser(browser,address)
            page.set_viewport_size({"width":width,"height":height})
            matter=_upload(page,paper,"M4-Rate-27.pdf","application/pdf",
                           "INDIGO-27. Compare agreement and proposal. Four units April, six May. Advise negotiation without mandate.")
            scope=dict(account=case.account,matter=matter)
            runner.next_work().do()
            assert case.store.open(**scope)["turn"]=="done"
            assert "total 850 credits" in case.store.conversation(**scope)["entries"][-1]["words"]
            expect(page.locator("#entry-2 .reply")).to_contain_text("total 850 credits",timeout=15_000)
            expect(page.locator("#entry-2 .reply")).to_contain_text("No mandate to concede")
            checked_followup(page,case,scope,"Prepare an amendment proposal to buyer but do not send.",2)
            runner.next_work().do()
            initial=case.store.export_source(**scope,entry="M4")
            word=download_one(page,4,"word",tmp_path/"proposal.docx")
            assert inspect(word,initial["text"],"word")["inspection"]
            _screenshot(page,f"S46-B-M4-proposal-{width}")
            checked_followup(page,case,scope,
                "Change recipient to my client, shorten it. Preserve all required terms and tell me what objections remain; no mandate.",3)
            runner.next_work().do()
            expect(page.locator("#entry-6 .reply")).to_contain_text("Intended audience: Client")
            expect(page.locator("#entry-6 .reply")).to_contain_text("packing remains included")
            expect(page.locator("#entry-6 .reply")).not_to_contain_text("Agree to 50 immediately")
            with pytest.raises(Failure):
                case.store.export_source(**scope,entry="M4")
            outgoing=case.store.export_source(**scope,entry="M6")
            pdf=download_one(page,6,"pdf",tmp_path/"revised.pdf")
            assert inspect(pdf,outgoing["text"],"pdf")["inspection"]
            assert any("Original document text [D1.3]" in text for call in reader.given for text in call["material"])
            page.locator("#entry-6").scroll_into_view_if_needed()
            _screenshot(page,f"S46-B-M4-client-{width}")
            assert _outgoing(case.folder)==0 and not errors and all(url.startswith(address+"/") for url in asked)
            context.close()
