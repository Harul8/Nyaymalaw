"""The cards the gateway provides (docs/03_design/part-11-gateway.md, section 3). Each grows to its full version 1 as the slices that need it
are built (docs/04_build_plan.md, section 6)."""
from __future__ import annotations

import hashlib
import json

from nm.gateway.models import MODELS

from nm.shared.cards import (Card, Task, fingerprint, group, identifier, many, one_of, optional, required, step_name, whole_number, words,
                             written_as, yes_or_no)

#: DR-046: the page reader writes out what a picture of a page shows, and the transcriber what a recording says.
JOBS = ("lead", "reviewer", "page_reader", "transcriber")
EFFORTS = ("low", "medium", "high", "xhigh")
PROVIDERS = ("google", "microsoft")
MODEL_NAMES = frozenset(model.name for model in MODELS.values())
_model_name = written_as("a model's name", r"[a-z0-9][a-z0-9.:_-]{0,63}")
_tool_name = written_as("a tool's name", r"[a-z][a-z_]{0,39}")
#: How the provider tells one asking from another.
_asking = written_as("the provider's number for an asking", r"[\x21-\x7e]{1,200}")


def version_fingerprint(*, job: str, model: str, effort: str, instructions: str) -> str:
    """One fingerprint of a job's instructions, its model and how hard it reasons. Changing any one of them is a new version (FR-36)."""
    return hashlib.sha256(json.dumps([job, model, effort, instructions], ensure_ascii=False).encode("utf-8")).hexdigest()


H30 = Card("H30", "Fetch external web material", "gateway", "authority sources",
           "No external web discovery service is approved for this branch.",
           {"fetch":Task("Refuse before transport even if a service or authority is claimed.",
                        {"service":required(words(),"proposed service"),"authority":optional(fingerprint(),"claimed request authority"),
                         "query":optional(words(),"proposed query"),"url":optional(words(),"proposed destination"),
                         "seconds":optional(whole_number(1),"requested time bound"),"bytes":optional(whole_number(1),"requested size bound")},{})},
           failures=("gateway.not_allowed",),side_effects="None",bound=1)

H29 = Card(
    "H29", "A model call", "gateway", "the engine and the paper reader",
    "Every call to a model.",
    # Page images, recordings, the balance and the console's approvals join it with the slices that need them.
    {"call_model": Task("Sends one call to the approved model, and gives back what it wrote, what it used and what it cost.", takes={
        "version": required(fingerprint(), "the fingerprint of the approved version used"),
        "job": required(one_of(*JOBS), "the job the instructions are for"),
        "model": required(_model_name, "the model"),
        "effort": required(one_of(*EFFORTS), "how hard it reasons"),
        "instructions": required(words(), "the instructions, in full"),
        "material": required(many(words()), "what it is given to read, in order: what does not change first"),
        "rounds": optional(many(group(
            working=required(words(), "what the provider handed back with that round's answer, as it came"),
            answers=required(many(group(asking=required(_asking, "which asking it answers"), words=required(words(), "the tool's answer"))),
                             "what its tools gave it"),
            then=required(many(words()), "what else it was told after that round"))), "the job's earlier rounds in this turn, in order"),
        "tools": optional(many(group(
            name=required(_tool_name, "the tool's name"), means=required(words(), "what it is for, as the model reads it"),
            takes=required(words(), "what it is given, as a JSON Schema"))), "the tools it may use"),
        "shape": optional(words(), "where code acts on the output, the shape it must have, as a JSON Schema"),
        "image": optional(words(), "for the page reader, the picture of one page, a JPEG or PNG in base64 (DR-046)"),
        "recording": optional(words(), "for the transcriber, one part of a recording, WAV in base64 (DR-046)"),
        "turn": required(identifier("turn"), "the turn"),
        "step": required(step_name(), "the step's stable name"),
        "account": required(identifier("user"), "the account"),
        "matter": required(identifier("matter"), "the matter"),
        "hold": optional(whole_number(1), "current worker claim for the protected dispatch"),
    }, gives={
        "output": required(words(), "what the model wrote, as it came. Empty when it only asked for its tools"),
        "asks": required(many(group(asking=required(_asking, "its number, which the answer names"), tool=required(words(), "the tool"),
                                    given=required(words(), "what the tool is given, as the model wrote it"))), "the tools it asks for"),
        "working": required(words(), "for the caller to keep and send back with the next round. The model's reasoning in it is locked, and "
                                     "only the provider's models can read it"),
        "model": required(_model_name, "the model that the provider used"),
        "tokens_in": required(whole_number(), "what it was sent"),
        "tokens_out": required(whole_number(), "what it wrote"),
        "cost": required(whole_number(), "in millionths of a US dollar"),
    })},
    failures=("access.allowance_used", "access.suspended", "gateway.provider_temporary", "gateway.provider_refused",
              "gateway.instructions_not_approved", "gateway.not_allowed", "gateway.key_missing", "gateway.connection_opened"),
    side_effects="The provider is paid for the call", bound=600)

