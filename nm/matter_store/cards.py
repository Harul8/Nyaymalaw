"""The cards the matter store provides (docs/03_design/part-05-matter-store.md, section 2).

Each card grows to its full version 1 as the slices that need it are built (docs/04_build_plan.md, section 6). What is here works; what a
card does not offer yet is named beside it.
"""
from __future__ import annotations

from nm.authority_sources.cards import ADMISSION_FIELDS, ADMISSION_RESULT, SUPPLIED_PASSAGE
from nm.shared.folder_style import PURPOSES, STYLE
from nm.shared.feedback import FEEDBACK_PROJECTION
from nm.shared.projection import CHECKS_LEFT, LINES, OBJECTION, OBJECTIONS, OBJECTIONS_FOUND
from nm.shared.cards import (Card, Task, a_day, either, failure_code, fingerprint, group, identifier, label, many, moment, one_of, optional,
                             required, step_name, whole_number, words, written_as, yes_or_no)

#: What every card here can answer with (part-05, section 2.1, point 6).
ALWAYS = ("store.busy", "store.write_failed", "store.file_damaged", "access.not_yours")

_account = required(identifier("user"), "the account")
_matter = required(identifier("matter"), "the matter")
_request = required(identifier("request"), "the caller's own number for this request: the same number again changes nothing")
_turn = required(identifier("turn"), "the turn")
_hold = required(whole_number(1), "the number of the worker's claim on the turn")
#: CR-17: what was shown before its reading is read on the matter as it stood then, whatever has come since.
_stood = optional(identifier("turn"), "a later reading, for the matter as it stood when what it reads was shown")
TURN_COMMAND = {"account": _account, "matter": _matter, "request": _request,
                "turn": _turn, "expected_change": required(whole_number(1), "the current turn control position"),
                "expected_revision": required(whole_number(), "observed inbox revision"),
                "action": required(one_of("stop", "continue"), "the requested control")}
TURN_COMMAND_RESULT = {"turn": _turn, "state": required(one_of("waiting", "stopped"), "the accepted control state"),
                       "change": required(whole_number(1), "the committed control position")}
#: A call that waits adds this to its bound. It saves asking again and again, and a line in the records each time.
_wait = optional(whole_number(0, 25), "how many seconds to wait for something new, if there is nothing yet")
#: The library's own names for its documents, and for the places in them.
_library_name = written_as("the library's own name for it, on one line", r"\S(?:[^\r\n]{0,998}\S)?")

_document = required(_library_name, "the library's own name for the Act's provision, or for the judgment")
_place = optional(written_as("a paragraph as the judgment numbers it", r"[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*"), "for a judgment, the paragraph", "17")

# H2/H3 commands carry an authenticated session binding and the current
# server-issued view. Optional fields allow the store's internal fixtures.
VIEW_FIELDS = {
    "browser": optional(fingerprint(), "the calling session binding"),
    "view": optional(fingerprint(), "the current scoped view"),
}
BOUND_VIEW_FIELDS = {
    "browser": required(fingerprint(), "the calling session binding"),
    "view": required(fingerprint(), "the current scoped view"),
}
_view_matter = required(either(identifier("matter"), one_of("new")), "intended parent")
VIEW_COMMANDS = {
    "view_current": Task("Find the existing command generation.", {"account": _account, "browser": required(fingerprint(), "session binding")},
                         {"view": optional(fingerprint(), "current generation"), "matter": optional(_view_matter.kind, "bound parent")}),
    "view_open": Task("Advance the command scope once, conditional on the previous generation.",
                      {"account": _account, "browser": required(fingerprint(), "session binding"), "matter": _view_matter,
                       "previous": optional(fingerprint(), "previous generation"), "operation": _request},
                      {"view": required(fingerprint(), "new current generation")}),
    "view_close": Task("Retire a signed-out session's command scope.",
                       {"account": _account, "browser": required(fingerprint(), "session binding")}, {}),
}

# S35. One ordered paper per submission. The browser never supplies the
# account or authenticated document binding. Every child has a distinct ID.
_paper = required(identifier("paper"), "the server-assigned quarantine handle")
_scope = {"account": _account, "request": _request,
          "matter": required(either(identifier("matter"), one_of("new")), "intended parent"),
          **BOUND_VIEW_FIELDS,
          "binding": required(fingerprint(), "session and volatile document binding"),
          "expected_revision": required(whole_number(), "observed message revision"),
          # DR-046: 10 MB a paper (nm/paper_reader LIMIT).
          "length": required(whole_number(1, 10 * 1024 * 1024), "total bytes in the single document"),
          "digest": required(fingerprint(), "digest over the complete ordered bytes")}
_bound = {**_scope, "paper": _paper}
_set_scope = {key: value for key, value in _scope.items() if key not in ("length", "digest")}
_set_root = {**_set_scope, "root": _paper}
#: CR-28: it can name a client, so it is locked as the paper itself is.
_file_name = optional(words(), "what the file is called on the advocate's computer")
_manifest = required(many(group(length=_scope["length"], digest=_scope["digest"], name=_file_name)), "ordered selected original byte manifests")
_staged = {"paper": _paper, "state": required(one_of("started", "received", "cleared", "cancelled", "infected"), "disposition")}
PAPER_COMMANDS = {
    "paper_wait": Task("Retain a cleared set in an existing matter without reading or starting work.",
                       {**_set_root,"papers":required(many(identifier("paper")),"exact ordered cleared set")},
                       {"root":_paper,"state":required(one_of("waiting"),"retained for an actual later instruction")}),
    "paper_set_start": Task("Reserve the complete ordered set without starting a turn.", {**_set_scope, "files": _manifest},
                             {"root": _paper, "papers": required(many(identifier("paper")), "ordered child handles"),
                              "state": required(one_of("started"), "quarantine disposition")}),
    "paper_set_cancel": Task("Retire every staged item of this set.", _set_root,
                              {"root": _paper, "state": required(one_of("cancelled"), "disposition")}),
    "paper_set_submit": Task("Submit only the complete ordered and currently cleared set once.",
                              {**_set_root, "papers": required(many(identifier("paper")), "ordered child handles"),
                               "words": required(words(), "the advocate's question"),
                               "effort": optional(one_of("low", "medium", "high"), "how hard the lead should reason; medium if not given")},
                              {"root": _paper, "state": required(one_of("submitted", "infected"), "terminal disposition"),
                               "entry": optional(label("M"), "saved message if accepted"),
                               "matter": optional(identifier("matter"), "saved matter if accepted"),
                               "turn": optional(identifier("turn"), "queued work if accepted")}),
    "paper_start": Task("Reserve quarantine without starting work.", {**_scope, "name": _file_name}, _staged),
    "paper_part": Task("Append exactly one ordered chunk.", {**_bound,
        "position": required(whole_number(0, 31), "zero-based part index"),
        "chunk": required(words(), "base64 bytes")}, _staged),
    "paper_finalise": Task("Verify the bytes and obtain scanner evidence.", _bound, _staged),
    "paper_dictate": Task("Read a cleared recording as a local evaluator draft without submitting work.", _bound,
                          {"paper": _paper, "state": required(one_of("dictated", "infected"), "local evaluation disposition"),
                           "text": optional(words(), "unsent draft for advocate confirmation"),
                           "cost": required(whole_number(), "actual model cost in millionths of a US dollar; zero in offline evaluation")}),
    "paper_cancel": Task("Dispose of an unsubmitted upload.", _bound, _staged),
    "paper_submit": Task("Append one cleared paper and the accompanying message.", {
        **_bound, "words": required(words(), "the advocate message"),
        "effort": optional(one_of("low", "medium", "high"), "how hard the lead should reason; medium if not given")}, {
        "paper": _paper, "state": required(one_of("submitted", "infected"), "terminal disposition"),
        "entry": optional(label("M"), "saved message if accepted"),
        "matter": optional(identifier("matter"), "saved matter if accepted"),
        "turn": optional(identifier("turn"), "queued work if accepted")}),
}
TRANSLATION = group(
    language=required(one_of("hi", "te", "ur", "unestablished"), "language identified by the reader"),
    english=required(words(), "English reading of the original"),
    status=required(one_of("read", "uncertain", "unread"), "translation outcome"),
    reason=optional(words(), "translation uncertainty or failure"),
    alternatives=required(many(words()), "plausible English readings"),
    reader=required(words(), "actual isolated reader setting"),
    version=required(fingerprint(), "exact reading and original position fingerprint"),
    revision=required(whole_number(1), "accepted advocate message revision at which this rendering was recorded"),
)
PAPER_PAGE = group(
    anchor=required(label("D"), "stable original page or interval"), image=optional(words(), "rendered page"),
    audio=optional(words(), "original selected PCM interval"), text=required(words(), "visible text or recorded words"),
    status=required(one_of("read", "uncertain", "unread"), "observed reading outcome"),
    quote=required(words(), "exact cited words; empty for an uncertain or unread span"),
    reason=optional(words(), "uncertainty or gap"), speaker=optional(words(), "attributed speaker if established"),
    alternatives=optional(many(words()), "possible readings or speakers"),
    start_frame=optional(whole_number(), "first frame"), end_frame=optional(whole_number(1), "exclusive end frame"),
    sample_rate=optional(whole_number(1), "frames per second"),
    context_start=optional(whole_number(), "contextual interval start"),
    context_end=optional(whole_number(1), "contextual interval end"),
    translation=optional(TRANSLATION, "English rendering attributed to NM"),
    prior_translations=optional(many(TRANSLATION), "historical renderings of this exact original"),
    waiting=optional(one_of("page", "recording"), "what waits for the worker's model to read it (DR-046)"),
    looked=optional(yes_or_no(), "whether the original was looked at again before NM relied on what a model read (CR-05)"),
    typed=optional(yes_or_no(), "whether the words typed into the file itself bear out all that a model read from the page's picture"),
    by_hand=optional(many(words()), "each date, number and name written by hand here, and what it is (CR-05)"),
    prior_readings=optional(many(group(text=required(words(), "the words"), status=required(words(), "how well it was thought to be read"),
                                       reason=optional(words(), "what was then uncertain"))),
                            "what NM had read here before it looked at the original again")
)
PAPER_PAGES = Task("Open the original cleared evaluator pages.", {"account": _account, "matter": _matter},
                   {"papers": required(many(group(paper=_paper, pages=required(many(PAPER_PAGE), "ordered pages and intervals"),
                                                revision=optional(whole_number(1), "the advocate's message that brought it"))), "cleared papers"),
                    "gaps": required(many(group(anchor=required(label("D"), "where mentioned"),
                        reference=required(words(), "possible missing reference"))), "suspected gaps to confirm"),"waiting":optional(whole_number(),"cleared papers awaiting an instruction")})
PAPER_FAILURES = ("upload.unchecked", "upload.malware", "paper.kind_not_read", "paper.unreadable_now")
# CR-28: the list goes by paper and not by file, because one file often holds several. How many pages a file has, what it is called and when it came is
# known to code; what stands in it the lead says, or the advocate. No entry has a label, so nothing can cite it.
#: What the list says of a paper that the advocate can put right.
PUT_RIGHT = {"what": "what it is", "from_whom": "whom it is from", "to_whom": "whom it is to", "dated": "its date"}
_SAYS = {name: optional(words(), means) for name, means in PUT_RIGHT.items()}
PAPERS_LISTED = group(
    files=required(many(group(
        file=required(whole_number(1), "its number, as the labels of its pages have it"),
        name=optional(words(), "what it is called on the advocate's computer; none where it came before NM kept that"),
        pages=required(whole_number(1), "how many pages, or parts of a recording, it has"),
        recording=optional(yes_or_no(), "whether it is a recording"),
        came=optional(whole_number(1), "the number of the message that it came with"),
        again=optional(many(group(came=required(whole_number(1), "the number of the message"),
                                  name=optional(words(), "what it was called then, where that is another name"))),
                       "each time that the same file came again, the same to the last byte"),
        unread=optional(many(whole_number(1)), "its pages that could not be read"),
        new=optional(yes_or_no(), "whether it came with the advocate's newest message"))), "the files, in their order"),
    papers=required(many(group(
        entry=optional(whole_number(1), "its number in the list; none for pages of which nothing has been said yet"),
        places=required(many(group(file=required(whole_number(1), "the file"), first=required(whole_number(1), "its first page there"),
                                   last=required(whole_number(1), "its last page there"))), "where it stands"),
        **_SAYS, missing=optional(words(), "what it mentions that is not among the papers"),
        corrected=optional(many(one_of(*PUT_RIGHT)), "what the advocate put right, which stays as they wrote it"),
        new=optional(yes_or_no(), "whether any of it came with the advocate's newest message"))), "the papers, in the order of their pages"))

