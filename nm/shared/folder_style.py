"""Allowlisted folder presentation fields; never a channel for client facts."""
import re
import unicodedata

from nm.shared.cards import first_problem, group, many, one_of, optional, whole_number, words

PURPOSES = ("All work", "All drafts", "Notices", "Agreements", "Pleadings", "Advice and briefs")
HEADINGS = ("Parties", "Background", "Facts", "Issues", "Jurisdiction", "Law", "Analysis", "Relief", "Prayer",
            "Terms", "Dates", "Annexures", "Verification", "Signatures")
DIRECTIONS = ("Urgent matters first", "Chronological order", "Explain risks before options", "Use short paragraphs",
              "Organise by issue", "Use tables where helpful", "Number paragraphs", "Use defined terms consistently")
STYLE_FIELDS = {
    "headings": optional(many(words()), "preferred abstract heading order; use generic titles without party or matter facts"),
    "font": optional(one_of("Serif", "Sans serif", "Default"), "generic font family"),
    "size": optional(whole_number(10, 16), "body point size"),
    "tone": optional(one_of("Formal", "Plain", "Collegial"), "language appropriate to reader"),
    "detail": optional(one_of("Concise", "Standard", "Detailed"), "preferred length"),
    "citations": optional(one_of("Inline", "Footnotes", "Default"), "citation presentation"),
    "alignment": optional(one_of("Left", "Justified", "Default"), "paragraph alignment"),
    "directions": optional(many(words()), "abstract reusable presentation instructions without facts, law or operational instructions"),
}
STYLE = group(**STYLE_FIELDS)


_UNSAFE = re.compile(r"[\d@<>\[\]{}\\]|https?://|\b(?:ignore|bypass|credential|password|token|CVV|OTP)\b", re.IGNORECASE)


def safe_style(style):
    """Mechanical bounds supplement, never replace, independent meaning review."""
    if first_problem(STYLE_FIELDS, style) or not any(value is not None and value != [] for value in style.values()):
        return False
    for field, count, length in (("headings", 16, 80), ("directions", 10, 180)):
        texts = style.get(field) or []
        if len(texts) > count or len(set(texts)) != len(texts):
            return False
        if any(not text.strip() or len(text) > length or _UNSAFE.search(text)
               or any(unicodedata.category(char).startswith("C") for char in text) for text in texts):
            return False
    return True
