"""The OpenAI adapter.

It translates the port's vocabulary into this provider's. Nothing above it
knows that `system` becomes a message role, that structured output uses
`response_format`, or that rate limits arrive as a 429 -- which is the whole
point: that knowledge lives here and nowhere else.

The `openai` package is imported LAZILY, inside the constructor. Importing it
at module scope would make `nm.adapters.model` unimportable without the extra
installed, and the scripted adapter -- which every class-A test depends on --
lives in the same package.
"""
from __future__ import annotations

import base64
import hashlib
import json
import ssl
import sys
import threading
import time
from collections.abc import Callable, Mapping
from typing import Any
from types import SimpleNamespace

from nm.shared.budget_contracts import Completion
from nm.shared.external_ai_contracts import ModelPermissionRefused
from nm.shared.model_budget import guard_budget, guard_tool_budget
from nm.shared.model_call_budget import CallBudget, SessionCallBudget
from nm.shared.model_config import (
    CONTEXT_BUDGET,
    MAX_OUTPUT,
    ModelConfig,
    TierConfig,
    require_priced_snapshot,
    token_pricing,
)
from nm.shared.model_port import (
    AUDIO_TYPES,
    MAX_AUDIO_BYTES,
    ConfigurationError,
    ContentRefused,
    EmbeddingResult,
    ModelError,
    ModelResult,
    OutputTruncated,
    Prompt,
    ProviderUnavailable,
    SchemaViolation,
    Tier,
    ToolCall,
    ToolCallResult,
    ToolDefinition,
    ToolMessage,
    Transcription,
    Usage,
    on_the_wire,
    require_schema,
    require_tool_calls,
)
from nm.shared.text_contracts import snippet
from nm.shared.model_transport import normalise_error, request_with_retries
from nm.shared.text_contracts import blank

#: HOW A PROVIDER SAYS IT STOPPED, mapped to what that means for legal work.
#:
#: ONE TABLE RATHER THAN A COMPARISON AT EACH CALL SITE. The reason the length
#: stop went unnoticed for as long as it did is that exactly one reason was
#: ever compared, in one place, and nothing enumerated the rest.
#:
#: AN UNRECOGNISED REASON IS NOT ESTABLISHED, never complete. A provider that
#: adds a stop reason tomorrow must not have it read as "finished" by a table
#: written today.
# These checked releases use Responses for exact input accounting and explicit
# reasoning settings. Other model transports retain their existing contract.
# Luna reasons at "low" (owner decision, 14 Oct 2026): every measured research step
# (question breakdown, search phrases, picks) ran at low, and reasoning splits
# disputes properly where "none" did not; the owner's standing rule gives reasoning
# time where a step needs judgement.
_RESPONSES_EFFORT = {"gpt-6-luna": "low", "gpt-6.1-sol": "low", "gpt-6.1-terra": "low"}

# Plan AN.48 (D174, 10 Nov 2026): a stalled request is noticed and sent again within minutes, not after the AI client's default
# 600 s (two such stalls cost the pilot's browser test ten minutes each). How long a Responses request may take before it is given
# up and tried again (model_transport's retry), by the effort it reasons at, in seconds: about two and a half times the slowest
# such call measured (the D151 turn on 6 Luna - medium at most 71 s, high at most 184 s, low under a minute); max was not
# measured and is given twenty minutes, more than the 600 s that could cut a long max call short. Connecting is given 10 s.
_TIME_LIMIT = {"low": 180.0, "medium": 180.0, "high": 420.0, "max": 1200.0}
_CONNECT_LIMIT = 10.0
# TCP keep-alive on each connection of the client NM builds (D174): after 30 s of silence the system asks the other end every
# 10 s, and after 3 unanswered asks the connection fails - a dead connection is noticed within about a minute and the request
# sent again, while a connection whose answer is still being worked on answers the asks and is kept.
_KEEPALIVE_IDLE, _KEEPALIVE_EVERY, _KEEPALIVE_COUNT = 30, 10, 3


def _keepalive_options():
    import socket
    options = [(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)]
    for name, value in (("TCP_KEEPIDLE", _KEEPALIVE_IDLE), ("TCP_KEEPINTVL", _KEEPALIVE_EVERY),
                        ("TCP_KEEPCNT", _KEEPALIVE_COUNT)):
        if hasattr(socket, name):
            options.append((socket.IPPROTO_TCP, getattr(socket, name), value))
    if not hasattr(socket, "TCP_KEEPIDLE") and hasattr(socket, "TCP_KEEPALIVE"):  # macOS names the idle time so
        options.append((socket.IPPROTO_TCP, socket.TCP_KEEPALIVE, _KEEPALIVE_IDLE))
    return options


def _time_limit(effort):
    """The time limit of one Responses request at this effort (D174), as the AI client takes a request's own limit."""
    import httpx2
    return httpx2.Timeout(_TIME_LIMIT.get(effort, max(_TIME_LIMIT.values())), connect=_CONNECT_LIMIT)

_FINISH_REASONS: dict[str, Completion] = {
    "stop": Completion.COMPLETE,
    "end_turn": Completion.COMPLETE,
    "length": Completion.LENGTH_LIMITED,
    "max_tokens": Completion.LENGTH_LIMITED,
    "content_filter": Completion.FILTERED,
}


def _completion_of(reason) -> Completion:
    if reason is None:
        return Completion.NOT_ESTABLISHED
    return _FINISH_REASONS.get(str(reason).strip().lower(),
                               Completion.NOT_ESTABLISHED)


def _json_object(pairs):
    """Preserve identical duplicate metadata; reject conflicting object keys."""
    result = {}
    for key, value in pairs:
        if key in result and json.dumps(result[key], sort_keys=True) != json.dumps(
                value, sort_keys=True):
            raise ValueError("response JSON repeated a conflicting object key")
        result[key] = value
    return result


def _invalid_json_constant(value):
    raise ValueError(f"response JSON used a non-finite numeric constant: {value}")