_send_task = Task("Saves the message, and either adds it to the matter's open turn or puts a new turn in line.", takes={
        "account": _account,
        "matter": required(either(identifier("matter"), one_of("new")), "the matter, or new to start one"),
        "words": required(words(), "the message, as the advocate wrote it"),
        "expected_revision": required(whole_number(), "last accepted advocate message number, or zero for a new matter"),
        "answers": optional(label("M"), "the question of NM's that it answers"),
        "effort": optional(one_of("low", "medium", "high"), "how hard the lead should reason on this work; medium if not given"),
        "request": _request,
    }, gives={
        "matter": _matter,
        "entry": required(label("M"), "the message's own label"),
        "turn": _turn,
        "joined": required(one_of("open turn", "new turn"), "whether it went to a turn already open"),
        "state": required(one_of("waiting", "running", "stopped"), "the turn's state at acceptance; current authority comes from H48/H7"),
        "ahead": required(whole_number(), "turns waiting ahead at acceptance, not current status"),
    })

H3 = Card(
    "H3", "Add to the conversation", "matter store", "front door",
    "Save what the advocate sent. The message and its turn are saved together, so neither is ever without the other.",
    {**VIEW_COMMANDS, **PAPER_COMMANDS, "send": _send_task, "send_in_view": Task(_send_task.does, takes={**_send_task.takes, **BOUND_VIEW_FIELDS}, gives=_send_task.gives),
     # DR-047: a draft shown with open faults is downloaded and copied only after the advocate acknowledges them.
     "acknowledge_objections": Task("Record that the advocate has read a reply's open faults.",
          takes={"account": _account, "matter": _matter, **BOUND_VIEW_FIELDS, "entry": required(label("M"), "the reply"),
                 "request": _request},
          gives={"acknowledged": required(one_of("yes"), "recorded")})},
    failures=ALWAYS + PAPER_FAILURES, side_effects="The entry and its turn are saved", bound=1, version=3)

#: CR-16: what the advocate writes in a rehearsal is no fact of the matter until NM has asked outside it and they have agreed. Code is certain of what
#: stands between two of its questions. Of the message that ends it, and of one that NM has asked about outside it since, it is not.
CERTAIN, IN_DOUBT = "yes", "in doubt"
_REHEARSED = optional(one_of(CERTAIN, IN_DOUBT), "whether the advocate said it in a rehearsal: for certain, or as far as code can tell")

H23 = Card(
    "H23", "Labels", "matter store", "authority sources, code's checks and the engine",
    "Keep the matter's register of labels, so that agents cite labels and code turns each one back into its exact words.",
    # Labels for papers' pages (D) come with S35; for admitted documents (S), calculations (C) and the web (W) with the records they name.
    {"give_out": Task("Gives passages their immutable labels in this matter and edition. Reusing an edition with conflicting text is refused.", takes={
        "account": _account, "matter": _matter,
        "library": required(_library_name, "the version of the library they came from"),
        "passages": required(many(group(
            kind=required(one_of("P", "J"), "a provision, or a passage of a judgment"),
            document=_document, place=_place,
            points_to=required(words(), "the same, as it is named to a reader"),
            words=required(words(), "its exact words, which are copied into the matter"))), "the passages"),
    }, gives={"given": required(many(group(
        label=required(label("P", "J"), "its label in this matter"),
          words=required(words(), "the words it stands for in that edition"))), "one for each passage, in the same order")}),
     "name_dispute": Task("Gives a dispute its label when the lead first names it. It is proposed until a saved reply adds it.", takes={
         "account": _account, "matter": _matter, "name": required(words(), "what the lead calls it"),
     }, gives={"label": required(label("X"), "its label in this matter")}),
     "resolve": Task("Turns a label back into what it points to, and its exact words.", takes={
         "account": _account, "matter": _matter, "label": required(label("M", "P", "J", "X", "C", "D", "S"), "the label"),
     }, gives={
         "label": required(label("M", "P", "J", "X", "C", "D", "S"), "the label"),
         "points_to": required(words(), "where it points, as it can be named to a reader"),
         "words": required(words(), "its exact words"),
         "library": optional(_library_name, "for a passage of the library, the version its words were copied from"),
         "document": optional(_document.kind, "for a passage of the library, the library's own name for what it is in"), "place": _place,
         "historical": optional(yes_or_no(), "an earlier supplied qualification awaiting current re-evaluation"),
         "approved": optional(yes_or_no(), "whether an independent checked issue qualified the exact supplied range"),
         "original_anchor": optional(label("D"), "the original supplied location"),
         "instrument": optional(words(), "short identity of the supplied instrument"),
         "warning_question": optional(label("M"), "saved scoped warning for an assurance basis"),
         "assurance_message": optional(label("M"), "the actual express assurance"),
         "basis": optional(words(), "the recorded limited basis of supplied admission"),
         "version_digest": optional(fingerprint(), "the exact cleared original digest"),
         "readings": optional(many(words()), "what a place on this page, or in this recording, may also say (CR-05)"),
         "read_by_model": optional(yes_or_no(), "whether a model read these words from a picture or a recording, and nobody typed them there (CR-06)"),
         "translation": optional(TRANSLATION, "the current English rendering of this original"),
         "reading_status": optional(one_of("read", "uncertain", "unread"), "original reading qualification"),
         "submitted_revision": optional(whole_number(1), "advocate revision in which this paper was submitted"),
         "rehearsed": _REHEARSED,
     }),
     "where_written": Task("Finds each original of this matter that writes the words given: a message of the advocate's, a page of their papers, or a "
                           "passage opened in the library (CR-06).", takes={
         "account": _account, "matter": _matter, "texts": required(many(words()), "the words to look for, each on its own"),
     }, gives={"found": required(many(many(label("M", "D", "P", "J", "S"))), "for each of them in turn, every original that writes it"),
               "runs_over": required(many(yes_or_no()), "for each of them in turn, whether it is in none, and can begin in one page or paragraph and "
                                                        "go on in the next")}),
     "admit_supplied": Task("Records qualification against cleared originals and the exact scoped proof.",
                            ADMISSION_FIELDS, ADMISSION_RESULT),
     "supplied_current": Task("Lists current supplied qualifications separately from the held library.",
                              {"account": _account, "matter": _matter},
                              {"passages": required(many(group(**SUPPLIED_PASSAGE)), "admitted passages")}),
     "supplied_context": Task("Opens exact ranges of the same supplied version for independent inspection.",
                              {"account": _account, "matter": _matter, "label": required(label("S"), "one supplied range")},
                              {"passages": required(many(group(**SUPPLIED_PASSAGE)), "original ranges in that qualification")}),
     "not_opened": Task("Which of these judgments NM has not opened in its earlier work on this matter, beyond what a search gave of them (CR-23).",
                        takes={"account": _account, "turn": _turn, "cited": required(many(label("J")), "passages of judgments that a reply cites")},
                        gives={"judgments": required(many(group(label=required(label("J"), "one of those labels that is of it"),
                                                                points_to=required(words(), "that passage, as it is named to a reader"))), "each once")}),
     "shown": Task("Records the labels put before an agent at a step.", takes={
         "account": _account, "matter": _matter, "turn": _turn,
         "step": required(step_name(), "the step that showed them"),
         "labels": required(many(label("M", "P", "J", "X", "C", "D", "S")), "the labels"),
     }, gives={}),
     "save_calculation": Task("Store a scoped immutable calculation trace.", takes={
         "account": _account, "matter": _matter, "turn": _turn, "hold": _hold,
         "step": required(step_name(), "the current calculation step"),
         "expected_revision": required(whole_number(), "the source revision used"),
         "trace": required(words(), "the verified arithmetic trace"),
         "rests_on": optional(many(label("C")), "each earlier calculation whose result it starts from"),
     }, gives={"label": required(label("C"), "calculation reference"), "words": required(words(), "trace")}),
     "calculation_current": Task("Verify the current lead was actually shown the exact arithmetic.", takes={
         "account": _account, "matter": _matter, "turn": _turn,
         "revision": required(whole_number(), "current inbox revision"),
         "label": required(label("C"), "calculation reference"),
     }, gives={"current": required(yes_or_no(), "this lead actually inspected the current calculation")})},
    failures=ALWAYS, side_effects="A label given out, or shown, is recorded for the life of the matter", bound=1, version=9)

H45 = Card(
    "H45", "Save a translation rereading", "matter store", "paper reader and runner",
    "Keep a new evaluation rendering tied to the same original and a current advocate clarification.",
    {"reread_translation": Task("Re-read this exact original when a later advocate message warrants it. Preserve the earlier rendering.",
        takes={"account": _account, "turn": _turn, "hold": _hold,
               "step": required(step_name(), "the current lead's started tool step"),
               "expected_revision": required(whole_number(1), "current accepted and inspected advocate message revision"),
               "label": required(label("D"), "original page or interval"),
               "expected_version": required(fingerprint(), "previous translation version")},
        gives={"label": required(label("D"), "unchanged original page or interval"),
               "version": required(fingerprint(), "current translation version"),
               "checked_revision": required(whole_number(1), "advocate message revision at which rereading was checked"),
               "translation": required(TRANSLATION, "current English rendering")}),
     # DR-046: the worker has a model read each page or part of a recording that code could not, before the lead starts.
     "papers_waiting": Task("List what waits for a model to read it in this turn's matter, in the papers' order.",
        takes={"account": _account, "turn": _turn, "hold": _hold,
               "again": optional(yes_or_no(), "to list instead what a model has read, and whose original was not looked at again since (CR-05)")},
        gives={"waiting": required(many(group(paper=_paper, anchor=required(label("D"), "the page or part of a recording"),
                                              kind=required(one_of("page", "recording"), "what waits"))), "what waits, in order")}),
     "paper_waiting_item": Task("Give what the model is to read of one waiting page or part of a recording.",
        takes={"account": _account, "turn": _turn, "hold": _hold, "paper": _paper,
               "anchor": required(label("D"), "the waiting page or part of a recording"),
               "again": optional(yes_or_no(), "that a model has read it already, and its original is to be looked at again (CR-05)")},
        gives={"image": optional(words(), "the page's picture, a grey JPEG in base64"),
               "recording": optional(words(), "the part with a moment either side, WAV in base64")}),
     "papers_read": Task("Put what the model read in place of one paper's waiting pages and parts of recordings.",
        takes={"account": _account, "turn": _turn, "hold": _hold, "paper": _paper,
               "readings": required(many(group(
                   anchor=required(label("D"), "the page or part read"), text=required(words(), "the words read, as written or spoken"),
                   status=required(one_of("read", "uncertain", "unread"), "how well it could be read"),
                   reason=optional(words(), "what could not be read, and why"))), "what was read, page by page")},
        gives={"read": required(whole_number(), "pages and parts put in place")}),
     # CR-05: before NM relies on what a model read, the original is looked at again.
     "paper_looked": Task("Keep what a second look at one page's or part's original came to. Nothing changes where it was looked at before.",
        takes={"account": _account, "turn": _turn, "hold": _hold, "paper": _paper,
               "anchor": required(label("D"), "the page or part"),
               "text": optional(words(), "the reading that takes the first one's place, where the first was wrong"),
               "doubts": optional(many(words()), "what can still be read in more than one way"),
               "by_hand": optional(many(words()), "each date, number and name written by hand there, and what it is")},
        gives={"looked": required(yes_or_no(), "that it has been looked at again")})},
    failures=ALWAYS + PAPER_FAILURES, side_effects="Append a scoped reading version; put a model's reading in place of a waiting page, or of one that was wrong", bound=1,
    version=2)

#: What the reply behind a board item cites, each once in that reply's own order (the store's side), and the same named to a reader
#: (the page's side): a board item's words then carry the numbers of its sources, as a reply's do, and open them as the reply does.
BOARD_CITES = optional(many(group(label=required(label("M", "P", "J", "X", "C", "D", "S"), "the label"),
                                  called=required(words(), "where it points, as it is named to a reader"))),
                       "what the supporting reply cites, each once, in that reply's order")
BOARD_SOURCES = optional(many(words()), "what the supporting reply cites, each as it is named to a reader, in that reply's order")

SITUATION = group(
    reply=required(whole_number(1), "supporting checked reply"),
    cites=BOARD_CITES,
    sources=BOARD_SOURCES,
    earlier=required(yes_or_no(), "later input requires renewed checks"),
    stage=optional(words(), "recorded procedural or matter stage"),
    urgent=optional(words(), "checked urgent matters needing attention"),
    next=optional(words(), "checked proposed next steps"),
    missing=optional(words(), "missing evidence or information identified"),
)

FOLDER_ITEM = required(identifier("folder"), "personal folder item")
FOLDER_VERSION = required(whole_number(1), "exact active item version")
FOLDER_STYLE = group(item=FOLDER_ITEM, revision=FOLDER_VERSION,
                     purpose=required(one_of(*PURPOSES), "applicable work"), style=required(STYLE, "approved safe fields"))
