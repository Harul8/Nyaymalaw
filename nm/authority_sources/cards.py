"""The cards authority sources provides (docs/03_design/part-10-authority-sources.md, section 3). The engine gives both to the lead as tools, so
their purposes, and what their fields mean, are what the model reads. Each grows to its full version 1 as the slices that need it are built
(docs/04_build_plan.md, section 6)."""
from __future__ import annotations

from nm.shared.cards import Card, Task, group, identifier, label, many, one_of, optional, required, step_name, whole_number, words, yes_or_no, written_as

ACTS, JUDGMENTS = "Acts", "judgments"
COURTS = ("Supreme Court", "High Court")

_account = required(identifier("user"), "the account")
_matter = required(identifier("matter"), "the matter")
_passage = {
    "label": required(label("P", "J"), "its label in this matter"),
    "points_to": required(words(), "where it is from, as it is named to a reader"),
    "words": required(words(), "its words"),
    "version": optional(words(), "for a provision: of what date its text is, and whether it was in force then"),
}
SUPPLIED_PASSAGE = {
    **_passage,
    "label": required(label("S"), "the admitted passage in this matter"),
    "whole": optional(yes_or_no(), "whether these are all the exact words"),
}
ADMISSION_FIELDS = {
    "account": _account, "matter": _matter,
    "turn": required(identifier("turn"), "the current turn"),
    "hold": required(whole_number(1), "the worker's claim"),
    "step": required(step_name(), "the lead's current tool step"),
    "expected_revision": required(whole_number(), "the current accepted input"),
    "instrument": required(written_as("a short instrument name", r"\S[^\r\n]{0,199}"), "identify the exact instrument"),
    "ranges": required(many(group(anchor=required(label("D"), "the original page"),
                                   excerpt=optional(words(), "an exact unique substring if only part of the page qualifies"))),
                       "only the original locations containing the instrument, in order"),
    "basis": required(one_of("issuing site", "seal", "signature", "assurance"), "the basis for relying on this supplied copy"),
    "mark_anchor": optional(label("D"), "where a visible publication, seal or signature is observed"),
    "mark_words": optional(words(), "exact visible words identifying the publication, seal or signature"),
    "acknowledgement": optional(label("M"), "the advocate's explicit assurance answering the warning"),
}
ADMISSION_RESULT = {
    "passages": required(many(group(**SUPPLIED_PASSAGE)), "proposed exact supplied ranges for independent approval, empty if confirmation is needed"),
    "warning": optional(words(), "the warning to present verbatim in a checked question"),
    "confirmation": optional(words(), "the exact assurance the advocate may give in answer to that question"),
    "resolution": optional(group(question=required(label("M"), "the exact saved warning"),
                                 answer=required(label("M"), "the actual ordinary assurance message")),
                           "ordinary assurance whose checked question link must be recorded"),
}
H22 = Card(
    "H22", "Admit supplied law", "authority sources", "the engine, as a tool",
    "Qualify only the identified instrument in the advocate's supplied original pages. Choose the actual visible issuing publication, seal "
    "or signature, or obtain their explicit assurance after the warning. Select exact ranges, exclude ordinary evidence and private opinion. "
    "The result records the limited basis, never certifies authenticity. A replacement needs fresh admission.",
    {"admit": Task("Qualifies the selected original ranges or returns a warning awaiting the advocate's assurance.", ADMISSION_FIELDS, ADMISSION_RESULT)},
    failures=("access.not_yours", "store.busy", "store.write_failed", "store.file_damaged", "paper.unreadable_now", "upload.unchecked"),
    side_effects="Records the exact supplied version and limited admission basis through H23", bound=3, version=1)

H21 = Card("H21", "Web discovery", "authority sources", "engine",
           "External discovery is disabled. A current message does not grant a route.",
           {"web": Task("Refuse the unavailable service without processing a destination.",
                        {"account": _account, "matter": _matter, "turn": required(identifier("turn"), "current turn"),
                         "message": required(label("M"), "requesting input"),
                         "query": optional(words(), "proposed query"), "url": optional(words(), "proposed destination")}, {})},
           failures=("gateway.not_allowed",), side_effects="None", bound=1)

