"""The cards the front door provides to the web page (docs/03_design/part-02-front-door.md, section 2). Each grows to its full version 1 as
the slices that need it are built (docs/04_build_plan.md, section 6).

Who is asking comes from the signed-in session, never from the request. So `account` below is always filled in by the front door.
"""
from __future__ import annotations

from nm.front_door.registration import DECLARATIONS, NOTICES
from nm.front_door.security import ACTIONS
from nm.gateway.cards import PROVIDERS
from nm.matter_store.cards import (H7, H42, H97, PAPER_COMMANDS, PAPER_FAILURES, PAPER_PAGES, VIEW_FIELDS, BOUND_VIEW_FIELDS,
                                  TURN_COMMAND, TURN_COMMAND_RESULT, READ_SCOPE, SAFE_LINE, BOARD, COURTS_SEARCHED, DAYS_LEFT, DELETION_STATUS, H8, LAW_AS_OF,
                                  NOT_FOUND)
from nm.shared.projection import CHECKS_LEFT
from nm.shared.cards import (Card, Task, either, fingerprint, group, identifier, many, moment, one_of, optional, required, whole_number, words,
                             written_as, yes_or_no)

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

_notice = group(name=required(one_of(*NOTICES), "which notice"), title=required(words(), "its title"),
                revision=required(whole_number(1), "its current revision"), published=required(words(), "when that revision was published"),
                summary=required(words(), "what changed, when it has changed"),
                previous=required(many(group(revision=required(whole_number(1), "an earlier revision"),
                                             published=required(words(), "when it was published"))), "earlier published revisions"),
                accepted=required(words(), "when this person accepted that revision, or nothing"),
                changed=required(yes_or_no(), "whether they accepted an earlier revision"))
#: Where an account stands (S24): every request is checked against it again.
STANDING = group(
    state=required(one_of("registering", "active"), "registering until registration is complete"),
    revision=required(whole_number(0), "the profile's revision, for the next edit"),
    name=required(words(), "the name the person gave"), declaration=required(either(one_of(*DECLARATIONS), one_of("")), "what they stated"),
    qualification=required(words(), "another legal qualification they stated, or nothing"),
    notices=required(many(_notice), "each of the three notices"),
    needs=required(many(one_of(*NOTICES)), "the notices whose current revision is not yet accepted"),
    complete=required(yes_or_no(), "whether name and statement are given"),
    caution=required(words(), "the caution for someone who has not declared enrolment, or nothing"))

H51 = Card(
    "H51", "Register, accept or edit", "front door", "web page",
    "Record a person's own details and their own acceptance of each notice, once for each operation.",
    {"settle": Task("Registers, accepts the current revision of a notice, or edits the profile. Editing never accepts a notice.", takes={
        "account": _account,
        "operation": required(identifier("request"), "this operation's own number: the same again gives the same result"),
        "action": required(one_of("register", "accept", "edit"), "what to do"),
        "fields": required(group(
            name=optional(words(), "the name to use"),
            declaration=optional(one_of(*DECLARATIONS), "what the person states of themselves"),
            qualification=optional(words(), "another legal qualification, if they state one"),
            accepted=optional(group(**{name: optional(whole_number(1), f"the revision of the {title} accepted")
                                       for name, title in NOTICES.items()}), "each notice accepted, by its revision"),
            expected=optional(whole_number(0), "the profile revision the page last saw")), "what the person gave")},
        gives={"standing": required(STANDING, "where the account now stands")})},
    failures=("access.terms_changed", "access.joining_full", "access.suspended", "access.keeping_failed", "store.busy", "store.write_failed"),
    side_effects="A profile, acceptances and an activation saved", bound=30)

