"""The model port. PRD §7.4.

THE RULE THIS FILE EXISTS TO ENFORCE
------------------------------------
Steps declare a TIER. They never name a model. Everything about provider
independence follows from that one rule, so the vocabulary here is the
product's -- prompt, schema, tier, cacheable prefix -- and never any
provider's parameter names.

If this port ever exposes OpenAI's parameter shapes, its tool-call JSON, or
its `logprobs`, then it is OpenAI wearing an interface and the second adapter
will not fit it. The contract is the INTERSECTION of what providers offer.

FOUR TIERS, NOT TWO
-------------------
Two tiers cannot express two rules the spec already commits to:

  * `judge` must resolve to a model DIFFERENT from the one under test. With
    only routine/hard, a judged run on a `hard` step would be graded by the
    model that wrote it -- the correlated-failure case tenet P4 exists to
    prevent.
  * `embed` has an entirely different lifecycle. Changing it invalidates every
    vector in the corpus, so it is read and verified, never chosen at run time.
"""
from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Protocol, runtime_checkable

from nm.shared.budget_contracts import Completion
from nm.shared.text_contracts import refuses_blank_text


class Tier(str, Enum):
    """What a step declares instead of a model."""

    ROUTINE = "routine"
    HARD = "hard"
    JUDGE = "judge"
    EMBED = "embed"


# ---------------------------------------------------------------- errors ---
# Providers signal these differently. The port raises the same small set so the
# retry, degrade, and fail-the-need-not-the-turn policies in PRD §7.4.4 hold
# identically whichever adapter is live.


class ModelError(Exception):
    """Base for every failure the port normalises."""

    def __init__(self, message: str, *, usage: Usage | None = None,
                 latency_ms: int = 0, retries: int = 0) -> None:
        super().__init__(message)
        # A rejected response still cost money. Never lose its receipt merely
        # because its arguments or stop reason were refused after dispatch.
        self.usage = usage
        self.latency_ms = latency_ms
        self.retries = retries


class RateLimited(ModelError):
    """Transient. Bounded retry with backoff, and the retries are counted."""


class UsageLimitReached(ModelError):
    """The provider's account has no credit or quota left (owner decision P51, 25 Oct 2026).

    NOT A RATE LIMIT: waiting does not help, so it is never retried, and the engine names it
    where it would otherwise say the service did not respond. What NM tells an advocate is
    USAGE_LIMIT_MESSAGE; the provider's own words stay in the diagnostics.
    """


#: What NM tells an advocate when that happens (owner, 25 Oct 2026: like Claude's own usage
#: limits message), as a sentence and as the clause where a lost step is explained. These two
#: are the only places the words are written.
USAGE_LIMIT_MESSAGE = "You have run out of your usage limits. Please upgrade to continue accessing NM."
USAGE_LIMIT_WORDS = "you have run out of your usage limits; please upgrade to continue accessing NM"
#: What NM tells an advocate when the AI service rejected NM's own request outside a turn (plan AN.52, 52i2, D215): reading a
#: paper or a recording, dictation, a message read while a matter waits. As a sentence and as the clause a page or recording
#: keeps as its reason. Never "just now": the same request is rejected again until the installation is put right. These two are
#: the only places the words are written; a turn says it in its own stop (nm/core_engine/turn.py, STOPS["request_rejected"]).
REQUEST_REJECTED_MESSAGE = ("The AI service rejected NM's own request. That is a fault in how this installation of NM is set "
                            "up, or in NM, and not in what you sent; whoever runs this installation needs to put it right.")
REQUEST_REJECTED_WORDS = ("the AI service rejected NM's own request - a fault in how this installation of NM is set up, or in "
                          "NM, and not in what you sent; it can be tried again once that is put right")


class ProviderUnavailable(ModelError):
    """The provider could not be reached. Fail the NEED, never the turn."""


class OutputTruncated(ModelError):
    """The provider stopped because it ran out of output room. BK-49-AC1.

    A TYPED ERROR AND NEVER A SHORT ANSWER, which is the line
    `ContextOverflow` below already draws for the other end of the same
    problem. It is raised where the caller asked for a complete result;
    `ModelResult.completion` carries the same fact where the caller asked for
    whatever arrived. Two ways to learn it, one place that decides it.
    """


class ContextOverflow(ModelError):
    """The prompt exceeds the tier's declared budget.

    A typed error, NEVER a truncation. Silent truncation produces an answer
    that looks complete and was reasoned from a fraction of the material.
    """


