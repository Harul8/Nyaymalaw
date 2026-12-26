"""The cards records provides (docs/03_design/part-12-records.md, section 2). No field has room for words of a matter."""
from __future__ import annotations

from nm.shared.cards import (Card, Task, either, failure_code, fingerprint, group, identifier, label, many, one_of, optional, required, yes_or_no,
                             whole_number, written_as)
from nm.shared.labels import KINDS

PARTS = ("web page", "front door", "owner's console", "export", "matter store", "turn runner", "engine", "code's checks",
         "paper reader", "authority sources", "gateway", "records")
PROGRAMS = ("web server", "worker", "start")
OUTCOMES = ("done", "paused", "refused", "stopped", "failed")

_belongs_to = identifier("turn", "job", "request")
#: A step of a turn or job by its stable name; a call to a card by its number and task; a program's own work by one word.
_step = either(
    written_as("a numbered engine step", r"turn-[23456789abcdefghijkmnpqrstuvwxyz]{16}/(?:lead/[0-9]+|library/[0-9]+/[0-9]+|review/[0-9]+/[0-9]+|review-source/[0-9]+/[0-9]+/[0-9]+|reading/[0-9]+/[0-9]+|look/[0-9]+/[0-9]+/[0-9]+)"),
    one_of("run", "exception", "H1 start", "H1 return", "H1 session", "H1 sign_out", "H1 email_access", "H51 settle", "H56 request", "H56 overview",
           "H56 return", "H52 balance", "H59 overview", "H59 adjust", "H59 settings", "H70 reconcile", "H72 apply", "H2 send", "H3 send",
           "H59 dollars", "H59 recheck",
           "H2 view_current", "H2 view_open", "H3 view_current", "H3 view_open", "H3 view_close", "H3 send_in_view",
           "H2 control", "H6 control", "H48 control", "H48 control_in_view", "H23 save_calculation", "H23 calculation_current", "H50 calculate",
           "H2 paper_start", "H2 paper_part", "H2 paper_finalise", "H2 paper_cancel", "H2 paper_submit",
           "H3 paper_start", "H3 paper_part", "H3 paper_finalise", "H3 paper_cancel", "H3 paper_submit",
           "H2 paper_wait", "H3 paper_wait", "H2 paper_set_start", "H2 paper_set_cancel", "H2 paper_set_submit",
           "H3 paper_set_start", "H3 paper_set_cancel", "H3 paper_set_submit", "H44 paper_originals", "H45 reread_translation", "H90 put_on_board", "H90 notes_on_board", "H91 show_understanding", "H91 ask_while_working", "H91 already_shown", "H92 keep_account", "H92 account_of_issues", "H93 show_first", "H93 to_read", "H94 check_figures", "H97 list_papers", "H97 correct_paper", "H2 correct_paper", "H3 acknowledge_objections", "H2 acknowledge", "H45 papers_waiting", "H45 paper_waiting_item", "H45 papers_read", "H45 paper_looked",
           "H53 paper_dictate", "H3 paper_dictate",
           "H7 paper_pages", "H65 paper_pages",
           "H5 follow", "H7 list", "H7 list_position", "H7 open", "H7 passage", "H7 check_read_view", "H7 status_in_view", "H7 open_in_view",
           "H5 folder_list", "H5 folder_read", "H2 folder_save", "H2 folder_remove", "H2 export",
           "H42 folder_list", "H42 folder_position", "H42 folder_read", "H42 folder_save", "H42 folder_remove", "H43 folder_snapshot", "H43 folder_projection",
           "H7 passage_in_view", "H7 paper_pages_in_view", "H65 list", "H65 open", "H65 passage", "H15 run_turn", "H16 read_inbox",
           "H16 protected_text_revision", "H16 restore_text_revision", "H19 search",
           "H23 give_out", "H23 name_dispute", "H23 resolve", "H23 where_written", "H23 not_opened", "H23 shown", "H23 admit_supplied", "H23 supplied_current", "H23 supplied_context",
           "H26 save_reply", "H26 issue_checked", "H26 earning_origin", "H26 earning_witness", "H27 ask_question", "H68 assign_review", "H68 record_review",
           "H28 find_step", "H28 save_step",
           "H33 who_is", "H34 write", "H44 conversation", "H44 draft_position", "H44 draft_for_render", "H44 export_source",
           "H44 proposed_outward", "H44 prior_title", "H44 disputes", "H47 seal", "H9 render", "H76 inspect_rendition", "H48 waiting", "H48 running", "H48 claim", "H48 effort", "H48 claim_next",
           "H48 renew", "H48 set", "H48 give_back", "H48 stop", "H48 continue", "H55 mail_join", "H55 mail_device", "H55 mail_reset",
           "H55 mail_existing", "H55 mail_changed", "H55 send_mail", "H75 notice", "H75 notice index", "H75 state", "H74 alert", "H74 inspect", "H86 prepare", "H86 confirm", "H86 cancel", "H86 status", "H86 pending", "H86 freeze_account", "H86 accept_account", "H86 account_status", "H38 archive_due", "H38 maintain_deletions", "H85 prepare", "H85 confirm", "H85 cancel", "H85 status", "H85 pending", "H41 prepare", "H41 cancel", "H41 confirm", "H41 status", "H62 register", "H62 retire", "H62 reconcile", "H62 drain", "H62 mode", "H62 reveal", "H62 confirm", "H63 issue_prepare", "H64 issue_consume", "H64 issue_unsent", "H64 issue_confirm", "H65 issue", "H82 plan_standing", "H82 standing_status", "H82 standing_position", "H82 standing_context", "H82 save_standing", "H82 standing_witness", "H69 compare_on_open", "H2 feedback_preview", "H2 feedback_commit", "H8 feedback_preview", "H8 feedback_commit",
           "H13 feedback_list", "H13 feedback_read", "H13 feedback_guard", "H58 panel", "H8 feedback_source",
           "H87 withdraw", "H87 classify", "H88 fault_entry", "H88 fault_present", "H67 fault_ack", "H66 fault_correct",
           "H66 fault_work_guard","H66 fault_material_guard","H66 fault_contributor_guard","H66 fault_contacts","H89 fault_owner_status"))

