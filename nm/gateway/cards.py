"""The cards the gateway provides (docs/03_design/part-11-gateway.md, section 3). Each grows to its full version 1 as the slices that need it
are built (docs/04_build_plan.md, section 6)."""
from __future__ import annotations

import hashlib
import json

from nm.shared.cards import Card, Task, fingerprint, identifier, many, one_of, optional, required, step_name, whole_number, words, written_as, yes_or_no

JOBS = ("lead",)
EFFORTS = ("low", "medium", "high")
PROVIDERS = ("google", "microsoft")
_model_name = written_as("a model's name", r"[a-z0-9][a-z0-9.:_-]{0,63}")


def version_fingerprint(*, job: str, model: str, effort: str, instructions: str) -> str:
    """One fingerprint of a job's instructions, its model and how hard it reasons. Changing any one of them is a new version (FR-36)."""
    return hashlib.sha256(json.dumps([job, model, effort, instructions], ensure_ascii=False).encode("utf-8")).hexdigest()


H29 = Card(
    "H29", "A model call", "gateway", "the engine and the paper reader",
    "Every call to a model.",
    # Tools, page images, the model's own working between rounds, the list, the balance and the real provider come from S34 on.
    {"call_model": Task("Sends one call to the approved model, and gives back what it wrote, what it used and what it cost.", takes={
        "version": required(fingerprint(), "the fingerprint of the approved version used"),
        "job": required(one_of(*JOBS), "the job the instructions are for"),
        "model": required(_model_name, "the model"),
        "effort": required(one_of(*EFFORTS), "how hard it reasons"),
        "instructions": required(words(), "the instructions, in full"),
        "material": required(many(words()), "what it is given to read, in order: what does not change first"),
        "shape": optional(words(), "where code acts on the output, the shape it must have, as a JSON Schema"),
        "turn": required(identifier("turn"), "the turn"),
        "step": required(step_name(), "the step's stable name"),
        "account": required(identifier("user"), "the account"),
        "matter": required(identifier("matter"), "the matter"),
    }, gives={
        "output": required(words(), "what the model wrote, as it came"),
        "model": required(_model_name, "the model that the provider used"),
        "tokens_in": required(whole_number(), "what it was sent"),
        "tokens_out": required(whole_number(), "what it wrote"),
        "cost": required(whole_number(), "in millionths of a US dollar"),
    })},
    failures=("access.allowance_used", "access.suspended", "gateway.provider_temporary", "gateway.provider_refused",
              "gateway.instructions_not_approved", "gateway.not_allowed", "gateway.key_missing", "gateway.connection_opened"),
    side_effects="The provider is paid for the call", bound=600)

H33 = Card(
    "H33", "Signing in", "gateway", "front door",
    "Learn who the user is from Google or Microsoft.",
    {"who_is": Task("Exchanges what the provider gave the browser for who the person is, and nothing more.", takes={
        "provider": required(one_of(*PROVIDERS), "Google or Microsoft"),
        "code": required(written_as("what the provider gave the browser", r"[\x21-\x7e]{1,4096}"), "the provider's code"),
        "check": required(written_as("the value NM set when the sign-in began", r"[A-Za-z0-9_-]{20,200}"), "the check value"),
        "request": required(identifier("request"), "the number of this sign-in"),
    }, gives={
        "number": required(written_as("the provider's own number for the account", r"[\x21-\x7e]{1,255}"), "it never changes"),
        "email": required(words(), "the email address"),
        "confirmed": required(yes_or_no(), "whether the provider has itself confirmed the address"),
    })},
    failures=("gateway.provider_temporary", "gateway.provider_refused", "gateway.key_missing", "gateway.connection_opened"),
    side_effects="None", bound=30)