class ContentRefused(ModelError):
    """The provider declined on content grounds.

    Surfaced as itself and never reported as a legal finding: a refusal about
    a violent assault is a provider behaviour, not a fact about the matter.
    """


class SchemaViolation(ModelError):
    """Structured output did not satisfy the schema after bounded retry.

    A rejected object is never an accepted read. An adapter may attach an
    unambiguous completed structured receipt solely as quarantined evidence.
    An opt-in owner must validate each independent proposal and still obtain
    semantic admission before using it; unsupported values remain rejected.
    """

    def __init__(self, message: str, *, usage: Usage | None = None,
                 latency_ms: int = 0, retries: int = 0,
                 rejected_result: ModelResult | None = None) -> None:
        if rejected_result is not None:
            if (not isinstance(rejected_result, ModelResult)
                    or rejected_result.completion is not Completion.COMPLETE
                    or rejected_result.text is not None
                    or not isinstance(rejected_result.data, dict)
                    or not isinstance(rejected_result.tier, Tier)
                    or not isinstance(rejected_result.usage, Usage)
                    or type(rejected_result.latency_ms) is not int
                    or rejected_result.latency_ms < 0
                    or type(rejected_result.retries) is not int
                    or rejected_result.retries < 0):
                raise ValueError("Quarantine requires a completed structured model receipt")
            try:
                snapshot = json.loads(json.dumps(rejected_result.data, allow_nan=False))
            except (TypeError, ValueError) as exc:
                raise ValueError("Quarantine requires unambiguous JSON object data") from exc
            if snapshot != rejected_result.data:
                raise ValueError("Quarantine requires unambiguous JSON object data")
            if (usage is not None and usage != rejected_result.usage
                    or latency_ms not in (0, rejected_result.latency_ms)
                    or retries not in (0, rejected_result.retries)):
                raise ValueError("Quarantine must retain the rejected response accounting")
            usage = rejected_result.usage
            latency_ms = rejected_result.latency_ms
            retries = rejected_result.retries
        super().__init__(message, usage=usage, latency_ms=latency_ms, retries=retries)
        # Keep the error boundary and a private snapshot: later correction
        # cannot mutate what was actually received or turn it into success.
        self.rejected_result = deepcopy(rejected_result)


class TierUnavailable(ModelError):
    """The requested tier cannot be served and no downgrade was authorised."""


class ConfigurationError(ModelError):
    """The model configuration is refused at startup rather than used.

    Raised for an unpinned alias, an unlisted provider, or a `judge` tier that
    resolves to the model under test.
    """


class RequestRejected(ConfigurationError):
    """THE PROVIDER REJECTED NM'S OWN REQUEST (plan AN.52, 52i, D215): it answered
    that the request was malformed, not authorised, or named a model it does not
    have. That is a fault in this installation's settings or in NM's code, not an
    outage: the same request will be rejected again, so nothing sends it again,
    and nothing goes on as if the service had merely been away. It is a
    ConfigurationError still, so a caller that is not a turn handles it as it
    did; a turn stops on it (nm/core_engine/calls.py).
    """


# ------------------------------------------------------------- data types ---


PAGE_IMAGE_TYPES = ("image/jpeg", "image/png")
MAX_PAGE_IMAGE_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class PageImage:
    """One page of an advocate's own document, drawn as an image, for the model to
    read (owner decision, 15 Oct 2026: scanned pages are read by the model).

    Only a route bound for reading pages sends one; every other route refuses it.
    """

    media_type: str
    data: bytes = field(repr=False)

    def __post_init__(self) -> None:
        if (self.media_type not in PAGE_IMAGE_TYPES or not isinstance(self.data, bytes)
                or not 0 < len(self.data) <= MAX_PAGE_IMAGE_BYTES):
            raise ValueError("A page image is a JPEG or PNG of at most 8 MB")


#: Audio a transcription request may carry (OpenAI's file limit, owner decisions 15 Oct 2026).
MAX_AUDIO_BYTES = 25 * 1024 * 1024
AUDIO_TYPES = ("audio/mpeg", "audio/mp4", "audio/wav", "audio/webm")


