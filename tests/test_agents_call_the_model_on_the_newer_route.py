"""D495 (owner, 9 Dec 2026: 'Yes, newer route'): every agent calls the model on the provider's newer route, with the library's tools as
the provider's own tool calls, reasoning on at the call's effort, the model's reasoning carried into its next call while the
provider stores nothing, and the opening marked for the cache. Offline, with a stand-in provider (R4.14's probe measured the real
one: 9 Dec 2026, US$0.0016)."""
import json
from dataclasses import replace
from types import SimpleNamespace as N

import pytest

from nm.shared.model_port import (
    ContentRefused,
    OutputTruncated,
    Prompt,
    ProviderUnavailable,
    SchemaViolation,
    Tier,
    ToolCall,
    ToolDefinition,
    ToolMessage,
)
from nm.shared.model_replay import RecordingModel, ReplayModel
from tests.test_model_openai_responses import FakeSession, adapter

ARGS = {"type": "object", "additionalProperties": False, "required": ["act", "number"],
        "properties": {"act": {"type": "string"}, "number": {"type": "string"}}}
PROVISION = ToolDefinition("provision", "One provision of a held Act, in its held words.", ARGS)
OPENING = Prompt("The matter, the papers and the question.", "The shared opening.", effort="medium", cache_through=11)
RELEASES = ["gpt-6-luna", "gpt-6.1-sol", "gpt-6.1-terra"]


def proposal(*items, status="completed", reason=None, model="gpt-6-luna"):
    return N(id="response-1", model=model, status=status, error=None,
             incomplete_details=N(reason=reason) if reason else None,
             usage=N(input_tokens=1000, output_tokens=60, input_tokens_details=N(cached_tokens=600, cache_write_tokens=0),
                     output_tokens_details=N(reasoning_tokens=40)),
             output=list(items))


def thought(text="enc-1"):
    return N(type="reasoning", id="rs_1", summary=[], encrypted_content=text)


def call(call_id="c1", number="106", name="provision"):
    return N(type="function_call", id="fc_" + call_id, call_id=call_id, name=name, status="completed",
             arguments=json.dumps({"act": "Transfer of Property Act, 1882", "number": number}))


def agent(model="gpt-6-luna", result=None, budget=None):
    return adapter(model=model, result=result or proposal(thought(), call(), model=model), budget=budget)


@pytest.mark.parametrize("model", RELEASES)
def test_every_release_proposes_tools_on_the_newer_route_with_reasoning_on_and_its_opening_marked(model):
    port, client = agent(model)
    result = port.tool_call(OPENING, (PROVISION,), Tier.ROUTINE, max_tokens=500)
    sent = client.calls[0]
    assert "messages" not in sent and "reasoning_effort" not in sent
    assert sent["reasoning"] == {"effort": "medium"} and sent["store"] is False
    assert sent["include"] == ["reasoning.encrypted_content"]
    assert sent["tools"] == [{"type": "function", "name": "provision", "description": PROVISION.description,
                              "parameters": ARGS, "strict": True}]
    assert sent["tool_choice"] == "required" and sent["parallel_tool_calls"] is True
    assert sent["input"][0]["content"][0]["prompt_cache_breakpoint"] == {"mode": "explicit"}
    assert sent["input"][1]["content"][0] == {"type": "input_text", "text": OPENING.user[:11],
                                              "prompt_cache_breakpoint": {"mode": "explicit"}}
    assert result.calls == (ToolCall("c1", "provision", {"act": "Transfer of Property Act, 1882", "number": "106"}),)
    assert result.usable and result.model == model and result.text is None
    assert [json.loads(item)["type"] for item in result.carried] == ["reasoning", "function_call"]
    assert json.loads(result.carried[0])["encrypted_content"] == "enc-1"
    assert result.usage.cached_tokens == 600 and result.usage.provider_extra["reasoning_tokens"] == 40