H56 = Card(
    "H56", "Protect account changes", "front door", "web page", "Require fresh scoped proof before a sensitive change.",
    {"request": Task("Request a change under the signed-in account and observed revision.",
                     takes={"account": _account, "session": required(_secret, "current session from the cookie"),
                            "operation": required(identifier("request"), "stable operation"),
                            "expected": required(whole_number(), "current security revision"),
                            "action": required(one_of(*ACTIONS), "explicit account operation"),
                            "fields": required(group(email=optional(words(), "contact address"), provider=optional(one_of(*PROVIDERS), "link method"),
                                                     method=optional(fingerprint(), "method reference"), device=optional(fingerprint(), "device reference"),
                                                     new_password=optional(words(), "new password"), password_again=optional(words(), "repeat password"),
                                                     target=optional(identifier("request"), "prepared operation"), challenge=optional(fingerprint(), "prepared challenge")),
                                               "action-specific fields"),
                            "password": optional(words(), "current password"), "proof_provider": optional(one_of("", *PROVIDERS), "existing provider"),
                            "network": optional(words(), "server-observed origin")},
                     gives={"saved": optional(yes_or_no(), "change saved"), "provider": optional(one_of(*PROVIDERS), "provider to visit"),
                            "check": optional(_secret, "one-use provider challenge"), "page": optional(words(), "provider URL"),
                            "closed": optional(yes_or_no(), "closure is separate"), "proof": optional(identifier("request"), "closure proof reference"),
                            "expected": optional(whole_number(), "account revision"), "expires": optional(words(), "written proof expiry"),
                            "binding": optional(group(target=optional(identifier("request"), "prepared operation"), challenge=optional(fingerprint(), "prepared challenge")), "proof scope"),
                            "proof_kind": optional(one_of("close_proof","delete_proof"), "proof purpose"), "generation": optional(whole_number(), "security epoch")})},
    failures=("access.not_signed_in", "access.not_yours", "access.signin_failed", "access.password_weak", "access.too_many_tries",
              "store.busy", "store.write_failed"), side_effects="One scoped proof or account change saved", bound=30)

_delete_subject = {"account": _account, "session": required(_secret, "the current authenticated session"),
                   "operation": required(identifier("request"), "the same operation throughout")}
_delete_confirmation = {**_delete_subject, "challenge": required(fingerprint(), "the prepared challenge")}
H85 = Card(
    "H85", "Delete this matter", "front door", "web page",
    "Prepare an authenticated selection, confirm with fresh proof and query its non-content status.",
    {"prepare": Task("Prepare the current owned view.", {**_delete_subject, "matter": _matter,
                      "revision": required(whole_number(), "the selected revision"),
                      "view": required(fingerprint(), "the selected matter view")}, DELETION_STATUS),
     "confirm": Task("Confirm the exact prepared operation.", {**_delete_confirmation, "proof": required(identifier("request"), "fresh scoped proof")}, DELETION_STATUS),
     "cancel": Task("Cancel a preparation before freezing.", _delete_confirmation, DELETION_STATUS | {"matter": optional(identifier("matter"), "reopen the cancelled selection")}),
     "status": Task("Read the authenticated receipt.", _delete_subject, DELETION_STATUS),
     "pending": Task("Find recoverable non-content receipts.", {"account": _account, "session": required(_secret, "live session")},
                     {"receipts": required(many(group(**DELETION_STATUS)), "the recoverable operations")})},
    failures=("access.not_yours", "store.busy", "store.write_failed"), side_effects="H86 conditional removal", bound=30, version=3)

_closure_result = {"operation": required(identifier("request"), "same operation"), "phase": required(one_of("prepared","cancelled","frozen","accepted"), "closure status"),
                   "challenge": optional(fingerprint(), "prepared challenge"), "expected": optional(whole_number(), "security revision"),
                   "expires": optional(words(), "proof window"), "deadline": optional(words(), "permanent removal deadline"),
                   "token": optional(fingerprint(), "opaque status token"),
                   "feedback_pending": optional(yes_or_no(),"another protected feedback view awaits clearance")}
H41 = Card("H41", "Close my account", "front door", "web page", "Freeze account authority and reconcile independently protected closure.",
    {"prepare": Task("Prepare closure.", _delete_subject, _closure_result),
     "cancel": Task("Cancel before freezing.", _delete_confirmation, _closure_result),
     "confirm": Task("Freeze after fresh scoped proof.", {**_delete_confirmation, "proof": required(identifier("request"), "fresh proof")}, _closure_result),
     "status": Task("Recover neutral receipt.", {"operation": required(identifier("request"), "same operation"),
                      "token": required(fingerprint(), "opaque status token")}, _closure_result)},
    failures=("access.not_yours","access.signin_failed","access.keeping_failed","store.busy","store.write_failed"),
    side_effects="One terminal P2/P5 receipt with original clock", bound=30)

