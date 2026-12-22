"""Calls to the AI provider (docs/03_design/part-11-gateway.md, section 8). The provider is a pretend one on this computer."""
import json
import re
import threading
from decimal import Decimal
from pathlib import Path

import pytest

from nm.engine.instructions import DRAFT_REVIEWER, LEAD, LEADS, REVIEWER
from nm.gateway import allow_norton, approved
from nm.gateway.cards import version_fingerprint
from nm.gateway.models import MODELS
from nm.shared.failures import Failure
from tests.gateway.conftest import INSTRUCTIONS, KEY, answered

BUSY = (429, {"retry-after": "45"}, {"error": {"code": "rate_limit_exceeded", "message": "the violet heron clause"}})
DOWN = (503, {}, b"<html>Service unavailable</html>")
LOG = "SELECT outcome, code, size, processor, material, their_number, instructions FROM outgoing ORDER BY rowid"


def code_of(call, *given, **named):
    with pytest.raises(Failure) as caught:
        call(*given, **named)
    return caught.value.code


def test_the_list_of_who_may_be_sent_what_is_the_architecture_s():
    # 3I P11 and 4G, FR-35. This is the maximum material set. It does not authorise dispatch.
    assert approved.MAY_RECEIVE == {"openai": frozenset({"matter text", "page images", "a recording"})}


def test_changed_instructions_require_new_owner_approval():
    # The historical owner approval remains exact. The owner approved the current lead and reviewer instructions in conversation
    # (21 December 2026; superseding the Phase 3 expectation that they were not yet approved). Any change to their words needs its own
    # approval again.
    historical = "efbfd0df9edca88d435ddb6e0f710abc836da450430caffba9a711bd9141fd00"
    approved.check_version(historical, historical)
    # DR-045: the lead at each effort the advocate may choose, Luna reading all work but drafts, and Terra reading drafts.
    for setting in (LEAD, *LEADS.values(), REVIEWER, DRAFT_REVIEWER):
        approved.check_version(setting.version, setting.version)
        changed = version_fingerprint(job=setting.job, model=setting.model, effort=setting.effort,
                                      instructions=setting.instructions + " Keep every answer to one line.")
        assert code_of(approved.check_version, changed, changed) == "gateway.instructions_not_approved"


def test_one_call_what_it_sends_and_what_it_gives_back(outside):
    given = outside.call(answered('{"reply": "Yes."}', tokens=(1000, 100), ready=600), shape='{"type": "object"}')
    assert given == {"output": '{"reply": "Yes."}', "asks": [], "working": given["working"], "model": "gpt-6-luna", "tokens_in": 1000,
                     "tokens_out": 100, "cost": 96}  # 400 at 0.10, 600 at 0.01 and 100 at 0.50, in millionths of a dollar
    path, _ = outside.provider.asked[0]
    sent = outside.provider.sent()
    assert (path, sent["model"], sent["reasoning"], sent["store"]) == ("/v1/responses", "gpt-6-luna", {"effort": "medium"}, False)
    assert [one["role"] for one in sent["input"]] == ["system", "user"] and sent["input"][0]["content"] == INSTRUCTIONS
    assert [part["text"] for part in sent["input"][1]["content"]] == ["The advocate [M1]:\nthe violet heron clause", "Today is Monday."]
    assert sent["text"]["format"]["schema"] == {"type": "object"}
    assert outside.rows(LOG) == [{"outcome": "done", "code": None, "size": len(outside.provider.asked[0][1]), "processor": "openai",
                                  "material": "matter text", "their_number": "req_abc123", "instructions": outside.version}]


