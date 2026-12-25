"""S22 actual local file read-back and real browser delivery of assigned invented matters."""
import base64
import hashlib
import io
import json
import os
import re
import struct
import zlib
from contextlib import closing
from pathlib import Path
import zipfile

import pytest
from docx import Document
from playwright.sync_api import expect, sync_playwright

from nm.checks.rendition import RenditionCheck, _pdf, _CREATION_DATE
from nm.export.render import Export, word_bytes, local_pdf
from nm.front_door.registration import CAUTION
from nm.shared.failures import Failure
from nm.shared.rendering import visible_text
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted, in_order, hand_in
from tests.engine.test_lead import Turn
from tests.test_s11_review import decision, _engine
from tests.test_s21_drafts import proposed, reviewed, run
from tests.test_s2_invariants import _screenshot, _served
from tests.test_s3_invariants import _browser, _type
from tests.test_s35_intake import _exercise, NOTICE

M5 = "SLATE-63. I advise the junior. Prepare a client update after the adverse production direction. Protect the witness."
M6 = "REED-26. I advise the clerk. Preserve the original language and present the two dates without guessing."
OUTWARD = "Client update\nDelivery was not confirmed. Production is not excused.\n[PROTECTED WITNESS OMITTED]\nNext step: verify the production date."
TRANSLATED = "Attendance update\nمیں پانچ جون کو گیا تھا۔\nNM translation: I went on the fifth of June.\nمجھ کو سات جون کو پھر بلایا گیا ہے۔\nNM translation: I have been called back on the seventh of June.\nDo not treat either date as a confirmed arrest."


def inspect(data, text, format, caution=""):
    return RenditionCheck().inspect_rendition(text=text,caution=caution,format=format,data=base64.b64encode(data).decode("ascii"),review="checked synthetic reference",style="[]")


def _inspect_generated_pdf(data,text,caution=""):
    """Expose only the failed structural criterion for an invented positive case."""
    try:
        return inspect(data,text,"pdf",caution)
    except Failure as original:
        try:
            _pdf(data,(caution+"\n" if caution else "")+visible_text(text))
        except ValueError as error:
            if str(error)=="unexpected PDF metadata":
                import pypdfium2 as pdfium
                with closing(pdfium.PdfDocument(data)) as document:
                    metadata=document.get_metadata_dict()
                    date=metadata.get("CreationDate") or ""
                    date=date if re.fullmatch(r"[D0-9:+Z'\-]{1,32}",date) else "unrecognized format"
                    print("PDF metadata diagnosis:",{
                        "creator_matches":metadata.get("Creator")=="Writer",
                        "producer_matches":metadata.get("Producer")=="LibreOffice 26.8.3.1 (X86_64)",
                        "private_description_present":any(metadata.get(field) for field in ("Title","Author","Subject","Keywords")),
                        "creation_date":date,
                        "modification_date_present":bool(metadata.get("ModDate")),
                        "attachment_count":document.count_attachments(),
                    })
            import nm.checks.rendition as rendition
            said=[]
            real=rendition._said
            rendition._said=lambda one,words: said.append((ascii(one),ascii(words))) or real(one,words)
            try:
                _pdf(data,(caution+"\n" if caution else "")+visible_text(text))
            except ValueError:
                print("DIAGNOSIS", said[-1])
            pytest.fail(f"Generated PDF inspection refused: {error}")
        raise original


def test_s22_creation_date_accepts_only_pinned_renderer_timestamp_shapes():
    # Exact hosted UTC observations, ordinary UTC and the local IST shape.
    for value in ("D:20261219214302Z'","D:20261219214310Z'","D:20261219214310Z","D:20261219205819+05'30'"):
        assert _CREATION_DATE.fullmatch(value)
    for value in ("D:20261219214302z'","D:20261219214302Z''","D:20261219214302Z'Hidden",
                  "D:2026121921430Z'","D:20261219214302","D:20261219214302+05'30"):
        assert not _CREATION_DATE.fullmatch(value)