H2 = Card(
    "H2", "Send a message", "front door", "web page",
    "Take what the advocate sent, and say it was received only once it is saved.",
    {**PAPER_COMMANDS, "folder_save": H42.tasks["folder_save"], "folder_remove": H42.tasks["folder_remove"],
     "export": Task("Render the current owned selection with current effective declaration.",
        {"account": _account, "matter": _matter, **BOUND_VIEW_FIELDS,
         "number": required(either(whole_number(1),identifier("turn")), "saved work"), "format": required(one_of("word","pdf"), "file form"),
         "caution": required(words(), "server effective caution or absence")},
        {"rendition": required(identifier("file"), "sealed file"), "projection": required(fingerprint(), "exact originating work"),
         "digest": required(fingerprint(), "exact file bytes"), "data": required(words(), "base64 file bytes"),
         "format": required(one_of("word","pdf"), "file form"), "caution": required(words(), "effective caution"),
         "entry": required(either(whole_number(1),identifier("turn")), "saved work"),
         "omission_notice": optional(words(), "private notices beside the file: an incomplete draft, and what its template gave or could not"),
         "comparison_scope": optional(many(whole_number(1)), "exact earlier work scope of this comparison")}),
     "feedback_preview": H8.tasks["feedback_preview"],
     "feedback_commit": H8.tasks["feedback_commit"],
     # DR-047: the advocate has read a draft's open faults, so it may be downloaded and copied.
     "acknowledge": Task("Record that the advocate has read a reply's open faults.",
          {"account": _account, "matter": _matter, **BOUND_VIEW_FIELDS, "number": required(whole_number(1), "the reply")},
          {"acknowledged": required(one_of("yes"), "recorded")}),
     # CR-28: what the advocate puts right in the list of the papers.
     "correct_paper": Task(H97.tasks["correct_paper"].does, {name: field for name, field in H97.tasks["correct_paper"].takes.items() if name != "request"},
                           H97.tasks["correct_paper"].gives),
     "control": Task("Apply the observed Stop or Continue.",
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
        "effort": optional(one_of("low", "medium", "high"), "how hard the lead should reason on this work"),
        "request": required(identifier("request"), "the page's own number for this message: sent again, it is saved once"),
    }, gives={
        "matter": _matter,
        "number": required(whole_number(1), "the message's place in the conversation"),
        "request": required(identifier("request"), "the submitted operation confirmed by this receipt"),
        "ahead": required(whole_number(), "how many turns were ahead at acceptance; current status comes from H5")})},
    failures=("store.busy", "store.write_failed", "access.not_yours", "export.failed", "export.pdf_failed") + PAPER_FAILURES, side_effects="Save a message/control or stage an inspected file", bound=1, version=3)

_entry = {
    "number": required(whole_number(1), "its place in the conversation"),
    "whose": required(one_of("message", "reply", "question"), "whose it is"),
    "words": required(words(), "its words. Where a reply cites a source, its number among `sources` stands between two marks"),
    "sources": required(many(words()), "what it cites, each as it is named to a reader"),
    "at": required(moment(), "when"),
    "answers": optional(whole_number(1), "the place of the question it answers"),
    "draft": optional(group(previous=optional(whole_number(1), "previous checked draft"),
                            incomplete=optional(yes_or_no(), "incomplete checked draft")), "checked draft history"),
    "export_state": optional(one_of("ready", "separate", "held"), "ordinary reply outward projection"),
    "fault_held":optional(yes_or_no(),"earlier work affected by a product fault"),
    "objections": optional(group(points=required(many(group(weight=required(one_of("must fix", "should add"), "red or amber"),
                                                            about=required(words(), "what it concerns"),
                                                            wrong=required(words(), "what is wrong or missing"))), "the points"),
                                 checks=CHECKS_LEFT,
                                 open=optional(yes_or_no(), "shown after the last reading with these open"),
                                 acknowledged=optional(yes_or_no(), "open faults acknowledged")),
                           "what NM's independent reading raised with this reply (DR-047)"),
    "days_left": DAYS_LEFT, "law_as_of": LAW_AS_OF, "courts": COURTS_SEARCHED, "not_found": NOT_FOUND,
    "rehearsal": optional(words(), "whose part NM takes in it, where it belongs to a rehearsal of the other side's questions (CR-16)"),
    "rehearsed": optional(yes_or_no(), "whether the advocate said it in a rehearsal, as far as code can tell"),
}

