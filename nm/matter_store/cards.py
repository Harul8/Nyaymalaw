"""The cards the matter store provides (docs/03_design/part-05-matter-store.md, section 2).

Each card grows to its full version 1 as the slices that need it are built (docs/04_build_plan.md, section 6). What is here works; what a
card does not offer yet is named beside it.
"""
from __future__ import annotations

from nm.shared.cards import (Card, Task, either, failure_code, fingerprint, group, identifier, label, many, moment, one_of, optional,
                             required, step_name, whole_number, words, written_as, yes_or_no)

#: What every card here can answer with (part-05, section 2.1, point 6).
ALWAYS = ("store.busy", "store.write_failed", "store.file_damaged", "access.not_yours")

_account = required(identifier("user"), "the account")
_matter = required(identifier("matter"), "the matter")
_request = required(identifier("request"), "the caller's own number for this request: the same number again changes nothing")
_turn = required(identifier("turn"), "the turn")
_hold = required(whole_number(1), "the number of the worker's claim on the turn")
#: A call that waits adds this to its bound. It saves asking again and again, and a line in the records each time.
_wait = optional(whole_number(0, 25), "how many seconds to wait for something new, if there is nothing yet")
#: The library's own names for its documents, and for the places in them.
_library_name = written_as("the library's own name for it, on one line", r"\S(?:[^\r\n]{0,998}\S)?")

_document = required(_library_name, "the library's own name for the Act's provision, or for the judgment")
_place = optional(written_as("a paragraph as the judgment numbers it", r"[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*"), "for a judgment, the paragraph", "17")

# S35. One ordered paper per submission. The browser never supplies the
# account or authenticated document binding. Every child has a distinct ID.
_paper = required(identifier("paper"), "the server-assigned quarantine handle")
_scope = {"account": _account, "request": _request,
          "matter": required(either(identifier("matter"), one_of("new")), "intended parent"),
          "binding": required(fingerprint(), "session and volatile document binding"),
          "expected_revision": required(whole_number(), "observed message revision"),
          "length": required(whole_number(1, 65536), "total bytes in the single document"),
          "digest": required(fingerprint(), "digest over the complete ordered bytes")}
_bound = {**_scope, "paper": _paper}
_staged = {"paper": _paper, "state": required(one_of("started", "received", "cleared", "cancelled", "infected"), "disposition")}
PAPER_COMMANDS = {
    "paper_start": Task("Reserve quarantine without starting work.", _scope, _staged),
    "paper_part": Task("Append exactly one ordered chunk.", {**_bound,
        "position": required(whole_number(0, 31), "zero-based part index"),
        "chunk": required(words(), "base64 bytes")}, _staged),
    "paper_finalise": Task("Verify the bytes and obtain scanner evidence.", _bound, _staged),
    "paper_cancel": Task("Dispose of an unsubmitted upload.", _bound, _staged),
    "paper_submit": Task("Append one cleared paper and the accompanying message.", {
        **_bound, "words": required(words(), "the advocate message")}, {
        "paper": _paper, "state": required(one_of("submitted", "infected"), "terminal disposition"),
        "entry": optional(label("M"), "saved message if accepted"),
        "matter": optional(identifier("matter"), "saved matter if accepted"),
        "turn": optional(identifier("turn"), "queued work if accepted")}),
}
PAPER_PAGES = Task("Open the original cleared evaluator pages.", {"account": _account, "matter": _matter},
                   {"papers": required(many(group(paper=_paper, pages=required(many(group(
                       anchor=required(label("D"), "stable original page"), image=required(words(), "rendered page"), text=required(words(), "visible text"),
                       quote=required(words(), "exact cited words"))), "ordered pages"))), "cleared papers")})
PAPER_FAILURES = ("upload.unchecked", "upload.malware", "paper.kind_not_read", "paper.unreadable_now")

H3 = Card(
    "H3", "Add to the conversation", "matter store", "front door",
    "Save what the advocate sent. The message and its turn are saved together, so neither is ever without the other.",
    {**PAPER_COMMANDS, "send": Task("Saves the message, and either adds it to the matter's open turn or puts a new turn in line.", takes={
        "account": _account,
        "matter": required(either(identifier("matter"), one_of("new")), "the matter, or new to start one"),
        "words": required(words(), "the message, as the advocate wrote it"),
        "expected_revision": required(whole_number(), "last accepted advocate message number, or zero for a new matter"),
        "answers": optional(label("M"), "the question of NM's that it answers"),
        "request": _request,
    }, gives={
        "matter": _matter,
        "entry": required(label("M"), "the message's own label"),
        "turn": _turn,
        "joined": required(one_of("open turn", "new turn"), "whether it went to a turn already open"),
        "state": required(one_of("waiting", "running", "stopped"), "the turn's state at acceptance; current authority comes from H48/H7"),
        "ahead": required(whole_number(), "turns waiting ahead at acceptance, not current status"),
    })},
    failures=ALWAYS + PAPER_FAILURES, side_effects="The entry and its turn are saved", bound=1, version=2)