H12 = Card("H12", "Evaluation settings", "gateway", "owner's console",
           "Propose, inspect, approve or withdraw an exact synthetic evaluation setting.",
           {"manage": Task("Changes an isolated evaluation decision after designated proof.", takes={
               "action": required(one_of("inspect", "propose", "approve", "withdraw"), "the requested action"),
               "role": required(_model_name, "the role"),
               "proof": required(written_as("designated evaluation proof", r"[A-Za-z0-9_-]{32,120}"), "the isolated owner's proof"),
               "expected": required(whole_number(), "the expected approval revision"),
               "digest": required(fingerprint(), "exact setting digest"),
           }, gives={
               "revision": required(whole_number(), "current approval decision"),
               "state": required(one_of("unavailable", "proposed", "approved", "withdrawn"), "current authority"),
               "manifest": required(words(), "exact setting under evaluation"),
               "digest": required(fingerprint(), "manifest fingerprint"),
           }), "retry": Task("Individually permits a new attempt after the original attempt's terminal disposition.", takes={
               "attempt": required(identifier("sending"), "original terminal attempt"),
               "proof": required(written_as("designated evaluation proof", r"[A-Za-z0-9_-]{32,120}"),
                                 "proof for the isolated owner"),
               "expected": required(whole_number(), "current unchanged approval revision"),
               "digest": required(fingerprint(), "exact setting digest"),
           }, gives={"state": required(one_of("allowed"), "one successor authorised")})},
           failures=("gateway.not_allowed", "records.unwritable"), side_effects="Durable synthetic approval decision", bound=1)

H77 = Card("H77", "Evaluation cost reconciliation", "gateway", "records",
           "Query the original synthetic attempt.", {"resolve": Task("Reconciles an attributable billing revision.", takes={
               "attempt": required(identifier("sending"), "the original attempt")
           }, gives={"state": required(one_of("accepted", "older", "unchanged", "disputed", "pending"), "cost position"),
                     "used": required(whole_number(), "settled and unresolved exposure in micro-USD")})},
           failures=("gateway.not_allowed", "records.unwritable"), side_effects="Reconciles the original cost without a new model call", bound=30)

H33 = Card(
    "H33", "Signing in", "gateway", "front door",
    "Learn who the user is from Google or Microsoft.",
    {"who_is": Task("Exchanges what the provider gave the browser for who the person is, and nothing more.", takes={
        "provider": required(one_of(*PROVIDERS), "Google or Microsoft"),
        "code": required(written_as("what the provider gave the browser", r"[\x21-\x7e]{1,4096}"), "the provider's code"),
        "check": required(written_as("the value NM set when the sign-in began", r"[A-Za-z0-9_-]{20,200}"), "the check value"),
        "request": required(identifier("request"), "the number of this sign-in"),
    }, gives={
        "issuer": required(written_as("who vouches for the person", r"https://[\x21-\x7e]{1,250}"), "the provider's issuer, as it signed"),
        "number": required(written_as("the provider's own number for the account", r"[\x21-\x7e]{1,255}"), "it never changes"),
        "email": required(words(), "the email address"),
        "confirmed": required(yes_or_no(), "whether the provider has itself confirmed the address"),
    })},
    failures=("gateway.provider_temporary", "gateway.provider_refused", "gateway.key_missing", "gateway.connection_opened"),
    side_effects="None", bound=30)

H55 = Card(
    "H55", "A one-time code or account notice", "gateway", "front door",
    "Send fixed account mail with no link.",
    {"send_mail": Task("Sends one code or notice.", takes={
        "recipient": required(written_as("an email address", r"[^\s@<>]+@[^\s@<>]+"), "the address receiving the mail"),
        "purpose": required(one_of("join", "device", "reset", "existing", "changed"), "which message to send"),
        "code": optional(written_as("six digits", r"[0-9]{6}"), "included only for a code"),
        "ways": optional(many(one_of("email", *PROVIDERS)), "existing ways to sign in"),
    }, gives={})},
    failures=("gateway.mail_failed", "gateway.not_allowed", "gateway.key_missing", "gateway.connection_opened"),
    side_effects="A message is sent to the user's own address", bound=30)