# A recording in which nothing was heard is said by an empty text, so `text` is exempt; the provider and model name the call.
@refuses_blank_text("text")
@dataclass(frozen=True)
class Transcription:
    """What a speech model heard in one recording, and the call's receipt."""

    text: str
    provider: str
    model: str
    latency_ms: int
    retries: int = 0
    languages: tuple[str, ...] = ()
    usage: Mapping[str, Any] = field(default_factory=dict)


#: How hard a model may be asked to reason for one call (plan AN.28, D4); max where the advocate chooses it for a turn (plan AN.33,
#: D23: the highest level the models an advocate may choose accept, read on OpenAI's model pages on 1 Nov 2026).
EFFORTS = ("low", "medium", "high", "max")


@dataclass(frozen=True)
class Prompt:
    """A prompt in the product's vocabulary.

    `system` is the CACHEABLE PREFIX. An adapter that supports prompt caching
    uses it; one that does not no-ops and reports zero cache hits. The product
    must not behave differently, only cost differently -- which is why the
    prefix must stay stable across calls, and therefore why matter-specific
    content belongs in `user`, never in `system`.
    """

    user: str
    system: str | None = None
    operation: str = ""
    """Internal task identity; never inferred from prompt words or user text."""
    images: tuple[PageImage, ...] = field(default=(), repr=False)
    """Page images that follow `user`; sent only on a route bound for reading pages."""
    effort: str | None = None
    """How hard the model reasons for this call - one of EFFORTS - where the provider takes it; None for the adapter's own
    setting (plan AN.28, D4). An adapter whose provider takes none ignores it: the product behaves the same, only its cost and
    care differ."""
    cache_through: int = 0
    """How many leading characters of `user` are material every call of a kind carries alike - the conversation with its papers -
    which an adapter that caches may mark for reuse; 0 for none (plan AN.28, 6c). Like the system prefix, it changes cost only."""
    cache_also: tuple[int, ...] = ()
    """Further offsets into `user`, each beyond cache_through and the one before, up to the end of `user`: material that the calls
    of a kind made about one piece carry alike beyond what every call carries (plan AN.31) - which an adapter that caches may mark
    too; () for none. It changes cost only."""
    reply_allowed: bool = False
    """Whether the answer to a tool call may be words alone (D526 (1): the lead replies without an action). False requires a
    tool call, as every other caller of the port does."""

    def __post_init__(self) -> None:
        if not self.user or not self.user.strip():
            raise ValueError("Prompt.user must not be empty")
        if not isinstance(self.images, tuple) or any(not isinstance(i, PageImage) for i in self.images):
            raise ValueError("Prompt.images holds page images only")
        if self.effort is not None and self.effort not in EFFORTS:
            raise ValueError(f"Prompt.effort is one of {EFFORTS}")
        if type(self.cache_through) is not int or not 0 <= self.cache_through <= len(self.user):
            raise ValueError("Prompt.cache_through marks a prefix of user")
        if not isinstance(self.cache_also, tuple) or any(type(mark) is not int for mark in self.cache_also) or (
                self.cache_also and (not self.cache_through or list(self.cache_also) != sorted(set(self.cache_also))
                                     or not self.cache_through < self.cache_also[0] or self.cache_also[-1] > len(self.user))):
            raise ValueError("Prompt.cache_also marks longer and longer prefixes of user beyond cache_through")


@dataclass(frozen=True)
class Usage:
    """Normalised accounting. PRD §7.4.2.

    One shape across every provider, or TurnMetrics becomes provider-shaped and
    the cost baseline stops comparing across a switch. Provider-native extras
    are carried opaquely for diagnostics and are never read by the core.
    """

    tokens_in: int
    tokens_out: int
    cost_usd: float
    cached_tokens: int = 0
    provider_extra: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if any(type(value) is not int or value < 0 for value in (
                self.tokens_in, self.tokens_out, self.cached_tokens)):
            raise ValueError("Usage token counts must be nonnegative integers")
        if (type(self.cost_usd) not in (int, float) or not math.isfinite(self.cost_usd)
                or self.cost_usd < 0):
            raise ValueError("Usage cost must be finite and nonnegative")
        if self.cached_tokens > self.tokens_in:
            raise ValueError("Cached tokens cannot exceed total input tokens")
        if not isinstance(self.provider_extra, Mapping):
            raise ValueError("Provider accounting metadata must be a mapping")


