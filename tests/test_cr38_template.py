"""CR-38: a draft in the look of the advocate's own template, and nothing of another matter with it. Everybody and everything here is invented."""
import base64
import hashlib
import io
import json
import os
import re
import struct
import zipfile
import zlib

import pytest
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
from playwright.sync_api import expect, sync_playwright

from nm.checks import PAGE
from nm.checks.rendition import RenditionCheck
from nm.engine.folder import FolderAssessor
from nm.export.render import Export, word_bytes
from nm.export.template import NotUsable, look_of
from nm.matter_store.cards import H44, H47
from nm.paper_reader.folder_word import read_plain_word
from nm.shared import identifiers
from nm.shared.failures import Failure
from nm.turn_runner.runner import Runner
from standins.gateway import Scripted
from standins.library import LibraryStandIn
from tests.test_cr38_word_file import changed, pages, printed
from tests.test_s11_review import _engine, decision
from tests.test_s21_drafts import proposed
from tests.test_s23_folder import LAW, OPEN, SEARCH, style_from
from tests.test_s2_invariants import _screenshot, _served
from tests.test_s3_invariants import _browser, _type
from tests.test_s35_intake import _exercise

#: What last year's petition holds of somebody else. None of the three may be anywhere in a draft.
CLIENT, CASE_NO, FIGURE = "Zircon Sample Traders", "OS 77 of 2040", "Rs 9,87,654"
OLD = f"{CLIENT} {CASE_NO} {FIGURE}"
LETTERHEAD, ADDRESS = "CHAMBERS OF DEVIKA RAO", "4 Sample Street, Pune"
DRAFT = """# LEGAL NOTICE

To Rohan Verma, 3 Sample Lane, Pune.

1. You received *forty racks* on [date].
2. You have not paid **Rs 40,000**.

| Date | Event |
|---|---|
| 2 March 2026 | The order |

> "All forty racks received."

## PRAYER

Pay within 15 days."""
STYLE = {"font": "Serif", "size": 14, "alignment": "Justified"}