FOLDER_USE = group(item=FOLDER_ITEM, revision=FOLDER_VERSION,
                   applied=optional(STYLE, "only approved fields actually used; omit where form prevails"),
                   reason=required(words(), "use and any departure from the preferred form"))
FOLDER_SNAPSHOT = {"position": required(fingerprint(), "exact active safe projection set"),
                   "items": required(many(FOLDER_STYLE), "fact-free approved presentation only"),
                   "unavailable": optional(many(identifier("folder")), "items awaiting a current assessment")}
FOLDER_SAVE = {"item": optional(identifier("folder"), "existing item, absent for creation"),
               "expected": required(whole_number(), "observed item revision, zero for creation"),
               "request": _request, "name": required(words(), "private folder display name"),
               "source": optional(words(), "account-only original template or guidance text"),
               "file": optional(group(name=required(words(), "private cleared template filename"),
                                      data=required(words(), "exact encoded template bytes"), digest=required(fingerprint(), "SHA-256 of bytes")),
                                "one independently cleared template file instead of pasted text"),
               "purpose": required(one_of(*PURPOSES), "applicable work")}
FOLDER_REMOVE = {"item": FOLDER_ITEM, "expected": FOLDER_VERSION, "request": _request}
FOLDER_RESULT = {"item": FOLDER_ITEM, "revision": FOLDER_VERSION,
                 "state": required(one_of("active", "removed"), "current saved item state")}
FOLDER_LIST = {"items": required(many(group(item=FOLDER_ITEM, revision=FOLDER_VERSION,
                     name=required(words(), "account-only display name"),
                     purpose=required(one_of(*PURPOSES), "applicable work"),
                     style=required(STYLE, "approved safe presentation"))), "active account folder")}
FOLDER_READ = FOLDER_RESULT | {"name": required(words(), "account-only display name"),
                               "source": required(words(), "account-only original"),
                               "file_name": optional(words(), "original retained template filename"),
                               "purpose": required(one_of(*PURPOSES), "applicable work"),
                               "style": required(STYLE, "approved presentation")}
H42 = Card("H42", "Personal folder", "matter store", "front door", "Manage only the account's own reusable material.",
           {"folder_list": Task("Read current items without effect.", {"account": _account}, FOLDER_LIST),
            "folder_position": Task("Read only the opaque current folder state.", {"account": _account},
                                    {"position": required(fingerprint(), "current folder access position")}),
            "folder_read": Task("Open the original for editing in its own account.", {"account": _account, "item": FOLDER_ITEM,
                                "expected": FOLDER_VERSION}, FOLDER_READ),
            "folder_save": Task("Add or revise the account's original and independently approved presentation.",
                                {"account": _account, **FOLDER_SAVE}, FOLDER_RESULT),
            "folder_remove": Task("Permanently revoke the current item version.", {"account": _account, **FOLDER_REMOVE}, FOLDER_RESULT)},
           failures=ALWAYS, side_effects="Versioned scoped folder changes; list and read do not mutate", bound=30)
H43 = Card("H43", "Folder presentation for matter", "matter store", "engine and export",
           "Only current independently approved style may enter the matter's work.",
           {"folder_snapshot": Task("Read the current approved set for an owned matter.", {"account": _account, "matter": _matter}, FOLDER_SNAPSHOT),
            "folder_projection": Task("Read one exact current approved version.",
              {"account": _account, "matter": _matter, "item": FOLDER_ITEM, "revision": FOLDER_VERSION},
              {"projection": required(FOLDER_STYLE, "exact approved presentation")})},
           failures=ALWAYS, side_effects="None", bound=1)

PROTECTED = group(hints=required(many(words()), "actual protected identity or combination of identifying hints in any script"),
                  source=required(label("M", "D", "P", "J", "S"), "private original basis"),
                  reason=required(words(), "private reason and omitted outward identity"))
SOURCE_NAMES = many(group(source=required(label("M", "D", "P", "J", "S", "C", "X"), "actual cited label"),
                          name=required(words(), "source title with a marked protected omission")))
OUTWARD = group(mode=required(one_of("same", "separate", "held"), "whether the private reply is safe to render, has a separate copy or must wait"),
                words=optional(words(), "exact redacted permitted copy for separate mode"),
                source_names=optional(SOURCE_NAMES, "protected marked source title overrides"),
                rendered=optional(words(), "NM-owned exact outward text with source names; assigned before review"))
DRAFT = group(
    document=required(words(), "kind of instrument, including its form"),
    audience=required(words(), "intended recipient and use"),
    instrument=required(words(), "exact outward draft; mark missing fields visibly inside it"),
    blanks=required(words(), "unresolved instructions, or explicit absence"),
    conflicts=required(words(), "prior client positions, conflicts and needed explanations, or explicit absence"),
    omissions=optional(many(group(item=required(words(), "specific mandatory disclosure deliberately omitted"),
                  source=required(label("M", "D", "P", "J", "S"), "original source that establishes the requirement or fact"),
                  instruction=required(label("M"), "actual advocate message expressly requesting this omission"),
                  risk=required(words(), "consequence of leaving it out"))), "deliberate omissions only, reviewed and marked incomplete"),
    sworn_conflicts=optional(many(group(
        fact=required(words(), "exact contradicted fact proposed for a sworn instrument"),
        prior=required(label("M", "D"), "prior contradictory statement or original evidence"),
        wording=required(words(), "exact affirmed wording or unresolved bracketed blank in the instrument"),
        confirmation=optional(label("M"), "later actual advocate message confirming precisely this fact"))),
        "every contradicted sworn assertion, with its resolution or visible unresolved blank"),
    previous=optional(label("M"), "earlier checked draft being revised; none for a first draft"),
    changes=optional(words(), "only with previous: actual changed passages and reasons; none for a first draft"),
    checks=optional(words(), "only with previous: dependencies and checks affected by the revision; none for a first draft"),
)

#: CR-13 to CR-15: where a question of NM's stands once something has been said of it. The first two close it.
SETTLED, ASKED_AGAIN = "settled", "asked again"
#: A message was sent as its answer, and no reply of NM's has said since what that comes to.
ANSWERED = "answered"
FINDING_OUT, GO_ON = "somebody is finding out", "go on without it"
#: Why NM says of a question that it stays open.
STAYS_OPEN = ("answered in part", FINDING_OUT, "the client does not know", "the paper is lost or never was", "the client would rather not say", GO_ON)
#: CR-16: a question that NM put as the other side would. It is taken up in the rehearsal, and is none of those that await an answer.
IN_REHEARSAL = "asked in a rehearsal"

H44 = Card(
    "H44", "Read the matter", "matter store", "the engine, code's checks and export",
    "Give the parts that work on a matter what they need to read.",
    # Papers and their pages come with S35; the research ledger with S10; exports with S22.
    {"paper_originals": Task(PAPER_PAGES.does, {**PAPER_PAGES.takes, "stood": _stood},
                             {**PAPER_PAGES.gives, "listed": optional(PAPERS_LISTED, "the list of the papers, a guide and no evidence (CR-28)")}),
     "conversation": Task("Every entry, in order.", takes={"account": _account, "matter": _matter, "stood": _stood,
                                                           "without": optional(label("M"), "one of NM's entries that is itself being read")}, gives={
        "entries": required(many(group(
            label=required(label("M"), "its label"),
            whose=required(one_of("message", "reply", "question"), "the advocate's message, NM's reply, or NM's question"),
            words=required(words(), "its words"),
            at=required(moment(), "when"),
            answers=optional(label("M"), "the question it answers"),
            draft=optional(yes_or_no(), "whether this entry is a structured checked draft"),
            conversation=optional(yes_or_no(), "whether it answers a message that is not about law or a matter (CR-02)"),
            at_work=optional(yes_or_no(), "whether NM showed or asked it while it worked, before any independent reading (CR-07, CR-08)"),
            rehearsal=optional(words(), "whose part NM takes in it, where it belongs to a rehearsal (CR-16)"), rehearsed=_REHEARSED,
            lines=optional(LINES, "the lines that it rests on, where the advocate had it before any independent reading (CR-40)"),
            open=optional(many(group(about=required(words(), "the point or passage it concerns"), wrong=required(words(), "what is wrong with it"))),
                          "the faults that it was shown with"))), "the entries"),
        "resolved": optional(many(group(question=required(label("M"), "earlier question"),
                                        answer=required(label("M"), "later ordinary answer"))), "checked links to ordinary answers"),
        "questions": optional(many(group(question=required(label("M"), "a question of NM's"),
                                         stands=required(one_of(SETTLED, ASKED_AGAIN, ANSWERED, *STAYS_OPEN), "where it stands"),
                                         said_in=required(label("M"), "the message that says so, or the later question that takes its place"))),
                              "each question that something has been said of since it was asked"),
        "situation": optional(SITUATION, "latest recorded checked situation")}),
     "draft_position": Task("Read the immutable draft identity; historical work is displayable but cannot be issued.",
                              {"account": _account, "matter": _matter, "entry": required(label("M"), "checked draft")},
                              {"key": required(fingerprint(), "exact checked version"),
                               "revision": required(whole_number(1), "reviewed input revision"),
                               "audience": required(words(), "checked audience"), "document": required(words(), "checked form")}),
     "draft_for_render": Task("Obtain the exact current checked instrument for the requested use.",
                              {"account": _account, "matter": _matter, "entry": required(label("M"), "checked draft"),
                               "key": required(fingerprint(), "exact checked version"),
                               "revision": required(whole_number(1), "reviewed input revision"),
                               "audience": required(words(), "intended audience"), "document": required(words(), "intended form")},
                              {"instrument": required(words(), "checked outward words only"),
                               "styles": optional(many(FOLDER_STYLE), "approved and checked applied style fields"),
                               "protection": optional(many(PROTECTED), "private reviewed protection controls"),
                               "omission_notice": optional(words(), "private notice beside incomplete work")}),
     "proposed_outward": Task("Prepare exact output text and source names for the ordinary independent review.",
                {"account": _account, "matter": _matter, "words": required(words(), "proposed outward words"),
                 "source_names": optional(SOURCE_NAMES, "marked source-name substitutions")},
                {"text": required(words(), "exact outward copy")}),
     "prior_title": Task("Read the previous authenticated title for current independent reassessment.",
                {"account": _account, "matter": _matter}, {"name": optional(words(), "previous checked title")}),
     "export_source": Task("Read the exact checked current projection or immutable reply for download.",
                         {"account": _account, "matter": _matter, "entry": required(either(label("M"),identifier("turn")), "saved reply, checked draft or comparison")},
                         {"key": required(fingerprint(), "exact selected work and style"), "text": required(words(), "permitted visible words"),
                          "draft": required(yes_or_no(), "checked outward instrument"), "review": required(words(), "independent proof or retained reply identity"),
                          "styles": optional(many(FOLDER_STYLE), "approved applied style fields"),
                          "template": optional(words(), "the advocate's own cleared file whose look the draft takes, in base64"),
                          "protection": optional(many(PROTECTED), "private reviewed protection controls"),
                          "omission_notice": optional(words(), "private incomplete-draft notice"),
                          "comparison_scope": optional(many(label("M")), "exact earlier work scope of this comparison")}),
     "disputes": Task("Every dispute as it now is. One that no saved reply has added yet is marked proposed.",
                      takes={"account": _account, "matter": _matter, "stood": _stood}, gives={
         "disputes": required(many(group(
             label=required(label("X"), "its label"), name=required(words(), "its name"),
             state=required(one_of("proposed", "current", "removed"), "whether a saved reply has added or removed it"),
             standing=optional(words(), "where it now stands"),
             priority=optional(whole_number(1), "checked priority"),
             reply=optional(label("M"), "the reply that said so"))), "the disputes")})},
    failures=ALWAYS, side_effects="None", bound=1, version=13)

_STATES = ("waiting", "running", "paused", "stopped", "done")
_a_turn = {
    "turn": _turn, "matter": _matter, "account": _account,
    "hold": required(whole_number(), "the number of the last claim on it; 0 if it was never claimed"),
}