def _user_content(prompt: Prompt, *, responses: bool):
    """The user's words, followed by any page images at full detail. On the Responses transport the material every call of a kind
    carries alike (prompt.cache_through) is its own part, marked for cache reuse (plan AN.28, 6c), and so is each further stretch the
    calls about one piece carry alike (prompt.cache_also; plan AN.31)."""
    if responses and prompt.cache_through:
        marks = (prompt.cache_through, *prompt.cache_also)
        cuts = (0, *marks)
        rest = prompt.user[marks[-1]:]
        parts = [{"type": "input_text", "text": prompt.user[start:end], "prompt_cache_breakpoint": {"mode": "explicit"}}
                 for start, end in zip(cuts, cuts[1:])]
        parts += [{"type": "input_text", "text": rest}] if rest else []
        urls = [f"data:{image.media_type};base64,{base64.b64encode(image.data).decode('ascii')}" for image in prompt.images]
        return [*parts, *({"type": "input_image", "image_url": url, "detail": "high"} for url in urls)]
    if not prompt.images:
        return prompt.user
    urls = [f"data:{image.media_type};base64,{base64.b64encode(image.data).decode('ascii')}"
            for image in prompt.images]
    if responses:
        return [{"type": "input_text", "text": prompt.user},
                *({"type": "input_image", "image_url": url, "detail": "high"} for url in urls)]
    return [{"type": "text", "text": prompt.user},
            *({"type": "image_url", "image_url": {"url": url, "detail": "high"}} for url in urls)]