def test_an_agents_call_asks_for_the_providers_implicit_mode_beside_its_explicit_marks():
    """D513 (R4.13): the provider marks the end of the agent's latest move and looks back over earlier ones; the instruction
    and the matter keep their explicit marks; the agent's own conversation carries no mark of NM's."""
    port, client = agent()
    first = port.tool_call(OPENING, (PROVISION,), Tier.ROUTINE)
    history = (ToolMessage("assistant", calls=first.calls, carried=first.carried),
               ToolMessage("tool", "[P1] The held words of section 106.", call_id="c1"))
    client.result = proposal(call("c2", "111"))
    port.tool_call(OPENING, (PROVISION,), Tier.ROUTINE, messages=history)
    for sent in client.calls:
        assert sent["prompt_cache_options"] == {"mode": "implicit"}
        marked = [part for item in sent["input"] for part in (item.get("content") if isinstance(item.get("content"), list)
                                                              else ()) if "prompt_cache_breakpoint" in part]
        assert [part["text"] for part in marked] == ["The shared opening.", OPENING.user[:11]]
        assert all("prompt_cache_breakpoint" not in json.dumps(item) for item in sent["input"][2:])


def test_a_call_that_allows_a_reply_in_words_requires_no_tool_and_takes_the_words():
    """D526 (1): the lead's call may be answered in words alone; every other call still requires a tool."""
    said = N(type="message", id="msg_1", role="assistant", status="completed",
             content=[N(type="output_text", text="Before I research, tell me the date of the notice.", annotations=[])])
    port, client = agent(result=proposal(thought(), said))
    answer = port.tool_call(replace(OPENING, reply_allowed=True), (PROVISION,), Tier.ROUTINE)
    assert client.calls[0]["tool_choice"] == "auto"
    assert answer.calls == () and answer.text == "Before I research, tell me the date of the notice." and answer.usable


def test_the_leads_record_of_a_call_keeps_the_tokens_read_from_and_written_to_the_cache():
    from nm.engine import lead

    result = proposal(thought(), call())
    result.usage.input_tokens_details = N(cached_tokens=600, cache_write_tokens=300)
    port, _ = agent(result=result)
    answer = port.tool_call(OPENING, (PROVISION,), Tier.ROUTINE)
    work = lead.Work()
    lead._record(work, "search_agent", answer.usage, answer, 0.0, None)
    assert (work.calls[0]["cached"], work.calls[0]["written"], work.calls[0]["agent"]) == (600, 300, "search_agent")


def test_what_a_proposal_carries_goes_back_unchanged_after_the_same_opening():
    port, client = agent()
    first = port.tool_call(OPENING, (PROVISION,), Tier.ROUTINE)
    history = (ToolMessage("assistant", calls=first.calls, carried=first.carried),
               ToolMessage("tool", "[P1] The held words of section 106.", call_id="c1"))
    client.result = proposal(call("c2", "111"))
    second = port.tool_call(OPENING, (PROVISION,), Tier.ROUTINE, messages=history)
    one, two = client.calls
    assert two["input"][:2] == one["input"] and two["tools"] == one["tools"] and two["reasoning"] == one["reasoning"]
    assert two["input"][2:] == [json.loads(item) for item in first.carried] + [
        {"type": "function_call_output", "call_id": "c1", "output": "[P1] The held words of section 106."}]
    assert second.calls[0].arguments["number"] == "111"


def test_a_proposal_that_carries_nothing_goes_back_as_its_words_and_calls():
    port, client = agent()
    history = (ToolMessage("user", "The advocate's correction."),
               ToolMessage("assistant", "Reading section 106.", calls=(ToolCall("c0", "provision", {"act": "A", "number": "1"}),)),
               ToolMessage("tool", "Not held.", call_id="c0"))
    port.tool_call(OPENING, (PROVISION,), Tier.ROUTINE, messages=history)
    assert client.calls[0]["input"][2:] == [
        {"role": "user", "content": "The advocate's correction."},
        {"role": "assistant", "content": "Reading section 106."},
        {"type": "function_call", "call_id": "c0", "name": "provision", "arguments": '{"act": "A", "number": "1"}'},
        {"type": "function_call_output", "call_id": "c0", "output": "Not held."}]