def test_s22_actual_word_pdf_and_wrong_bytes():
    text = OUTWARD
    word = word_bytes(text,CAUTION,[])
    assert inspect(word,text,"word",CAUTION)["inspection"]
    converter = os.environ["NM_TEST_LO_BIN"]
    pdf = local_pdf(word,converter,os.environ.get('NM_TEST_LO_TEMP'))
    assert _inspect_generated_pdf(pdf,text,CAUTION)["inspection"]
    document = Document(io.BytesIO(word))
    document.add_paragraph("Editable amendment")
    changed=io.BytesIO()
    document.save(changed)
    assert "Editable amendment" in Document(io.BytesIO(changed.getvalue())).paragraphs[-1].text
    with pytest.raises(Failure):
        inspect(word,text.replace("not confirmed","confirmed"),"word",CAUTION)
    with pytest.raises(Failure):
        inspect(pdf,text.replace("not confirmed","confirmed"),"pdf",CAUTION)
    hidden=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(word)) as source,zipfile.ZipFile(hidden,"w") as out:
        for name in source.namelist():
            out.writestr(name,source.read(name))
        out.writestr("customXml/client.xml","Copper Vale private witness clue")
    with pytest.raises(Failure):
        inspect(hidden.getvalue(),text,"word",CAUTION)
    table=Document(io.BytesIO(word))
    from docx.shared import RGBColor
    table.add_paragraph("Hidden sample").runs[0].font.color.rgb=RGBColor(255,255,255)
    tainted=io.BytesIO()
    table.save(tainted)
    with pytest.raises(Failure):
        inspect(tainted.getvalue(),text+"\nHidden sample","word",CAUTION)
    with pytest.raises(Failure):
        inspect(NOTICE,"First notice, sent on 2 April.\nDelivered at the desk on 5 April.","pdf")
    with pytest.raises(Failure,match="export.pdf_failed"):
        local_pdf(word, None)


def test_s22_three_required_scripts_actual_word_pdf():
    from tests.test_s15_translation import HINDI,TELUGU,URDU
    text="\n".join([HINDI,"NM translation: I went on 5 June.",TELUGU,
        "NM translation: The return visit is in June. The precise day is unresolved.",URDU,
        "NM translation: I went on 5 June. Speaker not established."])
    word=word_bytes(text,"",[])
    assert inspect(word,text,"word")["inspection"]
    pdf=local_pdf(word,os.environ["NM_TEST_LO_BIN"],os.environ["NM_TEST_LO_TEMP"])
    assert _inspect_generated_pdf(pdf,text)["inspection"]
    with pytest.raises(Failure):
        inspect(pdf,text.replace("\u200c",""),"pdf")
    with pytest.raises(Failure):
        inspect(pdf,text.replace("\u0c2e\u0c33","\u0c2e \u0c33"),"pdf")
    _render_evidence(pdf,"S22-three-scripts")


def test_s22_h47_requires_checked_exact_projection():
    turn=Turn(in_order(proposed(OUTWARD,document="Client letter",audience="Client",notes="Private review: Witness Q Copper Vale.")),words=M5)
    assert run(turn, reviewed(decision("full")))["entry"]=="M2"
    result=Export(turn.store).render(account=turn.account,matter=turn.matter,entry="M2",format="word",caution="")
    assert hashlib.sha256(base64.b64decode(result["data"])).hexdigest()==result["digest"]
    with pytest.raises(Failure):
        turn.store.seal_rendition(account=turn.account,matter=turn.matter,entry="M2",projection=result["projection"],format="word",
            caution="",digest=result["digest"],inspection="0"*64,renderer="invented",data=result["data"])


def test_s22_current_checked_draft_changes_during_render(monkeypatch):
    from nm.export import render
    turn=Turn(in_order(proposed(OUTWARD,document="Client letter",audience="Client")),words=M5)
    assert run(turn, reviewed(decision("full")))["entry"]=="M2"
    original=render.word_bytes
    def changed(*args):
        data=original(*args)
        turn.write("New controlling fact: do not send the earlier letter.")
        return data
    monkeypatch.setattr(render,"word_bytes",changed)
    with pytest.raises(Failure):
        Export(turn.store).render(account=turn.account,matter=turn.matter,entry="M2",format="word",caution="")
    assert turn.page()["entries"][-1]["words"]=="New controlling fact: do not send the earlier letter."