@dataclass(frozen=True)
class ModelResult:
    text: str | None
    data: dict[str, Any] | None
    tier: Tier
    provider: str
    model: str
    usage: Usage
    latency_ms: int
    retries: int = 0
    downgraded_from: Tier | None = None
    read: str = ""
    """WHICH READ this answered, set where a downgrade is recorded, so the
    disclosure can say which check ran on the cheaper tier instead of assuming
    it was a date read. Empty where nothing needed it."""
    completion: Completion = Completion.NOT_ESTABLISHED
    """HOW THE PROVIDER STOPPED, and the default is not `COMPLETE`. BK-49-AC1.

    A provider that stops at the token limit returns prose ending mid-sentence,
    or JSON that happens to close its braces; both parse, and what is missing
    left no trace. An adapter that did not look and a provider that cut the
    answer off are indistinguishable downstream, so silence here reads as NOT
    ESTABLISHED rather than as finished."""

    def __post_init__(self) -> None:
        if self.text is None and self.data is None:
            raise ValueError("ModelResult carries neither text nor data")

    @property
    def usable(self) -> bool:
        """Whether legal work may rest on this. ONE OWNER, so no consumer
        decides for itself what counts as a finished answer."""
        return self.completion.usable_for_legal_work

    @property
    def was_downgraded(self) -> bool:
        """A downgrade is NEVER silent -- it is recorded, surfaced, and where it
        touched a judgement-tier output, stated in the answer."""
        return self.downgraded_from is not None


@dataclass(frozen=True)
class EmbeddingResult:
    vectors: tuple[tuple[float, ...], ...]
    model: str
    provider: str
    usage: Usage


@dataclass(frozen=True)
class ToolDefinition:
    """A named product capability, never a provider-native function object."""

    name: str
    description: str
    parameters: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", self.name):
            raise ValueError("A tool needs a portable identifier")
        if not self.description.strip():
            raise ValueError("A tool needs a description")
        if self.parameters.get("type") != "object":
            raise ValueError("Tool arguments must be an object")
        _require_tool_schema(self.parameters)


@dataclass(frozen=True)
class ToolCall:
    """A proposal, not authority to execute it. The harness owns permission."""

    call_id: str
    name: str
    arguments: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.call_id, str) or not self.call_id.strip():
            raise SchemaViolation("A tool call needs a correlation identity")
        if not isinstance(self.name, str) or not self.name.strip():
            raise SchemaViolation("A tool call needs a name")
        if not isinstance(self.arguments, dict):
            raise SchemaViolation("Tool arguments must be an object")


@dataclass(frozen=True)
class ToolMessage:
    """An append-only, provider-neutral conversation message.

    Tool text contains a harness-produced receipt, not a second user instruction.
    Its correlation id must resolve an outstanding assistant proposal.
    """

    role: str
    text: str = ""
    calls: tuple[ToolCall, ...] = ()
    call_id: str | None = None
    carried: tuple[str, ...] = ()
    """An assistant message's ToolCallResult.carried, passed back unchanged so that the model goes on from its own reasoning
    (D495); never read by the core."""

    def __post_init__(self) -> None:
        if self.role not in {"user", "assistant", "tool"}:
            raise ValueError("Unknown tool conversation role")
        if not isinstance(self.text, str):
            raise ValueError("Tool conversations carry text only")
        if self.calls and self.role != "assistant":
            raise ValueError("Only the assistant can propose tool calls")
        if not isinstance(self.carried, tuple) or any(not isinstance(item, str) or not item for item in self.carried):
            raise ValueError("What a proposal carries is the provider's own items, each as text")
        if self.carried and self.role != "assistant":
            raise ValueError("Only the assistant's proposal carries the provider's items")
        if self.role == "tool":
            if not self.call_id or not self.call_id.strip() or not self.text.strip():
                raise ValueError("A tool result needs its call id and receipt")
        elif self.call_id is not None:
            raise ValueError("Only tool receipts carry a result correlation id")
        elif not self.text.strip() and not self.calls:
            raise ValueError("A conversation message cannot be empty")


