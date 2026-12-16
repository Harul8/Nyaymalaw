"""The cards the matter store provides (docs/03_design/part-05-matter-store.md, section 2).

Each card grows to its full version 1 as the slices that need it are built (docs/04_build_plan.md, section 6). What is here works; what a
card does not offer yet is named beside it.
"""
from __future__ import annotations

from nm.shared.cards import (Card, Task, either, failure_code, group, identifier, label, many, moment, one_of, optional, required,
                             step_name, whole_number, words, written_as)

#: What every card here can answer with (part-05, section 2.1, point 6).
ALWAYS = ("store.busy", "store.write_failed", "store.file_damaged", "access.not_yours")

_account = required(identifier("user"), "the account")
_matter = required(identifier("matter"), "the matter")
_request = required(identifier("request"), "the caller's own number for this request: the same number again changes nothing")
_turn = required(identifier("turn"), "the turn")
_hold = required(whole_number(1), "the number of the worker's claim on the turn")
#: The library's own names for its documents, and for the places in them.
_library_name = written_as("the library's own name for it, on one line", r"\S(?:[^\r\n]{0,398}\S)?")

H3 = Card(
    "H3", "Add to the conversation", "matter store", "front door",
    "Save what the advocate sent. The message and its turn are saved together, so neither is ever without the other.",
    # Papers, sent in pieces, come with S35.
    {"send": Task("Saves the message, and either adds it to the matter's open turn or puts a new turn in line.", takes={
        "account": _account,
        "matter": required(either(identifier("matter"), one_of("new")), "the matter, or new to start one"),
        "words": required(words(), "the message, as the advocate wrote it"),
        "answers": optional(label("M"), "the question of NM's that it answers"),
        "request": _request,
    }, gives={
        "matter": _matter,
        "entry": required(label("M"), "the message's own label"),
        "turn": _turn,
        "joined": required(one_of("open turn", "new turn"), "whether it went to a turn already open"),
        "state": required(one_of("waiting", "running"), "the turn's state now"),
        "ahead": required(whole_number(), "how many turns wait ahead of it"),
    })},
    failures=ALWAYS, side_effects="The entry and its turn are saved", bound=1)

H23 = Card(
    "H23", "Labels", "matter store", "authority sources, code's checks and the engine",
    "Keep the matter's register of labels, so that agents cite labels and code turns each one back into its exact words.",
    # Labels for papers' pages (D) come with S35; for admitted documents (S), calculations (C) and the web (W) with the records they name.
    {"give_out": Task("Gives a passage of the held library its label in this matter: the same one each time.", takes={
        "account": _account, "matter": _matter,
        "kind": required(one_of("P", "J"), "a provision, or a passage of a judgment"),
        "document": required(_library_name, "the library's own name for the Act's provision, or for the judgment"),
        "place": optional(written_as("a paragraph as the judgment numbers it", r"[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*"),
                          "for a judgment, the paragraph", "17"),
        "library": required(_library_name, "the version of the library it came from"),
        "words": required(words(), "the passage's exact words, which are copied into the matter"),
    }, gives={"label": required(label("P", "J"), "its label in this matter")}),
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
    {"waiting": Task("The turns waiting, in their order in line.", takes={}, gives={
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
               "state": required(one_of(*_STATES), "the turn's state now")}),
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

ALL = (H3, H23, H44, H48)