@pytest.mark.parametrize("change", ["arguments", "call", "words", "kind", "not json"])
def test_carried_items_that_are_not_their_own_proposal_are_refused_before_anything_is_sent(change):
    port, client = agent()
    first = port.tool_call(OPENING, (PROVISION,), Tier.ROUTINE)
    carried, calls, words = list(first.carried), first.calls, ""
    if change == "arguments":
        item = json.loads(carried[1])
        item["arguments"] = json.dumps({"act": "Another Act", "number": "106"})
        carried[1] = json.dumps(item)
    if change == "call":
        calls = (ToolCall("c1", "provision", {"act": "Transfer of Property Act, 1882", "number": "107"}),)
    if change == "words":
        words = "Words the model never wrote."
    if change == "kind":
        carried.append(json.dumps({"type": "web_search_call", "id": "ws_1"}))
    if change == "not json":
        carried[0] = "{not json"
    history = (ToolMessage("assistant", words, calls=calls, carried=tuple(carried)),
               ToolMessage("tool", "Held words.", call_id="c1"))
    with pytest.raises(ValueError, match="carries"):
        port.tool_call(OPENING, (PROVISION,), Tier.ROUTINE, messages=history)
    assert len(client.calls) == 1


def test_only_the_assistants_proposal_carries_the_providers_items():
    with pytest.raises(ValueError):
        ToolMessage("user", "Words.", carried=('{"type":"reasoning"}',))
    with pytest.raises(ValueError):
        ToolMessage("assistant", calls=(ToolCall("a", "provision", {}),), carried=("",))


@pytest.mark.parametrize("answer,error", [
    (proposal(thought(), status="incomplete", reason="max_output_tokens"), OutputTruncated),
    (proposal(thought(), status="incomplete", reason="content_filter"), ContentRefused),
    (proposal(status="failed"), ProviderUnavailable),
    (proposal(), SchemaViolation),
    (proposal(thought(), N(type="web_search_call", id="ws_1")), SchemaViolation),
    (proposal(N(type="function_call", call_id="c1", name="provision", status="completed", arguments="{not json")),
     SchemaViolation),
    (proposal(N(type="function_call", call_id="c1", name="provision", status="in_progress", arguments="{}")), SchemaViolation),
    (proposal(call(name="undeclared")), SchemaViolation),
    (proposal(N(type="message", role="assistant", status="completed", content=[N(type="refusal", refusal="No.")])),
     ContentRefused),
])
def test_an_answer_that_is_not_a_completed_proposal_is_refused_with_its_cost_kept(answer, error):
    port, _ = agent(result=answer)
    with pytest.raises(error) as caught:
        port.tool_call(OPENING, (PROVISION,), Tier.ROUTINE)
    assert caught.value.usage.cost_usd > 0


def test_a_session_budget_counts_the_tools_and_not_what_the_answer_includes():
    session = FakeSession()
    port, client = agent(budget=session)
    port.tool_call(OPENING, (PROVISION,), Tier.ROUTINE, max_tokens=500)
    assert client.counts[0]["tools"] == client.calls[0]["tools"] and "include" not in client.counts[0]
    assert session.requests == [("gpt-6-luna", 500, 100)]


def test_what_a_proposal_carries_is_recorded_and_replayed_exactly():
    versions = {"principles": "p1", "tools": "t1", "sources": "s1"}
    port, client = agent()
    recorder = RecordingModel(port, versions=versions)
    first = recorder.tool_call(OPENING, (PROVISION,), Tier.ROUTINE)
    history = (ToolMessage("assistant", calls=first.calls, carried=first.carried),
               ToolMessage("tool", "Held words.", call_id="c1"))
    client.result = proposal(call("c2", "111"))
    second = recorder.tool_call(OPENING, (PROVISION,), Tier.ROUTINE, messages=history)
    replay = ReplayModel(recorder.records, versions=versions)
    assert replay.tool_call(OPENING, (PROVISION,), Tier.ROUTINE) == first
    assert replay.tool_call(OPENING, (PROVISION,), Tier.ROUTINE, messages=history) == second


def test_a_release_outside_the_newer_route_keeps_its_own_route():
    port, client = adapter(model="gpt-4.1-mini-2025-04-14", result=None)
    client.chat_create = lambda **kwargs: (client.calls.append(kwargs), N(
        id="legacy", usage=N(prompt_tokens=100, completion_tokens=10, prompt_tokens_details=N(cached_tokens=0)),
        choices=[N(finish_reason="tool_calls", message=N(content=None, refusal=None, tool_calls=[N(
            id="c1", type="function", function=N(name="provision", arguments='{"act": "A", "number": "1"}'))])) ]))[1]
    client.chat = N(completions=N(create=client.chat_create))
    result = port.tool_call(Prompt("Text"), (PROVISION,), Tier.ROUTINE)
    assert "messages" in client.calls[0] and "reasoning_effort" not in client.calls[0] and result.carried == ()

