"""CR-38: the Word file of a draft looks like the document it is. Everybody and everything named here is invented."""
import base64
import io
import json
import os
import re
import zipfile
from contextlib import closing
from copy import deepcopy

import pypdfium2
import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml.ns import qn

from nm.checks.rendition import RenditionCheck
from nm.export.render import local_pdf, word_bytes
from nm.export.word import for_the_converter
from nm.shared.failures import Failure
from nm.shared.rendering import blocks, nothing_lost, visible_text

HINDI, TELUGU, URDU = "सात मई को हाज़िर हों।", "జూన్‌లో మళ్ళీ రావాలి.", "میں پانچ جون کو گیا تھا۔"
PLAINT = """# IN THE COURT OF THE CIVIL JUDGE, PUNE

**Subject: Summary Suit No. [number] of 2026**

Rohan Verma,
3 Sample Lane, Pune

## The facts

1. The plaintiff sold *forty racks* on 2 March 2026.
2. The defendant wrote:

> "All forty racks received."

## The dates

3. They are these:
   - in writing, and
   - by post.

| Date | Event |
|---|---|
| 2 March 2026 | The order |
| [date] | The **reminder** |

4. No sum was paid.

## PRAYER

1) a decree; and
2) costs.



[signature]"""


def made(text, styles=(), caution=""):
    return word_bytes(text, caution, list(styles))


def opened(data):
    return Document(io.BytesIO(data))


def checked(data, text, kind="word", **more):
    given = {"caution": "", "style": "[]", "review": "checked synthetic reference"} | more
    return RenditionCheck().inspect_rendition(text=text, format=kind, data=base64.b64encode(data).decode("ascii"), **given)


def printed(data):
    return local_pdf(data, os.environ["NM_TEST_LO_BIN"], os.environ["NM_TEST_LO_TEMP"])


def pages(data):
    """The words of each page from top to bottom: its lowest line comes last, whenever the converter wrote it."""
    with closing(pypdfium2.PdfDocument(data)) as document:
        found = []
        for index in range(len(document)):
            with closing(document[index]) as page, closing(page.get_textpage()) as words:
                boxes = [words.get_charbox(place) for place in range(words.count_chars()) if not words.get_text_range(place, 1).isspace()]
                lowest = min(bottom for _, bottom, _, _ in boxes)
                edge = max(top for _, bottom, _, top in boxes if bottom < lowest + 4) + 1
                found.append(" ".join((words.get_text_bounded(bottom=edge) + " " + words.get_text_bounded(top=edge)).split()))
        return found


def changed(data, name, *swaps):
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as before, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as after:
        for part in before.namelist():
            raw = before.read(part)
            if part == name:
                for old, new in swaps:
                    assert old in raw, old
                    raw = raw.replace(old, new, 1)
            after.writestr(part, raw)
    return out.getvalue()


def test_each_mark_becomes_words_own_and_none_is_seen():
    data = made(PLAINT)
    document = opened(data)
    assert checked(data, PLAINT)["inspection"]
    styles = {one.text: one.style.name for one in document.paragraphs}
    assert styles["IN THE COURT OF THE CIVIL JUDGE, PUNE"] == "Heading 1" and styles["PRAYER"] == "Heading 2"
    assert styles["The plaintiff sold forty racks on 2 March 2026."] == "List Number" and styles["by post."] == "List Bullet"
    assert styles['"All forty racks received."'] == "Quote"
    subject = next(one for one in document.paragraphs if one.text.startswith("Subject:"))
    assert all(run.bold for run in subject.runs)
    sold = next(one for one in document.paragraphs if "forty racks on" in one.text)
    assert [run.text for run in sold.runs if run.italic] == ["forty racks"]
    (table,) = document.tables
    assert [[cell.text for cell in row.cells] for row in table.rows] == [["Date", "Event"], ["2 March 2026", "The order"], ["[date]", "The reminder"]]
    assert all(run.bold for cell in table.rows[0].cells for run in cell.paragraphs[0].runs)
    assert [run.text for run in table.rows[2].cells[1].paragraphs[0].runs if run.bold] == ["reminder"]
    seen = "\n".join([one.text for one in document.paragraphs] + [cell.text for row in table.rows for cell in row.cells])
    assert not re.search(r"[*|#>]|^\s*(?:-|\d+[.)])\s", seen, re.M)