H23 = Card(
    "H23", "Labels", "matter store", "authority sources, code's checks and the engine",
    "Keep the matter's register of labels, so that agents cite labels and code turns each one back into its exact words.",
    # Labels for papers' pages (D) come with S35; for admitted documents (S), calculations (C) and the web (W) with the records they name.
    {"give_out": Task("Gives passages of the held library their labels in this matter. A passage has the same one each time.", takes={
        "account": _account, "matter": _matter,
        "library": required(_library_name, "the version of the library they came from"),
        "passages": required(many(group(
            kind=required(one_of("P", "J"), "a provision, or a passage of a judgment"),
            document=_document, place=_place,
            points_to=required(words(), "the same, as it is named to a reader"),
            words=required(words(), "its exact words, which are copied into the matter"))), "the passages"),
    }, gives={"given": required(many(group(
        label=required(label("P", "J"), "its label in this matter"),
        words=required(words(), "the words it stands for: the ones copied the first time"))), "one for each passage, in the same order")}),
     "name_dispute": Task("Gives a dispute its label when the lead first names it. It is proposed until a saved reply adds it.", takes={
         "account": _account, "matter": _matter, "name": required(words(), "what the lead calls it"),
     }, gives={"label": required(label("X"), "its label in this matter")}),
     "resolve": Task("Turns a label back into what it points to, and its exact words.", takes={
         "account": _account, "matter": _matter, "label": required(label("M", "P", "J", "X"), "the label"),
     }, gives={
         "label": required(label("M", "P", "J", "X"), "the label"),
         "points_to": required(words(), "where it points, as it can be named to a reader"),
         "words": required(words(), "its exact words"),
         "library": optional(_library_name, "for a passage of the library, the version its words were copied from"),
         "document": optional(_document.kind, "for a passage of the library, the library's own name for what it is in"), "place": _place,
     }),
     "shown": Task("Records the labels put before an agent at a step.", takes={
         "account": _account, "matter": _matter, "turn": _turn,
         "step": required(step_name(), "the step that showed them"),
         "labels": required(many(label("M", "P", "J", "X")), "the labels"),
     }, gives={})},
    failures=ALWAYS, side_effects="A label given out, or shown, is recorded for the life of the matter", bound=1)

H44 = Card(
    "H44", "Read the matter", "matter store", "the engine, code's checks and export",
    "Give the parts that work on a matter what they need to read.",
    # Papers and their pages come with S35; the research ledger with S10; exports with S22.
    {"conversation": Task("Every entry, in order.", takes={"account": _account, "matter": _matter}, gives={
        "entries": required(many(group(
            label=required(label("M"), "its label"),
            whose=required(one_of("message", "reply", "question"), "the advocate's message, NM's reply, or NM's question"),
            words=required(words(), "its words"),
            at=required(moment(), "when"),
            answers=optional(label("M"), "the question it answers"))), "the entries")}),
     "disputes": Task("Every dispute as it now is. One that no saved reply has added yet is marked proposed.",
                      takes={"account": _account, "matter": _matter}, gives={
         "disputes": required(many(group(
             label=required(label("X"), "its label"), name=required(words(), "its name"),
             state=required(one_of("proposed", "current", "removed"), "whether a saved reply has added or removed it"),
             standing=optional(words(), "where it now stands"),
             reply=optional(label("M"), "the reply that said so"))), "the disputes")})},
    failures=ALWAYS, side_effects="None", bound=1)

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
               "calls": required(whole_number(), "its calls to a model since the last Continue"),
               "cost": required(whole_number(), "what they cost, in millionths of a US dollar")}),
     "set": Task("The worker that holds a turn says what became of it. A turn put back to wait keeps its place in line.", takes={
         "account": _account, "turn": _turn, "hold": _hold,
         "state": required(one_of("waiting", "paused", "stopped", "done"), "its new state"),
         "code": optional(failure_code(), "why it is paused"),
     }, gives={"done": required(one_of("yes", "no"), "no, if this worker no longer holds it"),
               "state": required(one_of(*_STATES), "the turn's state now")}),
     "stop": Task("The advocate presses Stop.", takes={"account": _account, "matter": _matter, "request": _request},
                  gives={"turn": _turn, "state": required(one_of("stopped"), "the turn's state now")}),
     "continue": Task("The advocate presses Continue. The turn joins the line now, and its safety stops start again from zero.",
                      takes={"account": _account, "matter": _matter, "request": _request},
                      gives={"turn": _turn, "state": required(one_of("waiting"), "the turn's state now")})},
    failures=ALWAYS, side_effects="The turn's record changes", bound=1)

_step = required(step_name(), "the step's stable name")