def test_the_model_s_working_and_its_tools_answers_go_back_exactly_as_they_came(outside):
    tools = [{"name": "search_the_library", "means": "Find passages.", "takes": '{"type": "object", "properties": {}}'}]
    first = outside.call(answered(asks=[("call_1", "search_the_library", '{"for": "notice"}'), ("call_2", "search_the_library", "{}")]), tools=tools)
    assert first["output"] == "" and first["asks"] == [{"asking": "call_1", "tool": "search_the_library", "given": '{"for": "notice"}'},
                                                       {"asking": "call_2", "tool": "search_the_library", "given": "{}"}]
    outside.call(answered("{}"), tools=tools, rounds=[{"working": first["working"], "then": ["The advocate [M2]:\nOne more thing."], "answers": [
        {"asking": "call_1", "words": "[P1] Section 106"}, {"asking": "call_2", "words": "Nothing."}]}])
    sent = outside.provider.sent()["input"]
    assert sent[:2] == outside.provider.sent(0)["input"], "what went before is sent again unchanged, so that the provider may still have it ready"
    assert [one.get("type", one.get("role")) for one in sent[2:]] == ["reasoning", "function_call", "function_call", "function_call_output",
                                                                     "function_call_output", "user"]
    assert sent[2]["encrypted_content"] == "bG9ja2Vk" and sent[5]["output"] == "[P1] Section 106"
    assert outside.provider.sent()["tools"][0]["strict"] is True


def test_instructions_that_are_not_approved_are_never_sent(outside):
    changed = {"instructions": INSTRUCTIONS + " Be brief."}
    assert code_of(outside.call, **changed) == "gateway.instructions_not_approved"
    assert code_of(outside.call, effort="high") == "gateway.instructions_not_approved"
    own = version_fingerprint(job="lead", model="luna", effort="medium", **changed)
    assert code_of(outside.call, version=own, **changed) == "gateway.instructions_not_approved"
    assert code_of(outside.call, model="another") == "gateway.not_allowed"
    assert outside.provider.asked == []
    assert [(row["outcome"], row["size"]) for row in outside.rows(LOG)] == [("refused", 0)] * 4


def test_a_connection_that_something_opened_is_sent_nothing_and_is_not_tried_again(outside):
    outside.shows("somebody else")
    assert code_of(outside.call) == "gateway.connection_opened"
    assert outside.provider.asked == [] and outside.waited == []
    assert [(row["outcome"], row["code"]) for row in outside.rows(LOG)] == [("failed", "gateway.connection_opened")]


def test_the_owner_s_exception_lets_norton_s_connection_through_and_no_other(outside, monkeypatch):
    norton = outside.authorities["Norton Web/Mail Shield Root"]
    outside.shows("Norton Web/Mail Shield Root")
    assert code_of(outside.call) == "gateway.connection_opened"
    monkeypatch.setattr("ssl.enum_certificates", lambda _: [(outside.authorities["somebody else"].der, "x509_asn", True), (norton.der, "x509_asn", True)])
    allow_norton(outside.folder)
    outside.shows("Norton Web/Mail Shield Root")
    assert outside.call(answered("Yes."))["output"] == "Yes."
    assert outside.rows("SELECT COUNT(*) AS said FROM event WHERE step = 'exception'")[0]["said"] == 1
    outside.shows("public")
    assert outside.call(answered("Yes."))["output"] == "Yes."
    outside.shows("somebody else")
    assert code_of(outside.call) == "gateway.connection_opened"


def test_the_keys_of_a_connection_are_never_written_down(outside, monkeypatch):
    written = outside.folder.parent / "connection keys"
    monkeypatch.setenv("SSLKEYLOGFILE", str(written))
    outside.shows("public")
    assert outside.call(answered("Yes."))["output"] == "Yes." and not written.exists()


