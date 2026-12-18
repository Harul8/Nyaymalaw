"""The cards the front door provides to the web page (docs/03_design/part-02-front-door.md, section 2). Each grows to its full version 1 as
the slices that need it are built (docs/04_build_plan.md, section 6).

Who is asking comes from the signed-in session, never from the request. So `account` below is always filled in by the front door.
"""
from __future__ import annotations

from nm.gateway.cards import PROVIDERS
from nm.matter_store.cards import PAPER_COMMANDS, PAPER_FAILURES, PAPER_PAGES, VIEW_FIELDS, BOUND_VIEW_FIELDS, TURN_COMMAND, TURN_COMMAND_RESULT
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

# Isolated synthetic projection only. S43 must provide the full live delivery guard.
H65 = Card(
    "H65", "Evaluator source", "front door", "web page",
    "Show original pages only for the explicitly approved synthetic evaluation.",
    {"paper_pages": PAPER_PAGES}, failures=("access.not_signed_in", "access.not_yours") + PAPER_FAILURES,
    side_effects="None", bound=1)

H53 = Card("H53", "Local dictation evaluation", "front door", "web page",
           "Return a scoped offline reading draft before any submission.",
           {"paper_dictate": PAPER_COMMANDS["paper_dictate"]}, failures=("access.not_yours",) + PAPER_FAILURES,
           side_effects="One scoped draft receipt, no turn, no external cost", bound=1)

H5 = Card(
    "H5", "Progress", "front door", "web page",
    "Show the advocate what NM is doing, as it happens, and catch up after a break.",
    {"follow": Task("What has changed in the matter since a given change. It holds no label, no code and no internal name.", takes={
        "account": _account, "matter": _matter,
        "after": optional(whole_number(), "the number of the last change the page has shown"),
        "wait": optional(whole_number(0, 25), "how many seconds to wait for news"),
    }, gives={
        "name": required(words(), "the matter's name"),
        "last": required(whole_number(), "the number of the last change, to follow from next"),
        "revision": required(whole_number(), "the last accepted advocate message number"),
        "entries": required(many(group(**_entry)), "each new message, question and reply, in order"),
        "progress": required(many(words()), "each new line on what NM is doing"),
        "state": required(one_of(*_TURN), "what NM is doing with the matter"),
        "control": required(fingerprint(), "opaque turn control reference"),
        "turn_change": required(whole_number(1), "the observed turn control position"),
        "ahead": required(whole_number(), "how many turns wait ahead"),
        "told": optional(words(), "why it is paused, in plain words")})},
    failures=("access.not_signed_in", "access.not_yours"), side_effects="None", bound=1, version=3)