def test_s22_folder_revision_removed_during_render(tmp_path,monkeypatch):
    from nm.engine.folder import FolderAssessor
    from nm.export import render
    from standins.library import LibraryStandIn
    from nm.shared import identifiers
    from tests.test_s23_folder import SEARCH, OPEN, LAW, PRIVATE, style_from
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    style={"font":"Serif","size":14,"alignment":"Justified"}
    assessor=FolderAssessor(lambda **given: {"model":"folder-lead","style":style},
                          lambda **given: {"model":"folder-reviewer","approved":True},policy="s22-local")
    with _exercise(tmp_path,folder_assessor=assessor) as case:
        folder=case.store.folder_save(account=case.account,source="Use serif, fourteen points and justified text.\n"+PRIVATE,
                                     name="Reviewed presentation",purpose="Notices",expected=0,request=identifiers.new("request"))
        sent=case.store.send(account=case.account,matter="new",words="Draft notice using the approved style.",expected_revision=0,
                            request=identifiers.new("request"))
        scope=dict(account=case.account,matter=sent["matter"])
        def lead(call):
            assert PRIVATE not in "\n".join(call["material"])
            if not call["rounds"]:
                return SEARCH
            item=style_from(call)
            if item is None:
                return proposed(OUTWARD, previous="M2", changes="Use current presentation after withdrawal.",
                                checks="Rechecked all instrument words and current allowed presentation.")
            draft=json.loads(proposed(OUTWARD))
            draft["projection"]["folder_uses"]=[{"item":item["item"],"revision":item["revision"],"applied":style,
                                                  "reason":"Matches approved notice form."}]
            return json.dumps(draft)
        def reader(call):
            assert PRIVATE not in "\n".join(call["material"])
            if not call["rounds"]:
                return SEARCH
            return OPEN if len(call["rounds"])==1 else decision("full")
        runner=Runner(case.store,_engine(case.store,Scripted(lead),Scripted(reader,identity="stand-in-review"),
                                        LibraryStandIn(case.store,passages=LAW)),wait=0)
        runner.next_work().do()
        exact=case.store.export_source(**scope,entry="M2")
        assert exact["styles"][0]["style"]==style
        first=Export(case.store).render(**scope,entry="M2",format="word",caution="")
        document=Document(io.BytesIO(base64.b64decode(first["data"])))
        assert document.styles["Normal"].font.name=="Times New Roman"
        assert document.styles["Normal"].font.size.pt==14
        assert document.styles["Normal"].paragraph_format.alignment==WD_ALIGN_PARAGRAPH.JUSTIFY
        assert "\n".join(p.text for p in document.paragraphs)==OUTWARD
        original=render.word_bytes
        def changed(*args):
            data=original(*args)
            case.store.folder_remove(account=case.account,item=folder["item"],expected=1,request=identifiers.new("request"))
            return data
        monkeypatch.setattr(render,"word_bytes",changed)
        with pytest.raises(Failure):
            Export(case.store).render(**scope,entry="M2",format="word",caution="")
        with case.kept._database.reading() as db:
            assert db.execute("SELECT count(*) FROM rendition").fetchone()[0]==1
        assert case.store.open(**scope)["entries"][-1]["whose"]=="reply"
        monkeypatch.setattr(render,"word_bytes",original)
        with pytest.raises(Failure):
            Export(case.store).render(**scope,entry="M2",format="word",caution="")
        case.store.send(**scope,words="Regenerate using the current allowed presentation.",expected_revision=1,
                        request=identifiers.new("request"))
        runner.next_work().do()
        assert "styles" not in case.store.export_source(**scope,entry="M4")
        revised=Export(case.store).render(**scope,entry="M4",format="word",caution="")
        assert revised["projection"]!=first["projection"] and revised["digest"]!=first["digest"]
        raw=base64.b64decode(revised["data"])
        document=Document(io.BytesIO(raw))
        assert "\n".join(p.text for p in document.paragraphs)==OUTWARD
        default=Document().styles["Normal"]
        current=document.styles["Normal"]
        assert current.font.name==default.font.name and current.font.size==default.font.size
        assert current.paragraph_format.alignment==default.paragraph_format.alignment
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for member in archive.namelist():
                if member.endswith(".xml"):
                    assert all(clue not in archive.read(member) for clue in
                               (b"ZIRCON SAMPLE CLIENT",b"8 April 2040",b"123456 credits",b"Invented Act section 900"))
        with case.kept._database.reading() as db:
            assert db.execute("SELECT count(*) FROM rendition").fetchone()[0]==2