@pytest.mark.parametrize("text,shown,look", [
    ("**Bold with *slant* in it**", "Bold with slant in it", [("Bold with ", True, False), ("slant", True, True), (" in it", True, False)]),
    ("***both***", "both", [("both", True, True)]),
    ("2 * 3 * 4 and a ** b", "2 * 3 * 4 and a ** b", None),
    ("An open **mark and #5 and x|y", "An open **mark and #5 and x|y", None),
    ("#No space", "#No space", None),
    ("-5 degrees", "-5 degrees", None),
    ("1.2 A clause", "1.2 A clause", None),
    ("| one bar", "| one bar", None),
    ("---", "---", None),
])
def test_a_mark_is_read_as_it_is_meant_and_stays_when_it_is_not_understood(text, shown, look):
    assert visible_text(text) == shown and nothing_lost(text)
    data = made(text)
    assert checked(data, text) and opened(data).paragraphs[0].text == shown
    if look:
        assert [(run.text, bool(run.bold), bool(run.italic)) for run in opened(data).paragraphs[0].runs] == look


def test_a_paragraph_added_in_word_renumbers_those_after_it_and_no_other_list():
    document = opened(made(PLAINT))
    second = next(one for one in document.paragraphs if one.text == "The defendant wrote:")
    copy = second.insert_paragraph_before("A new paragraph.", style="List Number")
    copy._p.get_or_add_pPr().append(deepcopy(second._p.pPr.numPr))
    out = io.BytesIO()
    document.save(out)
    words = " ".join(pages(printed(out.getvalue())))
    for expected in ("1. The plaintiff sold", "2. A new paragraph.", "3. The defendant wrote:", "4. They are these:", "5. No sum was paid.",
                     "1) a decree; and", "2) costs."):
        assert expected in words, expected


@pytest.mark.parametrize("text,typed", [
    ("1. One\n2. Two\n5. Five\n6. Six", ()),
    ("1. One\n1. One again\n2. Two", ()),
    ("7. Seven\n8) Eight\n9. Nine", ()),
    ("1. One\n   1. Inner\n   2. Inner two\n2. Two\n   3. Inner three", ()),
    ("05. Five\n1908. A year\n0. Nought\n१. हिन्दी", (0, 1, 2, 3)),
])
def test_every_number_shown_is_the_drafts_own(text, typed):
    data = made(text)
    assert checked(data, text)
    paragraphs = opened(data).paragraphs
    lines = [line.strip() for line in text.split("\n")]
    for place, (line, one) in enumerate(zip(lines, paragraphs, strict=True)):
        assert (one.text == line) == (place in typed)
    if typed != (0, 1, 2, 3):
        # What another program counts from the file, and not what NM says it holds.
        assert pages(printed(data))[0].startswith(" ".join(lines))


@pytest.mark.parametrize("text,blanks", [
    ("Dated [date of the notice] at [place]", ["[date of the notice]", "[place]"]),
    ("**[name]** and [**sum** due]", ["[name]", "[", "sum", " due]"]),
    ("Fill [the date [day/month]] in", ["[the date [day/month]]"]),
    ("[2019] 3 SCR 1 and \"[t]he party [sic]\"", []),
    ("[withheld: protected identity]", ["[withheld: protected identity]"]),
])
def test_blanks_stay_in_their_brackets_and_are_highlighted(text, blanks):
    for whole in (text, "# " + text, "1. " + text, "> " + text, f"| a | b |\n|---|---|\n| c | {text} |"):
        data = made(whole)
        assert checked(data, whole)
        document = opened(data)
        inside = [one for table in document.tables for row in table.rows for cell in row.cells for one in cell.paragraphs]
        runs = [run for one in document.paragraphs + inside for run in one.runs]
        assert [run.text for run in runs if run.font.highlight_color == WD_COLOR_INDEX.YELLOW] == blanks
        assert "".join(re.findall(r"\[.*\]", text)).replace("**", "") in "".join(run.text for run in runs)


