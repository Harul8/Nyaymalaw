"""S23 return: cleared plain Word templates, never active donor conversion."""
import base64
import hashlib
import io
import zipfile

import pytest
from docx import Document
from docx.shared import Pt
from playwright.sync_api import expect, sync_playwright

from nm.shared import identifiers
from nm.shared.failures import Failure
from tests.test_s2_invariants import _served, _screenshot
from tests.test_s3_invariants import _browser
from tests.test_s23_folder import assessment, PRIVATE
from tests.test_s35_intake import _exercise


def word(hidden=False,tiny=False):
    document=Document()
    if tiny:
        document.styles['Normal'].font.size=Pt(1)
    document.add_heading("Relief",1)
    document.add_paragraph("Use formal, concise language and the headings Relief then Facts. Number paragraphs.")
    paragraph=document.add_paragraph(PRIVATE)
    if hidden:
        paragraph.runs[0].font.hidden=True
    output=io.BytesIO()
    document.save(output)
    return output.getvalue()


def linked(data):
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as before,zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as after:
        for name in before.namelist():
            raw=before.read(name)
            if name=="word/_rels/document.xml.rels":
                raw=raw.replace(b"</Relationships>",b'<Relationship Id="rId999" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://example.invalid" TargetMode="External"/></Relationships>')
            after.writestr(name,raw)
    return out.getvalue()


def file(data):
    return {"name":"Invented-template.docx","data":base64.b64encode(data).decode("ascii"),
            "digest":hashlib.sha256(data).hexdigest()}


def save(case,data):
    return case.store.folder_save(account=case.account,file=file(data),name="Plain Word template",purpose="Notices",
                                  expected=0,request=identifiers.new("request"))


def test_word_folder_clearance_hidden_active_and_ordinary_paper_scope(tmp_path):
    clean=word()
    unsafe_link=linked(clean)
    invisible=word(hidden=True)
    tiny=word(tiny=True)
    seen=[]
    with _exercise(tmp_path,(clean,unsafe_link,invisible,tiny),folder_assessor=assessment(seen)) as case:
        # The ordinary P9 intake route stays qualified for its previous file types.
        with pytest.raises(Failure,match="paper.kind_not_read"):
            case.reader.check(clean,file(clean)["digest"])
        saved=save(case,clean)
        original=case.store.folder_read(account=case.account,item=saved["item"],expected=1)
        assert PRIVATE in original["source"] and original["file_name"]=="Invented-template.docx"
        listed=case.store.folder_list(account=case.account)
        assert PRIVATE not in repr(listed)
        assert len(seen)==2 and all(PRIVATE in one[1] for one in seen)
        for unsafe in (unsafe_link,invisible,tiny):
            with pytest.raises(Failure,match="paper.unreadable_now"):
                save(case,unsafe)
        assert len(seen)==2 and len(case.store.folder_list(account=case.account)["items"])==1
        case.outcome="infected"
        with pytest.raises(Failure,match="upload.malware"):
            save(case,clean)
        assert len(seen)==2


@pytest.mark.browser
@pytest.mark.parametrize("width,height",[(1280,800),(390,844)],ids=["desktop","phone"])
def test_word_folder_browser_cleared_original_not_working_projection(tmp_path,width,height):
    clean=word()
    with _exercise(tmp_path,(clean,),folder_assessor=assessment([])) as case:
        with _served(case.accounts,case.kept,case.store,paper_evaluator=lambda account: account==case.account) as address,sync_playwright() as play,play.chromium.launch() as browser:
            context,page,asked,errors=_browser(browser,address)
            page.set_viewport_size({"width":width,"height":height})
            page.get_by_role("button", name="Settings").click()
            page.get_by_role("button", name="Personal folder").click()
            page.get_by_label("Template or instruction name").fill("Plain Word template")
            page.get_by_label("Use for").select_option("Notices")
            page.get_by_label("Or select a cleared PDF template or simple Word document").set_input_files(
                {"name":"Invented-template.docx","mimeType":"application/vnd.openxmlformats-officedocument.wordprocessingml.document","buffer":clean})
            page.get_by_role("button",name="Assess and save").click()
            expect(page.locator("#folder-told")).to_contain_text("Saved.")
            expect(page.locator("#folder-items")).to_contain_text("Plain Word template")
            expect(page.locator("#folder-items")).not_to_contain_text(PRIVATE)
            page.get_by_role("button",name="Edit Plain Word template").click()
            expect(page.locator("#folder-original")).to_contain_text("Invented-template.docx")
            assert PRIVATE in page.get_by_label("Template text or standing instructions").input_value()
            _screenshot(page,f"S23-Word-return-{width}")
            context.close()
            assert not errors and all(url.startswith(address+"/") for url in asked)