def picture(note=None):
    """A small red picture, which can have a note in its file as a camera or a program leaves one."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + b"\xa0\x20\x20" * 60 for _ in range(20))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 60, 20, 8, 2, 0, 0, 0)) + (chunk(b"tEXt", b"Title\0" + note.encode()) if note else b"")
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def saved(document):
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def template(*, hostile=False, note=None):
    """A letterhead on paper of an unusual size, over a notice that was sent for somebody else."""
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height, section.left_margin = Cm(20), Cm(30), Cm(5)
    document.styles["Normal"].font.name, document.styles["Normal"].font.size = "Georgia", Pt(13)
    own = document.styles.add_style(f"Notice of {CLIENT}", WD_STYLE_TYPE.PARAGRAPH)
    own.font.bold, own.font.underline, own.paragraph_format.alignment = True, True, WD_ALIGN_PARAGRAPH.RIGHT
    section.header.paragraphs[0].add_run().add_picture(io.BytesIO(picture(note)), width=Cm(3))
    section.header.add_paragraph(LETTERHEAD).runs[0].font.color.rgb = RGBColor(0x80, 0, 0)
    section.footer.paragraphs[0].text = ADDRESS
    title = document.add_paragraph("LEGAL NOTICE")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.runs[0].font.underline = True
    document.add_paragraph(f"To the debtor of {CLIENT}, about {CASE_NO}: pay {FIGURE} at once, for the reasons that are written below.")
    document.add_paragraph("PRAYER", style=own)
    if hostile:
        _leave_behind(document)
    return saved(document)


def _leave_behind(document):
    """The three things once more in each place where a Word file keeps what is not seen at a glance."""
    document.core_properties.author = document.core_properties.title = OLD
    body, header = document.paragraphs[1]._p, document.sections[0].header.paragraphs[1]._p
    for holder in (body, header):
        holder.append(parse_xml(f'<w:del {nsdecls("w")} w:id="90" w:author="{OLD}"><w:r><w:delText>{OLD}</w:delText></w:r></w:del>'))
        holder.append(parse_xml(f'<w:r {nsdecls("w")}><w:rPr><w:vanish/></w:rPr><w:t>{OLD}</w:t></w:r>'))
        holder.append(parse_xml(f'<w:r {nsdecls("w")}><w:rPr><w:color w:val="FFFFFF"/></w:rPr><w:t>{OLD}</w:t></w:r>'))
        holder.append(parse_xml(f'<w:bookmarkStart {nsdecls("w")} w:id="91" w:name="{OLD}"/>'))
        holder.append(parse_xml(f'<w:r {nsdecls("w")}><w:commentReference w:id="0"/></w:r>'))
    document.add_comment(document.paragraphs[0].runs, text=OLD, author=CLIENT)
    body.append(parse_xml(f'<w:r {nsdecls("w")}><w:pict><v:shape xmlns:v="urn:schemas-microsoft-com:vml" alt="{OLD}"><v:textbox><w:txbxContent><w:p><w:r>'
                          f'<w:t>{OLD}</w:t></w:r></w:p></w:txbxContent></v:textbox></v:shape></w:pict></w:r>'))
    drawn = next(document.sections[0].header._element.iter("{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}docPr"))
    drawn.set("descr", OLD)
    drawn.set("name", OLD)


def with_parts(data, **parts):
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as before, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as after:
        for name in before.namelist():
            if name not in parts:
                after.writestr(name, before.read(name))
        for name, raw in parts.items():
            after.writestr(name, raw)
    return out.getvalue()


def coded(data):
    return base64.b64encode(data).decode("ascii")


def in_look(data, text=DRAFT):
    return word_bytes(text, "", [], look_of(data))


def checked(made, given, text=DRAFT, kind="word", **more):
    return RenditionCheck().inspect_rendition(text=text, format=kind, data=coded(made), caution="", style="[]", review="invented", template=coded(given), **more)


def every_word_in(data):
    """All that is in the file, unpacked: each part and the name of each part."""
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        return b"".join(name.encode() + package.read(name) for name in package.namelist())


# ------------------------------------------------------------------------------------------------------------------- what is there ---

def test_a_draft_has_the_page_the_letterhead_the_logo_and_the_styles_of_the_template():
    given = template()
    made = in_look(given)
    found = json.loads(checked(made, given)["around"])
    assert found == {"header": "\n" + LETTERHEAD, "footer": f"{ADDRESS}\n{PAGE}"}
    document = Document(io.BytesIO(made))
    section = document.sections[0]
    assert (round(section.page_width.cm, 1), round(section.page_height.cm, 1), round(section.left_margin.cm, 1)) == (20, 30, 5)
    assert document.styles["Normal"].font.name == "Georgia" and document.styles["Normal"].font.size.pt == 13
    assert section.header.paragraphs[1].runs[0].font.color.rgb == RGBColor(0x80, 0, 0)
    assert picture() in {part.blob for part in section.header.part.related_parts.values()}


def test_a_paragraph_looks_as_the_one_with_the_same_words_does_and_a_heading_as_the_one_in_its_place():
    document = Document(io.BytesIO(in_look(template(), DRAFT.replace("PRAYER", "WHAT IS ASKED"))))
    said = {one.text: one for one in document.paragraphs}
    assert said["LEGAL NOTICE"].alignment == WD_ALIGN_PARAGRAPH.CENTER and said["LEGAL NOTICE"].runs[0].underline
    asked = said["WHAT IS ASKED"].style
    assert asked.name == "Template style 1" and asked.font.underline and asked.paragraph_format.alignment == WD_ALIGN_PARAGRAPH.RIGHT


def test_a_paragraph_outside_a_list_is_not_pushed_in_as_the_templates_numbered_ones_are():
    document = Document()
    items = document.styles["List Paragraph"].paragraph_format
    items.left_indent, items.space_after = Cm(1.27), Pt(12)
    document.styles["List Paragraph"].element.get_or_add_pPr().append(parse_xml(f'<w:contextualSpacing {nsdecls("w")}/>'))
    for number in range(3):
        one = document.add_paragraph(f"The buyer took racks for the {number + 2}nd time and has not paid for them to this day.", style="List Paragraph")
        one.alignment, one.runs[0].font.name = WD_ALIGN_PARAGRAPH.JUSTIFY, "Garamond"
        one._p.pPr.get_or_add_numPr().get_or_add_numId().val = 1
    given = saved(document)
    made = in_look(given, "To Rohan Verma.\n\nYou owe Rs 40,000.\n\n1. You received the racks.\n2. You have not paid.")
    checked(made, given, "To Rohan Verma.\n\nYou owe Rs 40,000.\n\n1. You received the racks.\n2. You have not paid.")
    first, second, item, _ = Document(io.BytesIO(made)).paragraphs
    for one in (first, second):
        assert (one.alignment, one.runs[0].font.name) == (WD_ALIGN_PARAGRAPH.JUSTIFY, "Garamond")
        assert one.paragraph_format.left_indent == 0 and one._p.pPr.find(qn("w:contextualSpacing")).get(qn("w:val")) == "0"
    assert item.paragraph_format.left_indent is None and item._p.pPr.numPr is not None


def test_a_heading_is_never_in_the_blue_of_a_style_that_the_template_does_not_use():
    plain = Document()
    plain.sections[0].header.paragraphs[0].text = LETTERHEAD
    plain.add_paragraph("These are ordinary words of an old letter and not a title of any kind.")
    for given in (saved(plain), template()):
        made = in_look(given)
        checked(made, given)
        first = Document(io.BytesIO(made)).paragraphs[0]
        assert first.text == "LEGAL NOTICE" and first.style.name == "Normal" and first.alignment == WD_ALIGN_PARAGRAPH.CENTER
        assert first._p.pPr.find(qn("w:outlineLvl")).get(qn("w:val")) == "0"


def test_the_words_the_blanks_the_numbers_and_the_scripts_are_as_without_a_template():
    given, text = template(), DRAFT + "\n\nमैं हाज़िर रहूँगा।\n\nمیں پانچ جون کو گیا تھا۔"
    made = in_look(given, text)
    checked(made, given, text)
    document = Document(io.BytesIO(made))
    said = {one.text: one for one in document.paragraphs}
    assert "[date]" in [run.text for run in said["You received forty racks on [date]."].runs if run.font.highlight_color]
    assert said["You have not paid Rs 40,000."]._p.pPr.numPr is not None
    assert said["मैं हाज़िर रहूँगा।"].runs[0].font.name == "Nirmala UI"
    assert said["میں پانچ جون کو گیا تھا۔"]._p.pPr.find(qn("w:bidi")) is not None and said["میں پانچ جون کو گیا تھا۔"].runs[0].font.rtl


def test_a_first_page_with_a_letterhead_of_its_own_keeps_it():
    document = Document(io.BytesIO(template()))
    section = document.sections[0]
    section.different_first_page_header_footer = True
    section.first_page_header.paragraphs[0].text = "DEVIKA RAO, ADVOCATE"
    given = saved(document)
    text = DRAFT + "\n\nA further reason is given here." * 40
    made = in_look(given, text)
    around = checked(made, given, text)["around"]
    assert json.loads(around)["first"]["header"] == "DEVIKA RAO, ADVOCATE"
    pdf = printed(made)
    checked(pdf, given, text, "pdf", around=around)
    shown = pages(pdf)
    assert "DEVIKA RAO, ADVOCATE" in shown[0] and LETTERHEAD not in shown[0] and all(LETTERHEAD in page for page in shown[1:]) and len(shown) > 1


def test_the_templates_own_page_number_is_not_given_twice():
    document = Document(io.BytesIO(template()))
    footer = document.sections[0].footer.paragraphs[0]
    footer.text = "Page "
    for step, words in (("begin", ""), (None, " PAGE "), ("separate", ""), ("shown", "7"), ("end", "")):
        run = footer.add_run(words if step == "shown" else "")
        if step in ("begin", "separate", "end"):
            run._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="{step}"/>'))
        elif step is None:
            run._r.append(parse_xml(f'<w:instrText {nsdecls("w")}>{words}</w:instrText>'))
    given = saved(document)
    assert json.loads(checked(in_look(given), given)["around"])["footer"] == f"Page {PAGE}"


def test_the_pdf_says_what_the_word_file_says_and_what_stands_around_it():
    given = template()
    made = in_look(given)
    around = checked(made, given)["around"]
    pdf = printed(made)
    checked(pdf, given, kind="pdf", around=around)
    assert LETTERHEAD in pages(pdf)[0] and ADDRESS in pages(pdf)[0]
    with pytest.raises(Failure):
        checked(pdf, given, kind="pdf", around=json.dumps({"footer": PAGE}))
    with pytest.raises(Failure):
        checked(pdf, given, DRAFT.replace("forty", "fifty"), "pdf", around=around)


# --------------------------------------------------------------------------------------------------------------- what is not there ---

def test_nothing_of_another_matter_comes_with_the_look():
    given = with_parts(template(hostile=True, note=OLD), **{"word/embeddings/oleObject1.bin": OLD.encode(), "customXml/item9.xml": f"<a>{OLD}</a>",
                                                            "docProps/custom.xml": f"<Properties><property name='{OLD}'/></Properties>"})
    for one in (CLIENT, CASE_NO, FIGURE):
        assert every_word_in(given).count(one.encode()) >= 10
    made = in_look(given)
    found = json.loads(checked(made, given)["around"])
    assert found["header"].strip() == LETTERHEAD
    everything = every_word_in(made)
    for clue in (CLIENT, CLIENT.split()[0], CASE_NO, FIGURE, "9,87,654"):
        assert clue.encode() not in everything
    assert b"External" not in everything and "\n".join(one.text for one in Document(io.BytesIO(made)).paragraphs if one.text).startswith("LEGAL NOTICE\nTo Rohan")


def test_a_file_saved_by_word_is_taken_with_the_lists_word_keeps_beside_its_words_and_none_of_them_is_read():
    # Word writes such a list of book references into many files, empty or not, and an office's own system writes others.
    sources = f'<b:Sources xmlns:b="http://schemas.openxmlformats.org/officeDocument/2006/bibliography" StyleName="APA"><b:Source>{OLD}</b:Source></b:Sources>'
    given = with_parts(template(), **{"customXml/item1.xml": sources.encode(), "docProps/thumbnail.jpeg": b"\xff\xd8" + OLD.encode()})
    read = read_plain_word(given)
    assert read.count(FIGURE) == 1 and "Source" not in read and read.startswith("LEGAL NOTICE\n")
    made = in_look(given)
    checked(made, given)
    assert OLD.encode() not in every_word_in(made)


def test_the_lead_is_given_a_template_only_as_its_reader_sees_it():
    document = Document()
    document.sections[0].header.paragraphs[0].text = LETTERHEAD
    sentence = document.add_paragraph("Pay the sum")._p
    for part in (f'<w:del {nsdecls("w")} w:id="1" w:author="A"><w:r><w:delText> of {OLD}</w:delText></w:r></w:del>',
                 f'<w:moveFrom {nsdecls("w")} w:id="2" w:author="A"><w:r><w:t> to {OLD}</w:t></w:r></w:moveFrom>',
                 f'<w:ins {nsdecls("w")} w:id="3" w:author="A"><w:r><w:t> by the</w:t></w:r></w:ins>',
                 f'<w:r {nsdecls("w")}><w:instrText> DOCPROPERTY {OLD} </w:instrText></w:r>',
                 f'<w:r {nsdecls("w")}><w:t> first.</w:t></w:r>'):
        sentence.append(parse_xml(part))
    assert read_plain_word(saved(document)) == "Pay the sum by the first."


def test_a_picture_that_is_kept_elsewhere_is_not_fetched_and_is_told():
    given = template()
    with zipfile.ZipFile(io.BytesIO(given)) as package:
        links = next(name for name in package.namelist() if re.fullmatch(r"word/_rels/header\d\.xml\.rels", name))
        target = re.search(rb'Target="media/[^"]*"', package.read(links))[0]
    given = changed(given, links, (target, b'Target="https://example.invalid/logo.png" TargetMode="External"'))
    look = look_of(given)
    made = word_bytes(DRAFT, "", [], look)
    checked(made, given)
    assert look.left_out and b"example.invalid" not in every_word_in(made)


@pytest.mark.parametrize("part,old,new", [
    ("word/header1.xml", LETTERHEAD.encode(), CLIENT.encode()),
    ("word/header1.xml", b"</w:t></w:r></w:p></w:hdr>", b"</w:t><w:instrText>x</w:instrText></w:r></w:p></w:hdr>"),
    ("word/header1.xml", b"</w:t></w:r></w:p></w:hdr>", b'</w:t><w:footnoteReference w:id="7"/></w:r></w:p></w:hdr>'),
    ("word/header1.xml", b"<w:rPr>", b"<w:rPr><w:vanish/>"),
    ("word/header1.xml", b'name="Picture 1"', b'name="Picture 1" descr="Zircon"'),
    ("word/header1.xml", b'name="Picture 1"', b'name="Zircon"'),
    ("word/header1.xml", b"</w:hdr>", b"<!-- Zircon --></w:hdr>"),
    ("word/_rels/header1.xml.rels", b'Target="media/', b'TargetMode="External" Target="media/'),
    ("word/media/image1.png", b"IEND\xaeB`\x82", b"IEND\xaeB`\x82Zircon"),
    ("word/styles.xml", b"Template style 1", b"Notice of Zircon"),
    ("word/styles.xml", b'<w:color w:val="000000"/>', b'<w:color w:val="FFFFFF"/>'),
    ("word/document.xml", b"<w:t>LEGAL NOTICE", b"<w:t>LEGAL NOTICE of Zircon"),
    ("word/document.xml", b"forty racks", b"fifty racks"),
    ("word/document.xml", b'<w:highlight w:val="yellow"/>', b""),
    ("word/document.xml", b"</w:body>", b'<w:altChunk r:id="rId1"/></w:body>'),
    ("word/numbering.xml", b'<w:start w:val="1"/>', b'<w:start w:val="4"/>'),
    ("docProps/core.xml", b"<dc:creator></dc:creator>", b"<dc:creator>Zircon</dc:creator>"),
])
def test_a_finished_file_that_was_changed_in_any_way_is_refused(part, old, new):
    document = Document(io.BytesIO(template()))
    document.styles["Normal"].font.color.rgb = RGBColor(0, 0, 0)
    given = saved(document)
    made = in_look(given)
    with zipfile.ZipFile(io.BytesIO(made)) as package:
        raw = package.read(part)
    if old not in raw:
        pytest.fail(f"this case changes nothing: {raw[:3000]}")
    checked(made, given)
    with pytest.raises(Failure, match="export.failed"):
        checked(changed(made, part, (old, new)), given)


def test_a_part_that_nothing_uses_is_refused():
    given = template()
    for name in ("word/media/image9.png", "word/header9.xml", "word/embeddings/a.bin"):
        with pytest.raises(Failure, match="export.failed"):
            checked(with_parts(in_look(given), **{name: picture()}), given)


@pytest.mark.parametrize("bad", [b"", b"PK\x03\x04 cut short", changed(template(), "word/document.xml", (b"<w:document ", b"<!DOCTYPE a><w:document ")),
                                 changed(template(), "word/document.xml", (b"w:pgSz", b"w:pgOld"))])
def test_a_template_that_is_damaged_is_told_from_one_that_can_be_used(bad):
    with pytest.raises(NotUsable):
        look_of(bad)


# --------------------------------------------------------------------------------------------------- from the folder to the download ---

class Kept:
    """A matter store that gives one checked draft with this template."""

    def __init__(self, data, **more):
        self.export_source = H44.provides("export_source", lambda **given: {
            "key": "a" * 64, "text": DRAFT, "review": "invented", "draft": True, **more, **({"template": coded(data)} if data else {})})
        self.seal_rendition = H47.provides("seal", lambda **given: {"rendition": identifiers.new("file")})


def exporter(store):
    return Export(store, converter=os.environ.get("NM_TEST_LO_BIN"), temporary_root=os.environ.get("NM_TEST_LO_TEMP"))


def exported(data, inspect=None, **more):
    export = exporter(Kept(data, **more))
    export.inspect = inspect or export.inspect
    return export.render(account=identifiers.new("user"), matter=identifiers.new("matter"), entry="M2", format="word", caution="")


def test_the_advocate_is_told_what_the_header_and_the_footer_say():
    told = exported(template())["omission_notice"]
    assert told == f"These words come from your template: \u201c{LETTERHEAD} / {ADDRESS}\u201d. Check that they belong in this matter."
    assert "omission_notice" not in exported(None)


def test_points_left_open_and_the_words_of_the_template_are_both_told():
    from nm.matter_store.reading import STILL_OPEN_BESIDE
    told = exported(template(), omission_notice=STILL_OPEN_BESIDE)["omission_notice"]
    open_points, template_words = told.split("\n\n")
    assert open_points == STILL_OPEN_BESIDE and template_words.startswith("These words come from your template:") and LETTERHEAD in template_words


@pytest.mark.parametrize("bad,why", [(b"%PDF-1.7 invented", "Only a Word file can give its look, and your template is another kind of file."),
                                     (b"PK\x03\x04 cut short", "Its look could not be copied safely.")])
def test_a_template_that_cannot_be_used_gives_the_plain_layout_and_the_reason(bad, why):
    given = exported(bad)
    assert given["omission_notice"] == "Your template was not used, and the file has NM's plain layout. " + why
    assert base64.b64decode(given["data"]) and "\n".join(one.text for one in Document(io.BytesIO(base64.b64decode(given["data"]))).paragraphs).startswith("LEGAL NOTICE")
    assert Document(io.BytesIO(base64.b64decode(given["data"]))).sections[0].page_width.cm == pytest.approx(21, abs=0.1)


def test_a_look_that_does_not_pass_the_check_never_costs_the_draft():
    def strict(**given):
        if given.get("template"):
            raise Failure("export.failed")
        return RenditionCheck().inspect_rendition(**given)
    assert exported(template(), inspect=strict)["omission_notice"].endswith("Its look could not be copied safely.")


def test_a_converter_that_fails_is_not_asked_twice_and_the_template_is_not_blamed():
    seen = []

    def inspect(**given):
        seen.append(given["format"])
        return RenditionCheck().inspect_rendition(**given)
    export = Export(Kept(template()))
    export.inspect = inspect
    with pytest.raises(Failure, match="export.pdf_failed"):
        export.render(account=identifiers.new("user"), matter=identifiers.new("matter"), entry="M2", format="pdf", caution="")
    assert seen == ["word"]


def test_a_template_goes_from_the_folder_to_the_draft_and_stays_out_once_it_is_removed(tmp_path):
    given, seen = template(), []
    assessor = FolderAssessor(lambda **said: seen.append(said["source"]) or {"model": "folder-lead", "style": STYLE},
                              lambda **said: {"model": "folder-reviewer", "approved": True}, policy="invented-look")
    with _exercise(tmp_path, (given,), folder_assessor=assessor) as case:
        file = {"name": "Invented-template.docx", "data": coded(given), "digest": hashlib.sha256(given).hexdigest()}
        folder = case.store.folder_save(account=case.account, file=file, name="Letterhead", purpose="Notices", expected=0, request=identifiers.new("request"))
        assert LETTERHEAD not in seen[0]
        sent = case.store.send(account=case.account, matter="new", words="Draft a notice in my letterhead.", expected_revision=0, request=identifiers.new("request"))
        scope = {"account": case.account, "matter": sent["matter"]}

        def lead(call):
            assert LETTERHEAD not in "\n".join(call["material"]) and CLIENT not in "\n".join(call["material"])
            if not call["rounds"]:
                return SEARCH
            item = style_from(call)
            draft = json.loads(proposed(DRAFT))
            draft["projection"]["folder_uses"] = [{"item": item["item"], "revision": item["revision"], "applied": STYLE, "reason": "The advocate's form."}]
            return json.dumps(draft)

        def reader(call):
            return SEARCH if not call["rounds"] else OPEN if len(call["rounds"]) == 1 else decision("full")
        Runner(case.store, _engine(case.store, Scripted(lead), Scripted(reader, identity="stand-in-review"), LibraryStandIn(case.store, passages=LAW)), wait=0).next_work().do()
        for kind in ("word", "pdf"):
            made = exporter(case.store).render(**scope, entry="M2", format=kind, caution="")
            assert LETTERHEAD in made["omission_notice"]

        def keep(sealed):
            case.kept._database.write(lambda db: db.execute("UPDATE folder_item SET source=? WHERE item=?", (sealed, folder["item"])))
        # A file that is not the one that was assessed is never dressed in, even where NM's own store holds it.
        tied = (case.account, folder["item"], 1, "folder source")
        with case.kept._database.reading() as db:
            kept = db.execute("SELECT source FROM folder_item WHERE item=?", (folder["item"],)).fetchone()[0]
        other, packet = template(hostile=True), json.loads(case.kept._unlock(kept, *tied))
        packet["file"] |= {"data": coded(other), "digest": hashlib.sha256(other).hexdigest()}
        keep(case.kept._lock(json.dumps(packet), *tied))
        with pytest.raises(Failure, match="handover.refused"):
            exporter(case.store).render(**scope, entry="M2", format="word", caution="")
        keep(kept)
        exporter(case.store).render(**scope, entry="M2", format="word", caution="")
        case.store.folder_remove(account=case.account, item=folder["item"], expected=1, request=identifiers.new("request"))
        with pytest.raises(Failure):
            exporter(case.store).render(**scope, entry="M2", format="word", caution="")



@pytest.mark.browser
@pytest.mark.parametrize("width,height", [(1280, 800), (390, 844)], ids=["desktop", "phone"])
def test_an_advocate_downloads_the_draft_in_their_letterhead_and_reads_what_came_with_it(tmp_path, width, height):
    given = template(hostile=True, note=OLD)
    told = f"These words come from your template: \u201c{LETTERHEAD} / {ADDRESS}\u201d. Check that they belong in this matter."
    assessor = FolderAssessor(lambda **said: {"model": "folder-lead", "style": STYLE}, lambda **said: {"model": "folder-reviewer", "approved": True},
                              policy="invented-look")
    plain = template()
    with _exercise(tmp_path, (plain, given), folder_assessor=assessor) as case:
        def lead(call):
            if not call["rounds"]:
                return SEARCH
            item, draft = style_from(call), json.loads(proposed(DRAFT))
            draft["projection"]["folder_uses"] = [{"item": item["item"], "revision": item["revision"], "applied": STYLE, "reason": "The advocate's form."}]
            return json.dumps(draft)

        def reader(call):
            return SEARCH if not call["rounds"] else OPEN if len(call["rounds"]) == 1 else decision("full")
        runner = Runner(case.store, _engine(case.store, Scripted(lead), Scripted(reader, identity="stand-in-review"), LibraryStandIn(case.store, passages=LAW)), wait=0)
        with (_served(case.accounts, case.kept, case.store, paper_evaluator=lambda account: account == case.account) as address, sync_playwright() as play,
              play.chromium.launch() as browser):
            context, page, asked, errors = _browser(browser, address)
            page.set_viewport_size({"width": width, "height": height})
            page.get_by_role("button", name="Settings").click()
            page.get_by_role("button", name="Personal folder").click()
            page.get_by_label("Template or instruction name").fill("Letterhead")
            page.get_by_label("Use for").select_option("Notices")
            chosen = page.get_by_label("Or select a cleared PDF template or simple Word document")
            kind = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            # One that hides words is refused where it is brought in, and one that does not is taken after it.
            chosen.set_input_files({"name": "Old-notice.docx", "mimeType": kind, "buffer": given})
            page.get_by_role("button", name="Assess and save").click()
            expect(page.locator("#folder-told")).to_contain_text("could not", timeout=20000)
            expect(page.locator("#folder-items")).not_to_contain_text("Letterhead")
            chosen.set_input_files({"name": "Letterhead.docx", "mimeType": kind, "buffer": plain})
            page.get_by_role("button", name="Assess and save").click()
            expect(page.locator("#folder-told")).to_contain_text("Saved.", timeout=20000)
            page.locator("#personal-folder summary").click()
            _type(page, "Draft a notice in my letterhead.")
            expect(page.locator(".yours .words")).to_have_text(["Draft a notice in my letterhead."], timeout=20000)
            runner.next_work().do()
            expect(page.locator("#entry-2 .reply")).to_contain_text("LEGAL NOTICE", timeout=20000)
            for title, name in (("Download Word", "draft.docx"), ("Download PDF", "draft.pdf")):
                with page.expect_download(timeout=75000) as event:
                    page.get_by_role("button", name=title, exact=True).click()
                event.value.save_as(tmp_path / name)
                expect(page.locator(".export-controls [role=status]")).to_have_text("The inspected file was given to your browser. " + told, timeout=20000)
            made = (tmp_path / "draft.docx").read_bytes()
            assert json.loads(checked(made, plain)["around"])["header"].strip() == LETTERHEAD and CLIENT.encode() not in every_word_in(made)
            assert LETTERHEAD in pages((tmp_path / "draft.pdf").read_bytes())[0]
            page.locator(".export-controls [role=status]").scroll_into_view_if_needed()
            assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
            _screenshot(page, f"CR38-template-{width}")
            context.close()
            assert not errors
