"""Calls to OpenAI's models: what is sent, and how the answer is read (docs/03_design/part-11-gateway.md, H29).

The archive's `shared/model_openai_adapter.py` was the guide. How the rounds before are sent back, and how the unchanged beginning of a call is
kept ready for the next one, were measured on it in December 2026.
"""
from __future__ import annotations

import base64
import io
import json
import re
import secrets
import wave
from typing import Any

from nm.gateway.connection import Answer, Service
from nm.gateway.models import Model
from nm.gateway.tries import Passing
from nm.shared.failures import Failure

SERVICE = Service("api.openai.com")
PATH = "/v1/responses"
#: DR-046: where a recording is written out.
TRANSCRIBE = "/v1/audio/transcriptions"
#: What the provider calls an account that has nothing left to spend. It answers as if it were busy, and waiting does not help.
NOTHING_LEFT = frozenset({"insufficient_quota", "credit_balance_exhausted", "billing_hard_limit_reached"})
_ONE_WORD = re.compile(r"[a-z][a-z_]{0,59}")


def headers(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def request(model: Model, call: dict[str, Any], *, output_tokens: int | None = None) -> bytes:
    """`output_tokens` bounds what the model may write, its thinking included, where each call's cost is held in advance."""
    items: list[dict[str, Any]] = [{"role": "system", "content": call["instructions"]}, _told(call["material"])]
    if call.get("image"):
        # DR-046: the page reader is shown the page itself, at the detail its words need.
        kind = "jpeg" if call["image"].startswith("/9j/") else "png"
        items[1]["content"].append({"type": "input_image", "image_url": f"data:image/{kind};base64,{call['image']}", "detail": "high"})
    for one in call.get("rounds") or ():
        items += json.loads(one["working"])
        items += [{"type": "function_call_output", "call_id": answer["asking"], "output": answer["words"]} for answer in one["answers"]]
        items += [_told(one["then"])] if one["then"] else []
    fields = {
        "model": model.name, "input": items, "reasoning": {"effort": call["effort"]}, "truncation": "disabled",
        # The provider is asked to keep nothing (Q-2), so it hands the model's reasoning back, locked, to be sent with the next round.
        "store": False, "include": ["reasoning.encrypted_content"],
        # Each round begins with all that the round before it was sent, which the provider may still have ready at a tenth of the price.
        "prompt_cache_options": {"mode": "implicit"},
    }
    if output_tokens is not None:
        fields["max_output_tokens"] = output_tokens
    if call.get("tools"):
        fields["tools"] = [{"type": "function", "name": tool["name"], "description": tool["means"], "parameters": json.loads(tool["takes"]),
                            "strict": True} for tool in call["tools"]]
    if call.get("shape"):
        fields["text"] = {"format": {"type": "json_schema", "name": call["job"], "strict": True, "schema": json.loads(call["shape"])}}
    return json.dumps(fields, ensure_ascii=False).encode("utf-8")


def recording_seconds(recording: str) -> float:
    """How long a part of a recording lasts, read from its own WAV header."""
    try:
        with wave.open(io.BytesIO(base64.b64decode(recording, validate=True)), "rb") as sound:
            return sound.getnframes() / sound.getframerate()
    except (wave.Error, EOFError, ValueError, ZeroDivisionError):
        raise Failure("gateway.not_allowed") from None


def transcription(model: Model, call: dict[str, Any]) -> tuple[bytes, str]:
    """The form that sends one part of a recording to be written out, and the line that divides its fields. The instructions go as the
    words that tell the model what the recording is."""
    boundary = "nm-" + secrets.token_hex(16)
    fields = b"".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode("utf-8")
                      for name, value in (("model", model.name), ("prompt", call["instructions"])))
    sound = base64.b64decode(call["recording"], validate=True)
    body = (fields + f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="part.wav"\r\nContent-Type: audio/wav\r\n\r\n'
            .encode("ascii") + sound + f"\r\n--{boundary}--\r\n".encode("ascii"))
    return body, boundary


def form_headers(key: str, boundary: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}", "Content-Type": f"multipart/form-data; boundary={boundary}"}