def test_a_failure_that_passes_is_tried_again_and_then_reported(outside):
    assert outside.call(DOWN, answered("Yes."))["output"] == "Yes."
    assert outside.waited == [2.0]
    assert code_of(outside.call, None) == "gateway.provider_temporary"
    assert outside.waited == [2.0], "an unknown-cost attempt must not be retried"
    failed = outside.rows("SELECT error, code FROM event WHERE part = 'gateway' ORDER BY rowid")
    assert [row["error"] for row in failed] == ["TheirOwnFault", "CostNotKnown"]
    assert code_of(outside.call, DOWN, DOWN, DOWN, DOWN) == "gateway.provider_temporary" and outside.waited[1:] == [2.0, 10.0, 30.0]
    assert [row["outcome"] for row in outside.rows(LOG)] == ["failed", "done", "failed", *["failed"] * 4]


def test_while_the_provider_is_busy_every_call_waits(outside):
    others = []

    def sleep(seconds):
        outside.waited.append(seconds)
        if len(outside.waited) == 1:  # the call that was refused is waiting, and another starts meanwhile
            other = threading.Thread(target=lambda: others.append(outside.call(answered("Another."))["output"]))
            other.start()
            other.join(20)
            outside.provider.answers.append(answered("The first."))
    outside.gateway._tries._sleep = sleep
    assert (outside.call(BUSY)["output"], others) == ("The first.", ["Another."])
    assert outside.waited[0] == 45.0, "as long as the provider asks"
    assert 40 < outside.waited[1] < 45.1, "the other call waits out the same time before it asks"


@pytest.mark.parametrize("answer, code, kind", [
    ((400, {}, {"error": {"code": "context_length_exceeded", "message": "the violet heron clause"}}), "gateway.provider_refused", "context_length_exceeded"),
    ((429, {}, {"error": {"code": "insufficient_quota"}}), "gateway.provider_refused", "NothingLeftToSpend"),
    ((401, {}, {"error": {"code": "invalid_api_key"}}), "gateway.key_missing", "KeyRefused"),
    ((200, {}, {"status": "completed", "output": []}), "gateway.provider_refused", "AnswerNotUnderstood")])
def test_a_failure_that_lasts_is_not_tried_again(outside, answer, code, kind):
    with pytest.raises(Failure) as caught:
        outside.call(answer)
    assert (caught.value.code, caught.value.kind) == (code, kind) and outside.waited == [] and len(outside.provider.asked) == 1


def test_an_answer_that_was_cut_off_is_given_as_it_came_with_what_it_cost(outside):
    given = outside.call(answered(asks=[("call_1", "search_the_library", '{"fo')], status="incomplete"))
    assert (given["asks"], json.loads(given["working"]), given["cost"]) == ([], [], 150)


def test_no_key_and_no_word_of_the_matter_is_ever_recorded(outside):
    for answer in (answered("the violet heron clause"), (400, {}, {"error": {"code": "invalid_prompt", "message": f"{KEY} the violet heron clause"}})):
        try:
            outside.call(answer)
        except Failure as failure:
            assert "violet" not in str(failure)
    assert outside.provider.headers[0]["Authorization"] == f"Bearer {KEY}"
    for path in outside.folder.rglob("*"):
        if path.is_file():
            assert KEY.encode() not in path.read_bytes() and b"violet heron" not in path.read_bytes(), path.name


def test_without_its_key_nothing_is_sent(outside):
    (outside.folder / "openai.key").unlink()
    assert code_of(outside.call) == "gateway.key_missing" and outside.provider.asked == []


def test_what_a_call_costs():
    luna, terra = MODELS["luna"], MODELS["terra"]
    assert luna.cost(tokens_in=1_000_000, tokens_out=0, ready=0, kept=0) == 200_000, "a long call costs twice as much to send"
    assert luna.cost(tokens_in=200_000, tokens_out=10_000, ready=100_000, kept=50_000) == 5_000 + 1_000 + 6_250 + 5_000
    assert terra.cost(tokens_in=272_001, tokens_out=100, ready=0, kept=0) == 544_002 + 750
    assert luna.cost(tokens_in=1, tokens_out=0, ready=0, kept=0) == 1, "rounded up"
    assert all(isinstance(price, Decimal) for model in MODELS.values() for price in (model.sent, model.ready, model.kept, model.written))