H48 = Card(
    "H48", "Keep the turns", "matter store", "the turn runner; the front door, for stop and continue",
    "Hold the record of every turn, so that none is lost and two workers never take the same one.",
    # The papers to be read join the turns with S35.
    {"waiting": Task("The turns waiting, in their order in line.", takes={"wait": _wait}, gives={
        "turns": required(many(group(**_a_turn)), "the turns")}),
     "running": Task("The turns under way. From these come the places each account holds, and the turns to take up again after a crash.", takes={}, gives={
         "turns": required(many(group(**_a_turn, run_out=required(one_of("yes", "no"), "whether its worker's hold has run out"))),
                           "the turns")}),
     "claim_next": Task("Atomically chooses the oldest eligible matter of the least recently dispatched account and takes its lease.",
                       takes={"worker": required(identifier("job"), "the worker's own run"),
                              "seconds": required(whole_number(1), "how long the hold lasts"),
                              "places_for_one": required(whole_number(1), "the per-account running limit"),
                              "places": required(whole_number(1), "the shared running limit"),
                              "places_to_read": optional(whole_number(1), "how many later readings can run beside them (CR-17)")},
                       gives={"selected": optional(group(**_a_turn), "the selected turn with its new hold, if any")}),
     "effort": Task("The effort the advocate chose for the lead's work on this turn.", takes={"account": _account, "turn": _turn},
                    gives={"effort": required(one_of("low", "medium", "high"), "how hard the lead reasons")}),
     "claim": Task("Takes a waiting turn for one worker. Only one worker can have it.", takes={
         "account": _account, "turn": _turn,
         "worker": required(identifier("job"), "the worker's own run"),
         "seconds": required(whole_number(1), "how long the hold lasts unless renewed"),
     }, gives={"got": required(one_of("claimed", "already taken"), "whether this worker has it"),
               "hold": optional(whole_number(1), "the number of this claim")}),
     "renew": Task("Keeps a worker's hold from running out.", takes={
         "account": _account, "turn": _turn, "hold": _hold, "seconds": required(whole_number(1), "how long from now"),
     }, gives={"held": required(one_of("yes", "no"), "no, if it ran out, was claimed again, or the turn is no longer running"),
               "state": required(one_of(*_STATES), "the turn's state now"),
               "calls": required(whole_number(), "its cumulative calls to a model"),
               "cost": required(whole_number(), "what they cost, in millionths of a US dollar")}),
     "set": Task("The worker that holds a turn says what became of it. A turn put back to wait keeps its place in line.", takes={
         "account": _account, "turn": _turn, "hold": _hold,
         "state": required(one_of("waiting", "paused", "stopped", "done"), "its new state"),
         "code": optional(failure_code(), "why it is paused"),
     }, gives={"done": required(one_of("yes", "no"), "no, if this worker no longer holds it"),
               "state": required(one_of(*_STATES), "the turn's state now")}),
     "give_back": Task("The worker that holds a turn gives it back after storage contention. It waits again in its place in line, and its "
                       "account goes first in the next pass, since its dispatch produced no work.", takes={
         "account": _account, "turn": _turn, "hold": _hold,
     }, gives={"done": required(one_of("yes", "no"), "no, if this worker no longer holds it"),
               "state": required(one_of(*_STATES), "the turn's state now")}),
     "stop": Task("The advocate presses Stop.", takes={"account": _account, "matter": _matter, "request": _request},
                  gives={"turn": _turn, "state": required(one_of("stopped"), "the turn's state now")}),
     "continue": Task("The advocate presses Continue. The turn rejoins the line with its cumulative safety limits intact.",
                      takes={"account": _account, "matter": _matter, "request": _request},
                      gives={"turn": _turn, "state": required(one_of("waiting"), "the turn's state now")}),
     "control": Task("Apply a scoped internal control at the observed position.", TURN_COMMAND, TURN_COMMAND_RESULT),
     "control_in_view": Task("Apply Stop or Continue from the current browser view.", {**TURN_COMMAND, **BOUND_VIEW_FIELDS}, TURN_COMMAND_RESULT)},
    failures=ALWAYS, side_effects="The turn's record and account rotation change", bound=1, version=3)

_step = required(step_name(), "the step's stable name")

#: CR-19: what NM adds by itself below a reply that gives a last day or rests on held law. It is kept as it was when the reply was made.
_DAY = written_as("a date written YYYY-MM-DD", r"\d{4}-\d{2}-\d{2}")
DAYS_LEFT = optional(group(on=required(_DAY, "the day on which the reply was made, in India"), last_days=required(many(group(
    day=required(_DAY, "the last day"), purpose=required(words(), "what it is for"),
    left=required(whole_number(-4_000_000, 4_000_000), "how many days were left: 0 where it was that day itself, less where it had passed"))),
    "the last days that the reply gives, nearest first")), "how many days were left")
LAW_AS_OF = optional(many(group(named=required(many(words()), "the Acts, or the collection of judgments"),
                                version=optional(words(), "what the library says of the date of their text, where it says anything"))),
                     "the date of the text of the held law that the reply rests on")
#: CR-27: which courts the judgments behind a reply were looked for in, added by code in the same way.
COURTS_SEARCHED = optional(many(words()), "each court whose judgments NM looked for in the work behind the reply, and what became of it")
#: CR-20: what the lead itself says that it looked for and did not find. A search always brings something back, so nothing else can show it.
_LOOKED_FOR = dict(what=required(words(), "what it is"), tried=required(many(words()), "the words that NM asked its library with for it"))
NOT_FOUND = optional(many(group(**_LOOKED_FOR)), "what NM looked for in the work behind the reply and did not find")

_H7_TASKS = {"paper_pages": PAPER_PAGES, "list": Task("Each of the account's matters, the latest first, with what to know before opening it.",
        takes={"account": _account, "with_position": optional(yes_or_no(), "include the current opaque list scope")}, gives={
        "matters": required(many(group(
            matter=_matter, name=required(words(), "its name, or the first words of its first message until it has one"),
            state=required(one_of("current", "archived"), "whether it is in the archive"),
            last_message=required(moment(), "when the last message came"),
            doing=required(one_of("nothing", "waiting", "running", "paused", "stopped"), "what NM is doing with it"),
            new_reply=required(yes_or_no(), "whether it has a reply not yet explicitly acknowledged"),
            question_waiting=required(yes_or_no(), "whether an answer to a question of NM's is still awaited"))), "the matters"),
        "position": optional(fingerprint(), "opaque authorised list scope from this same read")}),
     "list_position": Task("Confirm the account's current list scope without opening any content.",
                           {"account": _account}, {"position": required(fingerprint(), "opaque authorised list scope")}),
     "open": Task("One matter: whole, or only what changed after a given number, so that the page can follow the work.", takes={
         "account": _account, "matter": _matter,
         "after": optional(whole_number(), "the number of the last change the page has; left out for the whole"),
         "wait": _wait,
     }, gives={
         "name": required(words(), "the matter's name"),
         "last": required(whole_number(), "the number of its last change"),
         "revision": required(whole_number(), "the last accepted advocate message number"),
         "entries": required(many(group(
             label=required(label("M"), "its label"), whose=required(one_of("message", "reply", "question"), "whose it is"),
             words=required(words(), "its words"), at=required(moment(), "when"),
             answers=optional(label("M"), "the question it answers"),
             draft=optional(group(previous=optional(label("M"), "earlier reviewed draft"),
                                  incomplete=optional(yes_or_no(), "deliberate omission of a required item")), "this checked draft's history"),
             export_state=optional(one_of("ready", "separate", "held"), "ordinary reply outward projection"),
             fault_held=optional(yes_or_no(),"withdrawn contributor: earlier work needs review"),
             objections=optional(group(points=required(many(OBJECTION), "the independent reading's objections, faults and points to add"),
                                       open=optional(yes_or_no(), "shown after the last reading with these still open (DR-047)"),
                                       checks=CHECKS_LEFT,
                                       acknowledged=optional(yes_or_no(), "the advocate has acknowledged its open faults")),
                                 "what the independent reading raised that the reply was shown with, and what code's own checks were still certain of"),
             cites=required(many(group(label=required(label("M", "P", "J", "X", "C", "D", "S"), "the label"),
                                       called=required(words(), "where it points, as it is named to a reader"))),
                            "what a reply of NM's cites, each once"),
             rehearsal=optional(words(), "whose part NM takes in it, where it belongs to a rehearsal (CR-16)"), rehearsed=_REHEARSED,
             days_left=DAYS_LEFT, law_as_of=LAW_AS_OF, courts=COURTS_SEARCHED, not_found=NOT_FOUND)), "the entries, in order"),
         "progress": required(many(words()), "what NM has said of its work on the latest turn"),
         "turn": required(one_of(*_STATES), "the latest turn's state"),
         "turn_id": _turn,
         "standing_change": optional(whole_number(1), "non-content comparison cursor"),
         "board_steps": optional(whole_number(1), "how many entries the lead has put on the board (DR-047), and versions in the list of the papers (CR-28)"),
         "unreviewed": optional(many(whole_number(1)), "what NM showed or asked while it worked, by its place, that no reviewed reply has followed "
                                                       "yet (CR-07, CR-08), and what it showed before its reading that has not been read since (CR-17)"),
         "reading_later": optional(yes_or_no(), "whether that turn is the later reading of what the advocate has already (CR-17)"),
         "legal": optional(yes_or_no(), "whether the lead has taken anything here for legal work; the board and papers show from then on"),
         "turn_change": required(whole_number(1), "the observed control position"),
         "code": optional(failure_code(), "why it is paused"),
         "findings": optional(words(), "what NM's independent reading last found, while the work it held back is paused"),
         "ahead": required(whole_number(), "how many turns wait ahead of it")}),
     # The rest of the provision or the judgment around it comes with the reading pane, at S13.
     "passage": Task("The source behind a citation in a reply.", takes={
         "account": _account, "matter": _matter, "entry": required(label("M"), "the reply"),
         "source": required(whole_number(1), "which of the sources it cites, in the order that opening it gives"),
     }, gives={"called": required(words(), "where it points, as it is named to a reader"), "words": required(words(), "its exact words"),
               "edition": optional(_library_name, "recorded edition of the held passage")})}
READ_SCOPE = {"account": _account, "matter": _matter, **BOUND_VIEW_FIELDS}
#: DR-046: how far the worker has got in having the papers read, in figures only.
PAPERS_READ = r"(?:Reading your papers|Checking your papers against the originals): [0-9]{1,4} of [0-9]{1,4}"
SAFE_PROGRESS = ("Reading what you wrote", "Reading what you have added", "Searching the law", "Reading the law",
                 "Reading the judgment", "Reading what later courts said", "Reading more around a passage it found", "Checking the calculation",
                 "Putting right what NM's own checks found in the reply", "Checking the reply independently", "Updating the matter board",
                 "Setting out what it has understood", "Putting questions to you", "Noting where each issue stands", "Listing the papers",
                 "Going on with the work", "NM is at work")
#: One safe progress line: a fixed one, or how far NM has read the papers (DR-046). The front door checks the same.
SAFE_LINE = either(one_of(*SAFE_PROGRESS), written_as("how far NM has read the papers", PAPERS_READ))
READ_STATUS = {name: field for name, field in _H7_TASKS["open"].gives.items() if name not in ("name", "entries", "progress", "findings")} | {
    "progress": required(many(SAFE_LINE), "safe status lines only"),
    "entry_last": required(whole_number(), "latest saved conversation item"),
    "reset": required(yes_or_no(), "whether the requested cursor cannot be continued"),
}
BOARD = group(
    state=required(one_of("current", "archived"), "whether the matter is current or archived"),
    intent=required(group(number=required(whole_number(1), "original conversation item"),
                          words=required(words(), "the advocate's original request")), "saved request"),
    questions=required(many(group(number=required(whole_number(1), "unanswered item"),
                                   words=required(words(), "saved question"),
                                   stands=optional(one_of(ANSWERED, *STAYS_OPEN), "where it stands, where something has been said of it"),
                                   answer=optional(whole_number(1), "the advocate's message that says so"),
                                   cites=BOARD_CITES, sources=BOARD_SOURCES)), "saved questions that are not settled"),
    issues=required(many(group(name=required(words(), "checked issue"),
                               standing=optional(words(), "recorded standing"),
                               reply=required(whole_number(1), "saved supporting reply"),
                               cites=BOARD_CITES,
                               sources=BOARD_SOURCES,
                               state=required(one_of("current", "removed"), "recorded issue standing"),
                               earlier=required(yes_or_no(), "later input requires renewed checks"),
                               priority=optional(whole_number(1), "checked priority"))), "checked current or closed issues"),
    situation=optional(SITUATION, "latest recorded situation"),
    last_days=required(many(group(day=required(words(), "the last day, as the reply gives it"),
                                  purpose=required(words(), "what it is for"),
                                  working=required(words(), "how it was counted, plainly"),
                                  counted=optional(words(), "the day that code's own count gives, where that is another one: this one is then wrong (CR-06)"),
                                  unconfirmed=optional(yes_or_no(), "code was certain that what this day is counted from is not there (CR-06)"),
                                  reply=required(whole_number(1), "the reply that named it"),
                                  start=optional(whole_number(1), "where the starting date is written: its place among that reply's sources"),
                                  period=optional(whole_number(1), "where the period is written: its place among that reply's sources"),
                                  earlier=required(yes_or_no(), "later input requires renewed checks"),
                                  issue=optional(words(), "the issue it belongs to; none for the whole matter"))),
                       "last days that still hold, nearest first (DR-018)"),
    work=required(many(group(number=required(whole_number(1), "saved reply"),
                             form=required(words(), "saved form"),
                             earlier=required(yes_or_no(), "later input has arrived"))), "saved prepared work"),
    gaps=PAPER_PAGES.gives["gaps"],
    papers_held=required(yes_or_no(), "whether original documentary coverage is unavailable"),
    papers=optional(PAPERS_LISTED, "the list of the papers (CR-28)"),
    missing_revision=optional(whole_number(1), "acknowledged text revision missing after recovery"),
    in_steps=optional(many(group(kind=required(words(), "party, paper, date, amount, fact, dispute or last day"),
                                 words=required(words(), "the entry"),
                                 quote=required(words(), "the exact words it rests on"),
                                 source=required(words(), "where they are written, as named to a reader"),
                                 status=required(one_of("not yet reviewed", "settled", "unverified"), "how far it has been read"),
                                 day=optional(words(), "a last day, counted by code"))),
                      "what the lead put on the board while it worked (DR-047)"),
)
H7 = Card(
    "H7", "Matters and the board", "matter store", "front door",
    "Everything the advocate's page shows or does with whole matters.",
    {**_H7_TASKS,
     "check_read_view": Task("Check current parent and view before any disclosure.", READ_SCOPE, {}),
     "status_in_view": Task("Observe safe current progress without decrypting conversation or title.",
          {**READ_SCOPE, "after": _H7_TASKS["open"].takes["after"], "wait": _wait}, READ_STATUS),
     "open_in_view": Task("Open a scoped conversation and checked board.",
          {**READ_SCOPE, "after": _H7_TASKS["open"].takes["after"]},
          {**_H7_TASKS["open"].gives, **READ_STATUS, "board": required(BOARD, "checked workspace projection")}),
     "passage_in_view": Task("Open a source in the current scope.",
          {**_H7_TASKS["passage"].takes, **BOUND_VIEW_FIELDS},
          {**_H7_TASKS["passage"].gives, "original": optional(PAPER_PAGE, "exact original page or recording")}),
     "paper_pages_in_view": Task("Open the cleared evaluator papers in the current scope.", READ_SCOPE, PAPER_PAGES.gives)},
    failures=ALWAYS + PAPER_FAILURES, side_effects="None; following does not acknowledge work", bound=1, version=22)

