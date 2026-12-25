"""Read only a cleared, bounded, ordinary DOCX for a personal-folder assessment: the words of its body that a reader sees.

Never extract the package to disk, follow its relationships, run Word or
LibreOffice, or offer a general legal-paper reading route.
"""
from __future__ import annotations

import hashlib
import io
import posixpath
import re
import zipfile
from xml.etree import ElementTree

from nm.shared.failures import Failure

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_BASELINE = {
    "customXml/item1.xml": "a86086ffc5d8e83ebd6c71a55d1d2efaa31b137977f5f3a752366e1023612144",
    "customXml/_rels/item1.xml.rels": "1ca6c9a64edcebe24ee703a54403611b322d96da33371779e742d2d3f7ed7a6c",
    "customXml/itemProps1.xml": "c542307b13ec29a8b546217bb37936ab4822e044b265d2952985ec3d6afed24e",
    "docProps/thumbnail.jpeg": "96367138dc44ce09bf2c8f0f8e49348a1478d2c5c0af69bbc2bbc38b63cdcead",
}
_PARTS = {"[Content_Types].xml","_rels/.rels","docProps/core.xml","docProps/app.xml","docProps/custom.xml","word/document.xml",
          "word/_rels/document.xml.rels","word/styles.xml","word/stylesWithEffects.xml","word/settings.xml",
          "word/webSettings.xml","word/fontTable.xml","word/theme/theme1.xml","word/numbering.xml","word/footnotes.xml","word/endnotes.xml",
          "word/comments.xml","word/commentsExtended.xml","word/commentsIds.xml","word/commentsExtensible.xml","word/people.xml"} | _BASELINE.keys()
#: A letterhead: its header and footer, and the pictures in it. Export takes their look (part 04, section 3.4); no model is given their words.
_LETTERHEAD = re.compile(r"word/(?:(?:header|footer)[0-9]{1,2}\.xml|_rels/(?:header|footer)[0-9]{1,2}\.xml\.rels|media/[A-Za-z0-9_-]{1,40}\.(?:png|jpe?g|gif|emf|wmf))")
_RELATIONS = {"officeDocument","core-properties","extended-properties","custom-properties","thumbnail","styles","stylesWithEffects","settings","webSettings",
              "fontTable","theme","numbering","customXml","customXmlProps","header","footer","image","footnotes","endnotes",
              "comments","commentsExtended","commentsIds","commentsExtensible","people","hyperlink"}
_PLAIN = {"p","pPr","pStyle","jc","spacing","ind","keepNext","keepLines","pageBreakBefore","numPr","ilvl","numId",
          "contextualSpacing","r","rPr","rFonts","b","i","u","sz","szCs","bCs","iCs","lang","rtl","bidi",
          "t","tab","br","cr","proofErr","bookmarkStart","bookmarkEnd","lastRenderedPageBreak","widowControl","outlineLvl","rStyle",
          "tabs","pBdr","shd","color","highlight","caps","smallCaps","strike","kern","position","vertAlign","noProof","textAlignment","sectPr",
          "autoSpaceDE","autoSpaceDN","adjustRightInd","snapToGrid","cs","w","bdr","noBreakHyphen","sym",
          "hyperlink","fldSimple","fldChar","instrText","ins","del","delText","moveFrom","moveTo","moveFromRangeStart","moveFromRangeEnd",
          "moveToRangeStart","moveToRangeEnd","rPrChange","pPrChange","commentRangeStart","commentRangeEnd","commentReference",
          "footnoteReference","endnoteReference","drawing","pict","sdt","sdtPr","sdtContent","sdtEndPr","smartTag","smartTagPr","txbxContent",
          "tbl","tblPr","tblGrid","gridCol","tr","tc","trPr","tcPr","tblPrEx","tblGridChange","tblPrChange","tcPrChange","trPrChange","sectPrChange"}
_IN_A_BLOCK = {"p","tbl","sdt","sectPr","bookmarkStart","bookmarkEnd","proofErr","commentRangeStart","commentRangeEnd",
               "moveFromRangeStart","moveFromRangeEnd","moveToRangeStart","moveToRangeEnd"}
#: What holds only its own settings, none of them words of the document.
_SETTINGS = {"tblPr","trPr","tcPr","tblPrEx","sdtPr","sdtEndPr","sectPr","pBdr","tabs","smartTagPr"}
#: What a reader of the document does not see, and so is not read either.
_NOT_SHOWN = {"del","moveFrom","instrText","delText","sdtPr","rPrChange","pPrChange"}
_OTHERWISE = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_HIDDEN = {_W+"vanish",_W+"webHidden",_W+"specVanish"}
_WHITE = {"FFFFFF","ffffff","background1","background2","light1","light2"}


