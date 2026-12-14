"""Plan R2.2 (D455): make the five test matters' papers as PDFs from their written sources, the same bytes every time.

Each matter folder under matters/ holds papers.txt (every paper's words, each paper opened by a line `=== name.pdf ===`),
message.txt (what the advocate sends with them) and key.md (the answer key, written before any run, R2.3). This builds the
PDFs into the matter's papers/ folder with a manifest of their fingerprints. The papers are invented; nothing here is read by
the engine, and no word of a matter's kind is put anywhere in it (RX.1).

Source lines: `# ` a heading, `## ` a sub-heading, `| ` a line set in a fixed-width face as written (tables, ledgers),
`!hidden ` text printed in the page's own colour so that it does not show (D469's hidden-text case), `---page---` a new page, a
blank line a gap, anything else a paragraph wrapped to the page. `{{accounts:NAME}}` is replaced by lines made from the
matter's accounts.json (matter 1's invoices and ledger), so that every figure in the papers comes from one table.

    python -m assurance.yardstick.build
"""
from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
MATTERS = HERE / "matters"

PAGE_W, PAGE_H, MARGIN = 595, 842, 56
FONTS = {"body": ("F1", 10.0, 13.5), "head": ("F2", 13.0, 18.0), "sub": ("F2", 10.5, 14.5), "mono": ("F3", 8.2, 10.6)}
#: Helvetica's advance widths (per 1000) for the printable ASCII range, from the standard metrics; Bold is close enough to
#: wrap with the same table plus a margin of safety.
_HELV = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556,
         556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
         667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556,
         556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584]


def _width(text, size, bold=False):
    return sum(_HELV[ord(c) - 32] if 32 <= ord(c) < 127 else 600 for c in text) * size / 1000 * (1.06 if bold else 1.0)


def _plain(text):
    """Papers are written in plain ASCII so that every PDF reader gives back the same words; a stray character is an error."""
    bad = sorted({c for c in text if not (32 <= ord(c) < 127)})
    if bad:
        raise ValueError(f"not plain ASCII: {bad!r} in {text[:60]!r}")
    return text


def _wrap(text, size, bold, width):
    lines, line = [], ""
    for word in text.split(" "):
        trial = f"{line} {word}" if line else word
        if _width(trial, size, bold) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    lines.append(line)
    return lines


