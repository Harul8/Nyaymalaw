"""The cards authority sources provides (docs/03_design/part-10-authority-sources.md, section 3). The engine gives both to the lead as tools, so
their purposes, and what their fields mean, are what the model reads. Each grows to its full version 1 as the slices that need it are built
(docs/04_build_plan.md, section 6)."""
from __future__ import annotations

from typing import Any

from nm.authority_sources.courts import STATES
from nm.shared.cards import Card, Task, group, identifier, label, many, one_of, optional, required, step_name, whole_number, words, yes_or_no, written_as

ACTS, JUDGMENTS = "Acts", "judgments"
#: How much of a passage a place on a page of results shows.
IN_FULL, A_FEW_LINES, ONE_LINE, IN_FRONT = "in full", "a few lines", "one line", "in front of the reader already"
#: How a later paragraph was found: by what the library says that it cites, or by the names of the parties, which another judgment can have too.
BY_LINK, BY_NAMES = "the library's link", "the parties' names"
#: What became of a court whose judgments were asked for.
SEARCHED, NONE_OF_THESE_YEARS, NOT_HELD, FAILED = "searched", "none of these years", "not held", "failed"
#: Why one of several things has no page: it could not be taken up as it was asked, the library could not be read for it, or the time was up (CR-20).
REFUSED, NOT_REACHED = "refused", "not reached"
#: What holds of every search, and is said once.
HOLDINGS = "Holdings are incomplete. A completed search with no hits does not establish the absence of law."