@dataclass(frozen=True)
class ToolCallResult:
    """Finished model proposal. Legal release still requires the harness."""

    text: str | None
    calls: tuple[ToolCall, ...]
    tier: Tier
    provider: str
    model: str
    usage: Usage
    latency_ms: int
    retries: int = 0
    completion: Completion = Completion.NOT_ESTABLISHED
    carried: tuple[str, ...] = ()
    """The provider's own record of this proposal - the model's reasoning, encrypted, with the proposal as the provider gave it -
    each item as JSON text, where the provider gives one (D495, 9 Dec 2026). Opaque: the core never reads it; it saves it with the
    work and passes it back on the assistant message (ToolMessage.carried), so the next call goes on from the model's own reasoning
    while the provider stores nothing. () where the provider gives none."""

    def __post_init__(self) -> None:
        if not self.calls and not (self.text or "").strip():
            raise SchemaViolation("The model proposed neither a tool nor text")
        if not isinstance(self.carried, tuple) or any(not isinstance(item, str) or not item for item in self.carried):
            raise SchemaViolation("What a proposal carries is the provider's own items, each as text")

    @property
    def usable(self) -> bool:
        return self.completion.usable_for_legal_work


def tool_request_text(prompt: Prompt, tools: tuple[ToolDefinition, ...],
                      messages: tuple[ToolMessage, ...]) -> str:
    """One canonical representation for accounting and replay identity."""
    return json.dumps({
        "prompt": {"user": prompt.user, "system": prompt.system,
                   "operation": prompt.operation,
                   **({"reply_allowed": True} if prompt.reply_allowed else {})},
        "tools": [{"name": t.name, "description": t.description,
                   "parameters": on_the_wire(t.parameters)} for t in tools],
        "messages": [{"role": m.role, "text": m.text, "call_id": m.call_id,
                      "calls": [{"call_id": c.call_id, "name": c.name,
                                 "arguments": dict(c.arguments)} for c in m.calls],
                      **({"carried": list(m.carried)} if m.carried else {})}
                     for m in messages],
    }, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def require_tool_request(tools: tuple[ToolDefinition, ...],
                         messages: tuple[ToolMessage, ...]) -> None:
    """No ambiguous tools or orphan/duplicate/missing execution receipts."""
    names = [t.name for t in tools]
    if not names or len(set(names)) != len(names):
        raise ValueError("A tool request needs a nonempty unique tool registry")
    for tool in tools:
        _require_tool_schema(tool.parameters)
    validate_tool_history(messages)


def validate_tool_history(messages: tuple[ToolMessage, ...], *,
                          allow_pending: bool = False) -> tuple[str, ...]:
    """Validate correlation once; context may observe a not-yet-served round."""
    pending: set[str] = set()
    seen: set[str] = set()
    for message in messages:
        if message.role == "tool":
            if message.call_id not in pending:
                raise ValueError("A tool receipt has no outstanding call")
            pending.remove(message.call_id)
        else:
            if pending:
                raise ValueError("Tool proposals need all receipts before continuing")
            for call in message.calls:
                if call.call_id in seen:
                    raise ValueError("Tool correlation identities cannot be reused")
                seen.add(call.call_id)
                pending.add(call.call_id)
    if pending and not allow_pending:
        raise ValueError("Tool proposals are missing execution receipts")
    return tuple(sorted(pending))


def require_tool_calls(calls: tuple[ToolCall, ...],
                       tools: tuple[ToolDefinition, ...],
                       messages: tuple[ToolMessage, ...] = ()) -> None:
    """Validate proposals; this neither grants authority nor runs a tool."""
    registry = {tool.name: tool for tool in tools}
    seen = {c.call_id for m in messages for c in m.calls}
    for call in calls:
        if call.call_id in seen:
            raise SchemaViolation("A tool call reused a correlation identity")
        seen.add(call.call_id)
        if call.name not in registry:
            raise SchemaViolation(f"Undeclared tool {call.name!r} was proposed")
        require_schema(dict(call.arguments), registry[call.name].parameters)


# ------------------------------------------------------------------ port ---


# ------------------------------------------------- the port's own validator ---


# WHY THIS IS IN THE PORT AND NOT IN AN ADAPTER
#
# It was in `scripted.py`, and only the scripted adapter called it. The
# OpenAI adapter parsed the JSON and returned it -- and the provider runs
# with `strict` off -- so on the path that actually ships, an `enum` in a
# schema was decoration. A role read declaring eleven permitted values
# came back "claimant" and reached the core.
#
# A guard that is right in the double and absent from the real adapter is
# not a guard, and E-005 could not see the difference because the contract
# suite never asserted that an out-of-enum value is refused.
#
# The port owns its contract. Every adapter calls this.
#: Keys THIS PRODUCT adds to a declared schema for its own use.
#:
#: They are ours, they are namespaced so they cannot be mistaken for JSON
#: Schema, and they are STRIPPED at the provider boundary by `on_the_wire`.
def estimate_tokens(text: str) -> int:
    """A deliberately crude, deterministic estimate.

    Not a real tokenizer: a guard whose threshold moves with a tokenizer's
    version is a guard that fails differently across releases. It errs
    toward over-counting, so a guard trips before the provider's hard limit
    rather than after it.

    ON THE PORT AND NOT IN AN ADAPTER. It lived in
    `nm/shared/model_budget.py`, and BK-29 needed it in `nm/core` to
    derive a read's token ceiling from what the read was shown --
    `layercheck` refused that within the minute, correctly: `core` may not
    import `adapters`.

    Copying it into core would have been the second owner for "how big is
    this", and the two would have drifted the first time either was tuned.
    How a prompt is measured is a property of the MODEL INTERFACE, which is
    what this module is.
    """
    return max(1, len(text) // 4)


NM_SCHEMA_KEYS = ("x-nm-read", "x-nm-fixed-inventory", "x-nm-empty-metadata")


def on_the_wire(schema) -> dict:
    """The schema as the PROVIDER sees it. Our metadata removed.

    WHY THIS EXISTS, MEASURED ON 31 AUGUST 2026
    --------------------------------------------
    The scripted provider needs to know which read a schema is, so a key was
    added to each schema naming it. It was called `title`, which is ordinary
    JSON Schema, and the whole schema was passed to OpenAI verbatim.

    The live date read then stopped returning `events` — every call raised
    `SchemaViolation: required property 'events' is missing`. Because
    `SchemaViolation` is a `ModelError`, the engine caught it, fired G-MODEL
    `unavailable`, and returned no rows. NO DATED FACT WAS CREATED ON ANY LIVE
    TURN, and since that path fires a gate rather than recording a violation,
    nothing in the output said so. Limitation was NOT_COMPUTED on every served
    turn for want of an accrual date, which read as an ordinary silence.

    The entire offline suite was green throughout, because the scripted
    provider answers from the key and never validates the way the real one
    does. CLAUDE.md §8: a guard that is right in the core and wrong at the
    composition root is not a guard.

    So our metadata is namespaced `x-nm-*` — obviously not JSON Schema, and
    impossible to mistake for something the provider should see — and this is
    the one place it comes off. A future key is covered by adding it to
    `NM_SCHEMA_KEYS`, not by remembering to strip it at each adapter.
    """
    def strip(value):
        if isinstance(value, dict):
            out = {k: strip(v) for k, v in value.items() if k not in NM_SCHEMA_KEYS}
            # A CLOSED LIST THE PROVIDER CANNOT COMPILE IS SENT OPEN. Strict
            # structured output refuses a double quotation mark inside an enum
            # value, and a list built from real words -- a step quoting a
            # provision, an advocate's sentence quoting a letter -- refused the
            # whole call (the Farah Begum turn, 30 September 2026). Every read that
            # closes a list from text also checks the answer itself, so the list
            # goes open here, once, for every schema.
            if any(isinstance(v, str) and '"' in v for v in out.get("enum") or ()):
                out.pop("enum")
            return out
        if isinstance(value, list):
            return [strip(v) for v in value]
        return value
    wire = strip(dict(schema))

    def check_objects(spec, path):
        if not isinstance(spec, dict):
            raise ConfigurationError(f"Structured wire schema {path} must be an object")
        kinds = spec.get("type")
        if kinds == "object" or isinstance(kinds, list) and "object" in kinds:
            properties = spec.get("properties", {})
            required = spec.get("required", [])
            if spec.get("additionalProperties") is not False:
                raise ConfigurationError(
                    f"Structured wire schema {path} must close additional properties")
            if (not isinstance(properties, dict) or not isinstance(required, list)
                    or any(not isinstance(name, str) for name in required)
                    or len(required) != len(set(required))
                    or set(required) != set(properties)):
                raise ConfigurationError(
                    f"Structured wire schema {path} must require each declared property "
                    "exactly once")
            for name, child in properties.items():
                check_objects(child, f"{path}.{name}")
        if "items" in spec:
            check_objects(spec["items"], f"{path}[]")
        if "anyOf" in spec:
            alternatives = spec["anyOf"]
            if not isinstance(alternatives, list) or not alternatives:
                raise ConfigurationError(
                    f"Structured wire schema {path}.anyOf needs declared alternatives")
            for index, child in enumerate(alternatives):
                check_objects(child, f"{path}.anyOf[{index}]")
        if "$defs" in spec:
            if not isinstance(spec["$defs"], dict):
                raise ConfigurationError(f"Structured wire schema {path}.$defs must be an object")
            for name, child in spec["$defs"].items():
                check_objects(child, f"{path}.$defs.{name}")

    # Check only the known strict transport invariants here. Do not reuse the
    # narrower executable-tool grammar or tighten historical data validation.
    # An invalid NM-authored schema is configuration failure, not rejected model
    # output; it must fail before transport authorization or spending reservation.
    if wire.get("type") != "object" or "anyOf" in wire:
        raise ConfigurationError("Structured wire schema root must be an object without anyOf")
    check_objects(wire, "$")
    return wire


def canonical_schema_data(data: Any, schema: Mapping[str, Any]) -> Any:
    """Copy a wire value, removing only schema-declared empty unused metadata.

    This is a transport allowance, not fact repair. The generation schema still
    offers only applicable fields. Original provider data remains available for
    auditing; populated/unknown fields survive and fail ordinary validation.
    """
    if isinstance(data, dict):
        properties = schema.get("properties", {})
        empty = schema.get("x-nm-empty-metadata", {})
        if (not isinstance(empty, dict) or set(empty).intersection(properties)
                or any(kind not in ("array", "string") for kind in empty.values())):
            raise ValueError("Empty metadata must declare only unused array/string fields")
        result = {}
        for key, value in data.items():
            kind = empty.get(key)
            if ((kind == "array" and isinstance(value, list) and not value)
                    or (kind == "string" and isinstance(value, str) and not value.strip())):
                continue
            result[key] = (canonical_schema_data(value, properties[key])
                           if key in properties else value)
        return result
    if isinstance(data, list) and "items" in schema:
        return [canonical_schema_data(value, schema["items"]) for value in data]
    return data


def require_schema(data: Any, schema: Mapping[str, Any]) -> None:
    """The subset of JSON Schema the port promises across providers.

    Deliberately small: the port contract is the INTERSECTION of what providers
    offer, and a validator richer than that intersection would let a call site
    depend on something the next adapter cannot honour.
    """
    _require_type("result", canonical_schema_data(data, schema), schema)


_TYPES = {"string": str, "integer": int, "number": (int, float),
          "boolean": bool, "object": dict, "array": list, "null": type(None)}


def _require_type(key: str, value: Any, spec: Mapping[str, Any]) -> None:
    if "anyOf" in spec:
        alternatives = spec["anyOf"]
        if (not isinstance(alternatives, list) or not alternatives
                or any(not isinstance(branch, dict) for branch in alternatives)):
            raise ValueError("Structured alternatives require nonempty declared schemas")
        failures = []
        for branch in alternatives:
            try:
                _require_type(key, canonical_schema_data(value, branch), branch)
            except SchemaViolation as exc:
                failures.append(str(exc))
            else:
                break
        else:
            raise SchemaViolation(
                f"property {key!r} matches no declared alternative: " + "; ".join(failures))
    want = spec.get("type")
    choices = want if isinstance(want, list) else [want]
    known = [kind for kind in choices if isinstance(kind, str) and kind in _TYPES]
    matches = any(isinstance(value, _TYPES[kind])
                  and not (kind in ('integer', 'number') and isinstance(value, bool))
                  for kind in known)
    if known and not matches:
        raise SchemaViolation(
            f"property {key!r} should be {want}, got {type(value).__name__}")
    if "enum" in spec and value not in spec["enum"]:
        # An unrecognised value is treated as ABSENT, never as valid.
        raise SchemaViolation(
            f"property {key!r} value {value!r} is outside the permitted "
            f"vocabulary {spec['enum']}")
    if isinstance(value, float) and not math.isfinite(value):
        raise SchemaViolation(f"property {key!r} is not a finite JSON number")
    if type(value) in (int, float):
        if "minimum" in spec and value < spec["minimum"]:
            raise SchemaViolation(f"property {key!r} is below its minimum")
        if "maximum" in spec and value > spec["maximum"]:
            raise SchemaViolation(f"property {key!r} exceeds its maximum")
    if isinstance(value, dict):
        for required in spec.get("required", ()):
            if required not in value:
                raise SchemaViolation(f"required property {key}.{required!s} is missing")
        properties = spec.get("properties", {})
        if spec.get("additionalProperties") is False:
            if set(value) - set(properties):
                raise SchemaViolation(f"property {key!r} carries undeclared properties")
        for name, child in properties.items():
            if name in value:
                _require_type(f"{key}.{name}", value[name], child)
    if isinstance(value, list) and "items" in spec:
        for index, child in enumerate(value):
            _require_type(f"{key}[{index}]", child, spec["items"])
    if isinstance(value, list):
        if len(value) < spec.get("minItems", 0):
            raise SchemaViolation(f"property {key!r} has too few items")
        if "maxItems" in spec and len(value) > spec["maxItems"]:
            raise SchemaViolation(f"property {key!r} has too many items")
    if isinstance(value, str) and len(value) < spec.get("minLength", 0):
        raise SchemaViolation(f"property {key!r} is too short")


def _require_tool_schema(spec: Mapping[str, Any]) -> None:
    """Refuse unsupported/loosely defined executable parameters at registration.

    Strict parameter schemas are the portable intersection. Optional parameters
    have a nullable type, not absent fields silently guessed by an adapter.
    """
    supported = {"type", "properties", "required", "additionalProperties", "items",
                 "enum", "description", "title", "minItems", "maxItems", "minLength",
                 "minimum", "maximum",
                 *NM_SCHEMA_KEYS}
    if set(spec) - supported:
        raise ValueError("Tool schema contains a constraint this port cannot validate")
    kinds = spec.get("type")
    kinds = kinds if isinstance(kinds, list) else [kinds]
    if not kinds or any(kind not in _TYPES for kind in kinds):
        raise ValueError("A tool parameter needs a supported explicit type")
    for name in ("minimum", "maximum"):
        if name in spec and (not set(kinds) <= {"number", "integer", "null"}
                             or type(spec[name]) not in (int, float)
                             or not math.isfinite(spec[name])):
            raise ValueError("Numeric tool bounds need finite numbers on numeric parameters")
    if "minimum" in spec and "maximum" in spec and spec["minimum"] > spec["maximum"]:
        raise ValueError("A tool minimum cannot exceed its maximum")
    if "object" in kinds:
        properties = spec.get("properties", {})
        required = spec.get("required", [])
        if (spec.get("additionalProperties") is not False
                or set(required) != set(properties) or len(required) != len(set(required))):
            raise ValueError("Tool objects must be closed with every field required")
        for child in properties.values():
            _require_tool_schema(child)
    if "array" in kinds:
        if not isinstance(spec.get("items"), dict):
            raise ValueError("Tool arrays need a recursively checked item schema")
        _require_tool_schema(spec["items"])


@runtime_checkable
class ModelPort(Protocol):
    """What the core declares. Adapters implement it; the core never imports one."""

    @property
    def provider(self) -> str:
        """The provider name this adapter serves, for TurnMetrics."""
        ...

    def resolved_model(self, tier: Tier) -> str:
        """The pinned, dated snapshot this tier resolves to.

        Never a floating alias: providers move aliases, and a moved metric must
        be distinguishable from a regression you caused.
        """
        ...

    def context_budget(self, tier: Tier) -> int:
        """Tokens a step may build to for this tier.

        The budget belongs to the PORT, not to the provider, and is chosen as
        what the smallest supported provider can hold. A prompt built to fill
        one provider's window does not port, and discovering that at switch
        time defeats the whole design.
        """
        ...

    def complete(self, prompt: Prompt, tier: Tier, *,
                 max_tokens: int | None = None) -> ModelResult:
        ...

    def structured(
        self,
        prompt: Prompt,
        schema: Mapping[str, Any],
        tier: Tier,
        *,
        max_tokens: int | None = None,
    ) -> ModelResult:
        """Structured output, abstracted HERE rather than at the call site.

        Providers differ on JSON mode, tool use, and schema enforcement. A call
        site that constructs a provider-specific tool definition has leaked the
        provider into the core.
        """
        ...

    def embed(self, texts: tuple[str, ...]) -> EmbeddingResult:
        ...

    def tool_call(self, prompt: Prompt, tools: tuple[ToolDefinition, ...], tier: Tier, *,
                  messages: tuple[ToolMessage, ...] = (),
                  max_tokens: int | None = None) -> ToolCallResult:
        """Choose text or product-tool proposals from an append-only conversation.

        Providers translate messages and call formats internally. The harness,
        not this port, decides whether a validated proposal may execute/release.
        """
        ...