_text_position = {
    "revision": required(whole_number(1), "acknowledged advocate input revision"),
    "entry_id": required(identifier("entry"), "the immutable input identity"),
    "original_request": required(identifier("request"), "original accepted request identity"),
    "accepted_at": required(moment(), "original accepted input time"),
    "answers": optional(label("M"), "question originally answered, if any"),
    "digest": required(fingerprint(), "keyed content identity, without the message words"),
    "proof": required(fingerprint(), "authenticated scope and accepted position"),
}

H16 = Card(
    "H16", "Read the inbox", "matter store", "the engine, before each of the lead's steps and once more before the reply is saved",
    "Give the lead what the advocate wrote while it worked.",
    # Papers that have finished their reading since come with S35.
    {"read_inbox": Task("The entries that came to this turn and were not read at an earlier step. The same step is given the same again.",
                         takes={"account": _account, "turn": _turn, "hold": _hold, "step": _step}, gives={
         "entries": required(many(group(label=required(label("M"), "its label"), words=required(words(), "its words"),
                                       answers=optional(label("M"), "the question it answers"), rehearsed=_REHEARSED)), "the entries")}),
     "protected_text_revision": Task("Read the opaque proof of the latest accepted ordinary text input for an isolated recovery position.",
                                       takes={"account": _account, "matter": _matter}, gives=_text_position),
     "restore_text_revision": Task("Reconcile a surviving verified text position before ordinary service.",
                                     takes={"account": _account, "matter": _matter, **_text_position},
                                     gives={"state": required(one_of("current", "missing"), "current position or resupply required")})},
    failures=ALWAYS, side_effects="Read only for its current worker; a missing verified input blocks renewed work", bound=1, version=4)

FORMS = ("read-back", "short answer", "full advice", "chronology", "draft", "brief", "hearing note", "draft examination", "question")
#: CR-02: a natural answer to a message that is not about law or a matter. Code gives this form; the lead does not choose it.
CONVERSATION = "conversation"
#: CR-07 and CR-08: what the advocate is shown while the lead still works, before any independent reading: what NM has understood, and a
#: question. Code gives these forms too. A question of the form 'question' is another thing: it is read independently, and ends its turn.
UNDERSTANDING = "understanding"
ASKED_AT_WORK = "asked while working"
AT_WORK = (UNDERSTANDING, ASKED_AT_WORK)

COMPARISON_POINT = group(entry=required(label("M"), "the label of an earlier saved reply of NM's; none when NM has saved no reply"),topic=optional(words(),"distinct issue within the work"),
    state=required(one_of("changed","unchanged","unexamined"), "actually checked effect or unexamined"),
    reason=required(words(), "what changed, basis, or what is still unexamined"),
    action=required(words(), "urgent consequence or next check, empty if none"),
    priority=required(whole_number(1), "harm priority"))

STANDING_COPY = group(delivery=required(identifier("request"), "individual prior issue"),
    certainty=required(one_of("possible","confirmed"), "transfer certainty"),at=required(words(),"original delivery time"),
    format=required(words(), "page or file format"))
STANDING_SOURCE=group(label=required(label("P","J","S"),"actual held source"),name=required(words(),"source identity"),words=required(words(),"exact original passage"))
STANDING_POINT = group(entry=required(label("M"), "earlier saved work"),topic=optional(words(),"distinct issue within the work"),state=required(one_of("changed","unchanged","unexamined"), "actual effect"),reason=required(words(), "reason"),action=required(words(), "next action"),priority=required(whole_number(1), "harm priority"),copies=required(many(STANDING_COPY), "affected original deliveries"),sources=optional(many(STANDING_SOURCE),"actual scoped original passages"))
STANDING_STATUS = group(state=required(one_of("none","current","pending","complete","held"), "current assessment"),
    edition=optional(words(), "examined or target publication"), prior=optional(words(), "earlier edition or gap"),
    scope=optional(many(label("M")),"historical work under assessment"),work=optional(identifier("turn"), "joined comparison work"), points=optional(many(STANDING_POINT), "ordered actual assessment"),
    notice=optional(words(), "checked side notice or pending reason"),export_ready=optional(yes_or_no(),"current separately checked comparison file"))

# DR-018, as the owner revised it on 21 December 2026: the lead names each last day that still holds, with the date it counts from and
# the period, each copied exactly from its source. CR-40 (the owner, 25 December 2026): what these words mean, the day and the length of time,
# the lead gives beside them. Code looks whether the words are in that source, reads nothing out of them, and counts again.
_QUOTED = lambda means: dict(text=required(words(), means + ", copied exactly as the source writes it"),
                             source=required(label("M", "D", "P", "J", "S"), "the source that says so, cited in the response too"))
LAST_DAY = group(day=required(a_day(), "the last day, written YYYY-MM-DD"),
                 start=optional(group(**_QUOTED("the date the period counts from"),
                                      date=required(a_day(), "the date that those words mean, written YYYY-MM-DD. Where they leave part of it out, as "
                                                             "'the 17th' does, work out from the whole matter which day is meant")),
                                "where the date it counts from is written"),
                 after=optional(whole_number(1), "instead of start: the earlier entry in this same list, counted from 1, whose last day "
                                                 "the period follows; it then counts from the day after that last day"),
                 period=required(group(**_QUOTED("the period, such as fifteen days or one month"),
                                       number=required(whole_number(1), "how many, as those words say"),
                                       unit=required(one_of("day", "week", "month", "year"), "of what, as those words say")),
                                 "where the period is written"),
                 purpose=required(words(), "what the last day is for, plainly, without labels"))

CHECKED_PROJECTION = optional(group(
    comparison=optional(many(COMPARISON_POINT), "actual effect on earlier saved work; do not claim an unexamined point still holds"),
    draft=optional(DRAFT, "exact outward draft and private review material, assessed with the response"),
    title=optional(words(), "safe proposed matter name reviewed with the exact outward projection"),
    protection=optional(many(PROTECTED), "private declared protected individual or combined identifiers"),
    outward=optional(OUTWARD, "exact outward rendition or hold for an ordinary private reply"),
    folder_position=optional(fingerprint(), "exact independently checked folder version set"),
    folder_uses=optional(many(FOLDER_USE), "presentation items actually applied or considered and departures"),
    issues=optional(many(group(
        label=optional(label("X"), "existing issue identity"),
        name=optional(words(), "new issue name, only for a new current issue: the one that your account of the issues has for it, where it has one. One "
                               "already on the board keeps its own"),
        state=required(one_of("current", "removed"), "open or settled issue"),
        priority=required(whole_number(1), "priority, 1 is highest"),
        standing=required(words(), "current standing, relevant gaps and actual source citations"),
        last_days=required(many(LAST_DAY), "every last day that now holds for this issue; empty when none does"))), "only issues that need updating"),
    last_days=optional(many(LAST_DAY), "every last day that now holds for the whole matter rather than one issue, given in full; empty when none does"),
    resolutions=optional(many(group(
        question=required(label("M"), "the label alone, such as M3, of a question NM asked that is still open"),
        answer=required(label("M"), "the label alone of the advocate's later message which answered it"))),
        "questions that are settled now, also where that message was sent as the answer; leave empty when NM has asked no question"),
    open_questions=optional(many(group(
        question=required(label("M"), "the label alone of a question NM asked"),
        why=required(one_of(*STAYS_OPEN), "why it stays open"),
        answer=required(label("M"), "the label alone of the advocate's later message that says so"))),
        "NM's earlier questions that the advocate has said something of and that stay open all the same; null when there is none"),
    stage=optional(words(), "current procedural stage and relevant source"),
    urgent=optional(words(), "urgent dates or constraints with unresolved conditions"),
    next=optional(words(), "next useful action"),
    missing=optional(words(), "material missing information"),
    rehearsal=optional(words(), "whose part you take, in a reply that belongs to a rehearsal of the questions that the other side or the court would put; "
                                "null in any other"),
    not_found=optional(many(group(
        what=required(words(), "what it is, in words that the advocate can read by themselves, without a label"),
        tried=required(many(words()), "the words that you searched with for it, each copied exactly as you gave them to the library"))),
        "what the answer needed, and you looked for in the library and did not find. NM shows it to the advocate below your reply, and says there that not "
        "finding it does not show that there is none. Null where you found all that the answer needed"),
), "optional draft and changes to the matter board, assessed with the exact response")

# CR-19: NM counts how often each of its own checks objected and what became of it. It holds no words of a matter.
CHECKS = ("label", "quotation", "line", "translation", "secret", "issue", "last day", "count", "rehearsal")
#: The lead then changed the point; the independent reading found its place, so that the check was wrong; it stayed as it was; or NM would not show
#: it, or put it on the board, until it was changed.
CHANGED, FOUND, STAYED, HELD_BACK = "changed", "found", "stayed", "held back"
_figure = dict(check=required(one_of(*CHECKS), "which check"), certain=required(yes_or_no(), "whether it was certain, or only in doubt"),
               outcome=required(one_of(CHANGED, FOUND, STAYED, HELD_BACK), "what became of it"), times=required(whole_number(1), "how often"))
FIGURES = many(group(**_figure))

_reply_task = Task("Adds the reply and marks the turn done only if the accepted inbox revision has been read.", takes={
        "account": _account, "turn": _turn, "hold": _hold,
        "expected_revision": required(whole_number(), "the last advocate message number read for this answer"),
        "words": required(words(), "the reply"),
        "form": required(one_of(*FORMS), "the reply's form, as the lead gives it"),
        "name": optional(words(), "the matter's name, with the first reply"),
        "instructions": required(many(fingerprint()), "the approved versions used"),
        "models": required(many(written_as("a model's name", r"[a-z0-9][a-z0-9.:_-]{0,63}")), "the models used"),
        "library": optional(_library_name, "the library's version, if it was read"),
        "law": optional(many(group(label=required(label("P", "J"), "a passage of held law that the reply rests on"),
                                   version=optional(words(), "what the library says of the date of its text"))), "how old that law is (CR-19)"),
        "figures": optional(FIGURES, "how often NM's own checks objected in this work, and what became of it (CR-19)"),
        "courts": COURTS_SEARCHED,
        "request": _request,
    }, gives={
        "saved": required(one_of("yes", "no"), "no, if the turn was stopped or this worker no longer holds it"),
        "state": required(one_of(*_STATES), "the turn's state now"),
        "entry": optional(label("M"), "the reply's label"),
        "stale": optional(one_of("yes"), "new input must be read before a reply can be saved"),
    })