_account = required(identifier("user"), "the account")
_matter = required(identifier("matter"), "the matter")
_passage = {
    "label": required(label("P", "J"), "its label in this matter"),
    "points_to": required(words(), "where it is from, as it is named to a reader"),
    "words": required(words(), "its words"),
    "version": optional(words(), "for a provision: of what date its text is, and whether it was in force then"),
}
_PLACE = {
    **_passage,
    "whole": required(yes_or_no(), "whether these are all its words"),
    "shown": optional(one_of(IN_FULL, A_FEW_LINES, ONE_LINE, IN_FRONT), "how much of it the page shows"),
}
_CITED = {
    "cited_by": optional(whole_number(), "how many held judgments cite this one"),
    "cited_last": optional(whole_number(), "the year of the latest of them"),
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

_ANOTHER_STATE = many(group(state=required(one_of(*STATES), "The State."), why=required(words(), "The reason.")))
#: A page of results for one thing that was looked for.
_A_PAGE = {
    "acts": required(many(group(**_PLACE)), "best first"),
    "cited": optional(many(group(**_PLACE)), "provisions that the judgments found cite, beside those above"),
    "judgments": required(many(group(**_PLACE, part=optional(words(), "whose judgments this part of the page has"),
                                     persuades=optional(yes_or_no(), "whether its court only persuades here"), **_CITED)), "part by part, and in each the best first"),
    "courts": optional(many(group(
        court=required(words(), "the court, as NM's table of courts names it"),
        state=required(one_of(SEARCHED, NONE_OF_THESE_YEARS, NOT_HELD, FAILED), "what became of it"),
        persuades=required(yes_or_no(), "whether it only persuades here"),
        first=optional(whole_number(), "the first year of what was searched, or of what is held where nothing was"), last=optional(whole_number(), "the last year of it"),
        held_to=optional(whole_number(), "the last year of what is held"), when=optional(words(), "since when, or until when, it serves the State"))),
        "each court whose judgments were asked for"),
    "page": optional(whole_number(1), "which page this is"),
    "more": optional(yes_or_no(), "whether another page of this search would bring more"),
    "not_searched": required(many(words()), "what could not be searched, or not in both ways"),
    "coverage": optional(many(group(collection=required(one_of(ACTS, JUDGMENTS), "which collection"),
                                     method=required(one_of("by meaning", "by words"), "which method"),
                                     status=required(one_of("hits", "empty", "failed", "partial", "missing"), "method outcome"),
                                     count=required(whole_number(), "distinct sources observed"))), "actual search coverage"),
    "about": optional(many(words()), "known coverage limitations"),
    "not_done": optional(group(
        why=required(one_of(REFUSED, FAILED, NOT_REACHED), "why there is no page for it, though there is one for something else that was asked with it"),
        field=optional(words(), "of what was refused: the field"), problem=optional(words(), "what is wrong with it"),
        remedy=optional(words(), "what to ask instead"), near=optional(many(words()), "the full titles of what comes near it")), "that nothing was looked for here"),
}


def each_thing(asked: dict[str, Any]) -> list[dict[str, Any]]:
    """What one request looks for, each thing as a request of its own (CR-20). The States of the forum hold for each that names none itself."""
    first, *more = ({name: value for name, value in one.items() if name != "also" and value not in (None, [])} for one in (asked, *(asked.get("also") or ())))
    states = {"states": first["states"]} if "states" in first else {}
    return [first, *(states | one for one in more)]


H19 = Card(
    "H19", "Search the library", "authority sources", "the engine, as a tool",
    "Find passages in the held library: Acts and rules, and judgments. A search for judgments always goes through those of the Supreme Court and, at "
    "the same time, those of the High Courts of the States you name. On a point that matters ask in three ways at once: the rule that would decide it, "
    "as a court would state it, the opposite rule, and the plain question. Narrow it where that helps.",
    # Admitted documents join it with S16; the date on which the law must be in force, and pointers to later treatment, with S8 and S10.
    {"search": Task("Searches the library's stores by meaning and by words, as they are held.", takes={
        "account": _account, "matter": _matter,
        "looking_for": required(words(), "What you are looking for: a rule, as a court would state it, or a question.",
                                "A notice to quit sent by email is a notice in writing under the lease."),
        "kind": optional(one_of(ACTS, JUDGMENTS), "Only Acts and rules, or only judgments. Null for both."),
        "act": optional(words(), "Only within this Act, by its title. It does not narrow the judgments. Null for every Act."),
        "states": optional(many(one_of(*STATES)), "The State of the forum, or each State that it can be, for the judgments of its own High Court, past and "
                                                  "present. Null while it is not known."),
        "other_states": optional(_ANOTHER_STATE,
                                 "Another State, whose High Court only persuades here. Name one only where the courts that bind the forum are silent or divided "
                                 "on a point that matters, where the other side relies on that court, or where the advocate asks. Null otherwise."),
        "from_year": optional(whole_number(1800, 2100), "Only judgments of this year or later, or null."),
        "to_year": optional(whole_number(1800, 2100), "Only judgments of this year or earlier, or null."),
        "page": optional(whole_number(1), "A later page of the same search, with all else as you asked it before: 2, then 3. Null for the first."),
        "also": optional(many(group(
            looking_for=required(words(), "What you are looking for, in the same way."),
            kind=optional(one_of(ACTS, JUDGMENTS), "As above, for this one alone. Null for both."),
            act=optional(words(), "As above, for this one alone. Null for every Act."),
            states=optional(many(one_of(*STATES)), "Null for the States named above."),
            other_states=optional(_ANOTHER_STATE, "As above, for this one alone, or null."),
            from_year=optional(whole_number(1800, 2100), "As above, for this one alone, or null."),
            to_year=optional(whole_number(1800, 2100), "As above, for this one alone, or null."),
            page=optional(whole_number(1), "As above, for this one alone. Null for the first."))),
            "Whatever else you need to find now, each with a page of its own in the same answer. Ask for all of it at once. What two of them bring up is given "
            "in full once. Null for nothing else."),
        "has": optional(many(label("P", "J")), "code's own: the passages that the reader has in full in front of it"),
    }, gives={
        # What is looked for first has its page here, and each further thing one in `also`, in the order in which they were asked for (CR-20).
        **_A_PAGE,
        "also": optional(many(group(**_A_PAGE)), "a page for each further thing"),
        "supplied": optional(many(group(**SUPPLIED_PASSAGE)), "separately listed admitted supplied passages"),
        "library": required(words(), "the library's version"),
    })},
    failures=("library.unavailable", "access.not_yours", "store.busy", "store.write_failed", "store.file_damaged"),
    side_effects="Labels given out are recorded (H23)", bound=5, version=7)

H20 = Card(
    "H20", "Read exactly", "authority sources", "the engine, as a tool",
    "Read a source exactly: a passage whose label you have, a provision you can name, or a judgment: one paragraph, a stretch of them, or all of it "
    "in one request. Give the label; or the Act and the provision; or the judgment by the names of its parties.",
    # A page of an admitted document comes with S16. An old criminal section's successor comes with S8; the wording in force on a date, or that it
    # is not held, with S10.
    {"read": Task("Opens a named source where only one held source fits what was given, or offers those that come near and chooses none.", takes={
        "account": _account, "matter": _matter,
        "label": optional(label("P", "J", "S"), "The label of a passage you have been given, or null.", "J4.17"),
        "act": optional(words(), "The Act's title, or null.", "Transfer of Property Act, 1882"),
        "provision": optional(words(), "With an Act: one provision; ask for each provision with its own request.", "section 106"),
        "judgment": optional(words(), "The judgment, by its parties' names, or null.", "Satyabrata Ghose v. Mugneeram Bangur"),
        "paragraph": optional(words(), "With a judgment: the paragraph, or null to begin at its beginning.", "17"),
        "around": optional(whole_number(), "How many paragraphs, or sections, to read before it and after it as well. Null for none.", 2),
        "until": optional(words(), "With a judgment: the last paragraph of a stretch, which begins at paragraph or label. Null for no stretch.", "24"),
        "whole": optional(yes_or_no(), "With a judgment: true to read all of it."),
        "part": optional(whole_number(1), "Where a judgment comes in parts: which of them. Null for the first.", 2),
        "has": optional(many(label("P", "J")), "code's own: the passages that the reader has in full in front of it"),
    }, gives={
        "passages": required(many(group(**{**_passage, "label": required(label("P", "J", "S"), "its label")})), "what was read, in its own order"),
        "opening": optional(group(**_PLACE), "of a judgment: the first passage of its opening, where it is not among what was read"),
        "title": optional(words(), "of a judgment that was read whole or by a stretch: its full title"),
        "part": optional(whole_number(1), "which part of that this is"), "parts": optional(whole_number(1), "how many parts it comes in"),
        "near": required(many(words()), "if nothing was opened: the full titles of what fits or comes near, the closest first"),
        "about": required(many(words()), "what the library holds about it and what it does not, and what of the name given did not fit or was not checked"),
        "library": required(words(), "the library's version"),
        "historical": optional(yes_or_no(), "only a copied historical source, unavailable for fresh attribution"),
    })},
    failures=H19.failures, side_effects="Labels given out are recorded (H23)", bound=2, version=5)

H95 = Card(
    "H95", "What later courts said", "authority sources", "the engine, as a tool",
    "Read what later courts said of one judgment, in their own words. NM gives the held paragraphs that cite it or name its parties: the ten that come "
    "nearest to overruling it, doubting it, referring its question to a larger bench or limiting it, and the latest. Most later paragraphs only follow "
    "a judgment, so read what each says and judge for yourself what it does to this one.",
    {"later": Task("Gathers the later paragraphs and puts them in order. It does not say what a later court made of the judgment.", takes={
        "account": _account, "matter": _matter,
        "label": optional(label("J"), "The label of any passage of the judgment, or null.", "J4.17"),
        "judgment": optional(words(), "The judgment, by its parties' names, or null.", "Satyabrata Ghose v. Mugneeram Bangur"),
    }, gives={
        "judgment": optional(words(), "the judgment that was asked about, by its full title"),
        **_CITED,
        "since": optional(whole_number(), "its own year: nothing earlier is later treatment"),
        "found": optional(group(passages=required(whole_number(), "how many held passages cite it or name its parties"),
                                judgments=required(whole_number(), "of how many judgments")), "all that was found, of which only some is given"),
        "passages": required(many(group(**_passage, whole=required(yes_or_no(), "whether these are all its words"),
                                        by=required(one_of(BY_LINK, BY_NAMES), "how it was found"),
                                        latest=required(yes_or_no(), "whether it is the one of the latest year, or the nearest of those"))),
                             "the nearest first, and the latest after them where it is not among them"),
        "latest_first": optional(yes_or_no(), "whether the latest come first instead, because the nearest could not be searched for"),
        "looked_through": optional(many(group(court=required(words(), "the court, as NM's table of courts names it, or as the library files it"),
                                              first=required(whole_number(), "the first year of what was looked through"),
                                              last=required(whole_number(), "the last year of it"))), "each court of which later judgments are held"),
        "near": required(many(words()), "if no judgment was found by that name: the full titles of those that come near, the closest first"),
        "about": required(many(words()), "what of the name given did not fit or was not checked"),
        "not_searched": required(many(words()), "what could not be searched"),
        "library": required(words(), "the library's version"),
    })},
    failures=H19.failures, side_effects="Labels given out are recorded (H23)", bound=5, version=1)