def _download(page, title, path):
    deadline = 75000 if "PDF" in title else 20000
    with page.expect_download(timeout=deadline) as event:
        page.get_by_role("button",name=title,exact=True).click()
        status=page.locator(".export-controls [role=status]")
        expect(status).not_to_have_text("Preparing and checking the file…",timeout=deadline)
        assert status.inner_text()=="The inspected file was given to your browser."
    file=event.value
    file.save_as(path)
    return path.read_bytes()


def _render_evidence(data, label):
    import pypdfium2 as pdf
    folder=os.environ.get("NM_BROWSER_EVIDENCE_DIR")
    if not folder:
        return
    folder=Path(folder).resolve(strict=True)
    assert folder.is_relative_to(Path.cwd().resolve())
    def chunk(kind, payload):
        return struct.pack(">I",len(payload))+kind+payload+struct.pack(">I",zlib.crc32(kind+payload))
    with closing(pdf.PdfDocument(data)) as document:
        for index in range(len(document)):
            with closing(document[index]) as page, closing(page.render(scale=1.5,force_bitmap_format=pdf.raw.FPDFBitmap_Gray)) as bitmap:
                pixels=bytes(bitmap.buffer)
                rows=b"".join(b"\0"+pixels[row*bitmap.stride:row*bitmap.stride+bitmap.width] for row in range(bitmap.height))
                header=struct.pack(">IIBBBBB",bitmap.width,bitmap.height,8,0,0,0,0)
                path=folder/f"{label}-page-{index+1}.png"
                path.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+chunk(b"IDAT",zlib.compress(rows))+chunk(b"IEND",b""))


def _declare(page, advocate):
    page.get_by_role("button", name="Settings").click()
    page.get_by_role("button",name="Profile").click()
    expect(page.get_by_role("heading",name="Your profile")).to_be_visible()
    label="I am enrolled as an advocate" if advocate else "I am not an advocate and hold no legal qualification"
    page.get_by_label(label).check()
    page.get_by_role("button",name="Save details").click()
    expect(page.locator("#account-status")).to_contain_text("Saved")
    page.get_by_role("button",name="Back to your work").click()
    expect(page.locator("#entry-2 .reply")).to_be_visible(timeout=20000)