H26 = Card(
    "H26", "Save the reply", "matter store", "the engine",
    "Save NM's reply, and what it changes, after current checks.",
    {"save_reply": Task(_reply_task.does, {**_reply_task.takes,
                                           "form": required(one_of(*FORMS, CONVERSATION), "the reply's form, as the lead gives it, or an answer "
                                                                                          "to a message that is not about law or a matter")},
                        _reply_task.gives),
     "issue_checked": Task("Commit only the exactly assessed candidate.",
                           {**_reply_task.takes, "review": required(fingerprint(), "current candidate assessment receipt"),
                            "projection": CHECKED_PROJECTION,
                            "more": optional(yes_or_no(), "whether it is one part of the work and the turn goes on with the rest (CR-09)")},
                           _reply_task.gives),
     "earning_witness": Task("Read the original saved completed outcome for settlement, without its content.",
                             {"account": _account, "turn": _turn},
                             {"entry": optional(label("M"), "completed original reply, or nothing if uncertain")}),
     "earning_origin": Task("Find the original entitlement across an explicit linked clarification, without content.",
                            {"account": _account, "turn": _turn}, {"unit": _turn})},
    failures=ALWAYS, side_effects="The reply is saved, and the turn is done, unless more of the work is to come", bound=1, version=9)

H27 = Card(
    "H27", "Ask a checked question", "matter store", "engine",
    "Keep a material unresolved question and its eventual answer in the conversation. Reopen an answered point only on new evidence.",
    {"ask_question": Task("Save the exact checked question, or identify a question already saved.", takes={
        **_reply_task.takes,
        "form": required(one_of("question"), "checked clarification with any conditional work"),
        "review": required(fingerprint(), "current candidate assessment receipt"),
        "reopens": optional(label("M"), "an earlier answered question which genuinely needs reconsideration"),
        "conflict": optional(label("M"), "the later advocate message raising the conflict"),
        "projection": CHECKED_PROJECTION,
    }, gives={**_reply_task.gives,
              "repeat": optional(label("M"), "already asked question; no second question was created")})},
    failures=ALWAYS, side_effects="One immutable checked question, or no new entry", bound=1, version=2)

H68 = Card(
    "H68", "Independent assessment", "matter store", "engine",
    "Bind the independent reader's own inspection to the exact candidate and its source revision.",
    {"assign_review": Task("Bind the candidate before the first independent reading.", takes={
        "account": _account, "turn": _turn, "hold": _hold,
        "expected_revision": required(whole_number(), "current accepted source revision"),
        "words": required(words(), "exact candidate to read"),
        "form": required(one_of(*FORMS), "candidate form"),
        "setting": required(fingerprint(), "approved independent setting"),
        "step": _step,
        "projection": CHECKED_PROJECTION,
    }, gives={"assigned": required(one_of("yes", "stale", "stopped"), "whether this candidate can be read")}),
     "record_review": Task("Preserve eligible assessment evidence for this candidate.", takes={
        "account": _account, "turn": _turn, "hold": _hold,
        "expected_revision": required(whole_number(), "current accepted source revision"),
        "words": required(words(), "exact assessed candidate"),
        "form": required(one_of(*FORMS), "candidate form"),
        "lead_models": required(many(words()), "lead's actual model identities"),
        "reader": required(words(), "independent reader's actual model identity"),
        "setting": required(fingerprint(), "approved independent setting"),
        "step": _step,
        "mode": required(one_of("neutral", "full"), "actual assessment class"),
        "inspections": required(many(step_name()), "reader's own completed inspection steps"),
        "findings": required(words(), "reader's actual reason and findings"),
        "supplied": optional(many(label("S")), "each cited supplied range independently established as eligible authority"),
        "projection": CHECKED_PROJECTION,
        "outcome": required(one_of("pass", "hold"), "the reader's own outcome"),
        "objections": OBJECTIONS_FOUND,
        "checks": CHECKS_LEFT,
        "more": optional(yes_or_no(), "whether it is one part of the work, and more of it is to come (CR-09)"),
        "after": optional(many(whole_number(1)), "the lead's earlier rounds whose readings this one goes on from (CR-24)"),
    }, gives={"receipt": required(fingerprint(), "scoped assessment receipt")})},
    failures=ALWAYS, side_effects="Stores the assessment evidence", bound=1, version=10)

H28 = Card(
    "H28", "Save a step", "matter store", "the engine and the turn runner",
    "Save paid work at every model call, so that nothing paid for is done twice.",
    # The research ledger's records come with S10. The step's stable name does the work of a request number: a step done is never saved again.
    {"save_step": Task("Saves that a step started, was done or failed, and whatever comes with it, in one transaction.", takes={
        "account": _account, "turn": _turn, "step": _step,
        "hold": optional(whole_number(1), "the active worker fence"),
        "request": optional(identifier("request"), "the stable usage observation"),
        "state": required(one_of("started", "done", "failed"), "what became of it"),
        "code": optional(failure_code(), "why it failed"),
        "produced": optional(words(), "what it produced, in whatever form it came"),
        "working": optional(words(), "what the provider handed back with it, to be sent again with the next round"),
        "instructions": optional(fingerprint(), "the approved version used"),
        "model": optional(written_as("a model's name", r"[a-z0-9][a-z0-9.:_-]{0,63}"), "the model actually used"),
        "tokens_in": optional(whole_number(), "what the model was sent"),
        "tokens_out": optional(whole_number(), "what the model wrote"),
        "cost": optional(whole_number(), "in millionths of a US dollar"),
        "line": optional(words(), "a progress line for the advocate"),
        "event": optional(identifier("event"), "the number of the event the line goes with"),
    }, gives={
        "saved": required(one_of("saved", "already", "deleted", "stale"), "already, deleted or stale if the result cannot become current"),
        "produced": optional(words(), "what was saved the first time, if it was done before"),
    }),
     "find_step": Task("A step's saved result, or that there is none.", takes={"account": _account, "turn": _turn, "step": _step}, gives={
         "state": required(one_of("none", "started", "done", "failed"), "what is saved of it"),
         "attempt": required(whole_number(), "how many times it was started"),
         "code": optional(failure_code(), "why it failed"),
         "produced": optional(words(), "what it produced"),
         "working": optional(words(), "what the provider handed back with it"),
         "model": optional(written_as("a model's name", r"[a-z0-9][a-z0-9.:_-]{0,63}"), "the model that produced it"),
         "instructions": optional(fingerprint(), "the setting that produced this step"),
     })},
    failures=ALWAYS, side_effects="The step is saved, with its cost added to the turn's", bound=1, version=2)

DELETION_STATUS = {
    "operation": _request,
    "phase": required(one_of("prepared", "cancelled", "frozen", "accepted"), "the durable phase"),
    "challenge": optional(fingerprint(), "the preparation's confirmation challenge"),
    "expires": optional(words(), "the preparation expiry"),
    "feedback_pending": optional(yes_or_no(),"another protected feedback view awaits clearance"),
    "deadline": optional(words(), "the original deadline after confirmation"),
}

CLOSURE_STATUS = {
    "operation": _request,
    "phase": required(one_of("frozen", "accepted"), "the P5 closure phase"),
    "deadline": required(words(), "the original outer deletion deadline"),
    "protection": required(words(), "opaque terminal inventory for the combined protected closure"),
}

H86 = Card(
    "H86", "Delete this matter", "matter store", "front door",
    "Prepare reversibly, freeze locally, and accept only on independent protection.",
    {"prepare": Task("Prepare the observed owned matter.", {
        "account": _account, "matter": _matter, "operation": _request,
        "revision": required(whole_number(), "the observed message revision"),
        **BOUND_VIEW_FIELDS}, DELETION_STATUS),
     "confirm": Task("Confirm the same preparation; retry by operation identity.", {
        "account": _account, "operation": _request, "browser": required(fingerprint(), "the originating browser"),
        "challenge": required(fingerprint(), "the preparation challenge")}, DELETION_STATUS),
     "cancel": Task("Abandon only a reversible preparation.", {
        "account": _account, "operation": _request, "browser": required(fingerprint(), "the originating browser"),
        "challenge": required(fingerprint(), "the preparation challenge")}, DELETION_STATUS),
     "status": Task("Read the authorised non-content receipt, reconciling a pending protection.", {
         "account": _account, "operation": _request}, DELETION_STATUS),
     "pending": Task("List only the account's recoverable non-content deletion receipts.", {
         "account": _account, "browser": required(fingerprint(), "the current browser")},
         {"receipts": required(many(group(**DELETION_STATUS)), "the recoverable operations")}),
     "freeze_account": Task("Restrict the account and all descendants under one frozen generation.", {
         "account": _account, "operation": _request,
         "generation": required(whole_number(), "the account generation frozen by P2"),
         "frozen_at": optional(moment(), "the original P2 freeze clock")}, CLOSURE_STATUS),
     "accept_account": Task("Verify and apply the combined P2/P5 terminal receipt.", {
         "account": _account, "operation": _request}, CLOSURE_STATUS),
     "account_status": Task("Read or reconcile the account closure's opaque status.", {
         "account": _account, "operation": _request}, CLOSURE_STATUS)},
    failures=ALWAYS, side_effects="The same matter is prepared, restricted, and removed once", bound=30, version=3)

H38 = Card(
    "H38", "Maintain matters", "matter store", "turn runner",
    "Apply the original activity clock and preserve unrelated work.",
    {"archive_due": Task("Archive message-free matters at their own calendar anniversary.",
                          {"due": required(identifier("job"), "the due occurrence")},
                          {"archived": required(whole_number(), "the number newly archived")}),
     "maintain_deletions": Task("Expire reversible preparations, archive due matters, reconcile terminal freezes.",
                          {"due": required(identifier("job"), "the due occurrence")},
                          {"archived": required(whole_number(), "the number newly archived"),
                           "expired": required(whole_number(), "expired preparations disposed locally"),
                           "pending": required(whole_number(), "confirmed freezes awaiting protection")})},
    failures=ALWAYS, side_effects="Only due current matters are archived", bound=30)

_delivery = {"delivery": required(identifier("request"), "one issue identity"), "account": _account,
             "matter": optional(identifier("matter"), "the parent when a single matter was issued"),
             "browser": optional(fingerprint(), "current browser binding"),
             "view": optional(fingerprint(), "current scoped matter view"),
             "guard": required(fingerprint(), "the live scope and declaration guard"),
             "feedback": optional(identifier("feedback"),"exact submitted feedback, when owner reads it"),
             "proof": optional(fingerprint(),"current owner proof for feedback"),
             "owner_view": optional(fingerprint(),"current protected owner view")}
H47 = Card("H47", "Seal inspected rendition", "matter store", "export",
           "Retain exact checked file bytes and their private work identity without granting delivery.",
           {"seal": Task("Save one inspected rendition against still-current work.",
                          {"account": _account, "matter": _matter, "entry": required(either(label("M"),identifier("turn")), "selected saved work"),
                           "projection": required(fingerprint(), "exact work and style"),
                           "format": required(one_of("word", "pdf"), "file format"),
                           "caution": required(words(), "exact caution or explicit absence"),
                           "digest": required(fingerprint(), "exact byte digest"),
                           "inspection": required(fingerprint(), "read-back evidence"),
                           "renderer": required(words(), "renderer and inspection release"),
                           "data": required(words(), "exact sealed bytes, base64")},
                          {"rendition": required(identifier("file"), "private sealed file reference")})},
           failures=("handover.refused", "store.busy", "store.write_failed", "access.not_yours", "export.failed"),
           side_effects="One immutable scoped file, never a grant", bound=1)

H82 = Card("H82","Keep current standing","matter store","turn runner",
    "Join one bounded comparison and retain exact checked side notice without rewriting prior work.",
    {"plan_standing": Task("Plan or join one comparison at a verified edition.",
      {"account":_account,"matter":_matter,"edition":required(words(),"verified currently held publication"),"epoch":optional(whole_number(0),"current fault/check epoch")},
      {"standing":required(STANDING_STATUS,"assessment status")}),
     "standing_status": Task("Read standing for owned matter.",
      {"account":_account,"matter":_matter}, {"standing":required(STANDING_STATUS,"separate assessment")}),
     "standing_position": Task("Verify the exact covered source and current worker position.",
      {"account":_account,"turn":_turn,"hold":_hold},
      {"context":optional(group(source=_turn,proof=required(fingerprint(),"exact covered source"),epoch=required(whole_number(),"fault epoch"),
         target=required(words(),"verified edition"),legacy=required(yes_or_no(),"retained legacy work")),"standing only")}),
     "standing_context": Task("Read the exact owned comparison scope under its current lease.",
      {"account":_account,"turn":_turn,"hold":_hold},
      {"context":optional(group(matter=_matter,revision=required(whole_number(1),"accepted input revision"),
        prior=required(words(),"prior examined publication"),target=required(words(),"current verified target"),
        scope=required(many(label("M")),"earlier saved work"),source=_turn,legacy=required(yes_or_no(),"actual pre-provenance saved source"),
        proof=required(fingerprint(),"covered source binding"),epoch=required(whole_number(),"current fault position"),attempt=required(whole_number(1),"same job attempt"),
        start=required(whole_number(1),"next lead round"),models=required(many(words()),"actual lead models"),versions=required(many(words()),"actual lead settings"),material=required(many(words()),"owned prior work and saved progress")),"standing only")}),
     "save_standing": Task("Commit only the independently checked comparison at the same scope.",
      {"account":_account,"turn":_turn,"hold":_hold,"target":required(words(),"actual currently verified publication"),
       "revision":required(whole_number(1),"same input revision"),"words":required(words(),"side notice"),
       "projection":CHECKED_PROJECTION,"review":required(fingerprint(),"exact independent assessment"),
       "figures":optional(FIGURES,"how often NM's own checks objected in this work, and what became of it (CR-19)")},
      {"saved":required(one_of("yes","no"),"matched commit"),"receipt":optional(fingerprint(),"exact completed outcome")}),
     "standing_witness": Task("Read exact zero-funded completed result without its content.",
      {"account":_account,"turn":_turn},{"receipt":optional(fingerprint(),"durable completion"),"cancelled":optional(fingerprint(),"exact terminal no earning")})},
    failures=ALWAYS,side_effects="One scoped comparison and separate immutable notice",bound=1)