def heard(answer: Answer, model: Model, seconds: float) -> dict[str, Any]:
    """What the transcriber wrote, priced by the seconds it heard."""
    try:
        body = json.loads(answer.body)
    except ValueError as error:
        if answer.status == 200:
            raise Passing("CostNotKnown") from error
        raise _why_not(answer, {}) from error
    if answer.status != 200:
        raise _why_not(answer, body if isinstance(body, dict) else {})
    if not isinstance(body, dict) or not isinstance(body.get("text"), str):
        raise Failure("gateway.provider_refused", kind="AnswerNotUnderstood")
    return {"output": body["text"], "asks": [], "working": "[]", "model": model.name, "tokens_in": 0, "tokens_out": 0,
            "cost": model.heard(seconds)}


def _told(words: list[str]) -> dict[str, Any]:
    return {"role": "user", "content": [{"type": "input_text", "text": one} for one in words]}


def read(answer: Answer, model: Model) -> dict[str, Any]:
    """What the provider answered, or why it did not."""
    try:
        body = json.loads(answer.body)
    except ValueError as error:
        if answer.status == 200:
            raise Passing("CostNotKnown") from error
        # What stands between NM and the provider's models, when they are down, answers with a page of its own.
        raise _why_not(answer, {}) from error
    if answer.status != 200:
        raise _why_not(answer, body if isinstance(body, dict) else {})
    try:
        if body["status"] == "failed":
            raise Passing("CostNotKnown")
        return _answer(body, model)
    except (KeyError, TypeError, ValueError) as error:
        raise Failure("gateway.provider_refused", kind="AnswerNotUnderstood") from error


def _answer(body: dict[str, Any], model: Model) -> dict[str, Any]:
    used, whole = body["usage"], body["status"] == "completed"
    parts = [part for item in body["output"] if item["type"] == "message" for part in item["content"]]
    # An answer that was cut off asks for nothing that can be relied on, and cannot be sent back. What it says is given as it came.
    asks = [{"asking": item["call_id"], "tool": item["name"], "given": item["arguments"]}
            for item in body["output"] if item["type"] == "function_call"] if whole else []
    in_detail = used["input_tokens_details"]
    return {
        "output": "".join(part.get("text") or part.get("refusal") or "" for part in parts), "asks": asks,
        "working": json.dumps(body["output"] if whole else [], ensure_ascii=False), "model": body["model"],
        "tokens_in": used["input_tokens"], "tokens_out": used["output_tokens"],
        "cost": model.cost(tokens_in=used["input_tokens"], tokens_out=used["output_tokens"], ready=in_detail["cached_tokens"],
                           kept=in_detail.get("cache_write_tokens") or 0)}


def _why_not(answer: Answer, body: dict[str, Any]) -> Exception:
    said = body.get("error") if isinstance(body.get("error"), dict) else {}
    # Only the provider's own word for what is wrong is recorded, and never its message, which could repeat what it was sent.
    words = [word for word in (said.get("code"), said.get("type")) if isinstance(word, str) and _ONE_WORD.fullmatch(word)]
    if NOTHING_LEFT & set(words):
        return Failure("gateway.provider_refused", kind="NothingLeftToSpend")
    if answer.status == 429:
        return Passing("Busy", asked=_asked_to_wait(answer), busy=True)
    if answer.status == 408 or answer.status >= 500:
        return Passing("TheirOwnFault", asked=_asked_to_wait(answer))
    if answer.status in (401, 403):
        return Failure("gateway.key_missing", kind="KeyRefused")
    return Failure("gateway.provider_refused", kind=words[0] if words else f"Status{answer.status}")


def _asked_to_wait(answer: Answer) -> float:
    for name, seconds in (("retry-after-ms", 0.001), ("retry-after", 1.0)):
        if re.fullmatch(r"[0-9]{1,9}(\.[0-9]{1,9})?", answer.headers.get(name, "")):
            return float(answer.headers[name]) * seconds
    return 0.0


def their_number(answer: Answer) -> str | None:
    number = answer.headers.get("x-request-id", "")
    return number if re.fullmatch(r"[A-Za-z0-9_-]{1,120}", number) else None