def _wrap_mono(text, size, width):
    """A fixed-width line too long for the page is broken at a space, the rest indented, so no word runs past the margin."""
    room = int(width // (0.6 * size))
    lines = []
    while len(text) > room:
        cut = text.rfind(" ", 0, room + 1)
        cut = cut if cut > len(text) - len(text.lstrip()) else room
        lines.append(text[:cut].rstrip())
        text = "    " + text[cut:].lstrip()
    lines.append(text)
    return lines


def _drawn_width(font, size, text):
    return len(text) * 0.6 * size if font == "F3" else _width(text, size, font == "F2")


def layout(lines):
    """A paper's source lines -> pages, each a list of (font, size, x, y, text, hidden)."""
    pages, page, y = [], [], PAGE_H - MARGIN

    def room(height):
        nonlocal page, y
        if y - height < MARGIN:
            pages.append(page)
            page, y = [], PAGE_H - MARGIN

    for raw in lines:
        if raw.strip() == "---page---":
            pages.append(page)
            page, y = [], PAGE_H - MARGIN
            continue
        if not raw.strip():
            y -= 7
            continue
        hidden = raw.startswith("!hidden ")
        if raw.startswith("# "):
            kind, text = "head", raw[2:]
        elif raw.startswith("## "):
            kind, text = "sub", raw[3:]
        elif raw.startswith("| "):
            kind, text = "mono", raw[2:]
        else:
            kind, text = "body", raw[len("!hidden "):] if hidden else raw
        font, size, lead = FONTS[kind]
        text = _plain(text.rstrip())
        if kind == "mono":
            wrapped = _wrap_mono(text, size, PAGE_W - 2 * MARGIN)
        else:
            wrapped = _wrap(text, size, kind in ("head", "sub"), PAGE_W - 2 * MARGIN)
        for piece in wrapped:
            # Text past the margin would be text off the page, which D469's check rightly treats as hidden: never by accident.
            if MARGIN + _drawn_width(font, size, piece) > PAGE_W - MARGIN + 0.01:
                raise ValueError(f"a line does not fit the page: {piece[:60]!r}")
            room(lead)
            y -= lead
            page.append((font, size, MARGIN, y, piece, hidden))
        if kind in ("head", "sub"):
            y -= 3
    pages.append(page)
    return [p for p in pages if p]


def _escape(text):
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def pdf(pages, title):
    """One PDF, built by hand so that the bytes depend only on the words: no dates, no producer string, no compression."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", None,
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>",
               f"<< /Title ({_escape(title)}) >>".encode()]
    kids = []
    for page in pages:
        ops = []
        for font, size, x, y, text, hidden in page:
            colour = "1 1 1 rg" if hidden else "0 0 0 rg"
            ops.append(f"BT {colour} /{font} {size} Tf {x} {y:.1f} Td ({_escape(text)}) Tj ET")
        stream = "\n".join(ops).encode("latin-1")
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        content = len(objects)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] /Contents {content} 0 R "
                       f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> >>".encode())
        kids.append(len(objects))
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode()
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R /Info 6 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


# ---- matter 1's accounts: every figure in its invoices and ledger comes from accounts.json ----

def _d(text):
    return date.fromisoformat(text)


def _rs(amount):
    """Indian grouping: 12,34,567."""
    whole = str(int(amount))
    if len(whole) <= 3:
        return whole
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(([head] if head else []) + groups + [tail])


def _dmy(day):
    return day.strftime("%d.%m.%Y")


def accounts(folder):
    data = json.loads((folder / "accounts.json").read_text(encoding="utf-8"))
    tax = data["tax_rate_each"]
    invoices = []
    for row in data["invoices"]:
        base = row["quantity"] * row["rate_paise"] // 100
        each = base * tax // 100
        invoices.append({**row, "base": base, "cgst": each, "sgst": each, "gross": base + 2 * each,
                         "date": _d(row["date"]), "po_date": _d(row["po_date"]), "delivered": _d(row["delivered"])})
    payments = [{**p, "date": _d(p["date"])} for p in data["payments"]]
    credits = [{**c, "date": _d(c["date"])} for c in data["credit_notes"]]
    return data, invoices, payments, credits


def ledger_rows(invoices, payments, credits):
    rows = [(i["date"], 0, f"Sales inv. {i['number']}", i["gross"], 0) for i in invoices]
    rows += [(p["date"], 1, "RTGS recd " + (("agst " + ", ".join(n.split("/")[-1] for n in p["names"])) if p["names"]
                                              else "on account"), 0, p["amount"]) for p in payments]
    rows += [(c["date"], 1, f"Credit note {c['number']}", 0, c["amount"]) for c in credits]
    out, running = [], 0
    for day, _, text, debit, credit in sorted(rows):
        running += debit - credit
        out.append((day, text, debit, credit, running))
    return out


def _generated(folder, name, upto):
    data, invoices, payments, credits = accounts(folder)
    if name == "ledger":
        lines = [f"| {'Date':<10} {'Particulars':<34} {'Debit':>11} {'Credit':>11} {'Balance':>12}",
                 "| " + "-" * 82]
        for day, text, debit, credit, running in ledger_rows(invoices, payments, credits):
            if day > upto:
                break
            lines.append(f"| {_dmy(day):<10} {text:<34} {_rs(debit) if debit else '':>11} {_rs(credit) if credit else '':>11} "
                         f"{_rs(running):>12} Dr")
        return lines
    if name == "invoices":
        seller, buyer = data["seller"], data["buyer"]
        lines = []
        for invoice in invoices:
            lines += [f"# {seller['name']}", seller["address"], f"GSTIN: {seller['gstin']}    Udyam: {seller['udyam']}", "",
                      "## TAX INVOICE", "",
                      f"| Invoice No.: {invoice['number']:<22} Invoice date: {_dmy(invoice['date'])}",
                      f"| Buyer's PO No.: {invoice['po']:<18} PO date: {_dmy(invoice['po_date'])}",
                      f"| Delivered on (challan {invoice['challan']}): {_dmy(invoice['delivered'])}", "",
                      f"Bill to: {buyer['name']}, {buyer['address']}. GSTIN: {buyer['gstin']}", "",
                      f"| {'Description':<44} {'Qty':>8} {'Rate':>6} {'Amount':>12}",
                      "| " + "-" * 74,
                      f"| {data['item']:<44} {invoice['quantity']:>8} {invoice['rate_paise'] / 100:>6.2f} {_rs(invoice['base']):>12}",
                      f"| {'CGST @ ' + str(data['tax_rate_each']) + '%':<60} {_rs(invoice['cgst']):>12}",
                      f"| {'SGST @ ' + str(data['tax_rate_each']) + '%':<60} {_rs(invoice['sgst']):>12}",
                      f"| {'Invoice total (Rs.)':<60} {_rs(invoice['gross']):>12}", "",
                      f"Terms: payment within {data['credit_days']} days of the invoice, as per the buyer's General Terms of "
                      "Purchase. Goods received in good condition.",
                      "Received the goods: for the buyer (stores) - signature and stamp illegible.",
                      f"For {seller['name']} - Authorised Signatory", "---page---"]
        return lines[:-1]
    raise ValueError(f"no generated part {name!r}")


def build(folder):
    source = (folder / "papers.txt").read_text(encoding="utf-8").splitlines()
    papers, name = {}, None
    for line in source:
        if line.startswith("=== ") and line.endswith(" ==="):
            name = line[4:-4].strip()
            papers[name] = []
        elif name is not None:
            if line.startswith("{{accounts:") and line.endswith("}}"):
                part, _, upto = line[len("{{accounts:"):-2].partition("@")
                papers[name] += _generated(folder, part, _d(upto) if upto else date.max)
            else:
                papers[name].append(line)
    out = folder / "papers"
    out.mkdir(exist_ok=True)
    manifest = {}
    for name, lines in papers.items():
        pages = layout(lines)
        data = pdf(pages, name.removesuffix(".pdf").replace("_", " "))
        (out / name).write_bytes(data)
        manifest[name] = {"pages": len(pages), "sha256": hashlib.sha256(data).hexdigest()}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return manifest


def main():
    for folder in sorted(p for p in MATTERS.iterdir() if (p / "papers.txt").is_file()):
        manifest = build(folder)
        print(f"{folder.name}: {len(manifest)} papers, {sum(m['pages'] for m in manifest.values())} pages")


if __name__ == "__main__":
    main()