@pytest.mark.parametrize("frame", ["{}", "# {}", "1. {}", "- {}", "> {}", "| {} | {} |\n|---|---|\n| {} | [date] |"],
                         ids=["paragraph", "heading", "numbered", "point", "quotation", "table"])
def test_each_script_keeps_its_font_and_urdu_its_direction_wherever_it_stands(frame):
    text = "\n\n".join(frame.replace("{}", one) for one in (HINDI, TELUGU, URDU))
    data = made(text)
    assert checked(data, text)
    root = opened(data).element
    for run in root.iter(qn("w:r")):
        words, look = "".join(one.text or "" for one in run.iter(qn("w:t"))), run.rPr
        if any("\u0900" <= char <= "\u0d7f" for char in words):
            assert look.find(qn("w:rFonts")).get(qn("w:cs")) == "Nirmala UI"
        if any("\u0600" <= char <= "\u06ff" for char in words):
            assert look.find(qn("w:rtl")) is not None
    turned = [one for one in root.iter(qn("w:p")) if one.find(".//" + qn("w:bidi")) is not None]
    assert turned and all(URDU in "".join(one.itertext()) for one in turned)
    result = printed(data)
    assert checked(result, text, "pdf")
    with pytest.raises(Failure):
        checked(result, text.replace("جون", "مئی"), "pdf")


def test_an_urdu_quotation_does_not_turn_an_english_paragraph_round():
    text = f'1. The clerk was told "{URDU}" and left.'
    data = made(text)
    assert checked(data, text) and opened(data).element.find(".//" + qn("w:bidi")) is None
    assert checked(printed(data), text, "pdf")


def test_the_plain_layout_is_the_accepted_one():
    document = opened(made(PLAINT))
    section, defaults = document.sections[0], document.styles.element.find(qn("w:docDefaults"))
    assert [round(one.cm, 1) for one in (section.page_width, section.page_height, section.left_margin, section.right_margin, section.top_margin,
                                         section.bottom_margin)] == [21, 29.7, 4, 4, 2, 2]
    assert defaults.find(".//" + qn("w:rFonts")).get(qn("w:ascii")) == "Times New Roman"
    assert defaults.find(".//" + qn("w:sz")).get(qn("w:val")) == "28" and defaults.find(".//" + qn("w:spacing")).get(qn("w:line")) == "360"
    quote = document.styles["Quote"]
    assert quote.font.size.pt == 12 and quote.paragraph_format.line_spacing == 1
    assert document.styles["Heading 1"].paragraph_format.alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert section.footer.paragraphs[0]._p.find(qn("w:fldSimple")).get(qn("w:instr")) == "PAGE"


def test_every_page_of_the_pdf_has_its_number_and_nothing_else_is_added():
    text = "\n\n".join(f"{one}. Paragraph on pre- and post-dated cheques, the well-known cross-examination and the re-examination of the non-resident {one}."
                       for one in range(1, 61))
    data = made(text)
    result = printed(data)
    shown = pages(result)
    assert len(shown) > 3 and all(one.endswith(f" {number}") for number, one in enumerate(shown, 1))
    around = checked(data, text)["around"]
    assert checked(result, text, "pdf", around=around)
    for footer in ("", "\ue000 \ue000", "Page \ue000"):
        with pytest.raises(Failure):
            checked(result, text, "pdf", around=json.dumps({"footer": footer}))
    for wrong in (text + " 1", text.replace("cheques", "cheque", 1), text.replace("2. Par", "3. Par", 1), text.replace("post-dated", "postdated")):
        with pytest.raises(Failure):
            checked(result, wrong, "pdf")


#: Words in which the converter ends a line. No line is long enough for the last.
CUT = ("cross-examination", "15-06-2023", "2019\u20132020", "notice\u2014which", "paid\u2026and", "[name-of-bank]", "106(1)(a)", "why?because",
       "a.rao@sample-chambers.example", "Venkata" * 14)


