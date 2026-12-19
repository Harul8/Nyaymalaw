"""The cards the front door provides to the web page (docs/03_design/part-02-front-door.md, section 2). Each grows to its full version 1 as
the slices that need it are built (docs/04_build_plan.md, section 6).

Who is asking comes from the signed-in session, never from the request. So `account` below is always filled in by the front door.
"""
from __future__ import annotations

from nm.gateway.cards import PROVIDERS
from nm.matter_store.cards import (H7, PAPER_COMMANDS, PAPER_FAILURES, PAPER_PAGES, VIEW_FIELDS, BOUND_VIEW_FIELDS,
                                  TURN_COMMAND, TURN_COMMAND_RESULT, READ_SCOPE, SAFE_PROGRESS, BOARD)
from nm.shared.cards import Card, Task, either, fingerprint, group, identifier, many, moment, one_of, optional, required, whole_number, words, written_as

_account = required(identifier("user"), "the account, from the session")
_matter = required(identifier("matter"), "the matter")
_secret = written_as("a secret made by NM", r"[A-Za-z0-9_-]{20,200}")
_provider = required(one_of(*PROVIDERS), "Google or Microsoft")
_TURN = ("waiting", "running", "paused", "stopped", "done")

H1 = Card(
    "H1", "Sign in", "front door", "web page",
    "Let a person in through their Google or Microsoft account.",
    # Registering, and an account that is suspended or being closed, come with S24 and S26.
    {"start": Task("Sets a one-use check value, and sends the browser to the provider's own sign-in page.", takes={"provider": _provider}, gives={
        "check": required(_secret, "the check value, for a short-lived cookie"),
        "page": required(words(), "the address of the provider's sign-in page")}),
     "return": Task("Asks the gateway who the person is, finds or makes their account, and opens a session.", takes={
         "provider": _provider,
         "code": required(written_as("what the provider gave the browser", r"[\x21-\x7e]{1,4096}"), "what the provider gave the browser"),
         "check": required(_secret, "the check value that came back"),
         "kept": required(_secret, "the check value the browser's cookie held"),
     }, gives={"session": required(_secret, "the session's secret, for a cookie the page's scripts cannot read")}),
     "sign_out": Task("Ends this session.", takes={"session": required(_secret, "the session's secret")}, gives={})},
    failures=("access.signin_failed", "access.joining_full", "store.busy", "store.write_failed"), side_effects="An account and a session saved", bound=30)

H2 = Card(
    "H2", "Send a message", "front door", "web page",
    "Take what the advocate sent, and say it was received only once it is saved.",
    {**PAPER_COMMANDS, "control": Task("Apply the observed Stop or Continue.",
          {**{name: field for name, field in TURN_COMMAND.items() if name != "turn"}, **BOUND_VIEW_FIELDS,
           "control": required(fingerprint(), "the opaque current control reference")},
          {**{name: field for name, field in TURN_COMMAND_RESULT.items() if name != "turn"},
           "control": required(fingerprint(), "the accepted control reference")}),
     "send": Task("Passes the message to the matter store, which saves it and queues or continues the turn.", takes={
        "account": _account,
        "matter": required(either(identifier("matter"), one_of("new")), "the matter, or new to start one"),
        **BOUND_VIEW_FIELDS,
        "words": required(words(), "the message"),
        "expected_revision": required(whole_number(), "last accepted advocate message number, or zero for a new matter"),
        "answers": optional(whole_number(1), "the question this message answers"),
        "request": required(identifier("request"), "the page's own number for this message: sent again, it is saved once"),
    }, gives={
        "matter": _matter,
        "number": required(whole_number(1), "the message's place in the conversation"),
        "request": required(identifier("request"), "the submitted operation confirmed by this receipt"),
        "ahead": required(whole_number(), "how many turns were ahead at acceptance; current status comes from H5")})},
    failures=("store.busy", "store.write_failed", "access.not_yours") + PAPER_FAILURES, side_effects="The message and its turn are saved", bound=1, version=3)

_entry = {
    "number": required(whole_number(1), "its place in the conversation"),
    "whose": required(one_of("message", "reply", "question"), "whose it is"),
    "words": required(words(), "its words. Where a reply cites a source, its number among `sources` stands between two marks"),
    "sources": required(many(words()), "what it cites, each as it is named to a reader"),
    "at": required(moment(), "when"),
    "answers": optional(whole_number(1), "the place of the question it answers"),
}

_status = {
    "view": required(fingerprint(), "server view of this status"),
    "last": required(whole_number(), "the current change cursor"),
    "revision": required(whole_number(), "last accepted advocate message"),
    "entry_last": required(whole_number(), "latest saved conversation item"),
    "reset": H7.tasks["status_in_view"].gives["reset"],
    "progress": required(many(one_of(*SAFE_PROGRESS)), "safe status changes only"),
    "state": required(one_of(*_TURN), "current work state"),
    "control": required(fingerprint(), "opaque current control reference"),
    "turn_change": required(whole_number(1), "the observed control position"),
    "ahead": required(whole_number(), "turns waiting ahead"),
    "told": optional(words(), "safe reason for pause"),
}
# S13's local scoped projection; S43 adds full qualified H62/H79 delivery.
H65 = Card(
    "H65", "Scoped content", "front door", "web page",
    "Issue current authorised workspace content, distinct from progress.",
    {"paper_pages": Task("Open approved evaluator papers.", READ_SCOPE, PAPER_PAGES.gives),
     "list": Task("List the current account's recent matters and opaque list scope.",
                  {"account": H7.tasks["list"].takes["account"]},
                  {**H7.tasks["list"].gives, "position": required(fingerprint(), "opaque list scope from the same read")}),
     "open": Task("Open the saved conversation and board in the current view.",
          {**READ_SCOPE, "after": H7.tasks["open"].takes["after"]},
          {**_status, "name": required(words(), "matter name"),
           "entries": required(many(group(**_entry)), "saved entries in order"),
           "board": required(BOARD, "checked board projection")}),
     "passage": Task("Read the exact original behind a saved citation.",
          {**READ_SCOPE, "number": required(whole_number(1), "saved conversation item"),
           "source": required(whole_number(1), "its cited source")},
          H7.tasks["passage_in_view"].gives)},
    failures=("access.not_signed_in", "access.not_yours") + PAPER_FAILURES, side_effects="None", bound=1, version=5)

H53 = Card("H53", "Local dictation evaluation", "front door", "web page",
           "Return a scoped offline reading draft before any submission.",
           {"paper_dictate": PAPER_COMMANDS["paper_dictate"]}, failures=("access.not_yours",) + PAPER_FAILURES,
           side_effects="One scoped draft receipt, no turn, no external cost", bound=1)

H5 = Card(
    "H5", "Progress", "front door", "web page",
    "Follow safe progress and reconnect by cursor without transferring matter content.",
    {"follow": Task("Read current status, work and cursor.",
          {**READ_SCOPE, "after": optional(whole_number(), "last observed cursor"),
           "wait": optional(whole_number(0, 25), "seconds to wait for progress")},
          _status)},
    failures=("access.not_signed_in", "access.not_yours"), side_effects="None", bound=1, version=4)