H34 = Card(
    "H34", "An event", "records", "every part, in either program",
    "Record that a step started or ended, and how.",
    {"write": Task("Takes the time from NM's one clock, and writes the event.", takes={
        "event": required(identifier("event"), "the occurrence's own number and generation, which the caller makes first; its start and end share it"),
        "edge": required(one_of("start", "end"), "whether the step started or ended"),
        "belongs_to": required(_belongs_to, "the turn, the job or the request it belongs to"),
        "step": required(_step, "the step's stable name", "H3 send"),
        "part": required(one_of(*PARTS, *PROGRAMS), "the part, or the program itself"),
        "agent": optional(one_of("lead", "search agent", "reviewer", "other side", "reading", "translating", "speech"),
                          "the agent, if one was at work"),
        "model": optional(written_as("a registered model name", r"[a-z0-9][a-z0-9.:_-]{0,63}"), "model validated against P11"),
        "instructions": optional(fingerprint(), "the approved version's fingerprint, if a model was called"),
        "bound": optional(whole_number(1), "for a start: the most seconds the step may take, from its card"),
        "outcome": optional(one_of(*OUTCOMES), "for an end: how it ended"),
        "code": optional(failure_code(), "for an end that was not done: its code"),
        "tokens_in": optional(whole_number(), "what the model was sent"),
        "tokens_out": optional(whole_number(), "what the model wrote"),
        "cost": optional(whole_number(), "in millionths of a US dollar"),
        "took": optional(whole_number(), "for an end: in thousandths of a second"),
        "account": optional(identifier("user"), "the account, as its number"),
        "matter": optional(identifier("matter"), "the matter, as its number"),
        "labels": optional(many(label(*KINDS)), "labels, where useful"),
        "error": optional(written_as("the kind of an error, as one word", r"[A-Za-z_][A-Za-z0-9_]{0,79}"),
                          "for a failure: the kind of error"),
        "place": optional(written_as("a place in the code",
                                     r"outside NM's code|[A-Za-z0-9_./-]{1,200}:[0-9]+ in [A-Za-z0-9_<>]{1,80}"),
                          "for a failure: the place in the code"),
    }, gives={})},
    failures=("records.unwritable",), side_effects="One line in the records file, or in the program's own emergency file", bound=1, version=2)