def _xml(raw):
    text = raw.decode("utf-8-sig")
    if "\x00" in text or re.search(r"<!DOCTYPE|<!ENTITY",text,re.I):
        raise ValueError("document declaration")
    return ElementTree.fromstring(raw)



def _obscured(node):
    if node.tag in _HIDDEN or (node.tag==_W+"color" and set(node.attrib.values()) & _WHITE):
        return True
    if node.tag in {_W+"sz",_W+"szCs"} and int(node.attrib.get(_W+"val","0"))<16:
        return True
    if node.tag==_W+"rFonts" and any(value.casefold() in ("wingdings","wingdings 2","wingdings 3","webdings","symbol") for value in node.attrib.values()):
        return True
    return False


def _name(node):
    return node.tag.removeprefix(_W)


def _lines(holder):
    """The words that a reader of these paragraphs sees, one line for each. What a later reader would not see is refused, not passed over."""
    for node in holder:
        name = _name(node)
        if name=="p":
            words=[]
            boxes=[]
            _words(node,words,boxes)
            yield "".join(words)
            for box in boxes:
                yield from _lines(box)
        elif name in ("tbl","tr","tc","sdt","sdtContent"):
            yield from _lines(node)
        elif name not in _IN_A_BLOCK | _SETTINGS | {"tblGrid"}:
            raise ValueError("unexpected content")


def _words(holder,words,boxes):
    for node in holder:
        name = _name(node)
        if node.tag.startswith(_W) and name not in _PLAIN or node.tag.endswith("}OLEObject"):
            raise ValueError("unexpected content")
        if _obscured(node):
            raise ValueError("obscured text")
        if name in _NOT_SHOWN or node.tag==_OTHERWISE:
            continue
        if name=="t":
            words.append(node.text or "")
        elif name=="tab" and _name(holder)=="r":
            words.append("\t")
        elif name in ("br","cr"):
            words.append("\n")
        elif name=="noBreakHyphen":
            words.append("-")
        elif name=="txbxContent":
            boxes.append(node)
        elif name not in _SETTINGS:
            _words(node,words,boxes)


def _read(data):
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        members = package.infolist()
        names = set(package.namelist())
        if (len(names)!=len(members) or not {"word/document.xml","[Content_Types].xml","_rels/.rels"} <= names
                or any(name not in _PARTS and not _LETTERHEAD.fullmatch(name) for name in names) or sum(item.file_size for item in members)>2*1024*1024
                or any(item.flag_bits & 1 or item.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) for item in members)):
            raise ValueError("unexpected or oversized package")
        roots = {}
        for name in names:
            raw = package.read(name)
            if name in _BASELINE and hashlib.sha256(raw).hexdigest()!=_BASELINE[name]:
                raise ValueError("unreviewed hidden part")
            if name.endswith((".xml",".rels")):
                roots[name]=_xml(raw)
        for name,root in roots.items():
            if name.endswith(".rels"):
                base = name.split("/_rels/")[0] if "/_rels/" in name else ""
                for relation in root:
                    target=relation.attrib.get("Target","")
                    if relation.attrib.get("Type","").endswith("/hyperlink") and (target.startswith("mailto:") or target.startswith("#")):
                        continue  # an address to write to, or a place in the same document: neither is fetched
                    if (relation.attrib.get("TargetMode")=="External" or relation.attrib.get("Type","").rsplit("/",1)[-1] not in _RELATIONS
                            or not target or target.startswith("/") or ":" in target or "\\" in target or "#" in target or "?" in target
                            or posixpath.normpath(posixpath.join(base,target)) not in names):
                        raise ValueError("linked or active package")
            if name in ("word/styles.xml","word/stylesWithEffects.xml"):
                for style in root:
                    if style.attrib.get(_W+"type") in ("paragraph","character") or style.tag==_W+"docDefaults":
                        if any(_obscured(node) for node in style.iter()):
                            raise ValueError("hidden style")
        types = roots["[Content_Types].xml"]
        if any("macroenabled" in one.attrib.get("ContentType","").lower() for one in types):
            raise ValueError("macros")
        if not any(one.attrib.get("PartName")=="/word/document.xml" and
                   one.attrib.get("ContentType")=="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
                   for one in types):
            raise ValueError("not ordinary Word")
        body=roots["word/document.xml"].find(_W+"body")
        if body is None or any(_name(node) not in _IN_A_BLOCK for node in body):
            raise ValueError("not plain paragraphs")
        lines=list(_lines(body))
        text="\n".join(lines)
        if not 1<=len(text.strip())<=16000:
            raise ValueError("no bounded text")
        return text


def read_plain_word(data):
    try:
        return _read(data)
    except (ValueError, KeyError, OSError, zipfile.BadZipFile, ElementTree.ParseError):
        raise Failure("paper.unreadable_now") from None