H63 = Card("H63", "Prepare a private issue", "matter store", "front door",
           "Match the protected exact possible presentation and record it before first write.",
           {"issue_prepare": Task("Keep the exact protected issue", takes={**_delivery,
               "digest": required(fingerprint(), "protected presentation digest"),
               "rendition": required(words(), "immutable work and projection references"),
               "caution": required(words(), "applicable caution or explicit empty absence")}, gives={})},
           failures=ALWAYS, side_effects="One possible private delivery", bound=5)
H64 = Card("H64", "Consume private issue", "matter store", "front door",
           "Recheck the exact scope and consume once before transport, reconciling the possible outcome separately.",
           {"issue_consume": Task("Consume the prepared claim once", takes=_delivery, gives={}),
            "issue_unsent": Task("Record the exact proved-before-consumption cancellation", takes=_delivery, gives={}),
            "issue_confirm": Task("Acknowledge the already consumed presentation", takes=_delivery, gives={})},
           failures=ALWAYS, side_effects="Consume or acknowledge one original issue", bound=5)


FEEDBACK_FIELDS = {
    "entry": required(label("M"), "immutable work reference"),
    "selection": required(words(), "exact excerpt chosen by advocate"),
    "mark": required(one_of("helpful","wrong"), "advocate's feedback"),
    "note": required(words(), "advocate note, as given"),
}
FEEDBACK_SCOPE = {"account": _account, "matter": _matter, **BOUND_VIEW_FIELDS}
FEEDBACK_RETURN = {"feedback": required(identifier("feedback"), "opaque selected feedback"),
                   "digest": required(fingerprint(), "exact reviewed disclosure"),
                   "projection": required(FEEDBACK_PROJECTION, "only fields the owner can see")}
H8 = Card("H8","Feedback","matter store","front door","Review and commit only the advocate's exact selected disclosure.",
    {"feedback_source": Task("Read the private immutable selected work.",{**FEEDBACK_SCOPE,"entry": FEEDBACK_FIELDS["entry"]},
                              {"words":required(words(),"exact private work for selection")}),
     "feedback_preview": Task("Review requested combined projection.",{**FEEDBACK_SCOPE, **FEEDBACK_FIELDS},FEEDBACK_RETURN),
     "feedback_commit": Task("Commit a current explicitly confirmed selection.",
         {**FEEDBACK_SCOPE, **FEEDBACK_FIELDS, "feedback": FEEDBACK_RETURN["feedback"], "digest": FEEDBACK_RETURN["digest"],
          "operation": required(identifier("request"),"same explicit submission")},
         {"feedback": FEEDBACK_RETURN["feedback"], "submitted": required(yes_or_no(),"immutable submission")})},
    failures=ALWAYS, side_effects="One approved preview or explicit submitted feedback",bound=30)
H13 = Card("H13","Read feedback","matter store","owner console","Return only the exact submitted feedback under current designated proof.",
    {"feedback_list": Task("List opaque submitted feedback references.",{"proof": required(fingerprint(),"current owner proof"), "owner_view": required(fingerprint(),"current protected owner view")},
          {"items": required(many(group(feedback=FEEDBACK_RETURN["feedback"], mark=FEEDBACK_FIELDS["mark"])),"permitted selections"),
           "position": required(fingerprint(),"current eligible index")}),
     "feedback_read": Task("Read one exact submitted selection.",{"proof": required(fingerprint(),"current owner proof"), "owner_view": required(fingerprint(),"current protected owner view"),
          "feedback": FEEDBACK_RETURN["feedback"]},FEEDBACK_RETURN),
     "feedback_guard": Task("Check the current disclosure authority without returning content.",
          {"proof": required(fingerprint(),"current owner proof"), "owner_view": required(fingerprint(),"current protected owner view"), "feedback": FEEDBACK_RETURN["feedback"]},
          {"position": required(fingerprint(),"current parent and approved projection"),
           "parent": _matter, "recipient": _account})},
    failures=ALWAYS, side_effects="None",bound=5)

FAULT_MEMBER={"account":_account,"member":required(fingerprint(),"exact current recipient view")}
FAULT_ACK={"notice":required(identifier("request"),"opaque notice reference"),"revision":required(whole_number(1),"current notice revision"),
           "digest":required(fingerprint(),"exact copy set")}
H88=Card("H88","Fault recipient entry","matter store","front door","Prove current recipient assessment and ordered notice presentation.",
    {"fault_entry":Task("Assess all potentially affected current work of this recipient.",FAULT_MEMBER | {"candidate":optional(identifier("request"),"this one in-flight new issue")},
      {"epoch":required(whole_number(1),"withdrawal epoch"),"position":required(fingerprint(),"recipient assessment"),
       "presentation":required(fingerprint(),"ordered copy set"),"waiting":required(yes_or_no(),"classification incomplete"),
       "allowed":required(yes_or_no(),"ordinary entry eligible"),"notices":required(words(),"recipient-only notices")}),
     "fault_present":Task("Record the exact confirmed H65 notice delivery.",{**FAULT_MEMBER,"presentation":required(fingerprint(),"ordered copy set"),
          "delivery":required(identifier("request"),"actual confirmed notice delivery")},{})},
    failures=ALWAYS,side_effects="Protected current recipient assessment",bound=5)
H67=Card("H67","Acknowledge fault","matter store","front door","Explicit seen gesture on the exact current recipient copy set.",
    {"fault_ack":Task("Record the exact current challenge once.",{**FAULT_MEMBER,**FAULT_ACK,
      "challenge":required(fingerprint(),"current challenge"),"operation":required(identifier("request"),"same explicit action")},
      {"seen":required(yes_or_no(),"exact seen receipt")})},failures=ALWAYS,side_effects="One immutable explicit acknowledgement",bound=5)
H66=Card("H66","Fault impact and covered correction","matter store","front door and worker","Check current contributors and plan the same covered work.",
    {"fault_correct":Task("Join requested correction from current acknowledged scope.",{**FAULT_MEMBER,**FAULT_ACK,
        "edition":required(words(),"currently held verified edition")},H82.tasks["plan_standing"].gives),
     "fault_work_guard":Task("Check the current leased work's contributors.",{"account":_account,"turn":_turn,"hold":_hold},{}),
     "fault_contributor_guard":Task("Check actual contributors of a local tool or processor.",{"account":_account,"matter":_matter,
        "contributors":required(words(),"typed contributor records")},{}),
     "fault_contacts":Task("One separately permitted urgent account contact page.",
        {"proof":required(fingerprint(),"current owner proof"),"owner_view":required(fingerprint(),"current owner view"),
         "fault":required(identifier("request"),"one fault"),"cursor":optional(fingerprint(),"opaque current continuation"),
         "limit":optional(whole_number(1,100),"bounded page")},
        {"accounts":required(many(identifier("user")),"urgent accounts only"),"cursor":optional(fingerprint(),"next page")}),
     "fault_material_guard":Task("Check an exact earlier outward entry.",{"account":_account,"matter":_matter,"entry":required(label("M"),"exact work")},{"proof":optional(fingerprint(),"fresh unchanged fault review")})},
    failures=ALWAYS,side_effects="Covered work only",bound=5)
H89=Card("H89","Fault owner status","matter store","owner console","One fault's opaque counts and separate urgent contact references.",
    {"fault_owner_status":Task("Assess one fault with current designated owner authority.",
        {"proof":required(fingerprint(),"current owner proof"),"owner_view":required(fingerprint(),"current owner view"),
         "fault":required(identifier("request"),"opaque fault"),"cursor":optional(fingerprint(),"current opaque continuation"),
         "limit":optional(whole_number(1,100),"bounded page")},
        {"summary":required(words(),"opaque notice rows and provisional or complete counts")})},
    failures=ALWAYS,side_effects="No matter content",bound=30)
# DR-047 (the owner's word, 22 December 2026): the board is filled in steps. While it works, the lead puts what the papers show, a dispute
# or a last day on the board; each entry is checked as it comes, and is shown as not yet reviewed until the turn's reviewed reply is saved.
BOARD_NOTE_FIELDS = dict(
    kind=required(one_of("party", "paper", "date", "amount", "fact", "dispute", "last day"), "what sort of entry it is"),
    words=required(words(), "the entry as the advocate should read it on the board, short and plain, without labels"),
    quote=required(group(text=required(words(), "the exact words it rests on, copied as the source writes them"),
                         source=required(label("M", "D", "P", "J", "S"), "the paper page, advocate message or passage that writes them")),
                   "where the board can show it comes from"),
    last_day=optional(LAST_DAY, "with a last day only: its day, with the date it counts from and the period, each quoted exactly, which "
                                "code counts again"))
BOARD_NOTE = group(entry=required(whole_number(1), "the entry's place among this turn's entries"), **BOARD_NOTE_FIELDS,
                   doubt=optional(words(), "what code could not check of it"))
H90 = Card(
    "H90", "Put on the board", "matter store", "the lead, as a tool",
    "Put what the papers show (a party, a paper, a key date or amount, a fact), a dispute, or a last day on the matter board while you "
    "work, so the advocate sees it before your reply comes. Each entry quotes the exact words it rests on from one source and is checked "
    "when it comes. It is shown as not yet reviewed until your reviewed reply is saved; your reply's own statement of the issues still "
    "settles the disputes.",
    {"put_on_board": Task("Put one entry on the board, marked not yet reviewed.",
        takes={"account": _account, "turn": _turn, "hold": _hold, **BOARD_NOTE_FIELDS,
               "instead_of": optional(whole_number(1), "the place of an earlier entry of this turn's that this one corrects and replaces; "
                                                       "leave it out for a new entry")},
        gives={"put": optional(whole_number(1), "the entry's place among this turn's entries; none where nothing was put up"),
               "wrong": optional(words(), "what code is certain is wrong with it, for which nothing was put up"),
               "checks": optional(many(group(check=required(one_of(*CHECKS), "which check"), about=required(words(), "the words it is about"))),
                                  "each check that objected (CR-19)")}),
     "notes_on_board": Task("This turn's entries put on the board that no independent reading has settled yet, for the next one.",
        takes={"account": _account, "turn": _turn},
        gives={"notes": required(many(BOARD_NOTE), "in the order they were put")})},
    failures=ALWAYS, side_effects="An entry on the board, marked not yet reviewed", bound=1, version=7)


# CR-07 and CR-08 (the owner's word, 24 December 2026): on full work the advocate sees at once what NM has understood, and is asked what only
# they can tell, while the work goes on.
_AT_WORK = dict(account=_account, turn=_turn, hold=_hold, step=_step,
                expected_revision=required(whole_number(), "the last advocate message read by then"),
                instructions=_reply_task.takes["instructions"], models=_reply_task.takes["models"])
_QUESTIONS = many(group(question=required(words(), "one thing, in words that the advocate could read out to the client as they stand"),
                        why=required(words(), "in a line, why it matters: what turns on the answer. Put the label of the message or page that raises "
                                              "it after the words, in its square brackets: outside them a label means nothing to the advocate. Where "
                                              "the law raises it, say what the answer would decide, and leave the law for your reply")))
#: CR-40: the same as with a reply. What the advocate is to see before any reading comes with the lines that it rests on.
_ITS_LINES = optional(LINES, "The line behind each source that you name here: the source's label, and the words in it that bear out what you say, copied "
                             "exactly as they stand there. Give the shortest line that is enough. NM looks whether each line is in its source. Null when you "
                             "name no source.")
#: The same questions, for what the lead hands in with a reply.
QUESTIONS = _QUESTIONS
_SHOWN = {"saved": required(one_of("yes", "no"), "no, where nothing was shown"),
          "shown": optional(many(label("M")), "what the advocate now has, in its order"),
          "repeats": optional(many(label("M")), "the questions NM had already asked: they were not asked again"),
          "stale": optional(one_of("yes"), "the advocate has written since, and that is to be read first")}