H35 = Card(
    "H35", "Outgoing data", "records", "the gateway, in either program",
    "Record what went where, for every call that leaves NM, including one that was refused or failed.",
    {"write": Task("Writes the entry.", takes={
        "belongs_to": required(_belongs_to, "the turn, the job or the request it belongs to"),
        "step": required(_step, "the step's stable name"),
        "processor": required(written_as("a processor's short name", r"[a-z][a-z0-9-]{0,39}"), "who it went to", "openai"),
        "material": required(one_of("matter text", "page images", "a recording", "a search query", "a backup", "an alert", "a sign-in",
                                    "an account email"),
                             "what kind of material went"),
        "size": required(whole_number(), "in bytes"),
        "sources": optional(many(label(*KINDS)), "which papers, pages or search it was, by label"),
        "instructions": optional(fingerprint(), "the instructions' fingerprint, if a model was called"),
        "their_number": optional(written_as("a provider's request number", r"[A-Za-z0-9_-]{1,120}"),
                                 "the provider's own number for it"),
        "outcome": required(one_of(*OUTCOMES), "how it ended"),
        "code": optional(failure_code(), "if it was not done, its code"),
    }, gives={"number": required(identifier("sending"), "the entry's number")}),
     "finish": Task("Records the outcome against the original transfer intent.", takes={
        "number": required(identifier("sending"), "the original intent"),
        "size": required(whole_number(), "bytes possibly or actually transferred"),
        "their_number": optional(written_as("a provider's request number", r"[A-Za-z0-9_-]{1,120}"), "the provider's own number"),
        "outcome": required(one_of(*OUTCOMES), "the observed outcome"),
        "code": optional(failure_code(), "the safe reason"),
     }, gives={})},
    failures=("records.unwritable",), side_effects="Durable intent and outcome in the records file", bound=1, version=2)

# Operational projections contain only controlled state and original occurrence clocks.
_clock = written_as("an original IST clock", r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}\+05:30")
_build = written_as("a code release", r"[0-9]+\.[0-9]+\.[0-9]+\+[0-9a-f]{16}")
_health = {
    "working": required(yes_or_no(), "overall operational availability"),
    "worker": required(one_of("unconfigured", "missing", "stale", "build_mismatch", "failed", "current"), "last worker observation"),
    "worker_at": optional(_clock, "last durable worker probe"),
    "worker_build": optional(_build, "build recorded by that worker"),
    "records_problem": required(yes_or_no(), "the records path has an unresolved problem"),
}

H36 = Card("H36", "Observed component health", "records", "records and owner console",
           "Read the local worker observation and records health with no matter data.",
           {"observe": Task("Read the local observation.", takes={}, gives=_health)},
           failures=("records.unwritable", "store.version_unknown"), side_effects="None", bound=5)

H74 = Card("H74", "Scheduled work observation", "records", "owner console",
           "Inspect outstanding and historically missed work without grant of repair authority.",
           {"inspect": Task("Read current schedule and incidents from the same observation.",
                            takes={}, gives={"health": required(group(**_health), "H36 health"),
                                "incidents": required(many(group(
                                    job=required(one_of("checkpoint"), "scheduled work kind"),
                                    due=required(_clock, "original due time"),
                                    deadline=required(_clock, "original deadline"),
                                    reason=required(failure_code(), "coded incident"),
                                    began=optional(_clock, "actual start"),
                                    finished=optional(_clock, "actual verified completion"),
                                    detected=optional(_clock, "first detection"),
                                    alert=required(one_of("pending", "attempting", "delivered", "failed"), "alert lifecycle")
                                )), "live-year missed work and resolution")})},
           failures=("records.unwritable", "store.version_unknown"), side_effects="None", bound=5)


H54 = Card("H54", "Actual cost reconciliation status", "records", "owner console",
           "Qualify the recorded actual expense totals without carrying account or attempt details.",
           {"status": Task("Check for unresolved cross-part positions.", takes={},
                           gives={"reconciled": required(yes_or_no(), "all observed actual positions have matching receipts")})},
           failures=("records.unwritable",), side_effects="None", bound=5)



H40 = Card("H40", "Terminal diagnostic anonymisation", "records", "front door",
           "Remove account links following the independently verified combined H41 receipt.",
           {"anonymize": Task("Redact the exact closed scope without renewing evidence clocks.",
                              takes={"account": required(identifier("user"), "terminal account"),
                                     "operation": required(identifier("request"), "original combined closure receipt"),
                                     "frozen_at": required(_clock, "original freeze"),
                                     "matters": required(many(identifier("matter")), "terminal child scopes")},
                              gives={"state": required(one_of("applied", "current", "deferred"), "local projection result")})},
           failures=("records.unwritable", "store.file_damaged"), side_effects="Terminal anonymisation without cost or authority", bound=10)