H19 = Card(
    "H19", "Search the library", "authority sources", "the engine, as a tool",
    "Find passages in the held library: Acts and rules, and judgments of the Supreme Court and of the High Court of Andhra Pradesh. Ask in "
    "plain words, as you would ask a librarian, and narrow it where that helps.",
    # Admitted documents join it with S16; the date on which the law must be in force, and pointers to later treatment, with S8 and S10.
    {"search": Task("Searches the library's stores by meaning and by words, as they are held.", takes={
        "account": _account, "matter": _matter,
        "looking_for": required(words(), "What you are looking for, in plain words.",
                                "notice to quit served by email, under a lease requiring notice in writing"),
        "kind": optional(one_of(ACTS, JUDGMENTS), "Only Acts and rules, or only judgments. Null for both."),
        "act": optional(words(), "Only within this Act, by its title. It does not narrow the judgments. Null for every Act."),
        "court": optional(one_of(*COURTS), "Only this court's judgments. Null for both courts."),
        "from_year": optional(whole_number(1800, 2100), "Only judgments of this year or later, or null."),
        "to_year": optional(whole_number(1800, 2100), "Only judgments of this year or earlier, or null."),
        "forum": optional(words(), "The forum in this inquiry, where its local authority matters."),
    }, gives={
        "acts": required(many(group(**_passage, whole=required(yes_or_no(), "whether these are all its words"))), "best first"),
        "judgments": required(many(group(**_passage, whole=required(yes_or_no(), "whether these are all its words"))), "best first"),
        "supplied": optional(many(group(**SUPPLIED_PASSAGE)), "separately listed admitted supplied passages"),
        "not_searched": required(many(words()), "what could not be searched, or not in both ways"),
        "library": required(words(), "the library's version"),
        "coverage": optional(many(group(collection=required(one_of(ACTS, JUDGMENTS), "which collection"),
                                         method=required(one_of("by meaning", "by words"), "which method"),
                                         status=required(one_of("hits", "empty", "failed", "partial", "missing"), "method outcome"),
                                         count=required(whole_number(), "distinct sources observed"))), "actual search coverage"),
        "about": optional(many(words()), "known coverage limitations"),
    })},
    failures=("library.unavailable", "access.not_yours", "store.busy", "store.write_failed", "store.file_damaged"),
    side_effects="Labels given out are recorded (H23)", bound=5, version=4)

H20 = Card(
    "H20", "Read exactly", "authority sources", "the engine, as a tool",
    "Read a source exactly and whole: a passage whose label you have, a provision you can name, or a judgment's paragraphs. Give the label; or "
    "the Act and the provision; or the judgment by the names of its parties.",
    # A page of an admitted document comes with S16. A judgment's full date, its later treatment and an old criminal section's successor come
    # with S8; the wording in force on a date, or that it is not held, with S10.
    {"read": Task("Opens a named source where only one held source fits what was given, or offers those that come near and chooses none.", takes={
        "account": _account, "matter": _matter,
        "label": optional(label("P", "J", "S"), "The label of a passage you have been given, or null.", "J4.17"),
        "act": optional(words(), "The Act's title, or null.", "Transfer of Property Act, 1882"),
        "provision": optional(words(), "With an Act: one provision; ask for each provision with its own request.", "section 106"),
        "judgment": optional(words(), "The judgment, by its parties' names, or null.", "Satyabrata Ghose v. Mugneeram Bangur"),
        "paragraph": optional(words(), "With a judgment: the paragraph, or null to begin at its beginning.", "17"),
        "around": optional(whole_number(), "How many paragraphs, or sections, to read before it and after it as well. Null for none.", 2),
    }, gives={
        "passages": required(many(group(**{**_passage, "label": required(label("P", "J", "S"), "its label")})), "what was read, in its own order"),
        "near": required(many(words()), "if nothing was opened: the full titles of what fits or comes near, the closest first"),
        "about": required(many(words()), "what the library holds about it and what it does not, and what of the name given did not fit or was not checked"),
        "library": required(words(), "the library's version"),
        "historical": optional(yes_or_no(), "only a copied historical source, unavailable for fresh attribution"),
    })},
    failures=H19.failures, side_effects="Labels given out are recorded (H23)", bound=2, version=3)