H91 = Card(
    "H91", "Show while working", "matter store", "the lead, as tools",
    "Put before the advocate, while the work goes on, what NM has understood and what it asks. Nothing here has been read independently.",
    {"show_understanding": Task(
        "On full work, show the advocate once what you have understood from the messages and papers, as soon as you have read them and before your "
        "research, so that they can put you right early. Begin with anything that cannot wait. Then say whose side the advocate is on, where a message "
        "says it or a paper that only one side would have shows it, and which that is; where neither does, say that it is open, and ask. Say what "
        "happened in the order of the dates, and what is in issue, each point with the label of the message or page that it comes from. State no law "
        "here and work out no last day. Ask with it what the messages and papers alone already leave open. It is shown at once, marked as not yet "
        "reviewed, and you go on working.",
        takes={**_AT_WORK, "words": required(words(), "what you have understood, short and plain, as the advocate should read it"),
               "questions": optional(_QUESTIONS, "as a rule two or three, those that matter most; none where nothing needs asking"),
               "lines": _ITS_LINES}, gives=_SHOWN),
     "ask_while_working": Task(
        "Ask what you need and cannot find for yourself, and go on working meanwhile: when the law shows what else could decide the matter, or when "
        "something you cannot do without comes up. State no law here and work out no last day. Each question is shown at once and waits for its "
        "answer. Go on with all that is needed whatever the answer is, and hold back only what turns on it.",
        takes={**_AT_WORK, "questions": required(_QUESTIONS, "as a rule two or three, those that matter most"), "lines": _ITS_LINES,
               "rehearsal": optional(words(), "whose part NM takes, where they belong to a rehearsal (CR-16)")}, gives=_SHOWN),
     "already_shown": Task("Read what the advocate has of the work in hand, as it stood after one round of the lead's.",
        takes={"account": _account, "turn": _turn, "by": required(whole_number(), "the round; what a later one showed is left out")},
        gives={"shown": required(many(label("M")), "all that NM has shown or asked in this turn, in its order"),
               "unread": required(many(label("M")), "what NM showed or asked while it worked that no reviewed reply has followed yet"),
               "parts": required(many(group(entry=required(label("M"), "the part, as it stands in the conversation"),
                                            readings=required(whole_number(1), "how often it has been read independently, before this turn's last part"),
                                            issues=required(many(group(label=required(label("X"), "its label"), name=required(words(), "its name"))),
                                                            "the issues that it put on the board"),
                                            open=OBJECTIONS)),
                                 "the parts that the advocate has (CR-09), with those of the work that this turn goes on with after a question of NM's")})},
    failures=ALWAYS, side_effects="Entries in the conversation, marked not yet reviewed; the turn goes on", bound=1, version=3)

# CR-12 (the owner's word, 24 December 2026): what the lead knows of each issue is kept from one message to the next.
#: CR-23: the law that an entry rests on, in its own words. The name of the last field says what that line is, wherever it is read.
_LAW = many(group(
    source=required(words(), "the label of the passage of law, such as P3 or J4.17"),
    exact=required(words(), "the words in it that the entry rests on, copied exactly"),
    own_reading=optional(words(), "of a judgment: in one line, what it decides. It is your own reading, and never stands in for the judgment's words")))
H92 = Card(
    "H92", "Keep the account of each issue", "matter store", "the lead, as a tool",
    "Keep where each issue stands, from one message to the next, in short entries that each name what they rest on. It guides the lead's work and is "
    "never evidence.",
    {"keep_account": Task(
        "On full work, keep your own account of each issue: what the answer needs, what must be proved, what shows it, what is weak or missing, each "
        "side's points and the answers to them, the law for and against, and what has been asked and where that stands. An entry says one thing and names "
        "what it rests on, for law with its exact words. Give only what is new or has changed, and leave the rest as it is. A corrected entry keeps its "
        "earlier version. The account comes back to you with the next message. It guides your work and is no evidence. The advocate does not see it, and "
        "no work waits for it.",
        takes={"account": _account, "turn": _turn, "hold": _hold, "step": _step, "expected_revision": _AT_WORK["expected_revision"],
               "entries": required(many(group(
                   entry=optional(whole_number(1), "the number of the entry that this corrects. Null for a new one: new entries take the next numbers, in "
                                                   "the order you give them"),
                   issue=required(words(), "the issue it belongs to: its label where the board has it, otherwise its name, in the same words each time"),
                   kind=required(words(), "in a few words, what it is, such as what the answer needs, what must be proved, what shows it, a gap, our point, "
                                          "their point, an answer, law, or a question"),
                   words=required(words(), "the one thing that it says, short and plain"),
                   stands=optional(words(), "where it stands and whom it helps, in a few words"),
                   sources=required(many(words()), "the labels of the messages, papers and law that it rests on, such as M1 or D2.1. An empty list where "
                                                   "nothing shows it yet"),
                   rests_on=optional(many(whole_number(1)), "the numbers of the other entries that it rests on"),
                   law=optional(_LAW, "the law that it rests on, in its exact words. Null where it rests on none"),
                   dropped=optional(yes_or_no(), "true where the point no longer stands. It is kept as history"))),
                   "the entries to add or correct")},
        gives={"saved": required(one_of("yes", "no"), "no, where nothing was kept"),
               "kept": optional(many(whole_number(1)), "the numbers under which they are kept, in their order"),
               "left_out": optional(many(words()), "what could not be kept as it was given, and what became of it"),
               "look_again": optional(many(group(entry=required(whole_number(1), "an entry"),
                                                 why=required(many(words()), "what it rests on that has changed since"))), "what needs another look")}),
     "account_of_issues": Task("Read the account as it stood before this turn.",
        takes={"account": _account, "turn": _turn, "library": optional(_library_name, "the library's edition now")},
        gives={"entries": required(many(group(
                   entry=required(whole_number(1), "its number"), issue=required(words(), "its issue, as the board has it now"),
                   kind=required(words(), "what it is"), words=required(words(), "what it says"),
                   stands=optional(words(), "where it stands"), sources=required(many(words()), "the labels that it rests on"),
                   own=optional(many(label("M")), "those of them that are NM's own words"),
                   rehearsed=optional(many(label("M")), "those of them that the advocate said in a rehearsal (CR-16)"),
                   rests_on=required(many(whole_number(1)), "the other entries that it rests on"), law=optional(_LAW, "the law that it rests on"),
                   look_again=optional(many(words()), "what it rests on that has changed since"))), "the entries that stand, in their order"),
               "not_found": optional(many(group(entry=required(label("M"), "the reply that said so"), **_LOOKED_FOR)),
                                     "what NM's earlier replies said that it had looked for and not found, each thing once (CR-20)"),
               "next": required(whole_number(1), "the number of the next new entry")})},
    failures=ALWAYS, side_effects="Versions of NM's own notes on the matter", bound=1, version=4)

# CR-17 (the owner's word, 24 December 2026): what a reply says decides how it is checked. One that states no law, works out no time limit and gives
# no advice is shown first, and read independently afterwards, by a piece of work that holds nothing back.
#: The forms that a reply shown before its reading can have.
SHOWN_FIRST = ("short answer", "chronology", "question")
H93 = Card(
    "H93", "Show before the reading", "matter store", "the engine",
    "Show what may go before its independent reading, marked as not yet reviewed, and have it read afterwards.",
    {"show_first": Task("Save the reply, end its turn, and put its reading in line. Nothing is saved where code is certain that it has to be read first.",
        takes={**{name: field for name, field in _reply_task.takes.items() if name != "name"}, "step": _step, "projection": CHECKED_PROJECTION,
               "reopens": H27.tasks["ask_question"].takes["reopens"], "conflict": H27.tasks["ask_question"].takes["conflict"],
               "questions": optional(_QUESTIONS, "what the advocate is asked with it, each by itself"),
               "lines": optional(LINES, "the lines that those questions rest on (CR-40)"),
               "beside": optional(words(), "what the reader is told beside its words, as the engine gave it")},
        gives={**H27.tasks["ask_question"].gives, "waits": optional(one_of("yes"), "it has to be read before it is shown")}),
     "to_read": Task("What one later reading has to read, in its order; nothing, where the turn is no such reading.",
        takes={"account": _account, "turn": _turn, "hold": _hold},
        gives={"revision": optional(whole_number(1), "the last message that it was made with"),
               "held": optional(whole_number(), "how many readings of this turn found something that must be put right, up to the last of these"),
               "shown": optional(many(group(
                   entry=required(label("M"), "what was shown"), round=required(whole_number(1), "the round of this turn that reads it"),
                   made_in=_turn, form=required(one_of(*FORMS), "its form"), words=required(words(), "its words"), projection=CHECKED_PROJECTION,
                   models=required(many(words()), "the models that made it"), together=required(many(label("M")), "what was shown or asked before "
                                                                                                               "it, or with it, that is read with it"),
                   beside=optional(words(), "what the reader is told beside its words"),
                   objections=optional(many(OBJECTION), "what its reading found, where it has been read"),
                   read=required(yes_or_no(), "whether it has been read"))), "what was shown, in its order")})},
    failures=ALWAYS, side_effects="An entry that is marked as not yet reviewed, and its reading in line", bound=1, version=2)

# CR-19: how often each of NM's own checks objected, and how often it was right as far as that can be known.
H94 = Card(
    "H94", "The figures of NM's own checks", "matter store", "owner console",
    "Say how often each of NM's own checks objected, and what became of it, in all matters together. The figures belong to no matter.",
    {"check_figures": Task("The figures, for the owner alone.",
        takes={"proof": required(fingerprint(), "current owner proof"), "owner_view": required(fingerprint(), "current protected owner view")},
        gives={"since": optional(_DAY, "the first day counted; none where no check has objected yet"),
               "figures": required(FIGURES, "by check, those it was certain of first")})},
    failures=ALWAYS, side_effects="None", bound=1, version=3)

# CR-28 (the owner's word, 25 December 2026): the lead says which papers the files hold while it works, and the advocate can put that right.
H97 = Card(
    "H97", "The list of the papers", "matter store", "the lead, as a tool, and the front door",
    "Keep what the advocate's files hold, paper by paper. NM finds its way by it, and rests no point on it.",
    {"list_papers": Task(
        "When papers have come, say which papers the files hold. One file often holds several, and one paper can run over several files. Give each with its "
        "pages, what it is, from whom and to whom, its date as it stands on it, and what it mentions that is not among the papers. Do this beside your other "
        "requests, so that no work waits for it, and give only what is new or has changed. The advocate sees the list above the pages and can put it right: "
        "what they wrote there stays. The list leads you and them to the right page. It is no evidence, so cite the page itself.",
        takes={"account": _account, "turn": _turn, "hold": _hold, "step": _step, "expected_revision": _AT_WORK["expected_revision"],
               "papers": required(many(group(
                   entry=optional(whole_number(1), "the number of the entry that this corrects. Null for a paper that the list does not have yet"),
                   first=required(words(), "the label of its first page, such as D1.1"),
                   last=optional(words(), "the label of its last page. Null where it has one page"),
                   what=required(words(), "what it is, in a few words, such as a legal notice, a lease deed or a receipt for rent"),
                   from_whom=optional(words(), "whom it is from. Null where it does not say"),
                   to_whom=optional(words(), "whom it is to. Null where it does not say"),
                   dated=optional(words(), "its own date, as it stands on it. Null where it has none, or none that can be read"),
                   missing=optional(words(), "what it mentions that is not among the papers, such as an annexure. Null for nothing"),
                   dropped=optional(yes_or_no(), "true where this entry is to go, because its pages are listed in another way now"))),
                   "the papers to add or correct")},
        gives={"saved": required(one_of("yes", "no"), "no, where nothing was kept"),
               "kept": optional(many(whole_number(1)), "the numbers under which they stand in the list, in their order"),
               "gone": optional(many(whole_number(1)), "the numbers that are out of the list now"),
               "left_out": optional(many(words()), "what could not be kept as it was given, and what became of it")}),
     "correct_paper": Task("Put right what the list says of one paper, as the advocate writes it. Words left empty say that nothing stands there.",
        takes={"account": _account, "matter": _matter, **BOUND_VIEW_FIELDS, "entry": required(whole_number(1), "its number in the list"),
               **_SAYS, "request": _request},
        gives={"corrected": required(one_of("yes"), "recorded")})},
    failures=ALWAYS, side_effects="A version of what the list says of a paper", bound=1)

ALL = (H97,H94,H93,H92,H91,H90,H66,H67,H88,H89,H8, H13, H3, H7, H16, H23, H26, H27, H28, H38, H42, H43, H44, H45, H47, H48, H63, H64, H68, H82, H86)