def test_a_pdf_is_made_wherever_a_line_ends():
    text = "\n\n".join("In this matter " + "abcdefghij " * 2 + "i" * more + " " + word + " and so on until the end of it." for word in CUT for more in range(1, 41, 2))
    result = printed(made(text))
    with closing(pypdfium2.PdfDocument(result)) as document:
        # A hyphen that ends a line comes as a mark of its own.
        lines = [line for page in document for line in page.get_textpage().get_text_range().replace("\ufffe", "-\r\n").split("\r\n")]
    for word in CUT:
        assert any(line.endswith(word[:cut]) and following.startswith(word[cut:]) for line, following in zip(lines, lines[1:]) for cut in range(1, len(word))), word
    assert checked(result, text, "pdf")
    # What the end of a line does not explain is still another draft.
    for old, new in (("so on", "soon"), ("until", "un til"), ("cross-examination", "crossexamination"), ("15-06-2023", "15-06-2028"), ("2019\u20132020", "2019-2020")):
        with pytest.raises(Failure):
            checked(result, text.replace(old, new), "pdf")


def test_what_nobody_can_see_goes_into_no_file_and_no_other_sign_costs_the_pdf():
    seen = "To Amritha Vempati, the landlord.\n\n\u2610 The shop is to\u2011let. \u2713 The rent is paid \u21d2 no notice \u26a0 yet.\n\nThe last line."
    text = "\ufeff" + seen.replace("Vempati", "Vempat\ufeffi").replace("landlord", "land\u00adlord").replace("last", "la\u200bst")
    data = made(text)
    assert "\n".join(one.text for one in opened(data).paragraphs) == visible_text(text) == seen.replace("\n\n", "\n")
    result = printed(data)
    assert checked(data, text) and checked(result, text, "pdf")
    for old, new in (("\u2713 ", ""), ("\u2610", "\u2611"), ("paid", "unpaid"), ("to\u2011let", "to let")):
        with pytest.raises(Failure):
            checked(result, text.replace(old, new), "pdf")
    with pytest.raises(Failure):
        checked(made("See ht\u200btps://sample.example"), "See ht\u200btps://sample.example")


BODY, NUMBERS, STYLES, FOOT = "word/document.xml", "word/numbering.xml", "word/styles.xml", "word/footer1.xml"


@pytest.mark.parametrize("part,old,new", [
    (BODY, b"The order", b"The other"),
    (BODY, b"<w:t>The order</w:t>", b"<w:rPr><w:vanish/></w:rPr><w:t>The order</w:t>"),
    (BODY, b"<w:tbl>", b"<w:tbl><!-- Copper Vale -->"),
    (BODY, b"<w:tblStyle ", b"<w:tblCaption w:val=\"Copper Vale\"/><w:tblStyle "),
    (BODY, b"</w:tbl>", b"</w:tbl><w:tbl/>"),
    (BODY, b'w:firstColumn="1"', b'w:firstColumn="Copper"'),
    (BODY, b'<w:tblLook ', b'<w:tblLook w:note="1" '),
    (BODY, b"<w:tr>", b"<w:r><w:t>Copper Vale</w:t></w:r><w:tr>"),
    (BODY, b'<w:highlight w:val="yellow"/>', b""),
    (BODY, b'<w:highlight w:val="yellow"/>', b'<w:highlight w:val="black"/>'),
    (BODY, b'<w:numId w:val="1"/>', b'<w:numId w:val="2"/>'),
    (BODY, b"<w:body>", b"<w:body>Copper Vale"),
    (BODY, b'w:type="default"', b'w:type="first"'),
    (BODY, b'w:h="16838"', b'w:h="99"'),
    (NUMBERS, b'<w:start w:val="1"/>', b'<w:start w:val="2"/>'),
    (NUMBERS, b'w:val="%1."', b'w:val="Copper Vale %1."'),
    (NUMBERS, b"</w:numbering>", b'<w:abstractNum w:abstractNumId="90"/></w:numbering>'),
    (STYLES, b"<w:sz w:val=\"28\"/>", b"<w:sz w:val=\"2\"/>"),
    (STYLES, b'w:styleId="Quote"', b'w:styleId="Quote" w:customStyle="1"'),
    (STYLES, b'<w:name w:val="Title"/>', b'<w:name w:val="Copper Vale"/>'),
    (FOOT, b"<w:t>1</w:t>", b"<w:t>Copper Vale</w:t>"),
    (FOOT, b'w:instr="PAGE"', b'w:instr="INCLUDEPICTURE x"'),
    (FOOT, b"</w:ftr>", b"<w:p><w:r><w:t>Copper Vale</w:t></w:r></w:p></w:ftr>"),
    ("word/_rels/document.xml.rels", b'Target="footer1.xml"', b'Target="https://example.invalid" TargetMode="External"'),
    ("[Content_Types].xml", b"wordprocessingml.footer+xml", b"wordprocessingml.header+xml"),
    ("docProps/core.xml", b"</cp:coreProperties>", b"<dc:title>Copper Vale</dc:title></cp:coreProperties>"),
])
def test_a_finished_file_that_was_changed_in_any_way_is_refused(part, old, new):
    data = made(PLAINT)
    assert checked(data, PLAINT)
    with pytest.raises(Failure, match="export.failed"):
        checked(changed(data, part, (old, new)), PLAINT)