H7 = Card(
    "H7", "Matters and the board", "matter store", "front door",
    "Everything the advocate's page shows or does with whole matters.",
    # The board comes with S11; renaming, deleting and the archive with S18.
    {"paper_pages": PAPER_PAGES, "list": Task("Each of the account's matters, the latest first, with what to know before opening it.", takes={"account": _account}, gives={
        "matters": required(many(group(
            matter=_matter, name=required(words(), "its name, or the first words of its first message until it has one"),
            state=required(one_of("current", "archived"), "whether it is in the archive"),
            last_message=required(moment(), "when the last message came"),
            doing=required(one_of("nothing", "waiting", "running", "paused", "stopped"), "what NM is doing with it"),
            new_reply=required(yes_or_no(), "whether it has a reply not yet explicitly acknowledged"),
            question_waiting=required(yes_or_no(), "whether a question of NM's has no answer yet"))), "the matters")}),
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
             cites=required(many(group(label=required(label("M", "P", "J", "X"), "the label"),
                                       called=required(words(), "where it points, as it is named to a reader"))),
                            "what a reply of NM's cites, each once"))), "the entries, in order"),
         "progress": required(many(words()), "what NM has said of its work on the latest turn"),
         "turn": required(one_of(*_STATES), "the latest turn's state"),
         "code": optional(failure_code(), "why it is paused"),
         "ahead": required(whole_number(), "how many turns wait ahead of it")}),
     # The rest of the provision or the judgment around it comes with the reading pane, at S13.
     "passage": Task("The source behind a citation in a reply.", takes={
         "account": _account, "matter": _matter, "entry": required(label("M"), "the reply"),
         "source": required(whole_number(1), "which of the sources it cites, in the order that opening it gives"),
     }, gives={"called": required(words(), "where it points, as it is named to a reader"), "words": required(words(), "its exact words")})},
    failures=ALWAYS + PAPER_FAILURES, side_effects="None; following does not acknowledge work", bound=1, version=2)

H16 = Card(
    "H16", "Read the inbox", "matter store", "the engine, before each of the lead's steps and once more before the reply is saved",
    "Give the lead what the advocate wrote while it worked.",
    # Papers that have finished their reading since come with S35.
    {"read_inbox": Task("The entries that came to this turn and were not read at an earlier step. The same step is given the same again.",
                        takes={"account": _account, "turn": _turn, "step": _step}, gives={
        "entries": required(many(group(label=required(label("M"), "its label"), words=required(words(), "its words"),
                                       answers=optional(label("M"), "the question it answers"))), "the entries")})},
    failures=ALWAYS, side_effects="The entries are marked as read at this step", bound=1)

FORMS = ("read-back", "short answer", "full advice", "chronology", "draft")

H26 = Card(
    "H26", "Save the reply", "matter store", "the engine",
    "Save NM's reply, and what it changes, at the end of a turn. Only after this is the reply shown.",
    # Drafts, code's notes, Terra's faults, the disputes, the last days and the folder items come with the slices that make them.
    {"save_reply": Task("Adds the reply and marks the turn done only if the accepted inbox revision has been read.", takes={
        "account": _account, "turn": _turn, "hold": _hold,
        "expected_revision": required(whole_number(), "the last advocate message number read for this answer"),
        "words": required(words(), "the reply"),
        "form": required(one_of(*FORMS), "the reply's form, as the lead gives it"),
        "name": optional(words(), "the matter's name, with the first reply"),
        "instructions": required(many(fingerprint()), "the approved versions used"),
        "models": required(many(written_as("a model's name", r"[a-z0-9][a-z0-9.:_-]{0,63}")), "the models used"),
        "library": optional(_library_name, "the library's version, if it was read"),
        "request": _request,
    }, gives={
        "saved": required(one_of("yes", "no"), "no, if the turn was stopped or this worker no longer holds it"),
        "state": required(one_of(*_STATES), "the turn's state now"),
        "entry": optional(label("M"), "the reply's label"),
        "stale": optional(one_of("yes"), "new input must be read before a reply can be saved"),
    })},
    failures=ALWAYS, side_effects="The reply is saved, and the turn is done", bound=1, version=2)

H28 = Card(
    "H28", "Save a step", "matter store", "the engine and the turn runner",
    "Save paid work at every model call, so that nothing paid for is done twice.",
    # The research ledger's records come with S10. The step's stable name does the work of a request number: a step done is never saved again.
    {"save_step": Task("Saves that a step started, was done or failed, and whatever comes with it, in one transaction.", takes={
        "account": _account, "turn": _turn, "step": _step,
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
        "saved": required(one_of("saved", "already", "deleted"), "already, if it was done before; deleted, if the matter is gone"),
        "produced": optional(words(), "what was saved the first time, if it was done before"),
    }),
     "find_step": Task("A step's saved result, or that there is none.", takes={"account": _account, "turn": _turn, "step": _step}, gives={
         "state": required(one_of("none", "started", "done", "failed"), "what is saved of it"),
         "attempt": required(whole_number(), "how many times it was started"),
         "code": optional(failure_code(), "why it failed"),
         "produced": optional(words(), "what it produced"),
         "working": optional(words(), "what the provider handed back with it"),
         "model": optional(written_as("a model's name", r"[a-z0-9][a-z0-9.:_-]{0,63}"), "the model that produced it"),
     })},
    failures=ALWAYS, side_effects="The step is saved, with its cost added to the turn's", bound=1)

ALL = (H3, H7, H16, H23, H26, H28, H44, H48)