class LiveTranscription:
    """One live dictation at OpenAI's realtime transcription (24 kHz 16-bit mono audio
    in; the words so far out). Nothing is kept here: each frame is sent and dropped.
    The dictation is one turn, committed when the advocate stops; its final words are
    the transcripts of every item heard, in order."""

    RATE = 24_000

    def __init__(self, link, *, model: str, minutes: int, budget=None, token=None):
        self._link, self.model, self._limit = link, model, minutes * 60 * self.RATE * 2
        self._budget, self._token = budget, token
        self.sent_bytes = 0
        self._order: list[str] = []
        self._text: dict[str, str] = {}
        self._done: set[str] = set()
        self._committed_item = None
        self._committed = False
        self._closed = False

    @property
    def seconds(self) -> float:
        return self.sent_bytes / (self.RATE * 2)

    def words(self) -> str:
        return " ".join(text for text in (self._text[item].strip() for item in self._order) if text)

    async def send(self, pcm: bytes) -> None:
        if not isinstance(pcm, bytes) or not pcm or len(pcm) % 2:
            raise ValueError("Live audio arrives as whole 16-bit samples")
        if self._committed or self.sent_bytes + len(pcm) > self._limit:
            raise ValueError("The live dictation has ended or reached its time limit")
        self.sent_bytes += len(pcm)
        await self._send({"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm).decode("ascii")})

    async def _send(self, event):
        try:
            await self._link.send(json.dumps(event))
        except Exception as exc:  # noqa: BLE001 -- a dropped stream is the provider going away
            raise ProviderUnavailable(f"The live transcription stream closed ({type(exc).__name__}).") from exc

    async def commit(self) -> bool:
        """End the dictation's audio; False when nothing was heard to transcribe."""
        if self._committed or not self.sent_bytes:
            return False
        self._committed = True
        await self._send({"type": "input_audio_buffer.commit"})
        return True

    def _seen(self, item):
        if item not in self._text:
            self._order.append(item)
            self._text[item] = ""

    async def updates(self):
        """('words', the words so far) as they arrive; ('final', the words) once the
        committed audio is transcribed; ('error', reason) if the provider refuses or the
        stream drops."""
        try:
            async for update in self._updates():
                yield update
        except Exception as exc:  # noqa: BLE001 -- a dropped stream is the provider going away
            yield "error", f"the live transcription stream closed ({type(exc).__name__})"

    async def _updates(self):
        async for message in self._link:
            try:
                event = json.loads(message)
            except (TypeError, ValueError):
                continue
            kind, item = event.get("type"), event.get("item_id")
            if kind == "input_audio_buffer.committed" and isinstance(item, str):
                self._seen(item)
                self._committed_item = item
            elif kind == "conversation.item.input_audio_transcription.delta" and isinstance(item, str):
                self._seen(item)
                if item not in self._done and isinstance(event.get("delta"), str):
                    self._text[item] += event["delta"]
                    yield "words", self.words()
            elif kind == "conversation.item.input_audio_transcription.completed" and isinstance(item, str):
                self._seen(item)
                self._text[item] = event.get("transcript") if isinstance(event.get("transcript"), str) else ""
                self._done.add(item)
                yield "words", self.words()
            elif kind == "error":
                reason = (event.get("error") or {}).get("message") if isinstance(event.get("error"), dict) else None
                yield "error", snippet(str(reason or "the provider refused the live dictation"), 200)
                return
            if (self._committed and self._committed_item in self._done
                    and all(item in self._done for item in self._order)):
                yield "final", self.words()
                return

    async def close(self) -> None:
        """Close the stream; a bounded session is charged for the audio sent."""
        if self._closed:
            return
        self._closed = True
        try:
            await self._link.close()
        finally:
            if self._token is not None:
                self._budget.settle(self._token, SimpleNamespace(
                    usage={"type": "duration", "seconds": round(self.seconds, 3)}))


#: Plan AN.34 (piece 34d; the probes of 2 Nov 2026): of four calls started together on one fresh cached opening, two wrote it and two
#: read it; started 2 seconds after the first, every one read it. A request whose opening another request began writing less than
#: LEAD_SECONDS before waits the rest of them, or until that request is answered, and reads it. A call reads an opening only where
#: its effort and its answer's schema, as well as its instructions, are those of the call that wrote it, so all of them name it.
LEAD_SECONDS = 2.0
_LEADS: dict[str, tuple[float, threading.Event]] = {}
_LEADS_LOCK = threading.Lock()


def _opening(kwargs: dict[str, Any]) -> str | None:
    """What names the opening a Responses request asks the cache to keep beyond its instructions (plan AN.34): its model, its effort,
    its answer's format, its instructions and the first marked part of what it sends - all that a call reading it must share;
    None where it marks no such part."""
    system = next((message["content"][0]["text"] for message in kwargs["input"] if message.get("role") == "system"), "")
    for message in kwargs["input"]:
        if message.get("role") not in (None, "system") and isinstance(message.get("content"), list):
            marked = next((part["text"] for part in message["content"] if "prompt_cache_breakpoint" in part), None)
            if marked is not None:
                # D495: the tools an agent is offered are part of what a call reading the cache must share.
                shaped = [kwargs["model"], kwargs.get("reasoning"), kwargs.get("text"), kwargs.get("tools"), system, marked]
                return hashlib.sha256(json.dumps(shaped, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    return None


def _lead(opening: str) -> threading.Event | None:
    """The head start of the first request to send this opening (plan AN.34, piece 34d): for that request, what it sets once it is
    answered; for any other, None, once it has waited the rest of LEAD_SECONDS since the first began or until the first was
    answered, whichever comes sooner - and nothing where the first began longer ago."""
    now = time.monotonic()
    with _LEADS_LOCK:
        for key in [key for key, (began, _) in _LEADS.items() if now - began > 150 * LEAD_SECONDS]:
            del _LEADS[key]
        held = _LEADS.get(opening)
        if held is None:
            answered = threading.Event()
            _LEADS[opening] = (now, answered)
            return answered
    began, answered = held
    if now - began < LEAD_SECONDS:
        answered.wait(LEAD_SECONDS - (now - began))
    return None


def _within(model: str, max_tokens: int | None) -> int | None:
    """What a call asks its model to write (D27, plan AN.33): never more than that model writes (MAX_OUTPUT), so that a bounded
    session reserves, and the provider is asked for, what the model can give."""
    return max_tokens if max_tokens is None else min(max_tokens, MAX_OUTPUT.get(model, max_tokens))


#: D495: what a proposal on the newer route may carry back - the model's reasoning, any words it wrote, and its tool calls.
_CARRIED_KINDS = frozenset({"reasoning", "message", "function_call"})


def _plain(value):
    """A provider output item as plain JSON data, exactly as the provider gave it (None fields left out)."""
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=True)
    if isinstance(value, SimpleNamespace):
        return {key: _plain(item) for key, item in vars(value).items() if item is not None}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _arguments(text):
    try:
        return json.loads(text, object_pairs_hook=_json_object, parse_constant=_invalid_json_constant)
    except (TypeError, ValueError) as exc:
        raise SchemaViolation("Tool arguments were not valid JSON") from exc


def _message_text(item) -> str:
    """An assistant message item's words; a refusal is refused, anything else unclear is out of shape."""
    content = item.get("content") if isinstance(item, dict) else getattr(item, "content", None)
    role = item.get("role") if isinstance(item, dict) else getattr(item, "role", None)
    status = item.get("status") if isinstance(item, dict) else getattr(item, "status", None)
    parts = [_plain(part) for part in content] if isinstance(content, list) else None
    if role != "assistant" or status not in (None, "completed") or not parts:
        raise SchemaViolation("The provider's message in a tool proposal is unclear")
    if any(part.get("type") == "refusal" for part in parts):
        raise ContentRefused("The provider refused this tool proposal")
    if any(part.get("type") != "output_text" or not isinstance(part.get("text"), str) for part in parts):
        raise SchemaViolation("The provider's message in a tool proposal is not text")
    return "".join(part["text"] for part in parts)


def _responses_proposal(response) -> tuple[str | None, tuple[ToolCall, ...], tuple[str, ...]]:
    """A Responses answer to a tool call (D495) as its words, its tool calls and what it carries back, or why it is not one."""
    status = getattr(response, "status", None)
    incomplete = getattr(response, "incomplete_details", None)
    reason = getattr(incomplete, "reason", None)
    if status == "incomplete" and reason == "max_output_tokens":
        raise OutputTruncated("Tool proposal stopped at the output ceiling")
    if status == "incomplete" and reason == "content_filter":
        raise ContentRefused("The provider refused this tool proposal")
    if status == "failed" or getattr(response, "error", None) is not None:
        raise ProviderUnavailable("The provider response failed")
    output = getattr(response, "output", None)
    if status != "completed" or incomplete is not None or not isinstance(output, list) or not output:
        kinds = [getattr(item, "type", None) for item in output] if isinstance(output, list) else None
        raise SchemaViolation("The provider did not establish a completed tool proposal "
                              f"(status {status!r}, reason {reason!r}, items {kinds})")
    words, calls, carried = [], [], []
    for item in output:
        kind = getattr(item, "type", None)
        if kind not in _CARRIED_KINDS:
            raise SchemaViolation("The provider returned an unsupported item in a tool proposal")
        if kind == "function_call":
            if getattr(item, "status", None) not in (None, "completed"):
                raise SchemaViolation("The provider did not complete a tool proposal")
            calls.append(ToolCall(getattr(item, "call_id", None), getattr(item, "name", None),
                                  _arguments(getattr(item, "arguments", None))))
        elif kind == "message":
            words.append(_message_text(item))
        carried.append(json.dumps(_plain(item), ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")))
    return "".join(words) or None, tuple(calls), tuple(carried)


def _carried_items(message: ToolMessage) -> list[dict[str, Any]]:
    """The provider's items an assistant message carries, sent back as they came - once they are shown to be that message's own
    proposal: the same tool calls in the same order with the same arguments, and the same words."""
    items = []
    for text in message.carried:
        try:
            item = json.loads(text, parse_constant=_invalid_json_constant)
        except ValueError as exc:
            raise ValueError("What a proposal carries is not the provider's items") from exc
        if not isinstance(item, dict) or item.get("type") not in _CARRIED_KINDS:
            raise ValueError("What a proposal carries is not the provider's items")
        items.append(item)
    try:
        proposed = [(item.get("call_id"), item.get("name"), _arguments(item.get("arguments")))
                    for item in items if item["type"] == "function_call"]
        words = "".join(_message_text(item) for item in items if item["type"] == "message")
    except ModelError as exc:
        raise ValueError("What a proposal carries is not the provider's items") from exc
    if proposed != [(call.call_id, call.name, dict(call.arguments)) for call in message.calls] or words != message.text:
        raise ValueError("What a proposal carries is not the proposal it came with")
    return items


def _responses_history(messages: tuple[ToolMessage, ...]) -> list[dict[str, Any]]:
    """An agent's conversation after its opening, as Responses input items (D495): the advocate's or the harness's words, each
    proposal (with what it carries, where it carries anything) and each tool's result under its call."""
    items: list[dict[str, Any]] = []
    for message in messages:
        if message.role == "user":
            items.append({"role": "user", "content": message.text})
        elif message.role == "tool":
            items.append({"type": "function_call_output", "call_id": message.call_id, "output": message.text})
        elif message.carried:
            items += _carried_items(message)
        else:
            if message.text.strip():
                items.append({"role": "assistant", "content": message.text})
            items += [{"type": "function_call", "call_id": call.call_id, "name": call.name,
                       "arguments": json.dumps(call.arguments, allow_nan=False)} for call in message.calls]
    return items


class OpenAIModelAdapter:
    def __init__(self, config: ModelConfig, client: Any | None = None,
                 call_budget: CallBudget | SessionCallBudget | None = None) -> None:
        self._config = config
        self._call_budget = call_budget
        self._before_dispatch: Callable[[], None] | None = None
        # Page images go only on a route bound for reading an advocate's scanned
        # pages (owner decision, 15 Oct 2026); every other route stays text-only.
        self._page_images = False
        # Audio goes only on a route bound for transcription, to the model named there.
        self._audio_model: str | None = None
        if client is not None:
            self._client = client
            return
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover - environment-dependent
            raise ConfigurationError(
                "the openai package is not installed. `pip install -e .[openai]`"
            ) from exc
        cfg = config.for_tier(Tier.ROUTINE)
        if blank(cfg.api_key):
            raise ConfigurationError(
                "NM_MODEL_API_KEY is not set (or is still the placeholder). "
                "An unconfigured key is a hard failure, never a silent no-op."
            )
        import httpx
        # On Windows, the system's trusted roots may include the organisation's
        # HTTPS inspection CA. Keep certificate and hostname verification on;
        # certifi alone can reject an otherwise trusted endpoint on this host.
        verify: bool | ssl.SSLContext = True
        if sys.platform == "win32":
            try:
                import truststore
            except ImportError as exc:
                raise ConfigurationError(
                    "Windows HTTPS trust requires the truststore package") from exc
            verify = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        # The approved recipient must not redirect text/credentials elsewhere.
        # Disable implicit environment proxies as well as transport redirects.
        # D174: every connection sends keep-alive probes, so a dead one fails within about a minute.
        kwargs: dict[str, Any] = {
            "api_key": cfg.api_key, "max_retries": 0,
            "http_client": httpx.Client(
                follow_redirects=False, trust_env=False,
                transport=httpx.HTTPTransport(verify=verify, socket_options=_keepalive_options())),
            "base_url": cfg.base_url or "https://api.openai.com/v1",
        }
        self._client = OpenAI(**kwargs)

    def for_matter_text(self, before_dispatch: Callable[[], None], *,
                        page_images: bool = False, audio_model: str | None = None,
                        text_model: str | None = None) -> OpenAIModelAdapter:
        """Request-bound authority, shared transport; no shared consent state. text_model: the model the advocate chose for the
        turn, which every text call of the binding runs on (plan AN.33, D23; ModelConfig.with_text_model); None: as configured."""
        config = self._config if text_model is None else self._config.with_text_model(text_model)
        bound = OpenAIModelAdapter(config, client=self._client, call_budget=self._call_budget)
        bound._before_dispatch = before_dispatch
        bound._page_images = page_images is True
        bound._audio_model = audio_model if isinstance(audio_model, str) and audio_model.strip() else None
        return bound

    def with_call_budget(self, budget: CallBudget | SessionCallBudget) -> OpenAIModelAdapter:
        bound = OpenAIModelAdapter(self._config, client=self._client, call_budget=budget)
        bound._before_dispatch = self._before_dispatch
        bound._page_images = self._page_images
        bound._audio_model = self._audio_model
        return bound

    def transcribe(self, audio: bytes, *, file_name: str, media_type: str, prompt: str = "") -> Transcription:
        """Speech to text for an advocate's voice note or dictation (owner decisions,
        15 Oct 2026). Audio leaves only on a binding made for transcription, under the
        advocate's permission, which is checked before every attempt.

        Transcription is priced by the minute of audio: a bounded development session
        reserves for it on the shared ledger and settles at the duration the provider
        reports (open items round, 15 Oct 2026); the receipt carries the provider's usage.
        """
        if self._audio_model is None or self._before_dispatch is None:
            raise ModelPermissionRefused("Audio is sent only to transcribe an advocate's voice note or dictation.")
        if (not isinstance(audio, bytes) or not 0 < len(audio) <= MAX_AUDIO_BYTES
                or media_type not in AUDIO_TYPES):
            raise ValueError("A recording to transcribe is mp3, m4a, wav or webm audio of at most 25 MB")
        kwargs: dict[str, Any] = {"model": self._audio_model, "file": (file_name, audio, media_type),
                                  "response_format": "json"}
        if prompt:
            kwargs["prompt"] = prompt
        if isinstance(self._call_budget, SessionCallBudget):
            budget = self._call_budget.for_audio(self._audio_model, len(audio))
        elif self._call_budget is not None:
            raise ConfigurationError("This bounded evaluation does not authorise speech transcription.")
        else:
            budget = None
        started = time.perf_counter()
        response, retries = request_with_retries(
            lambda: self._client.audio.transcriptions.create(**kwargs), model=self._audio_model,
            before_dispatch=self._before_dispatch, call_budget=budget)
        text = getattr(response, "text", None)
        if not isinstance(text, str):
            raise SchemaViolation("The provider returned no transcript text")
        usage = getattr(response, "usage", None)
        usage = usage.model_dump() if hasattr(usage, "model_dump") else dict(usage or {})
        languages = (getattr(response, "languages", None)
                     or (getattr(response, "model_extra", None) or {}).get("languages"))
        # Each language arrives as a code, or as an object or mapping that carries one.
        codes = []
        for language in languages or ():
            code = (language.get("code") if isinstance(language, Mapping)
                    else getattr(language, "code", language))
            if isinstance(code, str) and code.strip():
                codes.append(code.strip())
        return Transcription(text=text, provider=self.provider, model=self._audio_model,
                             latency_ms=int((time.perf_counter() - started) * 1000), retries=retries,
                             languages=tuple(codes), usage=usage)

    async def live_transcription(self, *, prompt: str = "", minutes: int = 6, connect=None) -> LiveTranscription:
        """Live words while an advocate dictates (owner decision, 15 Oct 2026: only for an
        advocate who turned them on). Audio leaves only on a binding made for
        transcription, under the advocate's permission, checked before connecting. A
        bounded development session reserves `minutes` of audio and is charged for the
        audio actually sent."""
        if self._audio_model is None or self._before_dispatch is None:
            raise ModelPermissionRefused("Audio is sent only to transcribe an advocate's voice note or dictation.")
        if isinstance(self._call_budget, SessionCallBudget):
            budget = self._call_budget.for_audio(self._audio_model, minutes=minutes)
        elif self._call_budget is not None:
            raise ConfigurationError("This bounded evaluation does not authorise speech transcription.")
        else:
            budget = None
        self._before_dispatch()
        if connect is None:
            from websockets.asyncio.client import connect
        base = str(getattr(self._client, "base_url", None) or "https://api.openai.com/v1").rstrip("/")
        uri = "ws" + base.removeprefix("http") + "/realtime?intent=transcription"
        context = None
        if uri.startswith("wss:") and sys.platform == "win32":
            import truststore
            context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        token = budget.reserve(self._audio_model) if budget else None
        try:
            link = await connect(uri, additional_headers={"Authorization": f"Bearer {self._client.api_key}"},
                                 proxy=None, max_size=1 << 22, **({"ssl": context} if context else {}))
            await link.send(json.dumps({"type": "session.update", "session": {
                "type": "transcription", "audio": {"input": {
                    "format": {"type": "audio/pcm", "rate": LiveTranscription.RATE},
                    "transcription": {"model": self._audio_model, **({"prompt": prompt} if prompt else {})},
                    "turn_detection": None}}}}))
        except Exception as exc:  # noqa: BLE001 -- any failure to open is the provider being unavailable
            if token is not None:
                budget.settle(token, SimpleNamespace(usage={"type": "duration", "seconds": 0}))
            raise ProviderUnavailable(f"Live transcription could not start ({type(exc).__name__}).") from exc
        return LiveTranscription(link, model=self._audio_model, minutes=minutes, budget=budget, token=token)

    # ------------------------------------------------------------- port ---
    @property
    def provider(self) -> str:
        return "openai"

    def resolved_model(self, tier: Tier) -> str:
        return self._cfg(tier).model

    def context_budget(self, tier: Tier) -> int:
        return CONTEXT_BUDGET[tier]

    def complete(self, prompt: Prompt, tier: Tier, *,
                 max_tokens: int | None = None) -> ModelResult:
        return self._call(prompt, tier, schema=None, max_tokens=max_tokens)

    def structured(
        self,
        prompt: Prompt,
        schema: Mapping[str, Any],
        tier: Tier,
        *,
        max_tokens: int | None = None,
    ) -> ModelResult:
        return self._call(prompt, tier, schema=schema, max_tokens=max_tokens)

    def tool_call(self, prompt: Prompt, tools: tuple[ToolDefinition, ...], tier: Tier, *,
                  messages: tuple[ToolMessage, ...] = (),
                  max_tokens: int | None = None) -> ToolCallResult:
        if prompt.images:
            raise ModelPermissionRefused("Page images are not sent with tool calls.")
        guard_tool_budget(prompt, tools, tier, messages, max_tokens)
        cfg = self._cfg(tier)
        max_tokens = _within(cfg.model, max_tokens)
        if cfg.model in _RESPONSES_EFFORT:
            return self._responses_tool_call(prompt, tools, tier, messages, max_tokens, cfg)
        # Chat Completions: only releases outside the newer route (D495), which reason not at all.
        request_budget, max_tokens = self._budget_for(cfg.model, max_tokens)
        started = time.perf_counter()
        wire = []
        if prompt.system:
            wire.append({"role": "system", "content": prompt.system})
        wire.append({"role": "user", "content": prompt.user})
        for message in messages:
            row: dict[str, Any] = {"role": message.role, "content": message.text}
            if message.calls:
                row["tool_calls"] = [{"id": call.call_id, "type": "function",
                                      "function": {"name": call.name,
                                                   "arguments": json.dumps(call.arguments,
                                                                           allow_nan=False)}}
                                     for call in message.calls]
            if message.role == "tool":
                row["tool_call_id"] = message.call_id
            wire.append(row)
        kwargs = {"model": cfg.model, "messages": wire, "store": False,
                  "tools": [{"type": "function", "function": {
                      "name": tool.name, "description": tool.description,
                      "parameters": on_the_wire(tool.parameters), "strict": True}}
                      for tool in tools],
                  # This port requests a typed next action, not optional prose, unless the prompt allows a reply in words.
                  # The returned receipt is still checked independently below.
                  "tool_choice": "auto" if prompt.reply_allowed else "required", "parallel_tool_calls": False}
        if max_tokens is not None:
            kwargs["max_completion_tokens"] = max_tokens
        response, retries = self._retrying_counted(
            lambda: self._client.chat.completions.create(**kwargs), model=cfg.model,
            call_budget=request_budget)
        usage = self._usage(response, cfg)
        elapsed = int((time.perf_counter() - started) * 1000)
        try:
            if not getattr(response, "choices", None):
                raise SchemaViolation("The provider returned no tool response choice")
            choice = response.choices[0]
            reason = getattr(choice, "finish_reason", None)
            completion = self._require_tool_completion(reason)
            if getattr(choice.message, "refusal", None):
                raise ContentRefused("The provider refused this tool proposal")
            calls = []
            for call in getattr(choice.message, "tool_calls", None) or ():
                if getattr(call, "type", None) != "function":
                    raise SchemaViolation("The provider returned an unsupported tool kind")
                try:
                    arguments = json.loads(call.function.arguments)
                except (json.JSONDecodeError, TypeError) as exc:
                    raise SchemaViolation("Tool arguments were not valid JSON") from exc
                calls.append(ToolCall(call.id, call.function.name, arguments))
            if reason == "tool_calls" and not calls:
                raise SchemaViolation("The provider declared calls but supplied none")
            if calls and reason != "tool_calls":
                raise SchemaViolation("Tool proposals lack the provider's completed-call receipt")
            require_tool_calls(tuple(calls), tools, messages)
            return ToolCallResult(
                text=getattr(choice.message, "content", None), calls=tuple(calls),
                tier=tier, provider=self.provider, model=cfg.model, usage=usage,
                latency_ms=elapsed, retries=retries, completion=completion)
        except ModelError as exc:
            exc.usage, exc.latency_ms, exc.retries = usage, elapsed, retries
            raise

    def _responses_tool_call(self, prompt, tools, tier, messages, max_tokens, cfg) -> ToolCallResult:
        """D495 (owner, 9 Dec 2026): an agent's call on the newer route. The library's tools are the provider's own tool calls; the
        model reasons at the call's effort; its reasoning comes back encrypted with its proposal (ToolCallResult.carried) and goes
        back to it unchanged on the assistant message that holds the proposal, so it goes on from its own reasoning while the
        provider stores nothing. The opening is marked for the cache as for every Responses call (system; prompt.cache_through and
        cache_also), so an agent's rounds read it at a tenth of the price; and the call asks for the provider's implicit mode
        (D513, R4.13), which marks its latest move, so each round reads the rounds before it too."""
        started = time.perf_counter()
        wire: list[dict[str, Any]] = []
        if prompt.system:
            wire.append({"role": "system", "content": prompt.system})
        wire.append({"role": "user", "content": _user_content(prompt, responses=True)})
        wire += _responses_history(messages)
        fields = {"tools": [{"type": "function", "name": tool.name, "description": tool.description,
                             "parameters": on_the_wire(tool.parameters), "strict": True} for tool in tools],
                  # A typed next action, or words where the prompt allows a reply; the model may propose several actions at once.
                  "tool_choice": "auto" if prompt.reply_allowed else "required", "parallel_tool_calls": True,
                  "include": ["reasoning.encrypted_content"]}
        response, retries = self._responses_send(wire, cfg, None, max_tokens, effort=prompt.effort, tools=fields)
        usage = self._usage(self._responses_receipt(response), cfg)
        elapsed = int((time.perf_counter() - started) * 1000)
        try:
            text, calls, carried = _responses_proposal(response)
            require_tool_calls(calls, tools, messages)
            return ToolCallResult(text=text, calls=calls, tier=tier, provider=self.provider, model=cfg.model, usage=usage,
                                  latency_ms=elapsed, retries=retries, completion=Completion.COMPLETE, carried=carried)
        except ModelError as exc:
            exc.usage, exc.latency_ms, exc.retries = usage, elapsed, retries
            raise

    @staticmethod
    def _require_tool_completion(reason) -> Completion:
        if reason in {"stop", "tool_calls"}:
            return Completion.COMPLETE
        if reason == "length":
            raise OutputTruncated("Tool proposal stopped at the output ceiling")
        if reason == "content_filter":
            raise ContentRefused("The provider refused this tool proposal")
        raise SchemaViolation("The provider did not establish a completed tool proposal")

    @staticmethod
    def _usage(response, cfg: TierConfig) -> Usage:
        usage = getattr(response, "usage", None)
        incoming = getattr(usage, "prompt_tokens", None)
        outgoing = getattr(usage, "completion_tokens", None)
        if any(type(value) is not int or value < 0 for value in (incoming, outgoing)):
            raise ProviderUnavailable(
                "The provider did not establish request usage; cost is unknown")
        details = getattr(usage, "prompt_tokens_details", None)
        pricing = token_pricing(cfg.model)
        write_priced = pricing.write_rate is not None
        cached = getattr(details, "cached_tokens", None if write_priced else 0)
        written = getattr(details, "cache_write_tokens", None if write_priced else 0)
        if (type(cached) is not int or type(written) is not int
                or min(cached, written) < 0 or cached + written > incoming
                or (written and not write_priced)):
            # New write-priced models cannot establish actual spend without
            # both disjoint counters. The durable ledger keeps its reservation.
            if write_priced or written:
                raise ProviderUnavailable(
                    "The provider did not establish cache read/write usage; cost is unknown")
            raise ProviderUnavailable(
                "The provider returned invalid cached-token accounting",
                usage=Usage(incoming, outgoing, cfg.cost(incoming, outgoing),
                            provider_extra={"response_id": str(getattr(response, "id", "")),
                                            "cache_accounting_invalid": True}))
        # What the model spent thinking, where the provider says (plan AN.30): a diagnostic - it is part of the output tokens
        # already priced, and nothing here depends on it.
        thought = getattr(getattr(usage, "completion_tokens_details", None), "reasoning_tokens", None)
        return Usage(incoming, outgoing,
                     cfg.cost(incoming, outgoing, cached_tokens=cached,
                              cache_write_tokens=written), cached,
                     {"response_id": str(getattr(response, "id", "")),
                      "cache_write_tokens": written, "usage_established": True,
                      **({"reasoning_tokens": thought} if type(thought) is int and 0 <= thought <= outgoing else {})})

    def embed(self, texts: tuple[str, ...]) -> EmbeddingResult:
        if self._before_dispatch is not None or self._call_budget is not None:
            raise ModelPermissionRefused("Matter-text permission does not enable embeddings.")
        cfg = self._cfg(Tier.EMBED)
        resp = self._retrying(lambda: self._client.embeddings.create(
            model=cfg.model, input=list(texts)))
        vectors = tuple(tuple(d.embedding) for d in resp.data)
        t_in = getattr(getattr(resp, "usage", None), "prompt_tokens", None)
        if type(t_in) is not int or t_in < 0:
            raise ProviderUnavailable("The provider did not establish embedding usage")
        return EmbeddingResult(
            vectors=vectors, model=cfg.model, provider=self.provider,
            usage=Usage(tokens_in=t_in, tokens_out=0, cost_usd=cfg.cost(t_in, 0)),
        )

    # -------------------------------------------------------- internals ---
    def _cfg(self, tier: Tier) -> TierConfig:
        return require_priced_snapshot(self._config.for_tier(tier), provider=self.provider)

    def _call(self, prompt: Prompt, tier: Tier, schema, max_tokens) -> ModelResult:
        if self._before_dispatch is not None and (
                (prompt.system is not None and not isinstance(prompt.system, str))
                or not isinstance(prompt.user, str)):
            raise ModelPermissionRefused("Only text is permitted; raw media cannot be sent.")
        if prompt.images and not (self._page_images and self._before_dispatch is not None):
            raise ModelPermissionRefused(
                "Page images are sent only when reading an advocate's scanned pages.")
        cfg = self._cfg(tier)
        max_tokens = _within(cfg.model, max_tokens)
        # The port's budget, enforced BEFORE the call and identically to every
        # other adapter. Relying on the provider to report overflow would make
        # the budget a provider concept and let a prompt that does not port
        # pass locally.
        guard_budget(prompt, tier)
        request_budget = None
        if cfg.model not in _RESPONSES_EFFORT:
            request_budget, max_tokens = self._budget_for(cfg.model, max_tokens)
        started = time.perf_counter()

        messages = []
        if prompt.system:
            # Preserve the stable instruction and its authority role. The
            # Responses transport marks this exact prefix for cache reuse.
            messages.append({"role": "system", "content": prompt.system})
        messages.append({"role": "user", "content": _user_content(
            prompt, responses=cfg.model in _RESPONSES_EFFORT)})

        kwargs: dict[str, Any] = {"model": cfg.model, "messages": messages, "store": False}
        if max_tokens:
            kwargs["max_completion_tokens"] = max_tokens
        if schema is not None:
            kwargs["response_format"] = {
                "type": "json_schema",
                # STRICT. The provider compiles the schema into a grammar and
                # MASKS any token that would break it, so an enum violation
                # becomes unemittable rather than caught afterwards — a role
                # read declaring eleven permitted values returned "claimant"
                # and it reached the core.
                #
                # `require_schema` in the port STAYS. One mechanism at the
                # wire and one at the boundary is not duplication here: the
                # scripted adapter has no grammar, and a second provider might
                # treat `strict` as advisory. The port's check is the one that
                # applies to every adapter.
                "json_schema": {"name": "nm_result", "strict": True,
                                # OUR METADATA NEVER GOES OVER THE WIRE.
                                # See `nm.shared.model_port.on_the_wire`.
                                "schema": on_the_wire(schema)},
            }

        if cfg.model in _RESPONSES_EFFORT:
            resp, retries = self._responses_request(messages, cfg, schema, max_tokens, effort=prompt.effort)
        else:
            resp, retries = self._retrying_counted(
                lambda: self._client.chat.completions.create(**kwargs), model=cfg.model,
                call_budget=request_budget)

        receipt = self._usage(resp, cfg)

        def fail(error):
            error.usage = receipt
            error.latency_ms = int((time.perf_counter() - started) * 1000)
            error.retries = retries
            return error

        response_error = getattr(resp, "normalization_error", None)
        if response_error is not None:
            raise fail(response_error)
        choice = resp.choices[0]
        completion = _completion_of(getattr(choice, "finish_reason", None))
        if completion is Completion.FILTERED:
            raise fail(ContentRefused(
                "the provider refused on content grounds. This is a provider "
                "behaviour, not a fact about the matter."))
        # THE LENGTH STOP WAS NOT CHECKED AT ALL. BK-49-AC1.
        #
        # `content_filter` was, and `length` was not -- so a response cut off
        # at the token limit came back as an ordinary answer. With a text read
        # it ends mid-sentence; with a structured read the JSON can still
        # close its braces and pass `require_schema`, and what is missing left
        # no trace for any downstream check to find.
        #
        # It is RAISED rather than returned because this method's contract is
        # a complete result. `ModelResult.completion` carries the same fact on
        # every other path, so a caller that wants whatever arrived can see it
        # without this method pretending the answer finished.
        if completion is Completion.LENGTH_LIMITED:
            raise fail(OutputTruncated(
                "the provider stopped at the output limit, so this answer "
                "ends where the budget did rather than where the reasoning "
                "did. It is unfinished, not short."))
        raw = choice.message.content or ""

        data = None
        text: str | None = raw
        if schema is not None:
            try:
                data = json.loads(
                    raw, object_pairs_hook=_json_object,
                    parse_constant=_invalid_json_constant,
                )
            except (TypeError, ValueError) as exc:
                raise fail(SchemaViolation(f"response was not valid JSON: {exc}")) from exc
            # THE DECLARED SCHEMA IS ENFORCED HERE, not by the provider.
            # Provider strict output is defence in depth, not a substitute
            # for validating the actual returned bytes. The port owns this
            # check so every adapter applies the same contract.
            try:
                # A quote-bearing enum is open only on the provider wire because
                # that grammar cannot compile it. The returned value still has
                # to meet the original closed contract here, for every read.
                require_schema(data, schema)
            except SchemaViolation as exc:
                # This remains a failed structured call. Complete, uniquely
                # decoded object bytes are available only to an independently
                # checking owner, never as an accepted provider result.
                if (completion is Completion.COMPLETE and isinstance(data, dict)
                        and len(resp.choices) == 1
                        and not getattr(choice.message, "tool_calls", None)
                        and not getattr(choice.message, "refusal", None)):
                    rejected = ModelResult(
                        text=None, data=data, tier=tier, provider=self.provider,
                        model=cfg.model, usage=receipt,
                        latency_ms=int((time.perf_counter() - started) * 1000),
                        retries=retries, completion=completion,
                    )
                    raise SchemaViolation(str(exc), rejected_result=rejected) from exc
                fail(exc)
                raise
            text = None

        return ModelResult(
            text=text, data=data, tier=tier, provider=self.provider, model=cfg.model,
            usage=receipt,
            latency_ms=int((time.perf_counter() - started) * 1000),
            retries=retries,
            completion=completion,
        )

    @staticmethod
    def _responses_receipt(response):
        """Map provider-owned accounting only; output cannot affect settlement."""
        usage = getattr(response, "usage", None)
        return SimpleNamespace(
            id=getattr(response, "id", None), model=getattr(response, "model", None),
            usage=SimpleNamespace(
                prompt_tokens=getattr(usage, "input_tokens", None),
                completion_tokens=getattr(usage, "output_tokens", None),
                prompt_tokens_details=getattr(usage, "input_tokens_details", None),
                completion_tokens_details=getattr(usage, "output_tokens_details", None)))

    @classmethod
    def _responses_as_chat(cls, response):
        """Retain the existing admission/quarantine boundary after settlement."""
        receipt = cls._responses_receipt(response)
        receipt.normalization_error = None
        status = getattr(response, "status", None)
        incomplete = getattr(response, "incomplete_details", None)
        reason = getattr(incomplete, "reason", None)
        finish = None
        text = ""
        refusal = None
        if status == "incomplete" and reason == "max_output_tokens":
            finish = "length"
        elif status == "incomplete" and reason == "content_filter":
            finish = "content_filter"
        elif status == "failed" or getattr(response, "error", None) is not None:
            receipt.normalization_error = ProviderUnavailable("The provider response failed")
        elif status != "completed" or incomplete is not None:
            receipt.normalization_error = SchemaViolation(
                "The provider did not establish a completed response")
        else:
            output = getattr(response, "output", None)
            messages = []
            if isinstance(output, list):
                messages = [item for item in output if getattr(item, "type", None) == "message"]
            if (not isinstance(output, list) or len(messages) != 1
                    or any(getattr(item, "type", None) not in {"message", "reasoning"}
                           for item in output)
                    or getattr(messages[0], "role", None) != "assistant"
                    or getattr(messages[0], "status", None) != "completed"):
                receipt.normalization_error = SchemaViolation(
                    "The provider response has an ambiguous or unsupported output shape")
            else:
                content = getattr(messages[0], "content", None)
                if (not isinstance(content, list) or not content
                        or any(getattr(part, "type", None) not in {"output_text", "refusal"}
                               for part in content)):
                    receipt.normalization_error = SchemaViolation(
                        "The provider response did not establish text output")
                elif any(getattr(part, "type", None) == "refusal" for part in content):
                    finish, refusal = "content_filter", "Provider refused the response"
                elif any(not isinstance(getattr(part, "text", None), str) for part in content):
                    receipt.normalization_error = SchemaViolation(
                        "The provider response text is malformed")
                else:
                    text = "".join(part.text for part in content)
                    finish = "stop"
        receipt.choices = [SimpleNamespace(
            finish_reason=finish,
            message=SimpleNamespace(content=text, refusal=refusal, tool_calls=None))]
        return receipt

    def _responses_request(self, messages, cfg, schema, max_tokens, effort=None):
        response, retries = self._responses_send(messages, cfg, schema, max_tokens, effort=effort)
        return self._responses_as_chat(response), retries

    def _responses_send(self, messages, cfg, schema, max_tokens, effort=None, tools=None):
        """One Responses request as sent and settled, with its retries. tools: the request's own tool fields (D495), else None."""
        # A changing user suffix must not replace the reusable instruction
        # boundary. Mark its exact words without elevating any matter content.
        inputs = [{**message, "content": [{"type": "input_text",
                    "text": message["content"],
                    "prompt_cache_breakpoint": {"mode": "explicit"}}]}
                  if message.get("role") == "system" else dict(message)
                  for message in messages]
        kwargs = {"model": cfg.model, "input": inputs, "store": False,
                  # A call's own effort where the product asks one (plan AN.28, D4), else the release's own.
                  "reasoning": {"effort": effort or _RESPONSES_EFFORT[cfg.model]},
                  "truncation": "disabled", **(tools or {})}
        if schema is not None:
            kwargs["text"] = {"format": {"type": "json_schema", "name": "nm_result",
                                         "strict": True, "schema": on_the_wire(schema)}}
        # D174: each request of the call - its count, where one is made, and its generation - is given up after its effort's limit,
        # rather than after the client's default 600 s; the generation is then sent again.
        limit = _time_limit(kwargs["reasoning"]["effort"])
        request_budget = self._call_budget
        if isinstance(request_budget, SessionCallBudget):
            # This is a non-generative provider request, with the identical
            # model input/format. It transmits matter text, so permission is
            # checked before counting and again before every generation attempt.
            # What the answer includes (D495: the encrypted reasoning) changes what comes back, not what is counted.
            count_payload = {key: value for key, value in kwargs.items() if key not in ("store", "include")}
            if self._before_dispatch is not None:
                self._before_dispatch()
            try:
                counted = self._client.responses.input_tokens.count(**count_payload, timeout=limit)
            except Exception as exc:
                normalised = normalise_error(exc)
                if normalised is exc:
                    raise
                raise normalised from exc
            incoming = getattr(counted, "input_tokens", None)
            if (getattr(counted, "object", None) != "response.input_tokens"
                    or type(incoming) is not int or incoming <= 0):
                raise ProviderUnavailable("The provider did not establish input token count")
            request_budget, max_tokens = request_budget.for_request(
                cfg.model, max_tokens, input_upper_bound=incoming)
        # This transport policy changes cache placement, not counted content.
        # The count endpoint accepts marked input but has no cache-policy arg.
        # D513 (R4.13): an agent's call (tools given) also asks for the provider's implicit mode, which marks the end of its
        # latest move's results and looks back over 20 earlier ends, so each move reads every move before it from the cache;
        # the explicit marks (the instruction, the matter) count beside it. Every other call keeps its explicit marks only.
        kwargs["prompt_cache_options"] = {"mode": "implicit" if tools is not None else "explicit"}
        if max_tokens is not None:
            kwargs["max_output_tokens"] = max_tokens
        opening = _opening(kwargs)
        first = _lead(opening) if opening is not None else None
        try:
            response, retries = self._retrying_counted(
                lambda: self._client.responses.create(**kwargs, timeout=limit), model=cfg.model,
                call_budget=request_budget, ledger_response=self._responses_receipt)
        finally:
            if first is not None:
                first.set()
        return response, retries

    def _retrying(self, fn):
        return self._retrying_counted(fn)[0]

    def _budget_for(self, model: str, max_tokens: int | None):
        if isinstance(self._call_budget, SessionCallBudget):
            return self._call_budget.for_request(model, max_tokens)
        return self._call_budget, max_tokens

    def _retrying_counted(self, fn, *, model: str = "", call_budget=None,
                          ledger_response=lambda response: response) -> tuple[Any, int]:
        """Bounded retry with backoff. Retries are COUNTED and returned --
        an invisible retry is an invisible cost."""
        return request_with_retries(fn, model=model, before_dispatch=self._before_dispatch,
                                    call_budget=call_budget if call_budget is not None
                                    else self._call_budget,
                                    ledger_response=ledger_response)