@pytest.mark.parametrize("style", [{"size": 10, "font": "Serif", "alignment": "Left"}, {"size": 16, "font": "Sans serif", "alignment": "Justified"}])
def test_the_approved_presentation_still_goes_over_the_plain_layout(style):
    styles = [{"style": style}]
    data = made(PLAINT, styles)
    assert checked(data, PLAINT, style=json.dumps(styles))
    assert opened(data).styles["Normal"].font.size.pt == style["size"]
    with pytest.raises(Failure):
        checked(data, PLAINT)


def test_the_check_does_not_rely_on_how_the_marks_were_read(monkeypatch):
    from nm.shared import rendering
    whole = rendering.blocks
    monkeypatch.setattr(rendering, "blocks", lambda text: whole(text)[1:])
    assert not nothing_lost(PLAINT)
    with pytest.raises(Failure, match="export.failed"):
        checked(made(PLAINT), PLAINT)


def test_room_that_was_left_stays_and_one_empty_line_does_not():
    assert [one.kind for one in blocks("a\n\nb\nc\n\n\n\nd\n\n")] == ["paragraph", "paragraph", "paragraph", "space", "space", "paragraph"]
    assert [one.joined for one in blocks("a\n\nb\nc\nd")] == [False, True, True, False]


def test_a_column_of_dates_keeps_each_on_one_line():
    long = "The racks are delivered and accepted in writing, with no remark of any kind on the delivery challan."
    text = f"| Date | Event | Annexure |\n|---|---|---|\n| 12 March 2026 | {long} | B |"
    first, second, third = (int(one.get(qn("w:w"))) for one in opened(made(text)).tables[0]._tbl.tblGrid)
    assert first >= 13 * 125 and second > first and first + second + third <= 11906 - 2 * 2268


def test_a_long_row_goes_on_over_the_page_and_a_short_one_stays_together():
    # Microsoft Word showed 21 of the 40 sentences of such a row, and the rest on no page (seen on 25 December 2026).
    text = "| Date | Event |\n|---|---|\n| 2 March 2026 | " + "The goods were delivered to the buyer in good order. " * 60 + "|\n| 3 March 2026 | The buyer paid. |"
    data = made(text)
    assert [bool(row._tr.findall(".//" + qn("w:cantSplit"))) for row in opened(data).tables[0].rows] == [True, False, True]
    assert checked(data, text)


def test_the_word_file_names_the_font_of_a_script_and_the_converter_finds_it_by_itself():
    # The converter's PDF lost a space of the Hindi and a joining mark of the Telugu where the font was named (seen on Windows, 25 December 2026).
    data = made(f"- {HINDI} It is **so**.\n\n{TELUGU}")
    given = for_the_converter(data)
    with zipfile.ZipFile(io.BytesIO(data)) as before, zipfile.ZipFile(io.BytesIO(given)) as after:
        assert before.namelist() == after.namelist()
        for name in before.namelist():
            if name != "word/document.xml":
                assert before.read(name) == after.read(name)
        assert b"Nirmala UI" in before.read("word/document.xml") and b"rFonts" not in after.read("word/document.xml")
    assert [one.text for one in opened(given).paragraphs] == [one.text for one in opened(data).paragraphs]
    assert [one.style.name for one in opened(given).paragraphs] == [one.style.name for one in opened(data).paragraphs]