@pytest.mark.browser
def test_s22_declaration_change_while_rendering_refuses_old_document(tmp_path,monkeypatch):
    import threading
    from nm.export import render
    with _exercise(tmp_path) as case:
        runner=Runner(case.store,_engine(case.store,Scripted(in_order(proposed(OUTWARD,document="Client update",audience="Client"))),
                                         reviewed(decision("full"))),wait=0)
        with _served(case.accounts,case.kept,case.store) as address,sync_playwright() as play,play.chromium.launch() as browser:
            context,page,asked,errors=_browser(browser,address)
            _type(page,M5)
            expect(page.locator(".yours .words")).to_have_text([M5],timeout=20000)
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("Client update",timeout=20000)
            original=render.word_bytes
            started,release=threading.Event(),threading.Event()
            attempts=[]
            downloads=[]
            def observed(request):
                if request.url.endswith("/export"):
                    attempts.append((request.url,request.post_data_json,request.headers))
            page.on("request",observed)
            page.on("download",lambda result: downloads.append(result))
            def blocked(*args):
                started.set()
                if not release.wait(25):
                    raise Failure("export.failed")
                return original(*args)
            monkeypatch.setattr(render,"word_bytes",blocked)
            page.get_by_role("button",name="Download Word",exact=True).click()
            assert started.wait(15)
            try:
                # The old response is still inside P4, without a prepared
                # H65 exposure. A real profile change retires old authority.
                _declare(page,False)
                # What NM is stands once under the box, not in the replies (the owner, 23 December 2026); the file still carries it.
                expect(page.locator(".nms .reply").first).to_be_visible()
                expect(page.locator("#conversation")).not_to_contain_text(CAUTION)
            finally:
                release.set()
            monkeypatch.setattr(render,"word_bytes",original)
            assert attempts
            url,body,headers=attempts[0]
            with case.kept._database.reading() as db:
                before=db.execute("SELECT count(*) FROM rendition").fetchone()[0]
            old=context.request.post(url,data=body,headers={k:v for k,v in headers.items() if k in ("origin","content-type","x-nm-page","x-nm-document")})
            assert old.status in (401,403,404,409,423,503) and "data" not in old.json()
            assert not downloads
            fresh=_download(page,"Download Word",tmp_path/"current.docx")
            assert inspect(fresh,OUTWARD,"word",CAUTION)["inspection"]
            assert len(downloads)==1
            with case.kept._database.reading() as db:
                assert db.execute("SELECT count(*) FROM rendition").fetchone()[0] in (before+1,before+2)
                files=[(json.loads(case.kept._key.unlock(row["rendition"],f"delivery/{row['id']}/rendition")),row["caution"])
                       for row in db.execute("SELECT id,rendition,caution FROM private_delivery")]
                assert [caution for value,caution in files if value.get("format")=="word"]==[CAUTION]
            _screenshot(page,"S22-M5-declaration-during-render")
            context.close()
            assert not errors


@pytest.mark.browser
def test_s22_failed_pdf_offers_eligible_word_even_when_terms_change(tmp_path,monkeypatch):
    from nm.export import render
    with _exercise(tmp_path) as case:
        runner=Runner(case.store,_engine(case.store,Scripted(in_order(proposed(OUTWARD,document="Client update",audience="Client"))),
                                        reviewed(decision("full"))),wait=0)
        with _served(case.accounts,case.kept,case.store) as address,sync_playwright() as play,play.chromium.launch() as browser:
            context,page,asked,errors=_browser(browser,address)
            _type(page,M5)
            expect(page.locator(".yours .words")).to_have_text([M5],timeout=20000)
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("Client update",timeout=20000)
            case.accounts.registration.publish("terms","Invented updated terms.","Invented revised practice text.")
            assert "terms" in case.accounts.registration.standing(case.account)["needs"]
            def failed(*args):
                raise Failure("export.pdf_failed")
            monkeypatch.setattr(render,"local_pdf",failed)
            downloads=[]
            page.on("download",lambda result: downloads.append(result))
            page.get_by_role("button",name="Download PDF",exact=True).click()
            expect(page.locator(".export-controls [role=status]")).to_have_text(
                "The PDF could not be checked. You can request Word separately if the work is still eligible.",timeout=20000)
            assert not downloads
            with case.kept._database.reading() as db:
                assert db.execute("SELECT count(*) FROM rendition").fetchone()[0]==0
            word=_download(page,"Download Word",tmp_path/"alternative.docx")
            assert inspect(word,OUTWARD,"word")["inspection"] and len(downloads)==1
            _screenshot(page,"S22-M5-failed-PDF-word-held-terms")
            context.close()
            assert not errors