_status = {
    "view": required(fingerprint(), "server view of this status"),
    "last": required(whole_number(), "the current change cursor"),
    "revision": required(whole_number(), "last accepted advocate message"),
    "entry_last": required(whole_number(), "latest saved conversation item"),
    "reset": H7.tasks["status_in_view"].gives["reset"],
    "progress": required(many(SAFE_LINE), "safe status changes only"),
    "state": required(one_of(*_TURN), "current work state"),
    "control": required(fingerprint(), "opaque current control reference"),
    "standing_change": optional(whole_number(1),"safe comparison cursor"),
    "board_steps": optional(whole_number(1),"entries put on the board while NM works (DR-047), and versions in the list of the papers (CR-28)"),
    "legal": optional(yes_or_no(), "whether NM has taken anything here for legal work; the board and papers show from then on"),
    "unreviewed": H7.tasks["status_in_view"].gives["unreviewed"],
    "reading_later": H7.tasks["status_in_view"].gives["reading_later"],
    "turn_change": required(whole_number(1), "the observed control position"),
    "ahead": required(whole_number(), "turns waiting ahead"),
    "told": optional(words(), "safe reason for pause"),
}
# S13's local scoped projection; S43 adds full qualified H62/H79 delivery.
from nm.matter_store.cards import STANDING_STATUS

H65 = Card(
    "H65", "Scoped content", "front door", "web page",
    "Issue current authorised workspace content, distinct from progress.",
    {"paper_pages": Task("Open approved evaluator papers.", READ_SCOPE, PAPER_PAGES.gives),
     "list": Task("List the current account's recent matters and opaque list scope.",
                  {"account": H7.tasks["list"].takes["account"]},
                  {**H7.tasks["list"].gives, "position": required(fingerprint(), "opaque list scope from the same read")}),
     "open": Task("Open the saved conversation and board in the current view.",
          {**READ_SCOPE, "after": H7.tasks["open"].takes["after"]},
          {**_status, "name": required(words(), "matter name"), "now": required(moment(), "the time by NM's own clock, by which the page counts days left"),
           "entries": required(many(group(**_entry)), "saved entries in order"),
           "board": required(BOARD, "checked board projection"),"standing": optional(STANDING_STATUS,"separate historical-work assessment"),
           "findings": optional(words(), "what NM's independent reading last found, without labels, while the work it held back is paused")}),
     "passage": Task("Read the exact original behind a saved citation.",
          {**READ_SCOPE, "number": required(whole_number(1), "saved conversation item"),
           "source": required(whole_number(1), "its cited source")},
          H7.tasks["passage_in_view"].gives)},
    failures=("access.not_signed_in", "access.not_yours") + PAPER_FAILURES, side_effects="None", bound=1, version=15)

H53 = Card("H53", "Local dictation evaluation", "front door", "web page",
           "Return a scoped offline reading draft before any submission.",
           {"paper_dictate": PAPER_COMMANDS["paper_dictate"]}, failures=("access.not_yours",) + PAPER_FAILURES,
           side_effects="One scoped draft receipt, no turn, no external cost", bound=1)

H5 = Card(
    "H5", "Progress", "front door", "web page",
    "Follow safe progress and reconnect by cursor without transferring matter content.",
    {"folder_list": H42.tasks["folder_list"], "folder_read": H42.tasks["folder_read"],
     "follow": Task("Read current status, work and cursor.",
          {**READ_SCOPE, "after": optional(whole_number(), "last observed cursor"),
           "wait": optional(whole_number(0, 25), "seconds to wait for progress")},
          _status)},
    failures=("access.not_signed_in", "access.not_yours"), side_effects="None", bound=1, version=6)
