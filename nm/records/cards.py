"""The cards records provides (docs/03_design/part-12-records.md, section 2). No field has room for words of a matter."""
from __future__ import annotations

from nm.shared.cards import (Card, Task, either, failure_code, fingerprint, identifier, label, many, one_of, optional, required,
                             step_name, whole_number, written_as)
from nm.shared.labels import KINDS

PARTS = ("web page", "front door", "owner's console", "export", "matter store", "turn runner", "engine", "code's checks",
         "paper reader", "authority sources", "gateway", "records")
PROGRAMS = ("web server", "worker", "start")
OUTCOMES = ("done", "paused", "refused", "stopped", "failed")

_belongs_to = identifier("turn", "job", "request")
#: A step of a turn or job by its stable name; a call to a card by its number and task; a program's own work by one word.
_step = either(step_name(), written_as("a card and its task", r"H[1-9][0-9]* [a-z_]{1,40}"),
               written_as("one word for a program's own work", r"[a-z]{1,20}"))

H34 = Card(
    "H34", "An event", "records", "every part, in either program",
    "Record that a step started or ended, and how.",
    {"write": Task("Takes the time from NM's one clock, and writes the event.", takes={
        "event": required(identifier("event"), "the step's own number, which the caller makes first; its start and its end share it"),
        "edge": required(one_of("start", "end"), "whether the step started or ended"),
        "belongs_to": required(_belongs_to, "the turn, the job or the request it belongs to"),
        "step": required(_step, "the step's stable name", "H3 send"),
        "part": required(one_of(*PARTS, *PROGRAMS), "the part, or the program itself"),
        "agent": optional(one_of("lead", "search agent", "reviewer", "other side", "reading", "translating", "speech"),
                          "the agent, if one was at work"),
        "model": optional(written_as("a model's name", r"[a-z0-9][a-z0-9.:_-]{0,63}"), "the model, if one was called"),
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
    failures=("records.unwritable",), side_effects="One line in the records file, or in the program's own emergency file", bound=1)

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
    }, gives={"number": required(identifier("sending"), "the entry's number")})},
    failures=("records.unwritable",), side_effects="One line in the records file, or in the program's own emergency file", bound=1)