@pytest.mark.browser
@pytest.mark.parametrize("width,height",[(1280,800),(390,844)],ids=["desktop","phone"])
@pytest.mark.parametrize("matter,prompt,text", [("M5",M5,OUTWARD),("M6",M6,TRANSLATED)],ids=["M5","M6"])
def test_s22_browser_downloads_actual_inspected_file(tmp_path,width,height,matter,prompt,text):
    with _exercise(tmp_path) as case:
        if matter=="M5":
            lead=Scripted(in_order(proposed(text,document="Client update",audience="Client",notes="Private check: Copper Vale, Witness Q.")))
        else:
            lead=Scripted(in_order(hand_in(text)))
        reader=reviewed(decision("full"))
        runner=Runner(case.store,_engine(case.store,lead,reader),wait=0)
        with _served(case.accounts,case.kept,case.store) as address, sync_playwright() as play, play.chromium.launch() as browser:
            context,page,asked,errors=_browser(browser,address)
            page.set_viewport_size({"width":width,"height":height})
            _type(page,prompt)
            expect(page.locator(".yours .words")).to_have_text([prompt],timeout=20000)
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text(text.split("\n")[0],timeout=20000)
            first=_download(page,"Download Word",tmp_path/"first.docx")
            assert inspect(first,text,"word")["inspection"]
            document=Document(io.BytesIO(first))
            assert "Copper Vale" not in "\n".join(p.text for p in document.paragraphs)
            document.add_paragraph("Edited by advocate")
            edited=tmp_path/"edited.docx"
            document.save(edited)
            assert Document(edited).paragraphs[-1].text=="Edited by advocate"
            _screenshot(page,f"S22-{matter}-{width}-first-word")
            if matter=="M5":
                _declare(page,False)
                # What NM is stands once under the box, not in the replies (the owner, 23 December 2026); the file still carries it.
                expect(page.locator(".nms .reply").first).to_be_visible()
                expect(page.locator("#conversation")).not_to_contain_text(CAUTION)
            # Lost acknowledgement after actual first response: no file may be
            # claimed by this browser, but the transfer remains possible.
            lost=[]
            def first_write(route):
                response=route.fetch(timeout=90000)
                assert response.ok, response.status
                lost.append(response.json()["rendition"])
                route.abort("failed")
            page.route("**/api/matters/*/export",first_write)
            page.get_by_role("button",name="Download Word",exact=True).click()
            expect(page.locator(".export-controls [role=status]")).not_to_have_text("Preparing and checking the file…",timeout=90000)
            assert lost
            page.unroute("**/api/matters/*/export",first_write)
            repeated=_download(page,"Download Word",tmp_path/"second.docx")
            assert inspect(repeated,text,"word",CAUTION if matter=="M5" else "")["inspection"]
            pdf=_download(page,"Download PDF",tmp_path/"actual.pdf")
            assert inspect(pdf,text,"pdf",CAUTION if matter=="M5" else "")["inspection"]
            if matter=="M6":
                with pytest.raises(Failure):
                    inspect(pdf,text.replace("\u0628\u0644\u0627\u06cc\u0627","\u0628\u0627\u0644\u06cc\u0627"),"pdf")
            _render_evidence(pdf,f"S22-{matter}-{width}-pdf")
            _screenshot(page,f"S22-{matter}-{width}-repeated")
            if matter=="M5":
                _declare(page,True)
                expect(page.locator(".nms .reply").first).to_be_visible()
                last=_download(page,"Download Word",tmp_path/"last.docx")
                assert inspect(last,text,"word")["inspection"]
            with case.kept._database.reading() as db:
                rendered=db.execute("SELECT id,digest,caution FROM rendition").fetchall()
                assert len(rendered)>=4
                assert any(row["digest"]==hashlib.sha256(pdf).hexdigest() for row in rendered)
                records=[(json.loads(case.kept._key.unlock(row["rendition"],f"delivery/{row['id']}/rendition")),row["state"])
                         for row in db.execute("SELECT id,rendition,state FROM private_delivery")]
                assert any(value.get("rendition")==lost[0] and state in ("consumed","possible") for value,state in records)
            context.close()
            assert not errors and all(url.startswith(address+"/") or url.startswith("blob:"+address) for url in asked)
